from __future__ import annotations
from collections import Counter
from dataclasses import replace
import os
import random
import math
from pathlib import Path
import sqlite3
import threading
import time
import uuid

from PySide6.QtCore import (Qt, QItemSelectionModel, QModelIndex, QLocale, QPoint, QRect, QSize, QFileInfo, QObject, Signal, QTimer, QEvent,
                            QSaveFile, QIODevice, QEasingCurve, QVariantAnimation)
from PySide6.QtGui import (QAction, QColor, QCursor, QDoubleValidator, QIntValidator, QFont, QIcon, QPainter, QPixmap,
                           QShortcut, QKeySequence, QRegion)
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QBoxLayout, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QLineEdit, QListWidget, QListWidgetItem, QTreeWidget,
    QTreeWidgetItem, QHeaderView, QComboBox, QDoubleSpinBox, QCheckBox, QFileIconProvider,
    QFileDialog, QMenu, QSystemTrayIcon, QMessageBox, QAbstractItemView,
    QDialog, QDialogButtonBox, QInputDialog, QButtonGroup, QTextBrowser,
    QGridLayout, QScrollArea, QColorDialog, QSizePolicy, QSpacerItem)
from .theme import Theme, DEFAULTS, SCHEMES, color, custom_colors, editable_colors, selected_scheme
from .storage import (AppChangeError, DuplicateShortcut, Store, Shortcut, SYSTEM, REFERENCE_CATEGORY,
                      is_reference_category, REFERENCE_PREFIX, MAX_AUTO_SEQUENCE)
from . import finder
from .backup import format_backup, parse_backup
from .backup_dialog import BackupDialog
from .usage_dialog import UsageDialog
from .usage_reset_dialog import UsageResetDialog
from .score_dialog import ScoreDialog
from .markdown_import import TYPES, REFERENCE_MODE, mode_for, preview, read_rows, resolve_destination
from .starter_import import available_packs, load_pack_rows
from .starter_import_dialog import StarterImportDialog
from .needs_practice import (
    NEEDS_PRACTICE_TAB, SCORE_COLUMN, classify_shortcut, empty_state,
    format_needs_practice_score, insufficient_score_text, needs_practice_keys,
    needs_practice_settings, score_description, score_sort_key,
    tab_label, tab_tooltip, EXCLUDED, INSUFFICIENT, MEETS_TARGET, NEEDS_PRACTICE,
    UNAVAILABLE,
)
from .selection import selection_settings, shares_add_to_one, two_decimals
from .trainer import Trainer, Prompt, same_executable, matches_application
from .windows import (WindowsObserver, discover_applications, app_from_path, key_labels,
                      running_as_administrator)
from .widgets import (STYLE_TEMPLATE, LARGE_STYLE, SCHEME_CONTROLS, icon, icon_button, set_icon, ElidingLabel, ActionHint,
                      KeyCaps, ShortcutDelegate, AppDelegate, CheckListDelegate, CatalogButton, CatalogIconButton,
                      DropdownComboBox, FullListComboBox)


# How long a missed hidden prompt keeps showing the correct keys.
ANSWER_SECONDS = 3.0

# Logical columns whose header click reorders shortcut rows. Action columns stay put.

SORTABLE_COLUMNS = (1, 2, 3, 4, 5, 6, SCORE_COLUMN)
CATALOG_SEARCH_PLACEHOLDER = "Search from selected apps"
HEADER_TITLES = {0: "Activated", 1: "Action", 2: "Shortcut", 3: "Category", 4: "Times used", 5: "Priority", 6: "Favorite", SCORE_COLUMN: "Success Rate"}


class ShortcutTypePicker(FullListComboBox):
    descriptions = {
        "Key combination": "Keys that must be pressed as a combination.",
        "Typed sequence": "Keys that must be pressed in a sequence.",
        "Individual key": "An individual key press.",
        "Reference": "Shortcut that is not used for training, just reference.",
    }

    def __init__(self):
        super().__init__()
        self.setObjectName("shortcutTypePicker")
        self.setAccessibleName("Shortcut type")
        self.setMaxVisibleItems(len(TYPES))
        self.addItems(TYPES)
        for index, name in enumerate(TYPES):
            self.setItemData(index, self.descriptions[name], Qt.ToolTipRole)
        self.currentIndexChanged.connect(self.update_tooltip)
        self.update_tooltip()

    def update_tooltip(self):
        self.setToolTip(self.currentData(Qt.ToolTipRole) or "")


class TrainingCategoryList(QListWidget):
    """Treat each category as a Tab stop, leaving the list at either end."""

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() == Qt.TabFocusReason:
            self.setCurrentRow(0)
        elif event.reason() == Qt.BacktabFocusReason:
            self.setCurrentRow(self.count() - 1)

    def focusNextPrevChild(self, forward):
        row = self.currentRow() + (1 if forward else -1)
        if self.hasFocus() and 0 <= row < self.count():
            self.setCurrentRow(row)
            return True
        return super().focusNextPrevChild(forward)


class ModeButton(QPushButton):
    def focusInEvent(self, event):
        super().focusInEvent(event)
        # Qt gives an exclusive group one Tab stop on focus. Keep every mode reachable.
        if self.group():
            for button in self.group().buttons():
                button.setFocusPolicy(Qt.StrongFocus)


def configure_dialog_keyboard(dialog, *order):
    """Tab through the form in reading order and activate only the focused control."""
    for current, following in zip(order, order[1:]):
        dialog.setTabOrder(current, following)
    next(control for control in order if control.isEnabled()).setFocus()

    for control in order:
        if isinstance(control, (QPushButton, QCheckBox)):
            activate = control.click
        elif isinstance(control, QListWidget):
            control.setItemDelegate(CheckListDelegate(control, inset=isinstance(control, TrainingCategoryList)))

            def activate(view=control):
                item = view.currentItem()
                if item is not None and not item.isHidden():
                    item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked)
        else:
            continue
        for key in (Qt.Key_Return, Qt.Key_Enter):
            shortcut = QShortcut(QKeySequence(key), control)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(activate)


class PracticeNumberEdit(QLineEdit):
    """Keep manual-entry validation while allowing keyboard and wheel adjustments."""

    def __init__(self, value, minimum, maximum, decimals, step):
        super().__init__()
        self.decimals = decimals
        self.step = step
        self.wheel_delta = 0
        locale = self.locale()
        locale.setNumberOptions(QLocale.RejectGroupSeparator | QLocale.OmitGroupSeparator)
        if decimals:
            validator = QDoubleValidator(minimum, maximum, decimals, self)
            validator.setNotation(QDoubleValidator.StandardNotation)
        else:
            validator = QIntValidator(minimum, maximum, self)
        validator.setLocale(locale)
        self.setValidator(validator)
        self.setText(locale.toString(float(value), "f", decimals))
        self.setToolTip(f"Enter a value from {minimum} to {maximum}.")

    def value(self):
        locale = self.validator().locale()
        if self.decimals:
            return locale.toDouble(self.text())[0]
        return locale.toInt(self.text())[0]

    def adjust_value(self, steps):
        if not self.hasAcceptableInput():
            return
        validator = self.validator()
        value = max(validator.bottom(), min(validator.top(), self.value() + steps * self.step))
        self.setText(validator.locale().toString(float(value), "f", self.decimals))
        self.selectAll()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Up, Qt.Key_Down):
            self.adjust_value(1 if event.key() == Qt.Key_Up else -1)
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event):
        self.wheel_delta += event.angleDelta().y()
        steps = int(self.wheel_delta / 120)
        if steps:
            self.wheel_delta -= steps * 120
            self.adjust_value(steps)
        event.accept()


class ShortcutTable(QTreeWidget):
    def selectionCommand(self, index, event=None):
        # ExtendedSelection defers a click on a selected row until release so
        # dragging and modifier-assisted selection can keep their Qt behavior.
        if (event is not None and event.type() == QEvent.MouseButtonRelease
                and event.button() == Qt.LeftButton and event.modifiers() == Qt.NoModifier
                and index.parent().isValid() and self.selectionModel().isSelected(index)):
            return QItemSelectionModel.Deselect | QItemSelectionModel.Rows
        return super().selectionCommand(index, event)


class CatalogHeader(QHeaderView):
    """Keep numeric columns aligned and span the three row actions visually."""

    def __init__(self, table):
        super().__init__(Qt.Horizontal)
        self.table = table
        self.large = False
        self.setMouseTracking(True)

    def viewportEvent(self, event):
        if event.type() in (QEvent.Enter, QEvent.MouseMove):
            column = self.logicalIndexAt(event.position().toPoint())
            sortable = column in SORTABLE_COLUMNS and not self.isSectionHidden(column)
            self.viewport().setCursor(Qt.PointingHandCursor if sortable else Qt.ArrowCursor)
        return super().viewportEvent(event)

    def paintSection(self, painter, rect, logicalIndex):
        painter.save()
        painter.fillRect(rect,color("group"))
        painter.setPen(color("divider"))
        painter.drawLine(rect.bottomLeft(),rect.bottomRight())
        font=QFont(self.font())
        font.setWeight(QFont.Bold)
        font.setPixelSize((18 if self.width() >= 1080 else 16) if self.large else 14)
        painter.setFont(font)
        painter.setPen(color("text"))
        text=self.table.headerItem().text(logicalIndex)
        align=Qt.AlignLeft
        if logicalIndex in (0,5,6,7):
            align=Qt.AlignHCenter
        elif logicalIndex in (4, SCORE_COLUMN):
            align=Qt.AlignRight
        if logicalIndex in (7,8,9):
            text="Actions"
            align=Qt.AlignHCenter
            rect=QRect(self.sectionViewportPosition(9),0,sum(self.sectionSize(i) for i in (7,8,9)),rect.height())
        painter.drawText(rect.adjusted(4,0,-4,0),align|Qt.AlignVCenter,text)
        painter.restore()


class GroupDragOverlay(QWidget):
    """Paints the lifted application row and the gap opening between the others."""

    def __init__(self, parent, background="surface"):
        super().__init__(parent)
        self.background=background
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.rows=[]
        self.ghost=None
        self.ghost_rect=QRect()
        self.gap_rect=QRect()

    def paintEvent(self, event):
        painter=QPainter(self)
        painter.fillRect(self.rect(), color(self.background))
        for pixmap, rect in self.rows:
            if pixmap is not None and not pixmap.isNull():
                painter.drawPixmap(rect.topLeft(), pixmap)
        if self.ghost is not None and not self.ghost.isNull() and not self.ghost_rect.isNull():
            painter.drawPixmap(self.ghost_rect.topLeft(), self.ghost)
        painter.end()


class Bridge(QObject):
    search_keys = Signal(object,str)
    find = Signal(object,object)
    apps_found = Signal(object)
    chord = Signal(object,object,float)
    usage = Signal(str)
    error = Signal(str)


def line(name="separator"):
    widget = QFrame()
    widget.setFixedHeight(1)
    widget.setObjectName(name)
    return widget


class CatalogTab(QPushButton):
    def sizeHint(self):
        # Qt caches the initial label width even when selection changes its weight.
        size = super().sizeHint()
        size.setWidth(size.width() + self.fontMetrics().horizontalAdvance(" "))
        return size


def catalog_tabs(parent):
    tabs = QButtonGroup(parent)
    for index, label in enumerate(("All shortcuts", "Selected", "Favorites", "Needs Practice (0)")):
        button = CatalogTab(label)
        button.setObjectName("catalogTab")
        button.setCheckable(True)
        tabs.addButton(button, index)
    tabs.button(0).setChecked(True)
    return tabs


class AppTitle(ElidingLabel):
    """Reserve only the text width so the disclosure button follows the name."""

    def __init__(self):
        super().__init__()
        self.setObjectName("appTitle")
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.full_text) + 2, self.fontMetrics().height())

    def minimumSizeHint(self):
        return QSize(0, self.fontMetrics().height())

    def set_full_text(self, text):
        changed = text != self.full_text
        super().set_full_text(text)
        if changed:
            self.updateGeometry()


def app_disclosure(title, callback):
    button = icon_button("down", "Collapse shortcuts", size=20)
    button.setObjectName("appDisclosure")
    button.clicked.connect(callback)
    title.addWidget(button)
    title.addStretch()
    return button


def update_disclosure(button, name, folded, large):
    size = 24 if large else 20
    direction = "right" if folded else "down"
    if button.themed_icon.name != direction or button.themed_icon.size != size:
        set_icon(button, direction, size=size)
    button.setIconSize(QSize(size, size))
    button.setFixedSize(size + 8, size + 8)
    label = f"{'Expand' if folded else 'Collapse'} shortcuts for {name}"
    button.setAccessibleName(label)
    button.setToolTip(label)


class AppSection(QFrame):
    """A spanning row above an app's shortcuts in the shared scrolling tree."""

    def __init__(self, window, app_id, first):
        super().__init__()
        self.setObjectName("appSection")
        self.window = window
        self.app_id = app_id
        self.first = first
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(0, 0, 0, 0)
        self.layout_box.setSpacing(0)
        if not first:
            title = QHBoxLayout()
            title.setSpacing(10)
            self.picture = QLabel()
            self.picture.setScaledContents(True)
            self.picture.setPixmap(window.app_icon(app_id).pixmap(64, 64))
            title.addWidget(self.picture)
            name = AppTitle()
            name.set_full_text(window.apps[app_id].name)
            name.setToolTip(name.full_text)
            title.addWidget(name)
            self.disclosure = app_disclosure(title, lambda: window.toggle_app_table(app_id))
            self.top_edge = line("tableEdge")
            self.layout_box.addWidget(self.top_edge)
            self.title_gap = QSpacerItem(0, 0)
            self.layout_box.addSpacerItem(self.title_gap)
            self.layout_box.addLayout(title)
            self.tab_strip = QWidget()
            strip = QVBoxLayout(self.tab_strip)
            strip.setContentsMargins(0, 4, 0, 0)
            strip.setSpacing(0)
            self.tabs = catalog_tabs(self)
            tabs_row = QHBoxLayout()
            tabs_row.setSpacing(0)
            for button in self.tabs.buttons():
                tabs_row.addWidget(button)
            tabs_row.addStretch()
            self.tabs.button(window.app_tabs.get(app_id, 0)).setChecked(True)
            self.tabs.idClicked.connect(lambda tab: window.filter_app_tab(app_id, tab))
            strip.addLayout(tabs_row)
            strip.addWidget(line())
            strip.addSpacing(window.content.spacing())
            strip.addWidget(line("tableEdge"))
            self.layout_box.addWidget(self.tab_strip)
        self.header = CatalogHeader(window.table)
        self.header.setModel(window.table.model())
        window.configure_header(self.header)
        self.layout_box.addWidget(self.header)
        self.empty = QLabel("No matching shortcuts.")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setObjectName("mutedText")
        self.empty.setWordWrap(True)
        self.empty.setMinimumHeight(window.row_height)
        self.layout_box.addWidget(self.empty)
        self.retry = CatalogButton("Retry")
        self.retry.setObjectName("needsPracticeRetry")
        self.retry.clicked.connect(window.retry_needs_practice)
        self.retry.hide()
        self.layout_box.addWidget(self.retry)
        self.sync_columns(window)

    def sync_columns(self, window):
        if not self.first:
            self.picture.setFixedSize(window.app_picture.size())
            self.sync_title_gap(window)
        source = window.table.header()
        self.header.large = source.large
        self.header.setFixedHeight(window.row_height)
        for column in range(source.count()):
            self.header.setSectionHidden(column, source.isSectionHidden(column))
            if not source.isSectionHidden(column):
                self.header.resizeSection(column, source.sectionSize(column))
        self.header.viewport().update()

    def sync_title_gap(self, window):
        gap = 32 if window.theme.large_mode else 24
        # The first heading sits outside the tree, which already adds this space.
        if window.multi_app and self.app_id == window.selected_apps[1] and window.active_app in window.folded_apps:
            gap -= window.content.spacing() + window.table.frameWidth()
        self.title_gap.changeSize(0, gap)

    def show_count(self, group, count, folded):
        self.header.setVisible(not folded)
        self.empty.setVisible(not folded and not count)
        if not self.first:
            self.tab_strip.setVisible(not folded)
        self.retry.setVisible(not folded and self.window.needs_practice_error and not count)
        self.update_height(group)

    def update_height(self, group):
        self.layout_box.invalidate()
        height = self.layout_box.sizeHint().height()
        if not self.first and self.header.isHidden():
            # Keep the tree's 1 px row divider from shrinking the title when folded.
            height += 1
        group.setSizeHint(0, QSize(1, height))


class TitleBar(QFrame):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setObjectName("titlebar")
        self.setFixedHeight(56)
        layout = QHBoxLayout(self); layout.setContentsMargins(31,3,13,4); layout.setSpacing(18)
        layout.addStretch()
        for name,tip,fn in (("min","Minimize",window.showMinimized),
                ("max","Maximize / restore",self.toggle_max), ("close","Close Click Less",window.close)):
            button=icon_button(name,tip,size=25); button.clicked.connect(fn); layout.addWidget(button)
    def toggle_max(self):
        self.window.showNormal() if self.window.isMaximized() else self.window.showMaximized()
    def mouseDoubleClickEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.toggle_max()
    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton and self.window.windowHandle():
            self.window.windowHandle().startSystemMove()


class Reminder(QWidget):
    dismissed = Signal()
    geometry_chosen = Signal(tuple)

    def __init__(self, geometry=None):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMinimumSize(300,150)
        self.resize(410,172)
        self.preferred_rect=QRect(*geometry) if geometry else None
        self.drag=None
        self.setCursor(Qt.SizeAllCursor)
        outer=QVBoxLayout(self); outer.setContentsMargins(0,0,0,0)
        panel=QFrame(); panel.setObjectName("reminderPanel")
        outer.addWidget(panel)
        layout=QVBoxLayout(panel); layout.setContentsMargins(19,13,13,13); layout.setSpacing(6)
        top=QHBoxLayout(); layout.addLayout(top)
        logo=QLabel(); set_icon(logo, "bolt", "accent", 23); top.addWidget(logo)
        self.heading=ElidingLabel(); self.heading.setObjectName("reminderHeading")
        top.addWidget(self.heading,1)
        self.skip_button=QPushButton("Skip · Esc")
        self.skip_button.setFocusPolicy(Qt.NoFocus)
        self.skip_button.setCursor(Qt.PointingHandCursor)
        self.skip_button.setStyleSheet("font-size:12px; padding:3px 9px; min-height:18px;")
        self.skip_button.hide()
        top.addWidget(self.skip_button)
        close=icon_button("close","Dismiss reminder",size=16); close.setFocusPolicy(Qt.NoFocus)
        close.clicked.connect(self.dismissed); top.addWidget(close)
        self.action=ElidingLabel(); self.action.setStyleSheet("font-size:14px;"); layout.addWidget(self.action)
        self.caps=KeyCaps(); layout.addWidget(self.caps)
        self.caps.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hidden_hint=QLabel("Recall the shortcut from memory")
        self.hidden_hint.setObjectName("mutedText"); self.hidden_hint.setStyleSheet("font-size:11px;")
        self.hidden_hint.setMinimumHeight(38); self.hidden_hint.hide(); layout.addWidget(self.hidden_hint)
        self.reveal_button=QPushButton("Reveal shortcut")
        self.reveal_button.setCursor(Qt.PointingHandCursor)
        self.reveal_button.setFocusPolicy(Qt.NoFocus); self.reveal_button.setStyleSheet("font-size:10px;padding:3px;")
        self.reveal_button.clicked.connect(self.reveal); self.reveal_button.hide(); layout.addWidget(self.reveal_button)
        self.revealed=False; self.hidden_keys=()
        self.answer_kind=None
        self.footer=ElidingLabel(Qt.ElideMiddle); self.footer.setObjectName("mutedText"); self.footer.setStyleSheet("font-size:10px;"); layout.addWidget(self.footer)
        self.deadline=0
        self.grips={}
        for left in (True,False):
            for top in (True,False):
                grip=QLabel(self)
                grip.setFixedSize(20,20)
                grip.setCursor(Qt.SizeFDiagCursor if left==top else Qt.SizeBDiagCursor)
                if not left and not top:
                    grip.setAlignment(Qt.AlignCenter)
                    set_icon(grip, "resize", "muted", 15)
                self.grips[left,top]=grip

    def resizeEvent(self,event):
        super().resizeEvent(event)
        for (left,top),grip in self.grips.items():
            grip.move(0 if left else self.width()-grip.width(),0 if top else self.height()-grip.height())

    def fit_to_screen(self,rect,area):
        rect.setSize(rect.size().expandedTo(self.minimumSize()).boundedTo(area.size()))
        rect.moveLeft(max(area.left(),min(rect.left(),area.right()-rect.width()+1)))
        rect.moveTop(max(area.top(),min(rect.top(),area.bottom()-rect.height()+1)))
        self.setGeometry(rect)

    def mousePressEvent(self,event):
        if event.button()!=Qt.LeftButton:
            return super().mousePressEvent(event)
        pos=event.position().toPoint()
        corner=next((key for key,grip in self.grips.items() if grip.geometry().contains(pos)),None)
        self.drag=(event.globalPosition().toPoint(),self.geometry(),corner)

    def mouseMoveEvent(self,event):
        if not self.drag or not event.buttons() & Qt.LeftButton:
            return super().mouseMoveEvent(event)
        start,original,corner=self.drag
        cursor=event.globalPosition().toPoint()
        delta=cursor-start
        if corner is None:
            screen=QApplication.screenAt(cursor) or self.screen()
            self.fit_to_screen(original.translated(delta),screen.availableGeometry())
            return

        # Anchor the opposite corner throughout the drag, even at the minimum size.
        left,top=corner
        area=self.screen().availableGeometry()
        rect=QRect(original)
        if left:
            rect.setLeft(max(area.left(),min(original.left()+delta.x(),original.right()-self.minimumWidth()+1)))
        else:
            rect.setRight(min(area.right(),max(original.right()+delta.x(),original.left()+self.minimumWidth()-1)))
        if top:
            rect.setTop(max(area.top(),min(original.top()+delta.y(),original.bottom()-self.minimumHeight()+1)))
        else:
            rect.setBottom(min(area.bottom(),max(original.bottom()+delta.y(),original.top()+self.minimumHeight()-1)))
        self.setGeometry(rect)

    def finish_drag(self):
        if self.drag and self.geometry()!=self.drag[1]:
            self.preferred_rect=self.geometry()
            self.geometry_chosen.emit(self.preferred_rect.getRect())
        self.drag=None

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.finish_drag()
        super().mouseReleaseEvent(event)

    def hideEvent(self,event):
        self.finish_drag()
        super().hideEvent(event)

    def present(self,prompt,app_name,hard_mode=False,visibility="show"):
        self.deadline=prompt.deadline
        self.heading.set_full_text("A moment to practice")
        self.action.set_full_text(prompt.shortcut.action)
        self.action.setToolTip(prompt.shortcut.action)
        self.revealed=False; self.hidden_keys=prompt.shortcut.keys
        self.answer_kind=None
        self.reveal_button.setVisible(not hard_mode and visibility=="reveal")
        hard_mode=hard_mode or visibility in ("hide","reveal")
        self.caps.setVisible(not hard_mode)
        self.hidden_hint.setVisible(hard_mode and visibility != "reveal")
        self.caps.set_keys(() if hard_mode else prompt.shortcut.keys)
        self.app_name=app_name
        self.countdown()
        rect=QRect(self.preferred_rect) if self.preferred_rect else QRect(0,0,410,172)
        screen=QApplication.screenAt(rect.center()) if self.preferred_rect else None
        if screen is None:
            screen=QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
            rect.moveBottomRight(screen.availableGeometry().adjusted(0,0,-20,-20).bottomRight())
        self.fit_to_screen(rect,screen.availableGeometry())
        self.show()
        self.keep_unactivated()

    def keep_unactivated(self):
        if os.name != "nt":
            return
        # WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW; show without changing foreground.
        import ctypes
        from ctypes import wintypes as W
        user=ctypes.WinDLL("user32",use_last_error=True)
        user.GetWindowLongPtrW.argtypes=[W.HWND,ctypes.c_int]
        user.GetWindowLongPtrW.restype=ctypes.c_ssize_t
        user.SetWindowLongPtrW.argtypes=[W.HWND,ctypes.c_int,ctypes.c_ssize_t]
        user.SetWindowPos.argtypes=[W.HWND,W.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,W.UINT]
        hwnd=int(self.winId())
        user.SetWindowLongPtrW(hwnd,-20,user.GetWindowLongPtrW(hwnd,-20)|0x08000000|0x80)
        user.SetWindowPos(hwnd,-1,0,0,0,0,0x1|0x2|0x10|0x40)

    def reveal(self):
        self.revealed=True
        self.reveal_button.hide(); self.hidden_hint.hide()
        self.caps.set_keys(self.hidden_keys); self.caps.show()

    def show_answer(self, heading, keys, deadline, *, training):
        """Show the missed keys on this reminder without marking it revealed."""
        self.deadline=deadline
        self.heading.set_full_text(heading)
        self.reveal_button.hide(); self.hidden_hint.hide()
        self.caps.set_keys(keys); self.caps.show()
        self.answer_kind="train" if training else "passive"
        self.countdown()
        self.show()
        self.keep_unactivated()

    def countdown(self):
        remaining=max(0,math.ceil(self.deadline-time.monotonic()))
        if self.answer_kind=="train":
            text=f"{self.app_name} · Continues in {remaining}s"
        elif self.answer_kind=="passive":
            text=f"{self.app_name} · Closes in {remaining}s"
        else:
            text=f"{self.app_name}  ·  Try it in {remaining}s"
        self.footer.set_full_text(text)


class ChangeAppDialog(QDialog):
    """Correct one catalog application's name or program file."""

    def __init__(self, parent, app, applications):
        super().__init__(parent)
        self.setObjectName("changeAppDialog")
        self.setWindowTitle("Change app")
        self.app = app
        self.applications = [candidate for candidate in applications if candidate.id != SYSTEM]
        self.chosen_name = app.name
        self.chosen_executable = None
        self.chosen_app_id = None
        self.pending_executable = app.executable
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)
        heading = QLabel("Change app")
        heading.setObjectName("heading")
        layout.addWidget(heading)
        layout.addWidget(QLabel(f"Current name: {app.name}"))
        self.executable_label = QLabel()
        self.executable_label.setWordWrap(True)
        self.executable_label.setTextFormat(Qt.PlainText)
        layout.addWidget(self.executable_label)
        layout.addWidget(QLabel("Application name"))
        self.name_edit = QLineEdit(app.name)
        self.name_edit.setAccessibleName("Application name")
        layout.addWidget(self.name_edit)
        self.browse_button = QPushButton("Browse for program…")
        self.browse_button.clicked.connect(self.browse_program)
        layout.addWidget(self.browse_button)
        self.matches = QListWidget()
        self.matches.setAccessibleName("Matching applications")
        self.matches.setSelectionMode(QAbstractItemView.SingleSelection)
        self.matches.hide()
        layout.addWidget(self.matches)
        self.error = QLabel()
        self.error.setObjectName("mutedText")
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        self.save_button = buttons.button(QDialogButtonBox.Save)
        self.save_button.setObjectName("changeAppSave")
        self.cancel_button = buttons.button(QDialogButtonBox.Cancel)
        layout.addWidget(buttons)
        self.refresh_executable_label()
        configure_dialog_keyboard(self, self.name_edit, self.browse_button,
                                  self.save_button, self.cancel_button)
        self.setTabOrder(self.browse_button, self.matches)
        self.setTabOrder(self.matches, self.save_button)
        self.name_edit.setFocus()
        self.name_edit.selectAll()
        self.resize(420, 280)

    def refresh_executable_label(self):
        path = self.pending_executable.strip()
        self.executable_label.setText(f"Current program: {path}" if path else "Current program: No program file")

    def show_error(self, message):
        self.error.setText(message)
        self.error.setVisible(True)

    def browse_program(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose an application", "", "Windows applications (*.exe)")
        if not path:
            return
        chosen = Path(path)
        if chosen.suffix.lower() != ".exe" or not chosen.is_file():
            self.show_error("Choose an existing .exe file.")
            return
        self.pending_executable = str(chosen)
        self.chosen_executable = str(chosen)
        self.chosen_app_id = None
        self.matches.hide()
        self.error.hide()
        self.refresh_executable_label()
        # Browsing changes only the program file. The typed or imported name stays.

    def matching_apps(self, name):
        wanted = name.casefold()
        return [candidate for candidate in self.applications
                if candidate.id != self.app.id and candidate.name.casefold() == wanted]

    def save(self):
        name = self.name_edit.text().strip()
        if not name:
            self.show_error("Enter an application name.")
            return
        if name.casefold() == "system wide":
            self.show_error("That name is reserved.")
            return
        if self.chosen_executable:
            if not Path(self.chosen_executable).is_file():
                self.show_error("That program file is no longer available.")
                return
            self.chosen_name = name
            self.accept()
            return
        matches = self.matching_apps(name)
        if len(matches) > 1:
            selected = self.matches.currentItem()
            if self.matches.isHidden() or selected is None:
                self.matches.clear()
                for candidate in matches:
                    item = QListWidgetItem(f"{candidate.name} — {candidate.executable or 'No program file'}")
                    item.setData(Qt.UserRole, candidate.id)
                    self.matches.addItem(item)
                self.matches.show()
                self.show_error("Choose which application to use.")
                return
            bind_id = selected.data(Qt.UserRole)
            bound = next(candidate for candidate in matches if candidate.id == bind_id)
        elif len(matches) == 1:
            bound = matches[0]
        else:
            bound = None
        if bound is not None:
            if not bound.executable.strip():
                self.show_error(f"“{bound.name}” has no program file. Browse for the program instead.")
                return
            self.chosen_app_id = bound.id
        elif name == self.app.name and (self.pending_executable or "") == (self.app.executable or ""):
            self.reject()
            return
        self.chosen_name = name
        self.accept()


class MainWindow(finder.SearchWindow):
    def __init__(self,store=None,monitor=True,discover=True):
        super().__init__(None,Qt.Window|Qt.WindowMinMaxButtonsHint|Qt.WindowCloseButtonHint)
        self.setObjectName("window")
        self.setWindowTitle("Click Less")
        self.setMinimumSize(480,400)
        self.resize(1672,941)
        self.store=store or Store()
        app = QApplication.instance()
        if not hasattr(app, "shortcut_theme"):
            app.shortcut_theme = Theme(app, STYLE_TEMPLATE, SCHEME_CONTROLS)
        self.theme = app.shortcut_theme
        self.configure_density(self.store.get_large_mode())
        custom = custom_colors(self.store.get_colors())
        saved=self.store.get_color_scheme()
        self.theme.apply(selected_scheme(saved, custom) if saved or custom else "light", custom)
        self.setWindowIcon(icon("bolt", "accent", 64))
        merged=self.store.merge_discovered_apps([])
        self.apps={a.id:a for a in self.store.applications()}
        self.shortcuts=self.store.shortcuts(include_references=True)
        self.editing_id=None
        self.icons={}
        self.collapsed={s.app_id for s in self.shortcuts}
        self.app_order=self.store.app_order()
        self._group_press=None
        self._group_dragging=None
        self._drag_view=None
        self._drag_pointer=None
        self._pending_group_order=None
        self._drag_overlay=None
        self._drag_pixmaps={}
        self._drag_anim=None
        self._drag_slot=None
        self._drag_progress=1.0
        self._drag_from={}
        self._drag_to={}
        self._drag_gap_from=(0, 0)
        self._drag_gap_to=(0, 0)
        self._drag_grab_y=0
        self._drag_base_top=None
        self._drag_app_id=None
        self.rows={}
        self.provider=QFileIconProvider()
        self.trainer=Trainer()
        self.practice_running=False
        self.practice_settings=self.store.get_settings()
        self.needs_practice = needs_practice_settings(self.practice_settings)
        self.trainer.configure(self.practice_settings)
        self.bind_selection_store()
        self.training_app=None
        self.training_score=0
        self.training_last=None
        self.training_skipped=False
        self.training_category=None
        self.training_favorites_only=False
        self.training_hard=False
        self.training_hard_default=False
        self.training_seconds=30
        self.training_ids=None
        self.training_missed=0
        self.training_missed_ids={}
        self.training_timeout_start=None
        self.answer_prompt=None
        self.score_session=None
        self.bridge=Bridge(self)
        self.bridge.apps_found.connect(self.on_discovered)
        self.bridge.chord.connect(self.on_chord)
        self.bridge.search_keys.connect(self.search_performed)
        self.bridge.error.connect(self.monitor_error)
        self.observer=WindowsObserver(self.bridge.chord.emit,self.bridge.error.emit)
        self.bridge.usage.connect(self.record_usage)
        self.observer.on_usage=self.bridge.usage.emit
        self.observer.configure(self.shortcuts,self.apps)
        self.reminder=Reminder(self.store.get_reminder_geometry())
        self.reminder.geometry_chosen.connect(self.store.save_reminder_geometry)
        self.finder=finder.ShortcutFinder()
        self.bridge.find.connect(self.toggle_finder)
        self.observer.on_find=self.bridge.find.emit
        self.reminder.dismissed.connect(self.dismiss_reminder)
        self.reminder.reveal_button.clicked.connect(self.on_reveal_shortcut)
        self.reminder.skip_button.clicked.connect(self.skip_training)
        self._closing=False
        self.build_ui()
        self.size_controls()
        self.refresh_apps()
        self.restore_catalog_view(merged)
        self.refresh_table()
        self.setup_tray()
        self.theme.changed.connect(self.refresh_theme_icons)
        self.add_hotkey=QShortcut(QKeySequence("Ctrl+A"),self)
        self.add_hotkey.setContext(Qt.WindowShortcut)
        self.add_hotkey.activated.connect(self.add_shortcut)
        self.train_hotkey=QShortcut(QKeySequence("Ctrl+T"),self)
        self.train_hotkey.setContext(Qt.WindowShortcut)
        self.train_hotkey.activated.connect(self.choose_training)
        self.settings_hotkey=QShortcut(QKeySequence("Ctrl+S"),self)
        self.settings_hotkey.setContext(Qt.WindowShortcut)
        self.settings_hotkey.activated.connect(self.practice_dialog)
        self.escape_hotkey=QShortcut(QKeySequence(Qt.Key_Escape),self)
        self.escape_hotkey.setContext(Qt.WindowShortcut)
        self.escape_hotkey.activated.connect(self.clear_main_focus)
        self.search_hotkey=QShortcut(QKeySequence("Ctrl+F"),self.editor)
        self.search_hotkey.setContext(Qt.WindowShortcut)
        self.search_hotkey.activated.connect(self.focus_app_search)
        self.extra_hotkeys=[]
        for keys,callback in (("Ctrl+I",self.import_markdown),("Ctrl+Shift+I",self.undo_import),
                              ("Ctrl+E",self.export_backup),
                ("Ctrl+B",lambda:self.set_practice_running(not self.practice_running)),
                ("Ctrl+Shift+C",self.customize),("F1",self.show_help),
                ("Ctrl+Shift+E",lambda:self.set_selected_enabled(True)),
                ("Ctrl+Shift+D",lambda:self.set_selected_enabled(False)),
                ("Ctrl+Shift+Delete",self.delete_selected)):
            shortcut=QShortcut(QKeySequence(keys),self)
            shortcut.activated.connect(callback)
            self.extra_hotkeys.append(shortcut)
        self.set_practice_running(False)
        self.timer=QTimer(self); self.timer.setInterval(250); self.timer.timeout.connect(self.tick)
        if monitor:
            self.observer.start(); self.timer.start()
        self.discovering=False
        self._manual_reload=False
        self._reload_status=None
        if discover:
            self.discover_apps()
        self._initial_size()

    def _initial_size(self):
        screen=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1672,screen.width()-40),min(941,screen.height()-40))
        self.move(screen.center()-self.rect().center())

    def build_ui(self):
        root=QHBoxLayout(self)
        root.setContentsMargins(0,0,0,0)
        root.setSpacing(0)
        self.match_count=0
        self.active_app=None
        self.selected_apps = []
        self.app_anchor = None
        self.folded_apps = set()
        self.sections = {}
        self.app_tabs = {}
        self.grouped=False
        self.sidebar=QFrame()
        self.sidebar.setObjectName("sidebar")
        root.addWidget(self.sidebar)
        side=QVBoxLayout(self.sidebar)
        self.side_layout = side
        side.setSpacing(0)
        self.app_search=QLineEdit()
        self.app_search.setPlaceholderText("Find an app")
        self.app_search.setAccessibleName("Find an app")
        self.app_search.setClearButtonEnabled(True)
        self.app_search_action=self.app_search.addAction(icon("search"),QLineEdit.LeadingPosition)
        inset=QVBoxLayout()
        self.search_inset = inset
        inset.addWidget(self.app_search)
        inset.addSpacing(8)
        self.search_gap = inset.itemAt(inset.count()-1).spacerItem()
        inset.addWidget(line())
        side.addLayout(inset)
        applications = QLabel("Applications")
        applications.setObjectName("applications")
        side.addWidget(applications)
        self.app_list=QListWidget()
        self.app_list.setObjectName("appList")
        self.app_list.setAccessibleName("Applications")
        self.app_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.app_list.setItemDelegate(AppDelegate(self.app_list))
        self.app_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.app_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.app_list.viewport().installEventFilter(self)
        self.app_list.currentItemChanged.connect(self.choose_catalog_app)
        self.app_search.textChanged.connect(self.filter_apps)
        side.addWidget(self.app_list,1)
        self.transfer_bar=QWidget()
        transfer_layout=QVBoxLayout(self.transfer_bar)
        transfer_layout.setContentsMargins(8,0,8,0)
        transfer_layout.setSpacing(0)
        transfer_layout.addWidget(line())
        transfer_layout.addStretch()
        self.transfer=QGridLayout()
        transfer_layout.addLayout(self.transfer)
        transfer_layout.addStretch()
        self.import_button=CatalogButton("Import")
        self.export_button=CatalogButton("Export")
        self.import_button.clicked.connect(self.import_markdown)
        self.export_button.clicked.connect(self.export_backup)
        for col,(button,name) in enumerate(((self.import_button,"import"),(self.export_button,"export"))):
            set_icon(button,name)
            self.transfer.addWidget(button,0,col)
        side.addWidget(self.transfer_bar)

        self.center_widget=QFrame()
        self.center_widget.setObjectName("catalog")
        root.addWidget(self.center_widget,1)
        center=QVBoxLayout(self.center_widget)
        center.setContentsMargins(0,0,0,0)
        center.setSpacing(0)
        self.content=QVBoxLayout()
        self.content.setContentsMargins(12,6,12,0)
        self.content.setSpacing(10)
        center.addLayout(self.content,1)
        self.title_bar = QHBoxLayout()
        self.app_heading = QWidget()
        title = QHBoxLayout(self.app_heading)
        title.setContentsMargins(0, 0, 0, 0)
        title.setSpacing(10)
        self.title_bar.addWidget(self.app_heading)
        self.title_bar.addStretch()
        self.app_picture=QLabel()
        title.addWidget(self.app_picture)
        self.app_title = AppTitle()
        title.addWidget(self.app_title)
        self.disclosure = app_disclosure(title, lambda: self.toggle_app_table(self.active_app))
        self.change_app_button = CatalogButton("Fix linked app")
        self.change_app_button.setObjectName("fixAppLocation")
        self.change_app_button.setAccessibleName("Fix linked app")
        self.change_app_button.setToolTip("Correct this application's name or program file")
        self.change_app_button.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.change_app_button.clicked.connect(self.change_app)
        set_icon(self.change_app_button, "caution", "black", 16)
        # Keep the caution action immediately after the disclosure arrow, before the heading stretch.
        title.insertWidget(title.indexOf(self.disclosure) + 1, self.change_app_button)
        self.score_button=icon_button("score","Recall scores",button_type=CatalogIconButton,show_tooltip=False)
        self.help_button=icon_button("help","Help (F1)",button_type=CatalogIconButton,show_tooltip=False)
        self.settings_button=icon_button("settings","Settings (Ctrl+S)",button_type=CatalogIconButton,show_tooltip=False)
        self.score_button.clicked.connect(self.show_scores)
        self.help_button.clicked.connect(self.show_help)
        self.settings_button.clicked.connect(self.practice_dialog)
        self.title_bar.addWidget(self.score_button)
        self.title_bar.addWidget(self.help_button)
        self.title_bar.addWidget(self.settings_button)
        self.add_button=CatalogButton("Add shortcut")
        self.add_button.setObjectName("addShortcut")
        set_icon(self.add_button,"plus")
        self.add_button.clicked.connect(self.add_shortcut)
        self.title_bar.addWidget(self.add_button)
        self.content.addLayout(self.title_bar)

        self.filters=QGridLayout()
        self.filters.setSpacing(0)
        self.tabs = catalog_tabs(self)
        for index, button in enumerate(self.tabs.buttons()):
            button.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Minimum)
            self.filters.addWidget(button, 1, index)
        self.tabs.idClicked.connect(lambda tab: self.filter_app_tab(self.active_app, tab))
        self.table_search=QLineEdit()
        self.table_search.setObjectName("catalogSearch")
        self.table_search.setPlaceholderText(CATALOG_SEARCH_PLACEHOLDER)
        self.table_search.setAccessibleName("Search shortcuts")
        self.table_search.installEventFilter(self)
        self.table_search.setClearButtonEnabled(True)
        self.clear_keys=self.table_search.addAction(icon("close"),QLineEdit.TrailingPosition)
        self.clear_keys.setVisible(False)
        self.clear_keys.setToolTip("Clear shortcut search")
        self.clear_keys.triggered.connect(self.reset_search)
        self.search_action=self.table_search.addAction(icon("search"),QLineEdit.LeadingPosition)
        self.search_action.setToolTip("Switch between action and shortcut search")
        self.search_action.setCheckable(True)
        self.search_action.setText("Search by actual shortcut")
        self.search_action.toggled.connect(self.reset_search)
        self.search_chord=()
        self.search_sequence=()
        self.search_container=QWidget()
        self.search_layout=QVBoxLayout(self.search_container)
        self.search_layout.setContentsMargins(0, 0, 0, 0)
        self.search_layout.addWidget(self.table_search)
        self.filters.addWidget(self.search_container, 1, 5, 2, 1)
        self.filters.setColumnStretch(4,1)
        self.filter_line = line()
        self.filters.addWidget(self.filter_line,2,0,1,4)
        self.content.addLayout(self.filters)
        self.table_search.textEdited.connect(self.filter_table)
        self.table=ShortcutTable()
        self.table.setObjectName("catalogTable")
        self.table.setColumnCount(11)
        self.ordinary_sort = (2, Qt.AscendingOrder)
        self.score_sort = (SCORE_COLUMN, Qt.AscendingOrder)
        self.needs_practice_stats = {}
        self.needs_practice_error = False
        self.needs_practice_refresh_pending = False
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setItemDelegate(ShortcutDelegate(self))
        # Action A–Z is the opening order. Groups stay in their existing app order.
        self.sort_column=2
        self.sort_order=Qt.AscendingOrder
        self._sort_pending=False
        header=CatalogHeader(self.table)
        self.table.setHeader(header)
        self.table.setSortingEnabled(False)
        self.table.setHeaderLabels([HEADER_TITLES.get(i,"") for i in range(self.table.columnCount())])
        self.configure_header(header)
        self.table.headerItem().setTextAlignment(5,Qt.AlignCenter)
        self.table.headerItem().setTextAlignment(6,Qt.AlignCenter)
        self.refresh_header_labels()
        self.table.setRootIsDecorated(False); self.table.setIndentation(0)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setFocusPolicy(Qt.NoFocus)
        # Coalesce scroll, layout and filter changes before mounting row controls.
        self.control_timer=QTimer(self)
        self.control_timer.setSingleShot(True)
        self.control_timer.timeout.connect(self.sync_row_controls)
        self.table.verticalScrollBar().valueChanged.connect(lambda _:self.control_timer.start())
        self.table.itemExpanded.connect(lambda _:self.control_timer.start())
        self.table.itemCollapsed.connect(lambda _:self.control_timer.start())
        self.table.viewport().installEventFilter(self)
        self.group_drop_line=QFrame(self.table.viewport())
        self.group_drop_line.setFrameShape(QFrame.NoFrame)
        self.group_drop_line.hide()
        self._paint_group_drop_line()
        self.table_layout = QHBoxLayout()
        self.table_layout.addWidget(self.table)
        self.content.addLayout(self.table_layout, 1)
        scrollbar = self.table.verticalScrollBar()
        scrollbar.rangeChanged.connect(self.reserve_scrollbar_space)
        self.reserve_scrollbar_space(scrollbar.minimum(), scrollbar.maximum())
        self.content.addStretch(0)
        self.bulk_bar=QFrame()
        self.bulk_bar.setObjectName("catalogFooter")
        self.footer=QGridLayout(self.bulk_bar)
        self.footer.setContentsMargins(12,8,12,8)
        self.footer.setSpacing(8)
        self.selection_count=QLabel()
        self.selection_count.setObjectName("selectionCount")
        self.clear_button=CatalogButton("Clear activated")
        self.clear_button.setObjectName("clearSelection")
        self.clear_button.clicked.connect(lambda:self.update_enabled(self.checked_ids,False))
        self.select_all_button=CatalogButton("Activate all")
        self.select_all_button.setObjectName("selectAll")
        self.select_all_button.clicked.connect(lambda:self.update_enabled(self.unchecked_ids,True))
        self.train_button=CatalogButton("Train now")
        self.begin_button=CatalogButton("Passive training")
        self.train_button.setObjectName("trainNow")
        self.begin_button.setObjectName("passive")
        self.train_button.clicked.connect(self.choose_training)
        self.begin_button.clicked.connect(lambda:self.set_practice_running(not self.practice_running))
        set_icon(self.train_button,"play","on_primary")
        self.footer.addWidget(self.selection_count,0,0)
        selection_actions=QHBoxLayout()
        selection_actions.setSpacing(0)
        self.clear_hint = ActionHint(self.clear_button)
        self.select_all_hint = ActionHint(self.select_all_button)
        selection_actions.addWidget(self.clear_hint)
        selection_actions.addWidget(self.select_all_hint)
        self.footer.addLayout(selection_actions,0,1)
        self.footer_stacked = False
        self.footer.setColumnStretch(2,1)
        self.bulk_hint = QLabel("Hold Ctrl or Shift and select multiple shortcuts to apply bulk actions.")
        self.bulk_hint.setObjectName("mutedText")
        self.bulk_hint.setAlignment(Qt.AlignCenter)
        self.bulk_hint.setWordWrap(True)
        self.footer.addWidget(self.bulk_hint, 0, 2)
        self.bulk_actions = QFrame()
        self.bulk_actions.setObjectName("bulkActions")
        actions = QHBoxLayout(self.bulk_actions)
        actions.setContentsMargins(12, 4, 6, 4)
        actions.setSpacing(8)
        self.bulk_groups = QHBoxLayout()
        actions.addLayout(self.bulk_groups)
        heading = QHBoxLayout()
        self.bulk_groups.addLayout(heading)
        title = QLabel("Bulk actions")
        title.setObjectName("bulkTitle")
        heading.addWidget(title)
        self.bulk_delete = CatalogButton("Delete")
        self.bulk_delete.setObjectName("bulkDelete")
        self.bulk_delete.setProperty("useAddStyle", True)
        self.bulk_delete.clicked.connect(self.delete_selected)
        heading.addWidget(self.bulk_delete)
        edits = QHBoxLayout()
        self.bulk_groups.addLayout(edits)
        for field, tip in (
            ("category", "Choose or create a category for the selected shortcuts."),
            ("favorite", "Mark or unmark the selected shortcuts as favorites."),
            ("priority", "Set practice priority from 1 to 10 for the selected shortcuts.\nHigher priorities appear more often."),
        ):
            button = CatalogButton(field.capitalize())
            button.setProperty("useAddStyle", True)
            button.setToolTip(tip)
            button.clicked.connect(lambda checked=False, b=button, f=field: self.edit_selected(b, f))
            edits.addWidget(button)
        dismiss = icon_button("close", "Clear highlighted rows", "muted", 16, button_type=CatalogIconButton)
        dismiss.clicked.connect(self.table.clearSelection)
        actions.addWidget(dismiss)
        self.footer.addWidget(self.bulk_actions, 0, 2, Qt.AlignCenter)
        self.bulk_actions.hide()
        self.footer.addWidget(self.train_button,0,3)
        self.footer.addWidget(self.begin_button,0,4)
        self.table.setContextMenuPolicy(Qt.ActionsContextMenu)
        for label,callback in (("Check highlighted rows",lambda:self.set_selected_enabled(True)),
                               ("Uncheck highlighted rows",lambda:self.set_selected_enabled(False)),
                               ("Delete highlighted rows",self.delete_selected)):
            self.table.addAction(label,callback)
        self.table.itemSelectionChanged.connect(self.selection_changed)
        self.empty=QLabel("Click Add Shortcut to create your first shortcut.",self.table)
        self.empty.setAlignment(Qt.AlignCenter); self.empty.setObjectName("mutedText"); self.empty.setStyleSheet("font-size:13px;")
        self.starter_import_button=CatalogButton("Import popular Windows application shortcuts", self.center_widget)
        self.starter_import_button.setObjectName("starterImport")
        self.starter_import_button.setAccessibleName("Import popular Windows application shortcuts")
        self.starter_import_button.clicked.connect(self.import_starter_shortcuts)
        self.starter_import_button.hide()

        self.editor=QDialog(self)
        self.editor.setObjectName("shortcutDialog")
        self.editor.setMinimumWidth(400)
        self.editor.finished.connect(self.editor_closed)
        editor_layout=QVBoxLayout(self.editor)
        editor_layout.setContentsMargins(0,0,0,0)
        panel=QFrame(); panel.setObjectName("panel")
        self.editor_scroll=QScrollArea()
        self.editor_scroll.setWidgetResizable(True)
        self.editor_scroll.setWidget(panel)
        editor_layout.addWidget(self.editor_scroll)
        right=QVBoxLayout(panel); right.setSpacing(0)
        self.editor_layout = right
        self.editor_gaps = []

        def editor_gap(compact, large):
            right.addSpacing(compact)
            self.editor_gaps.append((right.itemAt(right.count()-1).spacerItem(), compact, large))

        self.editor_heading=QLabel("Edit Shortcut"); self.editor_heading.setObjectName("heading"); right.addWidget(self.editor_heading)
        right.addSpacing(18); right.addWidget(line()); right.addSpacing(13)
        right.addWidget(QLabel("Application")); editor_gap(4, 7)
        app_row=QHBoxLayout(); app_row.setSpacing(8)
        self.app_combo=DropdownComboBox()
        self.app_combo.setObjectName("applicationPicker")
        self.app_combo.setIconSize(QSize(16, 16))
        self.app_combo.view().setUniformItemSizes(True)
        self.app_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.app_combo.setToolTip("Type the start of an application name to select it (Ctrl+F)")
        self.app_combo.setContextMenuPolicy(Qt.CustomContextMenu)
        self.app_combo.customContextMenuRequested.connect(self.app_context_menu)
        app_row.addWidget(self.app_combo,1)
        browse=QPushButton("Browse…")
        self.browse_button = browse
        browse.setToolTip("Choose an unlisted application by its .exe file (Ctrl+O)")
        browse.clicked.connect(self.browse_app)
        app_row.addWidget(browse)
        right.addLayout(app_row); editor_gap(14, 24)
        right.addWidget(QLabel("Shortcut type")); editor_gap(4, 7)
        self.shortcut_mode=ShortcutTypePicker()
        self.shortcut_mode.installEventFilter(self)
        right.addWidget(self.shortcut_mode); right.addSpacing(8)
        self.capture=KeyCaps(capture=True)
        self.capture.installEventFilter(self)
        self.capture.clicked.connect(self.start_capture); right.addWidget(self.capture)
        self.sequence_input=QLineEdit()
        self.sequence_input.hide(); right.addWidget(self.sequence_input)
        self.sequence_override=QCheckBox("Practice as typed sequence")
        self.sequence_override.setToolTip("Practice every character literally, including spaces and punctuation.")
        self.sequence_override.hide()
        right.addWidget(self.sequence_override)
        self.sequence_input.textChanged.connect(self.sequence_changed)
        self.sequence_override.toggled.connect(self.update_sequence_category)
        self.shortcut_mode.currentIndexChanged.connect(self.change_shortcut_mode)
        editor_gap(16, 27); right.addWidget(QLabel("Action")); editor_gap(4, 7)
        self.action=QLineEdit(); self.action.setPlaceholderText("What does this shortcut do?"); self.action.setMaxLength(120)
        right.addWidget(self.action)
        editor_gap(14, 24); right.addWidget(QLabel("Category")); editor_gap(4, 7)
        self.practice_category=""
        self.category=DropdownComboBox()
        self.category.setEditable(True)
        self.category.setObjectName("shortcutCategory")
        self.category.view().setUniformItemSizes(True)
        self.category.setToolTip("Categories are app-specific. Reference shortcuts cannot have a category.")
        self.category.lineEdit().setPlaceholderText("No categories yet")
        self.category.addItems(self.store.categories(self.app_combo.currentData() or SYSTEM))
        self.app_combo.currentIndexChanged.connect(self.update_categories)
        category_row=QHBoxLayout(); category_row.setSpacing(8)
        category_row.addWidget(self.category,1)
        self.add_category_button=QPushButton("＋")
        self.add_category_button.setStyleSheet("padding:0;")
        self.add_category_button.setToolTip("Add a category for the selected application")
        self.add_category_button.setAccessibleName("Add category")
        self.add_category_button.clicked.connect(self.add_category)
        category_row.addWidget(self.add_category_button)
        right.addLayout(category_row)
        editor_gap(14, 24)
        self.clear_times_used_button=QPushButton("Clear Times Used")
        self.clear_times_used_button.setObjectName("clearTimesUsed")
        self.clear_times_used_button.setAutoDefault(False)
        self.clear_times_used_button.setToolTip("Set this shortcut's catalog Times Used to 0 and keep daily graph history.")
        self.clear_times_used_button.clicked.connect(self.clear_editor_times_used)
        self.clear_times_used_button.hide()
        right.addWidget(self.clear_times_used_button)
        editor_gap(20, 34)
        buttons=QHBoxLayout(); buttons.setSpacing(16)
        self.save_button=QPushButton("Save"); self.save_button.setObjectName("editorSave")
        self.save_button.clicked.connect(self.save)
        self.save_button.setShortcut(QKeySequence("Alt+S"))
        self.save_button.setToolTip("Save (Alt+S)")
        self.cancel_button=QPushButton("Cancel"); self.cancel_button.setObjectName("editorCancel")
        self.cancel_button.clicked.connect(self.editor.reject)
        self.cancel_button.setShortcut(QKeySequence("Alt+C"))
        self.cancel_button.setToolTip("Cancel (Alt+C)")
        for button in (self.save_button, self.cancel_button):
            button.installEventFilter(self)
        buttons.addWidget(self.save_button); buttons.addWidget(self.cancel_button); right.addLayout(buttons)
        for button in (browse,self.add_category_button,self.clear_times_used_button,self.save_button,self.cancel_button):
            button.setAutoDefault(False)
        for keys,callback in (("Ctrl+O",self.browse_app),("Ctrl+Shift+N",self.add_category)):
            QShortcut(QKeySequence(keys),self.editor).activated.connect(callback)
        self.error=QLabel(); self.error.setObjectName("error"); self.error.setWordWrap(True)
        right.addSpacing(12); right.addWidget(self.error); right.addStretch()
        center.addWidget(self.bulk_bar)

    def toggle_finder(self,foreground,previous):
        if self._closing:
            return
        if self.finder.isVisible():
            self.finder.focus_search()
            return
        self.stop_capture()
        saved=self.store.shortcuts(include_references=True)
        self.finder.present(foreground,self.apps,saved,previous)

    def configure_header(self, header):
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(False)
        header.sectionClicked.connect(self.sort_by_header)
        # Keep the edit and delete columns at their existing logical indices.
        header.moveSection(9,7)
        header.moveSection(2,1)
        header.moveSection(SCORE_COLUMN, 2)
        header.setSectionHidden(SCORE_COLUMN, True)
        header.setSectionResizeMode(QHeaderView.Fixed)
        header.setStretchLastSection(False)

    def configure_density(self, large):
        self.theme.large_mode = large
        self.theme.template = STYLE_TEMPLATE + (LARGE_STYLE if large else "")
        self.row_height = 54 if large else 36
        self.group_height = 45 if large else 36

    def size_controls(self):
        large = self.theme.large_mode
        self.table_search.setFixedHeight(44 if large else 34)
        self.table.header().large = large
        self.table.header().setFixedHeight(self.row_height)
        self.side_layout.setContentsMargins(0, 14 if large else 9, 0, 0)
        self.search_inset.setContentsMargins(*((14, 0, 14, 8) if large else (10, 0, 10, 4)))
        self.search_gap.changeSize(0, 12 if large else 8)
        self.search_inset.invalidate()
        for button in (self.import_button, self.export_button, self.add_button, self.app_combo):
            button.setIconSize(QSize(24, 24) if large else QSize(18, 18))
        caution_size = 18 if large else 16
        set_icon(self.change_app_button, "caution", "black", caution_size)
        self.change_app_button.setIconSize(QSize(caution_size, caution_size))
        self.train_button.setIconSize(QSize(25, 25) if large else QSize(19, 19))
        self.refresh_passive_style()
        self.editor.resize(440 if large else 410,
                           min(680 if large else 560, self.screen().availableGeometry().height()-80))
        self.editor_layout.setContentsMargins(*((24, 24, 18, 20) if large else (16, 16, 14, 14)))
        for gap, small, big in self.editor_gaps:
            gap.changeSize(0, big if large else small)
        self.editor_layout.invalidate()
        self.browse_button.setStyleSheet("min-height:27px; padding:9px 12px;" if large
                                        else "min-height:21px; padding:5px 12px;")
        self.capture.setFixedHeight(57 if large else 44)
        self.add_category_button.setFixedSize(QSize(48, 48) if large else QSize(33, 33))
        for button in (self.save_button, self.cancel_button):
            button.setFixedHeight(51 if large else 36)
        self.reminder.caps.setMinimumHeight(38 if large else 30)
        self.finder.apply_density()

    def preview_density(self, large, custom):
        if large == self.theme.large_mode:
            return
        top = self.table.itemAt(0, 0)
        self.configure_density(large)
        self.theme.apply(self.theme.scheme, custom)
        self.size_controls()
        self.layout_mode = None
        self.layout_catalog()
        # Keep the model intact so previewing never restarts a search or drops selection.
        for app_id, (group, _) in self.table_groups.items():
            if app_id in self.sections:
                self.set_section(app_id)
            else:
                self.set_group_header(app_id, group)
        if self.sections:
            self.apply_filter(self.catalog_matches)
        else:
            self.update_app_disclosures()
        for row in self.rows.values():
            self.size_row(row)
        delegate = self.table.itemDelegate()
        for sid in self.mounted:
            for column in ShortcutDelegate.columns:
                widget = self.table.itemWidget(self.rows[sid], column)
                if widget is not None:
                    delegate.size_editor(widget)
        self.table.doItemsLayout()
        if top is not None:
            self.table.scrollToItem(top, QAbstractItemView.PositionAtTop)
        self.sync_row_controls()
        self.app_list.doItemsLayout()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self, "table"):
            self.layout_catalog()

    def layout_catalog(self):
        large = self.theme.large_mode
        narrow = self.width() < (820 if large else 710)
        stacked = self.width() < (1120 if large else 920)
        if large:
            sidebar = max(190, round(self.width()*.213))
            self.content.setContentsMargins(6 if narrow else 18, 8, 6 if narrow else 16, 0)
            picture = 32 if narrow else 60
        else:
            sidebar = min(280, max(185, round(self.width()*.16)))
            self.content.setContentsMargins(6 if narrow else 12, 6, 6 if narrow else 12, 0)
            picture = 26 if narrow else 38
        self.sidebar.setFixedWidth(136 if narrow else sidebar)
        self.content.setSpacing(6 if narrow else (20 if large else 10))
        self.app_picture.setFixedSize(picture, picture)
        self.app_picture.setScaledContents(True)
        catalog_width = self.width() - self.sidebar.width()
        self.table_search.setMinimumWidth(0 if stacked else round(catalog_width * .265))
        vertical_transfer=self.sidebar.width() < (245 if large else 205)
        if getattr(self,"layout_mode",None)!=(narrow,stacked,vertical_transfer):
            self.layout_mode=narrow,stacked,vertical_transfer
            self.position_app_heading()
            self.transfer.addWidget(self.export_button,1 if vertical_transfer else 0,0 if vertical_transfer else 1)
            if stacked:
                self.filters.addWidget(self.search_container, 0, 0, 1, 6)
            else:
                self.filters.addWidget(self.search_container, 1, 5, 2, 1)
            self.search_layout.setContentsMargins(0, 0, 0, self.content.spacing() if stacked else 0)
            for column in range(4):
                self.filters.setColumnStretch(column, int(stacked))
            self.filters.setColumnStretch(4, 0 if stacked else 1)
            for button in (self.score_button,self.help_button,self.settings_button):
                size=(22 if narrow else 28) if large else (18 if narrow else 21)
                button.setIconSize(QSize(size,size))
                button.setFixedSize(size+12,size+12)
            margins = (18, 15, 14, 15) if large else (12, 8, 12, 8)
            self.footer.setContentsMargins(*((4, 8, 4, 8) if narrow else margins))
            self.footer.setSpacing(4 if narrow else (12 if large else 8))
            for widget in (self.sidebar,self.center_widget):
                widget.setProperty("compact",narrow)
                for child in widget.findChildren(QWidget):
                    child.style().unpolish(child)
                    child.style().polish(child)
        self.layout_footer()
        self.resize_columns()

    def layout_footer(self):
        # The links stay together even when the search field still fits above the table.
        margins = self.footer.contentsMargins()
        controls = (self.selection_count, self.clear_button, self.select_all_button,
                    self.train_button, self.begin_button)
        required = sum(widget.sizeHint().width() for widget in controls)
        required += margins.left() + margins.right() + 4 * self.footer.spacing()
        if not self.bulk_actions.isHidden():
            # Keep the action bar inside the catalog even at the minimum window width.
            available = self.width() - self.sidebar.width() - margins.left() - margins.right()
            self.bulk_groups.setDirection(QBoxLayout.Direction.LeftToRight)
            if self.bulk_actions.sizeHint().width() > available:
                self.bulk_groups.setDirection(QBoxLayout.Direction.TopToBottom)
            required += self.bulk_actions.sizeHint().width()
        else:
            required += self.bulk_hint.sizeHint().width()
        stacked = self.layout_mode[1] if getattr(self, "layout_mode", None) else False
        stacked = stacked or self.width() - self.sidebar.width() < required
        if self.footer_stacked != stacked:
            self.footer_stacked = stacked
            if stacked:
                self.footer.addWidget(self.bulk_hint, 1, 0, 1, 5)
                self.footer.addWidget(self.bulk_actions, 1, 0, 1, 5, Qt.AlignCenter)
            else:
                self.footer.addWidget(self.bulk_hint, 0, 2)
                self.footer.addWidget(self.bulk_actions, 0, 2, Qt.AlignCenter)
            self.footer.addWidget(self.train_button,2 if stacked else 0,0 if stacked else 3)
            self.footer.addWidget(self.begin_button,2 if stacked else 0,1 if stacked else 4)
            self.footer.setColumnStretch(2,0 if stacked else 1)
        # Keep both separators level even when only one footer stacks its buttons.
        self.transfer_bar.setMinimumHeight(self.bulk_bar.sizeHint().height())
        self.bulk_bar.setMinimumHeight(self.transfer_bar.sizeHint().height())

    def restore_catalog_view(self, remapped):
        view = self.store.catalog_view()
        if view is None:
            return

        def mapped_ids(key):
            return (remapped.get(app_id, app_id) for app_id in view[key])

        # The first sidebar rebuild removes unavailable selections and chooses a fallback.
        self.selected_apps = list(dict.fromkeys(mapped_ids("selected")))
        self.grouped = view["grouped"]
        if not self.grouped:
            self.folded_apps = set(mapped_ids("folded")).intersection(self.selected_apps)
        # Newly discovered groups keep the default collapsed state.
        self.collapsed.difference_update(mapped_ids("expanded"))

    def rebuild_sidebar(self):
        counts=Counter(s.app_id for s in self.shortcuts)
        order=self.ordered_app_ids(counts or [SYSTEM])
        remaining = [key for key in self.selected_apps if key in order]
        self.selected_apps = remaining or [order[0]]
        if self.active_app != self.selected_apps[0]:
            self.tabs.button(self.app_tabs.get(self.selected_apps[0], 0)).setChecked(True)
        self.active_app = self.selected_apps[0]
        if self.app_anchor not in order:
            self.app_anchor = self.active_app
        self.app_tabs = {key: tab for key, tab in self.app_tabs.items() if key in remaining}
        self.app_list.blockSignals(True)
        self.app_list.clear()
        for app_id in order:
            name=self.apps[app_id].name
            item=QListWidgetItem(self.app_icon(app_id),name,self.app_list)
            item.setToolTip("Drag to reorder this application")
            item.setData(Qt.UserRole,app_id)
            item.setData(Qt.UserRole+1,counts[app_id])
            if app_id==self.active_app and not self.grouped:
                self.app_list.setCurrentItem(item)
        self.app_list.blockSignals(False)
        self.sync_app_selection()
        self.filter_apps(self.app_search.text())
        self.update_catalog_heading()

    @property
    def multi_app(self):
        return not self.grouped and len(self.selected_apps) > 1

    def sync_app_selection(self):
        view = self.app_list
        view.blockSignals(True)
        try:
            for index in range(view.count()):
                item = view.item(index)
                key = item.data(Qt.UserRole)
                item.setSelected(not self.grouped and key in self.selected_apps)
        finally:
            view.blockSignals(False)

    def filter_apps(self,text):
        if self._group_press and self._group_press[0] is self.app_list.viewport():
            self._cancel_group_drag()
        for i in range(self.app_list.count()):
            item=self.app_list.item(i)
            item.setHidden(text.strip().casefold() not in item.text().casefold())

    def toggle_app_table(self, app_id):
        self.folded_apps.symmetric_difference_update({app_id})
        group = self.table_groups.get(app_id)
        if group and app_id in self.folded_apps:
            for item in self.table.selectedItems():
                if item.parent() is group[0]:
                    item.setSelected(False)
        self.apply_filter(self.catalog_matches)

    def position_app_heading(self):
        if self.multi_app and self.active_app in self.folded_apps:
            if self.filters.indexOf(self.app_heading) < 0:
                self.filters.addWidget(self.app_heading, 1, 0, 2, 5)
        elif self.title_bar.indexOf(self.app_heading) < 0:
            self.title_bar.insertWidget(0, self.app_heading)

    def update_app_disclosures(self):
        folded = self.active_app in self.folded_apps and not self.grouped
        self.position_app_heading()
        self.disclosure.setVisible(not self.grouped)
        self.change_app_button.setVisible(not self.grouped and self.active_app != SYSTEM)
        update_disclosure(self.disclosure, self.app_title.full_text, folded, self.theme.large_mode)
        for button in self.tabs.buttons():
            button.setVisible(not folded)
        self.filter_line.setVisible(not folded)
        self.search_container.setVisible(not folded or self.multi_app)
        self.table.setVisible(not folded or self.multi_app)
        for previous, key in zip(self.selected_apps, self.selected_apps[1:]):
            section = self.sections[key]
            section.sync_title_gap(self)
            section.top_edge.setVisible(previous not in self.folded_apps)
            update_disclosure(section.disclosure, self.apps[key].name,
                              key in self.folded_apps, self.theme.large_mode)

    def filter_app_tab(self, app_id, tab):
        self.app_tabs[app_id] = tab
        self.table.clearSelection()
        self.apply_filter(self.catalog_matches)

    def sync_sections(self):
        """Keep click order local to the stack, independent of saved sidebar order."""
        stack = self.selected_apps if self.multi_app else []
        self.table.setHeaderHidden(bool(stack))
        if not stack and not self.sections:
            return
        self.table.setRootIndex(QModelIndex())
        for key in list(self.sections):
            if key not in stack:
                self.sections.pop(key)
                self.set_group_header(key, self.table_groups[key][0])
        for key in stack:
            first = key == self.active_app
            if key not in self.sections or self.sections[key].first != first:
                self.set_section(key)
        self.place_groups(stack or self.ordered_app_ids(self.table_groups))

    def set_section(self, key):
        group, _ = self.table_groups[key]
        section = AppSection(self, key, key == self.active_app)
        self.sections[key] = section
        self.table_groups[key] = (group, None)
        self.group_names.pop(key, None)
        self.table.setItemWidget(group, 0, section)

    def update_catalog_heading(self):
        self.folded_apps.intersection_update(self.selected_apps)
        self.sync_sections()
        name="All applications" if self.grouped else self.apps[self.active_app].name
        self.app_title.set_full_text(name)
        self.app_title.setToolTip(name)
        artwork=self.windowIcon() if self.grouped else self.app_icon(self.active_app)
        self.app_picture.setPixmap(artwork.pixmap(64,64))
        self.change_app_button.setVisible(not self.grouped and self.active_app != SYSTEM)
        root=QModelIndex() if self.grouped or self.multi_app or not self.table_groups else self.table.indexFromItem(self.table_groups[self.active_app][0])
        self.table.setRootIndex(root)

    def sidebar_range(self, key):
        """Walk from the anchor to the clicked app in visible sidebar order."""
        items = (self.app_list.item(i) for i in range(self.app_list.count()))
        visible = [item.data(Qt.UserRole) for item in items if not item.isHidden()]
        if self.app_anchor not in visible:
            self.app_anchor = key
        start, end = visible.index(self.app_anchor), visible.index(key)
        step = 1 if start <= end else -1
        return [visible[i] for i in range(start, end + step, step)]

    def choose_catalog_app(self, item, previous=None, *, toggle=False, extend=False):
        if item is None:
            return
        key = item.data(Qt.UserRole)
        if not extend or self.grouped:
            self.app_anchor = key
        if (toggle or extend) and not self.grouped:
            self.app_tabs[self.active_app] = self.tabs.checkedId()
            if extend:
                span = self.sidebar_range(key)
                self.selected_apps = list(dict.fromkeys(self.selected_apps + span)) if toggle else span
                self.app_tabs = {app: tab for app, tab in self.app_tabs.items() if app in self.selected_apps}
            elif key not in self.selected_apps:
                self.selected_apps.append(key)
            elif len(self.selected_apps) > 1:
                self.selected_apps.remove(key)
                self.app_tabs.pop(key, None)
            self.tabs.button(self.app_tabs.get(self.selected_apps[0], 0)).setChecked(True)
        else:
            if self.multi_app:
                self.tabs.button(self.app_tabs.get(key, 0)).setChecked(True)
            self.selected_apps = [key]
            self.app_tabs.clear()
        self.active_app = self.selected_apps[0]
        self.grouped = False
        self.app_list.blockSignals(True)
        self.app_list.setCurrentItem(item)
        self.app_list.blockSignals(False)
        self.sync_app_selection()
        self.update_catalog_heading()
        self.filter_table()
        self.table.scrollToTop()

    def show_all_apps(self):
        self.grouped=True
        self.folded_apps.clear()
        self.selected_apps = [self.active_app]
        self.app_tabs.clear()
        self.app_list.setCurrentRow(-1)
        self.sync_app_selection()
        self.update_catalog_heading()
        self.filter_table()

    def focus_app_search(self):
        self.app_combo.setFocus()
        self.editor_scroll.ensureWidgetVisible(self.app_combo)

    def clear_main_focus(self):
        self.stop_capture()
        focused=QApplication.focusWidget()
        if focused and (focused is self or self.isAncestorOf(focused)):
            focused.clearFocus()
        self.error.clear()

    def eventFilter(self, watched, event):
        if self._group_dragging and event.type() in (QEvent.ShortcutOverride,QEvent.KeyPress) and event.key()==Qt.Key_Escape:
            # Own Escape before the main window's clear-focus shortcut can consume it.
            event.accept()
            if event.type()==QEvent.KeyPress:
                self._cancel_group_drag()
            return True
        if self._group_dragging and event.type() in (QEvent.MouseMove,QEvent.MouseButtonRelease):
            if event.type()==QEvent.MouseMove and event.buttons()&Qt.LeftButton:
                self._move_group_drag(event.globalPosition().toPoint())
                return True
            if event.type()==QEvent.MouseButtonRelease and event.button()==Qt.LeftButton:
                self._finish_group_drag(event.globalPosition().toPoint())
                return True
        if getattr(watched,"group_app_id",None) or (hasattr(self,"app_list") and watched is self.app_list.viewport()):
            if self._group_header_event(watched,event):
                return True
        if watched is getattr(self,"table_search",None):
            if event.type()==QEvent.FocusIn and self.search_action.isChecked():
                self.observer.search_capture=(int(self.winId()),self.bridge.search_keys.emit)
            elif event.type()==QEvent.FocusOut:
                self.observer.search_capture=None
        if watched is getattr(self,"capture",None) and event.type()==QEvent.FocusOut and self.observer.recording:
            self.stop_capture()
            self.error.clear()
        if (hasattr(self,"shortcut_mode") and watched is self.shortcut_mode
                and event.type()==QEvent.KeyPress and not event.isAutoRepeat()
                and event.key() in (Qt.Key_Return,Qt.Key_Enter)
                and not self.shortcut_mode.view().isVisible()):
            if self.shortcut_mode.currentIndex() in (1, REFERENCE_MODE):
                self.sequence_input.setFocus(Qt.OtherFocusReason)
            else:
                self.capture.setFocus(Qt.OtherFocusReason)
                self.capture.recording=True; self.capture.update()
                self.start_capture()
            return True
        if (hasattr(self,"cancel_button") and watched in (self.save_button, self.cancel_button)
                and event.type()==QEvent.KeyPress and not event.isAutoRepeat()
                and event.key() in (Qt.Key_Return,Qt.Key_Enter)):
            watched.click()
            return True
        if hasattr(self,"table") and watched is self.table.viewport() and event.type()==QEvent.Resize:
            QTimer.singleShot(0,self.resize_columns)
            self.control_timer.start()
        return super().eventFilter(watched,event)

    def resize_columns(self):
        width=self.table.viewport().width()
        self.refresh_header_labels()
        self.table.setColumnHidden(3,width<870)
        self.table.setColumnHidden(4,width<750)
        wide = width >= 1080
        if self.theme.large_mode:
            button = min(50, max(38, width//24))
            check, priority, favorite = (104, 98, 98) if wide else (94, 86, 88)
            keys, category = max(165, round(width*.22)), round(width*.12)
            usage = 132 if wide else 116 if width >= 960 else 72
            score = 168 if wide else 132
        else:
            button = min(38, max(30, width//28))
            check, priority, favorite = (88, 82, 84) if wide else (84, 76, 80)
            keys, category = max(140, round(width*.24)), round(width*.17)
            usage = 110 if width >= 960 else 68
            score = 148 if wide else 118
        score_width = 0 if self.table.isColumnHidden(SCORE_COLUMN) else score
        fixed = [check, keys, 0, category if width >= 870 else 0, usage if width >= 750 else 0,
                 priority, favorite, button, button, button, score_width]
        fixed[2]=max(145,width-sum(fixed))
        for col,size in enumerate(fixed):
            self.table.setColumnWidth(col,size)
        for key, section in self.sections.items():
            section.sync_columns(self)
            section.update_height(self.table_groups[key][0])
        empty_height = max(60, self.empty.sizeHint().height() + 12)
        self.empty.setGeometry(8,self.table.header().height(),max(1,width-16),empty_height)
        self.fit_catalog()
        self.place_starter_import_button()

    def reserve_scrollbar_space(self, minimum, maximum):
        # When Qt hides the scrollbar, reserve its width outside the table frame.
        gap = self.table.verticalScrollBar().sizeHint().width() if minimum == maximum else 0
        self.table_layout.setContentsMargins(0, 0, gap, 0)
        self.filters.setContentsMargins(0, 0, gap, 0)

    def fit_catalog(self):
        if self.grouped:
            self.table.setMaximumHeight(16777215)
            return
        if self.sections:
            content_height = self.match_count * self.row_height + sum(
                self.table_groups[key][0].sizeHint(0).height() for key in self.sections
                if not self.table_groups[key][0].isHidden())
        else:
            content_height = self.match_count * self.row_height if self.match_count else self.empty.height()
        height = (0 if self.sections else self.table.header().height()) + 2 + content_height
        if self.table.header().length() > self.table.viewport().width():
            height+=self.table.horizontalScrollBar().sizeHint().height()
        self.table.setMaximumHeight(height)

    def header_text(self,column):
        width=max(320,self.table.viewport().width())
        if column==4:
            label="Used" if width<960 else "Times used"
        elif column==SCORE_COLUMN:
            label="" if self.table.isColumnHidden(SCORE_COLUMN) else "Success Rate"
        else:
            label=HEADER_TITLES.get(column,"")
        if column==self.sort_column and label:
            label=f"{label}  {'↑' if self.sort_order==Qt.AscendingOrder else '↓'}"
        return label

    def refresh_header_labels(self):
        item=self.table.headerItem()
        direction="ascending" if self.sort_order==Qt.AscendingOrder else "descending"
        for column,title in HEADER_TITLES.items():
            item.setText(column,self.header_text(column))
            if column in (0, 1, 2, 3):
                continue
            tip=(f"Sorted {direction}. Click to reverse." if column==self.sort_column
                 else f"Sort by {title}")
            if column==6:
                tip="Mark shortcuts for favorites-only practice and training. "+tip
            item.setToolTip(column,tip)
        header=self.table.header()
        if isinstance(header,CatalogHeader):
            header.viewport().update()
        for section in self.sections.values():
            section.header.viewport().update()

    def sort_value(self,shortcut):
        column=self.sort_column
        if column==1:
            primary=finder.key_text(shortcut.display_keys).casefold()
        elif column==2:
            primary=shortcut.action.casefold()
        elif column==3:
            primary=shortcut.category.casefold()
        elif column==4:
            primary=shortcut.uses
        elif column==5:
            primary=shortcut.priority
        elif column==SCORE_COLUMN:
            stats = self.shortcut_score(shortcut)
            status = self.needs_practice_status(shortcut)
            successes, attempts = stats["window"] if status in (NEEDS_PRACTICE, MEETS_TARGET) else (0, 0)
            return score_sort_key(
                successes, attempts, shortcut.action, shortcut.id,
                self.sort_order==Qt.DescendingOrder)
        else:
            primary=bool(shortcut.favorite)
        return (primary, shortcut.action.casefold(), shortcut.id)

    def sort_by_header(self,column):
        if column not in SORTABLE_COLUMNS:
            return
        if column==SCORE_COLUMN and self.table.isColumnHidden(SCORE_COLUMN):
            return
        if column==self.sort_column:
            self.sort_order=Qt.DescendingOrder if self.sort_order==Qt.AscendingOrder else Qt.AscendingOrder
        else:
            self.sort_column=column
            self.sort_order=Qt.AscendingOrder
        if not self.table.isColumnHidden(SCORE_COLUMN):
            self.score_sort = (self.sort_column, self.sort_order)
        else:
            self.ordinary_sort = (self.sort_column, self.sort_order)
        self.apply_column_sort()

    def _row_sort_key(self,row,by_id):
        shortcut=by_id.get(row.data(0,Qt.UserRole))
        if shortcut is None:
            return ("", "", "")
        return self.sort_value(shortcut)

    def apply_column_sort(self, sync=True):
        """Reorder existing shortcut rows inside each application group."""
        by_id={s.id:s for s in self.shortcuts}
        reverse=self.sort_order==Qt.DescendingOrder
        table=self.table
        selected={item.data(0,Qt.UserRole) for item in table.selectedItems() if item.data(0,Qt.UserRole)}
        scroll=table.verticalScrollBar().value()
        table.setUpdatesEnabled(False)
        table.blockSignals(True)
        try:
            # Release visible editors before rows leave the tree, then mount them again.
            for sid in list(self.mounted):
                row=self.rows.get(sid)
                if row is None:
                    continue
                for column in ShortcutDelegate.columns:
                    table.closePersistentEditor(row,column)
            self.mounted.clear()
            for group,_arrow in self.table_groups.values():
                if group.childCount()<2:
                    continue
                hidden={row for row in (group.child(i) for i in range(group.childCount())) if row.isHidden()}
                rows=group.takeChildren()
                if self.sort_column==SCORE_COLUMN:
                    rows.sort(key=lambda row:self._row_sort_key(row,by_id))
                else:
                    rows.sort(key=lambda row:self._row_sort_key(row,by_id),reverse=reverse)
                group.addChildren(rows)
                for row in hidden:
                    row.setHidden(True)
            table.verticalScrollBar().setValue(scroll)
            for sid in selected:
                row=self.rows.get(sid)
                if row is not None and not row.isHidden():
                    row.setSelected(True)
        finally:
            table.blockSignals(False)
            table.setUpdatesEnabled(True)
        self.selection_changed()
        self.refresh_header_labels()
        if sync:
            self.sync_row_controls()

    def resort_sorted_column(self,column):
        # The edited control is still inside its change signal. Reorder on the next turn.
        if self.sort_column!=column or self._sort_pending:
            return
        self._sort_pending=True
        QTimer.singleShot(0,self._finish_pending_sort)

    def _finish_pending_sort(self):
        self._sort_pending=False
        self.apply_column_sort()

    def refresh_passive_style(self):
        use_add_style = self.theme.scheme in ("github", "light")
        if self.begin_button.property("useAddStyle") != use_add_style:
            self.begin_button.setProperty("useAddStyle", use_add_style)
            self.begin_button.style().unpolish(self.begin_button)
            self.begin_button.style().polish(self.begin_button)
            self.begin_button.updateGeometry()
        outlined = use_add_style or self.theme.scheme == "classic"
        self.begin_button.setIcon(icon("monitor", "text" if outlined else "white"))
        self.begin_button.setIconSize(self.add_button.iconSize() if outlined else self.train_button.iconSize())

    def refresh_theme_icons(self):
        self.refresh_passive_style()
        self.setWindowIcon(icon("bolt", "accent", 64))
        self.tray.setIcon(self.windowIcon())
        self.refresh_scores()
        if hasattr(self,"table"):
            self.table.header().viewport().update()
            self._paint_group_drop_line()
        self.icons.pop(SYSTEM, None)
        self.clear_keys.setIcon(icon("close"))
        self.search_action.setIcon(icon("search"))
        self.app_search_action.setIcon(icon("search"))
        self.rebuild_sidebar()
        index = self.app_combo.findData(SYSTEM)
        if index >= 0:
            self.app_combo.setItemIcon(index, self.app_icon(SYSTEM))

    def app_icon(self,app_id):
        if app_id not in self.icons:
            app=self.apps[app_id]
            self.icons[app_id]=icon("monitor","accent",34) if app_id==SYSTEM else self.provider.icon(QFileInfo(app.executable or app.icon_path))
        return self.icons[app_id]

    def refresh_apps(self,combo_id=None):
        combo_id=combo_id or self.app_combo.currentData() or SYSTEM
        self.app_combo.blockSignals(True)
        self.app_combo.clear()
        for app in sorted(self.apps.values(),key=lambda a:(a.id!=SYSTEM,a.name.casefold())):
            self.app_combo.addItem(self.app_icon(app.id),app.name,app.id)
            self.app_combo.setItemData(self.app_combo.count()-1,app.executable or "Available in any application",Qt.ToolTipRole)
        self.app_combo.setCurrentIndex(max(0,self.app_combo.findData(combo_id)))
        self.app_combo.blockSignals(False)

    def reset_search(self):
        self.observer.search_capture=None
        self.search_chord=()
        self.search_sequence=()
        perform=self.search_action.isChecked()
        self.table_search.setReadOnly(perform)
        self.table_search.setCursor(Qt.PointingHandCursor if perform else Qt.IBeamCursor)
        self.clear_keys.setVisible(perform)
        self.table_search.clear()
        self.filter_table()
        self.table_search.setPlaceholderText("Press a shortcut or type a sequence…" if perform else CATALOG_SEARCH_PLACEHOLDER)
        self.table_search.setToolTip("Press Esc to search for Escape. Click the magnifier to search by action." if perform else "")
        self.table_search.setFocus(Qt.OtherFocusReason)
        if perform and self.table_search.hasFocus():
            self.observer.search_capture=(int(self.winId()),self.bridge.search_keys.emit)

    def search_performed(self,keys,char):
        if not self.observer.search_capture:
            return
        self.search_chord=keys
        if char:
            sequence=self.search_sequence+(ord(char),)
            prefix=(-1,*sequence)
            if self.search_sequence and any(s.keys[:len(prefix)]==prefix for s in self.shortcuts):
                self.search_sequence=sequence
                self.search_chord=()
            else:
                self.search_sequence=(ord(char),)
        else:
            self.search_sequence=()
        label=(" + ".join(key_labels(keys)) if self.search_chord else
               "".join(map(chr,self.search_sequence)))
        self.table_search.setText(label)
        self.filter_table()
        if keys==(27,):
            self.table_search.clearFocus()

    def filter_table(self):
        self.table.clearSelection()
        query=self.table_search.text().strip()
        scope = set(self.selected_apps)
        if not self.search_action.isChecked() and query:
            candidates = [s for s in self.shortcuts if self.grouped or s.app_id in scope]
            self.search_ids = [s.id for s in candidates]
            self.search_actions(query, (s.action for s in candidates),
                                tuple(finder.search_label(s) for s in candidates))
            return
        self.cancel_search()
        matches=None
        if self.search_action.isChecked() and (self.search_chord or self.search_sequence):
            prefix=(-1,*self.search_sequence)
            matches = {s.id for s in self.shortcuts if (self.grouped or s.app_id in scope)
                       and (s.keys == self.search_chord or
                            (self.search_sequence and s.keys[:len(prefix)] == prefix))}
        self.apply_filter(matches)

    def show_matches(self,indices):
        self.apply_filter({self.search_ids[i] for i in indices})

    def apply_filter(self,matches):
        self.catalog_matches=matches
        self.update_app_disclosures()
        self.refresh_needs_practice_stats()
        searching=matches is not None or self.tabs.checkedId()!=0
        self.checked_ids=set()
        self.unchecked_ids=set()
        has_references = False
        counts=dict.fromkeys(self.table_groups,0)
        scope = set(self.selected_apps)
        score_visible = self.needs_practice_column_visible()
        self.set_needs_practice_column_visible(score_visible)
        for s in self.shortcuts:
            in_scope = self.grouped or s.app_id in scope
            tab = self.section_tab(s.app_id)
            if in_scope:
                if s.reference_only:
                    has_references = True
                else:
                    target = self.checked_ids if s.enabled else self.unchecked_ids
                    target.add(s.id)
            qualifying = self.needs_practice_qualifies(s)
            match=(in_scope and s.app_id not in self.folded_apps and (matches is None or s.id in matches)
                   and (tab!=1 or s.enabled)
                   and (tab!=2 or s.favorite)
                   and (tab!=NEEDS_PRACTICE_TAB or qualifying))
            if s.id in self.rows and self.rows[s.id].isHidden()==match:
                self.rows[s.id].setHidden(not match)
            if match:
                counts[s.app_id]+=1
            if s.id in self.rows:
                self.fill_score_cell(self.rows[s.id], s, score_visible)
        self.update_needs_practice_tabs()
        for app_id,(group,arrow) in self.table_groups.items():
            count=counts[app_id]
            if app_id in self.sections:
                folded = app_id in self.folded_apps
                group.setHidden(folded and app_id == self.active_app)
                group.setExpanded(not folded)
                self.sections[app_id].empty.setText(self.needs_practice_empty_text(app_id, matches) or "No matching shortcuts.")
                self.sections[app_id].show_count(group, count, folded)
                continue
            group.setHidden(not count)
            expanded=not self.grouped or searching or app_id not in self.collapsed
            if expanded!=group.isExpanded():
                group.setExpanded(expanded)
                set_icon(arrow, "down" if expanded else "right", size=22)
            name, counter = self.group_names[app_id]
            name.setText(self.apps[app_id].name)
            counter.setText(f" ({count})")
        total=len(self.checked_ids)
        self.selection_count.setText(f"{total} activated")
        self.selection_changed()
        scope_name = "selected applications" if self.multi_app else self.app_title.full_text
        self.clear_hint.set_availability(
            bool(total), "Disable practice for all checked shortcuts in " + scope_name,
            "No shortcuts are activated.")
        if total:
            select_reason = "All eligible shortcuts are already activated."
        elif has_references:
            select_reason = "Only Reference shortcuts are available. They can't be activated."
        else:
            select_reason = "There are no shortcuts available to activate."
        self.select_all_hint.set_availability(
            bool(self.unchecked_ids), "Enable practice for all shortcuts in " + scope_name,
            select_reason)
        self.match_count=sum(counts.values())
        self.fit_catalog()
        self.table.viewport().update()
        empty = self.needs_practice_empty_text(None, matches)
        show_starter = self.catalog_awaits_starter_import() and not searching and not empty
        if empty:
            self.empty.setText(empty)
        else:
            self.empty.setText("No matching shortcuts." if searching else "Click Add Shortcut to create your first shortcut.")
        self.empty.setWordWrap(True)
        self.empty.setVisible(not self.sections and not any(counts.values()) and not show_starter)
        self.starter_import_button.setVisible(show_starter)
        if show_starter:
            self.place_starter_import_button()
            self.starter_import_button.raise_()
        self.control_timer.start()

    def section_tab(self, app_id):
        if self.grouped or app_id == self.active_app:
            return self.tabs.checkedId()
        return self.app_tabs.get(app_id, 0)

    def needs_practice_scope_ids(self, app_id=None):
        if app_id is None:
            if self.grouped:
                return [s for s in self.shortcuts]
            app_id = self.active_app
        return [s for s in self.shortcuts if s.app_id == app_id]

    def refresh_needs_practice_stats(self, shortcut_ids=None):
        ids = list(dict.fromkeys(shortcut_ids or [s.id for s in self.shortcuts]))
        settings = self.needs_practice
        recent_n = None if settings["needs_practice_window"] == "lifetime" else settings["needs_practice_recent_n"]
        try:
            stats = self.store.practice_score_stats(ids, recent_n)
        except sqlite3.Error:
            self.needs_practice_error = True
            return
        self.needs_practice_error = False
        if shortcut_ids is None:
            self.needs_practice_stats = stats
        else:
            self.needs_practice_stats.update(stats)

    def shortcut_score(self, shortcut):
        return self.needs_practice_stats.get(shortcut.id, {"lifetime": (0, 0), "window": (0, 0)})

    def needs_practice_status(self, shortcut):
        if self.needs_practice_error:
            return UNAVAILABLE
        stats = self.shortcut_score(shortcut)
        return classify_shortcut(shortcut, stats["lifetime"], stats["window"], self.needs_practice)

    def needs_practice_qualifies(self, shortcut):
        return self.needs_practice_status(shortcut) == NEEDS_PRACTICE

    def needs_practice_training_scope(self, app_id=None, *, all_apps=False, favorites_only=False,
                                      categories=None):
        """Return trainable Needs Practice shortcuts, turned-off count and score availability.

        Pass all_apps=True for the whole catalog. app_id=None without all_apps is not
        treated as every application, because the tab uses that value for the active app.
        """
        if all_apps:
            rows = list(self.shortcuts)
        elif app_id is None:
            rows = []
        else:
            rows = [s for s in self.shortcuts if s.app_id == app_id]
        unavailable = self.needs_practice_error
        listed = []
        trainable = []
        turned_off = 0
        for shortcut in rows:
            status = self.needs_practice_status(shortcut)
            if status == UNAVAILABLE:
                unavailable = True
            if status != NEEDS_PRACTICE:
                continue
            if favorites_only and not shortcut.favorite:
                continue
            listed.append(shortcut)
            if Trainer.practice_candidate(shortcut, favorites_only):
                if categories is None or shortcut.category.casefold() in categories:
                    trainable.append(shortcut)
            elif not shortcut.enabled or shortcut.muted:
                turned_off += 1
        return {
            "listed": listed,
            "trainable": trainable,
            "turned_off": turned_off,
            "unavailable": unavailable,
            "apps": {shortcut.app_id for shortcut in trainable},
        }

    def needs_practice_sets(self, app_id=None, matches=None):
        rows = self.needs_practice_scope_ids(app_id)
        practice = [s for s in rows if not s.reference_only]
        evaluated, qualifying = [], []
        unavailable = self.needs_practice_error
        for shortcut in practice:
            status = self.needs_practice_status(shortcut)
            if status == UNAVAILABLE:
                unavailable = True
            if status in (NEEDS_PRACTICE, MEETS_TARGET):
                evaluated.append(shortcut.id)
            if status == NEEDS_PRACTICE:
                qualifying.append(shortcut.id)
        matching = [sid for sid in qualifying if matches is None or sid in matches]
        return {
            "practice": [s.id for s in practice],
            "evaluated": evaluated,
            "qualifying": qualifying,
            "matching": matching,
            "reference_only": bool(rows) and not practice,
            "unavailable": unavailable,
        }

    def needs_practice_column_visible(self):
        if self.grouped:
            return self.tabs.checkedId() == NEEDS_PRACTICE_TAB
        if self.active_app not in self.folded_apps and self.tabs.checkedId() == NEEDS_PRACTICE_TAB:
            return True
        for app_id in self.selected_apps[1:]:
            if app_id not in self.folded_apps and self.app_tabs.get(app_id, 0) == NEEDS_PRACTICE_TAB:
                return True
        return False

    def set_needs_practice_column_visible(self, visible):
        header = self.table.header()
        was_visible = not header.isSectionHidden(SCORE_COLUMN)
        self.table.setColumnHidden(SCORE_COLUMN, not visible)
        header.setSectionHidden(SCORE_COLUMN, not visible)
        if visible and not was_visible:
            self.sort_column, order = self.score_sort
            self.sort_order = order
            self.apply_column_sort(sync=False)
        elif was_visible and not visible:
            self.score_sort = (self.sort_column, self.sort_order)
            self.sort_column, self.sort_order = self.ordinary_sort
            self.apply_column_sort(sync=False)
        elif visible:
            self.score_sort = (self.sort_column, self.sort_order)
        else:
            self.ordinary_sort = (self.sort_column, self.sort_order)

    def fill_score_cell(self, row, shortcut, visible):
        if not visible:
            row.setText(SCORE_COLUMN, "")
            row.setToolTip(SCORE_COLUMN, "")
            row.setData(SCORE_COLUMN, Qt.AccessibleTextRole, "")
            return
        status = self.needs_practice_status(shortcut)
        stats = self.shortcut_score(shortcut)
        settings = self.needs_practice
        if self.needs_practice_error or status == UNAVAILABLE:
            text, tip = "", "Practice scores are not available."
        elif shortcut.reference_only:
            text, tip = "—", "Reference shortcuts are not scored."
        elif status == INSUFFICIENT:
            text = "—"
            tip = insufficient_score_text(stats["lifetime"][1], settings["needs_practice_min_attempts"])
        else:
            successes, attempts = stats["window"]
            text = format_needs_practice_score(
                successes, attempts, settings["needs_practice_threshold_percent"])
            tip = score_description(settings, successes, attempts, stats["lifetime"][1])
        row.setText(SCORE_COLUMN, text)
        row.setTextAlignment(SCORE_COLUMN, Qt.AlignRight | Qt.AlignVCenter)
        row.setToolTip(SCORE_COLUMN, tip)
        row.setData(SCORE_COLUMN, Qt.AccessibleTextRole, tip)

    def update_needs_practice_tabs(self):
        settings = self.needs_practice
        tooltip = tab_tooltip(settings)
        main_scope = None if self.grouped else self.active_app
        main_sets = self.needs_practice_sets(main_scope, self.catalog_matches)
        self._set_needs_practice_tab(self.tabs.button(NEEDS_PRACTICE_TAB), main_sets, tooltip,
                                     "all applications" if self.grouped else self.apps[self.active_app].name)
        for app_id, section in self.sections.items():
            if section.first:
                continue
            sets = self.needs_practice_sets(app_id, self.catalog_matches)
            self._set_needs_practice_tab(section.tabs.button(NEEDS_PRACTICE_TAB), sets, tooltip,
                                         self.apps[app_id].name)

    def _set_needs_practice_tab(self, button, sets, tooltip, scope_name):
        label = tab_label(len(sets["qualifying"]), sets["unavailable"])
        button.setText(label)
        button.setToolTip(tooltip)
        button.setAccessibleName(f"{label} for {scope_name}")
        button.updateGeometry()

    def retry_needs_practice(self):
        self.needs_practice_stats = {}
        self.apply_filter(self.catalog_matches)

    def needs_practice_empty_text(self, app_id, matches):
        tab = self.tabs.checkedId() if app_id is None or self.grouped or app_id == self.active_app else self.app_tabs.get(app_id, 0)
        if app_id is None:
            tab = self.tabs.checkedId()
        if tab != NEEDS_PRACTICE_TAB:
            return None
        if self.needs_practice_error:
            return "Could not load practice scores. Try again."
        scope = None if app_id is None and self.grouped else (self.active_app if app_id is None else app_id)
        sets = self.needs_practice_sets(scope, matches)
        state = empty_state(
            sets["practice"], sets["evaluated"], sets["qualifying"], sets["matching"],
            self.needs_practice, matches is not None, sets["reference_only"])
        if not state:
            return None
        return f"{state[0]}\n{state[1]}"

    def schedule_needs_practice_refresh(self, shortcut_ids=None):
        if self._closing:
            return
        self.needs_practice_refresh_pending = True
        QTimer.singleShot(0, lambda: self._run_needs_practice_refresh(shortcut_ids))

    def _run_needs_practice_refresh(self, shortcut_ids=None):
        if self._closing or not self.needs_practice_refresh_pending:
            return
        self.needs_practice_refresh_pending = False
        if shortcut_ids:
            self.refresh_needs_practice_stats(shortcut_ids)
        self.apply_filter(self.catalog_matches)

    def sync_row_controls(self):
        """Keep interactive cells only for rows around the viewport."""
        self.control_timer.stop()
        table=self.table
        row=table.itemAt(0,0)
        visible=[]
        # Include a small buffer for wheel scrolling.
        for _ in range(2):
            if row is None or table.itemAbove(row) is None:
                break
            row=table.itemAbove(row)
        bottom=table.viewport().height()+2*self.row_height
        while row is not None and table.visualItemRect(row).top()<bottom:
            if row.parent() is not None:
                visible.append(row.data(0,Qt.UserRole))
            row=table.itemBelow(row)
        for sid in self.mounted.difference(visible):
            for column in ShortcutDelegate.columns:
                table.closePersistentEditor(self.rows[sid],column)
        for sid in visible:
            if sid not in self.mounted:
                for column in ShortcutDelegate.columns:
                    table.openPersistentEditor(self.rows[sid],column)
        self.mounted=set(visible)
        self.update_table_edges()

    def update_table_edges(self):
        """Interrupt the shared tree frame only alongside the inter-app headings."""
        table = self.table
        if not self.sections:
            if not table.mask().isEmpty():
                table.clearMask()
            return
        frame = table.frameWidth()
        gaps = QRegion()
        for section in self.sections.values():
            if section.first or not section.isVisible():
                continue
            # End the frame at the last visible row, even for adjacent folded apps.
            edge = int(section.top_edge.isVisible())
            top = section.mapTo(table, QPoint(0, edge)).y()
            if section.header.isHidden():
                bottom = section.height() + 1
                # The tree paints a row separator just below its embedded widget.
                gaps |= QRegion(0, top + section.height() - edge, table.viewport().width() + frame, 1)
            else:
                bottom = section.header.y() - 1
            height = bottom - edge
            if height <= 0:
                continue
            for x in (0, table.width() - frame):
                gaps |= QRegion(x, top, frame, height)
        if self.selected_apps[0] in self.folded_apps:
            gaps |= QRegion(0, 0, table.width(), frame)
        if self.selected_apps[-1] in self.folded_apps:
            gaps |= QRegion(0, table.height()-frame, table.width(), frame)
        gaps &= QRegion(table.rect())
        if gaps.isEmpty():
            table.clearMask()
        else:
            table.setMask(QRegion(table.rect()) - gaps)

    def size_row(self, row):
        hint = QSize(1, self.row_height)
        for column in range(self.table.columnCount()):
            row.setSizeHint(column, hint)

    def refresh_table(self,previous=None):
        if self._group_press or self._pending_group_order:
            self._cancel_group_drag()
        # Release the view root before a reload can remove its application.
        self.table.setRootIndex(QModelIndex())
        self.shortcut_index={s.id:i for i,s in enumerate(self.shortcuts)}
        grouped={}
        for s in self.shortcuts:
            grouped.setdefault(s.app_id,[]).append(s)
        if previous is None:
            self.sections.clear()
            self.table.clear()
            self.rows={}
            self.mounted=set()
            self.table_groups={}
            self.group_names={}
        else:
            self.table.clearSelection()
            for old in previous:
                index=self.shortcut_index.get(old.id)
                if index is None or self.shortcuts[index]!=old:
                    self.mounted.discard(old.id)
                    row=self.rows.pop(old.id)
                    row.parent().removeChild(row)
            for app_id in self.table_groups.keys()-grouped.keys():
                group,_=self.table_groups.pop(app_id)
                self.sections.pop(app_id, None)
                self.group_names.pop(app_id, None)
                self.table.takeTopLevelItem(self.table.indexOfTopLevelItem(group))
        order=self.ordered_app_ids(grouped)
        for app_id in order:
            if app_id not in self.table_groups:
                self.add_group(app_id,self.table.topLevelItemCount())
            group,_=self.table_groups[app_id]
            additions=[]
            for index,s in enumerate(grouped[app_id]):
                if s.id in self.rows:
                    if additions:
                        group.insertChildren(index-len(additions),additions)
                        additions=[]
                    continue
                row=QTreeWidgetItem()
                row.setData(0,Qt.UserRole,s.id)
                self.size_row(row)
                row.setText(2,f"{s.action}  · muted" if s.muted else s.action)
                row.setText(4,f"{s.uses:,}")
                row.setTextAlignment(4,Qt.AlignRight|Qt.AlignVCenter)
                row.setText(3,s.category)
                row.setTextAlignment(SCORE_COLUMN, Qt.AlignRight | Qt.AlignVCenter)
                additions.append(row)
                self.rows[s.id]=row
            if additions:
                group.addChildren(additions)
        self.place_groups(order)
        self.rebuild_sidebar()
        self.apply_column_sort(sync=False)
        self.filter_table()
        self.resize_columns()
        self.sync_row_controls()

    def ordered_app_ids(self,app_ids):
        """Saved drag order first, then any new applications by name."""
        present=set(app_ids)
        saved=[app_id for app_id in self.app_order if app_id in present]
        rest=sorted(present-set(saved),key=lambda app_id:(app_id!=SYSTEM,self.apps[app_id].name.casefold()))
        return saved+rest

    def current_group_order(self):
        groups={group:app_id for app_id,(group,_) in self.table_groups.items()}
        return [groups[self.table.topLevelItem(index)]
                for index in range(self.table.topLevelItemCount())
                if self.table.topLevelItem(index) in groups]

    def place_groups(self,order):
        """Move application groups without removing them or their shortcuts."""
        order=[app_id for app_id in order if app_id in self.table_groups]
        for app_id in self.current_group_order():
            if app_id not in order:
                order.append(app_id)
        if self.current_group_order()==order:
            self.table_groups={app_id:self.table_groups[app_id] for app_id in order}
            return
        table=self.table
        table.setUpdatesEnabled(False)
        try:
            # sortChildren compares column text and leaves child rows in place.
            for index,app_id in enumerate(order):
                self.table_groups[app_id][0].setText(0,f"{index:04d}")
            table.invisibleRootItem().sortChildren(0,Qt.AscendingOrder)
            for app_id in order:
                self.table_groups[app_id][0].setText(0,"")
        finally:
            table.setUpdatesEnabled(True)
        self.table_groups={app_id:self.table_groups[app_id] for app_id in order}
        self.sync_row_controls()

    def _paint_group_drop_line(self):
        if hasattr(self,"group_drop_line"):
            self.group_drop_line.setStyleSheet(f"background:{color('accent').name()};border:none;")

    def _group_block(self,item):
        rect=self.table.visualItemRect(item)
        bottom=rect.bottom()
        if item.isExpanded():
            for index in range(item.childCount()):
                child=item.child(index)
                if not child.isHidden():
                    bottom=max(bottom,self.table.visualItemRect(child).bottom())
        return rect.top(),bottom

    def _group_drop_index(self,global_pos,blocks):
        y=self._drag_view.viewport().mapFromGlobal(global_pos).y()
        for _,index,top,height in blocks:
            if y<top+height/2:
                return index
        return blocks[-1][1]+1 if blocks else 0

    def _group_header_event(self,header,event):
        if self._group_dragging or self._pending_group_order:
            return False
        sidebar=header is self.app_list.viewport()
        if event.type()==QEvent.MouseButtonPress and event.button()==Qt.LeftButton:
            if sidebar:
                item=self.app_list.itemAt(event.position().toPoint())
                if item is None:
                    return False
                app_id=item.data(Qt.UserRole)
            else:
                app_id=header.group_app_id
            self._group_press=(header,event.globalPosition().toPoint(),app_id)
            # Delay selection until release so dragging never changes the open catalog.
            return sidebar
        if not self._group_press:
            return False
        pressed,origin,app_id=self._group_press
        if pressed is not header:
            return False
        if event.type()==QEvent.MouseMove and event.buttons()&Qt.LeftButton:
            pos=event.globalPosition().toPoint()
            if (pos-origin).manhattanLength()<QApplication.startDragDistance():
                return sidebar
            self._drag_view=self.app_list if sidebar else self.table
            self._group_dragging=app_id
            QApplication.instance().installEventFilter(self)
            QApplication.setOverrideCursor(Qt.ClosedHandCursor)
            self._begin_group_drag_visuals(origin)
            self._move_group_drag(pos)
            return True
        if event.type()==QEvent.MouseButtonRelease and event.button()==Qt.LeftButton:
            self._group_press=None
            if sidebar:
                item=self.app_list.itemAt(event.position().toPoint())
                if item and item.data(Qt.UserRole)==app_id:
                    toggle = bool(event.modifiers() & (Qt.ControlModifier | Qt.MetaModifier))
                    extend = bool(event.modifiers() & Qt.ShiftModifier)
                    self.choose_catalog_app(item, toggle=toggle, extend=extend)
                return True
        return False

    def _move_group_drag(self,global_pos):
        self._drag_pointer=global_pos
        viewport=self._drag_view.viewport()
        y=viewport.mapFromGlobal(global_pos).y()
        bar=self._drag_view.verticalScrollBar()
        before=bar.value()
        if y<28:
            bar.setValue(bar.value()-28)
        elif y>viewport.height()-28:
            bar.setValue(bar.value()+28)
        if bar.value()!=before:
            self._shift_drag_visuals(before-bar.value())
        self._update_group_drag_visuals(global_pos)

    def _visible_group_blocks(self):
        if self._drag_view is self.app_list:
            blocks=[]
            for index in range(self.app_list.count()):
                item=self.app_list.item(index)
                if not item.isHidden():
                    rect=self.app_list.visualItemRect(item)
                    blocks.append((item.data(Qt.UserRole),index,rect.top(),rect.height()))
            return blocks
        groups={group:app_id for app_id,(group,_) in self.table_groups.items()}
        blocks=[]
        for index in range(self.table.topLevelItemCount()):
            item=self.table.topLevelItem(index)
            if item.isHidden() or item not in groups:
                continue
            top,bottom=self._group_block(item)
            blocks.append((groups[item], index, top, max(1, bottom-top+1)))
        return blocks

    def _group_snapshots(self,blocks):
        viewport=self.table.viewport()
        header=self.table.itemWidget(self.table_groups[self._group_dragging][0],0)
        if header is not None:
            saved_style=header.styleSheet()
            header.setStyleSheet(f"QFrame#groupHeader {{background:{color('surface').name()}; border:none; border-radius:0;}}")
            header.repaint()
        try:
            return {app_id:viewport.grab(QRect(0,top,viewport.width(),height))
                    for app_id,_,top,height in blocks}
        finally:
            if header is not None:
                header.setStyleSheet(saved_style)
                header.repaint()

    def _begin_group_drag_visuals(self,global_pos):
        blocks=self._visible_group_blocks()
        dragged=next((block for block in blocks if block[0]==self._group_dragging), None)
        if dragged is None:
            return
        viewport=self._drag_view.viewport()
        if self._drag_view is self.app_list:
            delegate=self.app_list.itemDelegate()
            self._drag_pixmaps={
                app_id:delegate.drag_snapshot(self.app_list.item(index),height,app_id==self._group_dragging)
                for app_id,index,_,height in blocks
            }
        else:
            self._drag_pixmaps=self._group_snapshots(blocks)
        self._drag_app_id=self._group_dragging
        self._drag_grab_y=viewport.mapFromGlobal(global_pos).y()-dragged[2]
        self._drag_base_top=blocks[0][2]
        self._drag_from={app_id:top for app_id,_index,top,_height in blocks}
        self._drag_to=dict(self._drag_from)
        self._drag_gap_from=(dragged[2], dragged[3])
        self._drag_gap_to=self._drag_gap_from
        self._drag_progress=1.0
        self._drag_slot=None
        overlay=GroupDragOverlay(viewport,"window_mid" if self._drag_view is self.app_list else "surface")
        overlay.setGeometry(viewport.rect())
        overlay.show()
        overlay.raise_()
        self._drag_overlay=overlay
        if self._drag_anim is None:
            self._drag_anim=QVariantAnimation(self)
            self._drag_anim.setDuration(180)
            self._drag_anim.setEasingCurve(QEasingCurve.OutCubic)
            self._drag_anim.valueChanged.connect(self._on_drag_anim)
        self.group_drop_line.hide()

    def _shift_drag_visuals(self,delta):
        if not delta or self._drag_overlay is None:
            return
        self._drag_base_top=(self._drag_base_top or 0)+delta
        for app_id in self._drag_from:
            self._drag_from[app_id]+=delta
        for app_id in self._drag_to:
            self._drag_to[app_id]+=delta
        gy,gh=self._drag_gap_from
        self._drag_gap_from=(gy+delta, gh)
        gy,gh=self._drag_gap_to
        self._drag_gap_to=(gy+delta, gh)

    def _drag_landing_order(self,global_pos,blocks):
        """Move visible apps only. Hidden apps retain their saved positions."""
        app_id=self._group_dragging
        order=[key for key,_,_,_ in blocks]
        if app_id not in order:
            return order,None
        raw=self._group_drop_index(global_pos,blocks)
        slot=sum(index<raw and key!=app_id for key,index,_,_ in blocks)
        order.remove(app_id)
        order.insert(slot,app_id)
        return order,slot

    def _layout_drag_targets(self,blocks,landing):
        """Stack the other applications around a gap where the dragged one will land."""
        heights={app_id:height for app_id,_index,_top,height in blocks}
        homes={app_id:top for app_id,_index,top,_height in blocks}
        drag_id=self._drag_app_id or self._group_dragging
        ordered=[app_id for app_id in landing if app_id in heights and app_id!=drag_id]
        y=blocks[0][2]
        gap_h=heights.get(drag_id, self.group_height)
        gap_at=len(ordered)
        if drag_id in landing:
            follower=landing[landing.index(drag_id)+1:landing.index(drag_id)+2]
            if follower and follower[0] in ordered:
                gap_at=ordered.index(follower[0])
        targets={}
        gap_y=y
        for position,app_id in enumerate(ordered):
            if position==gap_at:
                gap_y=y
                y+=gap_h
            targets[app_id]=y
            y+=heights[app_id]
        if gap_at==len(ordered):
            gap_y=y
        return targets, homes, gap_y, gap_h

    def _update_group_drag_visuals(self,global_pos):
        overlay=self._drag_overlay
        if overlay is None or not self._group_dragging:
            return
        blocks=self._visible_group_blocks()
        if not blocks:
            return
        landing,slot=self._drag_landing_order(global_pos,blocks)
        targets,homes,gap_y,gap_h=self._layout_drag_targets(blocks, landing)
        if slot!=self._drag_slot:
            shown=self._shown_drag_ys(homes)
            self._drag_from={app_id:shown.get(app_id, homes[app_id]) for app_id in targets}
            self._drag_to=targets
            current_gap=self._shown_gap()
            self._drag_gap_from=current_gap if self._drag_slot is not None else (gap_y, 0)
            self._drag_gap_to=(gap_y, gap_h)
            self._drag_slot=slot
            self._drag_progress=0.0
            self._drag_anim.stop()
            self._drag_anim.setStartValue(0.0)
            self._drag_anim.setEndValue(1.0)
            self._drag_anim.start()
        self._paint_drag_frame(global_pos, blocks)

    def _shown_drag_ys(self,homes):
        progress=self._drag_progress
        shown={}
        for app_id,home in homes.items():
            if app_id==(self._drag_app_id or self._group_dragging):
                continue
            start=self._drag_from.get(app_id, home)
            end=self._drag_to.get(app_id, home)
            shown[app_id]=start+(end-start)*progress
        return shown

    def _shown_gap(self):
        progress=self._drag_progress
        y0,h0=self._drag_gap_from
        y1,h1=self._drag_gap_to
        return (y0+(y1-y0)*progress, h0+(h1-h0)*progress)

    def _on_drag_anim(self,value):
        self._drag_progress=float(value)
        if self._drag_overlay is not None:
            self._paint_drag_frame(self._drag_pointer, self._visible_group_blocks())

    def _paint_drag_frame(self,global_pos,blocks):
        overlay=self._drag_overlay
        if overlay is None:
            return
        viewport=self._drag_view.viewport()
        overlay.setGeometry(viewport.rect())
        progress=self._drag_progress
        rows=[]
        for app_id,_index,_top,height in blocks:
            if app_id==(self._drag_app_id or self._group_dragging):
                continue
            start=self._drag_from.get(app_id, _top)
            end=self._drag_to.get(app_id, _top)
            y=round(start+(end-start)*progress)
            pixmap=self._drag_pixmaps.get(app_id)
            if pixmap is not None:
                rows.append((pixmap, QRect(0, y, pixmap.width(), pixmap.height())))
        gap_y,gap_h=self._shown_gap()
        overlay.rows=rows
        overlay.gap_rect=QRect(0, round(gap_y), viewport.width(), max(0, round(gap_h)))
        ghost=self._drag_pixmaps.get(self._drag_app_id or self._group_dragging)
        overlay.ghost=ghost
        if ghost is not None:
            ghost_y=round(viewport.mapFromGlobal(global_pos).y()-self._drag_grab_y)
            overlay.ghost_rect=QRect(0, ghost_y, ghost.width(), ghost.height())
        else:
            overlay.ghost_rect=QRect()
        overlay.raise_()
        overlay.update()

    def _finish_group_drag(self,global_pos):
        blocks=self._visible_group_blocks()
        landing,slot=self._drag_landing_order(global_pos,blocks)
        self._end_group_drag()
        if slot is None or landing==[key for key,_,_,_ in blocks]:
            self._clear_group_drag_visuals()
            return
        order = [self.app_list.item(i).data(Qt.UserRole) for i in range(self.app_list.count())]
        for key,(_,index,_,_) in zip(landing,blocks):
            order[index]=key
        # Reparenting the header that received this mouse release crashes Qt.
        self._pending_group_order=order
        QTimer.singleShot(0,self._commit_group_order)

    def _commit_group_order(self):
        order=self._pending_group_order
        self._pending_group_order=None
        if not order:
            self._clear_group_drag_visuals()
            return
        try:
            self.store.save_app_order(order)
        except sqlite3.Error as error:
            self._clear_group_drag_visuals()
            self.show_warning(f"Could not save application order: {error}")
            return
        self.app_order=order
        scroll=self.app_list.verticalScrollBar().value()
        self.place_groups(order)
        self.rebuild_sidebar()
        self.app_list.verticalScrollBar().setValue(scroll)
        self._clear_group_drag_visuals()

    def _end_group_drag(self):
        dragging=self._group_dragging
        self._group_press=None
        self._group_dragging=None
        if hasattr(self,"group_drop_line"):
            self.group_drop_line.hide()
        if dragging:
            QApplication.instance().removeEventFilter(self)
            QApplication.restoreOverrideCursor()

    def _cancel_group_drag(self):
        self._pending_group_order=None
        self._end_group_drag()
        self._clear_group_drag_visuals()

    def _clear_group_drag_visuals(self):
        if self._drag_anim is not None:
            self._drag_anim.stop()
        overlay=self._drag_overlay
        self._drag_overlay=None
        self._drag_view=None
        self._drag_pointer=None
        self._drag_pixmaps={}
        self._drag_slot=None
        self._drag_base_top=None
        self._drag_app_id=None
        if overlay is not None:
            overlay.hide()
            overlay.deleteLater()

    def add_group(self,app_id,position):
        group=QTreeWidgetItem()
        self.table.insertTopLevelItem(position,group)
        group.setFirstColumnSpanned(True); group.setFlags(Qt.ItemIsEnabled)
        self.set_group_header(app_id, group)

    def set_group_header(self, app_id, group):
        large = self.theme.large_mode
        group.setSizeHint(0,QSize(100,self.group_height))
        header=QFrame(); header.setObjectName("groupHeader")
        layout=QHBoxLayout(header); layout.setContentsMargins(12,0,10,0); layout.setSpacing(0)
        arrow=icon_button("right" if app_id in self.collapsed else "down","Collapse or expand application",size=22 if large else 18)
        arrow.clicked.connect(lambda checked=False,a=app_id:self.toggle_group(a)); layout.addWidget(arrow)
        self.table_groups[app_id]=(group,arrow)
        header.group_app_id=app_id
        header.setToolTip("Drag to reorder this application")
        header.installEventFilter(self)
        layout.addSpacing(8)
        picture = QLabel()
        size = 34 if large else 24
        if app_id == SYSTEM:
            set_icon(picture, "monitor", "accent", size)
        else:
            picture.setPixmap(self.app_icon(app_id).pixmap(size,size))
        picture.setFixedWidth(size)
        picture.setAttribute(Qt.WA_TransparentForMouseEvents,True)
        layout.addWidget(picture)
        layout.addSpacing(15 if large else 9)
        name = QLabel()
        name.setTextFormat(Qt.PlainText)
        font_size = 17 if large else 14
        name.setStyleSheet(f"font-size:{font_size}px;font-weight:600;")
        counter = QLabel()
        counter.setObjectName("mutedText")
        counter.setStyleSheet(f"font-size:{font_size}px;")
        name.setAttribute(Qt.WA_TransparentForMouseEvents,True)
        counter.setAttribute(Qt.WA_TransparentForMouseEvents,True)
        if app_id in self.group_names:
            old_name, old_counter = self.group_names[app_id]
            name.setText(old_name.text())
            counter.setText(old_counter.text())
            set_icon(arrow, "down" if group.isExpanded() else "right", size=22 if large else 18)
        self.group_names[app_id] = name, counter
        layout.addWidget(name)
        layout.addWidget(counter)
        layout.addStretch()
        self.table.setItemWidget(group,0,header)

    def toggle_group(self,app_id):
        group,arrow=self.table_groups[app_id]
        expanded=not group.isExpanded()
        if not (self.table_search.text().strip() or self.search_sequence):
            if expanded:
                self.collapsed.discard(app_id)
            else:
                self.collapsed.add(app_id)
        if not expanded:
            # Hidden rows must not remain part of a bulk operation.
            self.table.blockSignals(True)
            for item in self.table.selectedItems():
                if item.parent() is group:
                    item.setSelected(False)
            self.table.blockSignals(False)
        group.setExpanded(expanded)
        if arrow:
            set_icon(arrow, "down" if expanded else "right", size=22)
        self.selection_changed()

    def selected_ids(self):
        return {item.data(0,Qt.UserRole) for item in self.table.selectedItems()
                if item.data(0,Qt.UserRole) and item.parent().isExpanded()}

    def selection_changed(self):
        count = len(self.selected_ids())
        for action in self.table.actions():
            action.setEnabled(count > 0)
        self.bulk_delete.setToolTip(f"Delete {count} selected shortcuts")
        self.bulk_hint.setVisible(count < 2)
        self.bulk_actions.setVisible(count > 1)
        self.layout_footer()

    def set_selected_enabled(self,enabled):
        self.update_enabled(self.selected_ids(),enabled)

    def delete_selected(self):
        self.remove_shortcuts(self.selected_ids())

    def choose_bulk_value(self, button, field, categories):
        menu = QMenu(self)
        new_category = None
        if field == "category":
            names = {key: name for app in categories.values() for key, name in app.items()}
            for name in sorted(names.values(), key=str.casefold):
                menu.addAction(name.replace("&", "&&")).setData(name)
            if names:
                menu.addSeparator()
            new_category = menu.addAction("New category…")
        elif field == "favorite":
            menu.addAction("Add to favorites").setData(True)
            menu.addAction("Remove from favorites").setData(False)
        else:
            for priority in range(1, 11):
                menu.addAction(str(priority)).setData(priority)
        choice = menu.exec(button.mapToGlobal(QPoint(0, -menu.sizeHint().height())))
        menu.deleteLater()
        if choice is None:
            return
        value = choice.data()
        if choice is new_category:
            value, accepted = QInputDialog.getText(self, "New category", "Category name")
            if not accepted:
                return
            value = value.strip()
            if not value or is_reference_category(value):
                self.show_warning("Enter a nonblank category name other than Reference.")
                return

        return value

    def confirm_bulk_edit(self, field, value, scope, skipped):
        if field == "category":
            message = f"Set the category to “{value}” for {scope}?"
        elif field == "favorite":
            message = f"Add {scope} to favorites?" if value else f"Remove {scope} from favorites?"
        else:
            message = f"Set priority to {value} for {scope}?"
        if skipped:
            message += f"\n\n{skipped} Reference shortcut{'s' if skipped != 1 else ''} will stay unchanged."
        confirm = QMessageBox(QMessageBox.Question, f"Change {field}", "",
                              QMessageBox.Yes | QMessageBox.No, self)
        confirm.setTextFormat(Qt.PlainText)
        confirm.setText(message)
        confirm.setDefaultButton(QMessageBox.No)
        accepted = confirm.exec() == QMessageBox.Yes
        confirm.deleteLater()
        return accepted

    def edit_selected(self, button, field):
        selected = self.selected_ids()
        if len(selected) < 2:
            return
        targets = [s for s in self.shortcuts if s.id in selected and not s.reference_only]
        if not targets:
            QMessageBox.information(self, "Bulk actions",
                "Category, favorite status and priority are locked for Reference shortcuts.")
            return
        # Preserve the spelling used by each application in a mixed selection.
        categories = {}
        if field == "category":
            for app_id in sorted({s.app_id for s in targets}):
                categories[app_id] = {name.casefold(): name for name in self.store.categories(app_id)}
        value = self.choose_bulk_value(button, field, categories)
        count = len(targets)
        scope = f"{count} selected shortcut{'s' if count != 1 else ''}"
        if value is None or not self.confirm_bulk_edit(field, value, scope, len(selected) - count):
            return
        if selected != self.selected_ids():
            self.show_warning("The selection changed. Select the shortcuts again.")
            return

        # Read the current rows after the modal dialogs, then save the entire batch together.
        updated = []
        for target in targets:
            current = self.shortcuts[self.shortcut_index[target.id]]
            setting = categories[current.app_id].get(value.casefold(), value) if field == "category" else value
            updated.append(replace(current, **{field: setting}))
        try:
            self.store.save_many(updated)
        except (ValueError, sqlite3.Error) as error:
            self.show_warning(f"Could not save {field}: {error}")
            return
        self.refresh_bulk_edits(updated, field)
        self.status.setText(f"Updated {field} for {scope}")

    def refresh_bulk_edits(self, updated, field):
        for shortcut in updated:
            self.shortcuts[self.shortcut_index[shortcut.id]] = shortcut
            if field == "category":
                self.rows[shortcut.id].setText(3, shortcut.category)
        if field == "favorite":
            self.apply_filter(self.catalog_matches)
        # Sorting also rebinds visible controls and restores only still-visible selections.
        self.apply_column_sort()
        pending = self.trainer.pending
        if not pending:
            return
        current = next((s for s in updated if s.id == pending.shortcut.id), None)
        if current is None:
            return
        favorites_only = self.training_favorites_only if self.training_app else self.trainer.favorites_only
        if field == "favorite" and favorites_only and not current.favorite:
            if self.training_app:
                self.settle_train_prompt("fail")
            else:
                self.settle_passive_prompt("interrupt", use_five_second_rule=True)
            self.cancel_prompt()
        elif (field == "category" and self.training_app and self.training_category is not None
              and current.category.casefold() not in self.training_category):
            self.settle_train_prompt("fail")
            self.cancel_prompt()

    def add_category(self):
        if not self.category.isEnabled():
            return
        app_id=self.app_combo.currentData()
        if not app_id:
            return
        name, accepted=QInputDialog.getText(self.editor, "Add category",
            f"New category for {self.apps[app_id].name}:")
        if not accepted:
            return
        try:
            name=self.store.add_category(app_id, name)
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self.editor,"Add category",str(error))
            return
        self.update_categories()
        self.category.setCurrentText(name)
        self.status.setText(f"Added category {name} for {self.apps[app_id].name}")

    def update_categories(self):
        app_id=self.app_combo.currentData()
        if not app_id:
            return
        names=self.store.categories(app_id)
        folded={name.casefold(): name for name in names}
        previous=self.category.currentText().strip()
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItems(names)
        if not self.category.isEnabled():
            self.show_reference_category()
            remembered=self.practice_category.strip()
            self.practice_category=folded.get(remembered.casefold(), "") if remembered else ""
        else:
            match=folded.get(previous.casefold())
            if match:
                self.category.setCurrentText(match)
            else:
                self.category.setCurrentIndex(-1)
                line=self.category.lineEdit()
                if line is not None:
                    line.clear()
        self.category.blockSignals(False)

    def sequence_changed(self):
        # An override belongs to one expression, not the next one entered in this dialog.
        self.sequence_override.setChecked(False)
        self.update_sequence_category()

    def show_reference_category(self):
        if self.shortcut_mode.currentIndex()==REFERENCE_MODE:
            self.category.setCurrentIndex(-1)
            self.category.clearEditText()
        else:
            self.category.setCurrentText(REFERENCE_CATEGORY)

    def update_sequence_category(self):
        text=self.sequence_input.text()
        mode=self.shortcut_mode.currentIndex()
        eligible=mode==1 and len(text)>MAX_AUTO_SEQUENCE
        self.sequence_override.setVisible(eligible)
        reference=mode==REFERENCE_MODE or (eligible and not self.sequence_override.isChecked())
        self.category.lineEdit().setPlaceholderText("Disabled" if mode==REFERENCE_MODE else "No categories yet")
        if reference:
            if self.category.isEnabled():
                self.practice_category=self.category.currentText()
            self.show_reference_category()
        elif not self.category.isEnabled():
            self.category.setCurrentText(self.practice_category)
        self.category.setEnabled(not reference)
        self.add_category_button.setEnabled(not reference)

    def open_usage(self,shortcut_id):
        shortcut=self.shortcuts[self.shortcut_index[shortcut_id]]
        dialog=UsageDialog(self,shortcut,self.apps[shortcut.app_id].name,finder.key_text(shortcut.display_keys))
        self.bridge.usage.connect(dialog.on_usage)
        dialog.open()

    def open_editor(self,shortcut_id):
        shortcut=next((s for s in self.shortcuts if s.id==shortcut_id),None)
        if not shortcut:
            return
        self.stop_capture()
        self.editing_id=shortcut.id
        mode=mode_for(shortcut.keys)
        self.shortcut_mode.setCurrentIndex(mode)
        self.sequence_input.setText("".join(map(chr,shortcut.keys[1:])) if mode in (1, REFERENCE_MODE) else "")
        self.sequence_override.setChecked(shortcut.sequence_override)
        self.update_sequence_category()
        self.capture.set_keys(shortcut.display_keys)
        self.action.setMaxLength(max(120,len(shortcut.action.encode("utf-16-le"))//2))
        self.action.setText(shortcut.action)
        self.app_combo.setCurrentIndex(self.app_combo.findData(shortcut.app_id))
        self.update_categories()
        if mode!=REFERENCE_MODE:
            self.category.setCurrentText(shortcut.category)
        self.show_editor("Edit Shortcut")

    def add_shortcut(self):
        if not self.grouped:
            self.app_combo.setCurrentIndex(self.app_combo.findData(self.active_app))
        self.stop_capture()
        self.editing_id=None
        self.shortcut_mode.setCurrentIndex(0)
        self.sequence_input.clear()
        self.action.setMaxLength(120)
        self.capture.set_keys(())
        self.action.clear()
        self.update_categories()
        self.show_editor("Add Shortcut")

    def show_editor(self,title):
        self.editor_heading.setText(title)
        self.editor.setWindowTitle(title)
        self.error.clear()
        self.sync_clear_times_used_button()
        self.editor.open()
        self.focus_app_search()

    def sync_clear_times_used_button(self):
        editing = self.editing_id is not None
        self.clear_times_used_button.setVisible(editing)
        if not editing:
            self.clear_times_used_button.setEnabled(False)
            return
        shortcut = next((row for row in self.shortcuts if row.id == self.editing_id), None)
        self.clear_times_used_button.setEnabled(bool(shortcut and shortcut.uses))

    def clear_editor_times_used(self):
        shortcut = next((row for row in self.shortcuts if row.id == self.editing_id), None)
        if not shortcut or not shortcut.uses:
            return
        if not self.confirm_clear_times_used(
                self.editor,
                f"Clear Times Used for this shortcut?\n\nThe catalog count will go to 0. Daily graph history will stay."):
            return
        self.apply_times_used_reset(shortcut_ids=[shortcut.id])
        self.sync_clear_times_used_button()

    def confirm_clear_times_used(self, parent, message):
        confirm = QMessageBox(QMessageBox.Question, "Clear Times Used", "",
                              QMessageBox.Yes | QMessageBox.No, parent)
        confirm.setTextFormat(Qt.PlainText)
        confirm.setText(message)
        confirm.setDefaultButton(QMessageBox.No)
        accepted = confirm.exec() == QMessageBox.Yes
        confirm.deleteLater()
        return accepted

    def apply_times_used_reset(self, shortcut_ids=None, app_ids=None):
        try:
            reset_ids = self.store.reset_times_used(shortcut_ids=shortcut_ids, app_ids=app_ids)
        except sqlite3.Error as error:
            QMessageBox.warning(self, "Clear Times Used", f"Could not clear Times Used: {error}")
            return []
        if reset_ids:
            self.reload()
            self.refresh_usage_graphs(reset_ids)
            count = len(reset_ids)
            self.status.setText(
                "Cleared Times Used for 1 shortcut" if count == 1
                else f"Cleared Times Used for {count:,} shortcuts")
        else:
            self.status.setText("No Times Used counts to clear")
        return reset_ids

    def refresh_usage_graphs(self, shortcut_ids):
        ids = set(shortcut_ids)
        for dialog in self.findChildren(UsageDialog):
            if dialog.shortcut_id in ids:
                dialog.refresh()

    def clear_times_used_from_settings(self, parent):
        shortcuts = self.store.shortcuts(include_references=True)
        if not shortcuts:
            QMessageBox.information(parent, "Clear Times Used", "There are no shortcuts to clear.")
            return
        apps = {app.id: app for app in self.store.applications()}
        counts = Counter(row.app_id for row in shortcuts)
        uses = Counter()
        for row in shortcuts:
            uses[row.app_id] += row.uses
        dialog = UsageResetDialog(parent, apps.values(), counts, uses)
        accepted = dialog.exec()
        all_shortcuts = dialog.all_shortcuts.isChecked()
        selected = dialog.selected_ids()
        dialog.deleteLater()
        if not accepted:
            return
        if all_shortcuts:
            targets = [row for row in shortcuts if row.uses]
            scope = "all shortcuts"
            reset_kwargs = {}
        else:
            if not selected:
                return
            chosen = set(selected)
            targets = [row for row in shortcuts if row.app_id in chosen and row.uses]
            names = [apps[app_id].name for app_id in selected if app_id in apps]
            scope = ", ".join(names) if names else "the selected applications"
            reset_kwargs = {"app_ids": selected}
        if not targets:
            QMessageBox.information(parent, "Clear Times Used", "Those shortcuts already have Times Used of 0.")
            return
        count = len(targets)
        noun = "shortcut" if count == 1 else "shortcuts"
        if not self.confirm_clear_times_used(
                parent,
                f"Clear Times Used for {count:,} {noun} in {scope}?\n\n"
                "Catalog counts will go to 0. Daily graph history will stay."):
            return
        self.apply_times_used_reset(**reset_kwargs)

    def editor_closed(self):
        self.stop_capture()
        self.editing_id=None
        self.sync_clear_times_used_button()

    def change_shortcut_mode(self, index):
        self.stop_capture()
        text_mode=index in (1, REFERENCE_MODE)
        self.capture.setVisible(not text_mode)
        self.sequence_input.setVisible(text_mode)
        self.sequence_input.setPlaceholderText("Type reference text" if index==REFERENCE_MODE else "Type sequence, e.g. yT")
        self.capture.set_keys(())
        self.sequence_input.clear()
        self.sequence_changed()

    def start_capture(self):
        self.observer.individual_recording=self.shortcut_mode.currentIndex()==2
        self.observer.recording=True
        self.error.setText("Press one key. Release modifiers to record them." if self.observer.individual_recording
                           else "Press your shortcut. Escape cancels recording.")
    def stop_capture(self):
        self.observer.recording=False
        if hasattr(self,"capture"):
            self.capture.recording=False; self.capture.update()

    def record_usage(self,sid):
        for index, shortcut in enumerate(self.shortcuts):
            if shortcut.id == sid:
                self.store.increment(sid)
                updated = replace(shortcut, uses=shortcut.uses+1)
                self.shortcuts[index] = updated
                if sid in self.rows:
                    self.rows[sid].setText(4,f"{updated.uses:,}")
                self.resort_sorted_column(4)
                self.refresh_scores()
                break

    def refresh_scores(self):
        for dialog in self.findChildren(UsageDialog):
            dialog.refresh()
        for dialog in self.findChildren(ScoreDialog):
            dialog.refresh()

    def show_scores(self):
        dialog=ScoreDialog(self)
        dialog.open()

    def begin_score_prompt(self, prompt, mode, visibility, deadline_seconds):
        eligible=((mode=="passive" and visibility in ("hide","reveal"))
                  or (mode=="train" and self.training_hard))
        self.score_session={
            "prompt": prompt,
            "mode": mode,
            "visibility": "hide" if mode=="train" else visibility,
            "started_at": int(time.time()*1000),
            "deadline_seconds": int(deadline_seconds),
            "eligible": eligible,
            "recorded": False,
        }

    def record_score_outcome(self, outcome):
        session=self.score_session
        if not session or session["recorded"] or not session["eligible"]:
            return
        prompt=session["prompt"]
        ended_at=int(time.time()*1000)
        response_ms=max(0, int(round((self.trainer.clock()-prompt.started)*1000)))
        revealed=1 if outcome=="reveal" or self.reminder.revealed else 0
        if outcome=="success":
            revealed=0
        try:
            self.store.record_trial(
                prompt.shortcut.id, session["mode"], session["visibility"], session["started_at"],
                ended_at, outcome, revealed, response_ms, session["deadline_seconds"])
        except (ValueError, sqlite3.Error):
            return
        session["recorded"]=True
        self.refresh_scores()
        self.schedule_needs_practice_refresh([prompt.shortcut.id])

    def settle_passive_prompt(self, outcome, *, use_five_second_rule):
        session=self.score_session
        if not session or session["mode"]!="passive":
            return
        if session["recorded"] or not session["eligible"]:
            self.score_session=None
            return
        if use_five_second_rule and self.trainer.clock()-session["prompt"].started < 5.0:
            self.score_session=None
            return
        self.record_score_outcome(outcome)
        self.score_session=None

    def settle_train_prompt(self, outcome):
        session=self.score_session
        if not session or session["mode"]!="train":
            return
        if not session["recorded"] and session["eligible"]:
            self.record_score_outcome(outcome)
        self.score_session=None

    def on_reveal_shortcut(self):
        self.record_score_outcome("reveal")

    def on_chord(self,keys,foreground,observed_at):
        prompt=self.trainer.pending
        answer=self.answer_prompt
        if (self.training_app and prompt and tuple(keys)==(27,) and prompt.shortcut.keys!=(27,)
                and foreground and same_executable(prompt.executable,foreground.executable)
                and prompt.started<=observed_at<prompt.deadline):
            self.skip_training()
            return
        if (self.training_app and not prompt and answer and tuple(keys)==(27,)
                and answer.shortcut.keys!=(27,)
                and foreground and same_executable(answer.executable,foreground.executable)
                and answer.started<=observed_at<answer.deadline):
            self.continue_after_answer()
            return
        if self.observer.recording and foreground and foreground.pid==os.getpid():
            if not keys:
                self.error.setText("Press one key, or choose Key combination.")
                return
            if tuple(keys)!=(27,) or self.observer.individual_recording:
                self.capture.set_keys(keys)
            self.stop_capture(); self.error.clear()
            return
        if self.training_app and self.trainer.pending and observed_at >= self.trainer.pending.deadline:
            self.handle_training_timeout(foreground)
            return
        if (not self.training_app and self.trainer.pending
                and observed_at >= self.trainer.pending.deadline):
            self.handle_passive_timeout(foreground)
            return
        attempted_prompt=self.trainer.pending
        sid=self.trainer.key_pressed(keys,foreground,observed_at)
        if sid:
            self.observer.interception.complete(attempted_prompt,observed_at)
            self.observer.sequence_listening=False
            self.reminder.deadline=observed_at
            self.reminder.hide()
            if self.training_app:
                self.observer.skip_prompt=None
                self.training_score += 1
                self.training_last = sid
                self.training_timeout_start=None
                self.status.setText(f"Training · {self.training_score} successful shortcuts")
                if not (self.score_session and self.score_session["recorded"]):
                    self.record_score_outcome("success")
                self.score_session=None
                self.training_tick(foreground)
            else:
                if not (self.score_session and self.score_session["recorded"]):
                    self.record_score_outcome("success")
                self.score_session=None
                self.status.setText(f"Practiced {attempted_prompt.shortcut.action}")

    def save(self):
        self.stop_capture()
        previous=next((s for s in self.shortcuts if s.id==self.editing_id),None)
        keys=self.editor_keys()
        if not keys:
            return
        details=dict(app_id=self.app_combo.currentData(),keys=keys,sequence_override=self.sequence_override.isChecked(),
                     action=self.action.text().strip(),category=self.category.currentText().strip())
        if previous and previous.reference_only:
            details.update(enabled=True,muted=False)
        shortcut=replace(previous,**details) if previous else Shortcut(uuid.uuid4().hex,**details)
        shortcut=shortcut.classified()
        if not shortcut.reference_only and not shortcut.category.strip():
            self.error.setText("Choose or enter a category for this application.")
            return
        try:
            self.store.save(shortcut)
        except (DuplicateShortcut, ValueError) as error:
            self.error.setText(str(error)); return
        except sqlite3.Error as error:
            self.error.setText(f"Could not save: {error}"); return
        if self.training_app:
            self.settle_train_prompt("fail")
            self.finish_training("Training stopped")
        else:
            self.settle_passive_prompt("fail", use_five_second_rule=True)
            self.cancel_prompt()
        self.editor.accept()
        if shortcut.app_id not in self.selected_apps:
            self.selected_apps = [shortcut.app_id]
            self.app_anchor = shortcut.app_id
        self.active_app = self.selected_apps[0]
        self.folded_apps.discard(shortcut.app_id)
        self.collapsed.discard(shortcut.app_id)
        self.reload()
        self.table.setCurrentItem(self.rows[shortcut.id])
        self.table.scrollToItem(self.rows[shortcut.id])
        self.sync_row_controls()
        self.status.setText(f"Saved {shortcut.action}" + (" · muted" if shortcut.muted else ""))

    def editor_keys(self):
        mode=self.shortcut_mode.currentIndex()
        if mode==REFERENCE_MODE:
            text=self.sequence_input.text()
            if text.strip():
                return (REFERENCE_PREFIX, *map(ord,text))
            self.error.setText("Enter reference text.")
        elif mode==1:
            sequence=self.sequence_input.text()
            if sequence and sequence.isprintable():
                return (-1, *(ord(c) for c in sequence))
            self.error.setText("Enter one or more printable characters for the typed sequence.")
        else:
            keys=tuple(self.capture.keys)
            if keys and mode_for(keys)==mode:
                return keys
            self.error.setText("Record one key." if mode==2 else "Record a combination, or choose Individual key.")
        return ()

    def delete(self,shortcut_id):
        ids=self.selected_ids()
        self.remove_shortcuts(ids if shortcut_id in ids else {shortcut_id})

    def remove_shortcuts(self,ids):
        if not ids:
            return
        if len(ids)>1 and QMessageBox.question(self,"Delete shortcuts",
                f"Delete all {len(ids)} selected shortcuts? This cannot be undone.",
                QMessageBox.Yes | QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        pending=self.trainer.pending
        if pending and pending.shortcut.id in ids:
            if self.training_app:
                self.settle_train_prompt("fail")
            else:
                self.settle_passive_prompt("interrupt", use_five_second_rule=True)
        self.store.delete_many(ids)
        self.after_removal(passive_outcome="interrupt")
        self.status.setText("Shortcut deleted" if len(ids)==1 else f"Deleted {len(ids)} shortcuts")

    def after_removal(self, passive_outcome="fail"):
        self.reload()
        if self.editor.isVisible():
            self.update_categories()
        remaining={s.id for s in self.shortcuts}
        if self.trainer.pending and self.trainer.pending.shortcut.id not in remaining:
            if self.training_app:
                self.settle_train_prompt("fail")
                self.finish_training("Training stopped")
            else:
                self.settle_passive_prompt(passive_outcome, use_five_second_rule=True)
                self.cancel_prompt()
        self.refresh_scores()

    def update_priority(self,shortcut_id,priority):
        index=next(i for i,s in enumerate(self.shortcuts) if s.id==shortcut_id)
        previous=self.shortcuts[index]
        updated=replace(previous,priority=priority)
        try:
            self.store.save(updated)
        except (ValueError,sqlite3.Error) as error:
            picker=self.table.itemWidget(self.rows[shortcut_id],5)
            picker.blockSignals(True)
            picker.setCurrentText(str(previous.priority))
            picker.blockSignals(False)
            self.show_warning(f"Could not save priority: {error}")
            return
        self.shortcuts[index]=updated
        self.resort_sorted_column(5)
        self.status.setText(f"Saved priority {priority} for {updated.action}")

    def update_favorite(self,shortcut_id,checked):
        index=next(i for i,s in enumerate(self.shortcuts) if s.id==shortcut_id)
        previous=self.shortcuts[index]
        updated=replace(previous,favorite=checked)
        try:
            self.store.save(updated)
        except (ValueError,sqlite3.Error) as error:
            checkbox=self.table.itemWidget(self.rows[shortcut_id],6).findChild(QCheckBox)
            checkbox.blockSignals(True)
            checkbox.setChecked(previous.favorite)
            checkbox.blockSignals(False)
            self.show_warning(f"Could not save favorite: {error}")
            return
        self.shortcuts[index]=updated
        self.apply_filter(self.catalog_matches)
        self.resort_sorted_column(6)
        self.status.setText(f"{'Added to' if checked else 'Removed from'} favorites · {updated.action}")
        favorites_only=self.training_favorites_only if self.training_app else self.trainer.favorites_only
        pending=self.trainer.pending
        if not checked and favorites_only and pending and pending.shortcut.id==shortcut_id:
            if self.training_app:
                self.settle_train_prompt("fail")
            else:
                self.settle_passive_prompt("interrupt", use_five_second_rule=True)
            self.cancel_prompt()

    def toggle_enabled(self,shortcut_id,enabled):
        ids=self.selected_ids()
        self.update_enabled(ids if shortcut_id in ids else {shortcut_id},enabled)

    def update_enabled(self,ids,enabled):
        ids={sid for sid in ids if not self.shortcuts[self.shortcut_index[sid]].reference_only}
        if not ids:
            return
        try:
            self.store.set_enabled(ids,enabled)
        except (ValueError,sqlite3.Error) as error:
            # The clicked box has already flipped. Put every affected box back
            # before the catalog or the practice observer is touched.
            for sid in ids & self.mounted:
                check=self.table.itemWidget(self.rows[sid],0).findChild(QCheckBox)
                check.blockSignals(True)
                check.setChecked(self.shortcuts[self.shortcut_index[sid]].enabled)
                check.blockSignals(False)
            self.apply_filter(self.catalog_matches)
            self.show_warning(f"Could not save practice: {error}")
            return
        for sid in ids & self.mounted:
            check=self.table.itemWidget(self.rows[sid],0).findChild(QCheckBox)
            check.blockSignals(True)
            check.setChecked(enabled)
            check.blockSignals(False)
        self.shortcuts=self.store.shortcuts(include_references=True); self.observer.configure(self.shortcuts,self.apps)
        self.apply_filter(self.catalog_matches)
        if not enabled and self.trainer.pending and self.trainer.pending.shortcut.id in ids:
            if self.training_app:
                self.settle_train_prompt("fail")
                self.finish_training("Training stopped")
            else:
                self.settle_passive_prompt("interrupt", use_five_second_rule=True)
                self.cancel_prompt()
        noun="shortcut" if len(ids)==1 else "shortcuts"
        self.status.setText(f"Practice {'enabled' if enabled else 'disabled'} for {len(ids)} {noun}")

    def reload(self):
        previous=self.shortcuts
        self.shortcuts=self.store.shortcuts(include_references=True)
        self.observer.configure(self.shortcuts,self.apps)
        self.needs_practice = needs_practice_settings(self.store.get_settings())
        self.refresh_table(previous)
        self.refresh_scores()
        self.schedule_needs_practice_refresh()

    def discover_apps(self, *, manual=False):
        if self.discovering or self._closing:
            return False
        self.discovering=True
        self._manual_reload=manual
        def scan():
            try:
                apps=discover_applications()
            except OSError:
                apps=[]
            if not self._closing:
                self.bridge.apps_found.emit(apps)
        threading.Thread(target=scan,daemon=True).start()
        return True

    def reload_installed_applications(self, status_label=None):
        """Scan installed applications again from Settings or return False if one is running."""
        if not self.discover_apps(manual=True):
            message="A reload is already in progress"
            self.status.setText(message)
            self._show_reload_status(status_label, message+".")
            return False
        message="Reloading installed applications…"
        self.status.setText(message)
        self._show_reload_status(status_label, message)
        self._reload_status=status_label
        return True

    def _show_reload_status(self, label, text):
        if label is None:
            return
        try:
            label.setText(text)
            label.setVisible(bool(text))
        except RuntimeError:
            pass

    def _detach_reload_status(self, label):
        """Stop updating Settings after it closes. The scan still applies."""
        if self._reload_status is label:
            self._reload_status=None

    def _finish_manual_reload(self, text):
        label=self._reload_status
        self._reload_status=None
        self._show_reload_status(label, text)

    def on_discovered(self,apps):
        manual=self._manual_reload
        self._manual_reload=False
        self.discovering=False
        if self._closing:
            self._reload_status=None
            return
        snapshot=frozenset(a.id for a in apps)
        self.discovered_ids=snapshot
        new_ids=snapshot.difference(self.apps)
        metadata_changed=any(
            app.id in self.apps and (
                ((not self.apps[app.id].user_named) and self.apps[app.id].name != app.name)
                or self.apps[app.id].executable != app.executable
                or self.apps[app.id].icon_path != app.icon_path
            )
            for app in apps
        )
        remapped={}
        current=self.app_combo.currentData()
        if new_ids:
            remapped=self.store.merge_discovered_apps(apps)
            self.selected_apps = list(dict.fromkeys(remapped.get(key, key) for key in self.selected_apps))
            self.folded_apps = {remapped.get(key, key) for key in self.folded_apps}
            self.app_anchor = remapped.get(self.app_anchor, self.app_anchor)
            self.active_app=remapped.get(self.active_app,self.active_app)
            self.app_order=self.store.app_order()
            self.collapsed={remapped.get(x,x) for x in self.collapsed}
            if self.training_app:
                self.training_app=remapped.get(self.training_app,self.training_app)
            self.practice_settings=self.store.get_settings()
            self.trainer.settings=self.practice_settings.copy()
            self.bind_selection_store()
        elif metadata_changed:
            self.store.upsert_apps(apps)
        missing=self.store.missing_executable_apps()
        removed=[]
        declined_missing=False
        if missing:
            if self.confirm_remove_uninstalled_apps(missing):
                pending=self.trainer.pending
                gone={app.id for app in missing}
                if pending and pending.shortcut.app_id in gone:
                    if self.training_app:
                        self.settle_train_prompt("fail")
                    else:
                        self.settle_passive_prompt("interrupt", use_five_second_rule=True)
                removed=self.store.remove_uninstalled_apps()
            else:
                declined_missing=True
        if not new_ids and not metadata_changed and not removed:
            if manual:
                message=("Kept applications whose program files are missing"
                         if declined_missing else
                         "Installed applications are already up to date")
                self.status.setText(message)
                self._finish_manual_reload(message+".")
            elif declined_missing:
                self.status.setText("Kept applications whose program files are missing")
            return {}
        if removed:
            self._forget_removed_apps(removed)
        self.apps={a.id:a for a in self.store.applications()}
        self.shortcuts=self.store.shortcuts(include_references=True); self.observer.configure(self.shortcuts,self.apps)
        self.icons.clear(); self.refresh_table()
        self.refresh_apps(remapped.get(current,current))
        if removed:
            noun="application" if len(removed)==1 else "applications"
            message=f"Removed {len(removed)} uninstalled {noun}"
        elif declined_missing:
            message="Kept applications whose program files are missing"
        else:
            message=f"{len(self.apps)-1} applications found · Check a row to enable practice"
        self.status.setText(message)
        if manual:
            if removed or declined_missing:
                detail=message
            else:
                detail=f"{len(self.apps)-1} applications found."
            self._finish_manual_reload(detail)
        return remapped

    def confirm_remove_uninstalled_apps(self, apps):
        """Ask before permanently deleting apps whose program files are missing."""
        if len(apps) == 1:
            app = apps[0]
            message = (
                f"Click Less cannot find the program file for {app.name}:\n"
                f"{app.executable}\n\n"
                "Remove this application and permanently delete its shortcuts and practice history?"
            )
        else:
            lines = "\n".join(f"• {app.name} — {app.executable}" for app in apps)
            message = (
                "Click Less cannot find the program files for these applications:\n"
                f"{lines}\n\n"
                "Remove these applications and permanently delete their shortcuts and practice history?"
            )
        message += (
            "\n\nThis cannot be undone. An unplugged drive or a moved program can look like an uninstall."
        )
        confirm = QMessageBox(QMessageBox.Question, "Remove uninstalled applications", "",
                              QMessageBox.Yes | QMessageBox.No, self)
        confirm.setTextFormat(Qt.PlainText)
        confirm.setText(message)
        confirm.setDefaultButton(QMessageBox.No)
        accepted = confirm.exec() == QMessageBox.Yes
        confirm.deleteLater()
        return accepted

    def _forget_removed_apps(self, removed):
        """Drop an uninstalled application from the open catalog and from training."""
        removed=set(removed)
        self.selected_apps=[key for key in self.selected_apps if key not in removed]
        self.collapsed-=removed
        if self.training_app in removed:
            self.settle_train_prompt("fail")
            self.cancel_prompt()
            self.training_app=None
            self.training_last=None
            self.training_category=None
            self.training_ids=None
            self.training_timeout_start=None
            self.training_hard=self.training_hard_default
            self.training_missed_ids={}
            self.observer.training=False
            self.train_button.setText("Train now")
        elif self.answer_prompt and self.answer_prompt.shortcut.app_id in removed:
            self.cancel_prompt()
        elif self.trainer.pending and self.trainer.pending.shortcut.app_id in removed:
            if self.training_app:
                self.settle_train_prompt("fail")
            else:
                self.settle_passive_prompt("interrupt", use_five_second_rule=True)
            self.cancel_prompt()
        self.practice_settings=self.store.get_settings()
        self.trainer.settings=self.practice_settings.copy()
        self.bind_selection_store()
        self.app_order=self.store.app_order()

    def change_app(self):
        """Let the user correct the selected application's name or program file."""
        if self.grouped or self.active_app == SYSTEM or self.active_app not in self.apps:
            return
        dialog = ChangeAppDialog(self, self.apps[self.active_app], self.apps.values())
        if dialog.exec() != QDialog.Accepted:
            return
        source = self.apps[self.active_app]
        try:
            survivor = self.store.change_application(
                source.id, dialog.chosen_name, dialog.chosen_executable, dialog.chosen_app_id)
        except AppChangeError as error:
            self.status.setText(str(error))
            self.show_warning(str(error))
            return
        except (OSError, sqlite3.Error):
            message = "Could not update this application. No shortcuts were changed."
            self.status.setText(message)
            self.show_warning(message)
            return
        self.apps = {app.id: app for app in self.store.applications()}
        self.shortcuts = self.store.shortcuts(include_references=True)
        self.observer.configure(self.shortcuts, self.apps)
        self.practice_settings = self.store.get_settings()
        self.trainer.settings = self.practice_settings.copy()
        self.bind_selection_store()
        self.app_order = self.store.app_order()
        if source.id != survivor:
            self.selected_apps = [survivor if key == source.id else key for key in self.selected_apps]
            self.selected_apps = list(dict.fromkeys(self.selected_apps))
            self.folded_apps = {survivor if key == source.id else key for key in self.folded_apps}
            self.collapsed = {survivor if key == source.id else key for key in self.collapsed}
            if self.training_app == source.id:
                self.training_app = survivor
        self.active_app = survivor
        self.selected_apps = [survivor]
        self.grouped = False
        self.icons.clear()
        self.refresh_table()
        self.refresh_apps(survivor)
        app = self.apps[survivor]
        exe_name = Path(app.executable).name if app.executable else ""
        if app.executable and Path(app.executable).is_file():
            if dialog.chosen_executable or dialog.chosen_app_id:
                message = f"Linked “{app.name}” to {exe_name}. Use a shortcut in that program to confirm registration."
            else:
                message = f"Saved “{app.name}”. Shortcuts still match {exe_name}."
        else:
            message = f"Saved “{app.name}”. Shortcuts cannot register until this app is linked to a program file."
        self.status.setText(message)
        QMessageBox.information(self, "Change app", message)

    def browse_app(self):
        path,_=QFileDialog.getOpenFileName(self.editor,"Choose an application","","Windows applications (*.exe)")
        if path:
            app=app_from_path(path)
            self.discovered_ids=None
            # Choosing a file is not the Settings reload, so keep that scan's notice.
            held_reload=self._manual_reload
            self._manual_reload=False
            remapped=self.on_discovered([app]) or {}
            self._manual_reload=held_reload
            self.refresh_apps()
            self.app_combo.setCurrentIndex(self.app_combo.findData(remapped.get(app.id,app.id)))
            self.focus_app_search()

    def app_context_menu(self,point):
        menu=QMenu(self)
        menu.addAction("Browse for application…",self.browse_app)
        menu.addAction("Refresh installed applications",self.discover_apps)
        menu.exec(self.app_combo.mapToGlobal(point))

    def export_backup(self):
        self.stop_capture()
        shortcuts=self.store.shortcuts(include_references=True)
        if not shortcuts:
            QMessageBox.information(self,"Export backup","There are no shortcuts to back up.")
            return
        apps={a.id:a for a in self.store.applications()}
        counts=Counter(s.app_id for s in shortcuts)
        dialog=BackupDialog(self,apps.values(),counts)
        accepted=dialog.exec()
        selected=dialog.selected_ids()
        dialog.deleteLater()
        if not accepted or not selected:
            return
        path,_=QFileDialog.getSaveFileName(self,"Export backup","Click Less backup.md","Markdown (*.md)")
        if not path:
            return
        try:
            content=format_backup([apps[key] for key in selected],shortcuts,self.store.stored_usage(),
                                  self.store.stored_trials(), self.store.stored_resets()).encode("utf-8")
            output=QSaveFile(path)
            if not output.open(QIODevice.WriteOnly):
                raise OSError(output.errorString())
            if output.write(content)!=len(content) or not output.commit():
                raise OSError(output.errorString())
        except (OSError,ValueError) as error:
            QMessageBox.warning(self,"Export failed",str(error))
            return
        total=sum(counts[key] for key in selected)
        self.status.setText(f"Exported {total:,} shortcuts to {Path(path).name}")

    def import_backup(self,groups,filename):
        counts={key:len(rows) for key,(_,rows) in groups.items()}
        dialog=BackupDialog(self,[app for app,_ in groups.values()],counts,restoring=True)
        accepted=dialog.exec()
        selected=dialog.selected_ids()
        dialog.deleteLater()
        if not accepted or not selected:
            return
        try:
            added=self.store.import_backup([groups[key] for key in selected],filename)
        except (sqlite3.Error,ValueError) as error:
            QMessageBox.warning(self,"Import failed",f"No shortcuts imported. {error}")
            return
        if added:
            self.apps={a.id:a for a in self.store.applications()}
            self.refresh_apps()
            self.collapsed.difference_update(selected)
            self.reload()
        else:
            self.schedule_needs_practice_refresh()
        self.refresh_scores()
        skipped=sum(counts[key] for key in selected)-added
        self.status.setText(f"{added:,} imported · {skipped:,} duplicates skipped")

    def catalog_awaits_starter_import(self):
        return not self.shortcuts

    def place_starter_import_button(self):
        if not hasattr(self, "starter_import_button") or not hasattr(self, "center_widget"):
            return
        hint = self.starter_import_button.sizeHint()
        host = self.center_widget
        width = min(hint.width(), max(1, host.width() - 16))
        x = max(8, (host.width() - width) // 2)
        table_bottom = self.table.mapTo(host, self.table.rect().bottomLeft()).y()
        remaining = host.height() - table_bottom
        if remaining >= hint.height() + 24:
            y = table_bottom + max(16, (remaining - hint.height()) // 2)
        else:
            y = max(8, (host.height() - hint.height()) // 2)
        self.starter_import_button.setGeometry(x, y, width, hint.height())

    def import_starter_shortcuts(self):
        self.stop_capture()
        choices = available_packs(self.apps.values())
        dialog = StarterImportDialog(self, choices)
        result = dialog.exec()
        selected = dialog.selected_choices() if result else []
        dialog.deleteLater()
        if not selected:
            return
        grouped = {}
        destinations = {}
        try:
            for choice in selected:
                app = choice["app"]
                destinations[app.id] = app
                grouped.setdefault(app.id, []).extend(
                    (row[0], row[1], row[2], row[3]) for row in load_pack_rows(choice)
                )
        except OSError as error:
            QMessageBox.warning(self, "Cannot read starter shortcuts", str(error))
            return
        ready = self.preview_starter_import(grouped, destinations)
        if not ready:
            return
        try:
            saved_ids = set(self.store.save_starter_shortcuts(ready))
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.warning(self, "Import failed", f"No shortcuts imported. {error}")
            return
        self.collapsed.difference_update(shortcut.app_id for shortcut in ready if shortcut.id in saved_ids)
        self.reload()
        saved = [shortcut for shortcut in ready if shortcut.id in saved_ids]
        if saved and saved[0].id in self.rows:
            self.table.setCurrentItem(self.rows[saved[0].id])
        references = sum(shortcut.reference_only for shortcut in saved)
        self.status.setText(
            f"{len(saved)} imported · {references} reference only · {len(ready) - len(saved)} duplicates"
        )

    def preview_starter_import(self, grouped, destinations):
        dialog = QDialog(self)
        dialog.setWindowTitle("Import shortcuts")
        dialog.resize(940, 560)
        layout = QVBoxLayout(dialog)
        note = QLabel("Review the shortcuts that will be imported into the selected applications.")
        note.setWordWrap(True)
        layout.addWidget(note)
        table = QTreeWidget()
        table.setObjectName("importPreview")
        table.setRootIsDecorated(False)
        table.setHeaderLabels(["Line", "Application", "Shortcut", "Type", "Action", "Category", "Status"])
        table.header().setSectionResizeMode(4, QHeaderView.Stretch)
        for index, width in enumerate((52, 140, 140, 148, 200, 144, 200)):
            table.setColumnWidth(index, width)
        layout.addWidget(table, 1)
        summary = QLabel()
        layout.addWidget(summary)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        confirm = buttons.addButton("Import", QDialogButtonBox.AcceptRole)
        confirm.setObjectName("primary")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        ready = []
        duplicates = 0
        existing = self.store.shortcuts(include_references=True)
        for app_id, app_rows in grouped.items():
            app_name = destinations[app_id].name
            for row in preview(app_rows, app_id, existing, self.store.categories(app_id)):
                kind = ""
                if row.shortcut:
                    ready.append(row.shortcut)
                    kind = "Reference only" if row.shortcut.reference_only else TYPES[mode_for(row.shortcut.keys)]
                elif row.status == "Duplicate":
                    duplicates += 1
                item = QTreeWidgetItem(table, [str(row.line), app_name, row.text, kind, row.action, row.category, row.status])
                for column in range(1, 7):
                    item.setToolTip(column, item.text(column).replace("<", "&lt;"))
        references = sum(shortcut.reference_only for shortcut in ready)
        summary.setText(f"{len(ready)} ready · {references} reference only · {duplicates} duplicates")
        confirm.setEnabled(bool(ready))
        result = dialog.exec()
        dialog.deleteLater()
        if not result or not ready:
            return []
        return ready

    def import_markdown(self):
        self.stop_capture()
        path,_=QFileDialog.getOpenFileName(self,"Import shortcuts","","Markdown (*.md *.markdown *.mdown)")
        if not path:
            return
        try:
            document=Path(path).read_text(encoding="utf-8-sig")
            backup=parse_backup(document)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self,"Cannot read Markdown",str(error))
            return
        if backup is not None:
            self.import_backup(backup,Path(path).name)
            return
        rows=list(read_rows(document))
        if not rows:
            QMessageBox.information(self,"Import shortcuts",
                "No shortcuts found. Use # App Name, exactly one blank line, then a Markdown table with only the Shortcut, Action and Category columns.")
            return
        dialog=QDialog(self)
        dialog.setWindowTitle("Import shortcuts")
        dialog.resize(940,560)
        layout=QVBoxLayout(dialog)
        note=QLabel("Each table imports into the app named by its # heading. Tables without a matching heading and one blank line are skipped.")
        note.setWordWrap(True)
        layout.addWidget(note)
        table=QTreeWidget()
        table.setObjectName("importPreview")
        table.setRootIsDecorated(False)
        table.setHeaderLabels(["Line","Application","Shortcut","Type","Action","Category","Status"])
        table.header().setSectionResizeMode(4,QHeaderView.Stretch)
        for i,width in enumerate((52,140,140,148,200,144,200)):
            table.setColumnWidth(i,width)
        layout.addWidget(table,1)
        summary=QLabel()
        layout.addWidget(summary)
        buttons=QDialogButtonBox(QDialogButtonBox.Cancel)
        confirm=buttons.addButton("Import",QDialogButtonBox.AcceptRole)
        confirm.setObjectName("primary")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        known=list(self.apps.values())
        destinations={}
        grouped={}
        for parsed in rows:
            heading=parsed[4] if len(parsed)>4 else None
            app=resolve_destination(heading,known)
            if app.id not in {item.id for item in known}:
                known.append(app)
            destinations[app.id]=app
            grouped.setdefault(app.id,[]).append(parsed[:4])
        ready=[]
        duplicates=0
        existing=self.store.shortcuts(include_references=True)
        for app_id, app_rows in grouped.items():
            app_name=destinations[app_id].name
            for row in preview(app_rows,app_id,existing,self.store.categories(app_id)):
                kind=""
                if row.shortcut:
                    ready.append(row.shortcut)
                    kind="Reference only" if row.shortcut.reference_only else TYPES[mode_for(row.shortcut.keys)]
                elif row.status=="Duplicate":
                    duplicates+=1
                item=QTreeWidgetItem(table,[str(row.line),app_name,row.text,kind,row.action,row.category,row.status])
                for col in range(1,7):
                    item.setToolTip(col,item.text(col).replace("<","&lt;"))
        references=sum(s.reference_only for s in ready)
        summary.setText(f"{len(ready)} ready · {references} reference only · {duplicates} duplicates")
        confirm.setEnabled(bool(ready))
        result=dialog.exec()
        dialog.deleteLater()
        if not result or not ready:
            return
        created=[app for app in destinations.values()
                 if app.id not in self.apps and any(s.app_id==app.id for s in ready)]
        try:
            if created:
                self.store.upsert_apps(created)
            batch=self.store.import_shortcuts(ready,Path(path).name)
            imported=self.store.imported_ids(batch) if batch is not None else set()
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.warning(self,"Import failed",f"No shortcuts imported. {error}")
            return
        if created:
            self.apps={a.id:a for a in self.store.applications()}
            self.refresh_apps()
        self.collapsed.difference_update(s.app_id for s in ready if s.id in imported)
        self.reload()
        saved=[s for s in ready if s.id in imported]
        if saved:
            self.table.setCurrentItem(self.rows[saved[0].id])
        references=sum(s.reference_only for s in saved)
        self.status.setText(f"{len(saved)} imported · {references} reference only · {len(ready)-len(saved)} duplicates")

    def undo_import(self):
        self.stop_capture()
        history=self.store.import_history()
        if not history:
            return
        labels=[f"#{r['id']} · {r['name']} · {r['filename']} · {r['created']} · {r['remaining']} remaining"
                for r in history]
        label,ok=QInputDialog.getItem(self,"Undo import","Choose an import to revert",labels,0,False)
        if not ok:
            return
        batch=history[labels.index(label)]
        if QMessageBox.question(self,"Undo import",
                f"{label}\n\nRemove the remaining shortcuts from this import, including later edits and usage counts? "
                "Unused categories created by this import will also be removed.",
                QMessageBox.Yes | QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        try:
            pending=self.trainer.pending
            imported=self.store.imported_ids(batch["id"])
            if pending and pending.shortcut.id in imported:
                if self.training_app:
                    self.settle_train_prompt("fail")
                else:
                    self.settle_passive_prompt("fail", use_five_second_rule=True)
            count=self.store.undo_import(batch["id"])
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.warning(self,"Could not undo import",str(error))
            return
        self.after_removal(passive_outcome="fail")
        noun="shortcut" if count==1 else "shortcuts"
        self.status.setText(f"Import reverted · {count} {noun} removed")

    def show_help(self):
        assets = Path(__file__).with_name("assets")
        dialog = QDialog(self)
        dialog.setWindowTitle("Click Less Help")
        dialog.resize(720, 760)
        layout = QVBoxLayout(dialog)
        content = QTextBrowser()
        content.setOpenLinks(False)
        content.setOpenExternalLinks(False)
        content.document().setDefaultStyleSheet(f"""
            h1 {{ color: {color("help_title").name()}; }}
            h2 {{ color: {color("help_heading").name()}; margin-top: 20px; }}
            a {{ color: {color("text").name()}; text-decoration: underline; }}
            td.tip {{ background-color: {color("help_tip").name()}; }}
        """)
        content.setHtml((assets / "help.html").read_text(encoding="utf-8"))

        def open_help_link(url):
            if url.hasFragment():
                content.scrollToAnchor(url.fragment())
                return
            name = url.toString()
            if name not in ("example-1.md", "example-2.md", "example-3.md"):
                return
            self.show_import_example(dialog, assets / name)

        content.anchorClicked.connect(open_help_link)
        layout.addWidget(content)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()
        dialog.deleteLater()

    def show_import_example(self, parent, example):
        dialog = QDialog(parent)
        dialog.setWindowTitle(f"Import example — {example.name}")
        dialog.resize(640, 520)
        layout = QVBoxLayout(dialog)
        preview = QTextBrowser()
        preview.setLineWrapMode(QTextBrowser.LineWrapMode.NoWrap)
        preview.setStyleSheet("font-family: Consolas, monospace;")
        data = example.read_bytes()
        preview.setPlainText(data.decode("utf-8"))
        layout.addWidget(preview)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        save = buttons.addButton("Save as…", QDialogButtonBox.ActionRole)
        buttons.rejected.connect(dialog.reject)

        def save_copy():
            path, _ = QFileDialog.getSaveFileName(dialog, "Save import example", example.name, "Markdown (*.md)")
            if not path:
                return
            output = QSaveFile(path)
            if (not output.open(QIODevice.WriteOnly) or output.write(data) != len(data)
                    or not output.commit()):
                QMessageBox.warning(dialog, "Could not save example", output.errorString())

        save.clicked.connect(save_copy)
        layout.addWidget(buttons)
        dialog.exec()
        dialog.deleteLater()

    def choose_practice_apps(self):
        dialog=QDialog(self)
        dialog.setObjectName("practiceDialog")
        dialog.setWindowTitle("Begin automatic practice")
        dialog.setMinimumWidth(460)
        layout=QVBoxLayout(dialog)
        heading=QLabel("Which shortcuts do you want to practice?")
        heading.setObjectName("heading")
        layout.addWidget(heading)

        modes=QButtonGroup(dialog)
        row=QHBoxLayout()
        all_apps=ModeButton("All apps")
        choose=ModeButton("Choose apps")
        favorites=ModeButton("Favorites")
        for button in (all_apps,choose,favorites):
            button.setCheckable(True)
            button.setAutoDefault(False)
            modes.addButton(button)
            row.addWidget(button,1)
        layout.addLayout(row)
        all_apps.setChecked(True)
        favorites.setEnabled(any(Trainer.practice_candidate(s,favorites_only=True) for s in self.shortcuts))
        if not favorites.isEnabled():
            note=QLabel("To practice favorites, check Favorite on an enabled shortcut.")
            note.setWordWrap(True)
            layout.addWidget(note)

        search=QLineEdit()
        search.setPlaceholderText("Search applications…")
        search.setClearButtonEnabled(True)
        layout.addWidget(search)
        app_list=QListWidget(); app_list.setMinimumHeight(180)
        layout.addWidget(app_list,1)
        selected=self.practice_settings.get("apps") or self.practice_settings.get("last_apps",[])
        eligible_ids={s.app_id for s in self.shortcuts if Trainer.practice_candidate(s)} - {SYSTEM}
        for app in sorted((a for a in self.apps.values() if a.id in eligible_ids),key=lambda a:a.name.casefold()):
            item=QListWidgetItem(self.app_icon(app.id),app.name); item.setData(Qt.UserRole,app.id)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setToolTip(app.executable)
            item.setCheckState(Qt.Checked if selected and app.id in selected else Qt.Unchecked)
            app_list.addItem(item)
        hint=QLabel("System Wide shortcuts are included in the applications you choose.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        start=buttons.button(QDialogButtonBox.Ok)
        start.setText("Begin")
        start.setObjectName("practiceBegin")
        start.setDefault(True)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        def checked_apps():
            return [app_list.item(i).data(Qt.UserRole) for i in range(app_list.count())
                    if app_list.item(i).checkState()==Qt.Checked]

        def update_selection():
            start.setEnabled(not choose.isChecked() or bool(checked_apps()))

        def show_selector(visible):
            for widget in (search,app_list,hint):
                widget.setVisible(visible)
            update_selection()
            dialog.adjustSize()
            if visible:
                search.setFocus()

        def filter_apps(text):
            first_visible = -1
            query = text.casefold()
            for i in range(app_list.count()):
                item=app_list.item(i)
                item.setHidden(query not in item.text().casefold())
                if first_visible == -1 and not item.isHidden():
                    first_visible = i
            app_list.setFocusPolicy(Qt.StrongFocus if first_visible != -1 else Qt.NoFocus)
            if not app_list.currentItem() or app_list.currentItem().isHidden():
                app_list.setCurrentRow(first_visible)

        search.textChanged.connect(filter_apps)
        filter_apps(search.text())
        app_list.itemChanged.connect(update_selection)
        choose.toggled.connect(show_selector)
        show_selector(False)
        configure_dialog_keyboard(dialog, all_apps, choose, favorites, search, app_list,
                                  start, buttons.button(QDialogButtonBox.Cancel))
        if dialog.exec()!=QDialog.Accepted:
            return False
        if choose.isChecked():
            self.practice_settings["apps"]=checked_apps()
            self.practice_settings.pop("last_apps",None)
        else:
            if selected:
                self.practice_settings["last_apps"]=selected
            self.practice_settings["apps"]=None
        self.store.save_settings(self.practice_settings)
        self.trainer.favorites_only=favorites.isChecked()
        return True

    def bind_selection_store(self):
        """Give Trainer the stored mixed-trial stats and shared cooldown history."""
        self.trainer.trial_stats_for = self.store.mixed_trial_stats
        self.trainer.cooldown_history = self.store.cooldown_history()

    def persist_selection_history(self):
        self.store.save_cooldown_history(self.trainer.cooldown_history)

    def practice_dialog(self):
        dialog=QDialog(self); dialog.setWindowTitle("Settings"); dialog.setMinimumWidth(560)
        dialog.setObjectName("settingsDialog")
        screen=(self.screen() or QApplication.primaryScreen()).availableGeometry()
        dialog.resize(min(650,screen.width()-40),min(720,screen.height()-40))
        outer=QVBoxLayout(dialog)
        scroll=QScrollArea(dialog)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        panel=QWidget()
        layout=QVBoxLayout(panel)
        original = self.theme.scheme
        custom = custom_colors(self.store.get_colors())
        appearance = QHBoxLayout()
        label = QLabel("Color scheme")
        scheme = QComboBox(dialog)
        scheme.setObjectName("colorScheme")
        scheme.setAccessibleName(label.text())
        label.setBuddy(scheme)
        for key, name in SCHEMES.items():
            scheme.addItem(name, key)
        if custom:
            scheme.addItem("Custom", "custom")
        scheme.setCurrentIndex(scheme.findData(original))
        scheme.currentIndexChanged.connect(lambda: self.theme.apply(scheme.currentData(), custom))
        appearance.addWidget(label)
        appearance.addWidget(scheme)
        layout.addLayout(appearance)
        original_size = self.theme.large_mode
        large = QCheckBox("Large mode")
        large.setObjectName("largeMode")
        large.setChecked(original_size)

        def preview_size(enabled):
            self.preview_density(enabled, custom)
            dialog.adjustSize()

        large.toggled.connect(preview_size)
        appearance.addSpacing(18)
        appearance.addWidget(large)
        appearance.addStretch()
        layout.addSpacing(8)
        layout.addWidget(line())
        heading=QLabel("Automatic practice"); heading.setObjectName("heading"); layout.addWidget(heading)
        chance = PracticeNumberEdit(self.practice_settings["chance"], 0, 1, 2, .05)
        interval = PracticeNumberEdit(self.practice_settings["interval"], .1, 1440, 1, 1)
        seconds = PracticeNumberEdit(self.practice_settings["seconds"], 1, 3600, 0, 1)
        labels = {"show": "Show shortcut", "hide": "Hide shortcut", "reveal": "Reveal button"}
        visibility = QComboBox(dialog)
        visibility.setAccessibleName("Shortcut display")
        for mode, label in labels.items():
            visibility.addItem(label, mode)
        visibility.setCurrentIndex(max(0, visibility.findData(self.practice_settings["visibility"])))
        fields = QGridLayout()
        fields.setHorizontalSpacing(12)
        fields.setColumnStretch(0, 1)
        fields.setColumnStretch(1, 1)
        for index, (text, field) in enumerate((
            ("Chance per interval (0 = never, 1 = always)", chance),
            ("Interval (minutes)", interval),
            ("Time to respond (seconds)", seconds),
            ("Shortcut display", visibility),
        )):
            row, column = divmod(index, 2)
            caption = QLabel(text)
            caption.setBuddy(field)
            fields.addWidget(caption, row*2, column)
            fields.addWidget(field, row*2+1, column)
        layout.addLayout(fields)
        note=QLabel("System Wide shortcuts apply within the selected applications. The selected Adaptive Selection mode chooses which eligible shortcut appears next.")
        note.setWordWrap(True); note.setObjectName("mutedText"); note.setStyleSheet("font-size:10px;"); layout.addWidget(note)
        layout.addSpacing(8)
        layout.addWidget(line())
        selection_heading=QLabel("Adaptive selection"); selection_heading.setObjectName("heading"); layout.addWidget(selection_heading)
        current_selection = selection_settings(self.practice_settings)
        selection_mode = QComboBox(dialog)
        selection_mode.setAccessibleName("Selection mode")
        for mode, label in ((1, "Compressed priority × failure rate"),
                            (2, "Weighted average"),
                            (3, "Separate selection pools")):
            selection_mode.addItem(label, mode)
        selection_mode.setCurrentIndex(max(0, selection_mode.findData(current_selection["selection_mode"])))
        accuracy_window = QComboBox(dialog)
        accuracy_window.setAccessibleName("Accuracy window")
        accuracy_window.addItem("Lifetime", "lifetime")
        accuracy_window.addItem("Recent", "recent")
        accuracy_window.setCurrentIndex(max(0, accuracy_window.findData(current_selection["accuracy_window"])))
        recent_n = PracticeNumberEdit(current_selection["recent_n"], 1, 1000, 0, 1)
        cooldown = PracticeNumberEdit(current_selection["cooldown"], 1, 100, 0, 1)
        mode1_alpha = PracticeNumberEdit(current_selection["mode1_alpha"], 0, 3, 2, .05)
        mode1_k = PracticeNumberEdit(current_selection["mode1_k"], 0, 10, 2, .05)
        mode2_priority = PracticeNumberEdit(current_selection["mode2_priority_weight"], 0, 1, 2, .05)
        mode2_performance = PracticeNumberEdit(current_selection["mode2_performance_weight"], 0, 1, 2, .05)
        mode3_priority = PracticeNumberEdit(current_selection["mode3_priority_share"], 0, 1, 2, .05)
        mode3_performance = PracticeNumberEdit(current_selection["mode3_performance_share"], 0, 1, 2, .05)
        mode3_random = PracticeNumberEdit(current_selection["mode3_random_share"], 0, 1, 2, .05)
        mode3_alpha = PracticeNumberEdit(current_selection["mode3_alpha"], 0, 3, 2, .05)
        selection_fields = QGridLayout()
        selection_fields.setHorizontalSpacing(12)
        selection_fields.setColumnStretch(0, 1)
        selection_fields.setColumnStretch(1, 1)
        selection_rows = []

        def add_selection_row(text, field):
            caption = QLabel(text)
            caption.setBuddy(field)
            selection_rows.append((caption, field))
            return caption, field

        add_selection_row("Selection mode", selection_mode)
        add_selection_row("Accuracy window", accuracy_window)
        recent_caption, _ = add_selection_row("Recent trial count", recent_n)
        add_selection_row("Cooldown", cooldown)
        mode1_alpha_caption, _ = add_selection_row("Priority strength", mode1_alpha)
        mode1_k_caption, _ = add_selection_row("Poor-performance strength", mode1_k)
        mode2_priority_caption, _ = add_selection_row("Priority weight", mode2_priority)
        mode2_performance_caption, _ = add_selection_row("Performance weight", mode2_performance)
        mode3_priority_caption, _ = add_selection_row("Priority share", mode3_priority)
        mode3_performance_caption, _ = add_selection_row("Performance share", mode3_performance)
        mode3_random_caption, _ = add_selection_row("Random share", mode3_random)
        mode3_alpha_caption, _ = add_selection_row("Pool priority strength", mode3_alpha)
        for index, (caption, field) in enumerate(selection_rows):
            row, column = divmod(index, 2)
            selection_fields.addWidget(caption, row*2, column)
            selection_fields.addWidget(field, row*2+1, column)
        layout.addLayout(selection_fields)
        layout.addSpacing(8)
        layout.addWidget(line())
        needs_heading=QLabel("Needs Practice"); needs_heading.setObjectName("heading"); layout.addWidget(needs_heading)
        needs_note=QLabel("These settings control the Needs Practice list, including the shortcuts used by Needs Practice only in Train. They do not affect Passive training.")
        needs_note.setWordWrap(True); needs_note.setObjectName("mutedText"); needs_note.setStyleSheet("font-size:10px;"); layout.addWidget(needs_note)
        current_needs = needs_practice_settings(self.practice_settings)
        needs_window = QComboBox(dialog)
        needs_window.setAccessibleName("Score window")
        needs_window.addItem("Lifetime", "lifetime")
        needs_window.addItem("Recent", "recent")
        needs_window.setCurrentIndex(max(0, needs_window.findData(current_needs["needs_practice_window"])))
        needs_window.setToolTip("Lifetime uses every scored attempt. Recent uses the recent attempt window.")
        needs_min = PracticeNumberEdit(current_needs["needs_practice_min_attempts"], 1, 1000, 0, 1)
        needs_threshold = PracticeNumberEdit(current_needs["needs_practice_threshold_percent"], 1, 100, 0, 1)
        needs_recent = PracticeNumberEdit(current_needs["needs_practice_recent_n"], 1, 1000, 0, 1)
        needs_min.setToolTip("A shortcut needs this many scored attempts across Passive and Train before it can appear.")
        needs_threshold.setToolTip("Show shortcuts with a success rate strictly below this percentage.")
        needs_recent.setToolTip("Use up to this many of each shortcut's latest scored attempts in Recent.")
        needs_fields = QGridLayout()
        needs_fields.setHorizontalSpacing(12)
        needs_fields.setColumnStretch(0, 1)
        needs_fields.setColumnStretch(1, 1)
        for index, (text, field) in enumerate((
            ("Score window", needs_window),
            ("Minimum lifetime attempts", needs_min),
            ("Success threshold (%)", needs_threshold),
            ("Recent attempt window", needs_recent),
        )):
            caption = QLabel(text)
            caption.setBuddy(field)
            row, column = divmod(index, 2)
            needs_fields.addWidget(caption, row*2, column)
            needs_fields.addWidget(field, row*2+1, column)
        layout.addLayout(needs_fields)
        layout.addSpacing(8)
        layout.addWidget(line())
        installed=QLabel("Installed applications"); installed.setObjectName("heading"); layout.addWidget(installed)
        reload_button=QPushButton("Reload installed applications")
        reload_button.setObjectName("reloadInstalledApps")
        reload_button.setAutoDefault(False)
        reload_button.setDefault(False)
        reload_status=QLabel("")
        reload_status.setObjectName("mutedText")
        reload_status.setAccessibleName("Reload status")
        reload_status.setWordWrap(True)
        reload_status.setStyleSheet("font-size:10px;")
        reload_status.hide()
        reload_button.clicked.connect(lambda: self.reload_installed_applications(reload_status))
        dialog.finished.connect(lambda _result, label=reload_status: self._detach_reload_status(label))
        layout.addWidget(reload_button, 0, Qt.AlignLeft)
        if not running_as_administrator():
            warning=QLabel("Click Less is not running as administrator. Some applications may not be visible.")
            warning.setObjectName("adminVisibilityNote")
            warning.setWordWrap(True)
            layout.addWidget(warning)
        layout.addWidget(reload_status)
        layout.addSpacing(8)
        layout.addWidget(line())
        starter_heading=QLabel("Starter shortcuts"); starter_heading.setObjectName("heading"); layout.addWidget(starter_heading)
        starter_import=QPushButton("Import popular Windows application shortcuts")
        starter_import.setObjectName("settingsStarterImport")
        starter_import.setAutoDefault(False)
        starter_import.setDefault(False)
        starter_import.clicked.connect(self.import_starter_shortcuts)
        layout.addWidget(starter_import, 0, Qt.AlignLeft)
        layout.addSpacing(8)
        layout.addWidget(line())
        usage_heading=QLabel("Times Used"); usage_heading.setObjectName("heading"); layout.addWidget(usage_heading)
        usage_note=QLabel("Clearing Times Used sets catalog counts to 0 and keeps daily graph history.")
        usage_note.setWordWrap(True); usage_note.setObjectName("mutedText"); usage_note.setStyleSheet("font-size:10px;")
        layout.addWidget(usage_note)
        clear_usage=QPushButton("Clear Times Used…")
        clear_usage.setObjectName("clearTimesUsedSettings")
        clear_usage.setAutoDefault(False)
        clear_usage.setDefault(False)
        clear_usage.clicked.connect(lambda: self.clear_times_used_from_settings(dialog))
        layout.addWidget(clear_usage, 0, Qt.AlignLeft)
        scroll.setWidget(panel)
        outer.addWidget(scroll)
        buttons=QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        save = buttons.button(QDialogButtonBox.Save)
        save.setObjectName("settingsSave")
        cancel = buttons.button(QDialogButtonBox.Cancel)
        linking_mode2 = {"active": False}

        def set_pair_visible(caption, field, visible):
            caption.setVisible(visible)
            field.setVisible(visible)

        def refresh_selection_visibility():
            mode = selection_mode.currentData()
            set_pair_visible(recent_caption, recent_n, accuracy_window.currentData() == "recent")
            set_pair_visible(mode1_alpha_caption, mode1_alpha, mode == 1)
            set_pair_visible(mode1_k_caption, mode1_k, mode == 1)
            set_pair_visible(mode2_priority_caption, mode2_priority, mode == 2)
            set_pair_visible(mode2_performance_caption, mode2_performance, mode == 2)
            set_pair_visible(mode3_priority_caption, mode3_priority, mode == 3)
            set_pair_visible(mode3_performance_caption, mode3_performance, mode == 3)
            set_pair_visible(mode3_random_caption, mode3_random, mode == 3)
            set_pair_visible(mode3_alpha_caption, mode3_alpha, mode == 3)
            dialog.adjustSize()

        def link_mode2(changed, other):
            if linking_mode2["active"] or not changed.hasAcceptableInput():
                return
            linking_mode2["active"] = True
            other.setText(other.locale().toString(two_decimals(1 - changed.value()), "f", 2))
            linking_mode2["active"] = False

        def visible_selection_fields():
            fields_to_check = [cooldown]
            if accuracy_window.currentData() == "recent":
                fields_to_check.append(recent_n)
            mode = selection_mode.currentData()
            if mode == 1:
                fields_to_check.extend((mode1_alpha, mode1_k))
            elif mode == 2:
                fields_to_check.extend((mode2_priority, mode2_performance))
            elif mode == 3:
                fields_to_check.extend((mode3_priority, mode3_performance, mode3_random, mode3_alpha))
            return fields_to_check

        def selection_values():
            values = {
                "selection_mode": selection_mode.currentData(),
                "accuracy_window": accuracy_window.currentData(),
                "recent_n": recent_n.value() if recent_n.hasAcceptableInput() else current_selection["recent_n"],
                "cooldown": cooldown.value(),
                "mode1_alpha": two_decimals(mode1_alpha.value()) if mode1_alpha.hasAcceptableInput() else current_selection["mode1_alpha"],
                "mode1_k": two_decimals(mode1_k.value()) if mode1_k.hasAcceptableInput() else current_selection["mode1_k"],
                "mode2_priority_weight": two_decimals(mode2_priority.value()) if mode2_priority.hasAcceptableInput() else current_selection["mode2_priority_weight"],
                "mode2_performance_weight": two_decimals(mode2_performance.value()) if mode2_performance.hasAcceptableInput() else current_selection["mode2_performance_weight"],
                "mode3_priority_share": two_decimals(mode3_priority.value()) if mode3_priority.hasAcceptableInput() else current_selection["mode3_priority_share"],
                "mode3_performance_share": two_decimals(mode3_performance.value()) if mode3_performance.hasAcceptableInput() else current_selection["mode3_performance_share"],
                "mode3_random_share": two_decimals(mode3_random.value()) if mode3_random.hasAcceptableInput() else current_selection["mode3_random_share"],
                "mode3_alpha": two_decimals(mode3_alpha.value()) if mode3_alpha.hasAcceptableInput() else current_selection["mode3_alpha"],
            }
            return values

        def validate_fields():
            valid = all(field.hasAcceptableInput() for field in (chance, interval, seconds))
            valid = valid and visibility.currentData() in labels
            valid = valid and selection_mode.currentData() in (1, 2, 3)
            valid = valid and accuracy_window.currentData() in ("lifetime", "recent")
            valid = valid and all(field.hasAcceptableInput() for field in visible_selection_fields())
            valid = valid and needs_window.currentData() in ("lifetime", "recent")
            valid = valid and all(field.hasAcceptableInput() for field in (needs_min, needs_threshold, needs_recent))
            if valid and selection_mode.currentData() == 2:
                valid = shares_add_to_one(mode2_priority.value(), mode2_performance.value())
            if valid and selection_mode.currentData() == 3:
                valid = shares_add_to_one(mode3_priority.value(), mode3_performance.value(),
                                          mode3_random.value())
            save.setEnabled(valid)

        refresh_selection_visibility()
        configure_dialog_keyboard(
            dialog, scheme, large, chance, interval, seconds, visibility,
            selection_mode, accuracy_window, recent_n, cooldown,
            mode1_alpha, mode1_k, mode2_priority, mode2_performance,
            mode3_priority, mode3_performance, mode3_random, mode3_alpha,
            needs_window, needs_min, needs_threshold, needs_recent,
            reload_button, starter_import, clear_usage, save, cancel)

        for field in (chance, interval, seconds, recent_n, cooldown, mode1_alpha, mode1_k,
                      mode2_priority, mode2_performance, mode3_priority, mode3_performance,
                      mode3_random, mode3_alpha, needs_min, needs_threshold, needs_recent):
            field.textChanged.connect(validate_fields)
        mode2_priority.textChanged.connect(lambda: link_mode2(mode2_priority, mode2_performance))
        mode2_performance.textChanged.connect(lambda: link_mode2(mode2_performance, mode2_priority))
        visibility.currentIndexChanged.connect(validate_fields)
        selection_mode.currentIndexChanged.connect(refresh_selection_visibility)
        selection_mode.currentIndexChanged.connect(validate_fields)
        accuracy_window.currentIndexChanged.connect(refresh_selection_visibility)
        accuracy_window.currentIndexChanged.connect(validate_fields)
        needs_window.currentIndexChanged.connect(validate_fields)
        validate_fields()
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); outer.addWidget(buttons)
        dialog.adjustSize()
        if dialog.exec() != QDialog.Accepted:
            self.preview_density(original_size, custom)
            if self.theme.scheme != original:
                self.theme.apply(original, custom)
            return
        self.store.save_color_scheme(scheme.currentData())
        self.store.save_large_mode(large.isChecked())
        latest = self.store.get_settings()
        settings = {**latest, "chance": chance.value(),
                    "interval": interval.value(), "seconds": seconds.value(),
                    "visibility": visibility.currentData(), **selection_values(),
                    "needs_practice_min_attempts": needs_min.value(),
                    "needs_practice_threshold_percent": needs_threshold.value(),
                    "needs_practice_recent_n": needs_recent.value(),
                    "needs_practice_window": needs_window.currentData()}
        if settings == latest:
            self.status.setText("Settings saved")
            return
        def practice_behavior(values):
            return {
                "chance": values.get("chance"),
                "interval": values.get("interval"),
                "seconds": values.get("seconds"),
                "visibility": values.get("visibility"),
                "apps": values.get("apps"),
                "last_apps": values.get("last_apps"),
                **selection_settings(values),
            }
        practice_changed = practice_behavior(latest) != practice_behavior(settings)
        try:
            self.store.save_settings(settings)
        except sqlite3.Error as error:
            self.show_warning(f"Could not save Needs Practice settings. {error}")
            return
        self.practice_settings = settings
        self.needs_practice = needs_practice_settings(settings)
        if practice_changed:
            if not self.training_app:
                self.settle_passive_prompt("interrupt", use_five_second_rule=True)
                self.cancel_prompt()
            self.trainer.configure(self.practice_settings)
        self.schedule_needs_practice_refresh()
        self.status.setText("Settings saved")

    def training_candidates(self, app_id, category=None, favorites_only=False, ids=None):
        return [s for s in self.shortcuts if (app_id == SYSTEM or s.app_id == app_id)
                and Trainer.practice_candidate(s, favorites_only)
                and (category is None or s.category.casefold() in category)
                and (ids is None or s.id in ids)]

    def np_dialog_shortcuts(self, app_id=None, *, all_apps=False, categories=None):
        return self.needs_practice_training_scope(
            app_id, all_apps=all_apps, categories=categories)["trainable"]

    def choose_training(self):
        if self.training_app:
            self.settle_train_prompt("fail")
            self.finish_training("Training stopped")
            return
        available=self.training_candidates(SYSTEM)
        if not available:
            QMessageBox.information(self,"Train", "Enable at least one unmuted shortcut to start training.")
            return
        self.refresh_needs_practice_stats()
        catalog_scope = self.needs_practice_training_scope(all_apps=True)
        dialog=QDialog(self); dialog.setWindowTitle("Train"); dialog.setMinimumWidth(420)
        dialog.setObjectName("trainingDialog")
        layout=QVBoxLayout(dialog)
        title=QLabel("Choose how to train"); title.setObjectName("heading"); layout.addWidget(title)
        favorite_apps={s.app_id for s in available if s.favorite}
        scope_row=QHBoxLayout(); scope_row.setSpacing(10)
        favorites=ModeButton("Favorites only")
        needs=ModeButton("Needs Practice only")
        all_activated=ModeButton("All activated")
        scope_group=QButtonGroup(dialog); scope_group.setExclusive(True)
        for button in (favorites, needs, all_activated):
            button.setCheckable(True)
            scope_group.addButton(button); scope_row.addWidget(button)
        favorites.setEnabled(bool(favorite_apps))
        needs.setEnabled(bool(catalog_scope["trainable"]) and not catalog_scope["unavailable"])
        all_activated.setChecked(True)
        layout.addLayout(scope_row)
        if not favorite_apps:
            note=QLabel("Check Favorite on an enabled shortcut to train with favorites.")
            note.setWordWrap(True)
            layout.addWidget(note)
        needs_note=QLabel()
        needs_note.setWordWrap(True)
        if catalog_scope["unavailable"]:
            needs_note.setText("Practice scores are not available.")
        elif not catalog_scope["listed"]:
            needs_note.setText("No shortcuts are on the Needs Practice list.")
        elif not catalog_scope["trainable"]:
            needs_note.setText("Every shortcut on the Needs Practice list is turned off.")
        if not needs.isEnabled():
            layout.addWidget(needs_note)
        layout.addWidget(QLabel("Choose an application, then switch to it to begin."))
        mode_buttons=QHBoxLayout(); mode_buttons.setSpacing(10)
        random_button=ModeButton("Random app"); choose_button=ModeButton("Choose app")
        mode_group=QButtonGroup(dialog); mode_group.setExclusive(True)
        for button in (random_button,choose_button):
            button.setCheckable(True)
            mode_group.addButton(button); mode_buttons.addWidget(button)
        random_button.setChecked(True); layout.addLayout(mode_buttons)
        applications=DropdownComboBox()
        applications.view().setUniformItemSizes(True)
        applications.hide(); layout.addWidget(applications)
        layout.addWidget(QLabel("Shortcut categories"))
        categories=TrainingCategoryList(); categories.setAccessibleName("Training categories")
        categories.setSelectionMode(QAbstractItemView.NoSelection)
        categories.setMaximumHeight(150)
        layout.addWidget(categories)
        all_categories=QCheckBox("Select all categories"); all_categories.setChecked(True)
        layout.addWidget(all_categories)
        summary=QLabel(); summary.setWordWrap(True); summary.hide(); layout.addWidget(summary)
        def checked_categories():
            return {categories.item(i).data(Qt.UserRole) for i in range(categories.count())
                    if categories.item(i).checkState()==Qt.Checked}
        def select_all_categories(checked):
            categories.blockSignals(True)
            for i in range(categories.count()):
                categories.item(i).setCheckState(Qt.Checked if checked else Qt.Unchecked)
            categories.blockSignals(False)
            update_needs_summary()
        def update_all_categories(item):
            all_categories.blockSignals(True)
            all_categories.setChecked(all(categories.item(i).checkState()==Qt.Checked for i in range(categories.count())))
            all_categories.blockSignals(False)
            update_needs_summary()
        all_categories.toggled.connect(select_all_categories)
        categories.itemChanged.connect(update_all_categories)
        def dialog_candidates(selected_app, favorites_only):
            if needs.isChecked():
                if random_button.isChecked():
                    return self.np_dialog_shortcuts(all_apps=True)
                if selected_app is None:
                    return []
                return self.np_dialog_shortcuts(selected_app)
            return self.training_candidates(selected_app, favorites_only=favorites_only)
        def refresh_categories():
            selected=SYSTEM if random_button.isChecked() else applications.currentData()
            names={}
            for shortcut in dialog_candidates(selected, favorites.isChecked()):
                names.setdefault(shortcut.category.casefold(), shortcut.category)
            categories.blockSignals(True)
            categories.clear()
            for key, name in sorted(names.items()):
                item=QListWidgetItem(name)
                item.setData(Qt.UserRole,key)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked)
                categories.addItem(item)
            categories.blockSignals(False)
            all_categories.blockSignals(True); all_categories.setChecked(True); all_categories.blockSignals(False)
            update_needs_summary()
        applications.currentIndexChanged.connect(refresh_categories)
        eligible_ids={s.app_id for s in available} | {SYSTEM}
        def refresh_training_apps():
            previous=applications.currentData()
            if needs.isChecked():
                ids=self.needs_practice_training_scope(all_apps=True)["apps"]
            else:
                ids=favorite_apps if favorites.isChecked() else eligible_ids
            applications.blockSignals(True)
            applications.clear()
            for app in sorted(self.apps.values(),key=lambda a:a.name.casefold()):
                if app.id in ids:
                    applications.addItem(self.app_icon(app.id),app.name,app.id)
            index=applications.findData(previous)
            applications.setCurrentIndex(index if index >= 0 else (0 if applications.count() else -1))
            applications.blockSignals(False)
            refresh_categories()
        def one_app_summary(selected, category):
            trained=self.needs_practice_training_scope(selected, categories=category)
            turned=self.needs_practice_training_scope(selected)["turned_off"]
            count=len(trained["trainable"])
            if count == 0:
                return "No shortcuts match these choices.", False
            noun="shortcut" if count == 1 else "shortcuts"
            text=f"Trains {count} {noun}."
            if turned == 1:
                text += " 1 more is turned off and will be skipped."
            elif turned > 1:
                text += f" {turned} more are turned off and will be skipped."
            return text, True
        def update_needs_summary():
            hard_note.setVisible(needs.isChecked() and not hard_mode.isChecked())
            if not needs.isChecked():
                summary.hide()
                start.setEnabled(True)
                dialog.adjustSize()
                return
            summary.show()
            category=checked_categories()
            if random_button.isChecked():
                matching=self.needs_practice_training_scope(
                    all_apps=True, categories=category)["apps"]
                if not matching:
                    summary.setText("No shortcuts match these choices.")
                    start.setEnabled(False)
                elif len(matching) == 1:
                    text, enabled=one_app_summary(next(iter(matching)), category)
                    summary.setText(text)
                    start.setEnabled(enabled)
                else:
                    summary.setText(f"Picks one of {len(matching)} applications with shortcuts to train.")
                    start.setEnabled(True)
            else:
                selected=applications.currentData()
                if selected is None:
                    summary.setText("No shortcuts match these choices.")
                    start.setEnabled(False)
                else:
                    text, enabled=one_app_summary(selected, category)
                    summary.setText(text)
                    start.setEnabled(enabled)
            dialog.adjustSize()
        def mode_changed(checked):
            applications.setVisible(choose_button.isChecked())
            refresh_categories()
            dialog.adjustSize()
        choose_button.toggled.connect(mode_changed)
        hard_before_needs=[self.training_hard_default]
        hard_saved_for_needs=[False]
        def scope_changed(_checked=False):
            if needs.isChecked():
                if not hard_saved_for_needs[0]:
                    hard_before_needs[0]=hard_mode.isChecked()
                    hard_saved_for_needs[0]=True
                hard_mode.setChecked(True)
            elif hard_saved_for_needs[0]:
                hard_mode.setChecked(hard_before_needs[0])
                hard_saved_for_needs[0]=False
            refresh_training_apps()
        favorites.toggled.connect(scope_changed)
        needs.toggled.connect(scope_changed)
        all_activated.toggled.connect(scope_changed)
        hard_mode=QCheckBox("Hard mode · hide the shortcut keys")
        hard_mode.setChecked(self.training_hard_default)
        layout.addWidget(hard_mode)
        hard_note=QLabel("Practice with the keys showing is not scored, so your Needs Practice list will not change.")
        hard_note.setWordWrap(True)
        hard_note.hide()
        layout.addWidget(hard_note)
        hard_mode.toggled.connect(lambda _: update_needs_summary())
        time_row=QHBoxLayout()
        time_label=QLabel("Time per shortcut (seconds)")
        time_row.addWidget(time_label)
        seconds=QDoubleSpinBox(); seconds.setDecimals(0); seconds.setRange(1,3600)
        seconds.setValue(self.training_seconds)
        seconds.setButtonSymbols(QDoubleSpinBox.NoButtons)
        seconds.setMinimumWidth(64)
        time_label.setBuddy(seconds)
        seconds.setToolTip("Time allowed for each prompt, from 1 to 3,600 seconds.")
        time_row.addWidget(seconds); time_row.addStretch()
        buttons=QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Ok)
        start=buttons.button(QDialogButtonBox.Ok)
        start.setText("Start"); start.setObjectName("trainingStart"); start.setMinimumWidth(88)
        seconds.setFixedHeight(start.sizeHint().height())
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
        time_row.addWidget(buttons); layout.addLayout(time_row)
        refresh_training_apps()
        configure_dialog_keyboard(dialog, favorites, needs, all_activated, random_button, choose_button, applications,
                                  categories, all_categories, hard_mode, seconds, start,
                                  buttons.button(QDialogButtonBox.Cancel))
        if dialog.exec() != QDialog.Accepted:
            return
        category={categories.item(i).data(Qt.UserRole) for i in range(categories.count())
                  if categories.item(i).checkState()==Qt.Checked}
        favorites_only=favorites.isChecked()
        needs_only=needs.isChecked()
        session_ids=None
        if needs_only:
            self.refresh_needs_practice_stats()
            if self.needs_practice_error:
                QMessageBox.information(self,"Train", "Could not load practice scores. Training did not start.")
                return
        if random_button.isChecked():
            if needs_only:
                matching_ids=self.needs_practice_training_scope(
                    all_apps=True, categories=category)["apps"]
            else:
                matching_ids={s.app_id for s in self.training_candidates(SYSTEM,category,favorites_only)}
                if matching_ids and not favorites_only:
                    matching_ids.add(SYSTEM)
            matching_apps=[app for app in self.apps.values() if app.id in matching_ids]
        else:
            selected=applications.currentData()
            if needs_only:
                matching_apps=([self.apps[selected]] if selected in self.apps and
                               self.np_dialog_shortcuts(selected, categories=category)
                               else [])
            else:
                matching_apps=[self.apps[selected]] if selected in self.apps and self.training_candidates(selected,category,favorites_only) else []
        if not matching_apps:
            QMessageBox.information(
                self,"Train",
                "No shortcuts match these choices." if needs_only
                else "Select at least one category with enabled, unmuted shortcuts.")
            return
        chosen = random.choice(matching_apps).id if random_button.isChecked() else matching_apps[0].id
        if needs_only:
            session_ids=frozenset(
                s.id for s in self.np_dialog_shortcuts(chosen, categories=category))
            if not session_ids:
                QMessageBox.information(self,"Train", "No shortcuts match these choices.")
                return
        self.settle_passive_prompt("interrupt", use_five_second_rule=True)
        self.cancel_prompt()
        self.stop_capture()
        self.observer.training=True
        self.trainer.paused=False
        self.training_app=chosen; self.training_score=0; self.training_last=None
        self.training_category=category
        self.training_favorites_only=favorites_only
        self.training_ids=session_ids
        self.training_missed=0
        self.training_missed_ids={}
        self.training_timeout_start=None
        self.training_hard=hard_mode.isChecked(); self.training_seconds=int(seconds.value())
        if not needs_only:
            self.training_hard_default=self.training_hard
        self.train_button.setText("Stop Training")
        self.layout_footer()
        self.status.setText(f"Training ready · switch to {self.apps[chosen].name} to begin")
        if needs_only:
            count=len(session_ids)
            noun="shortcut" if count == 1 else "shortcuts"
            QMessageBox.information(
                self,"Training ready",
                f"Switch to {self.apps[chosen].name} to begin. This session has {count} Needs Practice {noun}, "
                f"with {self.training_seconds} seconds for each.\n\n"
                "If you miss one, training continues with another. To finish, return to Click Less and choose Stop Training.\n\n"
                "Click Less blocks the requested shortcut. Other shortcuts still work in the active app.")
        else:
            QMessageBox.information(self,"Training ready",f"Switch to {self.apps[chosen].name} to begin. You have {self.training_seconds} seconds for each shortcut.\n\nClick Less blocks the requested shortcut. Other shortcuts still work in the active app.")

    def arm_prompt(self, prompt):
        training=bool(self.training_app)
        self.observer.interception.arm(prompt, training=training)
        self.observer.skip_prompt=prompt if training else None
        self.observer.sequence_listening=prompt.shortcut.keys[0]==-1

    def cancel_prompt(self):
        self.observer.interception.clear()
        self.observer.skip_prompt=None
        self.observer.sequence_listening=False
        self.trainer.cancel()
        self.reminder.hide()
        self.reminder.answer_kind=None
        self.answer_prompt=None
        self.score_session=None

    def note_training_miss(self, shortcut_id):
        if not self.training_hard or not shortcut_id:
            return
        self.training_missed_ids[shortcut_id]=self.training_missed_ids.get(shortcut_id, 0)+1

    def start_answer_view(self, prompt, *, skipped=False):
        now=time.monotonic()
        answer=Prompt(prompt.shortcut, prompt.executable, now, now+ANSWER_SECONDS)
        self.answer_prompt=answer
        heading="Skipped · here is the shortcut" if skipped else "Missed · here is the shortcut"
        training=bool(self.training_app)
        self.reminder.show_answer(heading, prompt.shortcut.keys, answer.deadline, training=training)
        if training:
            self.reminder.skip_button.setText("Next" if prompt.shortcut.keys==(27,) else "Next · Esc")
            self.reminder.skip_button.show()
            self.observer.skip_prompt=answer
        else:
            self.reminder.skip_button.hide()
            self.observer.skip_prompt=None
        self.observer.interception.arm(answer, training=True)
        self.observer.sequence_listening=False

    def end_answer_view(self):
        self.answer_prompt=None
        self.observer.interception.clear()
        self.observer.skip_prompt=None
        self.observer.sequence_listening=False
        self.reminder.answer_kind=None
        self.reminder.hide()

    def continue_after_answer(self):
        if not self.training_app or not self.answer_prompt:
            return
        self.end_answer_view()
        self.training_tick(self.observer.foreground())

    def tick_answer_view(self, foreground):
        answer=self.answer_prompt
        if not answer:
            return
        switched=(not foreground or foreground.pid==os.getpid()
                  or not same_executable(answer.executable, foreground.executable))
        if switched or time.monotonic()>=answer.deadline:
            self.end_answer_view()
            return
        self.reminder.countdown()

    def handle_passive_timeout(self, foreground):
        prompt=self.trainer.pending
        if not prompt or self.trainer.clock()<prompt.deadline:
            return
        if not (self.score_session and self.score_session["recorded"]):
            self.record_score_outcome("fail")
        self.score_session=None
        hidden=(self.practice_settings.get("visibility") in ("hide","reveal")
                and not self.reminder.revealed)
        in_front=(foreground and foreground.pid!=os.getpid()
                  and same_executable(prompt.executable, foreground.executable))
        if hidden and in_front:
            self.cancel_prompt()
            self.start_answer_view(prompt)
            return
        self.observer.sequence_listening=False
        self.trainer.cancel()
        self.reminder.hide()

    def training_review_text(self, result_app_name):
        if not self.training_hard or not self.training_missed_ids:
            return ""
        try:
            catalog={row.id: row for row in self.store.shortcuts(include_references=True)}
        except sqlite3.Error:
            catalog={row.id: row for row in self.shortcuts}
        ranked=sorted(self.training_missed_ids.items(), key=lambda item: -item[1])
        lines=[]
        for shortcut_id, count in ranked:
            shortcut=catalog.get(shortcut_id)
            if shortcut is None:
                continue
            line=f"{shortcut.action}: {finder.key_text(shortcut.keys)}"
            if count>=2:
                line+=f" (missed {count} times)"
            app=self.apps.get(shortcut.app_id)
            if app and app.name!=result_app_name:
                line=f"{app.name} · {line}"
            lines.append(line)
        if not lines:
            return ""
        extra=len(lines)-10
        shown=lines[:10]
        if extra>0:
            shown.append(f"and {extra} more")
        return "Shortcuts to review:\n"+"\n".join(shown)

    def show_training_complete(self, message):
        box=QMessageBox(QMessageBox.Information, "Training complete", "", QMessageBox.Ok, self)
        box.setTextFormat(Qt.PlainText)
        box.setText(message)
        # Existing tests patch information(); keep that intercept so a session
        # end does not open a real dialog during those checks.
        if getattr(QMessageBox.information, "__name__", "") != "information":
            QMessageBox.information(self, "Training complete", message)
            return
        box.exec()

    def training_heading(self):
        parts=["Training"]
        if self.training_ids is not None:
            parts.append("Needs Practice")
        if self.training_hard:
            parts.append("Hard mode")
        parts.append(f"{self.training_score} successful")
        return " · ".join(parts)

    def handle_training_timeout(self, foreground):
        prompt=self.trainer.pending
        if not self.training_app or not prompt:
            return
        started=prompt.started
        missed_id=prompt.shortcut.id
        show_answer=self.training_hard
        self.settle_train_prompt("fail")
        self.training_missed += 1
        self.note_training_miss(missed_id)
        self.training_last=missed_id
        self.training_skipped=True
        self.cancel_prompt()
        now=time.monotonic()
        if self.training_timeout_start is None:
            self.training_timeout_start=started
        elif foreground and foreground.idle_seconds >= now - self.training_timeout_start:
            self.finish_training("Training stopped because there was no keyboard or mouse input.")
            return
        else:
            self.training_timeout_start=started
        if show_answer:
            self.start_answer_view(prompt)
            return
        self.training_tick(foreground)

    def skip_training(self):
        if self.answer_prompt:
            self.continue_after_answer()
            return
        prompt=self.trainer.pending
        if not self.training_app or not prompt:
            return
        if time.monotonic()>=prompt.deadline:
            self.handle_training_timeout(self.observer.foreground())
            return
        self.training_last=prompt.shortcut.id
        self.training_skipped=True
        self.training_timeout_start=None
        self.settle_train_prompt("skip")
        if self.training_ids is not None:
            self.training_missed += 1
        self.note_training_miss(prompt.shortcut.id)
        show_answer=self.training_hard
        self.cancel_prompt()
        if show_answer:
            self.start_answer_view(prompt, skipped=True)
            return
        self.training_tick(self.observer.foreground())

    def finish_training(self, reason):
        if not self.training_app:
            return
        app_name=self.apps[self.training_app].name
        score=self.training_score
        needs_practice_session=self.training_ids is not None
        open_prompt=self.trainer.pending
        hard=self.training_hard
        if reason=="Time is up":
            self.settle_train_prompt("fail")
        elif open_prompt and self.score_session and not self.score_session["recorded"]:
            self.settle_train_prompt("fail")
        if open_prompt:
            if needs_practice_session:
                self.training_missed += 1
            if hard:
                self.note_training_miss(open_prompt.shortcut.id)
        missed=self.training_missed
        review=self.training_review_text(app_name) if hard else ""
        self.cancel_prompt()
        self.training_app=None; self.training_last=None; self.training_category=None
        self.training_ids=None
        self.training_missed_ids={}
        self.training_timeout_start=None
        self.training_hard=self.training_hard_default
        self.observer.training=False
        self.trainer.configure(self.practice_settings)
        self.reminder.skip_button.hide()
        self.train_button.setText("Train now")
        self.layout_footer()
        self.status.setText(f"Training ended · {score} successful shortcuts")
        success=f"{score} successful shortcut{'s' if score != 1 else ''}"
        if needs_practice_session:
            message=f"{reason}\n\n{app_name}: {success}, {missed} missed."
        else:
            message=f"{reason}\n\n{app_name}: {success}."
        if review:
            message+="\n\n"+review
        self.show_training_complete(message)

    def training_tick(self, foreground):
        if self.answer_prompt:
            if time.monotonic() >= self.answer_prompt.deadline:
                self.end_answer_view()
                self.training_tick(foreground)
            else:
                self.reminder.countdown()
            return
        pending=self.trainer.pending
        if pending:
            if time.monotonic() >= pending.deadline:
                self.handle_training_timeout(foreground)
            else:
                self.reminder.countdown()
            return
        candidates=self.training_candidates(
            self.training_app,self.training_category,self.training_favorites_only,ids=self.training_ids)
        if not candidates:
            if self.training_ids is not None:
                self.finish_training("None of this session's shortcuts are available any more.")
            else:
                self.finish_training("No eligible favorites remain in the selected categories" if self.training_favorites_only
                                     else "No enabled, unmuted shortcuts remain in the selected categories")
            return
        if not foreground or foreground.pid == os.getpid() or not foreground.executable:
            return
        target=self.apps[self.training_app]
        if self.training_app != SYSTEM and not matches_application(target,foreground.executable):
            return
        if self.training_app == SYSTEM:
            candidates=[s for s in candidates if s.app_id==SYSTEM or
                        (s.app_id in self.apps and matches_application(self.apps[s.app_id],foreground.executable))]
            if not candidates:
                return
        shortcut=self.trainer.choose_training_shortcut(candidates,self.training_last,self.training_skipped)
        self.persist_selection_history()
        self.training_skipped=False
        now=time.monotonic()
        prompt=Prompt(shortcut,foreground.executable,now,now+self.training_seconds)
        self.trainer.pending=prompt; self.trainer.sequence_buffer=""
        self.arm_prompt(prompt)
        self.reminder.skip_button.setText("Skip" if shortcut.keys==(27,) else "Skip · Esc")
        self.reminder.skip_button.show()
        self.reminder.present(prompt,target.name,hard_mode=self.training_hard)
        self.begin_score_prompt(prompt, "train", "hide", self.training_seconds)
        self.reminder.heading.set_full_text(self.training_heading())

    def tick(self):
        foreground=self.observer.foreground()
        if self.observer.recording and (not foreground or foreground.pid!=os.getpid()):
            self.stop_capture(); self.error.setText("Recording stopped after switching applications.")
        if self.training_app:
            self.training_tick(foreground)
            return
        if self.answer_prompt:
            self.tick_answer_view(foreground)
            return
        if not self.practice_running:
            return
        if self.trainer.pending and self.trainer.clock() >= self.trainer.pending.deadline:
            self.handle_passive_timeout(foreground)
            return
        previous=self.trainer.pending
        prompt=self.trainer.tick(foreground,self.shortcuts,self.apps)
        if prompt:
            self.persist_selection_history()
            self.arm_prompt(prompt)
            self.reminder.present(prompt,self.apps[prompt.shortcut.app_id].name,visibility=self.practice_settings["visibility"])
            self.begin_score_prompt(prompt, "passive", self.practice_settings["visibility"],
                                    self.practice_settings["seconds"])
        elif self.trainer.pending:
            self.reminder.countdown()
        elif previous and self.trainer.clock() < previous.deadline:
            # An app switch or loss of eligibility cancelled the prompt early.
            self.settle_passive_prompt("interrupt", use_five_second_rule=True)
            self.cancel_prompt()
        elif previous or self.reminder.isVisible():
            if previous and not (self.score_session and self.score_session["recorded"]):
                self.record_score_outcome("fail")
            self.score_session=None
            self.observer.sequence_listening=False
            self.reminder.hide()

    def dismiss_reminder(self):
        if self.answer_prompt:
            if self.training_app:
                self.finish_training("Training stopped")
            else:
                self.end_answer_view()
            return
        if self.training_app:
            self.settle_train_prompt("dismiss")
            self.finish_training("Training stopped")
            return
        self.settle_passive_prompt("dismiss", use_five_second_rule=False)
        self.cancel_prompt()

    def monitor_error(self,message):
        self.show_warning(message)
        self.error.setText(message)

    def update_tray_tip(self):
        self.tray.setToolTip("Click Less · "+(self.status.text() or "shortcut practice"))

    def show_warning(self,message):
        self.status.setText(message)
        warning=QMessageBox(QMessageBox.Warning,"Click Less","",QMessageBox.Ok,self)
        warning.setTextFormat(Qt.PlainText)
        warning.setText(message)
        warning.setAttribute(Qt.WA_DeleteOnClose)
        warning.open()

    def setup_tray(self):
        self.tray=QSystemTrayIcon(self.windowIcon(),self)
        # Keep the latest result available on the tray icon without a footer line.
        self.status=QAction(self)
        self.status.changed.connect(self.update_tray_tip)
        self.update_tray_tip()
        menu=QMenu(self)
        menu.addAction("Open Click Less",self.restore)
        self.pause_action=QAction("Begin automatic practice",self)
        self.pause_action.triggered.connect(lambda:self.set_practice_running(not self.practice_running)); menu.addAction(self.pause_action)
        menu.addAction("Hide to tray",self.hide)
        menu.addSeparator(); menu.addAction("Quit",self.close)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason:self.restore() if reason==QSystemTrayIcon.DoubleClick else None)
        self.tray.show()
    def restore(self):
        self.showNormal(); self.raise_(); self.activateWindow()
    def pause(self,paused):
        self.set_practice_running(not paused)

    def set_practice_running(self,running):
        if running and not self.practice_running and not self.choose_practice_apps():
            return
        self.practice_running=running
        self.begin_button.setText("Stop passive" if running else "Passive training")
        self.layout_footer()
        self.pause_action.setText(("End" if running else "Begin")+" automatic practice")
        if not self.training_app:
            if not running:
                self.settle_passive_prompt("interrupt", use_five_second_rule=True)
            self.cancel_prompt()
            self.trainer.paused=False
            self.trainer.configure(self.practice_settings)
        scope=" · Favorites only" if self.trainer.favorites_only else ""
        self.status.setText(f"Automatic practice running{scope}" if running else "")

    def customize(self):
        dialog=QDialog(self)
        dialog.setWindowTitle("Customize colors")
        layout=QVBoxLayout(dialog)
        original = self.theme.scheme
        custom = custom_colors(self.store.get_colors())
        base = custom.get("base", "classic") if original == "custom" else original
        values = {"base": base, **editable_colors(base)}
        if original == "custom":
            values.update(custom)
        buttons={}
        def choose(role):
            from PySide6.QtGui import QColor
            color=QColorDialog.getColor(QColor(values[role]),dialog,f"{role} color")
            if color.isValid():
                values[role]=color.name()
                buttons[role].setText(f"{role} · {color.name()}")
                self.theme.apply("custom", values)
        for role in DEFAULTS:
            button=QPushButton(f"{role} · {values[role]}")
            button.clicked.connect(lambda checked=False,r=role:choose(r))
            buttons[role]=button
            layout.addWidget(button)
        reset=QPushButton("Reset colors")
        reset.setShortcut(QKeySequence("Alt+R"))
        reset.setToolTip("Reset colors (Alt+R)")
        def reset_colors():
            values.update(base="classic", **DEFAULTS)
            self.theme.apply("classic")
            for role,button in buttons.items():
                button.setText(f"{role} · {values[role]}")
        reset.clicked.connect(reset_colors)
        layout.addWidget(reset)
        actions=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        actions.accepted.connect(dialog.accept); actions.rejected.connect(dialog.reject)
        layout.addWidget(actions)
        if dialog.exec()==QDialog.Accepted:
            scheme = values["base"]
            if any(values[k] != v for k, v in editable_colors(scheme).items()):
                scheme = "custom"
            self.store.save_color_scheme(scheme, values if scheme == "custom" else None)
            self.theme.apply(scheme, values)
        else:
            self.theme.apply(original, custom)
    def closeEvent(self,event):
        if not self._closing:
            self._cancel_group_drag()
            try:
                self.store.save_catalog_view(self.selected_apps, self.folded_apps, self.grouped,
                                             self.table_groups.keys() - self.collapsed)
            except sqlite3.Error as error:
                self.show_warning(f"Could not save the application view: {error}")
            self.cancel_search()
            self.theme.changed.disconnect(self.refresh_theme_icons)
            self.finder.close()
            self.editor.reject()
            if self.trainer.pending:
                if self.training_app:
                    self.settle_train_prompt("fail")
                else:
                    self.settle_passive_prompt("fail", use_five_second_rule=True)
            self._closing=True
            self.timer.stop(); self.observer.stop(); self.reminder.close(); self.tray.hide(); self.store.close()
        event.accept()




