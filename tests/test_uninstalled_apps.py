"""Remove an application when its executable file is gone.

These checks drive on_discovered with disposable stores. They do not read the
live registry or start a keyboard hook. A real temporary file means the
program is still installed. A path that was never created means it was removed.
"""
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from clickless.storage import SYSTEM, Application, Shortcut, Store
from clickless.ui import MainWindow
from clickless.windows import app_from_path


class UninstalledAppTests(unittest.TestCase):
    """Approved checks for removing an application whose file is gone."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store(self.root / "shortcuts.sqlite3")
        self.kept_path = self.touch("kept.exe")
        self.kept = Application("kept", "Kept", self.kept_path, self.kept_path)
        self.gone = Application("gone", "Gone App", str(self.root / "gone.exe"), str(self.root / "gone.exe"))
        self.store.upsert_apps([self.kept, self.gone])
        self.store.save(Shortcut("kept-shortcut", "kept", (17, 75), "Keep me", "Editing"))
        self.store.save(Shortcut("gone-shortcut", "gone", (17, 87), "Close tab", "Tab Management",
                                 priority=8, favorite=True))
        self.store.increment("gone-shortcut", date(2026, 6, 1))
        settings = self.store.get_settings()
        settings["apps"] = ["kept", "gone"]
        self.store.save_settings(settings)
        self.store.save_app_order(["gone", "kept"])
        self.window = MainWindow(self.store, monitor=False, discover=False)
        self.addCleanup(self.window.close)
        confirm = patch.object(self.window, "confirm_remove_uninstalled_apps", return_value=True)
        confirm.start()
        self.addCleanup(confirm.stop)

    def touch(self, name):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        return str(path)

    def test_missing_executable_removes_the_app_and_its_shortcuts(self):
        """A reload that does not mention the app still removes it when the file is gone.

        Kept stays, with its shortcut. Gone loses its shortcut, usage, category,
        practice selection, and sidebar order.
        """
        self.window._manual_reload = True
        self.window.on_discovered([self.kept])
        stored = {app.id: app for app in self.store.applications()}
        self.assertIn("kept", stored)
        self.assertNotIn("gone", stored)
        self.assertNotIn(SYSTEM, {"gone"})
        shortcuts = {row.id: row for row in self.store.shortcuts(include_references=True)}
        self.assertIn("kept-shortcut", shortcuts)
        self.assertNotIn("gone-shortcut", shortcuts)
        self.assertEqual(self.store.categories("gone"), [])
        self.assertEqual(dict(self.store.db.execute(
            "SELECT day, uses FROM shortcut_usage WHERE shortcut_id='gone-shortcut'")), {})
        self.assertEqual(self.store.get_settings()["apps"], ["kept"])
        self.assertEqual(self.store.app_order(), ["kept"])
        self.assertNotIn("gone", self.window.apps)
        self.assertNotIn("gone-shortcut", {row.id for row in self.window.shortcuts})
        self.assertEqual(self.window.status.text(), "Removed 1 uninstalled application")

    def test_omitted_app_stays_while_its_file_exists(self):
        """A scan that skips an installed program must not treat that as an uninstall."""
        also_path = self.touch("also.exe")
        also = Application("also", "Also", also_path, also_path)
        self.store.upsert_apps([also])
        self.store.save(Shortcut("also-shortcut", "also", (17, 78), "Also action", "Notes"))
        self.window.apps = {app.id: app for app in self.store.applications()}
        self.window.on_discovered([self.kept])
        stored = {app.id: app for app in self.store.applications()}
        self.assertIn("also", stored)
        self.assertIn("kept", stored)
        self.assertNotIn("gone", stored)
        shortcut_ids = {row.id for row in self.store.shortcuts()}
        self.assertIn("also-shortcut", shortcut_ids)
        self.assertIn("kept-shortcut", shortcut_ids)
        self.assertNotIn("gone-shortcut", shortcut_ids)

    def test_blank_executable_and_system_wide_stay(self):
        """An imported app with no executable, and System Wide, are not uninstalls."""
        imported = Application("imported", "Imported Notes", "", "")
        self.store.upsert_apps([imported])
        self.store.save(Shortcut("imported-shortcut", "imported", (17, 78), "New note", "Notes"))
        self.window.apps = {app.id: app for app in self.store.applications()}
        self.window.on_discovered([])
        stored = {app.id: app for app in self.store.applications()}
        self.assertIn(SYSTEM, stored)
        self.assertIn("imported", stored)
        self.assertIn("kept", stored)
        self.assertNotIn("gone", stored)
        self.assertIn("imported-shortcut", {row.id for row in self.store.shortcuts()})

    def test_newer_version_keeps_shortcuts_when_the_old_file_is_gone(self):
        """The old path is removed only after its shortcuts move to the newer file."""
        new_path = self.root / "2.0" / "firefox.exe"
        new_path.parent.mkdir()
        new_path.write_bytes(b"")
        old = app_from_path(str(self.root / "1.0" / "firefox.exe"), "Spaceship Mail")
        newer = app_from_path(str(new_path), "Mozilla Firefox (x64 en-US)")
        self.store.upsert_apps([old])
        self.store.save(Shortcut("close-tab", old.id, (17, 87), "Close tab", "Tab Management",
                                 priority=8, favorite=True))
        self.store.increment("close-tab", date(2026, 6, 2))
        settings = self.store.get_settings()
        settings["apps"] = [old.id]
        self.store.save_settings(settings)
        self.window.apps = {app.id: app for app in self.store.applications()}

        def identity(app):
            version = (1,) if "\\1.0\\" in app.executable else (2,)
            return ("firefox", (True, version, app.id))

        with patch("clickless.windows.product_version", side_effect=identity):
            self.window.on_discovered([newer])
        stored = {app.id: app for app in self.store.applications()}
        self.assertNotIn(old.id, stored)
        self.assertIn(newer.id, stored)
        shortcut = next(row for row in self.store.shortcuts(include_references=True) if row.id == "close-tab")
        self.assertEqual(shortcut.app_id, newer.id)
        self.assertEqual(shortcut.category, "Tab Management")
        self.assertEqual(shortcut.priority, 8)
        self.assertTrue(shortcut.favorite)
        self.assertEqual(shortcut.uses, 1)
        self.assertEqual(self.store.get_settings()["apps"], [newer.id])
        self.assertIn(newer.id, self.window.apps)

    def test_training_stops_for_the_removed_app_only(self):
        """An open training session on the missing app stops. The kept app remains trainable."""
        self.window.training_app = "gone"
        self.window.observer.training = True
        self.window.train_button.setText("Stop Training")
        self.window.on_discovered([self.kept])
        self.assertIsNone(self.window.training_app)
        self.assertFalse(self.window.observer.training)
        self.assertEqual(self.window.train_button.text(), "Train now")
        self.assertTrue(self.window.training_candidates("kept"))
        self.assertFalse(self.window.training_candidates("gone"))
