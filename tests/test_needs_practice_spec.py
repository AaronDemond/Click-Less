"""Needs Practice V1 tests derived from Docs/spec/Needs Practice V1.md.

Each test names its plan ID. Expected percentages, fractions, counts and empty
states are taken from the spec examples and predicates, not from running the
implementation and copying its output. The suite uses disposable databases and
an offscreen MainWindow. It does not open the user's catalog, install a
keyboard hook, or run discovery.
"""
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QLabel, QMessageBox

from clickless.backup import format_backup, parse_backup
from clickless.backup_dialog import BackupDialog
from clickless.needs_practice import SCORE_COLUMN, needs_practice_settings
from clickless.storage import Application, REFERENCE_PREFIX, SYSTEM, Shortcut, Store
from clickless.trainer import Foreground
from clickless.ui import MainWindow


EDITOR = Application("editor", "Editor", r"C:\Test\editor.exe")
NOTES = Application("notes", "Notes", r"C:\Test\notes.exe")
LOOKUP = Application("lookup", "Lookup", r"C:\Test\lookup.exe")


class NeedsPracticeSpecTests(unittest.TestCase):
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
        self.store.upsert_apps([EDITOR, NOTES, LOOKUP])
        self.save = Shortcut("save", EDITOR.id, (17, 83), "Save")
        self.copy = Shortcut("copy", EDITOR.id, (17, 67), "Copy")
        self.paste = Shortcut("paste", EDITOR.id, (17, 86), "Paste")
        self.notes_save = Shortcut("notes-save", NOTES.id, (17, 83), "Save")
        self.system_cut = Shortcut("system-cut", SYSTEM, (17, 88), "Cut")
        self.lookup_ref = Shortcut("lookup-ref", LOOKUP.id, (REFERENCE_PREFIX, 70), "Lookup only")
        self.store.save_many([
            self.save, self.copy, self.paste, self.notes_save, self.system_cut, self.lookup_ref,
        ])
        self.next_start = 1_700_000_000_000
        self.unix_ms = 1_700_000_000_000
        unix = patch("clickless.ui.time.time", side_effect=self.next_unix_second)
        unix.start()
        self.addCleanup(unix.stop)
        messages = patch.object(QMessageBox, "information")
        messages.start()
        self.addCleanup(messages.stop)
        warnings = patch.object(QMessageBox, "warning")
        warnings.start()
        self.addCleanup(warnings.stop)

    def next_unix_second(self):
        """Give each prompt a unique Unix-millisecond start ID."""
        self.unix_ms += 1
        return self.unix_ms / 1000

    def settle(self):
        for _ in range(4):
            self.app.processEvents()

    def open_window(self, store=None, app_name="Editor"):
        window = MainWindow(store or self.store, monitor=False, discover=False)
        self.addCleanup(window.close)
        window.observer.foreground = Mock(return_value=self.target)
        window.show()
        item, = window.app_list.findItems(app_name, Qt.MatchExactly)
        window.choose_catalog_app(item)
        self.settle()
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

    def save_needs(self, **values):
        settings = {**self.store.get_settings(), **values}
        self.store.save_settings(settings)

    def select_tab(self, window, tab):
        window.tabs.button(tab).click()
        self.settle()

    def visible_ids(self, window, app_id=None):
        app_id = app_id or window.active_app
        group, _arrow = window.table_groups[app_id]
        ids = []
        for index in range(group.childCount()):
            row = group.child(index)
            if not row.isHidden():
                ids.append(row.data(0, Qt.UserRole))
        return ids

    def score_text(self, window, shortcut_id):
        return window.rows[shortcut_id].text(SCORE_COLUMN)

    def tab_text(self, window):
        return window.tabs.button(3).text()

    def edit_settings(self, window, edit, *, save=True):
        def interact(dialog):
            dialog.show()
            fields = {label.text(): label.buddy()
                      for label in dialog.findChildren(QLabel) if label.buddy() is not None}
            buttons = dialog.findChild(QDialogButtonBox)
            submit = buttons.button(QDialogButtonBox.Save)
            edit(fields, submit, dialog)
            if save:
                self.assertTrue(submit.isEnabled())
                submit.click()
                self.assertEqual(dialog.result(), QDialog.Accepted)
            else:
                buttons.button(QDialogButtonBox.Cancel).click()
            return dialog.result()

        with patch.object(QDialog, "exec", interact):
            window.practice_dialog()

    def accept_backup(self):
        def execute(dialog):
            dialog.show()
            dialog.accept()
            return dialog.result()

        return patch.object(BackupDialog, "exec", execute)

    def set_visibility(self, window, visibility):
        settings = dict(window.practice_settings)
        settings["visibility"] = visibility
        window.practice_settings = settings
        window.trainer.configure(settings)

    def schedule_passive(self, window, shortcut=None):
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

    def test_T001_needs_practice_tab_sits_after_favorites(self):
        """The fourth catalog tab is Needs Practice and uses ID 3.

        Favorites must stay immediately before it. Selecting by the changing
        label would hide a placement bug if the count text later changes.
        """
        window = self.open_window()
        labels = [window.tabs.button(index).text() for index in range(4)]
        self.assertEqual(labels[0], "All shortcuts")
        self.assertEqual(labels[1], "Selected")
        self.assertEqual(labels[2], "Favorites")
        self.assertTrue(labels[3].startswith("Needs Practice"))
        self.assertEqual(window.tabs.id(window.tabs.button(3)), 3)

    def test_T002_ten_lifetime_misses_appear_at_zero_percent(self):
        """Ten scored misses meet the default minimum and sit below 60 percent.

        A measured zero is a valid score, so the row must show 0.00% (0/10)
        rather than an em dash or a less-than guard.
        """
        self.record_many(self.save.id, 0, 10)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "0.00% (0/10)")
        self.assertEqual(self.tab_text(window), "Needs Practice (1)")

    def test_T003_five_successes_in_ten_attempts_show_fifty_percent(self):
        """With only ten attempts, Recent uses all of them.

        Five successes out of ten is 50.00%, which is strictly below the
        default 60 percent target, so Save belongs on the list.
        """
        self.record_many(self.save.id, 5, 5)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "50.00% (5/10)")

    def test_T004_passive_and_train_trials_pool_to_five_of_ten(self):
        """Passive 1/2 plus Train 4/8 is one mixed history of 5/10.

        Neither mode has ten trials on its own. Pooling is required before the
        lifetime minimum and the success rate are applied.
        """
        self.record_many(self.save.id, 1, 1, mode="passive")
        self.record_many(self.save.id, 4, 4, mode="train")
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "50.00% (5/10)")

    def test_T005_recent_window_shows_eight_of_the_last_twenty(self):
        """Lifetime 80/100 would meet the target, but Recent uses the last 20.

        The last 20 contain 8 successes, so Recent shows 40.00% (8/20) and
        keeps the shortcut on the list.
        """
        self.record_many(self.save.id, 72, 8)
        self.record_many(self.save.id, 8, 12)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "40.00% (8/20)")

    def test_T006_lifetime_view_shows_fifty_of_one_hundred_twenty(self):
        """Thirty successes in the first 100 attempts plus 20 later successes.

        Lifetime is 50/120, which formats as 41.67% (50/120). The Recent view
        would hide this shortcut because the last 20 were all successful.
        """
        self.record_many(self.save.id, 30, 70)
        self.record_many(self.save.id, 20, 0)
        self.save_needs(needs_practice_window="lifetime")
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "41.67% (50/120)")

    def test_T007_catalog_opens_on_all_shortcuts(self):
        """Startup keeps the existing All shortcuts tab.

        Needs Practice is available, but it is not the opening catalog view.
        """
        window = self.open_window()
        self.assertEqual(window.tabs.checkedId(), 0)
        self.assertTrue(window.tabs.button(0).isChecked())

    def test_T008_zero_count_still_leaves_the_tab_enabled(self):
        """An application with no qualifying shortcuts still shows a usable tab.

        The count is the decimal zero, and the button stays enabled so the
        empty-state explanation can be opened.
        """
        window = self.open_window()
        self.assertEqual(self.tab_text(window), "Needs Practice (0)")
        self.assertTrue(window.tabs.button(3).isEnabled())

    def test_T009_nine_attempts_stay_off_the_list(self):
        """Nine scored misses are one trial short of the default minimum.

        The row is insufficient, not a measured 0 percent, so it must not
        appear and the tab count stays zero.
        """
        self.record_many(self.save.id, 0, 9)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [])
        self.assertEqual(self.tab_text(window), "Needs Practice (0)")

    def test_T010_exactly_sixty_percent_leaves_the_tab(self):
        """Six successes in ten attempts equals the default 60 percent target.

        Equality meets the target. The comparison is strict, so Save leaves
        the Needs Practice list.
        """
        self.record_many(self.save.id, 6, 4)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [])
        self.assertEqual(self.tab_text(window), "Needs Practice (0)")

    def test_T011_seven_of_ten_exceeds_the_target(self):
        """Seven successes in ten attempts is above 60 percent.

        The shortcut is evaluated and excluded because it exceeds the target.
        """
        self.record_many(self.save.id, 7, 3)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertNotIn(self.save.id, self.visible_ids(window))
        self.assertEqual(self.tab_text(window), "Needs Practice (0)")

    def test_T012_minimum_one_evaluates_the_newest_miss(self):
        """Minimum 1 and Recent 1 use only the newest scored attempt.

        After ten lifetime trials whose newest result is a miss, the row shows
        0.00% (0/1). The next success would remove it.
        """
        self.record_many(self.save.id, 9, 0)
        self.record(self.save.id, "fail")
        self.save_needs(needs_practice_min_attempts=1, needs_practice_recent_n=1)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "0.00% (0/1)")

    def test_T013_threshold_one_hundred_shows_nine_of_ten(self):
        """A 100 percent target keeps every imperfect evaluated window.

        Lifetime 9/10 is 90.00% (9/10). Only a perfect result would meet this
        target.
        """
        self.record_many(self.save.id, 9, 1)
        self.save_needs(needs_practice_threshold_percent=100, needs_practice_window="lifetime")
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "90.00% (9/10)")

    def test_T014_threshold_one_excludes_one_of_one_hundred(self):
        """At a 1 percent target, 1/100 equals the target and is excluded.

        The comparison is strict. Equality is not below the threshold.
        """
        self.record_many(self.save.id, 1, 99)
        self.save_needs(needs_practice_threshold_percent=1, needs_practice_window="lifetime")
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [])

    def test_T015_threshold_one_includes_zero_of_one_hundred(self):
        """At a 1 percent target, 0/100 is strictly below the target.

        The shortcut qualifies and shows a measured zero rather than an em dash.
        """
        self.record_many(self.save.id, 0, 100)
        self.save_needs(needs_practice_threshold_percent=1, needs_practice_window="lifetime")
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "0.00% (0/100)")

    def test_T016_minimum_thirty_ignores_a_full_recent_window(self):
        """A full Recent window does not override a higher lifetime minimum.

        Twenty-nine lifetime misses fill Recent (20), but M = 30 still makes
        the row insufficient.
        """
        self.record_many(self.save.id, 0, 29)
        self.save_needs(needs_practice_min_attempts=30)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [])
        self.assertEqual(self.tab_text(window), "Needs Practice (0)")

    def test_T017_recent_n_one_thousand_is_accepted(self):
        """The recent attempt window accepts the inclusive upper bound 1000.

        Saving that value must persist 1000 rather than clamping or rejecting it.
        """
        window = self.open_window()

        def edit(fields, submit, dialog):
            fields["Recent attempt window"].setText("1000")

        self.edit_settings(window, edit)
        self.assertEqual(self.store.get_settings()["needs_practice_recent_n"], 1000)

    def test_T018_minimum_attempts_zero_is_rejected(self):
        """Zero is outside the inclusive 1–1,000 minimum-attempt range.

        Save stays disabled and the stored minimum remains 10.
        """
        window = self.open_window()

        def edit(fields, submit, dialog):
            fields["Minimum lifetime attempts"].setText("0")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, edit, save=False)
        self.assertEqual(needs_practice_settings(self.store.get_settings())["needs_practice_min_attempts"], 10)

    def test_T019_minimum_attempts_one_thousand_one_is_rejected(self):
        """1001 is one step above the inclusive minimum-attempt maximum.

        Save stays disabled and the stored minimum remains 10.
        """
        window = self.open_window()

        def edit(fields, submit, dialog):
            fields["Minimum lifetime attempts"].setText("1001")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, edit, save=False)
        self.assertEqual(needs_practice_settings(self.store.get_settings())["needs_practice_min_attempts"], 10)

    def test_T020_threshold_zero_is_rejected(self):
        """A zero threshold is excluded because the list could never be entered.

        Save stays disabled and the stored threshold remains 60.
        """
        window = self.open_window()

        def edit(fields, submit, dialog):
            fields["Success threshold (%)"].setText("0")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, edit, save=False)
        self.assertEqual(needs_practice_settings(self.store.get_settings())["needs_practice_threshold_percent"], 60)

    def test_T021_threshold_one_hundred_one_is_rejected(self):
        """101 is one step above the inclusive success-threshold maximum.

        Save stays disabled and the stored threshold remains 60.
        """
        window = self.open_window()

        def edit(fields, submit, dialog):
            fields["Success threshold (%)"].setText("101")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, edit, save=False)
        self.assertEqual(needs_practice_settings(self.store.get_settings())["needs_practice_threshold_percent"], 60)

    def test_T022_recent_window_zero_is_rejected(self):
        """Zero is outside the inclusive 1–1,000 recent-window range.

        Save stays disabled and the stored window remains 20.
        """
        window = self.open_window()

        def edit(fields, submit, dialog):
            fields["Recent attempt window"].setText("0")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, edit, save=False)
        self.assertEqual(needs_practice_settings(self.store.get_settings())["needs_practice_recent_n"], 20)

    def test_T023_boolean_stored_minimum_falls_back_to_ten(self):
        """A stored true minimum is not an integer and falls back alone.

        The valid sibling N of 35 is preserved, so M becomes 10 and N stays 35.
        """
        settings = needs_practice_settings({
            "needs_practice_min_attempts": True,
            "needs_practice_recent_n": 35,
        })
        self.assertEqual(settings["needs_practice_min_attempts"], 10)
        self.assertEqual(settings["needs_practice_recent_n"], 35)

    def test_T024_recent_leaves_out_a_recovered_last_twenty(self):
        """After 30/100 and then 20 successes, Recent (20) is 20/20.

        The last 20 were all successful, so the shortcut leaves the list even
        though Lifetime would still show 41.67%.
        """
        self.record_many(self.save.id, 30, 70)
        self.record_many(self.save.id, 20, 0)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [])
        self.assertEqual(self.tab_text(window), "Needs Practice (0)")

    def test_T025_rounding_boundary_still_qualifies_below_sixty(self):
        """5999/9999 is below 60 percent because 599,900 is less than 599,940.

        Ordinary two-decimal rounding would show 60.00%. The Success Rate cell
        must keep the qualifying value visibly below the target.
        """
        # Assumes A3
        self.record_many(self.save.id, 5999, 4000)
        self.save_needs(needs_practice_window="lifetime")
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "<60.00% (5999/9999)")

    def test_T026_insufficient_history_shows_an_em_dash(self):
        """A visible Success Rate column uses an em dash below the minimum.

        Copy has 3 lifetime attempts, so the cell is — and the tooltip reports
        3 of 10 scored attempts rather than a percentage.
        """
        self.record_many(self.save.id, 0, 10)
        self.record_many(self.copy.id, 0, 3)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.score_text(window, self.copy.id), "—")
        self.assertEqual(
            window.rows[self.copy.id].toolTip(SCORE_COLUMN),
            "Not enough data. 3 of 10 scored attempts.")

    def test_T027_reference_rows_are_excluded_and_unscored(self):
        """A Reference shortcut stays off Needs Practice even with stored trials.

        When Success Rate is visible, the Reference cell is — and the tooltip
        says Reference shortcuts are not scored.
        """
        reference = Shortcut("editor-ref", EDITOR.id, (REFERENCE_PREFIX, 71), "Editor lookup")
        self.store.save(reference)
        self.record_many(reference.id, 0, 10)
        self.record_many(self.save.id, 0, 10)
        window = self.open_window()
        self.select_tab(window, 0)
        window.reload()
        self.select_tab(window, 3)
        self.assertNotIn(reference.id, self.visible_ids(window))
        self.select_tab(window, 3)
        self.assertFalse(window.table.isColumnHidden(SCORE_COLUMN))
        self.select_tab(window, 0)
        window.tabs.button(3).click()
        self.settle()
        self.assertEqual(self.score_text(window, reference.id), "—")
        self.assertEqual(
            window.rows[reference.id].toolTip(SCORE_COLUMN),
            "Reference shortcuts are not scored.")

    def test_T028_disabled_shortcut_can_still_qualify(self):
        """Disabling practice does not remove a shortcut from Needs Practice.

        Save is disabled and has 10 lifetime misses, so it still appears at
        0.00% (0/10).
        """
        self.store.set_enabled([self.save.id], False)
        self.record_many(self.save.id, 0, 10)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "0.00% (0/10)")

    def test_T029_same_action_in_two_apps_keeps_separate_histories(self):
        """Editor Save and Notes Save share action text and keys.

        Only Editor Save has ten misses. Show all applications must list Editor
        Save and leave Notes Save out.
        """
        self.record_many(self.save.id, 0, 10)
        self.record_many(self.notes_save.id, 10, 0)
        window = self.open_window()
        window.show_all_apps()
        self.settle()
        self.select_tab(window, 3)
        visible = self.visible_ids(window, EDITOR.id) + self.visible_ids(window, NOTES.id)
        self.assertIn(self.save.id, visible)
        self.assertNotIn(self.notes_save.id, visible)

    def test_T030_score_read_failure_shows_the_retry_state(self):
        """A failed trial read is not reported as a zero count.

        The tab reads Needs Practice (—) and the selected empty text asks the
        user to try again.
        """
        # Assumes A2
        window = self.open_window()
        with patch.object(window.store, "practice_score_stats", side_effect=sqlite3.Error("read failed")):
            self.select_tab(window, 3)
        self.assertEqual(self.tab_text(window), "Needs Practice (—)")
        self.assertIn("Could not load practice scores. Try again.", window.empty.text())

    def test_T031_invalid_settings_edit_does_not_save(self):
        """Typing 0 for the threshold and cancelling leaves the saved value.

        The invalid draft is discarded. The stored threshold remains 60.
        """
        window = self.open_window()

        def edit(fields, submit, dialog):
            fields["Success threshold (%)"].setText("0")
            self.assertFalse(submit.isEnabled())

        self.edit_settings(window, edit, save=False)
        self.assertEqual(needs_practice_settings(self.store.get_settings())["needs_practice_threshold_percent"], 60)

    def test_T032_empty_search_matches_show_no_rows(self):
        """An empty match set means the query matched nothing.

        It must not fall back to every qualifying ID. Save stays hidden and the
        empty text is the search message.
        """
        self.record_many(self.save.id, 0, 10)
        window = self.open_window()
        self.select_tab(window, 3)
        window.apply_filter(set())
        self.settle()
        self.assertEqual(self.visible_ids(window), [])
        self.assertIn("No matching shortcuts found.", window.empty.text())

    def test_T033_failed_restore_leaves_the_list_unchanged(self):
        """A restore that fails partway must not change the Needs Practice list.

        Save remains listed at 0.00% (0/10) and the tab count stays 1.
        """
        self.record_many(self.save.id, 0, 10)
        window = self.open_window()
        self.select_tab(window, 3)
        document = format_backup(
            [EDITOR], [self.save], self.store.stored_usage(), self.store.stored_trials())
        groups = parse_backup(document)
        with self.accept_backup(), patch.object(
                window.store, "import_backup", side_effect=sqlite3.Error("restore failed")):
            window.import_backup(groups, "needs.md")
        self.settle()
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "0.00% (0/10)")
        self.assertEqual(self.tab_text(window), "Needs Practice (1)")

    def test_T034_recent_success_that_evicts_a_miss_removes_the_row(self):
        """11/20 followed by a success that replaces the oldest miss becomes 12/20.

        Exactly 60 percent meets the target, so Save leaves the list.
        """
        self.record(self.save.id, "fail")
        self.record_many(self.save.id, 11, 8)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.record(self.save.id, "success")
        window.schedule_needs_practice_refresh([self.save.id])
        self.settle()
        self.assertEqual(self.visible_ids(window), [])
        self.assertEqual(self.tab_text(window), "Needs Practice (0)")

    def test_T035_lifetime_choice_survives_restart(self):
        """Choosing Lifetime persists immediately and survives a new window.

        After the store is reopened, the saved window is lifetime.
        """
        window = self.open_window()
        self.select_tab(window, 3)
        window.needs_practice_controls.lifetime.click()
        self.settle()
        self.assertEqual(self.store.get_settings()["needs_practice_window"], "lifetime")
        window.close()
        reopened = Store(self.path)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.get_settings()["needs_practice_window"], "lifetime")
        second = self.open_window(reopened)
        self.assertEqual(second.needs_practice["needs_practice_window"], "lifetime")

    def test_T036_history_only_restore_adds_a_qualifying_shortcut(self):
        """Restoring 1/2 onto an existing 4/8 shortcut adds no new shortcut.

        The merged history is 5/10, so Save appears at 50.00% (5/10) and the
        tab count rises by one without reopening the app.
        """
        self.record_many(self.save.id, 4, 4)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.tab_text(window), "Needs Practice (0)")
        source = Store(Path(self.path.parent) / "source.sqlite3")
        self.addCleanup(source.close)
        source.upsert_apps([EDITOR])
        exported = Shortcut("export-save", EDITOR.id, (17, 83), "Save")
        source.save(exported)
        source.record_trial(exported.id, "passive", "hide", 1_800_000_000_000, 1_800_000_000_400,
                            "success", 0, 400, 30)
        source.record_trial(exported.id, "passive", "hide", 1_800_000_000_010, 1_800_000_000_410,
                            "fail", 0, 400, 30)
        document = format_backup([EDITOR], [exported], source.stored_usage(), source.stored_trials())
        with self.accept_backup():
            window.import_backup(parse_backup(document), "history.md")
        self.settle()
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "50.00% (5/10)")
        self.assertEqual(self.tab_text(window), "Needs Practice (1)")

    def test_T037_viewing_the_tab_does_not_write_defaults(self):
        """Opening Needs Practice must not rewrite missing preference keys.

        A store with no Needs Practice keys still has none after the tab is
        selected.
        """
        self.store.save_settings({"chance": 0.5, "interval": 5.0, "apps": None, "seconds": 30, "visibility": "show"})
        window = self.open_window()
        self.select_tab(window, 3)
        stored = self.store.get_settings()
        self.assertNotIn("needs_practice_min_attempts", stored)

    def test_T038_search_keeps_the_pre_search_tab_count(self):
        """The tab count uses qualifying IDs before search.

        Save and Copy both qualify. A search that matches only Save still shows
        Needs Practice (2) and hides Copy.
        """
        self.record_many(self.save.id, 0, 10)
        self.record_many(self.copy.id, 0, 10)
        window = self.open_window()
        self.select_tab(window, 3)
        window.apply_filter({self.save.id})
        self.settle()
        self.assertEqual(self.tab_text(window), "Needs Practice (2)")
        self.assertEqual(self.visible_ids(window), [self.save.id])

    def test_T039_success_rate_shows_on_favorites_while_another_section_uses_needs_practice(self):
        """One expanded Needs Practice section makes Success Rate visible everywhere.

        Editor uses Needs Practice and Notes uses Favorites. The shared column
        stays visible for both sections.
        """
        window = self.open_window()
        notes_item, = window.app_list.findItems("Notes", Qt.MatchExactly)
        window.choose_catalog_app(notes_item, toggle=True)
        self.settle()
        self.select_tab(window, 3)
        window.sections[NOTES.id].tabs.button(2).click()
        self.settle()
        self.assertFalse(window.table.isColumnHidden(SCORE_COLUMN))
        self.assertEqual(window.section_tab(NOTES.id), 2)

    def test_T040_needs_practice_only_settings_save_keeps_a_pending_prompt(self):
        """Changing only the Needs Practice threshold must not settle practice.

        A pending Passive prompt remains after Settings saves a threshold of 70.
        """
        # Assumes A4
        self.save_needs(visibility="hide")
        window = self.open_window()
        prompt = self.schedule_passive(window)

        def edit(fields, submit, dialog):
            fields["Success threshold (%)"].setText("70")

        self.edit_settings(window, edit)
        self.assertIs(window.trainer.pending, prompt)
        self.assertEqual(self.store.get_settings()["needs_practice_threshold_percent"], 70)

    def test_T041_shown_key_success_does_not_add_an_attempt(self):
        """Passive practice with the keys showing stores no scored trial.

        After a correct shown-key answer, Save still has 0 lifetime attempts.
        """
        window = self.open_window()
        self.set_visibility(window, "show")
        prompt = self.schedule_passive(window)
        window.on_chord(self.save.keys, self.target, prompt.started + 0.2)
        self.settle()
        self.assertEqual(self.store.practice_score_stats([self.save.id])[self.save.id]["lifetime"], (0, 0))

    def test_T042_times_used_does_not_change_recall_history(self):
        """Ordinary usage is not a scored attempt.

        Incrementing Times Used leaves Save listed at 0.00% (0/10).
        """
        self.record_many(self.save.id, 0, 10)
        self.store.increment(self.save.id)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "0.00% (0/10)")

    def test_T043_lowest_success_rate_sorts_first(self):
        """The first Success Rate sort in a session is ascending.

        Save at 0/10 appears above Copy at 5/10.
        """
        self.record_many(self.save.id, 0, 10)
        self.record_many(self.copy.id, 5, 5)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id, self.copy.id])

    def test_T044_success_rate_click_reverses_to_highest_first(self):
        """Clicking Success Rate while it is ascending shows the highest rate first.

        Copy at 5/10 then appears above Save at 0/10.
        """
        self.record_many(self.save.id, 0, 10)
        self.record_many(self.copy.id, 5, 5)
        window = self.open_window()
        self.select_tab(window, 3)
        window.sort_by_header(SCORE_COLUMN)
        self.settle()
        self.assertEqual(self.visible_ids(window), [self.copy.id, self.save.id])

    def test_T045_leaving_needs_practice_restores_action_sort(self):
        """Hiding Success Rate restores the ordinary catalog sort.

        After returning to All shortcuts, the score column is hidden and the
        sort column is Action.
        """
        self.record_many(self.save.id, 0, 10)
        window = self.open_window()
        self.select_tab(window, 3)
        self.select_tab(window, 0)
        self.assertTrue(window.table.isColumnHidden(SCORE_COLUMN))
        self.assertEqual(window.sort_column, 2)

    def test_T046_unscored_rows_sort_after_scored_rows(self):
        """Rows with an em dash stay after scored rows.

        With Success Rate visible on All shortcuts, Save at 0/10 appears above
        Paste, which has no trials.
        """
        self.record_many(self.save.id, 0, 10)
        window = self.open_window()
        self.select_tab(window, 3)
        self.select_tab(window, 0)
        window.tabs.button(3).click()
        self.settle()
        window.tabs.button(0).click()
        self.settle()
        # Keep the score column visible by selecting Needs Practice on a stacked peer.
        notes_item, = window.app_list.findItems("Notes", Qt.MatchExactly)
        window.choose_catalog_app(window.app_list.findItems("Editor", Qt.MatchExactly)[0])
        window.choose_catalog_app(notes_item, toggle=True)
        self.settle()
        window.tabs.button(0).click()
        window.sections[NOTES.id].tabs.button(3).click()
        self.settle()
        visible = self.visible_ids(window, EDITOR.id)
        self.assertLess(visible.index(self.save.id), visible.index(self.paste.id))

    def test_T047_reference_only_scope_shows_the_reference_empty_state(self):
        """A scope whose only shortcut is Reference uses the first empty state.

        The heading is No shortcuts to practice here. Attempts cannot make a
        Reference shortcut appear.
        """
        window = self.open_window(app_name="Lookup")
        self.select_tab(window, 3)
        self.assertIn("No shortcuts to practice here.", window.empty.text())

    def test_T048_no_trials_shows_not_enough_practice_data(self):
        """A practice shortcut with no scored trials is not yet evaluated.

        The empty heading is Not enough practice data yet.
        """
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertIn("Not enough practice data yet.", window.empty.text())

    def test_T049_all_evaluated_shortcuts_meeting_target_show_caught_up(self):
        """One shortcut at 6/10 meets the target, and one has no trials.

        The empty state is caught up and reports that 1 shortcut doesn't have
        enough attempts yet. Copy and Paste also lack attempts, so the saved
        catalog has three shortcuts without enough attempts unless those rows
        are removed first.
        """
        self.store.db.execute("DELETE FROM shortcuts WHERE id IN (?, ?)", (self.copy.id, self.paste.id))
        self.store.db.commit()
        self.record_many(self.save.id, 6, 4)
        extra = Shortcut("undo", EDITOR.id, (17, 90), "Undo")
        self.store.save(extra)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertIn("You're all caught up!", window.empty.text())
        self.assertIn("1 shortcut doesn't have enough attempts yet.", window.empty.text())

    def test_T050_window_controls_appear_only_on_needs_practice(self):
        """Lifetime and Recent sit under the tab strip only for Needs Practice.

        They are visible after selecting Needs Practice and hidden again on
        All shortcuts.
        """
        window = self.open_window()
        self.assertFalse(window.needs_practice_controls.isVisible())
        self.select_tab(window, 3)
        self.assertTrue(window.needs_practice_controls.isVisible())
        self.assertEqual(window.needs_practice_controls.lifetime.text(), "Lifetime")
        self.assertEqual(window.needs_practice_controls.recent.text(), "Recent (20)")
        self.select_tab(window, 0)
        self.assertFalse(window.needs_practice_controls.isVisible())

    def test_T051_default_recent_tooltip_names_sixty_and_twenty(self):
        """The default Recent tooltip uses the saved threshold, window and minimum.

        The text is the spec sentence for 60 percent, 20 recent attempts and
        10 lifetime attempts.
        """
        window = self.open_window()
        self.assertEqual(
            window.tabs.button(3).toolTip(),
            "Below 60% success over up to the last 20 scored attempts. Requires at least 10 lifetime scored attempts.")

    def test_T052_backup_omits_needs_practice_thresholds(self):
        """Catalog backup keeps the existing format and local thresholds.

        A saved 70 percent threshold is not written into the exported document.
        """
        self.save_needs(needs_practice_threshold_percent=70)
        document = format_backup(
            [EDITOR], [self.save], self.store.stored_usage(), self.store.stored_trials())
        self.assertNotIn("needs_practice_threshold_percent", document)
        self.assertNotIn("needs_practice_min_attempts", document)

    def test_T053_adaptive_selection_recent_n_stays_independent(self):
        """Needs Practice Recent uses its own window, not Adaptive Selection recent_n.

        Adaptive Selection recent_n is 5. The last 5 trials are misses, while
        the last 20 contain 8 successes. Needs Practice must show 40.00% (8/20).
        """
        self.record_many(self.save.id, 72, 8)
        self.record_many(self.save.id, 8, 7)
        self.record_many(self.save.id, 0, 5)
        self.save_needs(recent_n=5, accuracy_window="recent")
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.score_text(window, self.save.id), "40.00% (8/20)")

    def test_T054_enabling_a_disabled_qualifying_shortcut_keeps_its_score(self):
        """Enabling practice from this view does not change the stored score.

        Disabled Save listed at 0.00% (0/10) remains at that score after it is
        enabled.
        """
        self.store.set_enabled([self.save.id], False)
        self.record_many(self.save.id, 0, 10)
        window = self.open_window()
        self.select_tab(window, 3)
        window.update_enabled({self.save.id}, True)
        self.settle()
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "0.00% (0/10)")

    def test_T055_select_all_still_covers_hidden_needs_practice_rows(self):
        """Activate all still covers shortcuts hidden by the Needs Practice tab.

        Copy is disabled and hidden because it has no qualifying score. Activate
        all must still enable Copy.
        """
        self.store.set_enabled([self.copy.id], False)
        self.record_many(self.save.id, 0, 10)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertNotIn(self.copy.id, self.visible_ids(window))
        window.select_all_button.click()
        self.settle()
        enabled = {row.id for row in self.store.shortcuts() if row.enabled}
        self.assertIn(self.copy.id, enabled)

    def test_T056_one_application_count_ignores_system_wide(self):
        """One application's Needs Practice count does not add System Wide rows.

        Editor Save and a System Wide shortcut both have 10 misses. Editor's
        tab reads Needs Practice (1).
        """
        self.record_many(self.save.id, 0, 10)
        self.record_many(self.system_cut.id, 0, 10)
        window = self.open_window()
        self.assertEqual(self.tab_text(window), "Needs Practice (1)")

    def test_T057_reveal_miss_counts_as_one_failed_attempt(self):
        """A stored reveal is one attempt and zero successes.

        Nine fails plus one reveal make 0/10, so Save appears at 0.00% (0/10).
        """
        self.record_many(self.save.id, 0, 9)
        self.record(self.save.id, "reveal", visibility="reveal")
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "0.00% (0/10)")

    def test_T058_success_adds_one_success_and_one_attempt(self):
        """A stored success adds one attempt and one success.

        Nine misses and one success make 1/10, which is 10.00% (1/10).
        """
        self.record_many(self.save.id, 0, 9)
        self.record(self.save.id, "success")
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "10.00% (1/10)")

    def test_T059_success_rate_sits_after_shortcut_visually(self):
        """Success Rate is immediately after Shortcut in visual order.

        Save at 5/10 shows both the percentage and the selected-window fraction.
        """
        # Assumes A1
        self.record_many(self.save.id, 5, 5)
        window = self.open_window()
        self.select_tab(window, 3)
        header = window.table.header()
        self.assertEqual(header.visualIndex(SCORE_COLUMN), header.visualIndex(2) + 1)
        self.assertIn("50.00%", self.score_text(window, self.save.id))
        self.assertIn("(5/10)", self.score_text(window, self.save.id))

    def test_T060_settings_help_text_is_present(self):
        """Settings includes the Needs Practice help sentence.

        The text says these settings control the Needs Practice list and do not
        change which shortcuts are prompted.
        """
        window = self.open_window()
        found = []

        def edit(fields, submit, dialog):
            found.extend(label.text() for label in dialog.findChildren(QLabel))

        self.edit_settings(window, edit, save=False)
        self.assertIn(
            "These settings control the Needs Practice list. They do not change which shortcuts are prompted.",
            found)

    def test_T061_active_needs_practice_tab_is_not_restored_after_restart(self):
        """Active tabs are not new persisted catalog state.

        After Needs Practice is selected, a new window on the same store opens
        on All shortcuts.
        """
        window = self.open_window()
        self.select_tab(window, 3)
        window.close()
        reopened = Store(self.path)
        self.addCleanup(reopened.close)
        second = self.open_window(reopened)
        self.assertEqual(second.tabs.checkedId(), 0)

    def test_T062_favorites_is_not_the_last_catalog_tab(self):
        """Favorites is followed by another tab.

        Clicking Favorites must leave a later Needs Practice tab with ID 3.
        """
        window = self.open_window()
        self.select_tab(window, 2)
        self.assertEqual(window.tabs.checkedId(), 2)
        self.assertIsNotNone(window.tabs.button(3))
        self.assertEqual(window.tabs.id(window.tabs.button(3)), 3)

    def test_T063_nineteen_attempts_still_use_all_available_trials(self):
        """Nineteen attempts are fewer than Recent 20, so all of them are used.

        Nine successes and ten misses are 9/19, which formats as 47.37% (9/19).
        """
        self.record_many(self.save.id, 9, 10)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "47.37% (9/19)")

    def test_T064_zero_successes_keep_a_measured_zero_score(self):
        """An actual zero stays 0.00% and does not use a less-than guard.

        Ten misses show 0.00% (0/10).
        """
        self.record_many(self.save.id, 0, 10)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.score_text(window, self.save.id), "0.00% (0/10)")
        self.assertFalse(self.score_text(window, self.save.id).startswith("<"))

    def test_T065_averaging_mode_percentages_would_hide_a_qualifier(self):
        """Passive 1/1 plus Train 4/9 is 5/10, not the average of 100% and 44.44%.

        Averaging the two mode percentages would incorrectly hide the shortcut.
        The pooled score is 50.00% (5/10).
        """
        self.record_many(self.save.id, 1, 0, mode="passive")
        self.record_many(self.save.id, 4, 5, mode="train")
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.visible_ids(window), [self.save.id])
        self.assertEqual(self.score_text(window, self.save.id), "50.00% (5/10)")

    def test_T066_recent_window_is_per_shortcut_not_per_app(self):
        """Recent takes the last N trials of each shortcut, not of the whole app.

        Save has 80/100 including 8/20 most recent. Copy then records 20 later
        misses. Save still shows 40.00% (8/20), and Copy shows 0.00% (0/20).
        """
        self.record_many(self.save.id, 72, 8)
        self.record_many(self.save.id, 8, 12)
        self.record_many(self.copy.id, 0, 20)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.score_text(window, self.save.id), "40.00% (8/20)")
        self.assertEqual(self.score_text(window, self.copy.id), "0.00% (0/20)")

    def test_T067_a_zero_count_still_allows_opening_the_tab(self):
        """A zero count does not disable Needs Practice.

        Clicking the tab selects ID 3 and the label remains Needs Practice (0).
        """
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(window.tabs.checkedId(), 3)
        self.assertEqual(self.tab_text(window), "Needs Practice (0)")

    def test_T068_window_controls_hide_after_leaving_needs_practice(self):
        """Lifetime and Recent hide when Needs Practice is no longer selected.

        After Favorites is selected, the window controls are not visible.
        """
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertTrue(window.needs_practice_controls.isVisible())
        self.select_tab(window, 2)
        self.assertFalse(window.needs_practice_controls.isVisible())

    def test_T069_lifetime_tooltip_replaces_the_recent_wording(self):
        """Lifetime uses the all-attempts tooltip, not the Recent sentence.

        With defaults, the tooltip names 60 percent and 10 lifetime attempts.
        """
        self.save_needs(needs_practice_window="lifetime")
        window = self.open_window()
        self.assertEqual(
            window.tabs.button(3).toolTip(),
            "Below 60% success over all scored attempts. Requires at least 10 lifetime scored attempts.")

    def test_T070_success_rate_is_not_left_of_shortcut(self):
        """Success Rate cannot sit before Shortcut in visual order.

        Its visual index is one greater than Shortcut, and Save at 5/10 shows
        50.00% (5/10).
        """
        self.record_many(self.save.id, 5, 5)
        window = self.open_window()
        self.select_tab(window, 3)
        header = window.table.header()
        self.assertGreater(header.visualIndex(SCORE_COLUMN), header.visualIndex(2))
        self.assertEqual(header.visualIndex(SCORE_COLUMN), header.visualIndex(2) + 1)
        self.assertEqual(self.score_text(window, self.save.id), "50.00% (5/10)")

    def test_T071_caught_up_text_is_not_used_when_no_shortcut_is_evaluated(self):
        """Nine attempts are not enough to evaluate any shortcut.

        The empty state is Not enough practice data yet, not You're all caught up.
        """
        self.record_many(self.save.id, 0, 9)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertIn("Not enough practice data yet.", window.empty.text())
        self.assertNotIn("You're all caught up!", window.empty.text())

    def test_T072_settings_help_text_is_not_the_adaptive_selection_note(self):
        """The Needs Practice help text is specific to this list.

        It mentions the Needs Practice list and does not describe Adaptive
        Selection.
        """
        window = self.open_window()
        found = []

        def edit(fields, submit, dialog):
            found.extend(label.text() for label in dialog.findChildren(QLabel))

        self.edit_settings(window, edit, save=False)
        help_text = next(text for text in found if "Needs Practice list" in text)
        self.assertIn("Needs Practice list", help_text)
        self.assertNotIn("Adaptive Selection", help_text)

    def test_T073_a_stored_success_is_not_treated_as_a_miss(self):
        """Five stored successes and five misses are 5/10, not 0/10.

        Treating every committed row as a miss would hide the successes.
        """
        self.record_many(self.save.id, 5, 5)
        window = self.open_window()
        self.select_tab(window, 3)
        self.assertEqual(self.score_text(window, self.save.id), "50.00% (5/10)")
        self.assertNotEqual(self.score_text(window, self.save.id), "0.00% (0/10)")
