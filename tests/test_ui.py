import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import unittest
from pathlib import Path
from PySide6.QtCore import Qt, QPoint, QSize
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton
from shortcutmaster.storage import Store, Application, Shortcut, SYSTEM
from shortcutmaster.trainer import Foreground, Prompt, Trainer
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
    def create_shortcut(self):
        QTest.mouseClick(self.window.add_button,Qt.LeftButton)
        combo=self.window.app_combo
        combo.setCurrentIndex(combo.findData('editor'))
        QTest.mouseClick(self.window.capture,Qt.LeftButton)
        self.window.on_chord((17,83),Foreground('ShortcutMaster.exe',os.getpid()),0)
        QTest.keyClicks(self.window.action,'Save document')
        QTest.mouseClick(self.window.save_button,Qt.LeftButton)
        return next(s for s in self.store.shortcuts() if s.app_id=='editor')
    def test_action_search_by_meaning(self):
        w=self.window
        self.store.save(Shortcut('restore','editor',(17,84),'Restore closed tab'))
        w.shortcuts=self.store.shortcuts()
        w.refresh_table()
        QTest.keyClicks(w.table_search,'get my tab back')
        self.assertTrue(w.rows['restore'].isHidden())
        w.delay.stop()
        w.start_search()
        w.pending.result(timeout=15)
        w.finish_search()
        self.assertFalse(w.rows['restore'].isHidden())
        self.assertTrue(w.table_groups['editor'][0].isExpanded())
        QTest.keyClicks(w.table_search,' please')
        w.delay.stop()
        w.start_search()
        cancelled=w.cancelled
        w.search_type.setCurrentIndex(1)
        self.assertTrue(cancelled.is_set())
        self.assertFalse(w.rows['restore'].isHidden())

    def test_cancel_discards_edits(self):
        w=self.window
        self.assertFalse(w.editor.isVisible())
        original=self.create_shortcut()
        self.assertFalse(w.editor.isVisible())
        pencil=w.table.itemWidget(w.rows[original.id],7)
        QTest.mouseClick(pencil,Qt.LeftButton)
        self.assertTrue(w.editor.isVisible())
        w.action.setText('Unsaved edit')
        QTest.qWait(700)
        QTest.mouseClick(w.cancel_button,Qt.LeftButton)
        self.assertFalse(w.editor.isVisible())
        self.assertIn(original,self.store.shortcuts())
        w.open_editor(original.id)
        self.assertEqual(w.action.text(),original.action)
    def test_application_picker(self):
        self.window.add_shortcut()
        combo=self.window.app_combo
        QTest.keyClicks(combo,'Test Editor')
        self.assertEqual(combo.currentData(),'editor')
    def test_enable_checkbox_persists(self):
        self.window.toggle_group(SYSTEM)
        self.app.processEvents()
        sid=self.window.shortcuts[0].id; row=self.window.rows[sid]
        checkbox=self.window.table.itemWidget(row,0).findChild(QCheckBox)
        QTest.mouseClick(checkbox,Qt.LeftButton)
        self.assertTrue(next(s for s in self.store.shortcuts() if s.id==sid).enabled)
    def test_duplicate_validation_preserves_data(self):
        self.window.add_shortcut(); self.window.capture.set_keys((17,67)); self.window.action.setText('Duplicate')
        self.window.save()
        self.assertIn('already has',self.window.error.text())
        self.assertEqual(len(self.store.shortcuts()),5)
    def test_priority_picker_saves_immediately_and_survives_editor_changes(self):
        saved=self.create_shortcut()
        w=self.window
        picker=w.table.itemWidget(w.rows[saved.id],5)
        self.assertEqual([picker.itemText(i) for i in range(picker.count())],list(map(str,range(1,11))))
        self.assertEqual(picker.currentText(),'5')
        picker.setCurrentText('10')
        self.assertEqual(next(s for s in self.store.shortcuts() if s.id==saved.id).priority,10)
        self.assertEqual(w.training_candidates('editor')[0].priority,10)
        w.open_editor(saved.id)
        w.action.setText('Save changes')
        w.save_button.click()
        self.assertFalse(w.editor.isVisible())
        updated=next(s for s in self.store.shortcuts() if s.id==saved.id)
        self.assertEqual((updated.priority,updated.action),(10,'Save changes'))
        self.assertEqual(w.table.itemWidget(w.rows[saved.id],5).currentText(),'10')
    def test_usage_is_saved_and_refreshed(self):
        saved=self.create_shortcut()
        now=[0.0]
        class Always:
            def choices(self,values,weights,k): return values[:k]
            def random(self): return 0
        self.window.trainer=Trainer(clock=lambda:now[0],rng=Always(),own_pid=os.getpid())
        fg=Foreground(r'C:\Test\editor.exe',123)
        self.window.trainer.tick(fg,[saved],self.window.apps); now[0]=15
        prompt=self.window.trainer.tick(fg,[saved],self.window.apps)
        observer=self.window.observer
        observer.interception.arm(prompt)
        def press(target,when):
            blocked=observer.interception.intercept(saved.keys,"",target,when)
            observer.observe_usage(saved.keys,target,blocked,lambda:"")
        press(fg,16)
        self.window.on_chord(saved.keys,fg,16)
        press(fg,17)
        observer.training=True
        press(fg,20)
        observer.training=False
        press(Foreground("other.exe",321),21)
        press(Foreground(fg.executable,os.getpid()),22)
        self.assertEqual(self.window.rows[saved.id].text(4),'0')
        self.window.update_enabled({saved.id},False)
        press(fg,23)
        self.assertEqual(next(s for s in self.store.shortcuts() if s.id==saved.id).uses,1)
        self.assertEqual(self.window.rows[saved.id].text(4),'1')
    def test_popup_cannot_accept_keyboard_focus(self):
        self.assertTrue(self.window.reminder.windowFlags() & Qt.WindowDoesNotAcceptFocus)
        self.assertTrue(self.window.reminder.testAttribute(Qt.WA_ShowWithoutActivating))

    def drag_popup(self,widget,delta):
        start=widget.rect().center()
        end=widget.mapToGlobal(start)+delta
        QTest.mousePress(widget,Qt.LeftButton,Qt.NoModifier,start)
        QTest.mouseMove(widget,start+delta)
        QTest.mouseRelease(widget,Qt.LeftButton,Qt.NoModifier,widget.mapFromGlobal(end))
        self.app.processEvents()

    def test_reminder_moves_resizes_and_remembers_geometry_across_modes(self):
        popup=self.window.reminder
        prompt=Prompt(Shortcut('id','editor',(17,83),'Save document '*10),'editor',0,30)
        popup.present(prompt,'Editor')
        self.app.processEvents()
        original=popup.geometry()
        original_text=popup.action.text()
        self.drag_popup(popup.action,QPoint(-120,-90))
        self.assertEqual(popup.geometry(),original.translated(-120,-90))
        moved=popup.geometry()
        self.drag_popup(popup.childAt(popup.width()-10,popup.height()-10),QPoint(80,55))
        chosen=popup.geometry()
        self.assertEqual(chosen.topLeft(),moved.topLeft())
        self.assertEqual(chosen.size(),original.size()+QSize(80,55))
        self.assertGreater(len(popup.action.text()),len(original_text))
        self.assertEqual(self.store.get_reminder_geometry(),chosen.getRect())
        popup.hide()
        popup.skip_button.show()
        popup.present(prompt,'Editor',hard_mode=True)
        self.assertEqual(popup.geometry(),chosen)
        self.drag_popup(popup.childAt(10,10),QPoint(240,115))
        self.assertEqual(popup.geometry().bottomRight(),chosen.bottomRight())
        self.assertEqual(popup.size(),popup.minimumSize())
        restored=Reminder(self.store.get_reminder_geometry())
        self.addCleanup(restored.close)
        restored.present(prompt,'Editor',visibility='reveal')
        self.assertEqual(restored.geometry(),popup.geometry())
        QTest.mouseClick(restored.reveal_button,Qt.LeftButton)
        self.assertTrue(restored.revealed)
        self.assertTrue(restored.caps.isVisible())
        self.assertEqual(restored.geometry(),popup.geometry())

    def test_reminder_stays_in_work_area_after_screen_change_and_drag(self):
        popup=Reminder((-50000,-50000,410,172))
        self.addCleanup(popup.close)
        popup.present(Prompt(self.window.shortcuts[0],'editor',0,30),'Editor')
        self.app.processEvents()
        area=popup.screen().availableGeometry()
        self.assertTrue(area.contains(popup.geometry()))
        self.drag_popup(popup.heading,QPoint(-50000,-50000))
        self.assertEqual(popup.pos(),area.topLeft())

    def test_table_uses_available_width(self):
        table=self.window.table
        for width in (480,800,1350):
            self.window.resize(width,650)
            self.app.processEvents()
            self.app.processEvents()
            self.assertFalse(table.isColumnHidden(5))
            self.assertLess(abs(sum(table.columnWidth(i) for i in range(table.columnCount()))-table.viewport().width()),8)

if __name__=='__main__': unittest.main()
