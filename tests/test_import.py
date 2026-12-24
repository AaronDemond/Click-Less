import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QTreeWidget

from shortcutmaster.markdown_import import mode_for, parse_keys, preview, read_rows
from shortcutmaster.storage import Application, SYSTEM, Shortcut, Store
from shortcutmaster.trainer import Foreground, Prompt, Trainer
from shortcutmaster.ui import MainWindow
from shortcutmaster.windows import SoloModifier, individual_key


DOC = r"""
# Notes

Other | Action | Category
---|---|---
ignored | Action | Other

~~~
Shortcut | Action | Category
---|---|---
ignore | Code | Example
~~~

| Category | Extra | SHORTCUT | Action |
| --- | --- | --- | --- |
| Tabs | - | **Ctrl+C** | Copy |
| Tabs | - | x | Close |
| tabs | - | X | Restore |
| Tabs | - | Ctrl+ | Invalid |

Shortcut | Action | Category
---|---|---
g$ | Last \| tab | Navigation
x | Duplicate | Other
Shift | Tap | Test
"""


class ImportTests(unittest.TestCase):
    def test_arrow_and_keypad_aliases(self):
        for text, vk in [("Right Arrow",39), ("Left Arrow",37), ("Up Arrow",38),
                         ("Down Arrow",40), ("Num Pad -",109), ("Num Pad *",106),
                         ("Numpad 7",103), ("NumPad+",107), ("Num Pad /",111)]:
            with self.subTest(text=text):
                self.assertEqual(parse_keys(text),(vk,))
                self.assertEqual(mode_for(parse_keys(text)),2)
                self.assertEqual(parse_keys("Ctrl + "+text),(17,vk))
        self.assertEqual(parse_keys("t  Y"),(-1,116,32,32,89))

    def test_detection(self):
        for text in ("Ctrl+C", "Ctrl + Shift + T", "Alt+Tab", "Ctrl+/"):
            self.assertEqual(mode_for(parse_keys(text)), 0)
        for text in ("g$", "tY", "gg"):
            self.assertEqual(parse_keys(text), (-1, *map(ord, text)))
            self.assertEqual(mode_for(parse_keys(text)), 1)
        for text in ("x", "X", "5", ";", "+", "F5", "Enter", "Shift", "Space", "Left"):
            self.assertEqual(mode_for(parse_keys(text)), 2)
        for text in ("Ctrl+", "Shift+Ctrl", "Control C", "Ctrl+Unknown"):
            with self.assertRaises(ValueError):
                parse_keys(text)

    def test_preview(self):
        existing = Shortcut("1", "app", (17,67), "Original", uses=11)
        rows = list(preview(read_rows(DOC), "app", [existing], []))
        self.assertEqual(len(rows), 7)
        self.assertEqual([r.status for r in rows].count("Duplicate"), 2)
        self.assertEqual(rows[4].action, "Last | tab")
        self.assertEqual(rows[2].category, "Tabs")
        self.assertTrue(rows[3].shortcut.reference_only)
        self.assertEqual(rows[3].category,"Improper format")
        self.assertIn("key", rows[3].status)

    def test_modifier(self):
        tracker = SoloModifier()
        tracker.press(162, set())
        tracker.press(67, {162})
        tracker.release(67)
        self.assertIsNone(tracker.release(162))
        tracker.press(161, set())
        self.assertEqual(tracker.release(161), parse_keys("Shift"))
        self.assertEqual(individual_key(88, {16}, "X"), parse_keys("X"))
        self.assertFalse(individual_key(67, {17}, ""))

    def test_reference_only_import(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"state.db"
            store=Store(path)
            store.upsert_apps([Application("app","Editor","editor.exe")])
            rows=list(preview([(1,"Ctrl+Unknown","Special command","Original")],"app",[],[]))
            reference=rows[0].shortcut
            batch=store.import_shortcuts([reference],"special.md")
            store.close()
            store=Store(path)
            window=MainWindow(store,monitor=False,discover=False)
            try:
                all_rows=store.shortcuts(include_references=True)
                saved=next(s for s in all_rows if s.id==reference.id)
                self.assertEqual(saved,reference)
                self.assertNotIn(saved.id,window.rows)
                self.assertEqual(window.training_candidates("app"),[])
                self.assertNotIn(frozenset(saved.keys),window.observer.targets)
                fg=Foreground("editor.exe",123456)
                window.toggle_finder(fg,None)
                window.finder.search.setText("special")
                self.assertEqual(len(window.finder.matches),1)
                self.assertEqual(window.finder.matches[0].text(1),"Ctrl+Unknown")
                self.assertIn("Improper format",window.finder.matches[0].text(0))
                duplicate=list(preview([(1,"Ctrl+Unknown","Special command","Original")],
                                      "app",all_rows,store.categories("app")))[0]
                self.assertEqual(duplicate.status,"Duplicate")
                self.assertEqual(store.undo_import(batch),1)
                self.assertNotIn("Improper format",store.categories("app"))
            finally:
                window.close()

    def test_matching(self):
        trainer = Trainer(clock=lambda: 5, own_pid=99)
        fg = Foreground("app.exe", 10)
        for text, events in [("x", ["X","x"]), ("tY", ["t","Y"]),
                             ("Shift", [(16,)]), ("Ctrl+C", [(17,67)])]:
            entry = Shortcut("id","app",parse_keys(text),"Action")
            trainer.pending = Prompt(entry,fg.executable,1,10)
            for i,event in enumerate(events):
                keys = (-2-ord(event),) if isinstance(event,str) else event
                result = trainer.key_pressed(keys,fg)
                self.assertEqual(result, "id" if i==len(events)-1 else None)

    def test_atomic_save(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder)/"test.db")
            try:
                before = store.shortcuts()
                with self.assertRaises(sqlite3.IntegrityError):
                    store.save_many([Shortcut(str(i),SYSTEM,(112,),"Tap","New") for i in range(2)])
                self.assertEqual(store.shortcuts(), before)
                self.assertNotIn("New",store.categories(SYSTEM))
            finally:
                store.close()

    def test_dialog_and_editor(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"test.md"
            path.write_text(DOC,encoding="utf-8-sig")
            store = Store(Path(folder)/"test.db")
            store.upsert_apps([Application("app","Editor","editor.exe")])
            window = MainWindow(store, monitor=False, discover=False)
            def choose(dialog):
                combo = dialog.findChild(QComboBox)
                combo.setCurrentIndex(combo.findData("app"))
                self.assertEqual(dialog.findChild(QTreeWidget).topLevelItemCount(),7)
                return QDialog.Accepted
            try:
                with patch("shortcutmaster.ui.QFileDialog.getOpenFileName",return_value=(str(path),"")), \
                     patch.object(QDialog,"exec",choose):
                    window.import_markdown()
                entries = [s for s in store.shortcuts() if s.app_id=="app"]
                self.assertEqual(len(entries),5)
                self.assertTrue(all(s.enabled and not s.muted and s.priority==5 and not s.uses for s in entries))
                self.assertNotIn("Tabs",store.categories(SYSTEM))
                self.assertIn("Tabs",store.categories("app"))
                foreground=Foreground("editor.exe",100000)
                guard=window.observer.interception
                now=time.monotonic()
                old=Prompt(entries[0],foreground.executable,now-1,now+30)
                guard.arm(old)
                self.assertTrue(guard.intercept((17,67),"",foreground,now))
                guard.complete(old,now)
                self.assertTrue(guard.intercept((17,67),"",foreground,now))
                with patch.object(QDialog,"exec",return_value=QDialog.Accepted), \
                     patch("shortcutmaster.ui.QMessageBox.information"), \
                     patch("shortcutmaster.ui.random.choice",return_value=window.apps["app"]):
                    window.choose_training()
                self.assertFalse(guard.intercept((17,67),"",foreground,time.monotonic()))
                for entry in entries:
                    window.open_editor(entry.id)
                    self.assertEqual(window.shortcut_mode.currentIndex(),mode_for(entry.keys))
                    self.assertEqual(window.editor_keys(),entry.keys)
                    window.editor.reject()
                    window.trainer.cancel()
                    with patch.object(window.trainer,"choose_training_shortcut",return_value=entry):
                        window.training_tick(foreground)
                    events = [entry.keys] if entry.keys[0]!=-1 else [(-2-c,) for c in entry.keys[1:]]
                    for event in events:
                        char=chr(-2-event[0]) if event[0]<-2 else ""
                        self.assertFalse(guard.intercept(event,char,foreground,time.monotonic()))
                        window.on_chord(event,foreground,time.monotonic())
                self.assertEqual(window.training_score,len(entries))
                self.assertTrue(all(s.uses==0 for s in store.shortcuts()))
                window.training_app=None
                window.dismiss_reminder()
                window.add_shortcut()
                window.shortcut_mode.setCurrentIndex(2)
                window.start_capture()
                window.on_chord((116,),Foreground("app.exe",os.getpid()),0)
                window.action.setText("Refresh")
                window.save()
                self.assertEqual(window.editor_keys(),(116,))
            finally:
                window.close()
                app.processEvents()
