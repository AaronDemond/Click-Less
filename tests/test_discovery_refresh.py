"""Discovery refresh for same-ID metadata, new IDs, and incomplete scans.

These checks drive MainWindow.on_discovered with disposable stores and explicit
Application records. They do not start a live Windows scan, keyboard monitoring,
or the packaged executable. App IDs stay path-based: a same-ID result updates
stored fields, and only a new ID is treated as a new app or version.
"""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from clickless.storage import SYSTEM, Application, Shortcut, Store
from clickless.ui import MainWindow
from clickless.windows import app_from_path


class DiscoveryRefreshTests(unittest.TestCase):
    """Approved discovery-refresh checks against an offscreen main window."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.editor_path = self.touch("editor.exe")
        self.notes_path = self.touch("notes.exe")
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
        """An installed app is a real file. A missing file is treated as uninstalled."""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        return str(path)

    def close_window(self):
        """Close the window so it can release the store it owns."""
        self.window.close()
        self.app.processEvents()

    def apps_by_id(self):
        return {app.id: app for app in self.store.applications()}

    def discover(self, apps):
        """Apply a mocked scan result through the same UI entry point as discovery."""
        remapped = self.window.on_discovered(apps)
        self.app.processEvents()
        return remapped or {}

    def test_same_id_updates_name_and_icon_without_moving_shortcuts(self):
        """A same-path rescan can rename an app and replace its icon.

        The stored ID must stay the same so existing shortcuts remain attached
        to that application. Only the display name and icon path should change.
        """
        icon_path = self.touch("editor.ico")
        updated = Application("editor", "Editor Plus", self.editor_path, icon_path)
        self.discover([updated, self.notes])
        stored = self.apps_by_id()
        self.assertEqual(set(stored) - {SYSTEM}, {"editor", "notes"})
        self.assertEqual(stored["editor"].name, "Editor Plus")
        self.assertEqual(stored["editor"].icon_path, icon_path)
        self.assertEqual(stored["editor"].executable, self.editor_path)
        shortcut = next(row for row in self.store.shortcuts() if row.id == "save-doc")
        self.assertEqual(shortcut.app_id, "editor")
        self.assertEqual(self.window.apps["editor"].name, "Editor Plus")

    def test_scan_with_no_new_ids_still_writes_metadata(self):
        """A scan whose IDs are already known must still refresh stored fields.

        The older discovery path returned as soon as the ID set was unchanged.
        This check seeds that same-ID snapshot, then sends a renamed result and
        expects the database and picker cache to keep the new name.
        """
        self.window.discovered_ids = frozenset({"editor", "notes"})
        renamed = Application("editor", "Renamed Editor", self.editor_path, self.editor_path)
        self.discover([renamed, self.notes])
        stored = self.apps_by_id()
        self.assertEqual(stored["editor"].id, "editor")
        self.assertEqual(stored["editor"].name, "Renamed Editor")
        self.assertEqual(self.window.app_combo.itemText(self.window.app_combo.findData("editor")),
                         "Renamed Editor")

    def test_same_path_spelling_change_keeps_one_app_id(self):
        """Different casing of the same executable is still one application.

        Path-based IDs ignore case, so a respelling must update the stored
        executable text in place. It must not insert a second app row or send
        the catalog through version merge.
        """
        case_path = self.touch("Case/Editor.exe")
        original = app_from_path(case_path, "Case Editor")
        respell = app_from_path(case_path[:1].lower() + case_path[1:].replace("Case", "case").replace("Editor.exe", "editor.exe"), "Case Editor")
        self.assertEqual(original.id, respell.id)
        self.assertNotEqual(original.executable, respell.executable)
        self.store.upsert_apps([original])
        self.window.apps = {app.id: app for app in self.store.applications()}
        remapped = self.discover([respell, self.editor, self.notes])
        stored = self.apps_by_id()
        matching = [app for app in stored.values() if app.id == original.id]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0].executable, respell.executable)
        self.assertEqual(remapped, {})
        self.assertNotIn(original.id, remapped)

    def test_new_path_inserts_id_and_still_runs_merge(self):
        """A newly seen executable ID is inserted, then existing merge still runs.

        The two Studio paths are new IDs for a related launcher and client.
        Discovery should persist them first, then collapse that pair through
        the current related-app merge instead of leaving both catalogs.
        """
        client = Application("client", "Studio", self.touch("studio.exe"), self.touch("studio.exe"))
        launcher_path = self.touch("studio_launcher.exe")
        launcher = Application("launcher", "Studio", launcher_path, launcher_path)
        remapped = self.discover([self.editor, self.notes, client, launcher])
        stored = self.apps_by_id()
        studio = [app for app in stored.values() if app.name == "Studio"]
        self.assertEqual(len(studio), 1)
        self.assertEqual(len(remapped), 1)
        survivor = next(iter(remapped.values()))
        self.assertEqual(studio[0].id, survivor)
        self.assertIn("editor", stored)
        self.assertIn("notes", stored)

    def test_empty_or_partial_scan_keeps_stored_apps(self):
        """Missing scan results must not delete applications already in the store.

        An empty result leaves every stored app untouched while its executable
        file is still on disk. A partial result may refresh the apps it returned,
        but an omitted app and its shortcuts stay.
        """
        before = self.apps_by_id()
        self.discover([])
        self.assertEqual(self.apps_by_id(), before)
        renamed_editor = Application("editor", "Partial Editor", self.editor_path, self.editor_path)
        self.discover([renamed_editor])
        stored = self.apps_by_id()
        self.assertEqual(stored["editor"].name, "Partial Editor")
        self.assertEqual(stored["notes"], before["notes"])
        shortcut = next(row for row in self.store.shortcuts() if row.id == "save-doc")
        self.assertEqual(shortcut.app_id, "editor")
        self.assertIn("notes", self.window.apps)


if __name__ == "__main__":
    unittest.main()
