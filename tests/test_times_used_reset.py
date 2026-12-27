"""Times Used reset keeps daily graph history. Use disposable Stores only."""
import os
import tempfile
import unittest
import uuid
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from clickless.backup import MARKER_V4, format_backup, parse_backup
from clickless.storage import Application, Shortcut, Store, SYSTEM
from clickless.ui import MainWindow
from clickless.usage_dialog import UsageDialog


EDITOR = Application("editor", "Editor", r"C:\Editor\editor.exe")
NOTES = Application("notes", "Notes", r"C:\Notes\notes.exe")


class TimesUsedResetTests(unittest.TestCase):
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

    def add_app_shortcut(self, app, keys, action):
        """Save one practice shortcut on a disposable application record."""
        self.store.upsert_apps([app])
        shortcut = Shortcut(uuid.uuid4().hex, app.id, keys, action)
        self.store.save(shortcut)
        return next(row for row in self.store.shortcuts() if row.id == shortcut.id)

    def shortcut_uses(self, shortcut_id):
        return next(row.uses for row in self.store.shortcuts() if row.id == shortcut_id)

    def stored_days(self, shortcut_id):
        return self.store.stored_usage().get(shortcut_id, [])

    def test_single_shortcut_reset_clears_total_and_keeps_daily_history(self):
        """Clear Times Used for one shortcut that was used on two calendar days.

        The catalog total should become 0, both stored days should stay, and a
        reset marker should be recorded for the day the clear happened. The
        graph history must still be able to plot those original daily counts.
        """
        shortcut = self.add_app_shortcut(EDITOR, (17, 67), "Copy")
        first, second, reset_day = date(2026, 12, 20), date(2026, 12, 21), date(2026, 12, 26)
        for _ in range(5):
            self.store.increment(shortcut.id, first)
        for _ in range(7):
            self.store.increment(shortcut.id, second)

        reset_ids = self.store.reset_times_used(shortcut_ids=[shortcut.id], day=reset_day)

        self.assertEqual(reset_ids, [shortcut.id])
        self.assertEqual(self.shortcut_uses(shortcut.id), 0)
        self.assertEqual(self.stored_days(shortcut.id),
                         [("2026-12-20", 5), ("2026-12-21", 7)])
        self.assertEqual(self.store.usage_reset_days(shortcut.id), [reset_day])
        history = dict(self.store.usage_history(shortcut.id, today=reset_day))
        self.assertEqual(history[first], 5)
        self.assertEqual(history[second], 7)
        self.assertEqual(history[reset_day], 0)

    def test_app_reset_leaves_other_applications_unchanged(self):
        """Clear Times Used for one application while another app also has counts.

        Only the chosen application's shortcuts should go to 0 and receive a
        reset marker. The other application's catalog total and daily history
        should stay exactly as they were.
        """
        editor = self.add_app_shortcut(EDITOR, (17, 83), "Save")
        notes = self.add_app_shortcut(NOTES, (17, 70), "Find")
        day = date(2026, 12, 22)
        self.store.increment(editor.id, day)
        self.store.increment(editor.id, day)
        self.store.increment(notes.id, day)

        reset_ids = self.store.reset_times_used(app_ids=[EDITOR.id], day=date(2026, 12, 26))

        self.assertEqual(reset_ids, [editor.id])
        self.assertEqual(self.shortcut_uses(editor.id), 0)
        self.assertEqual(self.stored_days(editor.id), [("2026-12-22", 2)])
        self.assertEqual(self.store.usage_reset_days(editor.id), [date(2026, 12, 26)])
        self.assertEqual(self.shortcut_uses(notes.id), 1)
        self.assertEqual(self.stored_days(notes.id), [("2026-12-22", 1)])
        self.assertEqual(self.store.usage_reset_days(notes.id), [])

    def test_zero_count_reset_is_skipped_without_a_marker(self):
        """Ask to clear a shortcut whose Times Used is already 0.

        Nothing should change: the catalog stays at 0, daily history stays
        empty, and no reset marker is stored for a clear that had no count.
        """
        shortcut = self.add_app_shortcut(EDITOR, (17, 67), "Copy")

        reset_ids = self.store.reset_times_used(shortcut_ids=[shortcut.id], day=date(2026, 12, 26))

        self.assertEqual(reset_ids, [])
        self.assertEqual(self.shortcut_uses(shortcut.id), 0)
        self.assertEqual(self.stored_days(shortcut.id), [])
        self.assertEqual(self.store.usage_reset_days(shortcut.id), [])
        self.assertEqual(self.store.stored_resets(), {})

    def test_same_day_uses_after_reset_keep_adding_to_history(self):
        """Use a shortcut, reset it, then use it again on the same calendar day.

        The catalog total should restart from the later uses only. That day's
        graph count should keep both the earlier uses and the later ones, and
        the reset marker for that day should remain.
        """
        shortcut = self.add_app_shortcut(EDITOR, (17, 67), "Copy")
        day = date(2026, 12, 26)
        for _ in range(5):
            self.store.increment(shortcut.id, day)
        self.store.reset_times_used(shortcut_ids=[shortcut.id], day=day)
        for _ in range(3):
            self.store.increment(shortcut.id, day)

        self.assertEqual(self.shortcut_uses(shortcut.id), 3)
        self.assertEqual(self.stored_days(shortcut.id), [("2026-12-26", 8)])
        self.assertEqual(self.store.usage_reset_days(shortcut.id), [day])
        self.assertEqual(self.store.usage_history(shortcut.id, today=day), [(day, 8)])

    def test_backup_restore_keeps_history_and_reset_marker_after_clear(self):
        """Export a shortcut after Times Used was reset below the daily sum.

        Restore should keep the lowered catalog total, the original dated
        counts, and the reset day. The daily sum being higher than Times Used
        must not reject the backup or invent extra graph days.
        """
        shortcut = self.add_app_shortcut(EDITOR, (17, 83), "Save")
        first, second, reset_day = date(2026, 12, 20), date(2026, 12, 21), date(2026, 12, 26)
        for _ in range(5):
            self.store.increment(shortcut.id, first)
        for _ in range(7):
            self.store.increment(shortcut.id, second)
        self.store.reset_times_used(shortcut_ids=[shortcut.id], day=reset_day)

        document = format_backup(
            [EDITOR],
            [row for row in self.store.shortcuts(include_references=True) if row.app_id == EDITOR.id],
            self.store.stored_usage(),
            self.store.stored_trials(),
            self.store.stored_resets(),
        )
        self.assertIn(MARKER_V4, document)

        destination = Store(Path(self.path.parent) / "restored.sqlite3")
        self.addCleanup(destination.close)
        groups = parse_backup(document)
        self.assertIsNotNone(groups)
        added = destination.import_backup(list(groups.values()), "reset.md")
        restored = next(row for row in destination.shortcuts() if row.action == "Save")

        self.assertEqual(added, 1)
        self.assertEqual(restored.uses, 0)
        self.assertEqual(destination.stored_usage().get(restored.id, []),
                         [("2026-12-20", 5), ("2026-12-21", 7)])
        self.assertEqual(destination.usage_reset_days(restored.id), [reset_day])
        history = dict(destination.usage_history(restored.id, today=reset_day))
        self.assertEqual(history[first], 5)
        self.assertEqual(history[second], 7)

    def test_open_graph_shows_reset_marker_without_losing_counts(self):
        """Reset Times Used while that shortcut's usage graph is already open.

        The open dialog should refresh, keep the plotted daily counts, and mark
        today as a Times Used reset. The catalog total for that row should be 0.
        """
        window = MainWindow(self.store, monitor=False, discover=False)
        self.addCleanup(window.close)
        window.show()
        window.toggle_group(SYSTEM)
        self.app.processEvents()
        shortcut = window.shortcuts[0]
        yesterday = date.today() - timedelta(days=1)
        self.store.increment(shortcut.id, yesterday)
        self.store.increment(shortcut.id, yesterday)
        self.store.increment(shortcut.id, date.today())
        window.reload()
        window.sync_row_controls()
        window.open_usage(shortcut.id)
        self.app.processEvents()
        dialog = window.findChild(UsageDialog)
        self.assertTrue(dialog.isVisible())
        self.addCleanup(dialog.close)
        dialog.ranges.button(0).click()
        self.app.processEvents()
        before = dict(dialog.chart.history)
        self.assertEqual(before[yesterday], 2)
        self.assertEqual(before[date.today()], 1)
        self.assertEqual(dialog.chart.resets, set())

        window.apply_times_used_reset(shortcut_ids=[shortcut.id])
        self.app.processEvents()

        self.assertEqual(self.shortcut_uses(shortcut.id), 0)
        after = dict(dialog.chart.history)
        self.assertEqual(after[yesterday], 2)
        self.assertEqual(after[date.today()], 1)
        self.assertEqual(dialog.chart.resets, {date.today()})
        self.assertIn("Times Used reset", dialog.detail.text())
        self.assertEqual(self.store.usage_reset_days(shortcut.id), [date.today()])
