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

    def test_recording_border(self):
        """Starting capture replaces the prompt and highlights the frame.
        Its accent stroke should still reach all four inside corners."""
        capture = self.window.capture
        capture.recording = True
        self.assert_border(capture.grab().toImage(), color("accent"), inset=1)

    def test_keyboard_focus(self):
        """Tab focus needs a visible rectangular cue on both button backgrounds.
        Check the stylesheet border and the inset cue painted by the startup
        style separately, since Qt can handle the entire button in QSS."""
        for button in (self.window.save_button, self.window.cancel_button):
            with self.subTest(button=button.objectName()):
                button.setFocus(Qt.TabFocusReason)
                self.app.processEvents()
                self.assertTrue(button.hasFocus())
                self.assert_border(button.grab().toImage(), color("focus"))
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
