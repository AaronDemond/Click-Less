"""Times Used must ignore ordinary text-field typing without hiding real shortcuts.

These checks drive UsageMatcher through WindowsObserver.observe_usage with a
mocked text-field detector. They never install a keyboard hook or read the
user's live catalog.
"""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from clickless.storage import Application, Shortcut, Store
from clickless.trainer import Foreground, Prompt
from clickless.ui import MainWindow
from clickless.windows import UIA_COMBOBOX, UIA_DOCUMENT, UIA_EDIT, WindowsObserver


EDITOR = r"C:\Test\editor.exe"
TARGET = Foreground(EDITOR, 4242)


class TextFieldUsageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "usage.sqlite3")
        self.addCleanup(self.store.close)
        self.app = Application("editor", "Editor", EDITOR)
        self.store.upsert_apps([self.app])
        self.observer = WindowsObserver(lambda *args: None, lambda *args: None)
        self.recorded = []

        def record(sid):
            self.store.increment(sid)
            self.recorded.append(sid)

        self.observer.on_usage = record

    def save(self, shortcut):
        self.store.save(shortcut)
        self.observer.configure(self.store.shortcuts(), {self.app.id: self.app})
        return shortcut

    def uses(self, shortcut):
        return next(row.uses for row in self.store.shortcuts() if row.id == shortcut.id)

    def press(self, keys, char="", text_field=False, blocked=False):
        self.observer.text_input_focused = lambda: text_field
        self.observer.observe_usage(keys, TARGET, blocked, lambda: char)

    def test_typeable_character_in_text_field_does_not_count(self):
        """Typing T into a detected text field is ordinary text entry.

        A saved T shortcut must stay at zero Times Used when no prompt is
        asking for that key, including while passive training is stopped.
        """
        shortcut = self.save(Shortcut("t", "editor", (84,), "Insert tab stop"))
        self.press((84,), "t", text_field=True)
        self.assertEqual(self.recorded, [])
        self.assertEqual(self.uses(shortcut), 0)

    def test_combination_shortcut_in_text_field_still_counts(self):
        """Ctrl+C is a command even when a text field has focus.

        Combination shortcuts must keep incrementing Times Used so copy,
        paste and similar chords are not treated as typed characters.
        """
        shortcut = self.save(Shortcut("copy", "editor", (17, 67), "Copy selection"))
        self.press((17, 67), "", text_field=True)
        self.assertIn("copy", self.recorded)
        self.assertEqual(self.uses(shortcut), 1)

    def test_typeable_character_outside_text_field_still_counts(self):
        """The same T press is a shortcut when no text field is focused.

        Single-key shortcuts remain countable during ordinary app use, such
        as tool keys that are not being typed into a field.
        """
        shortcut = self.save(Shortcut("t", "editor", (84,), "Insert tab stop"))
        self.press((84,), "t", text_field=False)
        self.assertEqual(self.recorded, ["t"])
        self.assertEqual(self.uses(shortcut), 1)

    def test_shift_typed_characters_in_text_field_do_not_count(self):
        """Shift+T and Shift+2 produce T and @, which are still typed text.

        Capital letters and Shift-typed symbols must not increment Times Used
        merely because Shift was held while the user was entering text.
        """
        letter = self.save(Shortcut("upper-t", "editor", (16, 84), "Capital T"))
        symbol = Shortcut("at", "editor", (16, 50), "At sign")
        self.store.save(symbol)
        self.observer.configure(self.store.shortcuts(), {self.app.id: self.app})
        self.press((16, 84), "T", text_field=True)
        self.press((16, 50), "@", text_field=True)
        self.assertEqual(self.recorded, [])
        self.assertEqual(self.uses(letter), 0)
        self.assertEqual(self.uses(symbol), 0)

    def test_typed_sequence_in_text_field_does_not_carry_over(self):
        """Typing gg into a text field must not complete a gg sequence.

        Ignored field characters also must not remain as sequence progress.
        After leaving the field, two fresh g presses are required to count.
        """
        shortcut = self.save(Shortcut("gg", "editor", (-1, 103, 103), "Go to top"))
        self.press((71,), "g", text_field=False)
        self.press((71,), "g", text_field=True)
        self.press((71,), "g", text_field=True)
        self.assertEqual(self.uses(shortcut), 0)
        self.press((71,), "g", text_field=False)
        self.assertEqual(self.uses(shortcut), 0)
        self.press((71,), "g", text_field=False)
        self.assertEqual(self.recorded, ["gg"])
        self.assertEqual(self.uses(shortcut), 1)

    def test_editing_and_navigation_keys_in_text_field_do_not_count(self):
        """Space, Enter, Tab, Backspace, Delete, arrows, Home and End edit text.

        Shortcuts bound to those keys must not gain Times Used while a text
        field is focused, including Shift+Arrow text selection.
        """
        rows = [
            Shortcut("space", "editor", (32,), "Space action"),
            Shortcut("enter", "editor", (13,), "Enter action"),
            Shortcut("tab", "editor", (9,), "Tab action"),
            Shortcut("backspace", "editor", (8,), "Backspace action"),
            Shortcut("delete", "editor", (46,), "Delete action"),
            Shortcut("left", "editor", (37,), "Left action"),
            Shortcut("home", "editor", (36,), "Home action"),
            Shortcut("end", "editor", (35,), "End action"),
            Shortcut("shift-left", "editor", (16, 37), "Select left"),
        ]
        self.store.save_many(rows)
        self.observer.configure(self.store.shortcuts(), {self.app.id: self.app})
        presses = [
            ((32,), " "),
            ((13,), ""),
            ((9,), ""),
            ((8,), ""),
            ((46,), ""),
            ((37,), ""),
            ((36,), ""),
            ((35,), ""),
            ((16, 37), ""),
        ]
        for keys, char in presses:
            self.press(keys, char, text_field=True)
        self.assertEqual(self.recorded, [])
        for row in rows:
            self.assertEqual(self.uses(row), 0, row.action)

    def test_uncertain_text_field_detection_keeps_counting(self):
        """If Click Less cannot tell that a text field is focused, keep counting.

        Best-effort detection must not hide a real T shortcut just because the
        foreground control type is unknown.
        """
        shortcut = self.save(Shortcut("t", "editor", (84,), "Insert tab stop"))
        self.observer.user.GetGUIThreadInfo = Mock(return_value=False)
        self.observer.observe_usage((84,), TARGET, False, lambda: "t")
        self.assertEqual(self.recorded, ["t"])
        self.assertEqual(self.uses(shortcut), 1)

    def test_passive_prompt_for_typeable_character_does_not_change_times_used(self):
        """A prompt for T can still be answered while a text field is focused.

        The answer is consumed as practice, so Times Used stays unchanged even
        though the same character would otherwise be ignored as typing.
        """
        QApplication.instance() or QApplication([])
        shortcut = Shortcut("t", "editor", (84,), "Insert tab stop")
        self.store.save(shortcut)
        window = MainWindow(self.store, monitor=False, discover=False)
        self.addCleanup(window.close)
        messages = patch("clickless.ui.QMessageBox.information")
        messages.start()
        self.addCleanup(messages.stop)
        window.observer.text_input_focused = lambda: True
        window.observer.configure(window.shortcuts, window.apps)
        started = time.monotonic()
        prompt = Prompt(shortcut, EDITOR, started, started + 30)
        window.trainer.pending = prompt
        window.observer.interception.arm(prompt)
        window.observer.skip_prompt = prompt
        blocked = window.observer.interception.intercept((84,), "t", TARGET, started + 1)
        self.assertTrue(blocked)
        window.observer.observe_usage((84,), TARGET, blocked, lambda: "t")
        window.on_chord((84,), TARGET, started + 1)
        self.assertIsNone(window.trainer.pending)
        saved = next(row for row in self.store.shortcuts() if row.id == shortcut.id)
        self.assertEqual(saved.uses, 0)
        self.assertEqual(window.rows[shortcut.id].text(4), "0")

    def fake_uia_element(self, control_type, class_name="", readonly=None):
        """Build a focused UI Automation element without talking to a live app."""
        element = Mock()
        element.CurrentControlType = control_type
        element.CurrentClassName = class_name
        if readonly is None:
            element.GetCurrentPattern.return_value = None
        else:
            pattern = Mock()
            value = Mock()
            value.CurrentIsReadOnly = readonly
            pattern.QueryInterface.return_value = value
            element.GetCurrentPattern.return_value = pattern
        return element

    def use_detectors(self, win32=False, element=None, uia_error=None):
        """Drive the real combined detector with mocked Win32 and UIA results."""
        self.observer.win32_text_input_focused = Mock(return_value=win32)
        uia = Mock()
        if uia_error:
            uia.GetFocusedElement.side_effect = uia_error
        else:
            uia.GetFocusedElement.return_value = element
        self.observer._uia = uia
        self.observer._uia_mod = Mock()
        return uia

    def test_uia_urlbar_counts_as_text_field_when_win32_misses(self):
        """Firefox-style URL bars are invisible to the Win32 caret check.

        If UI Automation reports a writable urlbar-input ComboBox, pressing T
        must not increment Times Used even though Win32 found no text field.
        """
        shortcut = self.save(Shortcut("t", "editor", (84,), "Insert tab stop"))
        self.use_detectors(
            win32=False,
            element=self.fake_uia_element(UIA_COMBOBOX, "urlbar-input textbox-input", False),
        )
        self.observer.observe_usage((84,), TARGET, False, lambda: "t")
        self.assertEqual(self.recorded, [])
        self.assertEqual(self.uses(shortcut), 0)

    def test_win32_text_field_still_ignores_typing_when_uia_misses(self):
        """A native Win32 text field remains enough to ignore typed characters.

        UI Automation can miss some classic edit controls. If Win32 reports a
        text field, pressing T must still leave Times Used unchanged.
        """
        shortcut = self.save(Shortcut("t", "editor", (84,), "Insert tab stop"))
        self.use_detectors(
            win32=True,
            element=self.fake_uia_element(50000, "Button", None),
        )
        self.observer.observe_usage((84,), TARGET, False, lambda: "t")
        self.assertEqual(self.recorded, [])
        self.assertEqual(self.uses(shortcut), 0)

    def test_both_detectors_unsure_keeps_counting(self):
        """If neither detector can identify a text field, keep ordinary counting.

        A real T shortcut must still increment Times Used when Win32 and UI
        Automation both report that the focused control is not text input.
        """
        shortcut = self.save(Shortcut("t", "editor", (84,), "Insert tab stop"))
        self.use_detectors(
            win32=False,
            element=self.fake_uia_element(UIA_DOCUMENT, "", None),
        )
        self.observer.observe_usage((84,), TARGET, False, lambda: "t")
        self.assertEqual(self.recorded, ["t"])
        self.assertEqual(self.uses(shortcut), 1)

    def test_uia_still_runs_when_win32_already_found_a_text_field(self):
        """Both detectors must run on every typeable usage check.

        A Win32 hit must not skip UI Automation, because the two checks are
        independent signals and the combined path always consults both.
        """
        shortcut = self.save(Shortcut("t", "editor", (84,), "Insert tab stop"))
        uia = self.use_detectors(
            win32=True,
            element=self.fake_uia_element(UIA_EDIT, "Edit", False),
        )
        self.observer.observe_usage((84,), TARGET, False, lambda: "t")
        self.observer.win32_text_input_focused.assert_called()
        uia.GetFocusedElement.assert_called()
        self.assertEqual(self.uses(shortcut), 0)

    def test_uia_edit_control_is_treated_as_text_input(self):
        """A focused UI Automation Edit control is an ordinary text field.

        Even with no Win32 caret, pressing T into that Edit must not increment
        a saved T shortcut.
        """
        shortcut = self.save(Shortcut("t", "editor", (84,), "Insert tab stop"))
        self.use_detectors(
            win32=False,
            element=self.fake_uia_element(UIA_EDIT, "Edit", False),
        )
        self.observer.observe_usage((84,), TARGET, False, lambda: "t")
        self.assertEqual(self.recorded, [])
        self.assertEqual(self.uses(shortcut), 0)

    def test_readonly_document_is_not_treated_as_text_input(self):
        """A focused page Document is not automatically a text box.

        If UI Automation reports a Document with no writable value, pressing T
        must still increment Times Used.
        """
        shortcut = self.save(Shortcut("t", "editor", (84,), "Insert tab stop"))
        self.use_detectors(
            win32=False,
            element=self.fake_uia_element(UIA_DOCUMENT, "", True),
        )
        self.observer.observe_usage((84,), TARGET, False, lambda: "t")
        self.assertEqual(self.recorded, ["t"])
        self.assertEqual(self.uses(shortcut), 1)

    def test_uia_failure_falls_back_to_win32(self):
        """A failed UI Automation query must not hide the Win32 result.

        If UI Automation throws, a Win32 text-field hit still ignores T, and a
        Win32 miss still lets T increment Times Used.
        """
        shortcut = self.save(Shortcut("t", "editor", (84,), "Insert tab stop"))
        self.use_detectors(win32=True, uia_error=RuntimeError("uia unavailable"))
        self.observer.observe_usage((84,), TARGET, False, lambda: "t")
        self.assertEqual(self.uses(shortcut), 0)
        self.recorded.clear()
        self.use_detectors(win32=False, uia_error=RuntimeError("uia unavailable"))
        self.observer.observe_usage((84,), TARGET, False, lambda: "t")
        self.assertEqual(self.recorded, ["t"])
        self.assertEqual(self.uses(shortcut), 1)
