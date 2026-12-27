"""Ask before deleting catalog apps whose program files are missing.

These checks drive MainWindow.on_discovered and the real confirmation helper
against disposable stores. They do not read the live registry, open the user's
catalog, or start a keyboard hook. A created temporary file means the program
is still installed. A path that was never created means the file is missing.
"""
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QMessageBox

from clickless.storage import SYSTEM, Application, Shortcut, Store
from clickless.trainer import Prompt
from clickless.ui import MainWindow


class UninstalledAppConfirmationTests(unittest.TestCase):
    """Approved checks for confirming removal of apps with missing program files."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store(self.root / "shortcuts.sqlite3")
        self.addCleanup(self.store.close)
        self.kept_path = self.touch("kept.exe")
        self.kept = Application("kept", "Kept", self.kept_path, self.kept_path)
        self.gone_path = str(self.root / "gone.exe")
        self.gone = Application("gone", "Gone App", self.gone_path, self.gone_path)
        self.store.upsert_apps([self.kept, self.gone])
        self.store.save(Shortcut("kept-shortcut", "kept", (17, 75), "Keep me", "Editing"))
        self.gone_shortcut = Shortcut(
            "gone-shortcut", "gone", (17, 87), "Close tab", "Tab Management",
            priority=8, favorite=True)
        self.store.save(self.gone_shortcut)
        self.store.increment("gone-shortcut", date(2026, 6, 1))
        settings = self.store.get_settings()
        settings["apps"] = ["kept", "gone"]
        self.store.save_settings(settings)
        self.store.save_app_order(["gone", "kept"])
        self.window = MainWindow(self.store, monitor=False, discover=False)
        self.addCleanup(self.window.close)

    def touch(self, name):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        return str(path)

    def answer_confirmation(self, answer):
        """Drive the real Yes/No box and record the title, text, and default button."""
        captured = {}

        def execute(box):
            captured["title"] = box.windowTitle()
            captured["text"] = box.text()
            captured["default"] = box.defaultButton()
            captured["shown"] = True
            return answer

        patcher = patch.object(QMessageBox, "exec", execute)
        patcher.start()
        self.addCleanup(patcher.stop)
        captured["shown"] = False
        return captured

    def stored_apps(self):
        return {app.id: app for app in self.store.applications()}

    def test_confirming_yes_removes_the_missing_app_and_its_history(self):
        """Yes still permanently deletes the missing app after the user agrees.

        The confirmation must name Gone App and its missing path, default to No,
        and warn that an unplugged drive can look like an uninstall. After Yes,
        Gone loses its shortcut, usage, practice selection, and sidebar order.
        Kept stays.
        """
        captured = self.answer_confirmation(QMessageBox.Yes)
        self.window.on_discovered([self.kept])

        self.assertTrue(captured["shown"])
        self.assertEqual(captured["title"], "Remove uninstalled applications")
        self.assertIn("Gone App", captured["text"])
        self.assertIn(self.gone_path, captured["text"])
        self.assertIn("permanently delete its shortcuts and practice history", captured["text"])
        self.assertIn("unplugged drive or a moved program", captured["text"])
        self.assertIn("No", captured["default"].text())

        stored = self.stored_apps()
        self.assertIn("kept", stored)
        self.assertNotIn("gone", stored)
        shortcut_ids = {row.id for row in self.store.shortcuts(include_references=True)}
        self.assertIn("kept-shortcut", shortcut_ids)
        self.assertNotIn("gone-shortcut", shortcut_ids)
        self.assertEqual(dict(self.store.db.execute(
            "SELECT day, uses FROM shortcut_usage WHERE shortcut_id='gone-shortcut'")), {})
        self.assertEqual(self.store.get_settings()["apps"], ["kept"])
        self.assertEqual(self.store.app_order(), ["kept"])
        self.assertEqual(self.window.status.text(), "Removed 1 uninstalled application")

    def test_declining_keeps_the_missing_app_and_its_history(self):
        """No leaves the missing app, shortcut, usage, and practice selection in place.

        An unplugged drive must not lose catalog data just because discovery ran.
        """
        captured = self.answer_confirmation(QMessageBox.No)
        self.window._manual_reload = True
        self.window.on_discovered([self.kept])

        self.assertTrue(captured["shown"])
        stored = self.stored_apps()
        self.assertIn("gone", stored)
        self.assertIn("kept", stored)
        shortcut = next(row for row in self.store.shortcuts() if row.id == "gone-shortcut")
        self.assertEqual(shortcut.app_id, "gone")
        self.assertEqual(shortcut.uses, 1)
        self.assertEqual(dict(self.store.db.execute(
            "SELECT day, uses FROM shortcut_usage WHERE shortcut_id='gone-shortcut'")),
            {"2026-06-01": 1})
        self.assertEqual(self.store.get_settings()["apps"], ["kept", "gone"])
        self.assertEqual(self.store.app_order(), ["gone", "kept"])
        self.assertEqual(self.window.status.text(),
                         "Kept applications whose program files are missing")

    def test_no_confirmation_when_every_program_file_still_exists(self):
        """A scan that omits an installed app must not ask to delete anything.

        Also stays on disk, so omitting it from the scan is not an uninstall.
        Gone is removed from this fixture so the only question would be a false
        uninstall of a still-present file.
        """
        self.store.remove_uninstalled_apps()
        also_path = self.touch("also.exe")
        also = Application("also", "Also", also_path, also_path)
        self.store.upsert_apps([also])
        self.store.save(Shortcut("also-shortcut", "also", (17, 78), "Also action", "Notes"))
        self.window.apps = {app.id: app for app in self.store.applications()}
        captured = self.answer_confirmation(QMessageBox.Yes)

        self.window.on_discovered([self.kept])

        self.assertFalse(captured["shown"])
        stored = self.stored_apps()
        self.assertIn("also", stored)
        self.assertIn("kept", stored)
        self.assertIn("also-shortcut", {row.id for row in self.store.shortcuts()})

    def test_declining_leaves_training_on_the_missing_app_open(self):
        """No must not stop Train just because the program file is missing.

        The session and pending prompt stay until the user agrees to delete the
        app. Declining is the safe answer for a moved or unplugged program.
        """
        self.window.training_app = "gone"
        self.window.observer.training = True
        self.window.train_button.setText("Stop Training")
        self.window.trainer.pending = Prompt(
            self.gone_shortcut, self.gone_path, 0.0, 30.0)
        captured = self.answer_confirmation(QMessageBox.No)

        self.window.on_discovered([self.kept])

        self.assertTrue(captured["shown"])
        self.assertEqual(self.window.training_app, "gone")
        self.assertTrue(self.window.observer.training)
        self.assertEqual(self.window.train_button.text(), "Stop Training")
        self.assertIsNotNone(self.window.trainer.pending)
        self.assertEqual(self.window.trainer.pending.shortcut.id, "gone-shortcut")
        self.assertIn("gone", self.stored_apps())

    def test_declining_keeps_two_missing_apps_named_in_the_confirmation(self):
        """Two missing program files produce one confirmation that names both apps.

        Declining keeps both apps and both shortcuts. The dialog must list each
        name and path so the user can see an unplugged drive is involved.
        """
        other_path = str(self.root / "other.exe")
        other = Application("other", "Other App", other_path, other_path)
        self.store.upsert_apps([other])
        self.store.save(Shortcut("other-shortcut", "other", (17, 79), "Other action", "Notes"))
        self.window.apps = {app.id: app for app in self.store.applications()}
        captured = self.answer_confirmation(QMessageBox.No)

        self.window.on_discovered([self.kept])

        self.assertTrue(captured["shown"])
        self.assertIn("Gone App", captured["text"])
        self.assertIn("Other App", captured["text"])
        self.assertIn(self.gone_path, captured["text"])
        self.assertIn(other_path, captured["text"])
        self.assertIn("these applications", captured["text"])
        stored = self.stored_apps()
        self.assertIn("gone", stored)
        self.assertIn("other", stored)
        shortcut_ids = {row.id for row in self.store.shortcuts()}
        self.assertIn("gone-shortcut", shortcut_ids)
        self.assertIn("other-shortcut", shortcut_ids)

    def test_system_wide_and_blank_executable_do_not_trigger_confirmation(self):
        """System Wide and an imported app with no path are not missing programs.

        After the genuinely missing Gone App is removed from this fixture, a
        scan must not open the confirmation for those pathless records.
        """
        self.store.remove_uninstalled_apps()
        imported = Application("imported", "Imported Notes", "", "")
        self.store.upsert_apps([imported])
        self.store.save(Shortcut("imported-shortcut", "imported", (17, 78), "New note", "Notes"))
        self.window.apps = {app.id: app for app in self.store.applications()}
        captured = self.answer_confirmation(QMessageBox.Yes)

        self.window.on_discovered([])

        self.assertFalse(captured["shown"])
        stored = self.stored_apps()
        self.assertIn(SYSTEM, stored)
        self.assertIn("imported", stored)
        self.assertIn("kept", stored)
        self.assertIn("imported-shortcut", {row.id for row in self.store.shortcuts()})

    def test_practice_trials_are_deleted_only_after_confirmation(self):
        """Score V1 trials for the missing app follow the same Yes or No choice.

        Yes cascades the trial away with the shortcut. No leaves the stored
        trial in place so a later reconnect still has the practice history.
        """
        self.store.record_trial(
            "gone-shortcut", "passive", "hide", 1_700_000_000_000, 1_700_000_000_400,
            "fail", 0, 400, 30)
        captured = self.answer_confirmation(QMessageBox.No)
        self.window.on_discovered([self.kept])
        self.assertTrue(captured["shown"])
        self.assertEqual(self.store.recall_score("passive", "gone-shortcut"), (0, 1))

        captured_yes = {}

        def accept(box):
            captured_yes["shown"] = True
            return QMessageBox.Yes

        with patch.object(QMessageBox, "exec", accept):
            self.window.on_discovered([self.kept])
        self.assertTrue(captured_yes["shown"])
        self.assertNotIn("gone", self.stored_apps())
        self.assertEqual(self.store.stored_trials().get("gone-shortcut"), None)


if __name__ == "__main__":
    unittest.main()
