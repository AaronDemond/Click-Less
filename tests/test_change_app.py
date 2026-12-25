"""Change app recovery for a wrong name or an unbound program file.

These checks open the real Change app dialog against a disposable store and an
offscreen main window. Discovery, the keyboard hook, and the packaged
executable stay off. File browsing is mocked. Success dialogs are patched so
the checks can read the catalog without waiting on a modal prompt.
"""
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

from clickless.storage import SYSTEM, Application, Shortcut, Store
from clickless.trainer import matches_application
from clickless.ui import ChangeAppDialog, MainWindow


class ChangeAppTests(unittest.TestCase):
    """Approved recovery checks for renaming or rebinding one catalog app."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cursor_path = self.touch("Cursor.exe")
        self.other_path = self.touch("other.exe")
        self.store = Store(self.root / "shortcuts.sqlite3")
        self.cursor = Application("cursor", "Cursor (User)", self.cursor_path, self.cursor_path)
        self.grok = Application("grok", "Grok Build", "", "")
        self.pathless = Application("notes", "Loose Notes", "", "")
        self.store.upsert_apps([self.cursor, self.grok, self.pathless])
        self.store.save(Shortcut("cursor-chat", "cursor", (17, 76), "Open chat", "Chat"))
        self.store.save(Shortcut("grok-chat", "grok", (17, 76), "Open chat", "Chat"))
        self.store.save(Shortcut("grok-find", "grok", (17, 70), "Find in files", "Search"))
        self.store.save(Shortcut("notes-new", "notes", (17, 78), "New note", "Notes"))
        self.store.increment("cursor-chat", date(2026, 12, 1))
        self.store.increment("grok-chat", date(2026, 12, 2))
        self.window = MainWindow(self.store, monitor=False, discover=False)
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.close_window)

    def touch(self, name):
        """A bindable program is a real .exe file on disk."""
        path = self.root / name
        path.write_bytes(b"")
        return str(path)

    def close_window(self):
        """Close the window so it can release the store it owns."""
        self.window.close()
        self.app.processEvents()

    def apps_by_id(self):
        return {app.id: app for app in self.store.applications()}

    def shortcut(self, shortcut_id):
        return next(row for row in self.store.shortcuts(include_references=True) if row.id == shortcut_id)

    def select_app(self, app_id):
        """Open one catalog application from the sidebar."""
        for index in range(self.window.app_list.count()):
            item = self.window.app_list.item(index)
            if item.data(Qt.UserRole) == app_id:
                self.window.choose_catalog_app(item)
                self.app.processEvents()
                return
        self.fail(f"{app_id} is not in the sidebar")

    def change_app(self, visit):
        """Open Change app, let visit drive the dialog, and suppress the result prompt."""
        captured = {}

        def interact(dialog):
            dialog.show()
            try:
                visit(dialog, captured)
            finally:
                if dialog.isVisible() and dialog.result() == 0:
                    dialog.reject()
            return dialog.result()

        with patch.object(ChangeAppDialog, "exec", interact), \
                patch.object(QMessageBox, "information") as prompt:
            self.window.change_app_button.click()
            self.app.processEvents()
        captured["prompt"] = prompt
        return captured

    def test_rename_keeps_the_same_app_and_program(self):
        """Renaming Cursor (User) to Cursor keeps the ID, executable, and shortcuts.

        Matching still uses Cursor.exe. Only the catalog label changes, and the
        success message says the shortcuts still match that program.
        """
        self.select_app("cursor")
        self.assertTrue(self.window.change_app_button.isVisible())

        def visit(dialog, captured):
            self.assertEqual(dialog.name_edit.text(), "Cursor (User)")
            self.assertIn(self.cursor_path, dialog.executable_label.text())
            dialog.name_edit.setText("Cursor")
            dialog.save()
            captured["accepted"] = dialog.result() == QDialog.Accepted

        captured = self.change_app(visit)
        stored = self.apps_by_id()
        self.assertTrue(captured["accepted"])
        self.assertEqual(stored["cursor"].name, "Cursor")
        self.assertEqual(stored["cursor"].executable, self.cursor_path)
        self.assertTrue(stored["cursor"].user_named)
        self.assertEqual(self.shortcut("cursor-chat").app_id, "cursor")
        self.assertEqual(self.window.apps["cursor"].name, "Cursor")
        self.assertEqual(self.window.app_title.full_text, "Cursor")
        self.assertTrue(matches_application(stored["cursor"], self.cursor_path))
        self.assertEqual(
            self.window.status.text(),
            "Saved “Cursor”. Shortcuts still match Cursor.exe.")
        captured["prompt"].assert_called_once()

    def test_matching_name_binds_a_pathless_app(self):
        """Typing Cursor (User) on Grok Build moves those shortcuts onto Cursor.exe.

        The pathless Grok Build record is removed. The surviving Cursor app now
        owns both catalogs, and matching uses the Cursor executable.
        """
        self.select_app("grok")

        def visit(dialog, captured):
            self.assertEqual(dialog.executable_label.text(), "Current program: No program file")
            dialog.name_edit.setText("Cursor (User)")
            dialog.save()
            captured["bind_id"] = dialog.chosen_app_id

        captured = self.change_app(visit)
        stored = self.apps_by_id()
        self.assertEqual(captured["bind_id"], "cursor")
        self.assertNotIn("grok", stored)
        self.assertEqual(stored["cursor"].executable, self.cursor_path)
        self.assertEqual(self.shortcut("grok-find").app_id, "cursor")
        self.assertEqual(self.window.active_app, "cursor")
        self.assertTrue(matches_application(stored["cursor"], self.cursor_path))
        self.assertEqual(
            self.window.status.text(),
            "Linked “Cursor (User)” to Cursor.exe. Use a shortcut in that program to confirm registration.")

    def test_blank_or_reserved_name_is_rejected(self):
        """An empty name or System Wide leaves the dialog open and writes nothing.

        The current Grok Build record, its blank executable, and its shortcuts
        stay exactly as they were.
        """
        self.select_app("grok")
        before = self.apps_by_id()["grok"]

        def visit(dialog, captured):
            dialog.name_edit.setText("   ")
            dialog.save()
            captured["blank_open"] = dialog.isVisible()
            captured["blank_error"] = dialog.error.text()
            dialog.name_edit.setText("System Wide")
            dialog.save()
            captured["reserved_open"] = dialog.isVisible()
            captured["reserved_error"] = dialog.error.text()
            captured["accepted"] = dialog.result() == QDialog.Accepted

        captured = self.change_app(visit)
        stored = self.apps_by_id()["grok"]
        self.assertFalse(captured["accepted"])
        self.assertTrue(captured["blank_open"])
        self.assertEqual(captured["blank_error"], "Enter an application name.")
        self.assertTrue(captured["reserved_open"])
        self.assertEqual(captured["reserved_error"], "That name is reserved.")
        self.assertEqual(stored, before)
        self.assertEqual(self.shortcut("grok-find").app_id, "grok")
        captured["prompt"].assert_not_called()

    def test_matching_pathless_app_asks_to_browse(self):
        """A typed name that belongs to another pathless app cannot rebind.

        Loose Notes has no program file, so Change app stays open and asks the
        user to browse. Grok Build remains unbound.
        """
        self.select_app("grok")

        def visit(dialog, captured):
            dialog.name_edit.setText("Loose Notes")
            dialog.save()
            captured["open"] = dialog.isVisible()
            captured["error"] = dialog.error.text()
            captured["accepted"] = dialog.result() == QDialog.Accepted

        captured = self.change_app(visit)
        stored = self.apps_by_id()
        self.assertFalse(captured["accepted"])
        self.assertTrue(captured["open"])
        self.assertEqual(
            captured["error"],
            "“Loose Notes” has no program file. Browse for the program instead.")
        self.assertEqual(stored["grok"].executable, "")
        self.assertEqual(self.shortcut("grok-find").app_id, "grok")
        self.assertIn("notes", stored)

    def test_user_chosen_name_survives_discovery(self):
        """A later scan must not restore Cursor (User) after the user chose Cursor.

        Discovery may still refresh the executable spelling or icon. The stored
        name and user_named flag stay on the corrected application.
        """
        self.select_app("cursor")

        def visit(dialog, captured):
            dialog.name_edit.setText("Cursor")
            dialog.save()

        self.change_app(visit)
        icon_path = self.touch("Cursor.ico")
        rescanned = Application("cursor", "Cursor (User)", self.cursor_path, icon_path)
        self.window.on_discovered([rescanned, self.grok, self.pathless])
        self.app.processEvents()
        stored = self.apps_by_id()["cursor"]
        self.assertEqual(stored.name, "Cursor")
        self.assertTrue(stored.user_named)
        self.assertEqual(stored.icon_path, icon_path)
        self.assertEqual(self.window.apps["cursor"].name, "Cursor")
        self.assertEqual(self.shortcut("cursor-chat").app_id, "cursor")

    def test_browse_merge_keeps_destination_conflict_and_usage(self):
        """Browsing Grok Build to Cursor.exe merges onto the existing Cursor app.

        The destination Open chat row stays. Usage from the discarded Grok row
        is added to it. The nonconflicting Find in files shortcut moves over.
        """
        self.select_app("grok")

        def visit(dialog, captured):
            with patch.object(QFileDialog, "getOpenFileName", return_value=(self.cursor_path, "")):
                dialog.browse_button.click()
            captured["program"] = dialog.executable_label.text()
            dialog.save()
            captured["executable"] = dialog.chosen_executable

        captured = self.change_app(visit)
        stored = self.apps_by_id()
        kept = self.shortcut("cursor-chat")
        moved = self.shortcut("grok-find")
        remaining_ids = {row.id for row in self.store.shortcuts(include_references=True)}
        self.assertEqual(captured["executable"], self.cursor_path)
        self.assertIn(self.cursor_path, captured["program"])
        self.assertNotIn("grok", stored)
        self.assertEqual(kept.app_id, "cursor")
        self.assertEqual(kept.action, "Open chat")
        self.assertEqual(kept.uses, 2)
        self.assertEqual(moved.app_id, "cursor")
        self.assertNotIn("grok-chat", remaining_ids)
        self.assertEqual(
            dict(self.store.db.execute(
                "SELECT day, uses FROM shortcut_usage WHERE shortcut_id='cursor-chat'")),
            {"2026-12-01": 1, "2026-12-02": 1})
        self.assertEqual(stored["cursor"].name, "Grok Build")
        self.assertTrue(stored["cursor"].user_named)
        self.assertEqual(
            self.window.status.text(),
            "Linked “Grok Build” to Cursor.exe. Use a shortcut in that program to confirm registration.")

    def test_cancel_and_hidden_change_app_leave_the_catalog_alone(self):
        """Cancel discards a typed name. System Wide and Show all hide the button.

        The Grok Build name and blank executable stay unchanged after Cancel.
        """
        self.select_app("grok")
        self.assertTrue(self.window.change_app_button.isVisible())

        def visit(dialog, captured):
            dialog.name_edit.setText("Cursor")
            dialog.reject()
            captured["accepted"] = dialog.result() == QDialog.Accepted

        captured = self.change_app(visit)
        self.assertFalse(captured["accepted"])
        self.assertEqual(self.apps_by_id()["grok"].name, "Grok Build")
        self.assertEqual(self.apps_by_id()["grok"].executable, "")
        captured["prompt"].assert_not_called()

        self.select_app(SYSTEM)
        self.assertFalse(self.window.change_app_button.isVisible())
        self.window.show_all_apps()
        self.app.processEvents()
        self.assertFalse(self.window.change_app_button.isVisible())
        self.assertEqual(self.apps_by_id()["grok"].name, "Grok Build")


if __name__ == "__main__":
    unittest.main()
