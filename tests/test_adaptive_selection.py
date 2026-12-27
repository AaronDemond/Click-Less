"""Adaptive Selection V1: mixed accuracy, cooldown, modes, Skip, and Settings.

These checks use disposable databases and an offscreen MainWindow. They do not
open the user's catalog, install a keyboard hook, or run discovery.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QDialogButtonBox, QLabel

from clickless.selection import mode1_weight, mode2_weight, smoothed_accuracy
from clickless.storage import Application, Shortcut, Store
from clickless.trainer import Foreground
from clickless.ui import MainWindow


EDITOR = Application("editor", "Editor", r"C:\Test\editor.exe")


class AdaptiveSelectionTests(unittest.TestCase):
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
        self.save = Shortcut("save", EDITOR.id, (17, 83), "Save", priority=5)
        self.copy = Shortcut("copy", EDITOR.id, (17, 67), "Copy", priority=5)
        self.paste = Shortcut("paste", EDITOR.id, (17, 86), "Paste", priority=5)
        self.store.save_many([self.save, self.copy, self.paste])

    def open_window(self, store=None):
        window = MainWindow(store or self.store, monitor=False, discover=False)
        self.addCleanup(window.close)
        window.observer.foreground = Mock(return_value=self.target)
        return window

    def record(self, shortcut_id, started_at, outcome, mode="passive"):
        scored_outcome = outcome
        revealed = 1 if outcome == "reveal" else 0
        self.store.record_trial(
            shortcut_id, mode, "hide", started_at, started_at + 400,
            scored_outcome, revealed, 400, 30)

    def capture_choices(self, trainer):
        captured = {}

        def choices(values, weights, k):
            captured["ids"] = [shortcut.id for shortcut in values]
            captured["weights"] = list(weights)
            return [values[0]]

        trainer.rng = Mock()
        trainer.rng.random.return_value = 0.0
        trainer.rng.choices.side_effect = choices
        return captured

    def edit_settings(self, window, edit, *, save=True):
        """Drive the real Settings dialog so assertion failures stay in unittest."""
        def interact(dialog):
            dialog.show()
            fields = {label.text(): label.buddy()
                      for label in dialog.findChildren(QLabel) if label.buddy() is not None}
            combos = {combo.accessibleName(): combo for combo in dialog.findChildren(QComboBox)}
            buttons = dialog.findChild(QDialogButtonBox)
            submit = buttons.button(QDialogButtonBox.Save)
            edit(fields, combos, submit)
            if save:
                self.assertTrue(submit.isEnabled())
                submit.click()
                self.assertEqual(dialog.result(), QDialog.Accepted)
            else:
                buttons.button(QDialogButtonBox.Cancel).click()
            return dialog.result()

        with patch.object(QDialog, "exec", interact):
            window.practice_dialog()

    def test_mode1_weights_follow_mixed_accuracy(self):
        """Mode 1 ranks two equal-priority shortcuts by mixed recall.

        Save has one hidden Passive success and one Train hard-mode success, so
        its smoothed accuracy is 0.75. Copy has two misses, so its smoothed
        accuracy is 0.25. With cooldown 1 both stay eligible, and the draw must
        use the Mode 1 formula rather than the old priority-only weights.
        """
        self.record(self.save.id, 1_700_000_000_000, "success", "passive")
        self.record(self.save.id, 1_700_000_000_010, "success", "train")
        self.record(self.copy.id, 1_700_000_000_020, "fail", "passive")
        self.record(self.copy.id, 1_700_000_000_030, "fail", "train")
        window = self.open_window()
        window.trainer.settings = {**window.trainer.settings, "cooldown": 1, "selection_mode": 1}
        captured = self.capture_choices(window.trainer)

        chosen = window.trainer.choose_training_shortcut([self.save, self.copy])

        save_weight = mode1_weight(5, smoothed_accuracy(2, 2), 0.70, 1.50)
        copy_weight = mode1_weight(5, smoothed_accuracy(0, 2), 0.70, 1.50)
        self.assertEqual(chosen.id, self.save.id)
        self.assertEqual(captured["ids"], [self.save.id, self.copy.id])
        self.assertAlmostEqual(captured["weights"][0], save_weight)
        self.assertAlmostEqual(captured["weights"][1], copy_weight)
        self.assertGreater(copy_weight, save_weight)

    def test_settings_save_reopen_and_change_the_next_draw(self):
        """Saved Adaptive Selection values survive reopen and drive the next draw.

        The dialog stores Mode 2, a recent window of 5 trials, cooldown 3, and
        0.80/0.20 weights. After the window is closed and the same database is
        opened again, those values are still present. A later Train choice then
        uses Mode 2 weights instead of the Mode 1 defaults.
        """
        window = self.open_window()

        def save_mode2(fields, combos, submit):
            combos["Selection mode"].setCurrentIndex(combos["Selection mode"].findData(2))
            combos["Accuracy window"].setCurrentIndex(combos["Accuracy window"].findData("recent"))
            fields["Recent trial count"].setText("5")
            fields["Cooldown"].setText("3")
            fields["Priority weight"].setText("0.80")

        self.edit_settings(window, save_mode2)
        window.close()
        self.store.close()
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        reopened = self.open_window()
        saved = reopened.store.get_settings()
        self.assertEqual(saved["selection_mode"], 2)
        self.assertEqual(saved["accuracy_window"], "recent")
        self.assertEqual(saved["recent_n"], 5)
        self.assertEqual(saved["cooldown"], 3)
        self.assertEqual(saved["mode2_priority_weight"], 0.80)
        self.assertEqual(saved["mode2_performance_weight"], 0.20)

        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        low = Shortcut("low", EDITOR.id, (17, 91), "Redo", priority=5)
        reopened.trainer.settings = {**reopened.trainer.settings, "cooldown": 1}
        captured = self.capture_choices(reopened.trainer)
        reopened.trainer.choose_training_shortcut([high, low])
        self.assertAlmostEqual(
            captured["weights"][0], mode2_weight(10, 0.50, 0.80, 0.20))
        self.assertAlmostEqual(
            captured["weights"][1], mode2_weight(5, 0.50, 0.80, 0.20))

    def test_recent_window_uses_start_time_not_insert_order(self):
        """Recent accuracy keeps the latest start time even if an older trial is stored later.

        A fail is recorded first at a later start time. A success with an earlier
        start time is then inserted, which is what a restore can do. With recent
        N = 1, mixed stats must still be the later fail, not the older success.
        """
        self.record(self.save.id, 1_700_000_002_000, "fail")
        self.record(self.save.id, 1_700_000_001_000, "success")

        self.assertEqual(self.store.mixed_trial_stats([self.save.id])[self.save.id], (1, 2))
        self.assertEqual(self.store.mixed_trial_stats([self.save.id], 1)[self.save.id], (0, 1))

        window = self.open_window()
        window.trainer.settings = {
            **window.trainer.settings,
            "cooldown": 1,
            "accuracy_window": "recent",
            "recent_n": 1,
            "selection_mode": 1,
        }
        captured = self.capture_choices(window.trainer)
        window.trainer.choose_training_shortcut([self.save, self.copy])
        recent_fail = mode1_weight(5, smoothed_accuracy(0, 1), 0.70, 1.50)
        unseen = mode1_weight(5, 0.50, 0.70, 1.50)
        self.assertAlmostEqual(captured["weights"][0], recent_fail)
        self.assertAlmostEqual(captured["weights"][1], unseen)

    def test_cooldown_ignores_ineligible_ids_survives_restart_and_remaps_merges(self):
        """Cooldown counts only currently eligible displays and follows merged IDs.

        With three eligible shortcuts and cooldown 3, the last two eligible
        displays stay blocked even when an ineligible ID sits between them.
        That history is still present after the database is reopened. A version
        merge then rewrites the discarded shortcut ID and keeps each original
        display as its own history entry.
        """
        window = self.open_window()
        window.trainer.settings = {**window.trainer.settings, "cooldown": 3, "selection_mode": 1}
        window.trainer.cooldown_history = [self.save.id, "deleted-id", self.copy.id]
        chosen = window.trainer.choose_training_shortcut([self.save, self.copy, self.paste])
        self.assertEqual(chosen.id, self.paste.id)

        self.store.save_cooldown_history(["save", "gone", "copy"])
        self.store.close()
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.assertEqual(self.store.cooldown_history(), ["save", "gone", "copy"])

        versions = {"old-app": 1, "new-app": 3}
        merged = Store(Path(self.path.parent) / "merge.sqlite3")
        self.addCleanup(merged.close)
        merged.upsert_apps([
            Application(app_id, "Editor", rf"C:\Editor\{version}\editor.exe")
            for app_id, version in versions.items()
        ])
        merged.save(Shortcut("old", "old-app", (17, 83), "Save"))
        merged.save(Shortcut("new", "new-app", (17, 83), "Save"))
        merged.save_cooldown_history(["old", "new", "old"])

        def identity(app):
            return ("editor-family", (True, (versions[app.id],), app.id))

        with patch("clickless.windows.product_version", side_effect=identity):
            merged.merge_discovered_apps([])
        self.assertEqual(merged.cooldown_history(), ["new", "new", "new"])

    def test_train_skip_avoids_the_skipped_shortcut_when_cooldown_is_one(self):
        """Skip still blocks an immediate Train repeat when cooldown blocks nobody.

        Cooldown 1 leaves every eligible shortcut available. After the first
        prompt is skipped, the next Train choice must be the other shortcut.
        A later choice with only that skipped shortcut remaining can still show
        it, because Skip never leaves Train with no candidate.
        """
        window = self.open_window()
        window.practice_settings = {**window.practice_settings, "cooldown": 1}
        window.store.save_settings(window.practice_settings)
        window.trainer.configure(window.practice_settings)
        window.training_app = EDITOR.id
        window.training_hard = False
        window.training_seconds = 30
        window.training_score = 0
        window.training_last = None
        window.training_skipped = False
        window.training_category = None
        window.training_favorites_only = False
        window.observer.training = True
        window.trainer.rng = Mock()
        window.trainer.rng.random.return_value = 0.0
        window.trainer.rng.choices.side_effect = lambda values, weights, k: [values[0]]

        window.training_tick(self.target)
        first = window.trainer.pending.shortcut.id
        window.skip_training()
        second = window.trainer.pending.shortcut.id
        self.assertNotEqual(first, second)
        self.assertIn(first, {self.save.id, self.copy.id, self.paste.id})
        self.assertIn(second, {self.save.id, self.copy.id, self.paste.id})

        only = next(row for row in (self.save, self.copy, self.paste) if row.id == first)
        chosen = window.trainer.choose_training_shortcut([only], first, skipped=True)
        self.assertEqual(chosen.id, first)

    def test_mode3_performance_pool_waits_for_mixed_history(self):
        """Mode 3 uses the performance pool only after a remaining shortcut has mixed history.

        A random draw of 0.70 lands in the default performance share. With no
        hidden Passive or Train hard-mode trials, that prompt falls back to the
        priority pool and weights shortcuts by priority. After Copy receives one
        Train hard-mode miss, the same draw stays in the performance pool and
        weights by weakness.
        """
        window = self.open_window()
        window.trainer.settings = {
            **window.trainer.settings, "cooldown": 1, "selection_mode": 3, "mode3_alpha": 0.70}
        captured = self.capture_choices(window.trainer)
        window.trainer.rng.random.return_value = 0.70
        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        low = Shortcut("low", EDITOR.id, (17, 91), "Redo", priority=1)

        window.trainer.choose_training_shortcut([high, low])
        self.assertAlmostEqual(captured["weights"][0], 10 ** 0.70)
        self.assertAlmostEqual(captured["weights"][1], 1 ** 0.70)

        self.record(self.copy.id, 1_700_000_003_000, "fail", "train")
        window.trainer.cooldown_history = []
        captured = self.capture_choices(window.trainer)
        window.trainer.rng.random.return_value = 0.70
        window.trainer.choose_training_shortcut([self.save, self.copy])
        self.assertAlmostEqual(captured["weights"][0], 0.50)
        self.assertAlmostEqual(captured["weights"][1], 1 - smoothed_accuracy(0, 1))

    def test_out_of_scope_results_leave_accuracy_unchanged_and_invalid_shares_do_not_save(self):
        """Shown keys, non-hard Train, and Times Used do not feed mixed accuracy.

        A shown-key Passive answer and a Train prompt without hard mode store no
        Score V1 trial, so mixed stats stay empty. Incrementing Times Used also
        leaves those stats unchanged. A later hidden Passive success does change
        them. Separately, Mode 3 shares that do not add to 1 disable Save, and
        cancelling the dialog leaves the previously saved shares in place.
        """
        window = self.open_window()
        window.practice_running = True
        window.trainer.last_app = (self.target.executable, self.target.pid)
        window.trainer.stable_since = window.trainer.clock() - 10
        window.trainer.next_check = 0
        window.trainer.rng = Mock()
        window.trainer.rng.random.return_value = 0
        window.trainer.rng.choices.return_value = [self.save]
        window.tick()
        prompt = window.trainer.pending
        window.on_chord(self.save.keys, self.target, prompt.started + 0.2)
        self.assertEqual(self.store.mixed_trial_stats([self.save.id])[self.save.id], (0, 0))

        window.training_app = EDITOR.id
        window.training_hard = False
        window.training_seconds = 30
        window.observer.training = True
        window.trainer.choose_training_shortcut = Mock(return_value=self.copy)
        window.training_tick(self.target)
        train_prompt = window.trainer.pending
        window.on_chord(self.copy.keys, self.target, train_prompt.started + 0.2)
        self.assertEqual(self.store.mixed_trial_stats([self.copy.id])[self.copy.id], (0, 0))

        self.store.increment(self.paste.id)
        self.assertEqual(self.store.mixed_trial_stats([self.paste.id])[self.paste.id], (0, 0))
        self.assertEqual(next(row.uses for row in self.store.shortcuts() if row.id == self.paste.id), 1)

        window.training_app = None
        window.observer.training = False
        window.cancel_prompt()
        window.practice_settings = {**window.practice_settings, "visibility": "hide", "cooldown": 1}
        window.trainer.configure(window.practice_settings)
        window.trainer.cooldown_history = []
        window.practice_running = True
        window.trainer.last_app = (self.target.executable, self.target.pid)
        window.trainer.stable_since = window.trainer.clock() - 10
        window.trainer.next_check = 0
        window.trainer.rng.choices.return_value = [self.save]
        window.tick()
        hidden = window.trainer.pending
        self.assertIsNotNone(hidden)
        self.assertEqual(hidden.shortcut.id, self.save.id)
        window.on_chord(self.save.keys, self.target, hidden.started + 0.2)
        self.assertEqual(self.store.mixed_trial_stats([self.save.id])[self.save.id], (1, 1))

        before = dict(window.store.get_settings())

        def reject_bad_shares(fields, combos, submit):
            combos["Selection mode"].setCurrentIndex(combos["Selection mode"].findData(3))
            fields["Priority share"].setText("0.50")
            fields["Performance share"].setText("0.30")
            fields["Random share"].setText("0.10")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, reject_bad_shares, save=False)
        self.assertEqual(window.store.get_settings(), before)
