import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import unittest
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton
from shortcutmaster.storage import Store, Application, SYSTEM
from shortcutmaster.trainer import Foreground, Trainer
from shortcutmaster.ui import MainWindow, Reminder
from shortcutmaster.widgets import STYLE

class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion'); cls.app.setStyleSheet(STYLE)
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/'state.sqlite3')
        self.store.upsert_apps([Application('editor','Test Editor',r'C:\Test\editor.exe')])
        self.window=MainWindow(self.store,monitor=False,discover=False)
        self.window.show(); self.app.processEvents(); self.app.processEvents()
    def tearDown(self):
        self.window.close(); self.app.processEvents(); self.temp.cleanup()
    def select_editor(self):
        for i in range(self.window.app_list.count()):
            item=self.window.app_list.item(i)
            if item.data(Qt.UserRole)=='editor': self.window.app_list.setCurrentItem(item)
    def create_shortcut(self):
        self.select_editor()
        QTest.mouseClick(self.window.add_button,Qt.LeftButton)
        QTest.mouseClick(self.window.capture,Qt.LeftButton)
        self.window.on_chord((17,83),Foreground('ShortcutMaster.exe',os.getpid()),0)
        QTest.keyClicks(self.window.action,'Save document')
        self.window.frequency.setValue(40)
        QTest.mouseClick(self.window.save_button,Qt.LeftButton)
        return next(s for s in self.store.shortcuts() if s.app_id=='editor')
    def test_add_record_edit_mute_delete_from_ui(self):
        saved=self.create_shortcut()
        self.assertEqual((saved.keys,saved.action,saved.frequency,saved.enabled),((17,83),'Save document',.4,True))
        row=self.window.rows[saved.id]
        QTest.mouseClick(self.window.table.itemWidget(row,5),Qt.LeftButton)
        self.window.action.setText('Save file')
        self.window.mute.setChecked(True); self.window.frequency.setValue(90)
        QTest.mouseClick(self.window.save_button,Qt.LeftButton)
        edited=next(s for s in self.store.shortcuts() if s.id==saved.id)
        self.assertEqual((edited.action,edited.muted,edited.frequency),('Save file',True,.9))
        row=self.window.rows[saved.id]
        QTest.mouseClick(self.window.table.itemWidget(row,6),Qt.LeftButton)
        self.assertFalse(any(s.id==saved.id for s in self.store.shortcuts()))
        self.assertIsNone(self.window.editing_id)
    def test_cancel_restores_saved_values(self):
        sid=self.window.editing_id
        self.window.action.setText('Unsaved edit'); self.window.frequency.setValue(1)
        QTest.mouseClick(self.window.cancel_button,Qt.LeftButton)
        original=next(s for s in self.store.shortcuts() if s.id==sid)
        self.assertEqual(self.window.action.text(),original.action)
        self.assertEqual(self.window.frequency.value(),original.frequency*100)
    def test_search_filters_list(self):
        self.window.search.setText('test editor')
        visible=[self.window.app_list.item(i).text() for i in range(self.window.app_list.count()) if not self.window.app_list.item(i).isHidden()]
        self.assertEqual(visible,['Test Editor'])
    def test_enable_checkbox_persists(self):
        sid=self.window.editing_id; row=self.window.rows[sid]
        checkbox=self.window.table.itemWidget(row,0).findChild(QCheckBox)
        QTest.mouseClick(checkbox,Qt.LeftButton)
        self.assertTrue(next(s for s in self.store.shortcuts() if s.id==sid).enabled)
    def test_duplicate_validation_preserves_data(self):
        self.window.add_shortcut(); self.window.capture.set_keys((17,67)); self.window.action.setText('Duplicate')
        self.window.save()
        self.assertIn('already has',self.window.error.text())
        self.assertEqual(len(self.store.shortcuts()),5)
    def test_usage_is_saved_and_refreshed(self):
        saved=self.create_shortcut()
        now=[0.0]
        class Always:
            def choices(self,values,weights,k): return values[:k]
            def random(self): return 0
        self.window.trainer=Trainer(clock=lambda:now[0],rng=Always(),own_pid=os.getpid())
        fg=Foreground(r'C:\Test\editor.exe',123)
        self.window.trainer.tick(fg,[saved],self.window.apps); now[0]=15
        self.assertIsNotNone(self.window.trainer.tick(fg,[saved],self.window.apps))
        self.window.on_chord(saved.keys,fg,16)
        self.assertEqual(next(s for s in self.store.shortcuts() if s.id==saved.id).uses,1)
        self.assertEqual(self.window.rows[saved.id].text(4),'1')
    def test_popup_cannot_accept_keyboard_focus(self):
        self.assertTrue(self.window.reminder.windowFlags() & Qt.WindowDoesNotAcceptFocus)
        self.assertTrue(self.window.reminder.testAttribute(Qt.WA_ShowWithoutActivating))
    def test_table_uses_available_width(self):
        self.assertLess(abs(sum(self.window.table.columnWidth(i) for i in range(7))-self.window.table.viewport().width()),8)

if __name__=='__main__': unittest.main()
