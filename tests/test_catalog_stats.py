"""Catalog statistics at the bottom of the Recall scores window.

These checks use a disposable catalog and an offscreen MainWindow. They do not
open the user's database, install a keyboard hook, or run discovery.
"""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from clickless.score_dialog import ScoreDialog, format_last_added
from clickless.storage import SYSTEM, Application, Shortcut, Store
from clickless.ui import HEADER_TITLES, MainWindow


EDITOR = Application("editor", "Editor", r"C:\Test\editor.exe")


class CatalogStatsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "shortcuts.sqlite3")
        self.addCleanup(self.store.close)
        self.store.upsert_apps([EDITOR])
        self.clear_examples()
        self.window = MainWindow(self.store, monitor=False, discover=False)
        self.addCleanup(self.window.close)
        self.window.show()
        self.app.processEvents()

    def clear_examples(self):
        ids = [row.id for row in self.store.shortcuts(include_references=True) if row.app_id == SYSTEM]
        if ids:
            self.store.delete_many(ids)

    def save(self, shortcut_id, keys, action):
        shortcut = Shortcut(shortcut_id, EDITOR.id, keys, action)
        self.store.save(shortcut)
        return shortcut

    def open_scores(self):
        self.window.reload()
        self.window.score_button.click()
        self.app.processEvents()
        dialog = next(
            (item for item in self.window.findChildren(ScoreDialog) if item.isVisible()),
            None)
        self.assertIsNotNone(dialog)
        self.addCleanup(dialog.close)
        return dialog

    def stamp(self, shortcut_id):
        return self.store.db.execute(
            "SELECT created_at FROM shortcuts WHERE id=?", (shortcut_id,)).fetchone()[0]

    def test_scores_window_shows_catalog_stats_under_the_color_bar(self):
        """Opening Recall scores shows the four catalog stats under the color bar.

        Copy is used twice and Paste is unused. The window should name Copy as
        the most used shortcut, count one never-used shortcut, show a last-added
        value, and report the catalog total.
        """
        copy = self.save("copy", (17, 67), "Copy")
        paste = self.save("paste", (17, 86), "Paste")
        self.store.increment(copy.id)
        self.store.increment(copy.id)
        dialog = self.open_scores()

        bar_bottom = dialog.range_bar.mapTo(dialog, dialog.range_bar.rect().bottomLeft()).y()
        stats_top = dialog.most_used_value.mapTo(dialog, dialog.most_used_value.rect().topLeft()).y()
        self.assertGreater(stats_top, bar_bottom)
        self.assertEqual(dialog.most_used_value.text(), "Copy · Editor · 2 uses")
        self.assertEqual(dialog.never_used_value.text(), "1")
        self.assertEqual(dialog.total_value.text(), "2")
        self.assertNotEqual(dialog.last_added_value.text(), "")
        self.assertEqual(dialog.most_used_value.accessibleName(), "Most used shortcut")
        self.assertEqual(dialog.never_used_value.accessibleName(), "Shortcuts never used")
        self.assertEqual(dialog.last_added_value.accessibleName(), "Last shortcut added")
        self.assertEqual(dialog.total_value.accessibleName(), "Total shortcuts")
        self.assertEqual(paste.uses, 0)

    def test_new_shortcut_becomes_last_added_and_keeps_its_timestamp_after_edit(self):
        """Saving one new shortcut records when it was added.

        The scores window should name that shortcut, its app, and the stored
        time. Editing the action later must leave the original timestamp alone.
        """
        self.save("copy", (17, 67), "Copy")
        find = self.save("find", (17, 70), "Find")
        created = self.stamp(find.id)
        self.assertIsNotNone(created)
        dialog = self.open_scores()
        expected = format_last_added([{"action": "Find", "app_name": "Editor"}], created)
        self.assertEqual(dialog.last_added_value.text(), expected)
        self.assertIn("Find · Editor", dialog.last_added_value.text())

        self.store.save(Shortcut(find.id, EDITOR.id, (17, 70), "Find in file"))
        self.assertEqual(self.stamp(find.id), created)
        dialog.refresh()
        self.assertEqual(self.stamp(find.id), created)
        self.assertIn("Find in file · Editor", dialog.last_added_value.text())

    def test_older_shortcuts_without_a_timestamp_stay_unknown(self):
        """A catalog from before timestamps shows last added as unknown.

        Existing rows are given a NULL created_at, as the migration does. The
        scores window should say unknown, and the main table should still have
        no added-time column.
        """
        self.save("copy", (17, 67), "Copy")
        self.store.db.execute("UPDATE shortcuts SET created_at=NULL")
        self.store.db.commit()
        dialog = self.open_scores()
        self.assertEqual(dialog.last_added_value.text(), "unknown")
        self.assertEqual(self.window.table.columnCount(), 11)
        self.assertEqual(
            [HEADER_TITLES[column] for column in range(7)],
            ["Activated", "Action", "Shortcut", "Category", "Times used", "Priority", "Favorite"])
        visible = " ".join(
            self.window.table.headerItem().text(column) for column in range(self.window.table.columnCount()))
        self.assertNotIn("Added", visible)
        self.assertNotIn("created", visible.casefold())

    def test_batch_import_reports_multiple_shortcuts_for_the_app(self):
        """Two shortcuts imported together share one timestamp.

        Last added should then say Multiple shortcuts added for, followed by
        the application name, instead of naming only one of the imported rows.
        """
        self.store.import_shortcuts([
            Shortcut("find", EDITOR.id, (17, 70), "Find"),
            Shortcut("goto", EDITOR.id, (17, 71), "Go To"),
        ], "batch.md")
        first = self.stamp("find")
        second = self.stamp("goto")
        self.assertIsNotNone(first)
        self.assertEqual(first, second)
        dialog = self.open_scores()
        self.assertTrue(dialog.last_added_value.text().startswith("Multiple shortcuts added for Editor"))
        self.assertIn("Editor", dialog.last_added_value.text())

    def test_unused_and_empty_catalogs_stay_readable(self):
        """Zero-use catalogs and an empty catalog still produce readable stats.

        If every shortcut has never been used, most used is None and the
        never-used count equals the total. After every shortcut is deleted,
        the total is 0 and last added is unknown.
        """
        self.save("copy", (17, 67), "Copy")
        self.save("paste", (17, 86), "Paste")
        dialog = self.open_scores()
        self.assertEqual(dialog.most_used_value.text(), "None")
        self.assertEqual(dialog.never_used_value.text(), "2")
        self.assertEqual(dialog.total_value.text(), "2")

        self.store.delete_many(["copy", "paste"])
        dialog.refresh()
        self.app.processEvents()
        self.assertEqual(dialog.total_value.text(), "0")
        self.assertEqual(dialog.never_used_value.text(), "0")
        self.assertEqual(dialog.most_used_value.text(), "None")
        self.assertEqual(dialog.last_added_value.text(), "unknown")

    def test_later_single_add_replaces_a_batch_as_last_added(self):
        """One shortcut saved after a batch becomes the new last-added row.

        The import first reports multiple shortcuts for Editor. Saving Undo
        afterwards should make last added that single shortcut instead.
        """
        self.store.import_shortcuts([
            Shortcut("find", EDITOR.id, (17, 70), "Find"),
            Shortcut("goto", EDITOR.id, (17, 71), "Go To"),
        ], "batch.md")
        dialog = self.open_scores()
        self.assertTrue(dialog.last_added_value.text().startswith("Multiple shortcuts added for Editor"))

        undo = self.save("undo", (17, 90), "Undo")
        created = self.stamp(undo.id)
        dialog.refresh()
        expected = format_last_added([{"action": "Undo", "app_name": "Editor"}], created)
        self.assertEqual(dialog.last_added_value.text(), expected)
        self.assertNotIn("Multiple shortcuts added for", dialog.last_added_value.text())
