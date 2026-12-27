"""Daily recall charts in the scores window and each shortcut usage window.

These checks use a disposable catalog and an offscreen MainWindow. They do not
open the user's database, install a keyboard hook, or run discovery.
"""
import os
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from clickless.recall_chart import LOAD_ERROR
from clickless.score_dialog import ScoreDialog
from clickless.storage import REFERENCE_CATEGORY, REFERENCE_PREFIX, Application, Shortcut, Store
from clickless.ui import MainWindow
from clickless.usage_dialog import UsageDialog


EDITOR = Application("editor", "Editor", r"C:\Test\editor.exe")


def local_ms(day, hour=12, minute=0, second=0):
    """Return a local-clock timestamp in milliseconds for one calendar moment."""
    return int(datetime.combine(day, time(hour, minute, second)).timestamp() * 1000)


class RecallOverTimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "shortcuts.sqlite3")
        self.addCleanup(self.store.close)
        self.store.upsert_apps([EDITOR])
        self.copy = Shortcut("copy", EDITOR.id, (17, 67), "Copy")
        self.paste = Shortcut("paste", EDITOR.id, (17, 86), "Paste")
        self.store.save(self.copy)
        self.store.save(self.paste)
        self.window = MainWindow(self.store, monitor=False, discover=False)
        self.addCleanup(self.window.close)
        self.window.show()
        self.window.show_all_apps()
        self.app.processEvents()

    def record(self, shortcut, day, outcome="success", mode="passive", hour=12, minute=0, second=0,
               ended=None, offset=0):
        start = local_ms(day, hour, minute, second) + offset
        finish = ended if ended is not None else start + 400
        revealed = 1 if outcome == "reveal" else 0
        visibility = "hide"
        self.store.record_trial(
            shortcut.id, mode, visibility, start, finish, outcome, revealed, 400, 30)

    def open_scores(self):
        self.window.score_button.click()
        self.app.processEvents()
        dialog = self.window.findChild(ScoreDialog)
        self.assertIsNotNone(dialog)
        self.assertTrue(dialog.isVisible())
        self.addCleanup(dialog.close)
        return dialog

    def open_usage(self, shortcut):
        self.window.open_usage(shortcut.id)
        self.app.processEvents()
        dialog = next(
            item for item in self.window.findChildren(UsageDialog)
            if item.shortcut_id == shortcut.id and item.isVisible())
        self.addCleanup(dialog.close)
        return dialog

    def test_daily_percentages_split_days_and_modes(self):
        """Attempts on two days, in Passive and Train, keep their own daily counts.

        Monday and Tuesday each get a success and a miss in both modes. The
        stored history should report those four day-and-mode pairs separately
        instead of mixing the days or the two kinds of practice.
        """
        monday = date.today() - timedelta(days=1)
        tuesday = date.today()
        self.record(self.copy, monday, "success", "passive", hour=9)
        self.record(self.copy, monday, "fail", "passive", hour=10)
        self.record(self.copy, monday, "success", "train", hour=11)
        self.record(self.copy, monday, "fail", "train", hour=12)
        self.record(self.paste, tuesday, "success", "passive", hour=9)
        self.record(self.paste, tuesday, "fail", "passive", hour=10)
        self.record(self.paste, tuesday, "success", "train", hour=11)
        self.record(self.paste, tuesday, "success", "train", hour=12)

        history = self.store.recall_history(None, None, today=tuesday)
        self.assertEqual(history["passive"][monday], (1, 2))
        self.assertEqual(history["train"][monday], (1, 2))
        self.assertEqual(history["passive"][tuesday], (1, 2))
        self.assertEqual(history["train"][tuesday], (2, 2))

    def test_scores_window_chart_pools_every_shortcut(self):
        """The overall chart sits under the score boxes and pools every shortcut.

        Copy succeeds once and Paste succeeds once in nine Passive attempts on
        the same day. The pooled Monday value is 2/10, which is 20.00%, not the
        average of the two shortcuts' own percentages.
        """
        monday = date.today()
        self.record(self.copy, monday, "success")
        self.record(self.paste, monday, "success", offset=1)
        for index in range(8):
            self.record(self.paste, monday, "fail", hour=13, minute=index)

        dialog = self.open_scores()
        score_bottom = dialog.passive_panel.mapTo(dialog, dialog.passive_panel.rect().bottomLeft()).y()
        chart_top = dialog.recall_chart.mapTo(dialog, dialog.recall_chart.rect().topLeft()).y()
        self.assertGreater(chart_top, score_bottom)
        self.assertEqual(dialog.recall_chart.history["passive"][monday], (2, 10))
        self.assertIn("Passive 20.00% (2/10)", dialog.recall_detail.text())
        self.assertEqual(self.store.recall_history(self.copy.id)["passive"][monday], (1, 1))
        self.assertEqual(self.store.recall_history(self.paste.id)["passive"][monday], (1, 9))

    def test_usage_window_chart_shows_only_that_shortcut(self):
        """The usage chart sits under Uses per day and ignores other shortcuts.

        Copy has one successful Passive attempt. Paste has a miss on the same
        day. Copy's recall chart should stay 1/1 after Paste's attempt is saved.
        """
        today = date.today()
        self.record(self.copy, today, "success")
        dialog = self.open_usage(self.copy)
        uses_bottom = dialog.chart.mapTo(dialog, dialog.chart.rect().bottomLeft()).y()
        recall_top = dialog.recall_chart.mapTo(dialog, dialog.recall_chart.rect().topLeft()).y()
        self.assertGreater(recall_top, uses_bottom)
        self.assertEqual(dialog.recall_chart.history["passive"][today], (1, 1))

        self.record(self.paste, today, "fail", offset=1)
        dialog.refresh()
        self.app.processEvents()
        self.assertEqual(dialog.recall_chart.history["passive"][today], (1, 1))
        self.assertNotIn(today, dialog.recall_chart.history["train"])

    def test_range_buttons_keep_both_usage_charts_on_the_same_dates(self):
        """One range click moves both usage charts to the same first and last days.

        The usage window opens on 7 days. Choosing 30 days and then All time
        should keep the uses chart and the recall chart on identical endpoints.
        """
        today = date.today()
        self.store.increment(self.copy.id, today - timedelta(days=10))
        self.record(self.copy, today - timedelta(days=10), "success")
        dialog = self.open_usage(self.copy)

        for days in (7, 30, 0):
            dialog.ranges.button(days).click()
            self.app.processEvents()
            uses_days = [day for day, _count in dialog.chart.history]
            recall_days = dialog.recall_chart.days
            self.assertEqual(uses_days[0], recall_days[0])
            self.assertEqual(uses_days[-1], recall_days[-1])
            self.assertEqual(uses_days, recall_days)
            if days:
                self.assertEqual(len(recall_days), days)
                self.assertEqual(recall_days[-1], today)

    def test_open_windows_update_without_changing_the_selected_range(self):
        """A saved attempt refreshes an open chart and leaves the range alone.

        Both windows are switched to 30 days first. After a new Passive success
        is stored and the windows refresh, each chart includes that attempt and
        30 days is still the selected range.
        """
        today = date.today()
        scores = self.open_scores()
        usage = self.open_usage(self.copy)
        scores.ranges.button(30).click()
        usage.ranges.button(30).click()
        self.app.processEvents()
        self.assertEqual(scores.ranges.checkedId(), 30)
        self.assertEqual(usage.ranges.checkedId(), 30)
        self.assertNotIn(today, scores.recall_chart.history["passive"])

        self.record(self.copy, today, "success")
        self.window.refresh_scores()
        self.app.processEvents()

        self.assertEqual(scores.ranges.checkedId(), 30)
        self.assertEqual(usage.ranges.checkedId(), 30)
        self.assertEqual(scores.recall_chart.history["passive"][today], (1, 1))
        self.assertEqual(usage.recall_chart.history["passive"][today], (1, 1))
        self.assertEqual(len(scores.recall_chart.days), 30)
        self.assertEqual(len(usage.recall_chart.days), 30)

    def test_empty_day_has_no_value_and_a_miss_day_is_zero(self):
        """A day without practice is omitted, while a day of only misses is 0%.

        Copy succeeds two days ago and fails today, with yesterday left empty.
        Yesterday should have no stored recall sample. Today should be 0/1.
        """
        today = date.today()
        earlier = today - timedelta(days=2)
        yesterday = today - timedelta(days=1)
        self.record(self.copy, earlier, "success")
        self.record(self.copy, today, "fail")

        history = self.store.recall_history(self.copy.id, 7, today=today)
        self.assertEqual(history["passive"][earlier], (1, 1))
        self.assertNotIn(yesterday, history["passive"])
        self.assertNotIn(yesterday, history["train"])
        self.assertEqual(history["passive"][today], (0, 1))

        dialog = self.open_usage(self.copy)
        points = dict(dialog.recall_chart.series_points("passive"))
        yesterday_index = dialog.recall_chart.days.index(yesterday)
        today_index = dialog.recall_chart.days.index(today)
        self.assertNotIn(yesterday_index, points)
        self.assertEqual(points[today_index], 0.0)

    def test_attempt_starting_before_midnight_belongs_to_that_day(self):
        """An attempt that starts at 23:59 stays on that day even if it ends later.

        The prompt starts just before local midnight and ends after midnight.
        Daily grouping uses the start time, so the attempt belongs to the first
        calendar day and does not appear on the next morning.
        """
        day = date.today() - timedelta(days=1)
        start = local_ms(day, 23, 59, 30)
        ended = local_ms(date.today(), 0, 1, 0)
        self.record(self.copy, day, "success", hour=23, minute=59, second=30, ended=ended)
        history = self.store.recall_history(self.copy.id, None, today=date.today())
        self.assertEqual(history["passive"][day], (1, 1))
        self.assertNotIn(date.today(), history["passive"])
        self.assertEqual(
            local_ms(day, 23, 59, 30),
            self.store.stored_trials()[self.copy.id][0]["started_at"])

    def test_all_time_starts_at_the_earliest_attempt_or_today(self):
        """All time follows the first attempt, and a blank history shows today only.

        A scored attempt three days before the first Times Used date should move
        both usage charts back to that attempt. A shortcut with neither uses nor
        attempts should show only today on both charts.
        """
        today = date.today()
        attempt_day = today - timedelta(days=6)
        use_day = today - timedelta(days=3)
        self.record(self.copy, attempt_day, "success")
        self.store.increment(self.copy.id, use_day)
        dialog = self.open_usage(self.copy)
        dialog.ranges.button(0).click()
        self.app.processEvents()
        self.assertEqual(dialog.chart.history[0][0], attempt_day)
        self.assertEqual(dialog.recall_chart.days[0], attempt_day)
        self.assertEqual(dialog.chart.history[-1][0], today)
        self.assertEqual(dialog.recall_chart.days[-1], today)

        empty = self.open_usage(self.paste)
        empty.ranges.button(0).click()
        self.app.processEvents()
        self.assertEqual([day for day, _count in empty.chart.history], [today])
        self.assertEqual(empty.recall_chart.days, [today])

    def test_clear_times_used_leaves_the_recall_chart_unchanged(self):
        """Resetting Times Used does not rewrite daily recall.

        Copy is used and then answered correctly. After Times Used is cleared,
        the usage total is 0, but the recall chart still shows the same success.
        """
        today = date.today()
        self.store.increment(self.copy.id, today)
        self.record(self.copy, today, "success")
        self.window.reload()
        dialog = self.open_usage(self.copy)
        before = {
            "passive": dict(dialog.recall_chart.history["passive"]),
            "train": dict(dialog.recall_chart.history["train"]),
        }
        self.window.apply_times_used_reset(shortcut_ids=[self.copy.id])
        self.app.processEvents()
        self.assertEqual(next(row.uses for row in self.store.shortcuts() if row.id == self.copy.id), 0)
        self.assertEqual(dialog.recall_chart.history["passive"], before["passive"])
        self.assertEqual(dialog.recall_chart.history["train"], before["train"])
        self.assertEqual(dialog.recall_chart.history["passive"][today], (1, 1))

    def test_empty_states_leave_the_chart_blank(self):
        """No attempts, attempts outside the range, and a Reference shortcut stay blank.

        The later scores-window change asked for a blank graph instead of an
        in-chart information message. These three empty cases should therefore
        keep the axes visible, store no recall points, and show no overlay text.
        """
        today = date.today()
        scores = self.open_scores()
        self.assertIsNone(scores.recall_chart.message)
        self.assertEqual(scores.recall_chart.history, {"passive": {}, "train": {}})

        old = today - timedelta(days=20)
        self.record(self.copy, old, "success")
        scores.refresh()
        usage = self.open_usage(self.copy)
        self.assertEqual(scores.ranges.checkedId(), 7)
        self.assertIsNone(scores.recall_chart.message)
        self.assertEqual(scores.recall_chart.history["passive"], {})
        self.assertIsNone(usage.recall_chart.message)
        self.assertEqual(usage.recall_chart.history["passive"], {})
        scores.ranges.button(0).click()
        self.app.processEvents()
        self.assertEqual(scores.recall_chart.history["passive"][old], (1, 1))

        reference = Shortcut(
            "ref", EDITOR.id, (REFERENCE_PREFIX, *map(ord, "Ctrl+S")), "Save notes",
            REFERENCE_CATEGORY, enabled=False)
        self.store.save(reference)
        self.window.reload()
        self.store.record_trial(
            reference.id, "passive", "hide", local_ms(today), local_ms(today) + 400,
            "success", 0, 400, 30)
        reference_dialog = self.open_usage(reference)
        self.assertTrue(reference.reference_only)
        self.assertIsNone(reference_dialog.recall_chart.message)
        self.assertEqual(reference_dialog.recall_chart.history, {"passive": {}, "train": {}})

    def test_impossible_and_future_attempts_stay_off_the_chart(self):
        """Unreadable or future start times are omitted and do not raise.

        A trial dated tomorrow and a trial whose timestamp SQLite cannot turn
        into a date should both stay out of recall_history. Reading the chart
        data should succeed instead of failing the window.
        """
        today = date.today()
        self.record(self.copy, today, "success")
        future = today + timedelta(days=1)
        self.store.record_trial(
            self.copy.id, "passive", "hide", local_ms(future), local_ms(future) + 400,
            "fail", 0, 400, 30)
        impossible = 2**63 - 1
        self.store.db.execute(
            """INSERT INTO practice_trials(
                   id, shortcut_id, mode, visibility, started_at, ended_at, outcome,
                   scored, revealed, response_ms, deadline_seconds)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (impossible, self.copy.id, "train", "hide", impossible, impossible, "fail",
             0, 0, 400, 30))
        self.store.db.commit()

        history = self.store.recall_history(self.copy.id, None, today=today)
        self.assertEqual(history["passive"], {today: (1, 1)})
        self.assertEqual(history["train"], {})
        dialog = self.open_scores()
        self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.recall_chart.history["passive"].get(today), (1, 1))
        self.assertNotIn(future, dialog.recall_chart.days)

    def test_failed_recall_read_shows_the_error_and_keeps_the_window_open(self):
        """A database error paints the chart error and leaves the window usable.

        recall_history is forced to fail while the scores window is open. The
        chart should show Could not load recall history, and Close should still
        be available.
        """
        dialog = self.open_scores()
        with patch.object(self.store, "recall_history", side_effect=sqlite3.Error("read failed")):
            dialog.refresh()
            self.app.processEvents()
        self.assertTrue(dialog.isVisible())
        self.assertEqual(dialog.recall_chart.message, LOAD_ERROR)
        self.assertEqual(dialog.recall_chart.message, "Could not load recall history.")
        self.assertTrue(dialog.close_button.isEnabled())
        self.assertEqual(dialog.recall_chart.history, {"passive": {}, "train": {}})
