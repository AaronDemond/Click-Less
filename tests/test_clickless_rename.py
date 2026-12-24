"""Rename contract for Click Less: data folder, env var, backups, and window title.

These checks use disposable Stores and isolated environment values. They never
open the user's live catalog or the leftover ShortcutMaster package.
"""
import os
import tempfile
import unittest
import uuid
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from clickless.backup import MARKER, TITLE, format_backup, parse_backup
from clickless.storage import Application, Shortcut, Store, data_directory
from clickless.ui import MainWindow


EDITOR = Application("editor", "Editor", r"C:\Editor\editor.exe")


class ClicklessRenameTests(unittest.TestCase):
    """Approved rename checks. Each test restores any environment it changes."""

    def restore_env(self, *names):
        """Put named environment variables back to the values seen at call time.

        Data-directory tests mutate process environment. Cleanup must run even
        when an assertion fails, so later tests and the user's session keep the
        original CLICKLESS_DATA_DIR, SHORTCUTMASTER_DATA_DIR, and LOCALAPPDATA.
        """
        snapshot = {name: os.environ.get(name) for name in names}

        def restore():
            for name, value in snapshot.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

        self.addCleanup(restore)

    def disposable_store(self):
        """Open a temporary SQLite catalog that cannot touch the live data folder."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        store = Store(Path(folder.name) / "shortcuts.sqlite3")
        self.addCleanup(store.close)
        return store

    def seed_editor(self, store):
        """Save one practice shortcut so format_backup has an application to export."""
        store.upsert_apps([EDITOR])
        shortcut = Shortcut(uuid.uuid4().hex, EDITOR.id, (17, 83), "Save")
        store.save(shortcut)
        return next(row for row in store.shortcuts() if row.id == shortcut.id)

    def test_default_data_directory_uses_clickless(self):
        """With no override, user data must live under the Clickless folder.

        The rename changed the default catalog location from ShortcutMaster to
        Clickless. If data_directory() still appended ShortcutMaster, a fresh
        launch would keep writing the old folder and the new Clickless path
        would stay empty. This test removes CLICKLESS_DATA_DIR so the fallback
        is exercised, then checks that the returned path ends with Clickless
        and is not the old ShortcutMaster folder name.
        """
        self.restore_env("CLICKLESS_DATA_DIR")
        os.environ.pop("CLICKLESS_DATA_DIR", None)

        directory = data_directory()
        expected_root = Path(os.environ.get("LOCALAPPDATA", Path.home()))

        self.assertEqual(directory, expected_root / "Clickless")
        self.assertEqual(directory.name, "Clickless")
        self.assertNotEqual(directory.name, "ShortcutMaster")
        self.assertNotIn("ShortcutMaster", directory.parts)

    def test_new_backups_round_trip_under_click_less_markers(self):
        """A Click Less export must write the new markers and restore from them.

        Import recognizes a backup by the visible title and the v2 comment
        marker. After the rename those strings are '# Click Less backup' and
        '<!-- Click Less backup v2'. This test exports a disposable catalog,
        asserts both markers, then parses and restores the same document into
        a second empty Store so the round-trip is proven with real rows.
        """
        source = self.disposable_store()
        saved = self.seed_editor(source)
        document = format_backup([EDITOR], source.shortcuts(include_references=True),
                                 source.stored_usage())

        self.assertTrue(document.startswith(TITLE + "\n"))
        self.assertIn("# Click Less backup", document)
        self.assertIn("<!-- Click Less backup v2", document)
        self.assertIn(MARKER, document)
        self.assertNotIn("ShortcutMaster backup", document)

        groups = parse_backup(document)
        self.assertIsNotNone(groups)
        destination = self.disposable_store()
        added = destination.import_backup(list(groups.values()), "clickless-backup.md")
        restored = next(row for row in destination.shortcuts() if row.action == saved.action)

        self.assertEqual(added, 1)
        self.assertEqual(restored.app_id, EDITOR.id)
        self.assertEqual(restored.keys, saved.keys)
        self.assertEqual(restored.action, "Save")

    def test_clickless_data_dir_overrides_default_folder(self):
        """CLICKLESS_DATA_DIR must send the catalog to the caller-supplied path.

        Launchers, tests, and isolated runs rely on this override instead of
        LOCALAPPDATA\\Clickless. The test points the new variable at a temporary
        directory, checks that data_directory() returns that exact path, and
        restores the previous environment afterward so the override cannot leak.
        """
        self.restore_env("CLICKLESS_DATA_DIR")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        override = Path(folder.name) / "isolated-clickless"
        os.environ["CLICKLESS_DATA_DIR"] = str(override)

        self.assertEqual(data_directory(), override)

    def test_old_shortcutmaster_data_dir_env_is_ignored(self):
        """The retired SHORTCUTMASTER_DATA_DIR name must not redirect storage.

        After the rename, only CLICKLESS_DATA_DIR is the supported override.
        Leaving the old variable able to move the catalog would silently keep
        ShortcutMaster launch scripts in control of Click Less data. This test
        sets only the old variable, clears the new one, and asserts that the
        default Clickless folder is still used. Environment is restored after.
        """
        self.restore_env("CLICKLESS_DATA_DIR", "SHORTCUTMASTER_DATA_DIR")
        os.environ.pop("CLICKLESS_DATA_DIR", None)
        os.environ["SHORTCUTMASTER_DATA_DIR"] = str(Path(tempfile.gettempdir()) / "old-shortcutmaster-override")

        directory = data_directory()
        expected = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Clickless"

        self.assertEqual(directory, expected)
        self.assertNotEqual(directory, Path(os.environ["SHORTCUTMASTER_DATA_DIR"]))
        self.assertEqual(directory.name, "Clickless")

    def test_old_shortcutmaster_backup_markers_are_not_recognized(self):
        """An old ShortcutMaster backup must not parse as a Click Less backup.

        parse_backup() returns None when the first line is not the Click Less
        title and the document also lacks '<!-- Click Less backup'. A complete
        looking export that still uses '# ShortcutMaster backup' and the old
        v2 comment therefore stays ordinary Markdown: it is not restored as a
        recognized Click Less backup. The test builds that old document from a
        real Click Less export by swapping only the rename markers.
        """
        source = self.disposable_store()
        self.seed_editor(source)
        current = format_backup([EDITOR], source.shortcuts(include_references=True),
                                source.stored_usage())
        old_document = (current
                        .replace("# Click Less backup", "# ShortcutMaster backup")
                        .replace("Use **Import** in Click Less to restore this file.",
                                 "Use **Import** in ShortcutMaster to restore this file.")
                        .replace("<!-- Click Less backup v2", "<!-- ShortcutMaster backup v2"))

        self.assertTrue(old_document.startswith("# ShortcutMaster backup\n"))
        self.assertIn("<!-- ShortcutMaster backup v2", old_document)
        self.assertNotIn("# Click Less backup", old_document)
        self.assertNotIn("<!-- Click Less backup", old_document)
        self.assertIsNone(parse_backup(old_document))

    def test_main_window_title_is_click_less(self):
        """The offscreen main window must show Click Less as its title.

        The title bar is the first user-visible rename surface. Existing UI
        fixtures construct MainWindow with a disposable Store, monitor=False,
        and discover=False under QT_QPA_PLATFORM=offscreen so the check does
        not install a keyboard hook or scan installed apps. The assertion is
        the window title itself: Click Less, not the retired ShortcutMaster name.
        """
        app = QApplication.instance() or QApplication([])
        store = self.disposable_store()
        window = MainWindow(store, monitor=False, discover=False)
        self.addCleanup(window.close)
        window.show()
        app.processEvents()

        self.assertEqual(window.windowTitle(), "Click Less")
        self.assertNotEqual(window.windowTitle(), "ShortcutMaster")
