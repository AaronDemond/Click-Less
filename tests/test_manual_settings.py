"""Check manual entry in Settings using a temporary store and no keyboard monitor."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QLabel, QLineEdit, QPushButton)

from clickless.storage import Store
from clickless.ui import MainWindow


class ManualSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "settings.sqlite3")
        self.addCleanup(self.store.close)
        self.window = MainWindow(self.store, monitor=False, discover=False)
        self.addCleanup(self.window.close)

    def edit_settings(self, edit, *, save=True):
        """Drive the real dialog synchronously so failed assertions reach unittest."""
        def interact(dialog):
            dialog.show()
            fields = {label.text().split(" (")[0]: label.buddy()
                      for label in dialog.findChildren(QLabel) if label.buddy() is not None}
            buttons = dialog.findChild(QDialogButtonBox)
            submit = buttons.button(QDialogButtonBox.Save)
            edit(fields, submit)
            if save:
                self.assertTrue(submit.isEnabled())
                submit.click()
                self.assertEqual(dialog.result(), QDialog.Accepted)
            else:
                buttons.button(QDialogButtonBox.Cancel).click()
            return dialog.result()

        with patch.object(QDialog, "exec", interact):
            self.window.practice_dialog()

    def keyboard_settings(self, exercise):
        """Let Qt assign initial focus and dispatch keys to the actual focused widget."""
        def interact(dialog):
            dialog.show()
            dialog.activateWindow()
            self.app.processEvents()
            fields = {label.text().split(" (")[0]: label.buddy()
                      for label in dialog.findChildren(QLabel) if label.buddy() is not None}
            buttons = dialog.findChild(QDialogButtonBox)
            order = (fields["Color scheme"], dialog.findChild(QCheckBox, "largeMode"),
                     fields["Chance per interval"], fields["Interval"], fields["Time to respond"],
                     fields["Shortcut display"], dialog.findChild(QPushButton, "reloadInstalledApps"),
                     buttons.button(QDialogButtonBox.Save),
                     buttons.button(QDialogButtonBox.Cancel))
            self.assertIs(self.app.focusWidget(), order[0])
            exercise(dialog, order)
            if dialog.isVisible():
                dialog.reject()
            return dialog.result()

        with patch.object(QDialog, "exec", interact):
            self.window.practice_dialog()

    def tab_to(self, *targets, reverse=False):
        """Check every stop so an extra or skipped control fails at the first mismatch."""
        for target in targets:
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Tab,
                           Qt.ShiftModifier if reverse else Qt.NoModifier)
            self.assertIs(self.app.focusWidget(), target)

    def test_keyboard_tab_cycle(self):
        """Visit all nine controls in reading order and wrap directly back to Color."""
        def exercise(dialog, order):
            self.tab_to(*order[1:], order[0])
        self.keyboard_settings(exercise)

    def test_keyboard_reverse_cycle(self):
        """Shift+Tab from Color must wrap to Cancel and retrace the entire form."""
        def exercise(dialog, order):
            self.tab_to(*reversed(order), reverse=True)
        self.keyboard_settings(exercise)

    def test_keyboard_save(self):
        """Return on Save must close the dialog and commit the edited display mode."""
        def exercise(dialog, order):
            self.tab_to(*order[1:6])
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Down)
            self.assertEqual(order[5].currentText(), "Hide shortcut")
            self.tab_to(order[6], order[7])
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
            self.assertFalse(dialog.isVisible())
            self.assertEqual(dialog.result(), QDialog.Accepted)
        self.keyboard_settings(exercise)
        self.assertEqual(self.store.get_settings()["visibility"], "hide")

    def test_keyboard_large_mode(self):
        """Toggle each way without refocusing. Resizing the preview must leave Enter
        on the checkbox and keep the dialog open for further edits.
        """
        def exercise(dialog, order):
            large = order[1]
            self.tab_to(large)
            original = large.isChecked()
            for expected in (not original, original):
                QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
                self.app.processEvents()
                self.assertTrue(dialog.isVisible())
                self.assertIs(self.app.focusWidget(), large)
                self.assertEqual(large.isChecked(), expected)
                self.assertEqual(self.window.theme.large_mode, expected)
        self.keyboard_settings(exercise)

    def test_keyboard_cancel(self):
        """Keypad Enter on Cancel must discard the display edit and undo the live
        size preview even when Save is enabled.
        """
        original = self.window.theme.large_mode
        saved = self.store.get_settings()
        def exercise(dialog, order):
            self.tab_to(order[1])
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Space)
            self.assertNotEqual(self.window.theme.large_mode, original)
            self.tab_to(*order[2:6])
            QTest.keyClick(self.app.focusWidget(), Qt.Key_End)
            self.assertEqual(order[5].currentText(), "Reveal button")
            self.tab_to(*order[6:])
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Enter, Qt.KeypadModifier)
            self.assertFalse(dialog.isVisible())
            self.assertEqual(dialog.result(), QDialog.Rejected)
        self.keyboard_settings(exercise)
        self.assertEqual(self.window.theme.large_mode, original)
        self.assertEqual(self.store.get_settings(), saved)

    def test_keyboard_skip_disabled_save(self):
        """A blank time disables Save. Tab must still visit the display dropdown,
        reach Cancel and wrap to Color without stopping on the disabled action.
        """
        def exercise(dialog, order):
            self.tab_to(*order[1:5])
            order[4].clear()
            self.tab_to(order[5])
            self.assertFalse(order[7].isEnabled())
            self.tab_to(order[6], order[8], order[0])
        self.keyboard_settings(exercise)

    def test_typed_numbers_are_saved(self):
        """Replace all three defaults with keystrokes using the local decimal mark.
        The stored settings must retain fractional chance and minutes and whole seconds.
        """
        def edit(fields, submit):
            for name, value in (("Chance per interval", "0.37"), ("Interval", "12.5"),
                                ("Time to respond", "47")):
                field = fields[name]
                self.assertIsInstance(field, QLineEdit)
                field.selectAll()
                QTest.keyClicks(field, value.replace(".", field.locale().decimalPoint()))

        self.edit_settings(edit)
        saved = self.store.get_settings()
        self.assertEqual(saved["chance"], .37)
        self.assertEqual(saved["interval"], 12.5)
        self.assertEqual(saved["seconds"], 47)

    def test_display_labels_save_existing_modes(self):
        """Each dropdown label must save the trainer's existing identifier and
        be selected again when Settings reopens.
        """
        for label, mode in (("Hide shortcut", "hide"), ("Reveal button", "reveal"),
                            ("Show shortcut", "show")):
            with self.subTest(label=label):
                def edit(fields, submit):
                    field = fields["Shortcut display"]
                    self.assertIsInstance(field, QComboBox)
                    field.setCurrentText(label)

                self.edit_settings(edit)
                self.assertEqual(self.store.get_settings()["visibility"], mode)
                def reopen(fields, submit):
                    self.assertEqual(fields["Shortcut display"].currentText(), label)
                self.edit_settings(reopen, save=False)

    def test_out_of_range_numbers_disable_save(self):
        """Exercise both bounds independently. Inject complete invalid strings to
        check the Save guard even when Qt would reject an individual keystroke.
        """
        def edit(fields, submit):
            for name, invalid in (("Chance per interval", ("-1", "2")),
                                  ("Interval", ("0", "1441")),
                                  ("Time to respond", ("0", "3601"))):
                field = fields[name]
                original = field.text()
                for value in invalid:
                    with self.subTest(field=name, value=value):
                        field.setText(value)
                        self.assertFalse(submit.isEnabled())
                        field.setText(original)
                        self.assertTrue(submit.isEnabled())

        self.edit_settings(edit, save=False)

    def test_display_requires_known_selection(self):
        """Only the three supported choices are available. Free text cannot
        replace a valid selection, and losing selection must block Save.
        """
        def edit(fields, submit):
            field = fields["Shortcut display"]
            self.assertFalse(field.isEditable())
            self.assertEqual([field.itemData(i) for i in range(field.count())],
                             ["show", "hide", "reveal"])
            field.setCurrentText("Show later")
            self.assertEqual(field.currentData(), "show")
            field.setCurrentIndex(-1)
            self.assertFalse(submit.isEnabled())
            field.setCurrentIndex(0)
            self.assertTrue(submit.isEnabled())

        self.edit_settings(edit, save=False)
