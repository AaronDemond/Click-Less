"""Keyboard-first lookup for the application that was active at invocation."""
import ctypes
import logging
from threading import Event
from ctypes import wintypes as W

from PySide6.QtCore import Qt, QEvent, QSize, QTimer
from PySide6.QtGui import QCursor, QKeySequence, QShortcut, QPalette, QPainter
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QTreeWidget, QTreeWidgetItem, QHeaderView, QStyledItemDelegate,
    QStyle, QStyleOptionViewItem)

from .storage import SYSTEM
from .theme import color, large_mode
from .search import rank, semantic_matches, worker
from .trainer import matches_application
from .windows import key_labels


def key_text(keys):
    return ("" if keys[0] == -1 else " + ").join(key_labels(keys))


def search_label(shortcut):
    if shortcut.reference_only:
        return f"{shortcut.action} {shortcut.category} {key_text(shortcut.display_keys)}".casefold()
    return shortcut.action.casefold()


class ResultDelegate(QStyledItemDelegate):
    # Use the same wrapping rules for measurement and painting, including unbroken keys.
    def text_layout(self, metrics, width, text):
        width = max(1, width - 10)
        flags = Qt.TextWordWrap
        bounds = metrics.boundingRect(0, 0, width, 0, flags, text)
        if bounds.width() > width:
            flags = Qt.TextWrapAnywhere
            bounds = metrics.boundingRect(0, 0, width, 0, flags, text)
        return flags, bounds.height()

    def sizeHint(self, option, index):
        width = self.parent().columnWidth(index.column())
        if index.data(Qt.UserRole):
            width -= 18
        _, height = self.text_layout(option.fontMetrics, width, index.data())
        if large_mode():
            return QSize(width, max(39, height + (20 if index.data(Qt.UserRole) else 12)))
        return QSize(width, max(32, height + (14 if index.data(Qt.UserRole) else 8)))

    def paint(self, painter, option, index):
        style = QStyleOptionViewItem(option)
        self.initStyleOption(style, index)
        text, style.text = style.text, ""
        style.widget.style().drawControl(QStyle.CE_ItemViewItem, style, painter, style.widget)
        role = QPalette.HighlightedText if style.state & QStyle.State_Selected else QPalette.Text
        painter.save()
        painter.setFont(style.font)
        if index.data(Qt.UserRole):
            # Keep the entire expression in one keycap, including wrapped lines.
            cap = style.rect.adjusted(5, 4, -5, -4)
            cap.setLeft(max(cap.left(), cap.right() - style.fontMetrics.horizontalAdvance(text) - 18))
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(color("key_border"))
            painter.setBrush(color("key"))
            painter.drawRoundedRect(cap, 6, 6)
            style.rect = cap.adjusted(4, 0, -4, 0)
            style.displayAlignment = Qt.AlignCenter
            role = QPalette.Text
        is_shortcut = index.column() == 1 and not index.data(Qt.UserRole)
        painter.setPen(color("emphasis") if is_shortcut else style.palette.color(role))
        wrap, _ = self.text_layout(style.fontMetrics, style.rect.width(), text)
        painter.drawText(style.rect.adjusted(5, 0, -5, 0),
                         wrap | int(style.displayAlignment) | int(Qt.AlignVCenter), text)
        painter.restore()


class ResultsTree(QTreeWidget):
    key_width = 0

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_columns()

    def update_columns(self):
        self.setColumnWidth(1, min(self.key_width, self.viewport().width() * 2 // 5))
        self.scheduleDelayedItemsLayout()


class SearchWindow(QWidget):
    """Each window owns its query and timers while sharing the offline worker."""
    def __init__(self, *args):
        super().__init__(*args)
        self.pending = None
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.start_search)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.finish_search)

    def search_actions(self, text, actions, labels=None):
        self.cancel_search()
        self.query = text.strip().casefold()
        self.search_texts = tuple(actions)
        self.labels = labels if labels is not None else tuple(a.casefold() for a in self.search_texts)
        self.show_matches(rank(self.query, self.labels))
        if self.query and self.labels:
            self.delay.start(140)

    def cancel_search(self):
        self.delay.stop()
        self.poll.stop()
        if self.pending is not None:
            self.cancelled.set()
            self.pending.cancel()
            self.pending = None

    def start_search(self):
        self.cancelled = Event()
        self.pending = worker.submit(semantic_matches, self.query, self.labels,
                                     self.search_texts, self.cancelled)
        self.poll.start(25)

    def finish_search(self):
        if self.pending is None or not self.pending.done():
            return
        self.poll.stop()
        future, self.pending = self.pending, None
        try:
            indices = future.result()
        except Exception:
            logging.exception("Semantic search failed. Keeping keyword matches.")
            return
        if indices is not None:
            self.show_matches(indices)


class ShortcutFinder(SearchWindow):
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Shortcut finder")
        self.setObjectName("window")
        self.previous = None
        self.focus_retry = QTimer(self)
        self.focus_retry.setSingleShot(True)
        self.focus_retry.timeout.connect(self._try_focus)
        self.rows = []
        self.actions = []
        layout = QVBoxLayout(self)
        self.apply_density()
        heading = QHBoxLayout()
        title = QLabel("Shortcut finder")
        title.setObjectName("heading")
        heading.addWidget(title)
        heading.addStretch()
        self.scope = QLabel()
        self.scope.setObjectName("mutedText")
        self.scope.setTextFormat(Qt.PlainText)
        heading.addWidget(self.scope)
        layout.addLayout(heading)
        self.search = QLineEdit()
        self.search.setAccessibleName("Search shortcuts")
        self.search.installEventFilter(self)
        layout.addWidget(self.search)
        self.results = ResultsTree()
        self.results.itemPressed.connect(self.mark_selection)
        self.results.setHeaderLabels(["Action", "Shortcut"])
        self.results.setHeaderHidden(True)
        self.results.setRootIsDecorated(False)
        self.results.setItemDelegate(ResultDelegate(self.results))
        self.results.setVerticalScrollMode(QTreeWidget.ScrollPerPixel)
        self.results.setFocusPolicy(Qt.NoFocus)
        self.results.header().setStretchLastSection(False)
        self.results.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.results.header().setSectionResizeMode(1, QHeaderView.Fixed)
        layout.addWidget(self.results, 1)
        self.empty = QLabel()
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setObjectName("mutedText")
        layout.addWidget(self.empty, 1)
        footer = QHBoxLayout()
        self.count = QLabel()
        self.count.setObjectName("mutedText")
        footer.addWidget(self.count)
        footer.addStretch()
        hint = QLabel("↑ ↓  Browse      Esc  Close")
        hint.setObjectName("mutedText")
        footer.addWidget(hint)
        layout.addLayout(footer)
        self.search.textChanged.connect(self.filter_rows)
        self.escape = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self.escape.activated.connect(self.dismiss)

    def apply_density(self):
        margins = (20, 17, 20, 14) if large_mode() else (12, 10, 12, 10)
        self.layout().setContentsMargins(*margins)
        self.layout().setSpacing(12 if large_mode() else 8)

    def present(self, foreground, apps, shortcuts, previous=None):
        self.cancel_search()
        self.previous = previous
        matching = {a.id for a in apps.values() if a.id != SYSTEM and foreground
                    and matches_application(a, foreground.executable)}
        labels = sorted({apps[i].name for i in matching})
        self.scope.setText("  ·  ".join(labels + ["System Wide"]))
        self.results.clear()
        self.rows.clear()
        self.actions.clear()
        self.search.clear()
        has_references = False
        for s in sorted(shortcuts, key=lambda s: (s.app_id == SYSTEM, s.action.casefold())):
            if s.app_id != SYSTEM and s.app_id not in matching:
                continue
            label = s.action
            if s.reference_only:
                has_references = True
                label = f"{s.action} · {s.category}"
            text = key_text(s.display_keys)
            item = QTreeWidgetItem(self.results, [label, text])
            item.setData(1, Qt.UserRole, s.reference_only)
            item.setToolTip(0, label.replace("<", "&lt;"))
            item.setToolTip(1, text.replace("<", "&lt;"))
            item.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            self.rows.append((search_label(s), item))
            self.actions.append(s.action)
        self.search.setPlaceholderText(
            "Search by action, expression or “Reference”…" if has_references else "Search by action…")
        self.filter_rows("")
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        self.resize(min(720, area.width()-32), min(480, area.height()-32))
        self.move(area.center().x()-self.width()//2, area.top()+(area.height()-self.height())//3)
        self.show()
        self.focus_search()

    def focus_search(self):
        self.focus_retry.stop()
        self.focus_delays = iter((0, 30, 80, 150))
        self.raise_()
        self._try_focus()

    def _try_focus(self):
        if not self.isVisible():
            return
        native = QApplication.platformName() == "windows"
        if native:
            user = ctypes.windll.user32
            user.GetForegroundWindow.restype = W.HWND
            hwnd = int(self.winId())
            if user.GetForegroundWindow() != hwnd:
                user.SetForegroundWindow(W.HWND(hwnd))
        self.activateWindow()
        self.search.setFocus(Qt.ShortcutFocusReason)
        if self.search.hasFocus() and (not native or user.GetForegroundWindow() == hwnd):
            return
        delay = next(self.focus_delays, None)
        if delay is not None:
            self.focus_retry.start(delay)

    def filter_rows(self, text):
        self.navigated = False
        self.search_actions(text, self.actions, tuple(label for label, _ in self.rows))

    def hideEvent(self, event):
        self.focus_retry.stop()
        self.cancel_search()
        super().hideEvent(event)

    def show_matches(self, indices):
        selected = self.results.currentItem() if self.navigated else None
        self.matches = [self.rows[i][1] for i in indices]
        self.results.setUpdatesEnabled(False)
        try:
            # Detach without deleting items, so the visible and keyboard orders agree.
            self.results.invisibleRootItem().takeChildren()
            self.results.addTopLevelItems(self.matches)
        finally:
            self.results.setUpdatesEnabled(True)
        n = len(self.matches)
        self.count.setText(f"{n} shortcut" + ("" if n == 1 else "s"))
        self.results.setVisible(bool(n))
        self.empty.setVisible(not n)
        self.empty.setText("No matching actions" if self.rows else "No shortcuts saved for this application")
        if n:
            metrics = self.results.fontMetrics()
            self.results.key_width = max(metrics.horizontalAdvance(item.text(1)) +
                                         (32 if item.data(1, Qt.UserRole) else 12) for item in self.matches)
            self.results.update_columns()
            if selected in self.matches:
                self.results.setCurrentItem(selected)
                self.results.scrollToItem(selected)
            else:
                self.results.setCurrentItem(self.matches[0])
                self.results.scrollToTop()

    def mark_selection(self):
        self.navigated = True

    def eventFilter(self, watched, event):
        if watched is self.search and event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            if self.matches:
                self.mark_selection()
                current = self.results.currentItem()
                index = self.matches.index(current) if current in self.matches else 0
                index += 1 if event.key() == Qt.Key_Down else -1
                item = self.matches[index % len(self.matches)]
                self.results.setCurrentItem(item)
                self.results.scrollToItem(item)
            return True
        return super().eventFilter(watched, event)

    def dismiss(self):
        previous = self.previous
        self.hide()
        if previous:
            ctypes.windll.user32.SetForegroundWindow(W.HWND(previous))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange:
            if self.isActiveWindow():
                self.search.setFocus(Qt.ShortcutFocusReason)
            else:
                self.hide()
