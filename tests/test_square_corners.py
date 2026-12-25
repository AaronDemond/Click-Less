"""Check rendered corners with the production Qt style and an isolated catalog."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionButton

from clickless.__main__ import ButtonFocusStyle
from clickless.storage import Store
from clickless.theme import color
from clickless.ui import MainWindow


class SquareCornerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle(ButtonFocusStyle("Fusion"))
        cls.addClassCleanup(cls.app.setStyle, "Fusion")

    def setUp(self):
        self.window = MainWindow(Store(":memory:"), monitor=False, discover=False)
        self.addCleanup(self.window.close)
        self.window.show()
        self.window.add_shortcut()
        self.app.processEvents()

    def assert_border(self, image, ink, inset=0):
        """Check all four turns against the expected corner color."""
        for x in (inset, image.width() - 1 - inset):
            for y in (inset, image.height() - 1 - inset):
                self.assertEqual(image.pixelColor(x, y).name(), ink.name(), (x, y))

    def test_editor_fields_and_buttons(self):
        """The real Add Shortcut controls should carry their borders into every
        corner, including the narrow category button and primary Save button."""
        w = self.window
        w.editor.setFocus()
        self.app.processEvents()
        for widget in (w.app_combo, w.shortcut_mode, w.action, w.category,
                       w.browse_button, w.add_category_button, w.save_button, w.cancel_button):
            with self.subTest(widget=widget):
                role = "primary_border" if widget is w.save_button else "border"
                self.assert_border(widget.grab().toImage(), color(role))

    def focus_image(self, control):
        control.setFocus(Qt.TabFocusReason)
        self.app.processEvents()
        self.assertTrue(control.hasFocus())
        return control.grab().toImage()

    def check_editor_focus(self, scheme, expected):
        w = self.window
        w.theme.apply(scheme)
        self.assertEqual(color("dialog_focus").name(), expected)
        for control in (w.app_combo, w.shortcut_mode, w.action, w.category,
                        w.browse_button, w.add_category_button, w.save_button, w.cancel_button):
            with self.subTest(control=control):
                image = self.focus_image(control)
                orange = scheme == "classic" and control is w.save_button
                self.assert_border(image, color("black" if orange else "dialog_focus"))
                self.assertEqual(image.pixelColor(1, image.height() // 2).name(),
                                 "#000000" if orange else expected)

    def test_light_editor_focus(self):
        """Every field and button gets a square black two-pixel focus border,
        including the editable category combo and narrow plus button."""
        self.check_editor_focus("light", "#000000")

    def test_github_editor_focus(self):
        """GitHub Dark uses blue edges even on the green editor Save button.
        The white focus exception belongs to blue buttons such as Settings Save."""
        self.check_editor_focus("github", "#58a6ff")
        self.assertEqual(color("blue_button_focus").name(), "#ffffff")

    def test_classic_editor_focus(self):
        """Classic uses green except for the black border on orange Save.
        The primary fill must remain orange when the button receives focus."""
        self.check_editor_focus("classic", "#3fb950")
        self.assertEqual(color("primary").name(), "#ff9100")

    def test_focus_moves(self):
        """Moving focus off Save returns its ordinary primary border.
        The next button must carry the focus outline on all four corners."""
        w = self.window
        self.assert_border(self.focus_image(w.save_button), color("dialog_focus"))
        self.assert_border(self.focus_image(w.cancel_button), color("dialog_focus"))
        self.assert_border(w.save_button.grab().toImage(), color("primary_border"))

    def test_large_focus_geometry(self):
        """In Large mode, moving focus through the form must keep the field
        and button rectangles stable while preserving the focused outline."""
        w = self.window
        w.preview_density(True, None)
        self.app.processEvents()
        controls = (w.app_combo, w.action, w.category, w.browse_button, w.save_button, w.cancel_button)
        initial = [control.geometry() for control in controls]
        for control in controls:
            self.assert_border(self.focus_image(control), color("dialog_focus"))
            self.assertEqual([item.geometry() for item in controls], initial)

    def test_recording_border(self):
        """Tab into recording, then switch to sequence entry. The custom frame,
        text field and checkbox indicator all follow the same focus palette."""
        w = self.window
        ink = color("dialog_focus")
        self.assert_border(self.focus_image(w.capture), ink, inset=1)
        self.assertTrue(w.capture.recording)
        w.shortcut_mode.setCurrentIndex(1)
        self.assert_border(self.focus_image(w.sequence_input), ink)
        w.sequence_input.setText("long sequence")
        for checked in (False, True):
            w.sequence_override.setChecked(checked)
            image = self.focus_image(w.sequence_override)
            self.assertGreaterEqual(max(sum(image.pixelColor(x, y) == ink for y in range(image.height()))
                                        for x in range(10)), 10)

    def test_keyboard_focus(self):
        """Tab focus needs a visible rectangular cue on both button backgrounds.
        Check the stylesheet border and the inset cue painted by the startup
        style separately, since Qt can handle the entire button in QSS."""
        for button in (self.window.save_button, self.window.cancel_button):
            with self.subTest(button=button.objectName()):
                button.setFocus(Qt.TabFocusReason)
                self.app.processEvents()
                self.assertTrue(button.hasFocus())
                self.assert_border(button.grab().toImage(), color("dialog_focus"))
                option = QStyleOptionButton()
                option.initFrom(button)
                image = QImage(button.size(), QImage.Format_ARGB32)
                image.fill(Qt.transparent)
                style = ButtonFocusStyle("Fusion")
                with QPainter(image) as painter:
                    style.drawControl(QStyle.CE_PushButton, option, painter, button)
                role = "on_primary" if button is self.window.save_button else "text"
                self.assert_border(image, color(role), inset=4)

    def test_theme_switch_preserves_hover_and_checkbox(self):
        """Reapply light and dark themes to existing controls. Force hover in
        the style option so the check is independent of the desktop cursor."""
        w = self.window
        self.addCleanup(w.theme.apply, w.theme.scheme)
        for scheme in ("light", "github"):
            w.theme.apply(scheme)
            for widget, element, role in (
                (w.help_button, QStyle.PE_PanelButtonCommand, "hover"),
                (w.sequence_override, QStyle.PE_IndicatorCheckBox, "accent"),
            ):
                with self.subTest(scheme=scheme, role=role):
                    image = QImage(17, 17, QImage.Format_ARGB32)
                    image.fill(Qt.transparent)
                    option = QStyleOptionButton()
                    option.initFrom(widget)
                    option.rect = image.rect()
                    option.state |= QStyle.State_MouseOver
                    with QPainter(image) as painter:
                        widget.style().drawPrimitive(element, option, painter, widget)
                    self.assert_border(image, color(role))
