import argparse
import ctypes
import os
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QLockFile, QTimer, Qt, QRectF
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSlider,
                               QApplication, QComboBox, QHeaderView, QMenu, QMessageBox,
                               QProxyStyle, QPushButton, QStyle, QTabBar, QWidget)
from .storage import Store, data_directory
from .search import worker, load_model
from .ui import MainWindow, ShortcutTable
from .theme import color


def square_window_frame(window):
    # Windows 11 rounds the native frame independently of the Qt stylesheet.
    if window is None or not window.isTopLevel():
        return
    DWMWA_WINDOW_CORNER_PREFERENCE = 33
    DWMWCP_DONOTROUND = ctypes.c_int(1)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        ctypes.c_void_p(window.winId()), DWMWA_WINDOW_CORNER_PREFERENCE,
        ctypes.byref(DWMWCP_DONOTROUND), ctypes.sizeof(DWMWCP_DONOTROUND))


class ButtonFocusStyle(QProxyStyle):
    """Shared cursor and focus feedback, including dynamically created controls."""

    controls = (QAbstractButton, QComboBox, QAbstractSlider)

    def polish(self, target):
        super().polish(target)
        # Qt checks the containing window when deciding whether to show a tooltip.
        if isinstance(target, QWidget) and target.isWindow():
            target.setAttribute(Qt.WA_AlwaysShowToolTips)
        if isinstance(target, self.controls):
            self.set_click_cursor(target, target.isEnabled())
            target.installEventFilter(self)
        elif isinstance(target, (QMenu, QTabBar)):
            target.setMouseTracking(True)
            target.installEventFilter(self)
        elif isinstance(target, QAbstractItemView) and not isinstance(target, (QHeaderView, ShortcutTable)):
            # Item views receive pointer events on the viewport, not the outer frame.
            viewport = target.viewport()
            viewport.setMouseTracking(True)
            viewport.installEventFilter(self)

    @staticmethod
    def set_click_cursor(widget, clickable):
        shape = Qt.PointingHandCursor if clickable else Qt.ArrowCursor
        if not widget.testAttribute(Qt.WA_SetCursor) or widget.cursor().shape() != shape:
            widget.setCursor(shape)

    def eventFilter(self, watched, event):
        kind = event.type()
        if isinstance(watched, self.controls):
            if kind in (QEvent.EnabledChange, QEvent.Enter):
                self.set_click_cursor(watched, watched.isEnabled())
        elif kind in (QEvent.Enter, QEvent.MouseMove):
            pos = event.position().toPoint()
            if isinstance(watched, QMenu):
                action = watched.actionAt(pos)
                clickable = action is not None and action.isEnabled() and not action.isSeparator()
            elif isinstance(watched, QTabBar):
                tab = watched.tabAt(pos)
                clickable = tab >= 0 and watched.isTabEnabled(tab)
            else:
                view = watched.parentWidget()
                if not isinstance(view, QAbstractItemView):
                    return super().eventFilter(watched, event)
                index = view.indexAt(pos)
                flags = index.flags()
                clickable = (index.isValid() and bool(flags & Qt.ItemIsEnabled)
                             and bool(flags & (Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)))
            self.set_click_cursor(watched, watched.isEnabled() and clickable)
        elif kind == QEvent.Leave:
            watched.unsetCursor()
        return super().eventFilter(watched, event)

    def drawPrimitive(self, element, option, painter, widget=None):
        if element == QStyle.PE_FrameFocusRect and isinstance(widget, QPushButton):
            return
        super().drawPrimitive(element, option, painter, widget)

    def drawControl(self, element, option, painter, widget=None):
        super().drawControl(element, option, painter, widget)
        if (element == QStyle.CE_PushButton and isinstance(widget, QPushButton)
                and widget.objectName() in ("editorSave", "editorCancel")
                and widget.hasFocus()):
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(color("on_primary" if widget.objectName() == "editorSave" else "text"), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(QRectF(widget.rect()).adjusted(4,4,-4,-4))
            painter.restore()


def main():
    parser=argparse.ArgumentParser(description="Click Less desktop shortcut trainer")
    parser.add_argument("--data-dir",type=Path,help="Use a separate local data directory")
    parser.add_argument("--screenshot",type=Path,help="Save a UI preview and exit (no monitoring)")
    args=parser.parse_args()
    if args.data_dir:
        os.environ['CLICKLESS_DATA_DIR']=str(args.data_dir)
    app=QApplication(sys.argv)
    app.setApplicationName("Click Less")
    app.setOrganizationName("Click Less")
    app.setStyle(ButtonFocusStyle("Fusion"))
    if app.platformName() == "windows" and sys.getwindowsversion().build >= 22000:
        app.focusWindowChanged.connect(square_window_frame)
    directory=data_directory(); directory.mkdir(parents=True,exist_ok=True)
    lock=QLockFile(str(directory/"app.lock")); lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None,"Click Less","Click Less is already running. Open it from the system tray.")
        return 0
    try:
        window=MainWindow(monitor=not args.screenshot,discover=not args.screenshot)
    except Exception as error:
        QMessageBox.critical(None,"Click Less",f"Could not start Click Less:\n{error}")
        raise
    window.show()
    QTimer.singleShot(0, lambda: worker.submit(load_model))
    if args.screenshot:
        def capture():
            args.screenshot.parent.mkdir(parents=True,exist_ok=True)
            window.grab().save(str(args.screenshot))
            window.close(); app.quit()
        QTimer.singleShot(600,capture)
    result=app.exec()
    lock.unlock()
    return result

if __name__=="__main__":
    raise SystemExit(main())
