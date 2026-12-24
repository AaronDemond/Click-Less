"""Exercise prompt routing through the Windows hook without installing a system hook."""
import ctypes
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QDialog

from clickless.storage import Application, Shortcut, Store
from clickless.trainer import Foreground
from clickless.ui import MainWindow


class PromptInterceptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        store = Store(Path(folder.name) / "test.db")
        self.target = Foreground(r"C:\Test\editor.exe", os.getpid() + 1)
        store.upsert_apps([Application("editor", "Editor", self.target.executable)])
        self.save = Shortcut("save", "editor", (17, 83), "Save")
        self.copy = Shortcut("copy", "editor", (17, 67), "Copy")
        self.escape = Shortcut("escape", "editor", (27,), "Dismiss")
        self.sequence = Shortcut("seq", "editor", (-1, 97, 97, 98), "Type aab")
        store.save_many([self.save, self.copy, self.escape, self.sequence])
        self.window = MainWindow(store, monitor=False, discover=False)
        self.addCleanup(self.window.close)
        messages = patch("clickless.ui.QMessageBox.information")
        messages.start()
        self.addCleanup(messages.stop)

        # Capture the production callback locally. Returning zero from the next
        # hook lets us distinguish forwarded events from ones Click Less ate.
        observer = self.window.observer
        observer.foreground = Mock(return_value=self.target)
        observer.user = Mock()
        observer.kernel = Mock()
        observer.user.GetMessageW.return_value = 0
        observer.user.CallNextHookEx.return_value = 0
        with patch.object(ctypes, "WINFUNCTYPE", return_value=lambda callback: callback, create=True):
            observer._listen()
        self.callback = observer.user.SetWindowsHookExW.call_args.args[1]

    def train(self, *order):
        """Use the normal setup dialog with deterministic prompt choices."""
        with patch.object(QDialog, "exec", return_value=QDialog.Accepted):
            self.window.choose_training()
        self.window.trainer.choose_training_shortcut = Mock(side_effect=order)
        self.window.training_tick(self.target)

    def press(self, vk, *modifiers, char="", repeat=False):
        """Return whether the hook suppressed down, optional repeat, and release."""
        observer = self.window.observer
        observer.user.GetAsyncKeyState.side_effect = lambda key: 0x8000 if key in modifiers else 0
        observer.typed_character = Mock(return_value=char)
        # KBDLLHOOKSTRUCT starts with vkCode. Zero the scan code, flags and time.
        event = (ctypes.c_uint32 * 6)(vk)
        messages = (0x100, 0x100, 0x101) if repeat else (0x100, 0x101)
        return tuple(self.callback(0, message, ctypes.addressof(event)) for message in messages)

    def test_training_blocks_answer_and_scores_once(self):
        """A held Ctrl+S must not save the document even after the prompt advances.
        Its initial press, repeat and release stay blocked, with a single point.
        """
        self.train(self.save, self.copy)
        self.assertEqual(self.press(83, 17, repeat=True), (1, 1, 1))
        self.assertEqual(self.window.training_score, 1)
        self.assertEqual(self.window.trainer.pending.shortcut, self.copy)

    def schedule_save(self):
        """Make Save due on the next normal automatic practice tick."""
        w = self.window
        w.practice_running = True
        w.trainer.last_app = (self.target.executable, self.target.pid)
        w.trainer.stable_since = time.monotonic() - 10
        w.trainer.next_check = 0
        w.trainer.rng = Mock()
        w.trainer.rng.random.return_value = 0
        w.trainer.rng.choices.return_value = [self.save]
        w.tick()
        self.assertIsNotNone(w.trainer.pending)

    def test_automatic_practice_blocks_answer(self):
        """A scheduled answer should dismiss the reminder without invoking Save.
        Keep the existing protection against immediately repeating that answer.
        """
        self.schedule_save()
        self.assertEqual(self.press(83, 17), (1, 1))
        self.assertIsNone(self.window.trainer.pending)
        self.assertEqual(self.press(83, 17), (1, 1))

    def test_different_shortcut_and_extra_modifier_pass_through(self):
        """Copy is also in the catalog, and Save As shares the requested key.
        Both must reach the editor and leave the Save prompt unanswered.
        """
        self.train(self.save)
        self.assertEqual(self.press(67, 17), (0, 0))
        self.assertEqual(self.press(83, 17, 16), (0, 0))
        self.assertEqual(self.window.training_score, 0)
        self.assertEqual(self.window.trainer.pending.shortcut, self.save)

    def test_same_chord_in_another_app_passes_through(self):
        """Save should work in the other app in either mode. Switching away
        cancels automatic practice's prompt, while Train keeps waiting.
        """
        other = Foreground("other.exe", self.target.pid + 1)
        self.schedule_save()
        self.window.observer.foreground.return_value = other
        self.assertEqual(self.press(83, 17), (0, 0))
        self.window.tick()
        self.assertIsNone(self.window.trainer.pending)
        self.window.observer.foreground.return_value = self.target
        self.assertEqual(self.press(83, 17), (0, 0))

        self.train(self.save)
        self.window.observer.foreground.return_value = other
        self.assertEqual(self.press(83, 17), (0, 0))
        self.assertEqual(self.window.training_score, 0)
        self.assertEqual(self.window.trainer.pending.shortcut, self.save)

    def test_advance_and_skip_release_previous_answers(self):
        """After Save, Copy, then Skip to Escape, there should be no stale
        reservation for either earlier shortcut, even within three seconds.
        """
        self.train(self.save, self.copy, self.escape)
        self.assertEqual(self.press(83, 17), (1, 1))
        self.assertEqual(self.press(83, 17), (0, 0))
        self.window.skip_training()
        self.assertEqual(self.press(67, 17), (0, 0))
        self.assertEqual(self.window.trainer.pending.shortcut, self.escape)
        self.assertEqual(self.window.training_score, 1)

    def test_stop_and_timeout_release_shortcut(self):
        """Stopping manually releases Save immediately. In a second session,
        the hook must also honor expiry before the next UI timer tick runs.
        """
        self.train(self.save)
        self.window.finish_training("Stopped")
        self.assertEqual(self.press(83, 17), (0, 0))
        self.train(self.save)
        self.window.trainer.pending.deadline = time.monotonic()
        self.assertEqual(self.press(83, 17), (0, 0))
        self.assertIsNone(self.window.training_app)

    def test_sequence_prefix_and_mismatch(self):
        """While typing aab, a wrong letter should reach the editor. Restarting
        with an extra a still ends in a valid aab, including the final b.
        """
        self.train(self.sequence, self.save)
        self.assertEqual(self.press(65, char="a"), (1, 1))
        self.assertEqual(self.press(88, char="x"), (0, 0))
        self.assertEqual(self.window.training_score, 0)
        for char in "aaab":
            self.assertEqual(self.press(ord(char.upper()), char=char), (1, 1))
        self.assertEqual(self.window.training_score, 1)

    def test_escape_as_skip_and_answer(self):
        """The first Escape skips Save. When prompted for Escape itself, the
        next press must earn a point without dismissing the editor's dialog.
        """
        self.train(self.save, self.escape, self.copy)
        self.assertEqual(self.press(27), (1, 1))
        self.assertEqual(self.window.training_score, 0)
        self.assertEqual(self.window.trainer.pending.shortcut, self.escape)
        self.assertEqual(self.press(27), (1, 1))
        self.assertEqual(self.window.training_score, 1)
        self.assertEqual(self.window.trainer.pending.shortcut, self.copy)
