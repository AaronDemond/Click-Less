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

from PySide6.QtCore import Qt, QSize, QFileInfo, QObject, Signal, QTimer, QEvent
from PySide6.QtGui import QAction, QCursor, QIcon, QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QLineEdit, QListWidget, QListWidgetItem, QTreeWidget,
    QTreeWidgetItem, QHeaderView, QComboBox, QDoubleSpinBox, QCheckBox, QFileIconProvider,
    QFileDialog, QMenu, QSystemTrayIcon, QMessageBox, QSizeGrip, QAbstractItemView,
    QDialog, QDialogButtonBox, QInputDialog, QButtonGroup, QTextBrowser)
from .storage import Store, Shortcut, SYSTEM
from . import finder
from .markdown_import import TYPES, mode_for, preview, read_rows
from .trainer import Trainer, Prompt, same_executable, matches_application
from .windows import WindowsObserver, discover_applications, app_from_path, key_labels
from .widgets import STYLE, ORANGE, icon, icon_button, KeyCaps, AppDelegate


class Bridge(QObject):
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
    def __init__(self):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedSize(410,172)
        outer=QVBoxLayout(self); outer.setContentsMargins(0,0,0,0)
        panel=QFrame(); panel.setObjectName("reminderPanel")
        panel.setStyleSheet("QFrame#reminderPanel {background:#11181d;border:1px solid #9c5b13;border-radius:12px;}")
        outer.addWidget(panel)
        layout=QVBoxLayout(panel); layout.setContentsMargins(19,13,13,13); layout.setSpacing(6)
        top=QHBoxLayout(); layout.addLayout(top)
        logo=QLabel(); logo.setPixmap(icon("bolt",size=23).pixmap(23,23)); top.addWidget(logo)
        self.heading=QLabel("A moment to practice"); self.heading.setStyleSheet("font-size:12px;color:#ffac38;font-weight:600;")
        top.addWidget(self.heading); top.addStretch()
        self.skip_button=QPushButton("Skip · Esc")
        self.skip_button.setFocusPolicy(Qt.NoFocus)
        self.skip_button.setStyleSheet("font-size:12px; padding:3px 9px; min-height:18px;")
        self.skip_button.hide()
        top.addWidget(self.skip_button)
        close=icon_button("close","Dismiss reminder",size=16); close.setFocusPolicy(Qt.NoFocus)
        close.clicked.connect(self.dismissed); top.addWidget(close)
        self.action=QLabel(); self.action.setTextFormat(Qt.PlainText); self.action.setStyleSheet("font-size:14px;"); layout.addWidget(self.action)
        self.caps=KeyCaps(); layout.addWidget(self.caps)
        self.hidden_hint=QLabel("Recall the shortcut from memory")
        self.hidden_hint.setStyleSheet("font-size:11px;color:#aab5c4;")
        self.hidden_hint.setMinimumHeight(38); self.hidden_hint.hide(); layout.addWidget(self.hidden_hint)
        self.reveal_button=QPushButton("Reveal shortcut · no point")
        self.reveal_button.setFocusPolicy(Qt.NoFocus); self.reveal_button.setStyleSheet("font-size:10px;padding:3px;")
        self.reveal_button.clicked.connect(self.reveal); self.reveal_button.hide(); layout.addWidget(self.reveal_button)
        self.revealed=False; self.hidden_keys=()
        self.footer=QLabel(); self.footer.setStyleSheet("font-size:10px;color:#aab5c4;"); layout.addWidget(self.footer)
        self.deadline=0
    def present(self,prompt,app_name,hard_mode=False,visibility="show"):
        self.deadline=prompt.deadline
        self.heading.setText("A moment to practice")
        self.action.setText(self.action.fontMetrics().elidedText(prompt.shortcut.action,Qt.ElideRight,370))
        self.action.setToolTip(prompt.shortcut.action)
        self.revealed=False; self.hidden_keys=prompt.shortcut.keys
        self.reveal_button.setVisible(not hard_mode and visibility=="reveal")
        hard_mode=hard_mode or visibility in ("hide","reveal")
        self.caps.setVisible(not hard_mode)
        self.hidden_hint.setVisible(hard_mode and visibility != "reveal")
        self.caps.set_keys(() if hard_mode else prompt.shortcut.keys)
        self.app_name=app_name
        self.countdown()
        screen=QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        geometry=screen.availableGeometry()
        self.move(geometry.right()-self.width()-20,geometry.bottom()-self.height()-20)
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
        self.footer.setText(f"{self.app_name}  ·  Try it in {max(0,math.ceil(self.deadline-time.monotonic()))}s")


class MainWindow(QWidget):
    def __init__(self,store=None,monitor=True,discover=True):
        super().__init__(None,Qt.Window|Qt.FramelessWindowHint|Qt.WindowMinMaxButtonsHint)
        self.setObjectName("window")
        self.setWindowTitle("ShortcutMaster")
        self.setWindowIcon(icon("bolt",size=64))
        self.setMinimumSize(1280,760)
        self.resize(1672,941)
        self.store=store or Store()
        self.apps={a.id:a for a in self.store.applications()}
        self.shortcuts=self.store.shortcuts()
        self.selected_app=SYSTEM
        self.selected_apps={SYSTEM}
        self.editing_id=None
        self.editing_enabled=True
        self.loading_editor=False
        self.autosave_timer=QTimer(self); self.autosave_timer.setSingleShot(True)
        self.autosave_timer.setInterval(600); self.autosave_timer.timeout.connect(self.autosave)
        self.icons={}
        self.collapsed=set()
        self.rows={}
        self.provider=QFileIconProvider()
        self.trainer=Trainer()
        self.practice_settings=self.store.get_settings()
        self.trainer.configure(self.practice_settings)
        self.training_app=None
        self.training_score=0
        self.training_last=None
        self.training_category=None
        self.training_hard=False
        self.training_seconds=30
        self.bridge=Bridge(self)
        self.bridge.apps_found.connect(self.on_discovered)
        self.bridge.chord.connect(self.on_chord)
        self.bridge.error.connect(self.monitor_error)
        self.observer=WindowsObserver(self.bridge.chord.emit,self.bridge.error.emit)
        self.observer.configure(self.shortcuts)
        self.reminder=Reminder()
        self.finder=finder.ShortcutFinder()
        self.bridge.find.connect(self.toggle_finder)
        self.observer.on_find=self.bridge.find.emit
        self.reminder.dismissed.connect(self.dismiss_reminder)
        self.reminder.skip_button.clicked.connect(self.skip_training)
        self._closing=False
        self.build_ui()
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
        self.search_hotkey.activated.connect(self.search.setFocus)
        self.timer=QTimer(self); self.timer.setInterval(250); self.timer.timeout.connect(self.tick)
        if monitor:
            self.observer.start(); self.timer.start()
        if discover:
            threading.Thread(target=lambda:self.bridge.apps_found.emit(discover_applications()),daemon=True).start()
        self._initial_size()

    def _initial_size(self):
        screen=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1672,screen.width()-40),min(941,screen.height()-40))
        self.move(screen.center()-self.rect().center())

    def build_ui(self):
        root=QVBoxLayout(self); root.setContentsMargins(0,0,0,0); root.setSpacing(0)
        root.addWidget(TitleBar(self))
        body=QHBoxLayout(); body.setContentsMargins(9,1,5,0); body.setSpacing(16); root.addLayout(body,1)
        self.left=QFrame(); self.left.setObjectName("panel"); body.addWidget(self.left)
        left=QVBoxLayout(self.left); left.setContentsMargins(10,24,9,12); left.setSpacing(17)
        self.app_heading=QLabel(); self.app_heading.setObjectName("heading")
        self.app_heading.setContentsMargins(11,0,0,0); left.addWidget(self.app_heading)
        self.search=QLineEdit(); self.search.setPlaceholderText("Search applications…")
        self.search.setStyleSheet("QLineEdit { margin:0 7px; padding-left:16px; background:#101619; }")
        self.search.textChanged.connect(self.filter_apps); self.search.installEventFilter(self); left.addWidget(self.search)
        left.addSpacing(7)
        self.app_list=QListWidget(); self.app_list.setItemDelegate(AppDelegate(self.app_list))
        self.app_list.setMouseTracking(True); self.app_list.setSpacing(0)
        self.app_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.app_list.itemSelectionChanged.connect(self.app_selection_changed)
        self.app_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.app_list.installEventFilter(self)
        self.app_list.currentItemChanged.connect(self.select_app)
        self.app_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.app_list.customContextMenuRequested.connect(self.app_context_menu)
        left.addWidget(self.app_list,1)
        self.add_app=QPushButton("＋  Browse for application")
        self.add_app.setStyleSheet("font-size:10px;color:#aab5c4;padding:6px;border:none;background:transparent;")
        self.add_app.setToolTip("Add a portable or unlisted program by selecting its .exe file")
        self.add_app.clicked.connect(self.browse_app); left.addWidget(self.add_app)

        center=QVBoxLayout(); center.setSpacing(17); center.setContentsMargins(0,17,0,7); body.addLayout(center,1)
        toolbar=QHBoxLayout(); toolbar.setContentsMargins(6,0,0,0)
        self.add_button=QPushButton("  Add Shortcut"); self.add_button.setObjectName("add")
        self.add_button.setIcon(icon("plus",ORANGE)); self.add_button.setIconSize(QSize(30,30)); self.add_button.setFixedHeight(47)
        self.add_button.clicked.connect(self.add_shortcut); toolbar.addWidget(self.add_button)
        self.import_button=QPushButton("Import")
        self.import_button.setFixedHeight(47)
        self.import_button.clicked.connect(self.import_markdown)
        toolbar.addWidget(self.import_button)
        self.train_button=QPushButton("Train"); self.train_button.setObjectName("primary")
        self.train_button.setFixedHeight(47); self.train_button.clicked.connect(self.choose_training)
        toolbar.addWidget(self.train_button)
        settings_button=QPushButton("Settings"); settings_button.setFixedHeight(47)
        settings_button.clicked.connect(self.practice_dialog); toolbar.addWidget(settings_button)
        help_button=QPushButton("Help"); help_button.setFixedHeight(47)
        help_button.clicked.connect(self.show_help); toolbar.addWidget(help_button); toolbar.addStretch()
        center.addLayout(toolbar)
        self.table=QTreeWidget(); self.table.setColumnCount(7)
        self.table.setHeaderLabels(["", "Shortcut  ↑", "Action", "Category", "Times Used", "", ""])
        self.table.setRootIsDecorated(False); self.table.setIndentation(0)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.viewport().installEventFilter(self)
        self.table.header().setSectionResizeMode(QHeaderView.Fixed)
        self.table.header().setStretchLastSection(False)
        self.table.itemClicked.connect(self.table_clicked)
        center.addWidget(self.table,1)
        self.empty=QLabel("Select an application, then click Add Shortcut.",self.table)
        self.empty.setAlignment(Qt.AlignCenter); self.empty.setStyleSheet("color:#aab5c4;font-size:13px;")

        self.right=QFrame(); self.right.setObjectName("panel"); body.addWidget(self.right)
        right=QVBoxLayout(self.right); right.setContentsMargins(24,24,18,20); right.setSpacing(0)
        self.editor_heading=QLabel("Edit Shortcut"); self.editor_heading.setObjectName("heading"); right.addWidget(self.editor_heading)
        right.addSpacing(18); right.addWidget(line()); right.addSpacing(13)
        mode_row=QHBoxLayout(); mode_row.addWidget(QLabel("Press Shortcut")); mode_row.addStretch()
        self.shortcut_mode=QComboBox(); self.shortcut_mode.addItems(TYPES)
        self.shortcut_mode.setStyleSheet("QComboBox { font-size:10px; padding:3px; min-height:22px; } QComboBox:focus { border:2px solid #ffad20; background:#51320d; }")
        self.shortcut_mode.installEventFilter(self)
        mode_row.addWidget(self.shortcut_mode); right.addLayout(mode_row); right.addSpacing(9)
        self.capture=KeyCaps(capture=True); self.capture.setFixedHeight(57)
        self.capture.installEventFilter(self)
        self.capture.clicked.connect(self.start_capture); right.addWidget(self.capture)
        self.sequence_input=QLineEdit(); self.sequence_input.setPlaceholderText("Type sequence, e.g. yT")
        self.sequence_input.setMaxLength(32); self.sequence_input.hide(); right.addWidget(self.sequence_input)
        self.shortcut_mode.currentIndexChanged.connect(self.change_shortcut_mode)
        right.addSpacing(27); right.addWidget(QLabel("Action")); right.addSpacing(7)
        self.action=QLineEdit(); self.action.setPlaceholderText("What does this shortcut do?"); self.action.setMaxLength(120)
        right.addWidget(self.action)
        right.addSpacing(25); right.addWidget(QLabel("Application")); right.addSpacing(7)
        self.app_combo=QComboBox(); self.app_combo.setIconSize(QSize(29,29)); right.addWidget(self.app_combo)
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
        self.save_button.installEventFilter(self)
        self.cancel_button=QPushButton("Cancel"); self.cancel_button.setObjectName("editorCancel"); self.cancel_button.setFixedHeight(51)
        self.cancel_button.setStyleSheet("QPushButton#editorCancel:focus { border:3px solid #006bff; background:#1b2024; }")
        self.cancel_button.clicked.connect(self.cancel_edit)
        buttons.addWidget(self.save_button); buttons.addWidget(self.cancel_button); right.addLayout(buttons)
        right.addSpacing(28); right.addWidget(line()); right.addSpacing(23)
        frequency_row=QHBoxLayout(); frequency_row.addWidget(QLabel("Frequency")); frequency_row.addStretch()
        info=QLabel(); info.setPixmap(icon("info","#b8c6d8",22).pixmap(22,22))
        info.setToolTip("Shortcut frequency controls relative selection weight for automatic practice. 0% excludes this shortcut. Configure the interval and chance in Settings.")
        frequency_row.addWidget(info); right.addLayout(frequency_row); right.addSpacing(9)
        self.frequency=QDoubleSpinBox(); self.frequency.setRange(0,100); self.frequency.setDecimals(0)
        self.frequency.setValue(75); self.frequency.setSingleStep(5)
        percent=QLabel("%",self.frequency); percent.setStyleSheet("background:transparent;font-size:15px;")
        percent_layout=QHBoxLayout(self.frequency); percent_layout.setContentsMargins(0,0,13,0)
        percent_layout.addStretch(); percent_layout.addWidget(percent)
        percent.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.frequency.setToolTip("Relative selection weight for automatic practice. 0% excludes this shortcut.")
        right.addWidget(self.frequency); right.addSpacing(23)
        self.mute=QCheckBox("Mute (disable from suggestions)"); self.mute.setStyleSheet("font-size:13px;")
        right.addWidget(self.mute)
        self.action.textChanged.connect(self.schedule_autosave)
        self.sequence_input.textChanged.connect(self.schedule_autosave)
        self.category.currentTextChanged.connect(self.schedule_autosave)
        self.app_combo.currentIndexChanged.connect(self.schedule_autosave)
        self.shortcut_mode.currentIndexChanged.connect(self.schedule_autosave)
        self.frequency.valueChanged.connect(self.schedule_autosave)
        self.mute.toggled.connect(self.schedule_autosave)
        self.error=QLabel(); self.error.setObjectName("error"); self.error.setWordWrap(True)
        right.addSpacing(12); right.addWidget(self.error); right.addStretch()
        footer=QHBoxLayout(); footer.setContentsMargins(20,0,5,0)
        self.status=QLabel("Check a shortcut to enable practice. New shortcuts are enabled automatically.")
        self.status.setStyleSheet("font-size:9px;color:#7d8a94;"); footer.addWidget(self.status); footer.addStretch()
        footer.addWidget(QSizeGrip(self))
        footer_widget=QWidget(); footer_widget.setFixedHeight(27); footer_widget.setLayout(footer); root.addWidget(footer_widget)

    def toggle_finder(self,foreground,previous):
        if self._closing:
            return
        if self.finder.isVisible():
            self.finder.dismiss()
            return
        self.stop_capture()
        self.flush_autosave()
        self.finder.present(foreground,self.apps,self.shortcuts,previous)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"left"):
            self.left.setFixedWidth(round(self.width()*.209))
            self.right.setFixedWidth(round(self.width()*.207))
            self.resize_columns()
            self.mute.setText("Mute suggestions" if self.width()<1450 else "Mute (disable from suggestions)")
            self.mute.setToolTip("Mute: disable this shortcut from suggestions. Changes to existing shortcuts save automatically.")
    def clear_main_focus(self):
        self.stop_capture()
        focused=QApplication.focusWidget()
        if focused and (focused is self or self.isAncestorOf(focused)):
            focused.clearFocus()
        self.error.clear()

    def eventFilter(self, watched, event):
        if watched is getattr(self,"capture",None) and event.type()==QEvent.FocusOut and self.observer.recording:
            self.stop_capture()
            self.error.clear()
        if hasattr(self,"search") and hasattr(self,"app_list") and watched in (self.search, self.app_list) and event.type()==QEvent.KeyPress:
            visible=[self.app_list.item(i) for i in range(self.app_list.count()) if not self.app_list.item(i).isHidden()]
            key=event.key()
            backwards=(key==Qt.Key_Backtab or (key==Qt.Key_Tab and bool(event.modifiers() & Qt.ShiftModifier)))
            if key in (Qt.Key_Tab,Qt.Key_Backtab) and visible:
                current=self.app_list.currentItem()
                index=visible.index(current) if current in visible else -1
                if watched is self.search:
                    target=visible[-1] if backwards else visible[0]
                elif (backwards and index<=0) or (not backwards and index==len(visible)-1):
                    self.app_list.clearSelection()
                    self.search.setFocus(Qt.BacktabFocusReason if backwards else Qt.TabFocusReason)
                    return True
                else:
                    target=visible[index-1 if backwards else index+1]
                self.app_list.setCurrentItem(target)
                self.app_list.scrollToItem(target)
                self.app_list.setFocus(Qt.BacktabFocusReason if backwards else Qt.TabFocusReason)
                return True
            if watched is self.app_list and key in (Qt.Key_Return,Qt.Key_Enter) and self.app_list.currentItem():
                self.select_app(self.app_list.currentItem(),None)
                return True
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
        width=max(480,self.table.viewport().width())
        self.table.headerItem().setText(4,"Used" if width<760 else "Times Used")
        fixed=[78,0,0,0,0,44,44]
        remaining=width-166-2
        weights=[.302,.302,.216,.180]
        for col,weight in zip(range(1,5),weights):
            fixed[col]=int(remaining*weight)
        for col,size in enumerate(fixed):
            self.table.setColumnWidth(col,size)
        self.empty.setGeometry(15,100,width-30,80)

    def app_icon(self,app_id):
        if app_id not in self.icons:
            app=self.apps[app_id]
            self.icons[app_id]=icon("monitor",ORANGE,34) if app_id==SYSTEM else self.provider.icon(QFileInfo(app.executable or app.icon_path))
        return self.icons[app_id]

    def refresh_apps(self):
        self.app_list.blockSignals(True); self.app_combo.blockSignals(True)
        combo_id=self.app_combo.currentData() or self.selected_app
        self.app_list.clear(); self.app_combo.clear()
        counts={app_id:sum(s.app_id==app_id for s in self.shortcuts) for app_id in self.apps}
        for app in sorted(self.apps.values(),key=lambda a:(a.id!=SYSTEM,a.name.casefold())):
            item=QListWidgetItem(self.app_icon(app.id),app.name)
            item.setData(Qt.UserRole,app.id); item.setData(Qt.UserRole+1,counts[app.id])
            item.setToolTip(f"{app.name}\n{app.executable or 'Available in any application'}\n{counts[app.id]} shortcuts")
            self.app_list.addItem(item)
            if app.id==self.selected_app:
                self.app_list.setCurrentItem(item)
            if app.id in self.selected_apps:
                item.setSelected(True)
            self.app_combo.addItem(self.app_icon(app.id),app.name,app.id)
        self.app_combo.setCurrentIndex(max(0,self.app_combo.findData(combo_id)))
        self.app_heading.setText(f'Applications <span style="color:#aab5c4;font-weight:400;">({len(self.apps)})</span>')
        self.app_list.blockSignals(False); self.app_combo.blockSignals(False)
        self.filter_apps(self.search.text())

    def filter_apps(self,text):
        for i in range(self.app_list.count()):
            item=self.app_list.item(i); item.setHidden(text.casefold() not in item.text().casefold())

    def app_selection_changed(self):
        selected={item.data(Qt.UserRole) for item in self.app_list.selectedItems()}
        if not selected:
            return
        if SYSTEM in selected and len(selected)>1:
            selected.remove(SYSTEM)
            self.app_list.blockSignals(True)
            for i in range(self.app_list.count()):
                item=self.app_list.item(i)
                if item.data(Qt.UserRole)==SYSTEM:
                    item.setSelected(False)
            self.app_list.blockSignals(False)
        self.selected_apps=selected
        self.trainer.app_filter=None if SYSTEM in selected else set(selected)
        if self.trainer.pending and not self.training_app:
            self.dismiss_reminder()
        self.refresh_table()

    def select_app(self,current,previous):
        if current is None:
            return
        self.selected_app=current.data(Qt.UserRole)
        self.refresh_table()
        first=next((s for s in self.shortcuts if s.app_id==self.selected_app),None)
        if first:
            self.edit(first.id)
        else:
            self.add_shortcut()

    def refresh_table(self):
        self.table.clear(); self.rows={}
        # Like the reference, System Wide shows the grouped library. Other apps narrow it.
        visible=[s for s in self.shortcuts if SYSTEM in self.selected_apps or s.app_id in self.selected_apps]
        grouped={}
        for s in visible:
            grouped.setdefault(s.app_id,[]).append(s)
        for app_id,shortcuts in sorted(grouped.items(),key=lambda pair:(pair[0]!=SYSTEM,self.apps[pair[0]].name.casefold())):
            app=self.apps[app_id]
            group=QTreeWidgetItem(self.table)
            group.setFirstColumnSpanned(True); group.setFlags(Qt.ItemIsEnabled)
            group.setSizeHint(0,QSize(100,45))
            header=QFrame(); header.setObjectName("groupHeader"); header.setStyleSheet("QFrame#groupHeader {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #1b2125,stop:1 #12171b);border-top:1px solid #41494f;border-radius:7px;}")
            layout=QHBoxLayout(header); layout.setContentsMargins(12,0,10,0); layout.setSpacing(0)
            if SYSTEM in self.selected_apps or len(self.selected_apps)>1:
                arrow=icon_button("right" if app_id in self.collapsed else "down","Collapse or expand application",size=22)
                arrow.clicked.connect(lambda checked=False,a=app_id:self.toggle_group(a)); layout.addWidget(arrow)
            else:
                layout.addSpacing(36)
            layout.addSpacing(34)
            picture=QLabel(); picture.setPixmap(self.app_icon(app_id).pixmap(34,34)); picture.setFixedWidth(34); layout.addWidget(picture)
            layout.addSpacing(15)
            name=QLabel(f'{app.name} <span style="color:#aab5c4;font-weight:400;">({len(shortcuts)})</span>')
            name.setStyleSheet("font-size:17px;font-weight:600;"); layout.addWidget(name); layout.addStretch()
            self.table.setItemWidget(group,0,header)
            for s in shortcuts:
                row=QTreeWidgetItem(group); row.setData(0,Qt.UserRole,s.id); row.setSizeHint(0,QSize(100,38))
                row.setText(2,s.action); row.setToolTip(2,s.action)
                for column in range(7):
                    row.setSizeHint(column,QSize(1,38))
                row.setText(4,f"{s.uses:,}")
                row.setTextAlignment(4,Qt.AlignLeft|Qt.AlignVCenter)
                checkbox=QCheckBox(); checkbox.setChecked(s.enabled)
                checkbox.setToolTip("Enable practice for this shortcut")
                checkbox.setAccessibleName(f"Enable {s.action}")
                checkbox.toggled.connect(lambda checked,sid=s.id:self.toggle_enabled(sid,checked))
                box=QWidget(); boxlayout=QHBoxLayout(box); boxlayout.setContentsMargins(0,0,0,0); boxlayout.setAlignment(Qt.AlignCenter); boxlayout.addWidget(checkbox)
                self.table.setItemWidget(row,0,box)
                caps=KeyCaps(s.keys); caps.setAttribute(Qt.WA_TransparentForMouseEvents)
                self.table.setItemWidget(row,1,caps)
                row.setText(3,s.category)
                row.setToolTip(3,s.category)
                edit=icon_button("pencil",f"Edit {s.action}",size=22)
                edit.clicked.connect(lambda checked=False,sid=s.id:self.edit(sid)); self.table.setItemWidget(row,5,edit)
                delete=icon_button("trash",f"Delete {s.action}",size=23)
                delete.clicked.connect(lambda checked=False,sid=s.id:self.delete(sid)); self.table.setItemWidget(row,6,delete)
                row.setToolTip(1," + ".join(key_labels(s.keys)) + (" · Muted" if s.muted else ""))
                if s.muted:
                    row.setText(2,f"{s.action}  · muted")
                self.rows[s.id]=row
            group.setExpanded((SYSTEM not in self.selected_apps and len(self.selected_apps)==1) or app_id not in self.collapsed)
        self.empty.setVisible(not visible)
        self.resize_columns()
        if self.editing_id in self.rows:
            row=self.rows[self.editing_id]
            if row.parent() and row.parent().isExpanded():
                self.table.setCurrentItem(row)

    def toggle_group(self,app_id):
        if app_id in self.collapsed:
            self.collapsed.remove(app_id)
        else:
            self.collapsed.add(app_id)
        self.refresh_table()

    def table_clicked(self,item,column):
        sid=item.data(0,Qt.UserRole)
        if sid:
            self.edit(sid)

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
        self.frequency.setValue(shortcut.frequency*100); self.mute.setChecked(shortcut.muted)
        self.loading_editor=False
        self.error.clear()
        if shortcut_id in self.rows:
            self.table.setCurrentItem(self.rows[shortcut_id])

    def add_shortcut(self):
        self.flush_autosave()
        self.loading_editor=True
        self.stop_capture()
        self.editing_id=None; self.editing_enabled=True
        self.editor_heading.setText("Add Shortcut"); self.shortcut_mode.setCurrentIndex(0); self.sequence_input.clear(); self.capture.set_keys(())
        self.action.clear(); self.app_combo.setCurrentIndex(self.app_combo.findData(self.selected_app))
        self.update_categories(); self.category.setCurrentText("Edit"); self.frequency.setValue(75); self.mute.setChecked(False)
        self.table.clearSelection(); self.error.clear()
        self.save_button.show(); self.cancel_button.show()
        self.loading_editor=False
        self.shortcut_mode.setFocus(Qt.OtherFocusReason)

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
            muted=self.mute.isChecked(),enabled=self.editing_enabled)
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
        if self.selected_app!=SYSTEM and self.selected_app!=updated.app_id:
            self.selected_app=updated.app_id
        self.refresh_apps(); self.refresh_table()
        self.error.clear(); self.status.setText(f"Saved {updated.action}" + (" · muted" if updated.muted else ""))

    def save(self):
        self.stop_capture()
        previous=next((s for s in self.shortcuts if s.id==self.editing_id),None)
        keys=self.editor_keys()
        if not keys:
            return
        shortcut=Shortcut(self.editing_id or uuid.uuid4().hex,self.app_combo.currentData(),keys,
            self.action.text().strip(),self.category.currentText().strip(),self.frequency.value()/100,
            self.mute.isChecked(),self.editing_enabled,previous.uses if previous else 0)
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
        if self.selected_app!=SYSTEM and self.selected_app!=shortcut.app_id:
            self.selected_app=shortcut.app_id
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
            first=next((s for s in self.shortcuts if self.selected_app==SYSTEM or s.app_id==self.selected_app),None)
            self.edit(first.id) if first else self.add_shortcut()
        else:
            self.add_shortcut()

    def delete(self,shortcut_id):
        self.autosave_timer.stop()
        self.store.delete(shortcut_id)
        if self.trainer.pending and self.trainer.pending.shortcut.id==shortcut_id:
            self.dismiss_reminder()
        self.reload()
        if self.editing_id==shortcut_id:
            self.add_shortcut()
        self.status.setText("Shortcut deleted")

    def toggle_enabled(self,shortcut_id,enabled):
        shortcut=next(s for s in self.shortcuts if s.id==shortcut_id)
        self.store.save(replace(shortcut,enabled=enabled))
        self.shortcuts=self.store.shortcuts(); self.observer.configure(self.shortcuts)
        if shortcut_id==self.editing_id:
            self.editing_enabled=enabled
        if not enabled and self.trainer.pending and self.trainer.pending.shortcut.id==shortcut_id:
            self.dismiss_reminder()
        self.status.setText(f"{shortcut.action} · practice {'enabled' if enabled else 'disabled'}")

    def reload(self):
        self.shortcuts=self.store.shortcuts()
        self.observer.configure(self.shortcuts)
        self.refresh_apps(); self.refresh_table()

    def on_discovered(self,apps):
        remapped=self.store.merge_discovered_apps(apps)
        self.selected_app=remapped.get(self.selected_app,self.selected_app)
        self.selected_apps={remapped.get(x,x) for x in self.selected_apps}
        if self.training_app:
            self.training_app=remapped.get(self.training_app,self.training_app)
        self.practice_settings=self.store.get_settings()
        self.trainer.settings=self.practice_settings.copy()
        self.trainer.app_filter=None if SYSTEM in self.selected_apps else set(self.selected_apps)
        self.apps={a.id:a for a in self.store.applications()}
        self.shortcuts=self.store.shortcuts(); self.observer.configure(self.shortcuts)
        self.icons.clear(); self.refresh_table()
        self.refresh_apps()
        self.status.setText(f"{len(self.apps)-1} applications found · Check a row to enable practice")

    def browse_app(self):
        path,_=QFileDialog.getOpenFileName(self,"Choose an application","","Windows applications (*.exe)")
        if path:
            app=app_from_path(path)
            self.store.upsert_apps([app]); self.apps[app.id]=app; self.selected_app=app.id; self.selected_apps={app.id}; self.trainer.app_filter={app.id}
            self.refresh_apps(); self.refresh_table(); self.add_shortcut()

    def app_context_menu(self,point):
        menu=QMenu(self)
        menu.addAction("Browse for application…",self.browse_app)
        menu.addAction("Refresh installed applications",lambda:threading.Thread(
            target=lambda:self.bridge.apps_found.emit(discover_applications()),daemon=True).start())
        menu.exec(self.app_list.mapToGlobal(point))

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
        destination.setCurrentIndex(max(0,destination.findData(self.selected_app)))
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
            for row in preview(rows,app_id,self.shortcuts,self.store.categories(app_id)):
                kind=""
                if row.shortcut:
                    ready.append(row.shortcut)
                    kind=TYPES[mode_for(row.shortcut.keys)]
                elif row.status=="Duplicate":
                    duplicates+=1
                item=QTreeWidgetItem(table,[str(row.line),row.text,kind,row.action,row.category,row.status])
                for col in range(1,6):
                    item.setToolTip(col,item.text(col).replace("<","&lt;"))
            invalid=len(rows)-len(ready)-duplicates
            summary.setText(f"{len(ready)} ready · {duplicates} duplicates · {invalid} invalid")
            confirm.setEnabled(bool(ready))

        destination.currentIndexChanged.connect(refresh)
        refresh()
        result=dialog.exec()
        dialog.deleteLater()
        if not result or not ready:
            return
        try:
            self.store.save_many(ready)
        except (sqlite3.Error, ValueError) as error:
            QMessageBox.warning(self,"Import failed",f"No shortcuts imported. {error}")
            return
        app_id=ready[0].app_id
        if self.selected_apps != {SYSTEM} and app_id not in self.selected_apps:
            self.selected_app=app_id
            self.selected_apps={app_id}
            self.trainer.app_filter=None if app_id==SYSTEM else {app_id}
            self.search.clear()
        elif app_id in self.selected_apps:
            self.selected_app=app_id
        self.collapsed.discard(app_id)
        self.reload()
        self.edit(ready[0].id)
        self.status.setText(summary.text().replace(" ready"," imported"))

    def show_help(self):
        dialog=QDialog(self); dialog.setWindowTitle("ShortcutMaster Help"); dialog.resize(720,760)
        layout=QVBoxLayout(dialog)
        content=QTextBrowser(); content.setOpenExternalLinks(False)
        content.setStyleSheet("QTextBrowser { background:#11171b; border:1px solid #41494e; border-radius:8px; padding:12px; }")
        content.setMarkdown("""# ShortcutMaster

Practice shortcuts for the applications you use.

## Add and edit shortcuts

Select an application on the left, then choose **Add Shortcut**. Select **Key combination** to record keys pressed together, or **Typed sequence** for characters entered one after another. Enter an action, choose a category, and save. Use **+** beside Category to create an application-specific category. Existing shortcuts save edits automatically. The row checkbox enables practice; the trash icon deletes the shortcut.

Choose **Individual key** for a single character or named key. Case matters. Tap and release a modifier by itself to record it.

## Import Markdown

Choose **Import**, open a UTF-8 Markdown file, select the destination app and review the preview. Only ready rows are added. Existing entries are preserved.

| Shortcut | Action | Category |
| --- | --- | --- |
| Ctrl+C | Copy | Editing |
| x | Close tab | Navigation |
| g$ | Last tab | Navigation |

All tables with these headers are included. Use + between combination keys. Named keys like F5 and single characters are individual keys. Adjacent characters like tY are typed sequences.

## Automatic practice

Open **Settings** to set the probability per interval, interval length, applications, response time, and whether shortcuts are shown, hidden, or revealed on request. A revealed answer cannot earn a point. A correct response within the time limit adds one to **Times Used**. Frequency weights the selection of eligible shortcuts; muted and disabled shortcuts are excluded.

## Training

Choose **Train**, select a random application or choose one, and check the categories you want. Optionally enable **Hard mode** and set the time per shortcut. Switch to the chosen application to begin. **Training performs real actions in the active app**, including closing tabs or files. Automatic practice blocks the prompted shortcut. Each correct training response advances the session without changing **Times Used**. The final score appears when time runs out.

## Keyboard shortcuts

**Ctrl+Alt+Shift+S** opens the shortcut finder from any app while ShortcutMaster is running. Type any part of the action, use the arrow keys to browse, and press **Esc** to return. Results include the active app and System Wide shortcuts, even if muted or disabled for practice.

These apply while the main ShortcutMaster window is active:

- **Ctrl+A** — Add Shortcut
- **Ctrl+T** — Train
- **Ctrl+S** — Settings
- **Ctrl+F** — Focus application search
- **Enter** on the focused Save button — save a new shortcut

## Keep practicing

Minimize ShortcutMaster to keep automatic practice running. Use the system tray menu to pause reminders or quit. Closing the window exits the application.
""")
        layout.addWidget(content)
        buttons=QDialogButtonBox(QDialogButtonBox.Close); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        dialog.exec()

    def practice_dialog(self):
        dialog=QDialog(self); dialog.setWindowTitle("Practice settings"); dialog.setMinimumWidth(560)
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
        layout.addWidget(QLabel("Applications"))
        mode=QComboBox(); mode.addItems(["All applications", "Choose applications"]); layout.addWidget(mode)
        app_list=QListWidget(); app_list.setMinimumHeight(180)
        app_list.setStyleSheet("QListWidget {border:1px solid #697078; border-radius:8px; background:#15191c;} QListWidget::item {padding:6px;}")
        layout.addWidget(app_list,1)
        selected=self.practice_settings.get("apps")
        for app in sorted((a for a in self.apps.values() if a.id != SYSTEM),key=lambda a:a.name.casefold()):
            item=QListWidgetItem(self.app_icon(app.id),app.name); item.setData(Qt.UserRole,app.id)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if selected is None or app.id in selected else Qt.Unchecked)
            app_list.addItem(item)
        mode.setCurrentIndex(0 if selected is None else 1); app_list.setVisible(selected is not None)
        def update_app_selection(index):
            app_list.setVisible(index==1)
            if index==1:
                dialog.resize(dialog.width(),min(900,screen.height()-40))
            else:
                dialog.adjustSize()
        mode.currentIndexChanged.connect(update_app_selection)
        layout.addWidget(QLabel("Time to respond (seconds)"))
        seconds=QDoubleSpinBox(); seconds.setDecimals(0); seconds.setRange(1,3600)
        seconds.setValue(self.practice_settings["seconds"]); layout.addWidget(seconds)
        layout.addWidget(QLabel("Shortcut display"))
        visibility=QComboBox()
        for label,value in (("Show shortcut","show"),("Hide shortcut","hide"),("Reveal button · no point if revealed","reveal")):
            visibility.addItem(label,value)
        visibility.setCurrentIndex(max(0,visibility.findData(self.practice_settings["visibility"]))); layout.addWidget(visibility)
        note=QLabel("System Wide shortcuts apply within the selected applications. Shortcut frequency weights which eligible shortcut is chosen.")
        note.setWordWrap(True); note.setStyleSheet("font-size:10px;color:#aab5c4;"); layout.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        if selected is None:
            dialog.adjustSize()
        else:
            dialog.resize(dialog.width(),min(900,screen.height()-40))
        if dialog.exec()!=QDialog.Accepted: return
        apps=None if mode.currentIndex()==0 else [app_list.item(i).data(Qt.UserRole) for i in range(app_list.count()) if app_list.item(i).checkState()==Qt.Checked]
        self.practice_settings={"chance":chance.value(),"interval":interval.value(),"apps":apps,
                                "seconds":int(seconds.value()),"visibility":visibility.currentData()}
        self.store.save_settings(self.practice_settings)
        if not self.training_app:
            self.trainer.cancel(); self.reminder.hide(); self.observer.sequence_listening=False
        self.trainer.configure(self.practice_settings)
        self.status.setText("Automatic practice settings saved")

    def training_candidates(self, app_id, category=None):
        return [s for s in self.shortcuts if (app_id == SYSTEM or s.app_id == app_id) and s.enabled and not s.muted
                and (category is None or s.category.casefold() in category)]

    def choose_training(self):
        if self.training_app:
            self.finish_training("Training stopped")
            return
        eligible = [app for app in self.apps.values() if self.training_candidates(app.id)]
        if not eligible:
            QMessageBox.information(self,"Train", "Enable at least one unmuted shortcut to start training.")
            return
        dialog=QDialog(self); dialog.setWindowTitle("Train"); dialog.setMinimumWidth(420)
        layout=QVBoxLayout(dialog)
        title=QLabel("Choose how to train"); title.setObjectName("heading"); layout.addWidget(title)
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
        for app in sorted(eligible,key=lambda a:a.name.casefold()):
            applications.addItem(self.app_icon(app.id),app.name,app.id)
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
            if random_button.isChecked():
                available=[s for app in eligible for s in self.training_candidates(app.id)]
            else:
                available=self.training_candidates(applications.currentData())
            names={}
            for shortcut in available:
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
        def mode_changed(checked):
            applications.setVisible(choose_button.isChecked())
            refresh_categories()
            dialog.adjustSize()
        choose_button.toggled.connect(mode_changed)
        refresh_categories()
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
        matching_apps=[app for app in eligible if self.training_candidates(app.id,category)]
        if not matching_apps:
            QMessageBox.information(self,"Train", "Select at least one category with enabled, unmuted shortcuts.")
            return
        app_id = random.choice(matching_apps).id if random_button.isChecked() else applications.currentData()
        self.trainer.cancel(); self.reminder.hide(); self.stop_capture()
        # Drop automatic practice prompts, including their post-prompt grace periods.
        self.observer.interception.clear()
        self.observer.sequence_listening=False
        self.trainer.paused=False
        self.pause_action.blockSignals(True); self.pause_action.setChecked(False); self.pause_action.blockSignals(False)
        self.training_app=app_id; self.training_score=0; self.training_last=None
        self.training_category=category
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
        candidates=self.training_candidates(self.training_app,self.training_category)
        if not candidates:
            self.finish_training("No enabled, unmuted shortcuts remain in the selected categories")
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
        others=[s for s in candidates if s.id != self.training_last]
        shortcut=random.choice(others or candidates)
        now=time.monotonic()
        prompt=Prompt(shortcut,foreground.executable,now,now+self.training_seconds)
        self.trainer.pending=prompt; self.trainer.sequence_buffer=""
        self.observer.skip_prompt=prompt
        self.reminder.skip_button.setText("Skip" if shortcut.keys==(27,) else "Skip · Esc")
        self.reminder.skip_button.show()
        self.observer.sequence_listening=bool(shortcut.keys and shortcut.keys[0]==-1)
        self.reminder.present(prompt,target.name,hard_mode=self.training_hard)
        self.reminder.heading.setText(f"Training{' · Hard mode' if self.training_hard else ''} · {self.training_score} successful")

    def tick(self):
        self.observer.sequence_listening = bool(self.trainer.pending and self.trainer.pending.shortcut.keys[0] == -1)
        foreground=self.observer.foreground()
        if self.observer.recording and (not foreground or foreground.pid!=os.getpid()):
            self.stop_capture(); self.error.setText("Recording stopped after switching applications.")
        if self.training_app:
            self.training_tick(foreground)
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
        self.pause_action=QAction("Pause reminders",self); self.pause_action.setCheckable(True)
        self.pause_action.toggled.connect(self.pause); menu.addAction(self.pause_action)
        menu.addAction("Hide to tray",self.hide)
        menu.addSeparator(); menu.addAction("Quit",self.close)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason:self.restore() if reason==QSystemTrayIcon.DoubleClick else None)
        self.tray.show()
    def restore(self):
        self.showNormal(); self.raise_(); self.activateWindow()
    def pause(self,paused):
        self.dismiss_reminder(); self.trainer.paused=paused
        self.status.setText("Reminders paused" if paused else "Reminders resumed")
    def closeEvent(self,event):
        if not self._closing:
            self.finder.close()
            self.flush_autosave()
            self._closing=True
            self.timer.stop(); self.observer.stop(); self.reminder.close(); self.tray.hide(); self.store.close()
        event.accept()




