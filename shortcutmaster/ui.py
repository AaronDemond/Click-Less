from __future__ import annotations
from dataclasses import replace
import os
import random
import math
from pathlib import Path
import sqlite3
import threading
import time
import uuid

from PySide6.QtCore import Qt, QRect, QSize, QFileInfo, QObject, Signal, QTimer, QEvent
from PySide6.QtGui import QAction, QCursor, QIcon, QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QLineEdit, QListWidget, QListWidgetItem, QTreeWidget,
    QTreeWidgetItem, QHeaderView, QComboBox, QDoubleSpinBox, QCheckBox, QFileIconProvider,
    QFileDialog, QMenu, QSystemTrayIcon, QMessageBox, QSizeGrip, QAbstractItemView,
    QDialog, QDialogButtonBox, QInputDialog, QButtonGroup, QTextBrowser,
    QGridLayout, QScrollArea, QTabWidget, QColorDialog)
from .theme import Theme, DEFAULTS
from .storage import Store, Shortcut, SYSTEM, DEFAULT_PRIORITY
from . import finder
from .markdown_import import TYPES, mode_for, preview, read_rows
from .trainer import Trainer, Prompt, same_executable, matches_application
from .windows import WindowsObserver, discover_applications, app_from_path, key_labels
from .widgets import STYLE, ORANGE, icon, icon_button, ElidingLabel, KeyCaps, PriorityPicker


class Bridge(QObject):
    search_keys = Signal(object,str)
    find = Signal(object,object)
    apps_found = Signal(object)
    chord = Signal(object,object,float)
    error = Signal(str)


def line():
    widget = QFrame()
    widget.setFixedHeight(1)
    widget.setStyleSheet("background:#535a60;border:none;")
    return widget


class TitleBar(QFrame):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setObjectName("titlebar")
        self.setFixedHeight(56)
        layout = QHBoxLayout(self); layout.setContentsMargins(31,3,13,4); layout.setSpacing(18)
        layout.addStretch()
        for name,tip,fn in (("min","Minimize",window.showMinimized),
                ("max","Maximize / restore",self.toggle_max), ("close","Close ShortcutMaster",window.close)):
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
        panel.setStyleSheet("QFrame#reminderPanel {background:#11181d;border:1px solid #9c5b13;border-radius:12px;}")
        outer.addWidget(panel)
        layout=QVBoxLayout(panel); layout.setContentsMargins(19,13,13,13); layout.setSpacing(6)
        top=QHBoxLayout(); layout.addLayout(top)
        logo=QLabel(); logo.setPixmap(icon("bolt",size=23).pixmap(23,23)); top.addWidget(logo)
        self.heading=ElidingLabel(); self.heading.setStyleSheet("font-size:12px;color:#ffac38;font-weight:600;")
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
        self.hidden_hint.setStyleSheet("font-size:11px;color:#aab5c4;")
        self.hidden_hint.setMinimumHeight(38); self.hidden_hint.hide(); layout.addWidget(self.hidden_hint)
        self.reveal_button=QPushButton("Reveal shortcut · no point")
        self.reveal_button.setCursor(Qt.PointingHandCursor)
        self.reveal_button.setFocusPolicy(Qt.NoFocus); self.reveal_button.setStyleSheet("font-size:10px;padding:3px;")
        self.reveal_button.clicked.connect(self.reveal); self.reveal_button.hide(); layout.addWidget(self.reveal_button)
        self.revealed=False; self.hidden_keys=()
        self.footer=ElidingLabel(Qt.ElideMiddle); self.footer.setStyleSheet("font-size:10px;color:#aab5c4;"); layout.addWidget(self.footer)
        self.deadline=0
        self.grips={}
        for left in (True,False):
            for top in (True,False):
                grip=QLabel(self)
                grip.setFixedSize(20,20)
                grip.setCursor(Qt.SizeFDiagCursor if left==top else Qt.SizeBDiagCursor)
                if not left and not top:
                    grip.setAlignment(Qt.AlignCenter)
                    grip.setPixmap(icon("resize","#aab5c4",15).pixmap(15,15))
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
        if os.name == "nt":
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

    def countdown(self):
        self.footer.set_full_text(f"{self.app_name}  ·  Try it in {max(0,math.ceil(self.deadline-time.monotonic()))}s")


class MainWindow(finder.SearchWindow):
    def __init__(self,store=None,monitor=True,discover=True):
        super().__init__(None,Qt.Window|Qt.WindowMinMaxButtonsHint|Qt.WindowCloseButtonHint)
        self.setObjectName("window")
        self.setWindowTitle("ShortcutMaster")
        self.setWindowIcon(icon("bolt",size=64))
        self.setMinimumSize(480,400)
        self.resize(1672,941)
        self.store=store or Store()
        merged=self.store.merge_discovered_apps([])
        self.apps={a.id:a for a in self.store.applications()}
        self.shortcuts=self.store.shortcuts()
        self.editing_id=None
        self.editing_enabled=True
        self.loading_editor=False
        self.autosave_timer=QTimer(self); self.autosave_timer.setSingleShot(True)
        self.autosave_timer.setInterval(600); self.autosave_timer.timeout.connect(self.autosave)
        self.icons={}
        self.collapsed={s.app_id for s in self.shortcuts}
        self.rows={}
        self.provider=QFileIconProvider()
        self.trainer=Trainer()
        self.practice_running=False
        self.practice_settings=self.store.get_settings()
        self.trainer.configure(self.practice_settings)
        self.training_app=None
        self.training_score=0
        self.training_last=None
        self.training_skipped=False
        self.training_category=None
        self.training_favorites_only=False
        self.training_hard=False
        self.training_seconds=30
        self.bridge=Bridge(self)
        self.bridge.apps_found.connect(self.on_discovered)
        self.bridge.chord.connect(self.on_chord)
        self.bridge.search_keys.connect(self.search_performed)
        self.bridge.error.connect(self.monitor_error)
        self.observer=WindowsObserver(self.bridge.chord.emit,self.bridge.error.emit)
        self.observer.configure(self.shortcuts)
        self.reminder=Reminder(self.store.get_reminder_geometry())
        self.reminder.geometry_chosen.connect(self.store.save_reminder_geometry)
        self.finder=finder.ShortcutFinder()
        self.bridge.find.connect(self.toggle_finder)
        self.observer.on_find=self.bridge.find.emit
        self.reminder.dismissed.connect(self.dismiss_reminder)
        self.reminder.skip_button.clicked.connect(self.skip_training)
        self._closing=False
        self.build_ui()
        app=QApplication.instance()
        self.theme=getattr(app,"shortcut_theme",None)
        if self.theme is None:
            self.theme=Theme(app,STYLE)
            app.shortcut_theme=self.theme
        self.theme.apply(self.store.get_colors())
        self.refresh_apps()
        self.refresh_table()
        if self.shortcuts:
            self.edit(self.shortcuts[0].id)
        else:
            self.add_shortcut()
        self.setup_tray()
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
        self.search_hotkey=QShortcut(QKeySequence("Ctrl+F"),self)
        self.search_hotkey.setContext(Qt.WindowShortcut)
        self.search_hotkey.activated.connect(self.focus_app_search)
        self.extra_hotkeys=[]
        for keys,callback in (("Ctrl+I",self.import_markdown),("Ctrl+Shift+I",self.undo_import),
                ("Ctrl+B",lambda:self.set_practice_running(not self.practice_running)),
                ("Ctrl+Shift+C",self.customize),("F1",self.show_help),
                ("Ctrl+O",self.browse_app),("Ctrl+Shift+N",self.add_category),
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
        self.discovery_timer=QTimer(self)
        if discover:
            self.discovery_timer.timeout.connect(self.discover_apps)
            self.discovery_timer.start(90000)
            self.discover_apps()
        self._initial_size()

    def _initial_size(self):
        screen=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1672,screen.width()-40),min(941,screen.height()-40))
        self.move(screen.center()-self.rect().center())

    def build_ui(self):
        root=QVBoxLayout(self); root.setContentsMargins(0,0,0,0); root.setSpacing(0)
        self.toolbar=QGridLayout()
        self.toolbar.setContentsMargins(9,9,9,4)
        self.toolbar.setSpacing(6)
        self.toolbar.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        root.addLayout(self.toolbar)
        self.body_widget=QWidget()
        body=QHBoxLayout(self.body_widget); body.setContentsMargins(9,1,5,0); body.setSpacing(16)
        self.body=body
        root.addWidget(self.body_widget,1)
        self.tabs=QTabWidget()
        self.tabs.setObjectName("compactTabs")
        self.tabs.hide()
        root.addWidget(self.tabs,1)
        self.compact=False
        self.center_widget=QWidget()
        center=QVBoxLayout(self.center_widget); center.setSpacing(10); center.setContentsMargins(0,0,0,7); body.addWidget(self.center_widget,1)
        self.add_button=QPushButton("Add Shortcut"); self.add_button.setObjectName("add")
        self.add_button.setIcon(icon("plus",ORANGE)); self.add_button.setIconSize(QSize(18,18))
        self.add_button.clicked.connect(self.add_shortcut)
        self.import_button=QPushButton("Import")
        self.import_button.clicked.connect(self.import_markdown)
        self.undo_button=QPushButton("Undo import")
        self.undo_button.setVisible(bool(self.store.import_history()))
        self.undo_button.clicked.connect(self.undo_import)
        self.train_button=QPushButton("Train"); self.train_button.setObjectName("primary")
        self.train_button.clicked.connect(self.choose_training)
        settings_button=QPushButton("Settings")
        settings_button.clicked.connect(self.practice_dialog)
        help_button=QPushButton("Help")
        help_button.clicked.connect(self.show_help)
        self.begin_button=QPushButton("Begin")
        self.begin_button.clicked.connect(lambda:self.set_practice_running(not self.practice_running))
        self.toolbar_buttons=[self.add_button,self.train_button,self.begin_button,self.import_button,
                              self.undo_button,settings_button,help_button]
        for button,keys in zip(self.toolbar_buttons,["Ctrl+A","Ctrl+T","Ctrl+B","Ctrl+I","Ctrl+Shift+I","Ctrl+S","F1"]):
            button.setToolTip(f"{button.text().strip()} ({keys})")
        self.toolbar_layout=None
        search_bar=QHBoxLayout()
        self.search_type=QComboBox()
        self.search_type.addItems(["Action","Actual shortcut"])
        self.search_type.setAccessibleName("Search by")
        self.table_search=QLineEdit()
        self.table_search.setAccessibleName("Search shortcuts")
        self.table_search.setPlaceholderText("Search by action…")
        self.table_search.installEventFilter(self)
        self.search_chord=()
        self.search_sequence=()
        clear_search=QPushButton("Clear")
        clear_search.setAccessibleName("Clear shortcut search")
        search_bar.addWidget(self.search_type)
        search_bar.addWidget(self.table_search,1)
        search_bar.addWidget(clear_search)
        center.addLayout(search_bar)
        self.search_type.currentIndexChanged.connect(self.reset_search)
        clear_search.clicked.connect(self.reset_search)
        self.table_search.textEdited.connect(self.filter_table)
        self.table=QTreeWidget(); self.table.setColumnCount(9)
        self.table.setHeaderLabels(["", "Shortcut  ↑", "Action", "Category", "Times Used", "Priority", "Favorite", "", ""])
        self.table.headerItem().setTextAlignment(5,Qt.AlignCenter)
        self.table.headerItem().setTextAlignment(6,Qt.AlignCenter)
        self.table.headerItem().setToolTip(6,"Mark shortcuts for favorites-only practice and training")
        self.table.setRootIsDecorated(False); self.table.setIndentation(0)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.viewport().installEventFilter(self)
        self.table.header().setSectionResizeMode(QHeaderView.Fixed)
        self.table.header().setStretchLastSection(False)
        self.table.itemClicked.connect(self.table_clicked)
        center.addWidget(self.table,1)
        self.bulk_bar=QWidget()
        bulk=QHBoxLayout(self.bulk_bar)
        bulk.setContentsMargins(0,0,0,0)
        self.selection_count=QLabel()
        bulk.addWidget(self.selection_count)
        bulk.addStretch()
        for label,callback in (("Check",lambda:self.set_selected_enabled(True)),
                               ("Uncheck",lambda:self.set_selected_enabled(False)),
                               ("Delete",self.delete_selected)):
            button=QPushButton(label)
            button.clicked.connect(callback)
            bulk.addWidget(button)
        self.bulk_bar.hide()
        center.addWidget(self.bulk_bar)
        self.table.itemSelectionChanged.connect(self.selection_changed)
        self.empty=QLabel("Click Add Shortcut to create your first shortcut.",self.table)
        self.empty.setAlignment(Qt.AlignCenter); self.empty.setStyleSheet("color:#aab5c4;font-size:13px;")

        self.right=QFrame(); self.right.setObjectName("panel")
        self.editor_scroll=QScrollArea()
        self.editor_scroll.setWidgetResizable(True)
        self.editor_scroll.setWidget(self.right)
        body.addWidget(self.editor_scroll)
        right=QVBoxLayout(self.right); right.setContentsMargins(24,24,18,20); right.setSpacing(0)
        self.editor_heading=QLabel("Edit Shortcut"); self.editor_heading.setObjectName("heading"); right.addWidget(self.editor_heading)
        right.addSpacing(18); right.addWidget(line()); right.addSpacing(13)
        right.addWidget(QLabel("Application")); right.addSpacing(7)
        app_row=QHBoxLayout(); app_row.setSpacing(8)
        self.app_combo=QComboBox()
        self.app_combo.setIconSize(QSize(24,24))
        self.app_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.app_combo.setToolTip("Type the start of an application name to select it (Ctrl+F)")
        self.app_combo.setContextMenuPolicy(Qt.CustomContextMenu)
        self.app_combo.customContextMenuRequested.connect(self.app_context_menu)
        app_row.addWidget(self.app_combo,1)
        browse=QPushButton("Browse…")
        browse.setStyleSheet("QPushButton { min-height:27px; padding:9px 12px; }")
        browse.setToolTip("Choose an unlisted application by its .exe file (Ctrl+O)")
        browse.clicked.connect(self.browse_app)
        app_row.addWidget(browse)
        right.addLayout(app_row); right.addSpacing(24)
        right.addWidget(QLabel("Shortcut type")); right.addSpacing(7)
        self.shortcut_mode=QComboBox(); self.shortcut_mode.addItems(TYPES)
        self.shortcut_mode.installEventFilter(self)
        right.addWidget(self.shortcut_mode); right.addSpacing(8)
        self.capture=KeyCaps(capture=True); self.capture.setFixedHeight(57)
        self.capture.installEventFilter(self)
        self.capture.clicked.connect(self.start_capture); right.addWidget(self.capture)
        self.sequence_input=QLineEdit(); self.sequence_input.setPlaceholderText("Type sequence, e.g. yT")
        self.sequence_input.setMaxLength(32); self.sequence_input.hide(); right.addWidget(self.sequence_input)
        self.shortcut_mode.currentIndexChanged.connect(self.change_shortcut_mode)
        right.addSpacing(27); right.addWidget(QLabel("Action")); right.addSpacing(7)
        self.action=QLineEdit(); self.action.setPlaceholderText("What does this shortcut do?"); self.action.setMaxLength(120)
        right.addWidget(self.action)
        right.addSpacing(24); right.addWidget(QLabel("Category")); right.addSpacing(7)
        self.category=QComboBox(); self.category.setEditable(True)
        self.category.setToolTip("Select a category or type a new one; Save adds it for this application.")
        self.category.addItems(self.store.categories(self.app_combo.currentData() or SYSTEM))
        self.app_combo.currentIndexChanged.connect(self.update_categories)
        category_row=QHBoxLayout(); category_row.setSpacing(8)
        category_row.addWidget(self.category,1)
        self.add_category_button=QPushButton("＋")
        self.add_category_button.setFixedSize(48,48)
        self.add_category_button.setToolTip("Add a category for the selected application")
        self.add_category_button.setAccessibleName("Add category")
        self.add_category_button.clicked.connect(self.add_category)
        category_row.addWidget(self.add_category_button)
        right.addLayout(category_row)
        right.addSpacing(34)
        buttons=QHBoxLayout(); buttons.setSpacing(16)
        self.save_button=QPushButton("Save"); self.save_button.setObjectName("editorSave"); self.save_button.setFixedHeight(51)
        self.save_button.setStyleSheet("QPushButton#editorSave { background:#ff9100; color:#070a0c; border:1px solid #ffaa20; font-weight:600; } QPushButton#editorSave:focus { background:#ff9100; border:3px solid #006bff; }")
        self.save_button.clicked.connect(self.save)
        self.save_button.setShortcut(QKeySequence("Alt+S"))
        self.save_button.setToolTip("Save (Alt+S)")
        self.save_button.installEventFilter(self)
        self.cancel_button=QPushButton("Cancel"); self.cancel_button.setObjectName("editorCancel"); self.cancel_button.setFixedHeight(51)
        self.cancel_button.setStyleSheet("QPushButton#editorCancel:focus { border:3px solid #006bff; background:#1b2024; }")
        self.cancel_button.clicked.connect(self.cancel_edit)
        self.cancel_button.setShortcut(QKeySequence("Alt+C"))
        self.cancel_button.setToolTip("Cancel (Alt+C)")
        buttons.addWidget(self.save_button); buttons.addWidget(self.cancel_button); right.addLayout(buttons)
        right.addSpacing(28); right.addWidget(line()); right.addSpacing(23)
        frequency_row=QHBoxLayout(); frequency_row.addWidget(QLabel("Frequency")); frequency_row.addStretch()
        info=QLabel(); info.setPixmap(icon("info","#b8c6d8",22).pixmap(22,22))
        info.setToolTip("Automatic practice multiplies the priority weight by frequency. 0% excludes this shortcut from automatic practice. Train uses priority alone.")
        frequency_row.addWidget(info); right.addLayout(frequency_row); right.addSpacing(9)
        self.frequency=QDoubleSpinBox(); self.frequency.setRange(0,100); self.frequency.setDecimals(0)
        self.frequency.setValue(75); self.frequency.setSingleStep(5)
        percent=QLabel("%",self.frequency); percent.setStyleSheet("background:transparent;font-size:15px;")
        percent_layout=QHBoxLayout(self.frequency); percent_layout.setContentsMargins(0,0,13,0)
        percent_layout.addStretch(); percent_layout.addWidget(percent)
        percent.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.frequency.setToolTip("Relative selection weight for automatic practice. 0% excludes this shortcut.")
        right.addWidget(self.frequency); right.addSpacing(23)
        self.action.textChanged.connect(self.schedule_autosave)
        self.sequence_input.textChanged.connect(self.schedule_autosave)
        self.category.currentTextChanged.connect(self.schedule_autosave)
        self.app_combo.currentIndexChanged.connect(self.schedule_autosave)
        self.shortcut_mode.currentIndexChanged.connect(self.schedule_autosave)
        self.frequency.valueChanged.connect(self.schedule_autosave)
        self.error=QLabel(); self.error.setObjectName("error"); self.error.setWordWrap(True)
        right.addSpacing(12); right.addWidget(self.error); right.addStretch()
        footer=QHBoxLayout(); footer.setContentsMargins(20,0,5,0)
        self.status=QLabel("Press Begin to start automatic practice.")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("font-size:11px;color:#aab5c4;"); footer.addWidget(self.status,1)
        footer.addWidget(QSizeGrip(self))
        footer_widget=QWidget(); footer_widget.setMinimumHeight(27); footer_widget.setLayout(footer); root.addWidget(footer_widget)

    def toggle_finder(self,foreground,previous):
        if self._closing:
            return
        if self.finder.isVisible():
            self.finder.focus_search()
            return
        self.stop_capture()
        self.flush_autosave()
        saved=self.store.shortcuts(include_references=True)
        self.finder.present(foreground,self.apps,saved,previous)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"toolbar_buttons") and hasattr(self,"editor_scroll"):
            compact=self.width()<1250
            widths=(120,72,72,76,104,82,60) if compact else (136,)*7
            columns=4 if self.width()<sum(widths)+6*(len(widths)-1)+18 else len(widths)
            if (compact,columns)!=self.toolbar_layout:
                self.toolbar_layout=(compact,columns)
                while self.toolbar.count():
                    self.toolbar.takeAt(0)
                for i,(button,width) in enumerate(zip(self.toolbar_buttons,widths)):
                    button.setFixedSize(width,30 if compact else 34)
                    button.setStyleSheet("QPushButton { font-size:%dpx; padding:2px 4px; }" % (13 if compact else 14))
                    self.toolbar.addWidget(button,i//columns,i%columns)
            if compact!=self.compact:
                self.compact=compact
                self.search_type.setMinimumWidth(160 if compact else 0)
                self.search_type.setMaximumWidth(194 if compact else 16777215)
                inset=9 if compact else 0
                self.center_widget.layout().setContentsMargins(inset,0,inset,7)
                panels=[self.center_widget,self.editor_scroll]
                if compact:
                    for panel,title in zip(panels,["Shortcuts","Edit"]):
                        self.body.removeWidget(panel)
                        panel.setMinimumWidth(0); panel.setMaximumWidth(16777215)
                        self.tabs.addTab(panel,title)
                    self.tabs.setCurrentIndex(0)
                else:
                    while self.tabs.count():
                        self.tabs.removeTab(0)
                    for panel in panels:
                        self.body.addWidget(panel,1 if panel is self.center_widget else 0)
                        panel.show()
                self.tabs.setVisible(compact)
                self.body_widget.setVisible(not compact)
            if not compact:
                self.editor_scroll.setFixedWidth(max(320,round(self.width()*.207)))
            self.resize_columns()

    def focus_app_search(self):
        if self.compact:
            self.tabs.setCurrentWidget(self.editor_scroll)
        self.app_combo.setFocus()
        self.editor_scroll.ensureWidgetVisible(self.app_combo)

    def clear_main_focus(self):
        self.stop_capture()
        focused=QApplication.focusWidget()
        if focused and (focused is self or self.isAncestorOf(focused)):
            focused.clearFocus()
        self.error.clear()

    def eventFilter(self, watched, event):
        if watched is getattr(self,"table_search",None):
            if event.type()==QEvent.FocusIn and self.search_type.currentIndex()==1:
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
            if self.shortcut_mode.currentIndex()==1:
                self.sequence_input.setFocus(Qt.OtherFocusReason)
            else:
                self.capture.setFocus(Qt.OtherFocusReason)
                self.capture.recording=True; self.capture.update()
                self.start_capture()
            return True
        if (hasattr(self,"save_button") and watched is self.save_button
                and event.type()==QEvent.KeyPress and not event.isAutoRepeat()
                and event.key() in (Qt.Key_Return,Qt.Key_Enter)):
            self.save_button.click()
            return True
        if hasattr(self,"table") and watched is self.table.viewport() and event.type()==QEvent.Resize:
            QTimer.singleShot(0,self.resize_columns)
        return super().eventFilter(watched,event)

    def resize_columns(self):
        width=max(320,self.table.viewport().width())
        self.table.headerItem().setText(4,"Used" if width<960 else "Times Used")
        self.table.setColumnHidden(3,width<800)
        self.table.setColumnHidden(4,width<610)
        keys=min(280,max(110,round(width*.23)))
        category=round(width*.17) if width>=800 else 0
        used=0 if width<610 else 64 if width<960 else 110
        priority=84
        favorite=68 if width<800 else 84
        enabled=36 if width<610 else 52
        button=32 if width<610 else 40
        action=width-enabled-keys-category-used-priority-favorite-2*button
        fixed=[enabled,keys,action,category,used,priority,favorite,button,button]
        for col,size in enumerate(fixed):
            self.table.setColumnWidth(col,size)
        self.empty.setGeometry(15,100,width-30,80)

    def app_icon(self,app_id):
        if app_id not in self.icons:
            app=self.apps[app_id]
            self.icons[app_id]=icon("monitor",ORANGE,34) if app_id==SYSTEM else self.provider.icon(QFileInfo(app.executable or app.icon_path))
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
        perform=self.search_type.currentIndex()==1
        self.table_search.setReadOnly(perform)
        self.table_search.clear()
        self.filter_table()
        self.table_search.setPlaceholderText("Press a shortcut or type a sequence…" if perform else "Search by action…")
        self.table_search.setToolTip("Esc searches for Escape and returns focus to the search type." if perform else "")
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
            self.search_type.setFocus(Qt.OtherFocusReason)

    def filter_table(self):
        self.table.clearSelection()
        query=self.table_search.text().strip()
        if self.search_type.currentIndex()==0 and query:
            self.search_ids=[s.id for s in self.shortcuts]
            self.search_actions(query,(s.action for s in self.shortcuts))
            return
        self.cancel_search()
        matches=None
        if self.search_type.currentIndex()==1 and (self.search_chord or self.search_sequence):
            prefix=(-1,*self.search_sequence)
            matches={s.id for s in self.shortcuts if s.keys==self.search_chord or
                     (self.search_sequence and s.keys[:len(prefix)]==prefix)}
        self.apply_filter(matches)

    def show_matches(self,indices):
        self.apply_filter({self.search_ids[i] for i in indices})

    def apply_filter(self,matches):
        searching=matches is not None
        counts=dict.fromkeys(self.table_groups,0)
        for s in self.shortcuts:
            match=matches is None or s.id in matches
            self.rows[s.id].setHidden(not match)
            if match:
                counts[s.app_id]+=1
        for app_id,(group,arrow) in self.table_groups.items():
            count=counts[app_id]
            group.setHidden(not count)
            expanded=searching or app_id not in self.collapsed
            if expanded!=group.isExpanded():
                group.setExpanded(expanded)
                arrow.setIcon(icon("down" if expanded else "right",size=22))
            self.group_names[app_id].setText(
                f'{self.apps[app_id].name} <span style="color:#aab5c4;font-weight:400;">({count})</span>')
        self.empty.setText("No matching shortcuts." if searching else "Click Add Shortcut to create your first shortcut.")
        self.empty.setVisible(not any(counts.values()))

    def row_checkbox(self,row,column,checked,name,tooltip,callback):
        checkbox=QCheckBox()
        checkbox.setChecked(checked)
        checkbox.setAccessibleName(name)
        checkbox.setToolTip(tooltip)
        checkbox.toggled.connect(callback)
        box=QWidget()
        layout=QHBoxLayout(box)
        layout.setContentsMargins(0,0,0,0)
        layout.setAlignment(Qt.AlignCenter)
        layout.addWidget(checkbox)
        self.table.setItemWidget(row,column,box)

    def refresh_table(self):
        self.table.clear(); self.rows={}
        self.table_groups={}
        self.group_names={}
        grouped={}
        for s in self.shortcuts:
            grouped.setdefault(s.app_id,[]).append(s)
        for app_id,shortcuts in sorted(grouped.items(),key=lambda pair:(pair[0]!=SYSTEM,self.apps[pair[0]].name.casefold())):
            app=self.apps[app_id]
            group=QTreeWidgetItem(self.table)
            group.setFirstColumnSpanned(True); group.setFlags(Qt.ItemIsEnabled)
            group.setSizeHint(0,QSize(100,45))
            header=QFrame(); header.setObjectName("groupHeader"); header.setStyleSheet("QFrame#groupHeader {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #1b2125,stop:1 #12171b);border-top:1px solid #41494f;border-radius:7px;}")
            layout=QHBoxLayout(header); layout.setContentsMargins(12,0,10,0); layout.setSpacing(0)
            arrow=icon_button("right" if app_id in self.collapsed else "down","Collapse or expand application",size=22)
            arrow.clicked.connect(lambda checked=False,a=app_id:self.toggle_group(a)); layout.addWidget(arrow)
            self.table_groups[app_id]=(group,arrow)
            layout.addSpacing(8)
            picture=QLabel(); picture.setPixmap(self.app_icon(app_id).pixmap(34,34)); picture.setFixedWidth(34); layout.addWidget(picture)
            layout.addSpacing(15)
            name=QLabel()
            self.group_names[app_id]=name
            name.setStyleSheet("font-size:17px;font-weight:600;"); layout.addWidget(name); layout.addStretch()
            self.table.setItemWidget(group,0,header)
            for s in shortcuts:
                row=QTreeWidgetItem(group); row.setData(0,Qt.UserRole,s.id); row.setSizeHint(0,QSize(100,38))
                row.setText(2,s.action); row.setToolTip(2,f"{s.action}\n{s.category}")
                for column in range(self.table.columnCount()):
                    row.setSizeHint(column,QSize(1,38))
                row.setText(4,f"{s.uses:,}")
                row.setTextAlignment(4,Qt.AlignLeft|Qt.AlignVCenter)
                self.row_checkbox(row,0,s.enabled,f"Enable {s.action}","Enable practice for this shortcut",
                                  lambda checked,sid=s.id:self.toggle_enabled(sid,checked))
                caps=KeyCaps(s.keys); caps.setAttribute(Qt.WA_TransparentForMouseEvents)
                self.table.setItemWidget(row,1,caps)
                row.setText(3,s.category)
                row.setToolTip(3,s.category)
                priority=PriorityPicker(s)
                priority.currentIndexChanged.connect(lambda index,sid=s.id:self.update_priority(sid,index+1))
                self.table.setItemWidget(row,5,priority)
                self.row_checkbox(row,6,s.favorite,f"Favorite {s.action}","Include in Favorites only when enabled",
                                  lambda checked,sid=s.id:self.update_favorite(sid,checked))
                edit=icon_button("pencil",f"Edit {s.action}",size=22)
                edit.clicked.connect(lambda checked=False,sid=s.id:self.open_editor(sid)); self.table.setItemWidget(row,7,edit)
                delete=icon_button("trash",f"Delete {s.action}",size=23)
                delete.clicked.connect(lambda checked=False,sid=s.id:self.delete(sid)); self.table.setItemWidget(row,8,delete)
                row.setToolTip(1," + ".join(key_labels(s.keys)) + (" · Muted" if s.muted else ""))
                if s.muted:
                    row.setText(2,f"{s.action}  · muted")
                self.rows[s.id]=row
            group.setExpanded(app_id not in self.collapsed)
        self.filter_table()
        self.resize_columns()
        if self.editing_id in self.rows:
            row=self.rows[self.editing_id]
            if not row.isHidden() and row.parent() and row.parent().isExpanded():
                self.table.setCurrentItem(row)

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
            arrow.setIcon(icon("down" if expanded else "right",size=22))
        self.selection_changed()

    def table_clicked(self,item,column):
        ids=self.selected_ids()
        if len(ids)==1:
            self.edit(next(iter(ids)))

    def selected_ids(self):
        return {item.data(0,Qt.UserRole) for item in self.table.selectedItems()
                if item.data(0,Qt.UserRole) and item.parent().isExpanded()}

    def selection_changed(self):
        count=len(self.selected_ids())
        self.selection_count.setText(f"{count} selected")
        self.bulk_bar.setVisible(count>1)
        self.right.setEnabled(count<=1)
        if count>1:
            self.stop_capture()

    def set_selected_enabled(self,enabled):
        self.update_enabled(self.selected_ids(),enabled)

    def delete_selected(self):
        self.remove_shortcuts(self.selected_ids())

    def add_category(self):
        app_id=self.app_combo.currentData()
        if not app_id:
            return
        name, accepted=QInputDialog.getText(self, "Add category",
            f"New category for {self.apps[app_id].name}:")
        if not accepted:
            return
        try:
            name=self.store.add_category(app_id, name)
        except (ValueError, sqlite3.Error) as error:
            QMessageBox.warning(self,"Add category",str(error))
            return
        self.update_categories()
        self.category.setCurrentText(name)
        self.status.setText(f"Added category {name} for {self.apps[app_id].name}")

    def update_categories(self):
        app_id=self.app_combo.currentData()
        if not app_id:
            return
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItems(self.store.categories(app_id))
        self.category.setCurrentText("Edit")
        self.category.blockSignals(False)

    def edit(self,shortcut_id):
        self.flush_autosave()
        shortcut=next((s for s in self.shortcuts if s.id==shortcut_id),None)
        if not shortcut:
            return
        self.stop_capture()
        self.loading_editor=True
        self.editing_id=shortcut.id; self.editing_enabled=shortcut.enabled
        self.save_button.hide(); self.cancel_button.hide()
        self.editor_heading.setText("Edit Shortcut")
        self.shortcut_mode.setCurrentIndex(mode_for(shortcut.keys))
        self.sequence_input.setText("".join(chr(k) for k in shortcut.keys[1:]) if self.shortcut_mode.currentIndex()==1 else "")
        self.capture.set_keys(shortcut.keys); self.action.setText(shortcut.action)
        self.app_combo.setCurrentIndex(self.app_combo.findData(shortcut.app_id))
        self.update_categories()
        self.category.setCurrentText(shortcut.category)
        self.frequency.setValue(shortcut.frequency*100)
        self.loading_editor=False
        self.error.clear()
        if shortcut_id in self.rows and not self.rows[shortcut_id].isHidden() and self.rows[shortcut_id].parent().isExpanded():
            self.table.setCurrentItem(self.rows[shortcut_id])

    def open_editor(self,shortcut_id):
        self.edit(shortcut_id)
        if self.compact:
            self.tabs.setCurrentWidget(self.editor_scroll)

    def add_shortcut(self):
        if self.compact:
            self.tabs.setCurrentWidget(self.editor_scroll)
        self.flush_autosave()
        self.loading_editor=True
        self.stop_capture()
        self.editing_id=None; self.editing_enabled=True
        self.editor_heading.setText("Add Shortcut"); self.shortcut_mode.setCurrentIndex(0); self.sequence_input.clear(); self.capture.set_keys(())
        self.action.clear()
        self.update_categories(); self.category.setCurrentText("Edit"); self.frequency.setValue(75)
        self.table.clearSelection(); self.error.clear()
        self.save_button.show(); self.cancel_button.show()
        self.loading_editor=False
        self.focus_app_search()

    def change_shortcut_mode(self, index):
        self.stop_capture()
        self.capture.setVisible(index != 1)
        self.sequence_input.setVisible(index == 1)
        if not self.loading_editor:
            self.capture.set_keys(())
            self.sequence_input.clear()

    def start_capture(self):
        self.observer.individual_recording=self.shortcut_mode.currentIndex()==2
        self.observer.recording=True
        self.error.setText("Press one key. Release modifiers to record them." if self.observer.individual_recording
                           else "Press your shortcut. Escape cancels recording.")
    def stop_capture(self):
        self.observer.recording=False
        if hasattr(self,"capture"):
            self.capture.recording=False; self.capture.update()

    def on_chord(self,keys,foreground,observed_at):
        prompt=self.trainer.pending
        if (self.training_app and prompt and tuple(keys)==(27,) and prompt.shortcut.keys!=(27,)
                and foreground and same_executable(prompt.executable,foreground.executable)
                and prompt.started<=observed_at<prompt.deadline):
            self.skip_training()
            return
        if self.observer.recording and foreground and foreground.pid==os.getpid():
            if not keys:
                self.error.setText("Press one key, or choose Key combination.")
                return
            if tuple(keys)!=(27,) or self.observer.individual_recording:
                self.capture.set_keys(keys)
            self.stop_capture(); self.error.clear()
            self.schedule_autosave()
            return
        if self.training_app and self.trainer.pending and observed_at >= self.trainer.pending.deadline:
            self.finish_training("Time is up")
            return
        attempted_prompt=self.trainer.pending
        sid=self.trainer.key_pressed(keys,foreground,observed_at)
        if sid:
            if not self.training_app:
                self.observer.interception.complete(attempted_prompt,observed_at)
            self.reminder.deadline=observed_at
            awarded=not self.training_app and not self.reminder.revealed
            if awarded:
                self.store.increment(sid)
            self.shortcuts=self.store.shortcuts()
            row=self.rows.get(sid)
            shortcut=next(s for s in self.shortcuts if s.id==sid)
            if row:
                row.setText(4,f"{shortcut.uses:,}")
            self.reminder.hide()
            if self.training_app:
                self.observer.skip_prompt=None
                self.training_score += 1
                self.training_last = sid
                self.status.setText(f"Training · {self.training_score} successful shortcuts")
                self.training_tick(foreground)
            else:
                self.status.setText(f"Practiced {shortcut.action} · " + (f"{shortcut.uses:,} successful uses" if awarded else "revealed · no point"))

    def schedule_autosave(self, *_):
        if self.editing_id and not self.loading_editor:
            self.autosave_timer.start()

    def flush_autosave(self):
        if self.autosave_timer.isActive():
            self.autosave_timer.stop()
            self.autosave()

    def autosave(self):
        if self.loading_editor or not self.editing_id:
            return
        previous=next((s for s in self.shortcuts if s.id==self.editing_id),None)
        if not previous:
            return
        keys=self.editor_keys()
        if not keys:
            return
        action=self.action.text().strip()
        category=self.category.currentText().strip()
        if not action or not category:
            self.error.setText("Enter an action and category to save this change.")
            return
        updated=replace(previous,app_id=self.app_combo.currentData(),keys=keys,
            action=action,category=category,frequency=self.frequency.value()/100,
            muted=False,enabled=self.editing_enabled)
        if updated == previous:
            self.error.clear()
            return
        try:
            self.store.save(updated)
        except sqlite3.IntegrityError:
            self.error.setText("This application already has that shortcut. Changes were not saved.")
            return
        except (ValueError,sqlite3.Error) as error:
            self.error.setText(f"Could not save: {error}")
            return
        if self.trainer.pending and self.trainer.pending.shortcut.id==updated.id:
            self.dismiss_reminder()
        self.shortcuts=self.store.shortcuts(); self.observer.configure(self.shortcuts)
        if previous.app_id!=updated.app_id:
            self.collapsed.discard(updated.app_id)
        self.refresh_table()
        self.error.clear(); self.status.setText(f"Saved {updated.action}" + (" · muted" if updated.muted else ""))

    def save(self):
        self.stop_capture()
        previous=next((s for s in self.shortcuts if s.id==self.editing_id),None)
        keys=self.editor_keys()
        if not keys:
            return
        shortcut=Shortcut(self.editing_id or uuid.uuid4().hex,self.app_combo.currentData(),keys,
            self.action.text().strip(),self.category.currentText().strip(),self.frequency.value()/100,
            False,self.editing_enabled,previous.uses if previous else 0,
            priority=previous.priority if previous else DEFAULT_PRIORITY,
            favorite=previous.favorite if previous else False)
        try:
            self.store.save(shortcut)
        except sqlite3.IntegrityError:
            self.error.setText("This application already has that shortcut. Edit the existing row."); return
        except ValueError as error:
            self.error.setText(str(error)); return
        except sqlite3.Error as error:
            self.error.setText(f"Could not save: {error}"); return
        self.dismiss_reminder()
        self.editing_id=shortcut.id
        self.collapsed.discard(shortcut.app_id)
        self.reload(); self.edit(shortcut.id)
        self.status.setText(f"Saved {shortcut.action}" + (" · muted" if shortcut.muted else ""))

    def editor_keys(self):
        mode=self.shortcut_mode.currentIndex()
        if mode==1:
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

    def cancel_edit(self):
        self.stop_capture()
        if self.editing_id:
            self.edit(self.editing_id)
        elif self.shortcuts:
            self.edit(self.shortcuts[0].id)
        else:
            self.add_shortcut()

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
        self.flush_autosave()
        self.store.delete_many(ids)
        self.after_removal()
        self.status.setText("Shortcut deleted" if len(ids)==1 else f"Deleted {len(ids)} shortcuts")

    def after_removal(self):
        self.reload()
        remaining={s.id for s in self.shortcuts}
        if self.trainer.pending and self.trainer.pending.shortcut.id not in remaining:
            self.dismiss_reminder()
        if self.editing_id and self.editing_id not in remaining:
            self.add_shortcut()
        elif self.editing_id:
            self.edit(self.editing_id)
        else:
            self.update_categories()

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
            self.status.setText(f"Could not save priority: {error}")
            return
        self.shortcuts[index]=updated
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
            self.status.setText(f"Could not save favorite: {error}")
            return
        self.shortcuts[index]=updated
        self.status.setText(f"{'Added to' if checked else 'Removed from'} favorites · {updated.action}")
        favorites_only=self.training_favorites_only if self.training_app else self.trainer.favorites_only
        pending=self.trainer.pending
        if not checked and favorites_only and pending and pending.shortcut.id==shortcut_id:
            self.trainer.cancel()
            self.reminder.hide()
            self.observer.sequence_listening=False
            self.observer.skip_prompt=None
            self.observer.interception.clear()

    def toggle_enabled(self,shortcut_id,enabled):
        ids=self.selected_ids()
        self.update_enabled(ids if shortcut_id in ids else {shortcut_id},enabled)

    def update_enabled(self,ids,enabled):
        if not ids:
            return
        self.store.set_enabled(ids,enabled)
        for sid in ids:
            check=self.table.itemWidget(self.rows[sid],0).findChild(QCheckBox)
            check.blockSignals(True)
            check.setChecked(enabled)
            check.blockSignals(False)
        self.shortcuts=self.store.shortcuts(); self.observer.configure(self.shortcuts)
        if self.editing_id in ids:
            self.editing_enabled=enabled
        if not enabled and self.trainer.pending and self.trainer.pending.shortcut.id in ids:
            self.dismiss_reminder()
        noun="shortcut" if len(ids)==1 else "shortcuts"
        self.status.setText(f"Practice {'enabled' if enabled else 'disabled'} for {len(ids)} {noun}")

    def reload(self):
        self.shortcuts=self.store.shortcuts()
        self.observer.configure(self.shortcuts)
        self.refresh_apps(); self.refresh_table()

    def discover_apps(self):
        if self.discovering or self._closing:
            return
        self.discovering=True
        def scan():
            try:
                apps=discover_applications()
            except OSError:
                apps=[]
            if not self._closing:
                self.bridge.apps_found.emit(apps)
        threading.Thread(target=scan,daemon=True).start()

    def on_discovered(self,apps):
        self.discovering=False
        if self._closing:
            return
        snapshot=frozenset(a.id for a in apps)
        if snapshot==getattr(self,"discovered_ids",None) or not snapshot.difference(self.apps):
            self.discovered_ids=snapshot
            return
        self.discovered_ids=snapshot
        remapped=self.store.merge_discovered_apps(apps)
        current=self.app_combo.currentData()
        self.collapsed={remapped.get(x,x) for x in self.collapsed}
        if self.training_app:
            self.training_app=remapped.get(self.training_app,self.training_app)
        self.practice_settings=self.store.get_settings()
        self.trainer.settings=self.practice_settings.copy()
        self.apps={a.id:a for a in self.store.applications()}
        self.shortcuts=self.store.shortcuts(); self.observer.configure(self.shortcuts)
        self.icons.clear(); self.refresh_table()
        self.refresh_apps(remapped.get(current,current))
        self.status.setText(f"{len(self.apps)-1} applications found · Check a row to enable practice")
        return remapped

    def browse_app(self):
        path,_=QFileDialog.getOpenFileName(self,"Choose an application","","Windows applications (*.exe)")
        if path:
            app=app_from_path(path)
            self.discovered_ids=None
            remapped=self.on_discovered([app]) or {}
            if self.editing_id:
                self.add_shortcut()
            self.refresh_apps()
            self.app_combo.setCurrentIndex(self.app_combo.findData(remapped.get(app.id,app.id)))
            self.focus_app_search()

    def app_context_menu(self,point):
        menu=QMenu(self)
        menu.addAction("Browse for application…",self.browse_app)
        menu.addAction("Refresh installed applications",self.discover_apps)
        menu.exec(self.app_combo.mapToGlobal(point))

    def import_markdown(self):
        self.stop_capture()
        self.flush_autosave()
        path,_=QFileDialog.getOpenFileName(self,"Import shortcuts","","Markdown (*.md *.markdown *.mdown)")
        if not path:
            return
        try:
            rows=list(read_rows(Path(path).read_text(encoding="utf-8-sig")))
        except (OSError, UnicodeError) as error:
            QMessageBox.warning(self,"Cannot read Markdown",str(error))
            return
        if not rows:
            QMessageBox.information(self,"Import shortcuts",
                "No data rows found. Include a Markdown table with Shortcut, Action and Category headers.")
            return
        dialog=QDialog(self)
        dialog.setWindowTitle("Import shortcuts")
        dialog.resize(940,560)
        layout=QVBoxLayout(dialog)
        layout.addWidget(QLabel("Destination application"))
        destination=QComboBox()
        for i in range(self.app_combo.count()):
            destination.addItem(self.app_combo.itemIcon(i),self.app_combo.itemText(i),self.app_combo.itemData(i))
        destination.setCurrentIndex(max(0,destination.findData(self.app_combo.currentData())))
        layout.addWidget(destination)
        table=QTreeWidget()
        table.setRootIsDecorated(False)
        table.setHeaderLabels(["Line","Shortcut","Type","Action","Category","Status"])
        table.header().setSectionResizeMode(3,QHeaderView.Stretch)
        for i,width in enumerate((52,140,148,200,144,200)):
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
        ready=[]

        def refresh():
            app_id=destination.currentData()
            table.clear()
            ready.clear()
            duplicates=0
            for row in preview(rows,app_id,self.store.shortcuts(include_references=True),self.store.categories(app_id)):
                kind=""
                if row.shortcut:
                    ready.append(row.shortcut)
                    kind="Reference only" if row.shortcut.reference_only else TYPES[mode_for(row.shortcut.keys)]
                elif row.status=="Duplicate":
                    duplicates+=1
                item=QTreeWidgetItem(table,[str(row.line),row.text,kind,row.action,row.category,row.status])
                for col in range(1,6):
                    item.setToolTip(col,item.text(col).replace("<","&lt;"))
            references=sum(s.reference_only for s in ready)
            summary.setText(f"{len(ready)} ready · {references} finder only · {duplicates} duplicates")
            confirm.setEnabled(bool(ready))

        destination.currentIndexChanged.connect(refresh)
        refresh()
        result=dialog.exec()
        dialog.deleteLater()
        if not result or not ready:
            return
        try:
            self.store.import_shortcuts(ready,Path(path).name)
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.warning(self,"Import failed",f"No shortcuts imported. {error}")
            return
        self.undo_button.show()
        app_id=ready[0].app_id
        self.collapsed.discard(app_id)
        self.reload()
        first=next((s for s in ready if not s.reference_only),None)
        if first:
            self.edit(first.id)
        self.status.setText(summary.text().replace(" ready"," imported"))

    def undo_import(self):
        self.stop_capture()
        self.flush_autosave()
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
            count=self.store.undo_import(batch["id"])
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.warning(self,"Could not undo import",str(error))
            return
        self.undo_button.setVisible(bool(self.store.import_history()))
        self.after_removal()
        noun="shortcut" if count==1 else "shortcuts"
        self.status.setText(f"Import reverted · {count} {noun} removed")

    def show_help(self):
        dialog=QDialog(self); dialog.setWindowTitle("ShortcutMaster Help"); dialog.resize(720,760)
        layout=QVBoxLayout(dialog)
        content=QTextBrowser(); content.setOpenExternalLinks(False)
        content.setStyleSheet("QTextBrowser { background:#11171b; border:1px solid #41494e; border-radius:8px; padding:12px; }")
        content.setMarkdown("""# ShortcutMaster

Practice shortcuts for the applications you use.

## Add and edit shortcuts

Choose **Add Shortcut**, then select an **Application** or use **Browse** for an unlisted program. Choose **System Wide** for a shortcut that works everywhere. Select **Key combination** to record keys pressed together, or **Typed sequence** for characters entered one after another. Enter an action, choose a category, and save. Use **+** beside Category to create an application-specific category. Existing shortcuts save edits automatically. The row checkbox enables practice; the trash icon deletes the shortcut.

Choose **Individual key** for a single character or named key. Case matters. Tap and release a modifier by itself to record it.

## Import Markdown

Rows with unsupported shortcut formatting are imported into **Improper format** as reference-only entries. They appear in Shortcut Finder for the destination app and never enter the main table, training or automatic practice.

Use **Undo import** to choose a recorded import and remove its shortcuts and unused new categories, even after restarting. This includes edits and usage counts on those imported rows.

For bulk changes, **Ctrl+click** individual rows or **Shift+click** a range. Choose **Check**, **Uncheck** or **Delete** below the table.

Choose **Import**, open a UTF-8 Markdown file, select the destination app and review the preview. Only ready rows are added. Existing entries are preserved.

| Shortcut | Action | Category |
| --- | --- | --- |
| Ctrl+C | Copy | Editing |
| x | Close tab | Navigation |
| g$ | Last tab | Navigation |

All tables with these headers are included. Use + between combination keys. Named keys like F5 and single characters are individual keys. Adjacent characters like tY are typed sequences.

## Favorites

Check **Favorite** in the table to save a shortcut as a favorite. The leftmost checkbox still controls whether you practice it. Choose **Favorites only** after pressing **Begin**, or check **Favorites only** in **Train**. Each choice applies to that session.

## Priority

Choose a **Priority** from 1 to 10 in the table. Changes save immediately. Shortcuts start at 5. Priority 10 carries 3.25 times the weight of priority 5. Automatic practice multiplies that weight by **Frequency**. Train uses priority alone.

## Automatic practice

Press **Begin**, choose **All eligible shortcuts** or **Favorites only**, then select your applications. Press **Start** to begin automatic practice and **End** to stop it. Practice starts stopped each time you open the app. Training and Shortcut Finder remain available. Use **Settings** to configure prompts.

Press **Ctrl+Shift+C** to preview and save background, text, accent and border colors, or reset to the original colors. Narrow windows use Shortcuts and Edit tabs.

## Training

Choose **Train**, select a random application or choose one, and check the categories you want. Optionally enable **Hard mode** and set the time per shortcut. Switch to the chosen application to begin. **Training performs real actions in the active app**, including closing tabs or files. Automatic practice blocks the prompted shortcut. Each correct training response advances the session without changing **Times Used**. The final score appears when time runs out.

## Keyboard shortcuts

**Ctrl+Alt+Shift+S** opens the shortcut finder from any app while ShortcutMaster is running. Type part of the action or describe what you want to do, use the arrow keys to browse, and press **Esc** to return. Results include the active app and System Wide shortcuts, even if muted or disabled for practice.

These apply while the main ShortcutMaster window is active:

- **Ctrl+A** — Add Shortcut
- **Ctrl+T** — Train
- **Ctrl+S** — Settings
- **Ctrl+F** — Focus the editor’s application picker
- **Ctrl+B** — Begin or End automatic practice
- **Ctrl+I** — Import
- **Ctrl+Shift+I** — Undo import
- **Ctrl+Shift+C** — Customize colors
- **F1** — Help
- **Ctrl+O** — Browse for application
- **Ctrl+Shift+N** — Add category
- **Ctrl+Shift+E** — Check selected shortcuts
- **Ctrl+Shift+D** — Uncheck selected shortcuts
- **Ctrl+Shift+Delete** — Delete selected shortcuts
- **Alt+S / Alt+C** — Save / Cancel a new shortcut
- **Enter** on the focused Save button — save a new shortcut

## Keep practicing

After pressing Begin, minimize ShortcutMaster to keep automatic practice running. Use the system tray menu to begin or end reminders or quit. Closing the window exits the application.
""")
        layout.addWidget(content)
        buttons=QDialogButtonBox(QDialogButtonBox.Close); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        dialog.exec()

    def choose_practice_scope(self):
        dialog=QDialog(self)
        dialog.setWindowTitle("Begin automatic practice")
        layout=QVBoxLayout(dialog)
        title=QLabel("Which shortcuts do you want to practice?")
        title.setObjectName("heading")
        layout.addWidget(title)
        eligible=[s for s in self.shortcuts if Trainer.practice_candidate(s)]
        count=sum(s.favorite for s in eligible)
        all_shortcuts=QPushButton(f"All eligible shortcuts ({len(eligible)})")
        all_shortcuts.setDefault(True)
        all_shortcuts.clicked.connect(dialog.accept)
        layout.addWidget(all_shortcuts)
        favorites=QPushButton(f"Favorites only ({count})")
        favorites.setEnabled(count>0)
        favorites.setCheckable(True)
        favorites.clicked.connect(dialog.accept)
        layout.addWidget(favorites)
        if not count:
            note=QLabel("To practice favorites, check Favorite on an enabled shortcut with Frequency above 0%.")
            note.setWordWrap(True)
            layout.addWidget(note)
        cancel=QDialogButtonBox(QDialogButtonBox.Cancel)
        cancel.rejected.connect(dialog.reject)
        layout.addWidget(cancel)
        if dialog.exec()!=QDialog.Accepted:
            return None
        return favorites.isChecked()

    def choose_practice_apps(self):
        favorites_only=self.choose_practice_scope()
        if favorites_only is None:
            return False
        dialog=QDialog(self)
        dialog.setWindowTitle("Begin automatic practice")
        dialog.resize(460,500)
        layout=QVBoxLayout(dialog)
        heading=QLabel("Practice applications · Favorites only" if favorites_only else "Practice applications")
        heading.setObjectName("heading")
        layout.addWidget(heading)
        all_apps=QCheckBox("All applications")
        layout.addWidget(all_apps)
        search=QLineEdit()
        search.setPlaceholderText("Search applications…")
        search.setClearButtonEnabled(True)
        layout.addWidget(search)
        app_list=QListWidget(); app_list.setMinimumHeight(180)
        app_list.setStyleSheet("QListWidget {border:1px solid #697078; border-radius:8px; background:#15191c;} QListWidget::item {padding:6px;}")
        layout.addWidget(app_list,1)
        selected=self.practice_settings.get("apps")
        for app in sorted((a for a in self.apps.values() if a.id != SYSTEM),key=lambda a:a.name.casefold()):
            item=QListWidgetItem(self.app_icon(app.id),app.name); item.setData(Qt.UserRole,app.id)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setToolTip(app.executable)
            item.setCheckState(Qt.Checked if selected and app.id in selected else Qt.Unchecked)
            app_list.addItem(item)
        favorite_apps={s.app_id for s in self.shortcuts if Trainer.practice_candidate(s,favorites_only=True)}
        note=QLabel()
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        start=buttons.button(QDialogButtonBox.Ok)
        start.setText("Start")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        def checked_apps():
            return [app_list.item(i).data(Qt.UserRole) for i in range(app_list.count())
                    if app_list.item(i).checkState()==Qt.Checked]

        def update_selection():
            chosen=checked_apps()
            count=len(chosen)
            valid=all_apps.isChecked() or count>0
            no_match=(favorites_only and valid and not all_apps.isChecked()
                      and SYSTEM not in favorite_apps and favorite_apps.isdisjoint(chosen))
            if no_match:
                note.setText("No eligible favorites in these applications. Choose another application.")
            elif favorites_only:
                note.setText("System Wide favorites apply in the applications you choose.")
            else:
                note.setText("System Wide shortcuts are included in the applications you choose.")
            start.setEnabled(valid and not no_match)
            start.setText("Start" if all_apps.isChecked() or not count else f"Start ({count})")

        def filter_apps(text):
            for i in range(app_list.count()):
                item=app_list.item(i)
                item.setHidden(text.casefold() not in item.text().casefold())

        def select_all(checked):
            if checked:
                app_list.blockSignals(True)
                for i in range(app_list.count()):
                    app_list.item(i).setCheckState(Qt.Unchecked)
                app_list.blockSignals(False)
            update_selection()

        def select_individual(item):
            if item.checkState()==Qt.Checked:
                all_apps.setChecked(False)
            update_selection()

        search.textChanged.connect(filter_apps)
        app_list.itemChanged.connect(select_individual)
        all_apps.toggled.connect(select_all)
        all_apps.setChecked(selected is None)
        update_selection()
        if dialog.exec()!=QDialog.Accepted:
            return False
        self.practice_settings["apps"]=None if all_apps.isChecked() else checked_apps()
        self.store.save_settings(self.practice_settings)
        self.trainer.favorites_only=favorites_only
        return True

    def practice_dialog(self):
        dialog=QDialog(self); dialog.setWindowTitle("Settings"); dialog.setMinimumWidth(560)
        screen=(self.screen() or QApplication.primaryScreen()).availableGeometry()
        dialog.resize(min(650,screen.width()-40),min(650,screen.height()-40))
        layout=QVBoxLayout(dialog)
        heading=QLabel("Automatic practice"); heading.setObjectName("heading"); layout.addWidget(heading)
        layout.addWidget(QLabel("Chance per interval (0 = never, 1 = always)"))
        chance=QDoubleSpinBox(); chance.setRange(0,1); chance.setDecimals(2); chance.setSingleStep(.05)
        chance.setValue(self.practice_settings["chance"]); layout.addWidget(chance)
        layout.addWidget(QLabel("Interval (minutes)"))
        interval=QDoubleSpinBox(); interval.setRange(.1,1440); interval.setDecimals(1); interval.setSingleStep(1)
        interval.setValue(self.practice_settings["interval"]); layout.addWidget(interval)
        layout.addWidget(QLabel("Time to respond (seconds)"))
        seconds=QDoubleSpinBox(); seconds.setDecimals(0); seconds.setRange(1,3600)
        seconds.setValue(self.practice_settings["seconds"]); layout.addWidget(seconds)
        layout.addWidget(QLabel("Shortcut display"))
        visibility=QComboBox()
        for label,value in (("Show shortcut","show"),("Hide shortcut","hide"),("Reveal button · no point if revealed","reveal")):
            visibility.addItem(label,value)
        visibility.setCurrentIndex(max(0,visibility.findData(self.practice_settings["visibility"]))); layout.addWidget(visibility)
        note=QLabel("System Wide shortcuts apply within the selected applications. Priority and frequency determine how often each eligible shortcut appears.")
        note.setWordWrap(True); note.setStyleSheet("font-size:10px;color:#aab5c4;"); layout.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        dialog.adjustSize()
        if dialog.exec()!=QDialog.Accepted: return
        self.practice_settings={"chance":chance.value(),"interval":interval.value(),"apps":self.practice_settings["apps"],
                                "seconds":int(seconds.value()),"visibility":visibility.currentData()}
        self.store.save_settings(self.practice_settings)
        if not self.training_app:
            self.trainer.cancel(); self.reminder.hide(); self.observer.sequence_listening=False
        self.trainer.configure(self.practice_settings)
        self.status.setText("Automatic practice settings saved")

    def training_candidates(self, app_id, category=None, favorites_only=False):
        return [s for s in self.shortcuts if (app_id == SYSTEM or s.app_id == app_id) and s.enabled and not s.muted
                and (not favorites_only or s.favorite)
                and (category is None or s.category.casefold() in category)]

    def choose_training(self):
        if self.training_app:
            self.finish_training("Training stopped")
            return
        available=self.training_candidates(SYSTEM)
        if not available:
            QMessageBox.information(self,"Train", "Enable at least one unmuted shortcut to start training.")
            return
        dialog=QDialog(self); dialog.setWindowTitle("Train"); dialog.setMinimumWidth(420)
        layout=QVBoxLayout(dialog)
        title=QLabel("Choose how to train"); title.setObjectName("heading"); layout.addWidget(title)
        favorites=QCheckBox("Favorites only")
        favorite_apps={s.app_id for s in available if s.favorite}
        favorites.setEnabled(bool(favorite_apps))
        layout.addWidget(favorites)
        if not favorite_apps:
            note=QLabel("Check Favorite on an enabled shortcut to train with favorites.")
            note.setWordWrap(True)
            layout.addWidget(note)
        layout.addWidget(QLabel("Choose an application, then switch to it to begin."))
        mode_buttons=QHBoxLayout(); mode_buttons.setSpacing(10)
        random_button=QPushButton("Random app"); choose_button=QPushButton("Choose app")
        mode_group=QButtonGroup(dialog); mode_group.setExclusive(True)
        for button in (random_button,choose_button):
            button.setCheckable(True)
            button.setStyleSheet("QPushButton:checked { background:#ff9100; color:#101418; border:1px solid #ffb13a; font-weight:600; }")
            mode_group.addButton(button); mode_buttons.addWidget(button)
        random_button.setChecked(True); layout.addLayout(mode_buttons)
        applications=QComboBox()
        applications.hide(); layout.addWidget(applications)
        layout.addWidget(QLabel("Shortcut categories"))
        categories=QListWidget(); categories.setAccessibleName("Training categories")
        categories.setMaximumHeight(150)
        categories.setStyleSheet("QListWidget {border:1px solid #697078; border-radius:8px; background:#15191c;} QListWidget::item {padding:5px;}")
        layout.addWidget(categories)
        all_categories=QCheckBox("Select all categories"); all_categories.setChecked(True)
        layout.addWidget(all_categories)
        def select_all_categories(checked):
            categories.blockSignals(True)
            for i in range(categories.count()):
                categories.item(i).setCheckState(Qt.Checked if checked else Qt.Unchecked)
            categories.blockSignals(False)
        def update_all_categories(item):
            all_categories.blockSignals(True)
            all_categories.setChecked(all(categories.item(i).checkState()==Qt.Checked for i in range(categories.count())))
            all_categories.blockSignals(False)
        all_categories.toggled.connect(select_all_categories)
        categories.itemChanged.connect(update_all_categories)
        def refresh_categories():
            app_id=SYSTEM if random_button.isChecked() else applications.currentData()
            names={}
            for shortcut in self.training_candidates(app_id,favorites_only=favorites.isChecked()):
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
        applications.currentIndexChanged.connect(refresh_categories)
        eligible_ids={s.app_id for s in available} | {SYSTEM}
        def refresh_training_apps():
            previous=applications.currentData()
            ids=favorite_apps if favorites.isChecked() else eligible_ids
            applications.blockSignals(True)
            applications.clear()
            for app in sorted(self.apps.values(),key=lambda a:a.name.casefold()):
                if app.id in ids:
                    applications.addItem(self.app_icon(app.id),app.name,app.id)
            applications.setCurrentIndex(max(0,applications.findData(previous)))
            applications.blockSignals(False)
            refresh_categories()
        favorites.toggled.connect(refresh_training_apps)
        def mode_changed(checked):
            applications.setVisible(choose_button.isChecked())
            refresh_categories()
            dialog.adjustSize()
        choose_button.toggled.connect(mode_changed)
        refresh_training_apps()
        hard_mode=QCheckBox("Hard mode · hide the shortcut keys")
        hard_mode.setChecked(self.training_hard); layout.addWidget(hard_mode)
        time_row=QHBoxLayout(); time_row.addWidget(QLabel("Time per shortcut")); time_row.addStretch()
        seconds=QDoubleSpinBox(); seconds.setDecimals(0); seconds.setRange(1,3600)
        seconds.setValue(self.training_seconds); seconds.setSuffix(" seconds")
        seconds.setToolTip("Time allowed for each prompt, from 1 to 3,600 seconds.")
        time_row.addWidget(seconds); layout.addLayout(time_row)
        buttons=QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Ok)
        buttons.button(QDialogButtonBox.Ok).setText("Start training")
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        if dialog.exec() != QDialog.Accepted:
            return
        category={categories.item(i).data(Qt.UserRole) for i in range(categories.count())
                  if categories.item(i).checkState()==Qt.Checked}
        favorites_only=favorites.isChecked()
        if random_button.isChecked():
            matching_ids={s.app_id for s in self.training_candidates(SYSTEM,category,favorites_only)}
            if matching_ids and not favorites_only:
                matching_ids.add(SYSTEM)
            matching_apps=[app for app in self.apps.values() if app.id in matching_ids]
        else:
            selected=applications.currentData()
            matching_apps=[self.apps[selected]] if self.training_candidates(selected,category,favorites_only) else []
        if not matching_apps:
            QMessageBox.information(self,"Train", "Select at least one category with enabled, unmuted shortcuts.")
            return
        app_id = random.choice(matching_apps).id if random_button.isChecked() else matching_apps[0].id
        self.trainer.cancel(); self.reminder.hide(); self.stop_capture()
        # Drop automatic practice prompts, including their post-prompt grace periods.
        self.observer.interception.clear()
        self.observer.sequence_listening=False
        self.trainer.paused=False
        self.training_app=app_id; self.training_score=0; self.training_last=None
        self.training_category=category
        self.training_favorites_only=favorites_only
        self.training_hard=hard_mode.isChecked(); self.training_seconds=int(seconds.value())
        self.train_button.setText("Stop Training")
        self.status.setText(f"Training ready · switch to {self.apps[app_id].name} to begin")
        QMessageBox.information(self,"Training ready",f"Switch to {self.apps[app_id].name} to begin. You have {self.training_seconds} seconds for each shortcut.\n\nTraining shortcuts perform real actions in the active app.")

    def skip_training(self):
        prompt=self.trainer.pending
        if not self.training_app or not prompt:
            return
        if time.monotonic()>=prompt.deadline:
            self.finish_training("Time is up")
            return
        self.training_last=prompt.shortcut.id
        self.training_skipped=True
        self.trainer.cancel()
        self.observer.skip_prompt=None
        self.observer.sequence_listening=False
        self.reminder.hide()
        self.training_tick(self.observer.foreground())

    def finish_training(self, reason):
        if not self.training_app:
            return
        app_name=self.apps[self.training_app].name
        score=self.training_score
        self.training_app=None; self.training_last=None; self.training_category=None
        self.trainer.configure(self.practice_settings)
        self.observer.skip_prompt=None
        self.reminder.skip_button.hide()
        self.trainer.cancel(); self.observer.sequence_listening=False; self.reminder.hide()
        self.train_button.setText("Train")
        self.status.setText(f"Training ended · {score} successful shortcuts")
        QMessageBox.information(self,"Training complete",f"{reason}\n\n{app_name}: {score} successful shortcut{'s' if score != 1 else ''}.")

    def training_tick(self, foreground):
        pending=self.trainer.pending
        if pending:
            if time.monotonic() >= pending.deadline:
                self.finish_training("Time is up")
            else:
                self.reminder.countdown()
            return
        candidates=self.training_candidates(self.training_app,self.training_category,self.training_favorites_only)
        if not candidates:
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
        self.training_skipped=False
        now=time.monotonic()
        prompt=Prompt(shortcut,foreground.executable,now,now+self.training_seconds)
        self.trainer.pending=prompt; self.trainer.sequence_buffer=""
        self.observer.skip_prompt=prompt
        self.reminder.skip_button.setText("Skip" if shortcut.keys==(27,) else "Skip · Esc")
        self.reminder.skip_button.show()
        self.observer.sequence_listening=bool(shortcut.keys and shortcut.keys[0]==-1)
        self.reminder.present(prompt,target.name,hard_mode=self.training_hard)
        self.reminder.heading.set_full_text(f"Training{' · Hard mode' if self.training_hard else ''} · {self.training_score} successful")

    def tick(self):
        self.observer.sequence_listening = bool(self.trainer.pending and self.trainer.pending.shortcut.keys[0] == -1)
        foreground=self.observer.foreground()
        if self.observer.recording and (not foreground or foreground.pid!=os.getpid()):
            self.stop_capture(); self.error.setText("Recording stopped after switching applications.")
        if self.training_app:
            self.training_tick(foreground)
            return
        if not self.practice_running:
            return
        prompt=self.trainer.tick(foreground,self.shortcuts,self.apps)
        if prompt:
            self.observer.interception.arm(prompt)
            self.observer.sequence_listening = bool(prompt.shortcut.keys and prompt.shortcut.keys[0] == -1)
            self.reminder.present(prompt,self.apps[prompt.shortcut.app_id].name,visibility=self.practice_settings["visibility"])
        elif self.trainer.pending:
            self.reminder.countdown()
        elif self.reminder.isVisible():
            self.reminder.hide()

    def dismiss_reminder(self):
        if self.training_app:
            self.finish_training("Training stopped")
            return
        self.trainer.cancel(); self.observer.sequence_listening=False; self.reminder.hide()

    def monitor_error(self,message):
        self.status.setText(message)
        self.error.setText(message)

    def setup_tray(self):
        self.tray=QSystemTrayIcon(self.windowIcon(),self)
        self.tray.setToolTip("ShortcutMaster · shortcut practice")
        menu=QMenu(self)
        menu.addAction("Open ShortcutMaster",self.restore)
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
        self.begin_button.setText("End" if running else "Begin")
        self.begin_button.setToolTip(("End" if running else "Begin")+" automatic practice (Ctrl+B)")
        self.pause_action.setText(("End" if running else "Begin")+" automatic practice")
        if not self.training_app:
            self.dismiss_reminder()
            self.observer.interception.clear()
            self.trainer.paused=False
            self.trainer.configure(self.practice_settings)
        scope=" · Favorites only" if self.trainer.favorites_only else ""
        self.status.setText(f"Automatic practice running{scope}" if running else "Automatic practice stopped · press Begin to start")

    def customize(self):
        dialog=QDialog(self)
        dialog.setWindowTitle("Customize colors")
        layout=QVBoxLayout(dialog)
        original=self.store.get_colors()
        values={**DEFAULTS,**original}
        buttons={}
        def choose(role):
            from PySide6.QtGui import QColor
            color=QColorDialog.getColor(QColor(values[role]),dialog,f"{role} color")
            if color.isValid():
                values[role]=color.name()
                buttons[role].setText(f"{role} · {color.name()}")
                self.theme.apply(values)
        for role in DEFAULTS:
            button=QPushButton(f"{role} · {values[role]}")
            button.clicked.connect(lambda checked=False,r=role:choose(r))
            buttons[role]=button
            layout.addWidget(button)
        reset=QPushButton("Reset colors")
        reset.setShortcut(QKeySequence("Alt+R"))
        reset.setToolTip("Reset colors (Alt+R)")
        def reset_colors():
            values.update(DEFAULTS)
            self.theme.apply(values)
            for role,button in buttons.items():
                button.setText(f"{role} · {values[role]}")
        reset.clicked.connect(reset_colors)
        layout.addWidget(reset)
        actions=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        actions.accepted.connect(dialog.accept); actions.rejected.connect(dialog.reject)
        layout.addWidget(actions)
        if dialog.exec()==QDialog.Accepted:
            self.store.save_colors(values)
            self.theme.apply(values)
        else:
            self.theme.apply(original)
    def closeEvent(self,event):
        if not self._closing:
            self.finder.close()
            self.flush_autosave()
            self._closing=True
            self.discovery_timer.stop()
            self.timer.stop(); self.observer.stop(); self.reminder.close(); self.tray.hide(); self.store.close()
        event.accept()




