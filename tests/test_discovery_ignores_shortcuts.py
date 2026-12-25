"""Registry discovery ignores shortcut files.

The registry is faked and PowerShell is forbidden. Version transfer drives
on_discovered with explicit records and a mocked product identity. Nothing
here reads the live uninstall list, Start Menu, or keyboard hook.
"""
import os
import tempfile
import threading
import unittest
import winreg
from datetime import date
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QDialog, QPushButton

from clickless.storage import SYSTEM, Application, Shortcut, Store
from clickless.ui import MainWindow
from clickless.windows import app_from_path, discover_applications


APP_PATHS = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
NOTEPAD = str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "notepad.exe")


class RegKey:
    """A tiny stand-in for the keys discover_applications opens."""

    def __init__(self, children=None, default=None, values=None):
        self.children = children or {}
        self.default = default
        self.values = values or {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False


class DiscoveryIgnoresShortcutsTests(unittest.TestCase):
    """Approved checks for registry names and version handoff."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.firefox = self.make_exe("Mozilla Firefox", "firefox.exe")
        self.uninstaller = self.make_exe("Tools", "uninstall.exe")
        self.missing = str(self.folder / "missing.exe")
        self.roots = {}

    def make_exe(self, *parts):
        path = self.folder.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        return str(path)

    def add_key(self, base, name, default=None, values=None):
        access = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
        root = self.roots.setdefault((winreg.HKEY_CURRENT_USER, access, base), RegKey())
        root.children[name] = RegKey(default=default, values=values)

    def open_key(self, key, subkey, reserved=0, access=0):
        if isinstance(key, RegKey):
            try:
                return key.children[subkey]
            except KeyError:
                raise OSError(subkey)
        found = self.roots.get((key, access, subkey))
        if found is None:
            raise OSError(subkey)
        return found

    def query_info(self, key):
        return (len(key.children), 0, 0)

    def enum_key(self, key, index):
        return list(key.children)[index]

    def query_value(self, key, subkey):
        if subkey is not None or key.default is None:
            raise OSError("no default")
        return key.default

    def query_value_ex(self, key, name):
        try:
            return (key.values[name], 1)
        except KeyError:
            raise OSError(name)

    def scan(self):
        """Run discovery against this test's registry and forbid a shortcut scan."""
        with patch("winreg.OpenKey", self.open_key), \
                patch("winreg.QueryInfoKey", self.query_info), \
                patch("winreg.EnumKey", self.enum_key), \
                patch("winreg.QueryValue", self.query_value), \
                patch("winreg.QueryValueEx", self.query_value_ex), \
                patch("subprocess.run", side_effect=AssertionError("shortcut scan started")):
            return discover_applications()

    def named(self, apps, executable):
        wanted = os.path.normcase(os.path.normpath(executable))
        return [app for app in apps if os.path.normcase(app.executable) == wanted]

    def test_installed_name_is_kept(self):
        """The uninstall record names Firefox, and no shortcut scan runs."""
        self.add_key(UNINSTALL, "Firefox", values={
            "DisplayName": "Mozilla Firefox",
            "DisplayIcon": self.firefox + ",0",
        })
        found = self.named(self.scan(), self.firefox)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].name, "Mozilla Firefox")
        self.assertNotIn(".lnk", found[0].icon_path.casefold())

    def test_file_stem_yields_to_installed_name(self):
        """App Paths may see the executable first. The installed name still wins."""
        self.add_key(APP_PATHS, "firefox.exe", default=self.firefox)
        self.add_key(UNINSTALL, "Firefox", values={
            "DisplayName": "Mozilla Firefox",
            "DisplayIcon": self.firefox,
        })
        found = self.named(self.scan(), self.firefox)
        self.assertEqual([app.name for app in found], ["Mozilla Firefox"])

    def test_shortcut_only_stored_app_stays_put(self):
        """A registry scan that never sees an old shortcut app leaves it alone."""
        store_dir = tempfile.TemporaryDirectory()
        self.addCleanup(store_dir.cleanup)
        store = Store(Path(store_dir.name) / "shortcuts.sqlite3")
        kept_path = self.make_exe("spaceship.exe")
        kept = app_from_path(kept_path, "Spaceship Mail", kept_path + ".lnk")
        store.upsert_apps([kept])
        store.save(Shortcut("close-tab", kept.id, (17, 87), "Close tab", "Tab Management"))
        window = MainWindow(store, monitor=False, discover=False)
        self.addCleanup(window.close)
        window.on_discovered(self.scan())
        stored = {app.id: app for app in store.applications()}
        self.assertEqual(stored[kept.id].name, "Spaceship Mail")
        self.assertEqual(stored[kept.id].icon_path, kept_path + ".lnk")
        shortcut = next(row for row in store.shortcuts() if row.id == "close-tab")
        self.assertEqual(shortcut.app_id, kept.id)
        self.assertEqual(shortcut.action, "Close tab")

    def test_icon_suffix_and_rejected_paths(self):
        """A comma suffix selects the executable. Installers and missing files do not."""
        self.add_key(UNINSTALL, "Firefox", values={
            "DisplayName": "Mozilla Firefox",
            "DisplayIcon": f'"{self.firefox},0"',
        })
        self.add_key(UNINSTALL, "Remover", values={
            "DisplayName": "Remover",
            "DisplayIcon": self.uninstaller,
        })
        self.add_key(UNINSTALL, "Missing", values={
            "DisplayName": "Missing",
            "DisplayIcon": self.missing,
        })
        apps = self.scan()
        found = self.named(apps, self.firefox)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].executable, os.path.normpath(self.firefox))
        self.assertNotIn(",", found[0].executable)
        executables = {os.path.normcase(app.executable) for app in apps}
        self.assertNotIn(os.path.normcase(self.uninstaller), executables)
        self.assertNotIn(os.path.normcase(self.missing), executables)

    def test_builtin_windows_apps_fill_registry_gaps(self):
        """Notepad is added when the registry missed it, and a registry name is kept."""
        self.assertTrue(Path(NOTEPAD).is_file())
        missing = self.named(self.scan(), NOTEPAD)
        self.assertEqual([app.name for app in missing], ["Notepad"])

        self.add_key(UNINSTALL, "Notepad", values={
            "DisplayName": "Registry Notepad",
            "DisplayIcon": NOTEPAD,
        })
        named = self.named(self.scan(), NOTEPAD)
        self.assertEqual([app.name for app in named], ["Registry Notepad"])

    def test_new_version_id_receives_old_shortcuts(self):
        """A new path for the same product keeps the shortcut and its saved details.

        The old display name came from a shortcut. The new installed name is
        different, and the practice shortcut still moves to the newer id.
        """
        store_dir = tempfile.TemporaryDirectory()
        self.addCleanup(store_dir.cleanup)
        store = Store(Path(store_dir.name) / "shortcuts.sqlite3")
        old = app_from_path(str(Path(store_dir.name) / "1.0" / "firefox.exe"), "Spaceship Mail")
        new_path = Path(store_dir.name) / "2.0" / "firefox.exe"
        new_path.parent.mkdir(parents=True)
        new_path.write_bytes(b"")
        newer = app_from_path(str(new_path), "Mozilla Firefox (x64 en-US)")
        self.assertNotEqual(old.id, newer.id)
        store.upsert_apps([old])
        store.save(Shortcut("close-tab", old.id, (17, 87), "Close tab", "Tab Management",
                            priority=8, favorite=True))
        store.increment("close-tab", date(2026, 5, 1))
        settings = store.get_settings()
        settings["apps"] = [old.id]
        store.save_settings(settings)
        window = MainWindow(store, monitor=False, discover=False)
        self.addCleanup(window.close)

        def identity(app):
            version = (1,) if "\\1.0\\" in app.executable else (2,)
            return ("firefox", (True, version, app.id))

        with patch("clickless.windows.product_version", side_effect=identity):
            window.on_discovered([newer])

        stored = {app.id: app for app in store.applications()}
        self.assertNotIn(old.id, stored)
        self.assertEqual(stored[newer.id].name, "Mozilla Firefox (x64 en-US)")
        shortcut = next(row for row in store.shortcuts() if row.id == "close-tab")
        self.assertEqual(shortcut.app_id, newer.id)
        self.assertEqual(shortcut.category, "Tab Management")
        self.assertEqual(shortcut.priority, 8)
        self.assertTrue(shortcut.favorite)
        self.assertEqual(shortcut.uses, 1)
        self.assertEqual(dict(store.db.execute(
            "SELECT day, uses FROM shortcut_usage WHERE shortcut_id='close-tab'")),
            {"2026-05-01": 1})
        self.assertIn("Tab Management", store.categories(newer.id))
        self.assertEqual(store.get_settings()["apps"], [newer.id])
        self.assertEqual(window.practice_settings["apps"], [newer.id])
        self.assertNotIn(old.id, window.apps)
        self.assertIn(SYSTEM, stored)


class DiscoveryScheduleTests(unittest.TestCase):
    """Launch and Settings are the only discovery scans."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_window(self, discover):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        store = Store(Path(folder.name) / "shortcuts.sqlite3")
        window = MainWindow(store, monitor=False, discover=discover)
        self.addCleanup(window.close)
        return window

    def test_launch_scans_once(self):
        """A normal launch starts one scan and does not arm a repeating timer."""
        with patch.object(MainWindow, "discover_apps", autospec=True) as scan:
            window = self.make_window(True)
        self.assertEqual(scan.call_count, 1)
        self.assertFalse(scan.call_args.kwargs.get("manual", False))
        self.assertFalse(hasattr(window, "discovery_timer"))

    def test_launch_does_not_scan_again(self):
        """After the launch scan, nothing queues another one."""
        with patch.object(MainWindow, "discover_apps", autospec=True) as scan:
            self.make_window(True)
            self.app.processEvents()
        self.assertEqual(scan.call_count, 1)

    def test_settings_reload_is_manual(self):
        """Settings reload asks for one manual scan."""
        window = self.make_window(False)

        def visit(dialog):
            dialog.findChild(QPushButton, "reloadInstalledApps").click()
            dialog.reject()
            return dialog.result()

        with patch.object(window, "discover_apps", return_value=True) as scan, \
                patch.object(QDialog, "exec", visit):
            window.practice_dialog()
        self.assertEqual(scan.call_count, 1)
        self.assertTrue(scan.call_args.kwargs.get("manual"))

    def test_disabled_discovery_does_not_scan(self):
        """Screenshot launch and tests pass discover=False and stay quiet."""
        with patch.object(MainWindow, "discover_apps", autospec=True) as scan:
            self.make_window(False)
            self.app.processEvents()
        self.assertEqual(scan.call_count, 0)

    def test_close_during_launch_scan_discards_the_result(self):
        """Closing during the launch scan needs no discovery timer and drops the result."""
        started = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)
        late = Application("late", "Late App", r"C:\Late\late.exe", r"C:\Late\late.exe")

        def scan():
            started.set()
            release.wait(3)
            return [late]

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        store = Store(Path(folder.name) / "shortcuts.sqlite3")
        with patch("clickless.ui.discover_applications", side_effect=scan):
            window = MainWindow(store, monitor=False, discover=True)
            self.assertTrue(started.wait(2), "the launch scan did not start")
            self.assertFalse(hasattr(window, "discovery_timer"))
            window.close()
            release.set()
            self.app.processEvents()
        self.assertNotIn("late", window.apps)
        self.assertNotIn("Late App", [app.name for app in window.apps.values()])
