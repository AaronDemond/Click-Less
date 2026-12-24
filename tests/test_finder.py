import os
import unittest
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shortcutmaster.finder import ShortcutFinder
from shortcutmaster.storage import Application, Shortcut, SYSTEM
from shortcutmaster.trainer import Foreground
from shortcutmaster.ui import MainWindow


class FinderTests(unittest.TestCase):
    def test_repeated_hotkey_refocuses_without_losing_query(self):
        app = QApplication.instance() or QApplication([])
        popup = ShortcutFinder()
        self.addCleanup(popup.close)
        popup.present(None, {}, [])
        app.processEvents()
        popup.search.setText("tab")
        popup.search.clearFocus()
        self.assertFalse(popup.search.hasFocus())
        MainWindow.toggle_finder(SimpleNamespace(_closing=False, finder=popup), None, None)
        app.processEvents()
        self.assertTrue(popup.search.hasFocus())
        self.assertEqual(popup.search.text(), "tab")
        popup.dismiss()
        self.assertFalse(popup.focus_retry.isActive())

    def test_semantic_update_and_scope_change(self):
        app = QApplication.instance() or QApplication([])
        popup = ShortcutFinder()
        self.addCleanup(popup.close)
        rows = [Shortcut("1", SYSTEM, (17, 87), "Close tab"),
                Shortcut("2", SYSTEM, (17, 82), "Restore closed tab"),
                Shortcut("3", "other", (17, 65), "Get my tab back")]
        popup.present(None, {}, rows)
        popup.search.setText("get my tab back")
        self.assertFalse(popup.matches)
        popup.delay.stop()
        popup.start_search()
        popup.pending.result(timeout=15)
        popup.finish_search()
        self.assertEqual([r.text(0) for r in popup.matches], ["Restore closed tab", "Close tab"])
        self.assertEqual(popup.results.topLevelItem(0), popup.matches[0])
        popup.search.setText("tab")
        QTest.keyClick(popup.search, Qt.Key_Down)
        selected = popup.results.currentItem()
        popup.show_matches([1, 0])
        self.assertEqual(popup.results.currentItem(), selected)
        popup.delay.stop()
        popup.start_search()
        cancelled = popup.cancelled
        popup.present(None, {}, rows[:1])
        self.assertTrue(cancelled.is_set())
        self.assertIsNone(popup.pending)
        self.assertEqual([r.text(0) for r in popup.matches], ["Close tab"])

    def test_long_results_wrap_in_both_columns(self):
        app = QApplication.instance() or QApplication([])
        popup = ShortcutFinder()
        self.addCleanup(popup.close)
        rows = [Shortcut("1", SYSTEM, (17, 87), "Capture the active external app window " * 5),
                Shortcut("2", SYSTEM, (17, 82), "Refresh"),
                Shortcut("3", SYSTEM, (-1, *map(ord, "abcdefghij" * 10)), "Sequence")]
        popup.present(None, {}, rows)
        app.processEvents()
        tree = popup.results
        action, short, sequence = popup.matches
        baseline = tree.visualItemRect(short).height()
        self.assertGreater(tree.visualItemRect(action).height(), baseline)
        self.assertGreater(tree.visualItemRect(sequence).height(), baseline)
        self.assertLessEqual(tree.columnWidth(1), tree.viewport().width() // 2)
        popup.search.setText("active")
        app.processEvents()
        self.assertGreater(tree.visualItemRect(action).height(), baseline)
        self.assertLess(tree.columnWidth(1), tree.viewport().width() * 2 // 5)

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
