import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import sqlite3
import tempfile
import unittest
from concurrent.futures import CancelledError
from pathlib import Path
from PySide6.QtCore import Qt, QPoint, QSize
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton
from clickless.storage import Store, Application, Shortcut, SYSTEM
from clickless.trainer import Foreground, Prompt, Trainer
from clickless.ui import MainWindow, Reminder
from clickless.widgets import STYLE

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
        self.window.on_chord((17,83),Foreground('Clickless.exe',os.getpid()),0)
        QTest.keyClicks(self.window.action,'Save document')
        self.window.category.setCurrentText('File')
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

    def _seed_restore_search(self):
        """Put one searchable action on the main table and start a delayed query."""
        w=self.window
        self.store.save(Shortcut('restore','editor',(17,84),'Restore closed tab'))
        w.shortcuts=self.store.shortcuts()
        w.refresh_table()
        QTest.keyClicks(w.table_search,'get my tab back')
        return w

    def test_close_cancels_in_flight_main_table_search(self):
        """Closing the main window must cancel a semantic search that has already been submitted.

        Standard path: the user typed a table query, the debounce elapsed, and the shared
        worker is ranking by meaning. Close should stop the poll timer, set the request's
        cancellation flag, and drop the pending future so the window does not keep polling
        after exit begins.
        """
        w=self._seed_restore_search()
        w.delay.stop()
        w.start_search()
        cancelled=w.cancelled
        self.assertIsNotNone(w.pending)
        self.assertTrue(w.poll.isActive())
        w.close()
        self.assertTrue(cancelled.is_set())
        self.assertIsNone(w.pending)
        self.assertFalse(w.delay.isActive())
        self.assertFalse(w.poll.isActive())

    def test_close_still_cancels_finder_search(self):
        """Closing the main window must keep Finder's existing hide-time search cleanup.

        Standard path: Finder is open with a submitted semantic search when the user quits
        from the main window. MainWindow.closeEvent already closes Finder; Finder.hideEvent
        should still set Finder's cancellation flag and clear its pending future.
        """
        w=self.window
        self.store.save(Shortcut('restore',SYSTEM,(17,84),'Restore closed tab'))
        w.shortcuts=self.store.shortcuts(include_references=True)
        w.toggle_finder(None,None)
        popup=w.finder
        popup.search.setText('get my tab back')
        popup.delay.stop()
        popup.start_search()
        cancelled=popup.cancelled
        self.assertIsNotNone(popup.pending)
        w.close()
        self.assertTrue(cancelled.is_set())
        self.assertIsNone(popup.pending)
        self.assertFalse(popup.delay.isActive())
        self.assertFalse(popup.poll.isActive())

    def test_close_during_search_debounce_stops_delay(self):
        """Closing during the 140 ms debounce must stop the delay before semantic work starts.

        Edge case: keyword results are already visible, but start_search has not submitted a
        future yet. Close should stop the delay timer and leave pending unset so a later
        timeout cannot launch search after the window has begun shutting down.
        """
        w=self._seed_restore_search()
        self.assertTrue(w.delay.isActive())
        self.assertIsNone(w.pending)
        w.close()
        self.assertFalse(w.delay.isActive())
        self.assertFalse(w.poll.isActive())
        self.assertIsNone(w.pending)

    def test_close_with_no_active_search(self):
        """Closing with an idle search state must still succeed and leave timers stopped.

        Edge case: the user never typed a table query, so there is no cancellation Event and
        no pending future. Close should not require an in-flight request, and the inherited
        delay/poll timers should remain inactive afterwards.
        """
        w=self.window
        self.assertIsNone(w.pending)
        self.assertFalse(w.delay.isActive())
        self.assertFalse(w.poll.isActive())
        w.close()
        self.assertTrue(w._closing)
        self.assertIsNone(w.pending)
        self.assertFalse(w.delay.isActive())
        self.assertFalse(w.poll.isActive())

    def test_late_finish_search_after_close_keeps_filter(self):
        """A poll callback after close must not apply semantic results to the table.

        Edge case: cancel_search clears pending, so a leftover finish_search call should
        return immediately. The keyword-filtered row visibility captured at close must stay
        the same even if the worker later completes the abandoned future.
        """
        w=self._seed_restore_search()
        self.assertTrue(w.rows['restore'].isHidden())
        w.delay.stop()
        w.start_search()
        pending=w.pending
        w.close()
        hidden_after_close=w.rows['restore'].isHidden()
        # Close may cancel the future before it starts; a completed or cancelled
        # worker result still must not be applied once pending has been dropped.
        try:
            pending.result(timeout=15)
        except CancelledError:
            pass
        w.finish_search()
        self.assertIsNone(w.pending)
        self.assertEqual(w.rows['restore'].isHidden(), hidden_after_close)
        self.assertTrue(w.rows['restore'].isHidden())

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

    def test_delete_preserves_unaffected_row_and_controls(self):
        w=self.window
        w.toggle_group(SYSTEM)
        self.app.processEvents()
        first,second=w.shortcuts[:2]
        row=w.rows[second.id]
        picker=w.table.itemWidget(row,5)
        self.assertIsNotNone(picker)
        w.table.itemWidget(w.rows[first.id],8).click()
        self.app.processEvents()
        self.assertNotIn(first.id,w.rows)
        self.assertIs(w.rows[second.id],row)
        self.assertIs(w.table.itemWidget(row,5),picker)

    def test_duplicate_validation_preserves_data(self):
        self.window.add_shortcut(); self.window.capture.set_keys((17,67)); self.window.action.setText('Duplicate')
        self.window.save()
        self.assertIn('key combination',self.window.error.text())
        self.window.capture.set_keys((17,75))
        self.window.action.setText('Copy')
        self.window.save()
        self.assertIn('action description',self.window.error.text())
        self.assertTrue(self.window.editor.isVisible())
        self.assertEqual(len(self.store.shortcuts()),5)
        self.window.editor.reject()
        original=self.store.shortcuts()
        self.window.open_editor(original[1].id)
        self.window.action.setText(original[0].action)
        self.window.save()
        self.assertIn('action description',self.window.error.text())
        self.assertEqual(self.store.shortcuts(),original)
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

    def _checkbox(self, sid):
        widget = self.window.table.itemWidget(self.window.rows[sid], 0)
        self.assertIsNotNone(widget)
        return widget.findChild(QCheckBox)

    def _stored(self, sid):
        return next(s for s in self.store.shortcuts() if s.id == sid)

    def _replace_set_enabled(self, fn):
        self.addCleanup(setattr, self.store, "set_enabled", self.store.set_enabled)
        self.store.set_enabled = fn

    def _show_rows(self):
        """Let the viewport timer mount checkboxes for expanded groups."""
        self.window.reload()
        self.app.processEvents()
        self.app.processEvents()

    def test_practice_persistence_failure_restores_checkbox(self):
        """Checking practice must put the box back when the database write fails.

        Standard path: System Wide is open and one practice shortcut is still
        disabled, which is how the examples start. The user checks that box.
        set_enabled raises sqlite3.OperationalError before any commit. The box
        returns to unchecked, the saved row and the in-memory shortcut stay
        disabled, and the status bar reports the failure.
        """
        window = self.window
        window.toggle_group(SYSTEM)
        self.app.processEvents()
        shortcut = next(s for s in window.shortcuts if s.app_id == SYSTEM)
        self.assertFalse(shortcut.enabled)
        box = self._checkbox(shortcut.id)
        self.assertFalse(box.isChecked())
        calls = []

        def fail(ids, enabled):
            calls.append((set(ids), enabled))
            raise sqlite3.OperationalError("disk I/O error")

        self._replace_set_enabled(fail)
        QTest.mouseClick(box, Qt.LeftButton)
        self.assertEqual(calls, [({shortcut.id}, True)])
        self.assertFalse(box.isChecked())
        self.assertFalse(self._stored(shortcut.id).enabled)
        self.assertFalse(window.shortcuts[window.shortcut_index[shortcut.id]].enabled)
        self.assertEqual(window.status.text(), "Could not save practice: disk I/O error")

if __name__=='__main__': unittest.main()
