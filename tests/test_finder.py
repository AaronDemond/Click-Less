import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shortcutmaster.finder import ShortcutFinder
from shortcutmaster.storage import Application, Shortcut, SYSTEM
from shortcutmaster.trainer import Foreground


class FinderTests(unittest.TestCase):
    def test_keyboard_lookup(self):
        app=QApplication.instance() or QApplication([])
        popup=ShortcutFinder()
        self.addCleanup(popup.close)
        apps={"a":Application("a","Editor","editor.exe",aliases=("alias.exe",)),
              "b":Application("b","Browser","browser.exe")}
        rows=[Shortcut("1","a",(-1,116,89),"Close tab",muted=True),
              Shortcut("2",SYSTEM,(17,87),"Close window",enabled=False),
              Shortcut("3","b",(116,),"Close browser")]
        popup.present(Foreground("alias.exe",999),apps,rows)
        app.processEvents()
        self.assertTrue(popup.search.hasFocus())
        QTest.keyClicks(popup.search,"LOS")
        self.assertEqual([r.text(1) for r in popup.matches],["tY","Ctrl + W"])
        QTest.keyClick(popup.search,Qt.Key_Down)
        self.assertEqual(popup.results.currentItem().text(0),"Close window")
        QTest.keyClicks(popup.search,"e tab")
        self.assertEqual(len(popup.matches),1)
        popup.search.setText("Ctrl")
        self.assertEqual(popup.matches,[])
        QTest.keyClick(popup.search,Qt.Key_Escape)
        self.assertFalse(popup.isVisible())
        popup.present(None,apps,rows)
        self.assertEqual([r.text(0) for r in popup.matches],["Close window"])
