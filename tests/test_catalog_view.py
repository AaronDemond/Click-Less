"""Reopen the main window against the same isolated SQLite file after each close."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from clickless.storage import Application, Shortcut, Store
from clickless.ui import MainWindow


class CatalogViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "state.sqlite3"
        store = Store(self.path)
        names = ("Alpha", "Beta", "Gamma")
        store.upsert_apps([Application(name, name, f"C:/{name}.exe") for name in names])
        for name in names:
            store.save(Shortcut(name, name, (17, 78), "New"))
        store.save_app_order(list(names))
        store.close()
        self.open_window()

    def open_window(self):
        self.window = MainWindow(Store(self.path), monitor=False, discover=False)
        self.addCleanup(self.window.close)
        self.window.show()
        self.app.processEvents()
        return self.window

    def reopen(self):
        self.window.close()
        return self.open_window()

    def select(self, *names):
        for index, name in enumerate(names):
            item = self.window.app_list.findItems(name, Qt.MatchExactly)[0]
            self.window.choose_catalog_app(item, toggle=index > 0)

    def test_selected_stack(self):
        """Click order differs from sidebar order. Restore the leading heading,
        highlighted sidebar items and visible section order with only Beta folded.
        """
        self.select("Gamma", "Beta", "Alpha")
        self.window.toggle_app_table("Beta")
        w = self.reopen()
        self.assertEqual(w.active_app, "Gamma")
        self.assertEqual(w.selected_apps, ["Gamma", "Beta", "Alpha"])
        self.assertEqual(w.current_group_order()[:3], w.selected_apps)
        self.assertCountEqual([i.data(Qt.UserRole) for i in w.app_list.selectedItems()], w.selected_apps)
        self.assertEqual(w.folded_apps, {"Beta"})
        for name in w.selected_apps:
            self.assertEqual(w.table_groups[name][0].isExpanded(), name != "Beta")

    def test_all_applications(self):
        """Reopening the grouped view must leave the sidebar unselected.
        Only the group expanded before closing should show its shortcuts.
        """
        self.window.show_all_apps()
        self.window.toggle_group("Beta")
        w = self.reopen()
        self.assertTrue(w.grouped)
        self.assertEqual(w.app_list.selectedItems(), [])
        self.assertTrue(w.table_groups["Beta"][0].isExpanded())
        self.assertFalse(w.table_groups["Alpha"][0].isExpanded())

    def test_single_folded_app(self):
        """A single app uses the main table instead of stacked sections.
        Its heading must remain selected while the table stays hidden.
        """
        self.select("Beta")
        self.window.toggle_app_table("Beta")
        w = self.reopen()
        self.assertEqual(w.selected_apps, ["Beta"])
        self.assertTrue(w.table.isHidden())
        self.assertTrue(w.disclosure.isVisible())

    def test_removed_leading_app(self):
        """Removing the first app's only shortcut drops it from the sidebar.
        Promote the next app without changing the surviving order or folds.
        """
        self.select("Beta", "Gamma", "Alpha")
        self.window.toggle_app_table("Beta")
        self.window.toggle_app_table("Gamma")
        self.window.close()
        store = Store(self.path)
        store.delete_many(["Beta"])
        store.close()
        w = self.open_window()
        self.assertEqual(w.selected_apps, ["Gamma", "Alpha"])
        self.assertEqual(w.active_app, "Gamma")
        self.assertEqual(w.folded_apps, {"Gamma"})
        self.assertTrue(w.table_groups["Alpha"][0].isExpanded())

    def test_default_view(self):
        """First launch, broken JSON and invalid field types must all show
        the first sidebar app expanded, without a partial grouped view.
        """
        for value in (None, "{", '{"selected":[{}],"folded":[],"expanded":[],"grouped":true}'):
            with self.subTest(value=value):
                if value is not None:
                    self.window.close()
                    store = Store(self.path)
                    with store.db:
                        store.db.execute("UPDATE metadata SET value=? WHERE key='catalog_view'", (value,))
                    store.close()
                    self.open_window()
                self.assertEqual(self.window.selected_apps, ["Alpha"])
                self.assertFalse(self.window.grouped)
                self.assertTrue(self.window.table.isVisible())

    def test_last_close_wins(self):
        """A later close replaces the old stack. The previously folded
        section must not reappear when reopening a different single app.
        """
        self.select("Beta", "Alpha")
        self.window.toggle_app_table("Alpha")
        self.reopen()
        self.select("Gamma")
        w = self.reopen()
        self.assertEqual(w.selected_apps, ["Gamma"])
        self.assertFalse(w.folded_apps)
        self.assertTrue(w.table.isVisible())
