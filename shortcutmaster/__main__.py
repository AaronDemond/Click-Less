import argparse
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QTimer, Qt, QRectF
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QApplication, QMessageBox, QProxyStyle, QStyle, QPushButton
from .storage import Store, data_directory
from .search import worker, load_model
from .ui import MainWindow
from .theme import color


class ButtonFocusStyle(QProxyStyle):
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
            painter.drawRoundedRect(QRectF(widget.rect()).adjusted(4,4,-4,-4), 6, 6)
            painter.restore()


def main():
    parser=argparse.ArgumentParser(description="ShortcutMaster desktop shortcut trainer")
    parser.add_argument("--data-dir",type=Path,help="Use a separate local data directory")
    parser.add_argument("--screenshot",type=Path,help="Save a UI preview and exit (no monitoring)")
    args=parser.parse_args()
    if args.data_dir:
        os.environ['SHORTCUTMASTER_DATA_DIR']=str(args.data_dir)
    app=QApplication(sys.argv)
    app.setApplicationName("ShortcutMaster")
    app.setOrganizationName("ShortcutMaster")
    app.setStyle(ButtonFocusStyle("Fusion"))
    directory=data_directory(); directory.mkdir(parents=True,exist_ok=True)
    lock=QLockFile(str(directory/"app.lock")); lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None,"ShortcutMaster","ShortcutMaster is already running. Open it from the system tray.")
        return 0
    try:
        window=MainWindow(monitor=not args.screenshot,discover=not args.screenshot)
    except Exception as error:
        QMessageBox.critical(None,"ShortcutMaster",f"Could not start ShortcutMaster:\n{error}")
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
