import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QInputDialog, QMessageBox, QPushButton
from shortcutmaster.storage import Shortcut, Store, SYSTEM
from shortcutmaster.ui import MainWindow


class BulkTests(unittest.TestCase):
    def test_undo_dialog(self):
        app=QApplication.instance() or QApplication([])
        store=Store(":memory:")
        original=store.shortcuts()
        store.import_shortcuts([Shortcut("x",SYSTEM,(112,),"Test","Temporary")],"sample.md")
        window=MainWindow(store,monitor=False,discover=False)
        self.addCleanup(window.close)
        window.show()
        app.processEvents()
        window.edit("x")
        with patch.object(QInputDialog,"getItem",side_effect=lambda *args:(args[3][0],True)), \
             patch.object(QMessageBox,"question",side_effect=[QMessageBox.No,QMessageBox.Yes]):
            window.undo_button.click()
            self.assertIn("x",window.rows)
            window.undo_button.click()
        self.assertEqual(store.shortcuts(),original)
        self.assertNotIn("x",window.rows)
        self.assertIsNone(window.editing_id)
        self.assertTrue(window.undo_button.isHidden())

    def test_selection(self):
        app=QApplication.instance() or QApplication([])
        store=Store(":memory:")
        window=MainWindow(store,monitor=False,discover=False)
        self.addCleanup(window.close)
        window.show()
        app.processEvents()
        table=window.table
        window.toggle_group(SYSTEM)
        app.processEvents()
        ids=list(window.rows)
        def click(index,modifier=Qt.NoModifier):
            point=table.visualItemRect(window.rows[ids[index]]).center()
            QTest.mouseClick(table.viewport(),Qt.LeftButton,modifier,point)
            app.processEvents()
        click(0)
        click(2,Qt.ControlModifier)
        self.assertEqual(window.selected_ids(),{ids[0],ids[2]})
        self.assertTrue(window.bulk_bar.isVisible())
        buttons={b.text():b for b in window.bulk_bar.findChildren(QPushButton)}
        buttons["Check"].click()
        self.assertEqual({s.id for s in store.shortcuts() if s.enabled},{ids[0],ids[2]})
        table.itemWidget(window.rows[ids[2]],0).findChild(QCheckBox).click()
        self.assertFalse(any(s.enabled for s in store.shortcuts()))
        click(1)
        click(3,Qt.ShiftModifier)
        self.assertEqual(window.selected_ids(),set(ids[1:4]))
        with patch.object(QMessageBox,"question",return_value=QMessageBox.No):
            buttons["Delete"].click()
        self.assertEqual(len(store.shortcuts()),5)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            buttons["Delete"].click()
        self.assertEqual([s.id for s in store.shortcuts()],[ids[0],ids[4]])
        self.assertFalse(window.bulk_bar.isVisible())
        self.assertTrue(window.right.isEnabled())

    def test_undo_after_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"test.sqlite3"
            store=Store(path)
            original=store.shortcuts()
            store.add_category(SYSTEM,"Existing")
            first=store.import_shortcuts([Shortcut("a",SYSTEM,(112,),"First","Shared"),
                Shortcut("b",SYSTEM,(113,),"Second","Existing"),
                Shortcut("c",SYSTEM,(114,),"Third","Temporary")],"one.md")
            second=store.import_shortcuts([Shortcut("d",SYSTEM,(115,),"Fourth","Shared")],"two.md")
            store.delete("c")
            manual=Shortcut("manual",SYSTEM,(114,),"Manual","General")
            store.save(manual)
            store.close()
            store=Store(path)
            try:
                self.assertEqual([x["remaining"] for x in store.import_history()],[1,2])
                self.assertEqual(store.undo_import(first),2)
                self.assertIn("Shared",store.categories(SYSTEM))
                self.assertNotIn("Temporary",store.categories(SYSTEM))
                self.assertEqual(store.undo_import(second),1)
                self.assertNotIn("Shared",store.categories(SYSTEM))
                self.assertIn("Existing",store.categories(SYSTEM))
                self.assertEqual(store.shortcuts(),original+[manual])
            finally:
                store.close()
