"""Rename contract for Click Less: data folder, env var, backups, and window title.

These checks use disposable Stores and isolated environment values. They never
open the user's live catalog or the leftover ShortcutMaster package.
"""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from clickless.storage import Store, data_directory
from clickless.ui import MainWindow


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
