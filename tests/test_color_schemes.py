"""Exercise only the appearance controls, with an isolated store and no monitoring."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QDialogButtonBox, QLabel

from clickless.storage import Store, Shortcut, SYSTEM
from clickless.theme import PALETTES, SCHEMES, color, stylesheet
from clickless.ui import MainWindow
from clickless.widgets import STYLE_TEMPLATE


def luminance(value):
    """Use linear sRGB components for WCAG contrast comparisons."""
    def linear(c):
        return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
    r, g, b, _ = QColor(value).getRgbF()
    return .2126 * linear(r) + .7152 * linear(g) + .0722 * linear(b)


class SchemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)

    def open_window(self):
        window = MainWindow(self.store, monitor=False, discover=False)
        self.addCleanup(window.close)
        window.show()
        self.app.processEvents()
        self.window = window
        return window

    def settings(self, *choices, finish="Save", inspect=None):
        """Drive the real controls synchronously, keeping assertions outside Qt slots."""
        def interact(dialog):
            dialog.show()
            combo = dialog.findChild(QComboBox, "colorScheme")
            for name in choices:
                self.assertGreaterEqual(combo.findText(name), 0)
                combo.setCurrentText(name)
                self.app.processEvents()
            if inspect:
                inspect(combo)
            if finish == "Close":
                dialog.close()
            else:
                buttons = dialog.findChild(QDialogButtonBox)
                buttons.button(getattr(QDialogButtonBox, finish)).click()
            return dialog.result()
        with patch.object(QDialog, "exec", interact):
            self.window.practice_dialog()

    def test_fresh_settings(self):
        """Fresh profiles start in Light and offer only the three supported text-only presets."""
        self.open_window()
        def inspect(combo):
            self.assertEqual(combo.currentText(), "Light")
            self.assertEqual([combo.itemText(i) for i in range(combo.count())],
                             ["Classic", "Light", "GitHub Dark"])
            self.assertTrue(all(combo.itemIcon(i).isNull() for i in range(combo.count())))
        self.settings(inspect=inspect)

    def test_live_preview(self):
        """Preview repaints existing keycaps and artwork and styles late-created labels
        before any preference is committed to the database.
        """
        w = self.open_window()
        w.reminder.caps.set_keys((17, 65))
        before = w.reminder.caps.grab().toImage()
        artwork = w.add_button.icon().pixmap(18).toImage()
        def inspect(combo):
            light = PALETTES["light"]
            self.assertEqual(combo.palette().color(QPalette.Text).name(), light["text"])
            self.assertEqual(w.table.palette().color(QPalette.Base).name(), light["surface"])
            self.assertNotEqual(w.reminder.caps.grab().toImage(), before)
            self.assertNotEqual(w.add_button.icon().pixmap(18).toImage(), artwork)
            label = QLabel("Later")
            label.setObjectName("mutedText")
            label.ensurePolished()
            self.assertEqual(label.palette().color(QPalette.WindowText).name(), light["muted"])
            self.assertIsNone(self.store.get_color_scheme())
        self.settings("Light", inspect=inspect)

    def test_save_reopen(self):
        """Reopen the actual SQLite file. Appearance must survive independently of
        a non-default practice interval, target list and visibility preference.
        """
        settings = dict(chance=.24, interval=12.5, seconds=55, apps=[SYSTEM], visibility="hide")
        self.store.save_settings(settings)
        w = self.open_window()
        self.settings("GitHub Dark")
        w.close()
        self.store = Store(self.path)
        reopened = self.open_window()
        self.assertEqual(reopened.practice_settings, settings)
        self.assertEqual(reopened.theme.scheme, "github")
        self.assertEqual(color("window").name(), "#0d1117")
        self.assertEqual(color("accent").name(), "#58a6ff")

    def test_rejected_previews(self):
        """Both Cancel and the window close control must undo every intermediate
        preview, including the application stylesheet and saved identifier.
        """
        self.store.save_color_scheme("github")
        w = self.open_window()
        original = self.app.styleSheet()
        for action in ("Cancel", "Close"):
            self.settings("Light", "Classic", finish=action)
            self.assertEqual(w.theme.scheme, "github")
            self.assertEqual(self.app.styleSheet(), original)
            self.assertEqual(self.store.get_color_scheme(), "github")

    def test_removed_theme_profiles(self):
        """Old preset identifiers must open safely without rewriting stored preferences
        or discarding the user's custom colors, even with a retired base palette.
        """
        for retired in ("forest", "amethyst"):
            with self.subTest(scheme=retired):
                store = Store(":memory:")
                custom = {"base": retired, "Accent": "#225544"}
                store.save_colors(custom)
                store.save_color_scheme(retired)
                window = MainWindow(store, monitor=False, discover=False)
                try:
                    self.assertEqual(window.theme.scheme, "classic")
                    self.assertEqual(store.get_color_scheme(), retired)
                    self.assertEqual(store.get_colors(), custom)
                    self.assertEqual(color("dialog_focus").name(), "#3fb950")
                finally:
                    window.close()

    def test_preview_dialog_focus(self):
        """A live preview updates the painter and stylesheet together. Cancel returns
        both to the original Light palette without persisting the preview.
        """
        self.open_window()
        for name, expected in (("Classic", "#3fb950"), ("GitHub Dark", "#58a6ff")):
            def inspect(combo):
                self.assertEqual(color("dialog_focus").name(), expected)
                self.assertIn("border:2px solid " + expected, self.app.styleSheet())
            self.settings(name, finish="Cancel", inspect=inspect)
            self.assertEqual(color("dialog_focus").name(), "#000000")
            self.assertIn("border:2px solid #000000", self.app.styleSheet())
            self.assertIsNone(self.store.get_color_scheme())

    def test_legacy_custom_colors(self):
        """An older Ctrl+Shift+C profile has no scheme ID. Retain its colors
        when selecting a built-in theme, then allow reselecting Custom.
        """
        custom = {"Accent": "#22aa88", "Background": "#111a1f"}
        self.store.save_colors(custom)
        w = self.open_window()
        self.assertEqual(w.theme.scheme, "custom")
        self.settings("GitHub Dark")
        self.assertEqual(self.store.get_colors(), custom)
        self.settings("Custom")
        self.assertEqual(color("accent").name(), custom["Accent"])
        self.assertEqual(color("dialog_focus").name(), "#000000")
        self.assertEqual(color("surface").name(), custom["Background"])

    def test_invalid_preferences(self):
        """An unknown ID, broken JSON, or unusable custom fields must never
        prevent startup or accidentally reuse a previous window's palette.
        """
        for scheme, raw in [("gone", "{}"), ("custom", "{"), ("custom", "[]"),
                            ("custom", '{"Accent": 123, "Text": "invalid"}')]:
            with self.subTest(scheme=scheme, raw=raw):
                store = Store(":memory:")
                store.save_color_scheme(scheme)
                store.db.execute("INSERT OR REPLACE INTO metadata VALUES('colors',?)", (raw,))
                w = MainWindow(store, monitor=False, discover=False)
                try:
                    self.assertEqual(w.theme.scheme, "classic")
                    self.assertEqual(color("text").name(), PALETTES["classic"]["text"])
                finally:
                    w.close()

    def test_palettes_and_contrast(self):
        """Render every role in the stylesheet and require 4.5:1 contrast for
        normal text, selections, key gradients, muted captions and solid actions.
        """
        for scheme in SCHEMES:
            palette = PALETTES[scheme]
            self.assertEqual(set(palette), set(PALETTES["classic"]))
            self.assertTrue(all(QColor(value).isValid() for value in palette.values()))
            self.assertNotIn("$", stylesheet(STYLE_TEMPLATE, palette))
            pairs = {"text": ("surface", "window", "selection", "menu_selection", "field",
                              "key_top", "key", "key_bottom", "hover", "add_edge"),
                     "muted": ("surface", "group_top"), "on_primary": ("primary", "primary_hover")}
            for fg, backgrounds in pairs.items():
                for bg in backgrounds:
                    with self.subTest(scheme=scheme, foreground=fg, background=bg):
                        a, b = sorted((luminance(palette[fg]), luminance(palette[bg])))
                        self.assertGreaterEqual((b + .05) / (a + .05), 4.5)

    def test_round_trip(self):
        """Repeated previews must not compound transformations, leave stale
        system icons, or modify the catalog while controls are repainted.
        """
        self.store.save(Shortcut("sample", SYSTEM, (17, 65), "Select all"))
        w = self.open_window()
        rows = self.store.shortcuts()
        initial = self.app.styleSheet()
        arrow = w.table_groups[SYSTEM][1]
        image = arrow.icon().pixmap(22).toImage()
        self.settings("Classic", "GitHub Dark", "Light")
        self.assertEqual(arrow.icon().pixmap(22).toImage(), image)
        self.assertEqual(self.app.styleSheet(), initial)
        self.assertEqual(self.store.shortcuts(), rows)
