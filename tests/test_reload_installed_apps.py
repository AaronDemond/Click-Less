"""Settings reload of installed applications.

These checks open the real Settings dialog with a temporary store. The scan is
mocked, so they do not read the Windows registry, start menu, or keyboard hook.
"""
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QPushButton

from clickless.storage import SYSTEM, Application, Shortcut, Store
from clickless.ui import MainWindow


NOTICE = "Click Less is not running as administrator. Some applications may not be visible."


class ReloadInstalledAppsTests(unittest.TestCase):
    """Approved Settings checks for reloading the installed-application list."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.editor_path = self.touch("editor.exe")
        self.notes_path = self.touch("notes.exe")
        self.paint_path = self.touch("mspaint.exe")
        self.calc_path = self.touch("calc.exe")
        self.store = Store(self.root / "shortcuts.sqlite3")
        self.editor = Application("editor", "Test Editor", self.editor_path, self.editor_path)
        self.notes = Application("notes", "Notes", self.notes_path, self.notes_path)
        self.store.upsert_apps([self.editor, self.notes])
        self.store.save(Shortcut("save-doc", "editor", (17, 83), "Save document"))
        self.window = MainWindow(self.store, monitor=False, discover=False)
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.close_window)

    def touch(self, name):
        path = self.root / name
        path.write_bytes(b"")
        return str(path)

    def close_window(self):
        """Close the window so it can release the store it owns."""
        self.window.close()
        self.app.processEvents()

    def stored_by_id(self):
        return {app.id: app for app in self.store.applications()}

    def combo_names(self):
        combo = self.window.app_combo
        return [combo.itemText(index) for index in range(combo.count())]

    def wait_until(self, predicate, timeout=3):
        """Pump Qt events until the scan signal has been applied."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return
            time.sleep(0.01)
        self.fail("timed out waiting for the reload to finish")

    def open_settings(self, visit):
        """Run visit against the real Settings dialog, then close it."""
        def interact(dialog):
            dialog.show()
            try:
                visit(dialog)
            finally:
                if dialog.isVisible():
                    dialog.reject()
            return dialog.result()

        with patch.object(QDialog, "exec", interact):
            self.window.practice_dialog()

    def reload_status(self, dialog):
        return next(label for label in dialog.findChildren(QLabel)
                    if label.accessibleName() == "Reload status")

    def reload_from_settings(self, apps, during=None):
        """Click Reload and hold the mocked scan until during has looked at it."""
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)
        calls = []

        def scan():
            calls.append(1)
            started.set()
            release.wait(3)
            return list(apps)

        captured = {}

        def visit(dialog):
            button = dialog.findChild(QPushButton, "reloadInstalledApps")
            status = self.reload_status(dialog)
            captured.update(button=button, status=status, calls=calls)
            with patch("clickless.ui.discover_applications", side_effect=scan):
                button.click()
                self.assertTrue(started.wait(2), "the reload scan did not start")
                if during:
                    during(dialog, button, status, calls)
                release.set()
                self.wait_until(lambda: not self.window.discovering)

        self.open_settings(visit)
        return captured

    def test_reload_adds_a_newly_found_application(self):
        """Reload once, show that the scan is running, then add only the new app.

        The existing editor shortcut stays on Test Editor. The application picker
        lists Paint, and the reload button is ready to use again.
        """
        paint = Application("paint", "Paint", self.paint_path, self.paint_path)

        def during(dialog, button, status, calls):
            self.assertEqual(calls, [1])
            self.assertTrue(button.isEnabled())
            self.assertEqual(button.text(), "Reload installed applications")
            self.assertEqual(status.text(), "Reloading installed applications…")
            self.assertTrue(status.isVisible())
            self.assertEqual(self.window.status.text(), "Reloading installed applications…")

        captured = self.reload_from_settings([self.editor, self.notes, paint], during)
        stored = self.stored_by_id()
        self.assertEqual(set(stored), {SYSTEM, "editor", "notes", "paint"})
        self.assertEqual(stored["paint"].executable, self.paint_path)
        self.assertIn("Paint", self.combo_names())
        shortcut = next(row for row in self.store.shortcuts() if row.id == "save-doc")
        self.assertEqual(shortcut.app_id, "editor")
        self.assertEqual(captured["status"].text(), "3 applications found.")
        self.assertTrue(captured["button"].isEnabled())
        self.assertEqual(captured["calls"], [1])

    def test_administrator_notice_follows_elevation(self):
        """A normal process shows the visibility notice. An elevated one hides it.

        Hiding the notice must still leave Reload able to add an application.
        """
        def notice(dialog):
            note = dialog.findChild(QLabel, "adminVisibilityNote")
            self.assertIsNotNone(note)
            self.assertEqual(note.text(), NOTICE)

        with patch("clickless.ui.running_as_administrator", return_value=False):
            self.open_settings(notice)

        calc = Application("calc", "Calculator", self.calc_path, self.calc_path)

        def during(dialog, button, status, calls):
            self.assertIsNone(dialog.findChild(QLabel, "adminVisibilityNote"))
            self.assertEqual(calls, [1])
            self.assertEqual(status.text(), "Reloading installed applications…")

        with patch("clickless.ui.running_as_administrator", return_value=True):
            captured = self.reload_from_settings([self.editor, self.notes, calc], during)
        self.assertEqual(set(self.stored_by_id()), {SYSTEM, "editor", "notes", "calc"})
        self.assertIn("Calculator", self.combo_names())
        self.assertEqual(captured["status"].text(), "3 applications found.")
        self.assertTrue(captured["button"].isEnabled())

    def test_second_reload_waits_for_the_scan(self):
        """A second click while the first scan is running must not start another.

        Settings reports that a reload is already in progress, and the first
        result is still the one that gets saved.
        """
        paint = Application("paint", "Paint", self.paint_path, self.paint_path)

        def during(dialog, button, status, calls):
            button.click()
            self.assertEqual(calls, [1])
            self.assertEqual(status.text(), "A reload is already in progress.")
            self.assertEqual(self.window.status.text(), "A reload is already in progress")

        captured = self.reload_from_settings([self.editor, self.notes, paint], during)
        self.assertEqual(captured["calls"], [1])
        self.assertIn("paint", self.stored_by_id())
        self.assertNotIn("calc", self.stored_by_id())
        self.assertEqual(captured["status"].text(), "3 applications found.")

    def test_unchanged_reload_keeps_stored_applications(self):
        """A scan that matches the stored apps removes nothing and says so.

        Test Editor, Notes, and the saved shortcut stay as they were.
        """
        before = self.stored_by_id()
        captured = self.reload_from_settings([self.editor, self.notes])
        self.assertEqual(self.stored_by_id(), before)
        shortcut = next(row for row in self.store.shortcuts() if row.id == "save-doc")
        self.assertEqual(shortcut.app_id, "editor")
        self.assertEqual(captured["status"].text(), "Installed applications are already up to date.")
        self.assertEqual(self.window.status.text(), "Installed applications are already up to date")
        self.assertTrue(captured["button"].isEnabled())
        self.assertEqual(captured["calls"], [1])

    def test_closing_settings_during_reload_leaves_the_dialog_alone(self):
        """Closing Settings before the scan finishes still saves the new app.

        The closed dialog keeps the in-progress text. The finished scan does not
        write into it, and the main window reports the completed result.
        """
        paint = Application("paint", "Paint", self.paint_path, self.paint_path)
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)
        held = {}

        def scan():
            started.set()
            release.wait(3)
            return [self.editor, self.notes, paint]

        def visit(dialog):
            button = dialog.findChild(QPushButton, "reloadInstalledApps")
            status = self.reload_status(dialog)
            held.update(button=button, status=status)
            button.click()
            self.assertTrue(started.wait(2), "the reload scan did not start")
            self.assertEqual(status.text(), "Reloading installed applications…")
            dialog.reject()
            self.assertIsNone(self.window._reload_status)

        with patch("clickless.ui.discover_applications", side_effect=scan):
            self.open_settings(visit)
            self.assertFalse(held["button"].isVisible())
            release.set()
            self.wait_until(lambda: "paint" in self.stored_by_id())

        stored = self.stored_by_id()
        self.assertEqual(set(stored), {SYSTEM, "editor", "notes", "paint"})
        shortcut = next(row for row in self.store.shortcuts() if row.id == "save-doc")
        self.assertEqual(shortcut.app_id, "editor")
        self.assertEqual(held["status"].text(), "Reloading installed applications…")
        self.assertFalse(self.window.discovering)
        self.assertIsNone(self.window._reload_status)
        self.assertIn("3 applications found", self.window.status.text())
