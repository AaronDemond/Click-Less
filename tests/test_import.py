import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QTreeWidget

from clickless.markdown_import import (mode_for, parse_keys, preview, read_rows,
                                       row_destinations, suggested_app_ids)
from clickless.storage import Application, SYSTEM, Shortcut, Store
from clickless.trainer import Foreground, Prompt, Trainer
from clickless.ui import MainWindow
from clickless.windows import SoloModifier, individual_key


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

CHROME = Application("chrome", "Chrome", "chrome.exe")
FIREFOX = Application("firefox", "Firefox", "firefox.exe")


def markdown_table(keys, action, category="General"):
    return (f"| Shortcut | Action | Category |\n"
            f"| --- | --- | --- |\n"
            f"| {keys} | {action} | {category} |\n")


class ImportTests(unittest.TestCase):
    def _window(self, folder, apps):
        store = Store(Path(folder) / "test.db")
        self.addCleanup(store.close)
        store.upsert_apps(list(apps))
        window = MainWindow(store, monitor=False, discover=False)
        self.addCleanup(window.close)
        return store, window

    def _destination_items(self, dialog):
        tree = dialog.findChild(QTreeWidget, "importDestinations")
        return {tree.topLevelItem(i).data(0, Qt.UserRole): tree.topLevelItem(i)
                for i in range(tree.topLevelItemCount())}

    def _checked_app_ids(self, dialog):
        return [app_id for app_id, item in self._destination_items(dialog).items()
                if item.checkState(0) == Qt.Checked]

    def _set_checked(self, dialog, app_ids):
        wanted = set(app_ids)
        for app_id, item in self._destination_items(dialog).items():
            item.setCheckState(0, Qt.Checked if app_id in wanted else Qt.Unchecked)

    def _preview_pairs(self, dialog):
        tree = dialog.findChild(QTreeWidget, "importPreview")
        return [(tree.topLevelItem(i).text(1), tree.topLevelItem(i).text(4))
                for i in range(tree.topLevelItemCount())]

    def _import(self, window, path, interact):
        with patch("clickless.ui.QFileDialog.getOpenFileName", return_value=(str(path), "")), \
             patch.object(QDialog, "exec", interact):
            window.import_markdown()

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
        self.assertEqual(rows[3].category,"Reference")
        self.assertIn("key", rows[3].status)

    def test_import_rechecks_conflicts_and_tracks_only_added_rows(self):
        store = Store(":memory:")
        self.addCleanup(store.close)
        original = store.shortcuts()
        entries = [
            Shortcut("a", SYSTEM, (67,17), "Help", "Skipped"),
            Shortcut("b", SYSTEM, (112,), "Copy", "Skipped"),
            Shortcut("c", SYSTEM, (112,), "Help", "Keep"),
            Shortcut("d", SYSTEM, (113,), "Help", "Skipped"),
            Shortcut("e", SYSTEM, (112,), "Rename", "Skipped"),
            Shortcut("f", SYSTEM, (113,), "Rename", "Keep"),
        ]
        batch = store.import_shortcuts(entries, "mixed.md")
        self.assertEqual(store.imported_ids(batch), {"c", "f"})
        self.assertEqual(store.shortcuts(), original + [entries[2], entries[5]])
        self.assertNotIn("Skipped", store.categories(SYSTEM))
        self.assertIsNone(store.import_shortcuts(entries, "again.md"))
        self.assertEqual(len(store.import_history()), 1)
        self.assertEqual(store.undo_import(batch), 2)
        self.assertEqual(store.shortcuts(), original)
        self.assertNotIn("Keep", store.categories(SYSTEM))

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
                self._set_checked(dialog, {"app"})
                preview = dialog.findChild(QTreeWidget, "importPreview")
                self.assertEqual(preview.topLevelItemCount(),7)
                return QDialog.Accepted
            try:
                with patch("clickless.ui.QFileDialog.getOpenFileName",return_value=(str(path),"")), \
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
                     patch("clickless.ui.QMessageBox.information"), \
                     patch("clickless.ui.random.choice",return_value=window.apps["app"]):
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

    def test_headed_tables_import_into_matching_apps(self):
        """A Markdown file can name a different application above each table.

        Standard path: the user picks a file whose tables sit under ``## Chrome``
        and ``## Firefox``, each separated from the heading by one blank line.
        Those two applications must already be checked when the preview opens,
        each ready row must list only its matching destination, and confirming
        Import must write New tab into Chrome and Focus address into Firefox
        without copying either shortcut into the other app or System Wide.
        """
        QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "headed.md"
        path.write_text(
            f"## Chrome\n\n{markdown_table('Ctrl+T', 'New tab', 'Tabs')}\n"
            f"## Firefox\n\n{markdown_table('Ctrl+L', 'Focus address', 'Navigation')}",
            encoding="utf-8",
        )
        store, window = self._window(folder.name, [CHROME, FIREFOX])

        def choose(dialog):
            self.assertCountEqual(self._checked_app_ids(dialog), [CHROME.id, FIREFOX.id])
            self.assertCountEqual(self._preview_pairs(dialog),
                                  [("Chrome", "New tab"), ("Firefox", "Focus address")])
            return QDialog.Accepted

        self._import(window, path, choose)
        chrome = [s.action for s in store.shortcuts() if s.app_id == CHROME.id]
        firefox = [s.action for s in store.shortcuts() if s.app_id == FIREFOX.id]
        self.assertEqual(chrome, ["New tab"])
        self.assertEqual(firefox, ["Focus address"])
        self.assertFalse(any(s.action in {"New tab", "Focus address"}
                             for s in store.shortcuts() if s.app_id == SYSTEM))

    def test_unheaded_table_imports_into_every_checked_app(self):
        """Without matching headings, one table can still target several apps.

        Standard path: the file is an ordinary Shortcut/Action/Category table
        with no ``## ApplicationName`` section. The dialog falls back to the
        current picker app, which is System Wide. Checking Chrome and Firefox
        instead must preview Save under both names and, after Import, store
        the same ready row in each selected application.
        """
        QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "shared.md"
        path.write_text(markdown_table("Ctrl+S", "Save", "File"), encoding="utf-8")
        store, window = self._window(folder.name, [CHROME, FIREFOX])

        def choose(dialog):
            self.assertEqual(self._checked_app_ids(dialog), [SYSTEM])
            self._set_checked(dialog, {CHROME.id, FIREFOX.id})
            self.assertCountEqual(self._preview_pairs(dialog),
                                  [("Chrome", "Save"), ("Firefox", "Save")])
            return QDialog.Accepted

        self._import(window, path, choose)
        by_app = {s.app_id: s.action for s in store.shortcuts()
                  if s.action == "Save"}
        self.assertEqual(by_app, {CHROME.id: "Save", FIREFOX.id: "Save"})

    def test_heading_without_blank_line_does_not_bind_the_table(self):
        """``## Chrome`` must not auto-select or capture a table on the next line.

        Edge case: a correctly named heading is ignored unless exactly one blank
        line separates it from the table. The preview should keep the fallback
        destination (System Wide) checked, leave Chrome unchecked, and import
        New tab into System Wide rather than Chrome when the user confirms.
        """
        QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "tight.md"
        path.write_text(f"## Chrome\n{markdown_table('Ctrl+T', 'New tab', 'Tabs')}",
                        encoding="utf-8")
        store, window = self._window(folder.name, [CHROME, FIREFOX])

        def choose(dialog):
            self.assertEqual(self._checked_app_ids(dialog), [SYSTEM])
            self.assertEqual(self._preview_pairs(dialog), [("System Wide", "New tab")])
            return QDialog.Accepted

        self._import(window, path, choose)
        self.assertEqual([s.action for s in store.shortcuts() if s.app_id == SYSTEM
                          and s.action == "New tab"], ["New tab"])
        self.assertFalse(any(s.app_id == CHROME.id for s in store.shortcuts()))

    def test_ordinary_headings_do_not_bind_or_autoselect(self):
        """Section titles that are not an app name must leave the table unbound.

        Edge case: two blank lines after ``## Chrome``, an ``# Chrome`` title, or
        ``## Editing`` when no application is named Editing should not pre-check
        Chrome. The table still imports into whichever destination the user
        selected, so everyday Markdown headings cannot steal rows from the picker.
        """
        apps = [Application(SYSTEM, "System Wide"), CHROME, FIREFOX]
        cases = {
            "two_blank_lines": f"## Chrome\n\n\n{markdown_table('Ctrl+T', 'New tab')}",
            "h1_chrome": f"# Chrome\n\n{markdown_table('Ctrl+T', 'New tab')}",
            "unmatched_section": f"## Editing\n\n{markdown_table('Ctrl+T', 'New tab')}",
        }
        for name, text in cases.items():
            with self.subTest(name):
                rows = list(read_rows(text))
                self.assertEqual(len(rows), 1)
                heading = rows[0][4]
                if name == "unmatched_section":
                    self.assertEqual(heading, "Editing")
                else:
                    self.assertIsNone(heading)
                self.assertEqual(suggested_app_ids(rows, apps, SYSTEM), (SYSTEM,))
                self.assertEqual(row_destinations(heading, (CHROME.id,), apps), (CHROME.id,))
                self.assertEqual(row_destinations(heading, (CHROME.id, FIREFOX.id), apps),
                                 (CHROME.id, FIREFOX.id))

    def test_unchecking_skips_a_headed_table_and_multi_app_commit_keeps_batches(self):
        """Unchecking a heading-matched app skips it; two apps still get two undo batches.

        Edge case: the file names both Chrome and Firefox. Unchecking Firefox must
        drop that table from the preview and leave Firefox empty after Import,
        while Chrome still receives New tab. A later store commit that inserts
        one row per app must return two batch IDs, keep both rows in one
        transaction, and let undo of the Chrome batch leave the Firefox row.
        """
        QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "both.md"
        path.write_text(
            f"## Chrome\n\n{markdown_table('Ctrl+T', 'New tab', 'Tabs')}\n"
            f"## Firefox\n\n{markdown_table('Ctrl+L', 'Focus address', 'Navigation')}",
            encoding="utf-8",
        )
        store, window = self._window(folder.name, [CHROME, FIREFOX])

        def choose(dialog):
            self.assertCountEqual(self._checked_app_ids(dialog), [CHROME.id, FIREFOX.id])
            self._set_checked(dialog, {CHROME.id})
            self.assertEqual(self._preview_pairs(dialog), [("Chrome", "New tab")])
            return QDialog.Accepted

        self._import(window, path, choose)
        self.assertEqual([s.action for s in store.shortcuts() if s.app_id == CHROME.id],
                         ["New tab"])
        self.assertFalse(any(s.app_id == FIREFOX.id for s in store.shortcuts()))
        self.assertEqual(len(store.import_history()), 1)
        self.assertEqual(store.import_history()[0]["app_id"], CHROME.id)

        extra = [
            Shortcut("c2", CHROME.id, (17, 87), "Close tab", "Tabs"),
            Shortcut("f2", FIREFOX.id, (17, 80), "Print", "File"),
        ]
        batches = store.import_shortcuts(extra, "second.md")
        self.assertIsInstance(batches, list)
        self.assertEqual(len(batches), 2)
        self.assertEqual(store.imported_ids(batches), {"c2", "f2"})
        self.assertEqual(len(store.import_history()), 3)
        chrome_batch = next(batch for batch in batches
                            if store.db.execute("SELECT app_id FROM imports WHERE id=?",
                                                (batch,)).fetchone()["app_id"] == CHROME.id)
        store.undo_import(chrome_batch)
        actions = {(s.app_id, s.action) for s in store.shortcuts()}
        self.assertIn((FIREFOX.id, "Print"), actions)
        self.assertNotIn((CHROME.id, "Close tab"), actions)
