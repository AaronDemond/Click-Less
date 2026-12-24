"""Daily usage and the chart popup. Never open the user's database or keyboard hook."""
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from shortcutmaster.storage import Store, SYSTEM
from shortcutmaster.ui import MainWindow
from shortcutmaster.usage_dialog import UsageDialog


class UsageGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "shortcuts.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.close())
        self.first, self.second = self.store.shortcuts()[:2]

    def open_graph(self, shortcut):
        """Click the actual row control so the delegate must pass the right shortcut ID."""
        window = MainWindow(self.store, monitor=False, discover=False)
        self.addCleanup(window.close)
        window.show()
        window.toggle_group(SYSTEM)
        self.app.processEvents()
        window.sync_row_controls()
        table = window.table
        row = window.rows[shortcut.id]
        chart = table.itemWidget(row, 9)
        pencil = table.itemWidget(row, 7)
        self.assertLess(chart.x(), pencil.x())
        chart.click()
        self.app.processEvents()
        dialog = window.findChild(UsageDialog)
        self.assertTrue(dialog.isVisible())
        self.addCleanup(dialog.close)
        return dialog

    def test_same_day_uses_accumulate_and_survive_restart(self):
        """Start from an older database with undated totals and command activity.

        Only the three new uses should contribute to the daily point and the
        table total. Reopening must preserve both instead of repeating the reset.
        """
        with self.store.db as db:
            db.execute("DELETE FROM metadata WHERE key='shortcut_usage_v1'")
            db.execute("UPDATE shortcuts SET uses=12")
            db.execute("CREATE TABLE daily_usage(app TEXT, cmd TEXT, day TEXT, clicks INT, presses INT)")
            db.execute("INSERT INTO daily_usage VALUES('app','copy','2025-01-01',1,4)")
        self.store.close()
        self.store = Store(self.path)
        day = date(2026, 3, 3)
        for _ in range(3):
            self.store.increment(self.first.id, day)
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.usage_history(self.first.id, today=day), [(day, 3)])
        self.assertEqual(self.store.shortcuts()[0].uses, 3)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM daily_usage").fetchone()[0], 0)

    def test_daily_points_follow_calendar_order(self):
        """Insert three days out of order across New Year's Day.

        The all-time graph should place the earliest date on the left and
        the most recent date on the right, with each day's own count.
        """
        a, b, c = date(2025, 12, 31), date(2026, 1, 1), date(2026, 1, 2)
        for day in (c, a, b, c, b, c):
            self.store.increment(self.first.id, day)
        self.assertEqual(self.store.usage_history(self.first.id, today=c),
                         [(a, 1), (b, 2), (c, 3)])

    def test_unused_shortcut_opens_empty_graph_in_each_range(self):
        """A newly created shortcut has no first-use date or positive Y maximum.

        Render the default popup and both alternate ranges to exercise the
        zero baseline and the single-day all-time chart without inventing uses.
        """
        dialog = self.open_graph(self.first)
        self.assertEqual(dialog.ranges.checkedId(), 7)
        for days, length in ((7, 7), (30, 30), (0, 1)):
            dialog.ranges.button(days).click()
            self.app.processEvents()
            self.assertFalse(dialog.chart.grab().isNull())
            self.assertEqual([n for _, n in dialog.chart.history], [0] * length)
            self.assertIn("0 uses", dialog.detail.text())

    def test_inactive_days_stay_on_the_axis_at_zero(self):
        """Keep gaps and trailing inactive dates, including leap day.

        A use just before the seven-day window must stay outside it. Inside
        the window, leading, intervening and final idle days all count as zero.
        """
        today = date(2024, 3, 2)
        for days_ago in (7, 5, 1):
            self.store.increment(self.first.id, today - timedelta(days=days_ago))
        history = self.store.usage_history(self.first.id, 7, today=today)
        self.assertEqual([n for _, n in history], [0, 1, 0, 0, 0, 1, 0])
        self.assertEqual(history[4], (date(2024, 2, 29), 0))
        self.assertEqual(history[-1], (today, 0))

    def test_another_shortcut_cannot_change_the_open_graph(self):
        """Show one row while both shortcuts receive ordinary usage events.

        The popup should follow its own row live, even when another shortcut
        in the same application is used on the same date.
        """
        self.store.increment(self.first.id, date.today() - timedelta(days=2))
        dialog = self.open_graph(self.first)
        bridge = dialog.parent().bridge
        bridge.usage.emit(self.first.id)
        bridge.usage.emit(self.second.id)
        bridge.usage.emit(self.second.id)
        self.app.processEvents()
        self.assertEqual([n for _, n in dialog.chart.history], [0, 0, 0, 0, 1, 0, 1])
        self.assertIn("2 uses", dialog.detail.text())
        self.assertEqual(self.store.usage_history(self.second.id), [(date.today(), 2)])
