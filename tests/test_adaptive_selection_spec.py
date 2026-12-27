"""Adaptive Selection V1 tests derived from Docs/spec/Adaptive Selection V1.md.

Each test names its plan ID. Expected weights and smoothed accuracy are computed
from the spec formulas, not from the implementation. The suite uses disposable
databases and an offscreen MainWindow. It does not open the user's catalog,
install a keyboard hook, or run discovery.
"""
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QDialogButtonBox, QLabel

from clickless.backup import format_backup, parse_backup
from clickless.storage import Application, Shortcut, Store
from clickless.trainer import Foreground
from clickless.ui import MainWindow


EDITOR = Application("editor", "Editor", r"C:\Test\editor.exe")


def spec_accuracy(successes, attempts):
    """Laplace-smoothed mixed accuracy from Adaptive Selection V1."""
    return (successes + 1) / (attempts + 2)


def spec_mode1(priority, accuracy, alpha=0.70, k=1.50):
    """Mode 1 weight W = P^α × (1 + k(1 − A))."""
    return (priority ** alpha) * (1 + k * (1 - accuracy))


def spec_mode2(priority, accuracy, priority_weight=0.60, performance_weight=0.40):
    """Mode 2 weight W = w_p × (P / 10) + w_f × (1 − A)."""
    return priority_weight * (priority / 10) + performance_weight * (1 - accuracy)


class AdaptiveSelectionSpecTests(unittest.TestCase):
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
        self.next_start = 1_700_000_000_000

    def open_window(self, store=None):
        window = MainWindow(store or self.store, monitor=False, discover=False)
        self.addCleanup(window.close)
        window.observer.foreground = Mock(return_value=self.target)
        return window

    def record(self, shortcut_id, outcome, mode="passive", visibility="hide", started_at=None):
        if started_at is None:
            self.next_start += 10
            started_at = self.next_start
        revealed = 1 if outcome == "reveal" else 0
        self.store.record_trial(
            shortcut_id, mode, visibility, started_at, started_at + 400,
            outcome, revealed, 400, 30)
        return started_at

    def record_many(self, shortcut_id, successes, misses, mode="passive"):
        for _ in range(successes):
            self.record(shortcut_id, "success", mode)
        for _ in range(misses):
            self.record(shortcut_id, "fail", mode)

    def apply_selection(self, window, **values):
        settings = {**window.trainer.settings, "cooldown": 1, **values}
        window.practice_settings = {**window.practice_settings, **settings}
        window.trainer.configure(window.practice_settings)
        window.trainer.cooldown_history = []

    def capture_draw(self, trainer, pool_pick=0.0):
        captured = {}

        def choices(values, weights, k):
            captured["ids"] = [shortcut.id for shortcut in values]
            captured["weights"] = list(weights)
            captured["priorities"] = [shortcut.priority for shortcut in values]
            return [values[0]]

        trainer.rng = Mock()
        trainer.rng.random.return_value = pool_pick
        trainer.rng.choices.side_effect = choices
        return captured

    def choose(self, window, candidates, skipped_id=None, skipped=False):
        return window.trainer.choose_training_shortcut(
            candidates, skipped_id, skipped=skipped)

    def edit_settings(self, window, edit, *, save=True):
        def interact(dialog):
            dialog.show()
            fields = {label.text(): label.buddy()
                      for label in dialog.findChildren(QLabel) if label.buddy() is not None}
            combos = {combo.accessibleName(): combo for combo in dialog.findChildren(QComboBox)}
            buttons = dialog.findChild(QDialogButtonBox)
            submit = buttons.button(QDialogButtonBox.Save)
            edit(fields, combos, submit, dialog)
            if save:
                self.assertTrue(submit.isEnabled())
                submit.click()
                self.assertEqual(dialog.result(), QDialog.Accepted)
            else:
                buttons.button(QDialogButtonBox.Cancel).click()
            return dialog.result()

        with patch.object(QDialog, "exec", interact):
            window.practice_dialog()

    def extra_shortcuts(self, count, start_key=65):
        rows = []
        for index in range(count):
            row = Shortcut(
                f"extra-{index}", EDITOR.id, (17, start_key + index),
                f"Extra {index}", priority=5)
            rows.append(row)
        self.store.save_many(rows)
        return rows

    def schedule_passive(self, window, shortcut=None):
        window.practice_running = True
        window.trainer.last_app = (self.target.executable, self.target.pid)
        window.trainer.stable_since = window.trainer.clock() - 10
        window.trainer.next_check = 0
        if shortcut is not None:
            window.trainer.rng = Mock()
            window.trainer.rng.random.return_value = 0
            window.trainer.rng.choices.return_value = [shortcut]

    def start_train(self, window, hard=False):
        window.training_app = EDITOR.id
        window.training_hard = hard
        window.training_seconds = 30
        window.training_score = 0
        window.training_last = None
        window.training_skipped = False
        window.training_category = None
        window.training_favorites_only = False
        window.observer.training = True

    def test_T001_unset_store_uses_mode1_lifetime_defaults(self):
        """T001: a new store chooses with Mode 1, lifetime accuracy, and default knobs.

        No selection keys are saved. Two unseen priority-5 shortcuts must receive
        the Mode 1 default weights that use A = 0.50.
        """
        window = self.open_window()
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        expected = spec_mode1(5, 0.50)
        self.assertEqual(captured["ids"], [self.save.id, self.copy.id])
        self.assertAlmostEqual(captured["weights"][0], expected)
        self.assertAlmostEqual(captured["weights"][1], expected)

    def test_T002_mode1_default_weights_use_half_accuracy(self):
        """T002: Mode 1 default weights for two unseen priority-5 shortcuts.

        With no mixed trials, A is 0.50, so each weight is 5^0.70 × (1 + 1.50 × 0.50).
        """
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        expected = spec_mode1(5, spec_accuracy(0, 0))
        self.assertAlmostEqual(captured["weights"][0], expected)
        self.assertAlmostEqual(captured["weights"][1], expected)

    def test_T003_mode1_worked_weight_for_priority_10(self):
        """T003: the spec's Mode 1 worked row for priority 10 and A = 0.50.

        An unseen priority-10 shortcut must receive weight 8.771 within 0.0005.
        """
        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        self.store.save(high)
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [high, self.save])
        self.assertAlmostEqual(captured["weights"][0], 8.771, places=3)
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(10, 0.50))

    def test_T004_mode2_default_weight_for_priority_5(self):
        """T004: the spec's Mode 2 worked row for priority 5 and A = 0.50.

        Default weights 0.60 and 0.40 must produce W = 0.50.
        """
        window = self.open_window()
        self.apply_selection(window, selection_mode=2)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(captured["weights"][0], 0.50)
        self.assertAlmostEqual(captured["weights"][1], 0.50)

    def test_T005_lifetime_window_pools_hide_and_train_trials(self):
        """T005: lifetime A pools one hidden Passive success and one Train success.

        Mixed stats must report 2 successes and 2 attempts for that shortcut.
        """
        self.record(self.save.id, "success", "passive")
        self.record(self.save.id, "success", "train")
        self.assertEqual(self.store.mixed_trial_stats([self.save.id])[self.save.id], (2, 2))

    def test_T006_eight_successes_two_misses_smooth_to_075(self):
        """T006: 8 successes and 2 misses smooth to 0.75.

        Mode 1 must use that smoothed A, not the raw 0.80 percentage.
        """
        self.record_many(self.save.id, 8, 2)
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(5, 0.75))
        self.assertAlmostEqual(spec_accuracy(8, 10), 0.75)

    def test_T007_mode3_priority_share_one_draws_by_priority_power(self):
        """T007: Mode 3 with priority share 1.00 draws by P^α.

        Priority 10 and priority 1 must receive 10^0.70 and 1^0.70.
        """
        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        low = Shortcut("low", EDITOR.id, (17, 91), "Redo", priority=1)
        self.store.save_many([high, low])
        window = self.open_window()
        self.apply_selection(
            window, selection_mode=3, mode3_priority_share=1.00,
            mode3_performance_share=0.00, mode3_random_share=0.00, mode3_alpha=0.70)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [high, low])
        self.assertAlmostEqual(captured["weights"][0], 10 ** 0.70)
        self.assertAlmostEqual(captured["weights"][1], 1 ** 0.70)

    def test_T008_saved_mode2_settings_drive_the_next_draw(self):
        """T008: saving Mode 2 weights 0.80 and 0.20 changes the next Train draw.

        After Save, priority 10 and priority 5 with A = 0.50 must use those weights.
        """
        window = self.open_window()

        def save_mode2(fields, combos, submit, dialog):
            combos["Selection mode"].setCurrentIndex(combos["Selection mode"].findData(2))
            fields["Priority weight"].setText("0.80")

        self.edit_settings(window, save_mode2)
        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        self.store.save(high)
        self.apply_selection(window, cooldown=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [high, self.save])
        self.assertAlmostEqual(captured["weights"][0], spec_mode2(10, 0.50, 0.80, 0.20))
        self.assertAlmostEqual(captured["weights"][1], spec_mode2(5, 0.50, 0.80, 0.20))

    def test_T009_passive_and_train_read_the_same_mixed_accuracy(self):
        """T009: Passive and Train both rank with the same mixed A.

        Save has one hidden Passive miss and Copy has one Train hard-mode miss.
        Both choice paths must produce the same Mode 1 weights.
        """
        self.record(self.save.id, "fail", "passive")
        self.record(self.copy.id, "fail", "train")
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        train_draw = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        window.trainer.cooldown_history = []
        passive_draw = self.capture_draw(window.trainer)
        window.trainer._choose_shortcut([self.save, self.copy])
        expected = [
            spec_mode1(5, spec_accuracy(0, 1)),
            spec_mode1(5, spec_accuracy(0, 1)),
        ]
        self.assertEqual(train_draw["weights"], passive_draw["weights"])
        self.assertAlmostEqual(train_draw["weights"][0], expected[0])
        self.assertAlmostEqual(train_draw["weights"][1], expected[1])

    def test_T010_reveal_button_passive_trial_feeds_accuracy(self):
        """T010: a Reveal-button Passive miss feeds mixed A.

        One reveal miss must smooth to 1/3, matching the spec's 0.333 row.
        """
        self.record(self.save.id, "reveal", "passive", visibility="reveal")
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(5, spec_accuracy(0, 1)))
        self.assertAlmostEqual(spec_accuracy(0, 1), 0.333, places=3)

    def test_T011_recent_n_one_keeps_only_the_latest_start_time(self):
        """T011: recent N = 1 uses only the latest mixed trial by start time.

        An older success and a later miss must leave Save on the miss, A = 1/3.
        """
        self.record(self.save.id, "success", started_at=1_700_000_001_000)
        self.record(self.save.id, "fail", started_at=1_700_000_002_000)
        window = self.open_window()
        self.apply_selection(window, selection_mode=1, accuracy_window="recent", recent_n=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(5, spec_accuracy(0, 1)))

    def test_T012_recent_n_1000_is_accepted(self):
        """T012: recent trial count 1000 is inside the allowed range and saves."""
        window = self.open_window()

        def save_n(fields, combos, submit, dialog):
            combos["Accuracy window"].setCurrentIndex(combos["Accuracy window"].findData("recent"))
            fields["Recent trial count"].setText("1000")

        self.edit_settings(window, save_n)
        self.assertEqual(window.store.get_settings()["recent_n"], 1000)

    def test_T013_cooldown_one_leaves_every_shortcut_available(self):
        """T013: C = 1 blocks nobody, even when Save was just shown."""
        window = self.open_window()
        self.apply_selection(window, selection_mode=1, cooldown=1)
        window.trainer.cooldown_history = [self.save.id]
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy, self.paste])
        self.assertEqual(captured["ids"], [self.save.id, self.copy.id, self.paste.id])

    def test_T014_cooldown_100_is_accepted(self):
        """T014: cooldown 100 is inside the allowed range and saves."""
        window = self.open_window()

        def save_c(fields, combos, submit, dialog):
            fields["Cooldown"].setText("100")

        self.edit_settings(window, save_c)
        self.assertEqual(window.store.get_settings()["cooldown"], 100)

    def test_T015_cooldown_10_waits_for_nine_other_eligible_prompts(self):
        """T015: with C = 10 and 10 eligible shortcuts, Save stays out for 9 others.

        After Save appears, eight other prompts still leave Save blocked. The
        ninth other prompt then allows Save to return.
        """
        extras = self.extra_shortcuts(7, start_key=100)
        eligible = [self.save, self.copy, self.paste, *extras]
        window = self.open_window()
        self.apply_selection(window, selection_mode=1, cooldown=10)
        window.trainer.cooldown_history = [self.save.id] + [row.id for row in eligible[1:9]]
        captured = self.capture_draw(window.trainer)
        chosen = self.choose(window, eligible)
        self.assertNotEqual(chosen.id, self.save.id)
        if "ids" in captured:
            self.assertNotIn(self.save.id, captured["ids"])
        window.trainer.cooldown_history = [self.save.id] + [row.id for row in eligible[1:10]]
        captured = self.capture_draw(window.trainer)
        chosen = self.choose(window, eligible)
        self.assertEqual(chosen.id, self.save.id)
        if "ids" in captured:
            self.assertIn(self.save.id, captured["ids"])

    def test_T016_mode1_alpha_zero_equalizes_priority_bases(self):
        """T016: α = 0.00 makes every positive priority base equal to 1."""
        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        low = Shortcut("low", EDITOR.id, (17, 91), "Redo", priority=1)
        self.store.save_many([high, low])
        window = self.open_window()
        self.apply_selection(window, selection_mode=1, mode1_alpha=0.00, mode1_k=1.50)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [high, low])
        expected = spec_mode1(10, 0.50, alpha=0.00, k=1.50)
        self.assertAlmostEqual(captured["weights"][0], expected)
        self.assertAlmostEqual(captured["weights"][1], expected)

    def test_T017_mode1_k_zero_uses_priority_only(self):
        """T017: k = 0.00 turns the failure term off.

        Two priority-5 shortcuts with different histories must receive the same
        priority-only weight 5^0.70.
        """
        self.record_many(self.copy.id, 0, 2)
        window = self.open_window()
        self.apply_selection(window, selection_mode=1, mode1_k=0.00)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        expected = spec_mode1(5, 0.50, k=0.00)
        self.assertAlmostEqual(captured["weights"][0], expected)
        self.assertAlmostEqual(captured["weights"][1], expected)

    def test_T018_mode2_priority_weight_zero_uses_weakness_only(self):
        """T018: w_p = 0.00 makes Mode 2 ignore priority and use 1 − A."""
        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        low = Shortcut("low", EDITOR.id, (17, 91), "Redo", priority=1)
        self.store.save_many([high, low])
        self.record_many(high.id, 0, 2)
        window = self.open_window()
        self.apply_selection(
            window, selection_mode=2, mode2_priority_weight=0.00, mode2_performance_weight=1.00)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [high, low])
        self.assertAlmostEqual(captured["weights"][0], 1 - spec_accuracy(0, 2))
        self.assertAlmostEqual(captured["weights"][1], 0.50)

    def test_T019_mode3_share_zero_never_chooses_that_pool(self):
        """T019: a Mode 3 priority share of 0 never uses the priority pool.

        With performance share 1.00 and one Train miss on Copy, weights must be
        weaknesses rather than priority powers. Assumes A6.
        """
        self.record(self.copy.id, "fail", "train")
        window = self.open_window()
        self.apply_selection(
            window, selection_mode=3, mode3_priority_share=0.00,
            mode3_performance_share=1.00, mode3_random_share=0.00)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(captured["weights"][0], 0.50)
        self.assertAlmostEqual(captured["weights"][1], 1 - spec_accuracy(0, 1))

    def test_T020_priority_one_and_ten_change_mode1_weights(self):
        """T020: catalog priorities 1 and 10 produce different Mode 1 weights."""
        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        low = Shortcut("low", EDITOR.id, (17, 91), "Redo", priority=1)
        self.store.save_many([high, low])
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [low, high])
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(1, 0.50))
        self.assertAlmostEqual(captured["weights"][1], spec_mode1(10, 0.50))
        self.assertGreater(captured["weights"][1], captured["weights"][0])

    def test_T021_recent_window_with_fewer_than_n_uses_every_trial(self):
        """T021: recent mode with fewer than N trials uses every mixed trial."""
        self.record(self.save.id, "success")
        self.record(self.save.id, "fail")
        self.assertEqual(self.store.mixed_trial_stats([self.save.id], 20)[self.save.id], (1, 2))

    def test_T022_mode1_alpha_three_strengthens_priority(self):
        """T022: α = 3.00 with k = 0.00 weights priority 10 and 5 as 10^3 and 5^3."""
        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        self.store.save(high)
        window = self.open_window()
        self.apply_selection(window, selection_mode=1, mode1_alpha=3.00, mode1_k=0.00)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [high, self.save])
        self.assertAlmostEqual(captured["weights"][0], 1000)
        self.assertAlmostEqual(captured["weights"][1], 125)

    def test_T023_recent_n_zero_is_rejected(self):
        """T023: recent trial count 0 is rejected and 20 stays saved. Assumes A2."""
        window = self.open_window()

        def reject(fields, combos, submit, dialog):
            combos["Accuracy window"].setCurrentIndex(combos["Accuracy window"].findData("recent"))
            fields["Recent trial count"].setText("0")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, reject, save=False)
        self.assertNotEqual(window.store.get_settings().get("recent_n"), 0)

    def test_T024_recent_n_1001_is_rejected(self):
        """T024: recent trial count 1001 is rejected. Assumes A2."""
        window = self.open_window()

        def reject(fields, combos, submit, dialog):
            combos["Accuracy window"].setCurrentIndex(combos["Accuracy window"].findData("recent"))
            fields["Recent trial count"].setText("1001")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, reject, save=False)
        self.assertNotEqual(window.store.get_settings().get("recent_n"), 1001)

    def test_T025_cooldown_zero_is_rejected(self):
        """T025: cooldown 0 is rejected and 10 stays the default. Assumes A2."""
        window = self.open_window()

        def reject(fields, combos, submit, dialog):
            fields["Cooldown"].setText("0")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, reject, save=False)
        self.assertNotEqual(window.store.get_settings().get("cooldown"), 0)

    def test_T026_cooldown_101_is_rejected(self):
        """T026: cooldown 101 is rejected. Assumes A2."""
        window = self.open_window()

        def reject(fields, combos, submit, dialog):
            fields["Cooldown"].setText("101")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, reject, save=False)
        self.assertNotEqual(window.store.get_settings().get("cooldown"), 101)

    def test_T027_mode1_alpha_301_is_rejected(self):
        """T027: Mode 1 α 3.01 is outside 0.00–3.00 and cannot save. Assumes A2."""
        window = self.open_window()

        def reject(fields, combos, submit, dialog):
            fields["Priority strength"].setText("3.01")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, reject, save=False)
        self.assertNotEqual(window.store.get_settings().get("mode1_alpha"), 3.01)

    def test_T028_mode1_k_1001_is_rejected(self):
        """T028: Mode 1 k 10.01 is outside 0.00–10.00 and cannot save. Assumes A2."""
        window = self.open_window()

        def reject(fields, combos, submit, dialog):
            fields["Poor-performance strength"].setText("10.01")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, reject, save=False)
        self.assertNotEqual(window.store.get_settings().get("mode1_k"), 10.01)

    def test_T029_mode3_shares_that_miss_one_disable_save(self):
        """T029: Mode 3 shares 0.50, 0.30, 0.10 do not add to 1, so Save stays off."""
        window = self.open_window()
        before = dict(window.store.get_settings())

        def reject(fields, combos, submit, dialog):
            combos["Selection mode"].setCurrentIndex(combos["Selection mode"].findData(3))
            fields["Priority share"].setText("0.50")
            fields["Performance share"].setText("0.30")
            fields["Random share"].setText("0.10")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, reject, save=False)
        self.assertEqual(window.store.get_settings(), before)

    def test_T030_mode3_share_101_is_rejected(self):
        """T030: a Mode 3 share of 1.01 is out of range, so Save stays off."""
        window = self.open_window()

        def reject(fields, combos, submit, dialog):
            combos["Selection mode"].setCurrentIndex(combos["Selection mode"].findData(3))
            fields["Priority share"].setText("1.01")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, reject, save=False)
        self.assertNotEqual(window.store.get_settings().get("mode3_priority_share"), 1.01)

    def test_T031_no_mixed_trials_starts_at_half(self):
        """T031: a shortcut with no mixed trials starts at A = 0.50."""
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.paste, self.copy])
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(5, 0.50))

    def test_T032_one_success_smooths_to_067(self):
        """T032: one success smooths to 2/3, matching the spec's 0.667 row. Assumes A3."""
        self.record(self.save.id, "success")
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(spec_accuracy(1, 1), 0.667, places=3)
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(5, spec_accuracy(1, 1)))

    def test_T033_one_miss_smooths_to_033(self):
        """T033: one miss smooths to 1/3, matching the spec's 0.333 row. Assumes A3."""
        self.record(self.save.id, "fail")
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(spec_accuracy(0, 1), 0.333, places=3)
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(5, spec_accuracy(0, 1)))

    def test_T034_fifty_successes_smooth_to_0981(self):
        """T034: 50 successes and 0 misses smooth to 51/52, matching 0.981. Assumes A3."""
        self.record_many(self.save.id, 50, 0)
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(spec_accuracy(50, 50), 0.981, places=3)
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(5, spec_accuracy(50, 50)))

    def test_T035_fifty_misses_smooth_to_0019(self):
        """T035: 0 successes and 50 misses smooth to 1/52, matching 0.019. Assumes A3."""
        self.record_many(self.save.id, 0, 50)
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(spec_accuracy(0, 50), 0.019, places=3)
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(5, spec_accuracy(0, 50)))

    def test_T036_later_insert_of_an_older_trial_keeps_recent_order(self):
        """T036: recent order follows start time even if an older trial is stored later."""
        self.record(self.save.id, "fail", started_at=1_700_000_002_000)
        self.record(self.save.id, "success", started_at=1_700_000_001_000)
        self.assertEqual(self.store.mixed_trial_stats([self.save.id], 1)[self.save.id], (0, 1))

    def test_T037_sole_eligible_shortcut_stays_selectable(self):
        """T037: if only one shortcut is eligible, it remains selectable after it appeared."""
        window = self.open_window()
        self.apply_selection(window, cooldown=10)
        window.trainer.cooldown_history = [self.save.id]
        chosen = self.choose(window, [self.save])
        self.assertEqual(chosen.id, self.save.id)

    def test_T038_deleted_history_ids_do_not_fill_cooldown(self):
        """T038: an ineligible history ID does not fill a cooldown slot.

        With cooldown 3 and history Save, deleted-id, Copy, only Paste remains.
        """
        window = self.open_window()
        self.apply_selection(window, cooldown=3)
        window.trainer.cooldown_history = [self.save.id, "deleted-id", self.copy.id]
        chosen = self.choose(window, [self.save, self.copy, self.paste])
        self.assertEqual(chosen.id, self.paste.id)

    def test_T039_invalid_mode3_save_keeps_previous_shares(self):
        """T039: cancelling invalid Mode 3 shares leaves the previous shares in place."""
        window = self.open_window()

        def save_mode3(fields, combos, submit, dialog):
            combos["Selection mode"].setCurrentIndex(combos["Selection mode"].findData(3))

        self.edit_settings(window, save_mode3)

        def reject(fields, combos, submit, dialog):
            fields["Priority share"].setText("0.50")
            fields["Performance share"].setText("0.30")
            fields["Random share"].setText("0.10")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, reject, save=False)
        saved = window.store.get_settings()
        self.assertEqual(saved["mode3_priority_share"], 0.60)
        self.assertEqual(saved["mode3_performance_share"], 0.30)
        self.assertEqual(saved["mode3_random_share"], 0.10)

    def test_T040_mode3_performance_pool_falls_back_without_history(self):
        """T040: Mode 3 falls back to the priority pool when no remaining shortcut has history."""
        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        low = Shortcut("low", EDITOR.id, (17, 91), "Redo", priority=1)
        self.store.save_many([high, low])
        window = self.open_window()
        self.apply_selection(
            window, selection_mode=3, mode3_priority_share=0.00,
            mode3_performance_share=1.00, mode3_random_share=0.00, mode3_alpha=0.70)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [high, low])
        self.assertAlmostEqual(captured["weights"][0], 10 ** 0.70)
        self.assertAlmostEqual(captured["weights"][1], 1 ** 0.70)

    def test_T041_train_skip_at_cooldown_one_avoids_the_skipped_shortcut(self):
        """T041: after Skip with C = 1, the next Train prompt is a different shortcut."""
        window = self.open_window()
        self.apply_selection(window, cooldown=1)
        window.store.save_settings(window.practice_settings)
        self.start_train(window)
        self.capture_draw(window.trainer)
        window.training_tick(self.target)
        first = window.trainer.pending.shortcut.id
        window.skip_training()
        second = window.trainer.pending.shortcut.id
        self.assertNotEqual(first, second)

    def test_T042_skip_still_allows_the_sole_remaining_shortcut(self):
        """T042: Skip can still show the skipped shortcut when it is the only candidate."""
        window = self.open_window()
        self.apply_selection(window, cooldown=1)
        chosen = self.choose(window, [self.save], self.save.id, skipped=True)
        self.assertEqual(chosen.id, self.save.id)

    def test_T043_cooldown_history_survives_store_reopen(self):
        """T043: cooldown history written to the store is still present after reopen."""
        self.store.save_cooldown_history(["save", "gone", "copy"])
        self.store.close()
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.assertEqual(self.store.cooldown_history(), ["save", "gone", "copy"])

    def test_T044_passive_and_train_share_cooldown_history(self):
        """T044: a Passive display and a Train display share one cooldown history.

        With cooldown 3, after Save appears in Passive and Copy appears in Train,
        the next Train choice must be Paste.
        """
        window = self.open_window()
        self.apply_selection(window, cooldown=3, visibility="hide")
        window.practice_settings["chance"] = 1
        window.trainer.configure(window.practice_settings)
        self.schedule_passive(window, self.save)
        window.tick()
        self.assertEqual(window.trainer.pending.shortcut.id, self.save.id)
        window.cancel_prompt()
        self.start_train(window)
        window.trainer.rng = Mock()
        window.trainer.rng.random.return_value = 0
        window.trainer.rng.choices.side_effect = lambda values, weights, k: [
            next(row for row in values if row.id == self.copy.id)]
        window.training_tick(self.target)
        self.assertEqual(window.trainer.pending.shortcut.id, self.copy.id)
        window.training_last = self.copy.id
        window.cancel_prompt()
        window.training_skipped = False
        chosen = self.choose(window, [self.save, self.copy, self.paste])
        self.assertEqual(chosen.id, self.paste.id)

    def test_T045_train_skip_counts_as_a_displayed_prompt(self):
        """T045: skipping a Train prompt appends that shortcut to shared cooldown history."""
        window = self.open_window()
        self.apply_selection(window, cooldown=3)
        self.start_train(window)
        self.capture_draw(window.trainer)
        window.training_tick(self.target)
        skipped = window.trainer.pending.shortcut.id
        window.skip_training()
        self.assertIn(skipped, window.trainer.cooldown_history)

    def test_T046_merge_remaps_cooldown_ids_and_keeps_each_display(self):
        """T046: merging versions remaps cooldown IDs and keeps each original display."""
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

    def test_T047_switching_to_recent_changes_accuracy_on_the_next_choice(self):
        """T047: saving a recent window of 1 makes the next draw use the latest miss."""
        self.record(self.save.id, "success", started_at=1_700_000_001_000)
        self.record(self.save.id, "fail", started_at=1_700_000_002_000)
        window = self.open_window()

        def save_recent(fields, combos, submit, dialog):
            combos["Accuracy window"].setCurrentIndex(combos["Accuracy window"].findData("recent"))
            fields["Recent trial count"].setText("1")
            fields["Cooldown"].setText("1")

        self.edit_settings(window, save_recent)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(5, spec_accuracy(0, 1)))

    def test_T048_cooldown_runs_before_the_mode1_draw(self):
        """T048: with cooldown 2, the shortcut just shown is removed before the draw."""
        window = self.open_window()
        self.apply_selection(window, selection_mode=1, cooldown=2)
        window.trainer.cooldown_history = [self.save.id]
        captured = self.capture_draw(window.trainer)
        chosen = self.choose(window, [self.save, self.copy])
        self.assertEqual(chosen.id, self.copy.id)
        if "ids" in captured:
            self.assertEqual(captured["ids"], [self.copy.id])

    def test_T049_train_hard_mode_history_feeds_accuracy_while_passive_shows_keys(self):
        """T049: a new store still on Show shortcut can still use Train hard-mode history.

        Mode 3 performance share 1.00 must stay in the performance pool after one
        Train miss, even though Passive has collected no hidden trials.
        """
        self.assertEqual(self.store.get_settings()["visibility"], "show")
        self.record(self.copy.id, "fail", "train")
        window = self.open_window()
        self.apply_selection(
            window, selection_mode=3, mode3_priority_share=0.00,
            mode3_performance_share=1.00, mode3_random_share=0.00)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(captured["weights"][0], 0.50)
        self.assertAlmostEqual(captured["weights"][1], 1 - spec_accuracy(0, 1))

    def test_T050_performance_pool_keeps_cold_start_weakness_half(self):
        """T050: in the performance pool, a shortcut with no trials keeps weakness 0.50."""
        self.record(self.copy.id, "fail", "train")
        window = self.open_window()
        self.apply_selection(
            window, selection_mode=3, mode3_priority_share=0.00,
            mode3_performance_share=1.00, mode3_random_share=0.00)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(captured["weights"][0], 0.50)
        self.assertAlmostEqual(captured["weights"][1], 1 - spec_accuracy(0, 1))

    def test_T051_skip_applies_after_cooldown(self):
        """T051: cooldown removes Save, then Skip removes Copy, so Paste is chosen."""
        window = self.open_window()
        self.apply_selection(window, cooldown=2)
        window.trainer.cooldown_history = [self.save.id]
        chosen = self.choose(window, [self.save, self.copy, self.paste], self.copy.id, skipped=True)
        self.assertEqual(chosen.id, self.paste.id)

    def test_T052_times_used_does_not_change_selection(self):
        """T052: incrementing Times Used leaves mixed stats and Mode 1 weights unchanged."""
        self.store.increment(self.paste.id)
        self.assertEqual(self.store.mixed_trial_stats([self.paste.id])[self.paste.id], (0, 0))
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.paste, self.copy])
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(5, 0.50))

    def test_T053_shown_key_passive_success_leaves_accuracy_unchanged(self):
        """T053: a shown-key Passive success stores no mixed trial."""
        window = self.open_window()
        self.schedule_passive(window, self.save)
        window.tick()
        prompt = window.trainer.pending
        window.on_chord(self.save.keys, self.target, prompt.started + 0.2)
        self.assertEqual(self.store.mixed_trial_stats([self.save.id])[self.save.id], (0, 0))

    def test_T054_non_hard_train_success_leaves_accuracy_unchanged(self):
        """T054: a Train success without hard mode stores no mixed trial."""
        window = self.open_window()
        self.start_train(window, hard=False)
        window.trainer.choose_training_shortcut = Mock(return_value=self.copy)
        window.training_tick(self.target)
        prompt = window.trainer.pending
        window.on_chord(self.copy.keys, self.target, prompt.started + 0.2)
        self.assertEqual(self.store.mixed_trial_stats([self.copy.id])[self.copy.id], (0, 0))

    def test_T055_score_v1_stays_raw_and_separate(self):
        """T055: Score V1 keeps Passive 1/1 and Train 0/1 while mixed A pools both."""
        self.record(self.save.id, "success", "passive")
        self.record(self.save.id, "fail", "train")
        self.assertEqual(self.store.recall_score("passive", self.save.id), (1, 1))
        self.assertEqual(self.store.recall_score("train", self.save.id), (0, 1))
        self.assertEqual(self.store.mixed_trial_stats([self.save.id])[self.save.id], (1, 2))
        self.assertAlmostEqual(spec_accuracy(1, 2), 0.50)

    def test_T056_one_prompt_shows_one_shortcut(self):
        """T056: one Train prompt still shows exactly one shortcut."""
        window = self.open_window()
        self.start_train(window)
        self.capture_draw(window.trainer)
        window.training_tick(self.target)
        self.assertIsNotNone(window.trainer.pending)
        self.assertIn(window.trainer.pending.shortcut.id, {self.save.id, self.copy.id, self.paste.id})

    def test_T057_early_unfair_interrupt_counts_for_cooldown_only(self):
        """T057: an interrupt before 5 seconds does not feed A and still counts for cooldown."""
        window = self.open_window()
        self.apply_selection(window, visibility="hide", chance=1)
        window.practice_settings["chance"] = 1
        window.trainer.configure(window.practice_settings)
        self.schedule_passive(window, self.save)
        window.tick()
        self.assertEqual(window.trainer.pending.shortcut.id, self.save.id)
        window.settle_passive_prompt("interrupt", use_five_second_rule=True)
        window.cancel_prompt()
        self.assertEqual(self.store.mixed_trial_stats([self.save.id])[self.save.id], (0, 0))
        self.assertIn(self.save.id, window.trainer.cooldown_history)

    def test_T058_catalog_backup_omits_settings_and_cooldown(self):
        """T058: a catalog backup omits selection settings and cooldown history."""
        window = self.open_window()

        def save_mode2(fields, combos, submit, dialog):
            combos["Selection mode"].setCurrentIndex(combos["Selection mode"].findData(2))

        self.edit_settings(window, save_mode2)
        self.store.save_cooldown_history(["save", "copy"])
        document = format_backup(
            [EDITOR], self.store.shortcuts(), self.store.stored_usage(), self.store.stored_trials())
        self.assertNotIn("selection_mode", document)
        self.assertNotIn("selection_cooldown", document)
        self.assertEqual(self.store.get_settings()["selection_mode"], 2)
        self.assertEqual(self.store.cooldown_history(), ["save", "copy"])

    def test_T059_restored_trials_change_accuracy_on_the_next_selection(self):
        """T059: restoring a hidden Passive miss changes mixed A on the next choice."""
        source = Store(Path(self.path.parent) / "source.sqlite3")
        self.addCleanup(source.close)
        source.upsert_apps([EDITOR])
        exported = Shortcut(uuid.uuid4().hex, EDITOR.id, (17, 83), "Save")
        source.save(exported)
        source.record_trial(
            exported.id, "passive", "hide", 1_700_000_300_000, 1_700_000_300_500,
            "fail", 0, 500, 30)
        document = format_backup([EDITOR], [exported], source.stored_usage(), source.stored_trials())
        destination = Store(Path(self.path.parent) / "dest.sqlite3")
        self.addCleanup(destination.close)
        destination.import_backup(list(parse_backup(document).values()), "adaptive.md")
        restored = next(row for row in destination.shortcuts() if row.action == "Save")
        self.assertEqual(destination.mixed_trial_stats([restored.id])[restored.id], (0, 1))
        window = self.open_window(destination)
        other = Shortcut("other", EDITOR.id, (17, 67), "Copy")
        destination.save(other)
        window.shortcuts = destination.shortcuts()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [restored, other])
        self.assertAlmostEqual(captured["weights"][0], spec_mode1(5, spec_accuracy(0, 1)))

    def test_T060_undoing_restored_trials_changes_accuracy_back(self):
        """T060: undoing a restore removes the imported miss and returns A to 0.50."""
        source = Store(Path(self.path.parent) / "source-undo.sqlite3")
        self.addCleanup(source.close)
        source.upsert_apps([EDITOR])
        exported = Shortcut(uuid.uuid4().hex, EDITOR.id, (17, 83), "Save")
        source.save(exported)
        source.record_trial(
            exported.id, "passive", "hide", 1_700_000_310_000, 1_700_000_310_500,
            "fail", 0, 500, 30)
        document = format_backup([EDITOR], [exported], source.stored_usage(), source.stored_trials())
        destination = Store(Path(self.path.parent) / "dest-undo.sqlite3")
        self.addCleanup(destination.close)
        destination.import_backup(list(parse_backup(document).values()), "adaptive-undo.md")
        restored = next(row for row in destination.shortcuts() if row.action == "Save")
        batch = destination.import_history()[0]["id"]
        destination.undo_import(batch)
        remaining = [row for row in destination.shortcuts() if row.action == "Save"]
        if remaining:
            self.assertEqual(destination.mixed_trial_stats([remaining[0].id])[remaining[0].id], (0, 0))
        else:
            self.assertEqual(destination.stored_trials().get(restored.id), None)

    def test_T061_mode2_weights_stay_linked(self):
        """T061: setting Mode 2 priority weight to 0.75 writes 0.25 into performance weight."""
        window = self.open_window()

        def link(fields, combos, submit, dialog):
            combos["Selection mode"].setCurrentIndex(combos["Selection mode"].findData(2))
            fields["Priority weight"].setText("0.75")
            self.assertEqual(fields["Performance weight"].text(), "0.25")

        self.edit_settings(window, link, save=False)

    def test_T062_recent_n_is_shown_only_for_the_recent_window(self):
        """T062: recent trial count is hidden for lifetime and shown for recent."""
        window = self.open_window()

        def inspect(fields, combos, submit, dialog):
            recent = fields["Recent trial count"]
            self.assertFalse(recent.isVisible())
            combos["Accuracy window"].setCurrentIndex(combos["Accuracy window"].findData("recent"))
            self.assertTrue(recent.isVisible())

        self.edit_settings(window, inspect, save=False)

    def test_T063_weaker_same_priority_shortcut_gets_a_higher_mode1_weight(self):
        """T063: with equal priority, the weaker mixed history receives the higher Mode 1 weight."""
        self.record_many(self.save.id, 2, 0)
        self.record_many(self.copy.id, 0, 2)
        window = self.open_window()
        self.apply_selection(window, selection_mode=1)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertGreater(captured["weights"][1], captured["weights"][0])

    def test_T064_history_keeps_enough_ids_for_cooldown_100(self):
        """T064: cooldown 100 can still block the first shortcut after 98 other displays. Assumes A4."""
        extras = self.extra_shortcuts(97, start_key=100)
        eligible = [self.save, self.copy, self.paste, *extras]
        self.assertEqual(len(eligible), 100)
        window = self.open_window()
        self.apply_selection(window, cooldown=100)
        window.trainer.cooldown_history = [row.id for row in eligible[:99]]
        captured = self.capture_draw(window.trainer)
        chosen = self.choose(window, eligible)
        self.assertEqual(chosen.id, eligible[99].id)
        self.assertNotEqual(chosen.id, self.save.id)
        if "ids" in captured:
            self.assertEqual(captured["ids"], [eligible[99].id])

    def test_T065_ineligible_ids_stay_stored(self):
        """T065: an ineligible history ID stays stored after a later choice."""
        self.store.save_cooldown_history(["save", "gone", "copy"])
        window = self.open_window()
        self.apply_selection(window, cooldown=3)
        window.trainer.cooldown_history = ["save", "gone", "copy"]
        self.choose(window, [self.save, self.copy, self.paste])
        window.persist_selection_history()
        self.assertIn("gone", self.store.cooldown_history())

    def test_T066_cooldown_shrinks_when_fewer_shortcuts_are_eligible(self):
        """T066: with 3 eligible shortcuts and C = 10, two other displays block the first two."""
        window = self.open_window()
        self.apply_selection(window, cooldown=10)
        window.trainer.cooldown_history = [self.save.id, self.copy.id]
        chosen = self.choose(window, [self.save, self.copy, self.paste])
        self.assertEqual(chosen.id, self.paste.id)

    def test_T067_mode3_random_share_one_uses_uniform_weights(self):
        """T067: Mode 3 random share 1.00 draws uniformly. Assumes A6."""
        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        low = Shortcut("low", EDITOR.id, (17, 91), "Redo", priority=1)
        self.store.save_many([high, low])
        window = self.open_window()
        self.apply_selection(
            window, selection_mode=3, mode3_priority_share=0.00,
            mode3_performance_share=0.00, mode3_random_share=1.00)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [high, low])
        self.assertEqual(captured["weights"], [1.0, 1.0])

    def test_T068_mode3_alpha_applies_only_to_the_priority_pool(self):
        """T068: Mode 3 α = 3.00 does not change performance-pool weakness weights."""
        self.record(self.copy.id, "fail", "train")
        window = self.open_window()
        self.apply_selection(
            window, selection_mode=3, mode3_priority_share=0.00,
            mode3_performance_share=1.00, mode3_random_share=0.00, mode3_alpha=3.00)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [self.save, self.copy])
        self.assertAlmostEqual(captured["weights"][0], 0.50)
        self.assertAlmostEqual(captured["weights"][1], 1 - spec_accuracy(0, 1))

    def test_T069_settings_offer_only_three_selection_modes(self):
        """T069: Settings lists Mode 1, Mode 2, and Mode 3, and Mode 1 is selected."""
        window = self.open_window()

        def inspect(fields, combos, submit, dialog):
            mode = combos["Selection mode"]
            self.assertEqual(mode.count(), 3)
            self.assertEqual([mode.itemData(index) for index in range(3)], [1, 2, 3])
            self.assertEqual(mode.currentData(), 1)

        self.edit_settings(window, inspect, save=False)

    def test_T070_disabled_shortcuts_stay_ineligible(self):
        """T070: a disabled shortcut stays out of Passive candidates."""
        self.store.set_enabled([self.paste.id], False)
        window = self.open_window()
        window.shortcuts = self.store.shortcuts()
        self.apply_selection(window, chance=1, visibility="hide")
        window.practice_settings["chance"] = 1
        window.trainer.configure(window.practice_settings)
        captured = self.capture_draw(window.trainer)
        self.schedule_passive(window)
        window.trainer.rng = window.trainer.rng
        window.tick()
        self.assertNotIn(self.paste.id, captured.get("ids", []))
        if window.trainer.pending:
            self.assertNotEqual(window.trainer.pending.shortcut.id, self.paste.id)

    def test_T071_passive_chance_still_decides_whether_a_prompt_appears(self):
        """T071: chance 0 still prevents a Passive prompt, independent of selection mode."""
        window = self.open_window()
        self.apply_selection(window, chance=0)
        window.practice_settings["chance"] = 0
        window.trainer.configure(window.practice_settings)
        self.schedule_passive(window)
        window.trainer.rng = Mock()
        window.trainer.rng.random.return_value = 0
        window.tick()
        self.assertIsNone(window.trainer.pending)

    def test_T072_train_can_repeat_after_cooldown_allows_it(self):
        """T072: after Save then Copy with cooldown 2, Save can be chosen again."""
        window = self.open_window()
        self.apply_selection(window, cooldown=2)
        window.trainer.cooldown_history = [self.save.id, self.copy.id]
        chosen = self.choose(window, [self.save, self.copy])
        self.assertEqual(chosen.id, self.save.id)

    def test_T073_mode2_performance_weight_zero_uses_priority_only(self):
        """T073: w_f = 0.00 makes Mode 2 use P/10 only."""
        high = Shortcut("high", EDITOR.id, (17, 90), "Undo", priority=10)
        self.store.save(high)
        self.record_many(high.id, 0, 2)
        window = self.open_window()
        self.apply_selection(
            window, selection_mode=2, mode2_priority_weight=1.00, mode2_performance_weight=0.00)
        captured = self.capture_draw(window.trainer)
        self.choose(window, [high, self.save])
        self.assertAlmostEqual(captured["weights"][0], 1.00)
        self.assertAlmostEqual(captured["weights"][1], 0.50)

    def test_T074_all_zero_mode2_weakness_still_shows_one_shortcut(self):
        """T074: Mode 2 weakness-only still shows one shortcut when both histories are strong. Assumes A5."""
        self.record_many(self.save.id, 50, 0)
        self.record_many(self.copy.id, 50, 0)
        window = self.open_window()
        self.apply_selection(
            window, selection_mode=2, mode2_priority_weight=0.00, mode2_performance_weight=1.00)
        chosen = self.choose(window, [self.save, self.copy])
        self.assertIn(chosen.id, {self.save.id, self.copy.id})

    def test_T075_hide_passive_success_feeds_mixed_accuracy(self):
        """T075: a hidden Passive success becomes one mixed success and one attempt."""
        window = self.open_window()
        self.apply_selection(window, visibility="hide", chance=1)
        window.practice_settings["chance"] = 1
        window.practice_settings["visibility"] = "hide"
        window.trainer.configure(window.practice_settings)
        self.schedule_passive(window, self.save)
        window.tick()
        prompt = window.trainer.pending
        self.assertIsNotNone(prompt)
        window.on_chord(self.save.keys, self.target, prompt.started + 0.2)
        self.assertEqual(self.store.mixed_trial_stats([self.save.id])[self.save.id], (1, 1))

    def test_T076_new_settings_dialog_shows_mode1_selected(self):
        """T076: a new store opens Settings on Mode 1 and the lifetime window."""
        window = self.open_window()

        def inspect(fields, combos, submit, dialog):
            self.assertEqual(combos["Selection mode"].currentData(), 1)
            self.assertEqual(combos["Accuracy window"].currentData(), "lifetime")

        self.edit_settings(window, inspect, save=False)

    def test_T077_lifetime_window_counts_every_mixed_trial(self):
        """T077: lifetime mixed stats count every stored mixed trial for that shortcut."""
        self.record(self.save.id, "success", started_at=1_700_000_001_000)
        self.record(self.save.id, "fail", started_at=1_700_000_002_000)
        self.record(self.save.id, "success", "train", started_at=1_700_000_003_000)
        self.assertEqual(self.store.mixed_trial_stats([self.save.id])[self.save.id], (2, 3))


if __name__ == "__main__":
    unittest.main()
