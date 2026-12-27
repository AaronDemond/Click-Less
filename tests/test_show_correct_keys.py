"""Show Correct Keys: reveal a missed hidden shortcut, then continue.

These checks use disposable databases and an offscreen MainWindow. They do not
open the user's catalog, install a keyboard hook, or run discovery. Answer-view
waits are advanced by moving the three-second deadline into the past.
"""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QMessageBox

from clickless.storage import Application, Shortcut, Store
from clickless.trainer import Foreground
from clickless.ui import MainWindow


EDITOR = Application("editor", "Editor", r"C:\Test\editor.exe")


class ShowCorrectKeysTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "shortcuts.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.target = Foreground(EDITOR.executable, os.getpid() + 1)
        self.other = Foreground(r"C:\Test\other.exe", self.target.pid + 1)
        self.store.upsert_apps([EDITOR])
        self.save = Shortcut("save", EDITOR.id, (17, 83), "Save")
        self.copy = Shortcut("copy", EDITOR.id, (17, 67), "Copy")
        self.find = Shortcut("find", EDITOR.id, (17, 16, 70), "Find in files")
        self.escape = Shortcut("escape", EDITOR.id, (27,), "Dismiss")
        self.html = Shortcut("html", EDITOR.id, (17, 66), "<b>Bold</b>")
        self.store.save_many([self.save, self.copy, self.find, self.escape, self.html])
        self.unix_ms = 1_700_000_000_000
        unix = patch("clickless.ui.time.time", side_effect=self.next_unix_second)
        unix.start()
        self.addCleanup(unix.stop)
        self.messages = []
        messages = patch.object(QMessageBox, "information", side_effect=self.capture_message)
        messages.start()
        self.addCleanup(messages.stop)

    def next_unix_second(self):
        """Give each prompt a unique Unix-millisecond start ID."""
        self.unix_ms += 1
        return self.unix_ms / 1000

    def capture_message(self, parent, title, text, *args, **kwargs):
        """Keep closing-message text so tests can read it without a real dialog."""
        self.messages.append(text)
        return QMessageBox.Ok

    def open_window(self):
        window = MainWindow(self.store, monitor=False, discover=False)
        self.addCleanup(window.close)
        window.observer.foreground = Mock(return_value=self.target)
        return window

    def set_visibility(self, window, visibility):
        settings = dict(window.practice_settings)
        settings["visibility"] = visibility
        window.practice_settings = settings
        window.trainer.configure(settings)

    def schedule_passive(self, window, shortcut=None):
        """Make one automatic-practice prompt due on the next tick."""
        shortcut = shortcut or self.save
        window.practice_running = True
        window.trainer.last_app = (self.target.executable, self.target.pid)
        window.trainer.stable_since = window.trainer.clock() - 10
        window.trainer.next_check = 0
        window.trainer.rng = Mock()
        window.trainer.rng.random.return_value = 0
        window.trainer.rng.choices.return_value = [shortcut]
        window.tick()
        self.assertIsNotNone(window.trainer.pending)
        return window.trainer.pending

    def start_train(self, window, shortcuts, hard=True, needs_practice=False):
        """Start a Train session with a fixed prompt order."""
        window.training_app = EDITOR.id
        window.training_hard = hard
        window.training_seconds = 30
        window.training_score = 0
        window.training_last = None
        window.training_skipped = False
        window.training_category = None
        window.training_favorites_only = False
        window.training_ids = frozenset(shortcut.id for shortcut in shortcuts) if needs_practice else None
        window.training_missed = 0
        window.training_missed_ids = {}
        window.training_timeout_start = None
        window.observer.training = True
        window.trainer.choose_training_shortcut = Mock(side_effect=list(shortcuts))
        window.training_tick(self.target)
        self.assertIsNotNone(window.trainer.pending)
        return window.trainer.pending

    def expire_prompt(self, window):
        window.trainer.pending.deadline = window.trainer.clock() - 0.1

    def expire_answer(self, window):
        window.answer_prompt.deadline = time.monotonic() - 0.1

    def outcomes(self, shortcut_id):
        return [
            (row["mode"], row["outcome"], row["revealed"], row["scored"])
            for row in self.store.stored_trials().get(shortcut_id, [])
        ]

    def uses(self, shortcut_id):
        return next(row.uses for row in self.store.shortcuts() if row.id == shortcut_id)

    def blocked(self, window, keys):
        return window.observer.interception.intercept(
            keys, "", self.target, time.monotonic())

    def test_needs_practice_timeout_shows_keys_then_continues(self):
        """A missed Needs Practice prompt stores one fail, shows its keys, then continues.

        Hard mode hid Save. After the deadline the same reminder stays up with
        Ctrl+S, revealed stays false so the miss is not stored as a reveal, and
        the next prompt appears only after the three-second answer view ends.
        """
        window = self.open_window()
        self.start_train(window, [self.save, self.copy], hard=True, needs_practice=True)
        self.expire_prompt(window)
        window.training_tick(self.target)

        self.assertEqual(self.outcomes(self.save.id), [("train", "fail", 0, 0)])
        self.assertIsNone(window.trainer.pending)
        self.assertIsNotNone(window.answer_prompt)
        self.assertEqual(window.reminder.heading.full_text, "Missed · here is the shortcut")
        self.assertEqual(window.reminder.caps.keys, self.save.keys)
        self.assertFalse(window.reminder.revealed)
        self.assertTrue(window.reminder.isVisible())
        self.assertEqual(window.training_app, EDITOR.id)

        self.expire_answer(window)
        window.training_tick(self.target)
        self.assertIsNone(window.answer_prompt)
        self.assertEqual(window.trainer.pending.shortcut.id, self.copy.id)
        self.assertEqual(window.training_app, EDITOR.id)

    def test_passive_hide_timeout_shows_keys_then_closes(self):
        """A missed hidden Passive prompt stores one fail, shows its keys, then closes.

        With Hide shortcut, running out of time keeps the reminder in place,
        replaces the memory hint with Ctrl+S, and hides it after three seconds.
        """
        window = self.open_window()
        self.set_visibility(window, "hide")
        self.schedule_passive(window)
        self.expire_prompt(window)
        window.tick()

        self.assertEqual(self.outcomes(self.save.id), [("passive", "fail", 0, 0)])
        self.assertIsNone(window.trainer.pending)
        self.assertEqual(window.reminder.heading.full_text, "Missed · here is the shortcut")
        self.assertEqual(window.reminder.caps.keys, self.save.keys)
        self.assertFalse(window.reminder.revealed)
        self.assertIn("Closes in", window.reminder.footer.full_text)
        self.assertTrue(window.reminder.isVisible())

        self.expire_answer(window)
        window.tick()
        self.assertIsNone(window.answer_prompt)
        self.assertFalse(window.reminder.isVisible())

    def test_closing_list_orders_repeats_and_counts(self):
        """The closing list puts the most-missed shortcut first and counts repeats.

        Save is missed twice and Find in files is skipped once. The Hard mode
        message lists Save first with its count, then Find with its keys, and
        shows a count only when a shortcut was missed two or more times.
        """
        window = self.open_window()
        self.start_train(window, [self.save, self.save, self.find], hard=True)
        self.expire_prompt(window)
        window.training_tick(self.target)
        window.continue_after_answer()
        self.expire_prompt(window)
        window.training_tick(self.target)
        window.continue_after_answer()
        window.skip_training()
        window.finish_training("Training stopped")

        message = self.messages[-1]
        self.assertIn("Shortcuts to review:", message)
        save_line = "Save: Ctrl + S (missed 2 times)"
        find_line = "Find in files: Ctrl + Shift + F"
        self.assertIn(save_line, message)
        self.assertIn(find_line, message)
        self.assertLess(message.index(save_line), message.index(find_line))
        self.assertNotIn("Find in files: Ctrl + Shift + F (missed", message)

    def test_ordinary_hard_timeout_shows_keys_then_continues(self):
        """Ordinary Train no longer ends at the first Hard mode timeout.

        Missing Save stores one fail, shows Ctrl+S for the answer view, and
        then presents Copy. The session stays open, matching Needs Practice.
        """
        window = self.open_window()
        self.start_train(window, [self.save, self.copy], hard=True, needs_practice=False)
        self.expire_prompt(window)
        window.training_tick(self.target)

        self.assertEqual(window.training_app, EDITOR.id)
        self.assertEqual(self.outcomes(self.save.id), [("train", "fail", 0, 0)])
        self.assertEqual(window.reminder.caps.keys, self.save.keys)
        self.assertIn("Continues in", window.reminder.footer.full_text)

        window.continue_after_answer()
        self.assertEqual(window.training_app, EDITOR.id)
        self.assertEqual(window.trainer.pending.shortcut.id, self.copy.id)
        self.assertIsNone(window.answer_prompt)

    def test_ordinary_hard_skip_shows_keys_then_continues(self):
        """Skipping an ordinary Hard mode prompt shows the keys, then continues.

        Skip stores skip, the reminder heading says the shortcut was skipped,
        and Next opens the following prompt without ending the session.
        """
        window = self.open_window()
        self.start_train(window, [self.save, self.copy], hard=True)
        window.skip_training()

        self.assertEqual(self.outcomes(self.save.id), [("train", "skip", 0, 0)])
        self.assertEqual(window.reminder.heading.full_text, "Skipped · here is the shortcut")
        self.assertEqual(window.reminder.skip_button.text(), "Next · Esc")
        self.assertEqual(window.training_app, EDITOR.id)

        window.skip_training()
        self.assertEqual(window.trainer.pending.shortcut.id, self.copy.id)
        self.assertEqual(self.outcomes(self.save.id), [("train", "skip", 0, 0)])

    def test_trying_shown_shortcut_is_blocked_and_adds_nothing(self):
        """Pressing the shown shortcut during the answer view cannot act or score.

        In Train and in Passive, Ctrl+S is reserved while Save is on screen.
        The press adds no point, trial, or Times Used. After the view ends,
        the same chord is no longer reserved.
        """
        window = self.open_window()
        self.start_train(window, [self.save, self.copy], hard=True)
        window.skip_training()
        self.assertTrue(self.blocked(window, self.save.keys))
        window.on_chord(self.save.keys, self.target, time.monotonic())
        self.assertEqual(window.training_score, 0)
        self.assertEqual(self.outcomes(self.save.id), [("train", "skip", 0, 0)])
        self.assertEqual(self.uses(self.save.id), 0)
        window.continue_after_answer()
        self.assertFalse(self.blocked(window, self.save.keys))

        window.finish_training("Training stopped")
        self.set_visibility(window, "hide")
        self.schedule_passive(window)
        self.expire_prompt(window)
        window.tick()
        self.assertTrue(self.blocked(window, self.save.keys))
        window.on_chord(self.save.keys, self.target, time.monotonic())
        self.assertEqual(self.outcomes(self.save.id)[-1], ("passive", "fail", 0, 0))
        self.assertEqual(len(self.outcomes(self.save.id)), 2)
        self.assertEqual(self.uses(self.save.id), 0)
        self.expire_answer(window)
        window.tick()
        self.assertFalse(self.blocked(window, self.save.keys))

    def test_next_and_escape_continue_unless_escape_is_the_answer(self):
        """Next and Escape end the Train answer view at once and store nothing extra.

        Escape is consumed as Next while Save is showing. When the shown
        shortcut is Escape itself, pressing Escape leaves the view up and only
        the Next button continues.
        """
        window = self.open_window()
        self.start_train(window, [self.save, self.copy, self.escape, self.save], hard=True)
        window.skip_training()
        window.reminder.skip_button.click()
        self.assertEqual(window.trainer.pending.shortcut.id, self.copy.id)
        self.assertEqual(self.outcomes(self.save.id), [("train", "skip", 0, 0)])

        window.skip_training()
        window.on_chord((27,), self.target, window.answer_prompt.started + 0.05)
        self.assertEqual(window.trainer.pending.shortcut.id, self.escape.id)
        self.assertEqual(self.outcomes(self.copy.id), [("train", "skip", 0, 0)])

        window.skip_training()
        self.assertEqual(window.answer_prompt.shortcut.id, self.escape.id)
        self.assertEqual(window.reminder.skip_button.text(), "Next")
        window.on_chord((27,), self.target, window.answer_prompt.started + 0.05)
        self.assertIsNotNone(window.answer_prompt)
        self.assertIsNone(window.trainer.pending)
        window.skip_training()
        self.assertEqual(window.trainer.pending.shortcut.id, self.save.id)
        self.assertEqual(self.outcomes(self.escape.id), [("train", "skip", 0, 0)])

    def test_stop_during_answer_view_adds_no_second_miss(self):
        """Stop Training during the answer view does not record the same miss twice.

        The timeout already stored one fail. Ending the session while those
        keys are still showing leaves a single trial for Save.
        """
        window = self.open_window()
        self.start_train(window, [self.save, self.copy], hard=True, needs_practice=True)
        self.expire_prompt(window)
        window.training_tick(self.target)
        self.assertIsNotNone(window.answer_prompt)
        window.finish_training("Training stopped")

        self.assertEqual(self.outcomes(self.save.id), [("train", "fail", 0, 0)])
        self.assertIsNone(window.training_app)
        self.assertIsNone(window.answer_prompt)
        self.assertIn("Save: Ctrl + S", self.messages[-1])

    def test_passive_leave_hides_answer_and_early_leave_never_shows_it(self):
        """Passive answers hide at once on leave, and an early leave never shows them.

        Switching apps or closing the reminder during the three-second view
        hides it and stores nothing extra. Closing or switching before the
        deadline records the usual miss or interrupt and never opens the view.
        """
        window = self.open_window()
        self.set_visibility(window, "hide")

        self.schedule_passive(window)
        self.expire_prompt(window)
        window.tick()
        window.observer.foreground.return_value = self.other
        window.tick()
        self.assertIsNone(window.answer_prompt)
        self.assertFalse(window.reminder.isVisible())
        self.assertEqual(self.outcomes(self.save.id), [("passive", "fail", 0, 0)])

        window.observer.foreground.return_value = self.target
        self.schedule_passive(window)
        self.expire_prompt(window)
        window.tick()
        window.dismiss_reminder()
        self.assertIsNone(window.answer_prompt)
        self.assertFalse(window.reminder.isVisible())
        self.assertEqual(len(self.outcomes(self.save.id)), 2)

        self.schedule_passive(window)
        window.dismiss_reminder()
        self.assertIsNone(window.answer_prompt)
        self.assertEqual(self.outcomes(self.save.id)[-1], ("passive", "dismiss", 0, 0))

        prompt = self.schedule_passive(window)
        window.observer.foreground.return_value = self.other
        window.trainer.clock = lambda: prompt.started + 5.0
        window.tick()
        self.assertIsNone(window.answer_prompt)
        self.assertFalse(window.reminder.isVisible())
        self.assertEqual(self.outcomes(self.save.id)[-1], ("passive", "interrupt", 0, 0))

    def test_visible_keys_do_not_open_answer_view(self):
        """No answer view appears when the keys were already visible.

        Train with Hard mode off continues after a timeout. Passive with Show
        shortcut hides at timeout. A Reveal-button prompt that was revealed
        also hides at timeout, because the keys were already showing.
        """
        window = self.open_window()
        self.start_train(window, [self.save, self.copy], hard=False)
        self.expire_prompt(window)
        window.training_tick(self.target)
        self.assertIsNone(window.answer_prompt)
        self.assertEqual(window.trainer.pending.shortcut.id, self.copy.id)
        window.finish_training("Training stopped")

        self.set_visibility(window, "show")
        self.schedule_passive(window, self.copy)
        self.expire_prompt(window)
        window.tick()
        self.assertIsNone(window.answer_prompt)
        self.assertFalse(window.reminder.isVisible())

        self.set_visibility(window, "reveal")
        self.schedule_passive(window, self.save)
        window.reminder.reveal_button.click()
        self.expire_prompt(window)
        window.tick()
        self.assertIsNone(window.answer_prompt)
        self.assertFalse(window.reminder.isVisible())
        self.assertEqual(self.outcomes(self.save.id)[-1], ("passive", "reveal", 1, 0))

    def test_due_passive_prompt_waits_for_answer_view(self):
        """A Passive prompt that is already due waits until the answer closes.

        After a hidden timeout, the scheduler is held even if the next check
        time has passed. The following prompt appears only after the answer
        view ends.
        """
        window = self.open_window()
        self.set_visibility(window, "hide")
        self.schedule_passive(window, self.save)
        self.expire_prompt(window)
        window.tick()
        window.trainer.next_check = 0
        window.trainer.rng.choices.return_value = [self.copy]
        window.tick()
        self.assertIsNotNone(window.answer_prompt)
        self.assertIsNone(window.trainer.pending)

        self.expire_answer(window)
        window.tick()
        self.assertIsNone(window.answer_prompt)
        window.trainer.next_check = 0
        window.tick()
        self.assertEqual(window.trainer.pending.shortcut.id, self.copy.id)

    def test_late_passive_key_records_fail_and_shows_answer(self):
        """A correct Passive press just after the deadline is still a miss.

        The shared timeout path stores one fail and shows the keys, even when
        the shortcut arrives before the next timer tick.
        """
        window = self.open_window()
        self.set_visibility(window, "hide")
        prompt = self.schedule_passive(window)
        prompt.deadline = window.trainer.clock() - 0.1
        window.on_chord(self.save.keys, self.target, time.monotonic())

        self.assertEqual(self.outcomes(self.save.id), [("passive", "fail", 0, 0)])
        self.assertIsNone(window.trainer.pending)
        self.assertIsNotNone(window.answer_prompt)
        self.assertEqual(window.reminder.caps.keys, self.save.keys)
        self.assertEqual(window.training_score, 0)

    def test_closing_list_plain_text_deleted_and_overflow(self):
        """The closing list keeps unusual action text, drops deleted rows, and caps at 10.

        An action containing <b> is stored in the plain closing message as
        written. A shortcut deleted before the session ends is left off. After
        11 misses, the list shows 10 lines and then “and 1 more”.
        """
        extras = [
            Shortcut(f"extra-{index}", EDITOR.id, (17, 70 + index), f"Extra {index}")
            for index in range(11)
        ]
        self.store.save_many(extras)
        window = self.open_window()
        window.training_app = EDITOR.id
        window.training_hard = True
        window.training_score = 0
        window.training_ids = None
        window.training_missed_ids = {self.html.id: 1, "gone": 2}
        window.finish_training("Training stopped")
        html_message = self.messages[-1]
        self.assertIn("<b>Bold</b>: Ctrl + B", html_message)
        self.assertNotIn("gone", html_message)

        window.training_app = EDITOR.id
        window.training_hard = True
        window.training_score = 0
        window.training_ids = None
        window.training_missed_ids = {shortcut.id: 1 for shortcut in extras}
        window.finish_training("Training stopped")
        overflow = self.messages[-1]
        listed = [line for line in overflow.splitlines() if line.startswith("Extra ")]
        self.assertEqual(len(listed), 10)
        self.assertIn("and 1 more", overflow)

        window.training_app = EDITOR.id
        window.training_hard = True
        window.training_ids = None
        window.training_missed_ids = {self.html.id: 1}
        self.store.delete_many([self.html.id])
        window.finish_training("Training stopped")
        self.assertNotIn("<b>Bold</b>", self.messages[-1])
        self.assertNotIn("Shortcuts to review:", self.messages[-1])

    def test_ordinary_unattended_timeouts_end_the_session(self):
        """Two idle ordinary timeouts in a row end the session.

        The first miss shows the keys. After that view, a second timeout with
        no input since the first prompt appeared stops training and stores
        both misses.
        """
        window = self.open_window()
        idle = Foreground(EDITOR.executable, self.target.pid, idle_seconds=1000)
        window.observer.foreground = Mock(return_value=idle)
        self.start_train(window, [self.save, self.copy], hard=True)
        self.expire_prompt(window)
        window.training_tick(idle)
        self.assertIsNotNone(window.answer_prompt)
        window.continue_after_answer()
        self.assertEqual(window.trainer.pending.shortcut.id, self.copy.id)

        self.expire_prompt(window)
        window.training_tick(idle)
        self.assertIsNone(window.training_app)
        self.assertIsNone(window.answer_prompt)
        self.assertEqual(self.outcomes(self.save.id), [("train", "fail", 0, 0)])
        self.assertEqual(self.outcomes(self.copy.id), [("train", "fail", 0, 0)])
        self.assertIn("no keyboard or mouse input", self.messages[-1])

    def test_hard_mode_off_timeout_continues_without_answer_view(self):
        """Ordinary Train with Hard mode off continues after a timeout.

        The keys were already visible, so the session moves straight to the
        next shortcut and does not open the answer view.
        """
        window = self.open_window()
        self.start_train(window, [self.save, self.copy], hard=False)
        self.expire_prompt(window)
        window.training_tick(self.target)
        self.assertEqual(window.training_app, EDITOR.id)
        self.assertIsNone(window.answer_prompt)
        self.assertEqual(window.trainer.pending.shortcut.id, self.copy.id)
        self.assertEqual(self.outcomes(self.save.id), [])
