"""Score V1 recall trials and percentages.

These checks use disposable databases and an offscreen MainWindow. They do not
open the user's catalog, install a keyboard hook, or run discovery.
"""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QMessageBox

from clickless.storage import Application, Shortcut, Store, format_recall_score
from clickless.trainer import Foreground
from clickless.score_dialog import ScoreDialog
from clickless.ui import MainWindow
from clickless.usage_dialog import UsageDialog


EDITOR = Application("editor", "Editor", r"C:\Test\editor.exe")


class ScoreV1Tests(unittest.TestCase):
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
        self.store.upsert_apps([EDITOR])
        self.save = Shortcut("save", EDITOR.id, (17, 83), "Save")
        self.copy = Shortcut("copy", EDITOR.id, (17, 67), "Copy")
        self.store.save_many([self.save, self.copy])
        self.unix_ms = 1_700_000_000_000
        unix = patch("clickless.ui.time.time", side_effect=self.next_unix_second)
        unix.start()
        self.addCleanup(unix.stop)
        messages = patch.object(QMessageBox, "information")
        messages.start()
        self.addCleanup(messages.stop)

    def next_unix_second(self):
        """Give each prompt a unique Unix-millisecond start ID."""
        self.unix_ms += 1
        return self.unix_ms / 1000

    def open_window(self, store=None):
        window = MainWindow(store or self.store, monitor=False, discover=False)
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

    def start_train(self, window, shortcut, hard=True):
        window.training_app = EDITOR.id
        window.training_hard = hard
        window.training_seconds = 30
        window.training_score = 0
        window.training_last = None
        window.training_category = None
        window.training_favorites_only = False
        window.observer.training = True
        window.trainer.choose_training_shortcut = Mock(return_value=shortcut)
        window.training_tick(self.target)
        self.assertIsNotNone(window.trainer.pending)

    def outcomes(self, store, shortcut_id=None):
        trials = store.stored_trials()
        if shortcut_id is None:
            rows = [trial for group in trials.values() for trial in group]
        else:
            rows = trials.get(shortcut_id, [])
        return [(row["mode"], row["outcome"], row["scored"]) for row in rows]

    def test_hidden_passive_success_and_timeout_set_the_passive_score(self):
        """A hidden Passive prompt that is answered in time is a scored success.

        The next hidden prompt that reaches its deadline is a fail. The Passive
        percentage is then one success out of those two stored trials, and Times
        Used stays unchanged because practice answers are not ordinary usage.
        """
        window = self.open_window()
        self.set_visibility(window, "hide")
        prompt = self.schedule_passive(window)
        window.on_chord(self.save.keys, self.target, prompt.started + 0.2)

        prompt = self.schedule_passive(window)
        prompt.deadline = window.trainer.clock() - 0.1
        window.tick()

        self.assertEqual(self.outcomes(self.store, self.save.id),
                         [("passive", "success", 1), ("passive", "fail", 0)])
        self.assertEqual(self.store.recall_score("passive"), (1, 2))
        self.assertEqual(self.store.recall_score("train"), (0, 0))
        self.assertEqual(format_recall_score(*self.store.recall_score("passive")), "50.00%")
        self.assertEqual(next(row.uses for row in self.store.shortcuts() if row.id == self.save.id), 0)
        window.show_scores()
        dialog = window.findChild(ScoreDialog)
        self.assertEqual(dialog.passive_value.text(), "50.00%")
        self.assertEqual(dialog.train_value.text(), "no score")

    def test_train_hard_mode_scores_stay_separate_from_shown_key_prompts(self):
        """Only Train hard-mode prompts belong in the Train score.

        A hard-mode success and a later hard-mode timeout update Train alone.
        A shown-key Train prompt and a Passive Show-shortcut prompt store
        nothing, so neither percentage moves when the keys were visible.
        """
        window = self.open_window()
        self.start_train(window, self.save, hard=True)
        prompt = window.trainer.pending
        window.on_chord(self.save.keys, self.target, prompt.started + 0.2)
        self.assertEqual(self.store.recall_score("train"), (1, 1))

        window.training_tick(self.target)
        prompt = window.trainer.pending
        self.assertIsNotNone(prompt)
        prompt.deadline = time.monotonic() - 0.1
        window.training_tick(self.target)
        self.assertEqual(self.outcomes(self.store, self.save.id),
                         [("train", "success", 1), ("train", "fail", 0)])
        self.assertEqual(self.store.recall_score("passive"), (0, 0))
        self.assertEqual(format_recall_score(*self.store.recall_score("train")), "50.00%")

        self.start_train(window, self.copy, hard=False)
        prompt = window.trainer.pending
        window.on_chord(self.copy.keys, self.target, prompt.started + 0.2)
        window.finish_training("Training stopped")

        self.set_visibility(window, "show")
        prompt = self.schedule_passive(window, self.copy)
        window.on_chord(self.copy.keys, self.target, prompt.started + 0.2)

        self.assertEqual(self.store.recall_score("train"), (1, 2))
        self.assertEqual(self.store.recall_score("passive"), (0, 0))
        self.assertEqual(self.outcomes(self.store, self.copy.id), [])

    def test_reveal_dismiss_skip_and_the_five_second_interrupt_rule(self):
        """Reveal is an immediate miss, and a later correct answer adds no second trial.

        Dismiss is always stored, even under five seconds. A Passive interrupt
        under five seconds stores nothing; the same interrupt at 5.0 seconds
        stores interrupt. A hard-mode Train skip stores skip.
        """
        window = self.open_window()
        self.now = 100.0
        window.trainer.clock = lambda: self.now

        self.set_visibility(window, "reveal")
        prompt = self.schedule_passive(window)
        window.reminder.reveal_button.click()
        window.on_chord(self.save.keys, self.target, prompt.started + 0.2)
        self.assertEqual(self.outcomes(self.store, self.save.id), [("passive", "reveal", 0)])

        self.set_visibility(window, "hide")
        self.schedule_passive(window)
        window.dismiss_reminder()
        self.assertEqual(self.outcomes(self.store, self.save.id)[-1], ("passive", "dismiss", 0))

        prompt = self.schedule_passive(window)
        other = Foreground(r"C:\Test\other.exe", self.target.pid + 1)
        window.observer.foreground.return_value = other
        self.now = prompt.started + 4.9
        window.tick()
        self.assertEqual(len(self.outcomes(self.store, self.save.id)), 2)

        window.observer.foreground.return_value = self.target
        prompt = self.schedule_passive(window)
        window.observer.foreground.return_value = other
        self.now = prompt.started + 5.0
        window.tick()
        self.assertEqual(self.outcomes(self.store, self.save.id)[-1], ("passive", "interrupt", 0))

        window.observer.foreground.return_value = self.target
        self.start_train(window, self.copy, hard=True)
        window.skip_training()
        self.assertEqual(self.outcomes(self.store, self.copy.id), [("train", "skip", 0)])

    def test_overall_percentage_pools_trials_and_empty_scores_say_no_score(self):
        """The overall Passive score uses every stored trial, not an average of shortcuts.

        Save has one success and one fail. Copy has one success. The pooled
        overall result is 2/3, while each shortcut keeps its own percentage.
        A mode with no trials stays empty and the popup shows no score.
        """
        start = 1_700_000_100_000
        self.store.record_trial(self.save.id, "passive", "hide", start, start + 800, "success", 0, 800, 30)
        self.store.record_trial(self.save.id, "passive", "hide", start + 10, start + 900, "fail", 0, 900, 30)
        self.store.record_trial(self.copy.id, "passive", "reveal", start + 20, start + 700, "success", 0, 700, 30)

        self.assertEqual(self.store.recall_score("passive", self.save.id), (1, 2))
        self.assertEqual(self.store.recall_score("passive", self.copy.id), (1, 1))
        self.assertEqual(self.store.recall_score("passive"), (2, 3))
        self.assertEqual(format_recall_score(2, 3), "66.67%")
        self.assertEqual(format_recall_score(*self.store.recall_score("train")), "no score")

        window = self.open_window()
        window.show_scores()
        scores = window.findChild(ScoreDialog)
        self.assertEqual(scores.passive_value.text(), "66.67%")
        self.assertEqual(scores.train_value.text(), "no score")

        dialog = UsageDialog(window, self.save, EDITOR.name, "Ctrl+S")
        self.addCleanup(dialog.close)
        self.assertIn("50.00%", dialog.passive_score.text())
        self.assertIn("no score", dialog.train_score.text())
