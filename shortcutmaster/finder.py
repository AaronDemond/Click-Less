"""Keyboard-first lookup for the application that was active at invocation."""
import ctypes
from ctypes import wintypes as W

from PySide6.QtCore import Qt, QEvent, QSize
from PySide6.QtGui import QColor, QCursor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QTreeWidget, QTreeWidgetItem, QHeaderView)

from .storage import SYSTEM
from .trainer import matches_application
from .windows import key_labels


def key_text(keys):
    return ("" if keys[0] == -1 else " + ").join(key_labels(keys))


class ShortcutFinder(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Shortcut finder")
        self.setObjectName("window")
        self.previous = None
        self.rows = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 17, 20, 14)
        layout.setSpacing(12)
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
        self.search.setPlaceholderText("Search by action…")
        self.search.setAccessibleName("Search by action")
        self.search.installEventFilter(self)
        layout.addWidget(self.search)
        self.results = QTreeWidget()
        self.results.setHeaderLabels(["Action", "Shortcut"])
        self.results.setHeaderHidden(True)
        self.results.setRootIsDecorated(False)
        self.results.setUniformRowHeights(True)
        self.results.setFocusPolicy(Qt.NoFocus)
        self.results.header().setStretchLastSection(False)
        self.results.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.results.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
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

    def present(self, foreground, apps, shortcuts, previous=None):
        self.previous = previous
        matching = {a.id for a in apps.values() if a.id != SYSTEM and foreground
                    and matches_application(a, foreground.executable)}
        labels = sorted({apps[i].name for i in matching})
        self.scope.setText("  ·  ".join(labels + ["System Wide"]))
        self.results.clear()
        self.rows.clear()
        self.search.clear()
        for s in sorted(shortcuts, key=lambda s: (s.app_id == SYSTEM, s.action.casefold())):
            if s.app_id != SYSTEM and s.app_id not in matching:
                continue
            item = QTreeWidgetItem(self.results, [s.action, key_text(s.keys)])
            item.setSizeHint(0, QSize(1, 39))
            item.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            item.setForeground(1, QColor("#ffb454"))
            self.rows.append((s.action.casefold(), item))
        self.filter_rows("")
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        self.resize(min(720, area.width()-32), min(480, area.height()-32))
        self.move(area.center().x()-self.width()//2, area.top()+(area.height()-self.height())//3)
        self.show()
        self.raise_()
        if previous:
            ctypes.windll.user32.SetForegroundWindow(W.HWND(int(self.winId())))
        self.activateWindow()
        self.search.setFocus(Qt.ShortcutFocusReason)

    def filter_rows(self, text):
        query = text.casefold()
        self.matches = []
        for action, item in self.rows:
            match = query in action
            item.setHidden(not match)
            if match:
                self.matches.append(item)
        n = len(self.matches)
        self.count.setText(f"{n} shortcut" + ("" if n == 1 else "s"))
        self.results.setVisible(bool(n))
        self.empty.setVisible(not n)
        self.empty.setText("No matching actions" if self.rows else "No shortcuts saved for this application")
        if n:
            self.results.setCurrentItem(self.matches[0])
            self.results.scrollToTop()

    def eventFilter(self, watched, event):
        if watched is self.search and event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            if self.matches:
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
        if event.type() == QEvent.ActivationChange and not self.isActiveWindow():
            self.hide()
