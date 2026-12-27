"""Blue action buttons on the main pop-ups.

These checks open the real Settings, Train, Passive training, Fix linked app,
Export, and Help dialogs against a disposable catalog and an offscreen main
window. Discovery, the keyboard hook, and the packaged executable stay off.
Each test paints the live buttons and compares their fill, hover, or focus
edge with Settings Save, which is the established blue confirm action.
"""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QDialog, QListWidget, QPushButton, QStyle, QStyleOptionButton

from clickless.storage import Application, Shortcut, Store
from clickless.theme import PALETTES, color
from clickless.ui import ChangeAppDialog, MainWindow


BLUE = PALETTES["light"]["primary"]
BLUE_HOVER = PALETTES["light"]["primary_hover"]


class DialogPrimaryButtonTests(unittest.TestCase):
    """Approved checks that main pop-up start and save actions stay blue."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        store = Store(":memory:")
        store.upsert_apps([Application(name, name, f"C:/{name}.exe") for name in ("Alpha", "Beta")])
        store.save(Shortcut("a", "Alpha", (17, 65), "Alpha favorite", favorite=True))
        store.save(Shortcut("b", "Beta", (17, 66), "Beta ordinary"))
        self.window = MainWindow(store, monitor=False, discover=False)
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.close_window)

    def close_window(self):
        """Close the window so it can release the store it owns."""
        self.window.close()
        self.app.processEvents()

    def button(self, dialog, text):
        """Find one visible labeled button on an open dialog."""
        return next(control for control in dialog.findChildren(QPushButton) if control.text() == text)

    def fill(self, button):
        """Read the painted interior of a shown button, not a restyled copy."""
        image = button.grab().toImage()
        return image.pixelColor(8, image.height() // 2).name()

    def hover_fill(self, button):
        """Paint the hover state without depending on the system pointer."""
        option = QStyleOptionButton()
        button.initStyleOption(option)
        option.state &= ~QStyle.State_HasFocus
        option.state |= QStyle.State_MouseOver
        image = QImage(button.size(), QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            button.style().drawControl(QStyle.CE_PushButton, option, painter, button)
        return image.pixelColor(8, image.height() // 2).name()

    def focus_edge(self, button):
        """Give the button keyboard focus and read the outer two edge pixels."""
        button.setFocus(Qt.TabFocusReason)
        self.app.processEvents()
        image = button.grab().toImage()
        y = image.height() // 2
        return image.pixelColor(0, y).name(), image.pixelColor(1, y).name()

    def open_dialog(self, opener, inspect):
        """Show a modal dialog, run the inspection, then reject it."""
        def execute(dialog):
            dialog.show()
            self.app.processEvents()
            inspect(dialog)
            dialog.reject()
            return dialog.result()

        with patch.object(QDialog, "exec", execute):
            opener()

    def settings_save(self):
        """Open Settings and return its Save button after the dialog is shown."""
        found = {}

        def inspect(dialog):
            found["save"] = self.button(dialog, "Save")
            found["fill"] = self.fill(found["save"])
            found["hover"] = self.hover_fill(found["save"])
            found["focus"] = self.focus_edge(found["save"])

        self.open_dialog(self.window.practice_dialog, inspect)
        return found

    def select_alpha(self):
        """Choose Alpha in the sidebar so Fix linked app can open."""
        for index in range(self.window.app_list.count()):
            item = self.window.app_list.item(index)
            if item.data(Qt.UserRole) == "Alpha":
                self.window.choose_catalog_app(item)
                self.app.processEvents()
                return
        self.fail("Alpha is not in the sidebar")

    def test_train_start_matches_settings_save_on_light(self):
        """On Light, Train Now should present Start as the same blue confirm
        action as Settings Save. Cancel must stay a normal dialog button so
        the blue fill continues to mark the action that starts the session.
        """
        self.window.theme.apply("light")
        self.app.processEvents()
        settings = self.settings_save()
        self.assertEqual(settings["fill"], BLUE)
        self.assertEqual(settings["hover"], BLUE_HOVER)

        def inspect(dialog):
            start = self.button(dialog, "Start")
            cancel = self.button(dialog, "Cancel")
            self.assertEqual(start.objectName(), "trainingStart")
            self.assertEqual(self.fill(start), settings["fill"])
            self.assertEqual(self.hover_fill(start), settings["hover"])
            self.assertNotEqual(self.fill(cancel), BLUE)
            self.assertNotEqual(self.hover_fill(cancel), BLUE_HOVER)

        self.open_dialog(self.window.choose_training, inspect)

    def test_begin_and_change_app_save_are_blue_on_light(self):
        """On Light, Passive training Begin and Fix linked app Save should use
        the same blue fill and hover as Settings Save. Begin used to be green,
        and Change app Save used to be a plain default button. Cancel on both
        dialogs must remain unfilled so the blue action stays obvious.
        """
        self.window.theme.apply("light")
        self.app.processEvents()
        settings = self.settings_save()

        def inspect_practice(dialog):
            begin = self.button(dialog, "Begin")
            cancel = self.button(dialog, "Cancel")
            self.assertTrue(begin.isEnabled())
            self.assertEqual(self.fill(begin), settings["fill"])
            self.assertEqual(self.hover_fill(begin), settings["hover"])
            self.assertNotEqual(self.fill(cancel), BLUE)

        self.open_dialog(self.window.choose_practice_apps, inspect_practice)

        self.select_alpha()

        def inspect_change(dialog):
            save = self.button(dialog, "Save")
            cancel = self.button(dialog, "Cancel")
            self.assertEqual(save.objectName(), "changeAppSave")
            self.assertEqual(self.fill(save), settings["fill"])
            self.assertEqual(self.hover_fill(save), settings["hover"])
            self.assertNotEqual(self.fill(cancel), BLUE)

        self.open_dialog(self.window.change_app, inspect_change)

    def test_action_buttons_stay_blue_on_classic_and_github(self):
        """Classic and GitHub Dark change Export to each scheme's primary
        color, but Start, Begin, and Change app Save should keep the Settings
        Save blue. That keeps the pop-up confirm action blue even when the
        catalog primary is orange or green.
        """
        self.select_alpha()
        for scheme in ("classic", "github"):
            with self.subTest(scheme=scheme):
                self.window.theme.apply(scheme)
                self.app.processEvents()
                settings = self.settings_save()
                self.assertEqual(settings["fill"], BLUE)

                def inspect_train(dialog):
                    self.assertEqual(self.fill(self.button(dialog, "Start")), BLUE)

                def inspect_practice(dialog):
                    self.assertEqual(self.fill(self.button(dialog, "Begin")), BLUE)

                def inspect_change(dialog):
                    self.assertEqual(self.fill(self.button(dialog, "Save")), BLUE)

                def inspect_export(dialog):
                    export = dialog.confirm
                    self.assertEqual(self.fill(export), color("primary").name())
                    self.assertNotEqual(self.fill(export), BLUE)

                self.open_dialog(self.window.choose_training, inspect_train)
                self.open_dialog(self.window.choose_practice_apps, inspect_practice)
                self.open_dialog(self.window.change_app, inspect_change)
                self.open_dialog(self.window.export_backup, inspect_export)

    def test_disabled_begin_does_not_take_the_blue_fill(self):
        """Choosing apps with none checked disables Begin. A disabled start
        action must not keep the blue fill, or it would still look ready to
        press. Rechecking an app should restore the blue enabled fill.
        """
        self.window.theme.apply("light")
        self.app.processEvents()

        def inspect(dialog):
            begin = self.button(dialog, "Begin")
            self.button(dialog, "Choose apps").click()
            self.app.processEvents()
            apps = dialog.findChild(QListWidget)
            for index in range(apps.count()):
                apps.item(index).setCheckState(Qt.Unchecked)
            self.app.processEvents()
            self.assertFalse(begin.isEnabled())
            self.assertNotEqual(self.fill(begin), BLUE)
            apps.item(0).setCheckState(Qt.Checked)
            self.app.processEvents()
            self.assertTrue(begin.isEnabled())
            self.assertEqual(self.fill(begin), BLUE)

        self.open_dialog(self.window.choose_practice_apps, inspect)

    def test_focus_edges_match_settings_save_and_help_stays_plain(self):
        """Focused Start, Begin, and Change app Save should use the same
        blue-button focus edge as Settings Save, including GitHub Dark's white
        edge. Help only closes, so its Close button must stay a normal fill
        on Light rather than taking the blue confirm treatment.
        """
        self.select_alpha()
        for scheme, edge in (("light", "#000000"), ("classic", "#000000"), ("github", "#ffffff")):
            with self.subTest(scheme=scheme):
                self.window.theme.apply(scheme)
                self.app.processEvents()
                settings = self.settings_save()
                self.assertEqual(settings["focus"], (edge, edge))

                def inspect_train(dialog):
                    self.assertEqual(self.focus_edge(self.button(dialog, "Start")), settings["focus"])

                def inspect_practice(dialog):
                    self.assertEqual(self.focus_edge(self.button(dialog, "Begin")), settings["focus"])

                def inspect_change(dialog):
                    self.assertEqual(self.focus_edge(self.button(dialog, "Save")), settings["focus"])

                self.open_dialog(self.window.choose_training, inspect_train)
                self.open_dialog(self.window.choose_practice_apps, inspect_practice)
                self.open_dialog(self.window.change_app, inspect_change)

        self.window.theme.apply("light")
        self.app.processEvents()

        def inspect_help(dialog):
            close = self.button(dialog, "Close")
            self.assertNotEqual(self.fill(close), BLUE)
            self.assertNotEqual(self.hover_fill(close), BLUE_HOVER)

        self.open_dialog(self.window.show_help, inspect_help)
