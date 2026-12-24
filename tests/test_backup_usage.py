"""Backup export and restore of daily shortcut usage. Use disposable Stores only."""
import json
import tempfile
import unittest
import uuid
from datetime import date
from pathlib import Path

from shortcutmaster.backup import MARKER, MARKER_V1, format_backup, parse_backup
from shortcutmaster.storage import Application, Shortcut, Store


EDITOR = Application("editor", "Editor", r"C:\Editor\editor.exe")
NOTES = Application("notes", "Notes", r"C:\Notes\notes.exe")


class BackupUsageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "shortcuts.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)

    def add_app_shortcut(self, store, app, keys, action):
        """Save one practice shortcut on a disposable application record."""
        store.upsert_apps([app])
        shortcut = Shortcut(uuid.uuid4().hex, app.id, keys, action)
        store.save(shortcut)
        return next(row for row in store.shortcuts() if row.id == shortcut.id)

    def export_apps(self, store, apps):
        """Export the same Store snapshot the main window would write."""
        selected = {app.id for app in apps}
        shortcuts = [row for row in store.shortcuts(include_references=True) if row.app_id in selected]
        return format_backup(apps, shortcuts, store.stored_usage())

    def restore(self, document, store, filename="backup.md"):
        """Parse a backup and commit every recognized application group."""
        groups = parse_backup(document)
        self.assertIsNotNone(groups)
        return store.import_backup(list(groups.values()), filename)

    def stored_days(self, store, shortcut_id):
        return store.stored_usage().get(shortcut_id, [])

    def shortcut_by_action(self, store, app_id, action):
        return next(row for row in store.shortcuts() if row.app_id == app_id and row.action == action)

    def rewrite_payload(self, document, mutate, marker=MARKER):
        """Rebuild a backup comment after changing the embedded JSON records."""
        prefix, payload = document.split(marker, 1)
        records = json.loads(payload[:-len("\n-->")])
        mutate(records)
        encoded = json.dumps(records, ensure_ascii=False).replace("--", r"\u002d\u002d")
        return prefix + marker + encoded + "\n-->\n"

    def test_round_trip_restores_daily_counts_for_one_shortcut(self):
        """Export a shortcut used on several dates, then restore it into an empty catalog.

        The destination should keep the lifetime total and each stored day, and a
        later all-time graph read should show those same dated counts.
        """
        source = self.add_app_shortcut(self.store, EDITOR, (17, 83), "Save")
        first, second, third = date(2026, 1, 2), date(2026, 1, 4), date(2026, 1, 5)
        for day in (first, first, second, third, third, third):
            self.store.increment(source.id, day)
        document = self.export_apps(self.store, [EDITOR])
        self.assertIn(MARKER, document)

        destination = Store(Path(self.path.parent) / "restored.sqlite3")
        self.addCleanup(destination.close)
        added = self.restore(document, destination)
        restored = self.shortcut_by_action(destination, EDITOR.id, "Save")

        self.assertEqual(added, 1)
        self.assertEqual(restored.uses, 6)
        self.assertEqual(self.stored_days(destination, restored.id),
                         [("2026-01-02", 2), ("2026-01-04", 1), ("2026-01-05", 3)])
        history = dict(destination.usage_history(restored.id, today=third))
        self.assertEqual(history[first], 2)
        self.assertEqual(history[second], 1)
        self.assertEqual(history[third], 3)
        self.assertEqual(history[date(2026, 1, 3)], 0)

    def test_round_trip_keeps_each_apps_dates_separate(self):
        """Export two applications whose shortcuts were used on different days.

        After restore, each shortcut should keep only its own dates and counts
        instead of mixing history across applications.
        """
        editor = self.add_app_shortcut(self.store, EDITOR, (17, 83), "Save")
        notes = self.add_app_shortcut(self.store, NOTES, (17, 70), "Find")
        self.store.increment(editor.id, date(2026, 2, 1))
        self.store.increment(editor.id, date(2026, 2, 1))
        self.store.increment(notes.id, date(2026, 2, 3))
        document = self.export_apps(self.store, [EDITOR, NOTES])

        destination = Store(Path(self.path.parent) / "two-apps.sqlite3")
        self.addCleanup(destination.close)
        added = self.restore(document, destination)
        restored_editor = self.shortcut_by_action(destination, EDITOR.id, "Save")
        restored_notes = self.shortcut_by_action(destination, NOTES.id, "Find")

        self.assertEqual(added, 2)
        self.assertEqual(restored_editor.uses, 2)
        self.assertEqual(restored_notes.uses, 1)
        self.assertEqual(self.stored_days(destination, restored_editor.id), [("2026-02-01", 2)])
        self.assertEqual(self.stored_days(destination, restored_notes.id), [("2026-02-03", 1)])

    def test_v1_backup_restores_totals_without_daily_rows(self):
        """Import an older backup that recorded a lifetime total and no dates.

        Compatibility should keep the total, leave the daily table empty, and
        avoid inventing graph points from that total.
        """
        source = self.add_app_shortcut(self.store, EDITOR, (17, 83), "Save")
        self.store.increment(source.id, date(2026, 3, 1))
        self.store.increment(source.id, date(2026, 3, 2))
        current = self.export_apps(self.store, [EDITOR])

        def drop_history(records):
            for record in records:
                for row in record["shortcuts"]:
                    row.pop("usage_history", None)

        document = self.rewrite_payload(current, drop_history).replace(MARKER, MARKER_V1, 1)
        destination = Store(Path(self.path.parent) / "v1.sqlite3")
        self.addCleanup(destination.close)
        added = self.restore(document, destination)
        restored = self.shortcut_by_action(destination, EDITOR.id, "Save")

        self.assertEqual(added, 1)
        self.assertEqual(restored.uses, 2)
        self.assertEqual(self.stored_days(destination, restored.id), [])
        self.assertEqual(destination.usage_history(restored.id, today=date(2026, 3, 2)),
                         [(date(2026, 3, 2), 0)])

    def test_malformed_daily_history_is_rejected_without_writes(self):
        """Reject a recognized v2 backup whose dates or counts cannot be trusted.

        A bad calendar day, a repeated day, and a daily sum above the lifetime
        total should each fail parsing and leave the destination catalog empty
        of the backup shortcut.
        """
        source = self.add_app_shortcut(self.store, EDITOR, (17, 83), "Save")
        self.store.increment(source.id, date(2026, 4, 1))
        document = self.export_apps(self.store, [EDITOR])
        destination = Store(Path(self.path.parent) / "malformed.sqlite3")
        self.addCleanup(destination.close)
        before = [(row.app_id, row.action, row.uses) for row in destination.shortcuts(include_references=True)]

        def with_history(history, uses=None):
            def mutate(records):
                row = records[0]["shortcuts"][0]
                row["usage_history"] = history
                if uses is not None:
                    row["uses"] = uses
            return self.rewrite_payload(document, mutate)

        cases = (
            with_history([{"day": "2026-13-01", "uses": 1}]),
            with_history([{"day": "2026-04-01", "uses": 1}, {"day": "2026-04-01", "uses": 1}], uses=2),
            with_history([{"day": "2026-04-01", "uses": 2}], uses=1),
        )
        for bad in cases:
            with self.subTest(document=bad):
                with self.assertRaises(ValueError):
                    parse_backup(bad)
                after = [(row.app_id, row.action, row.uses)
                         for row in destination.shortcuts(include_references=True)]
                self.assertEqual(after, before)
                self.assertFalse(any(row.action == "Save" and row.app_id == EDITOR.id
                                     for row in destination.shortcuts()))

    def test_duplicate_restore_leaves_existing_history_unchanged(self):
        """Restore onto a catalog that already has the same practice shortcut.

        The existing row should be skipped, keeping its own total and dates
        instead of taking the backup's later history.
        """
        source = self.add_app_shortcut(self.store, EDITOR, (17, 83), "Save")
        self.store.increment(source.id, date(2026, 5, 1))
        self.store.increment(source.id, date(2026, 5, 2))
        document = self.export_apps(self.store, [EDITOR])

        destination = Store(Path(self.path.parent) / "duplicate.sqlite3")
        self.addCleanup(destination.close)
        existing = self.add_app_shortcut(destination, EDITOR, (17, 83), "Save")
        destination.increment(existing.id, date(2026, 4, 20))
        added = self.restore(document, destination)
        kept = self.shortcut_by_action(destination, EDITOR.id, "Save")

        self.assertEqual(added, 0)
        self.assertEqual(kept.id, existing.id)
        self.assertEqual(kept.uses, 1)
        self.assertEqual(self.stored_days(destination, kept.id), [("2026-04-20", 1)])

    def test_undated_remainder_is_preserved_without_invented_days(self):
        """Export a shortcut whose lifetime total is higher than its dated uses.

        Restore should keep that undated remainder on the total and write only
        the days that were actually stored.
        """
        source = self.add_app_shortcut(self.store, EDITOR, (17, 83), "Save")
        self.store.increment(source.id, date(2026, 6, 1))
        self.store.increment(source.id, date(2026, 6, 3))
        with self.store.db:
            self.store.db.execute("UPDATE shortcuts SET uses=5 WHERE id=?", (source.id,))
        document = self.export_apps(self.store, [EDITOR])

        destination = Store(Path(self.path.parent) / "remainder.sqlite3")
        self.addCleanup(destination.close)
        self.restore(document, destination)
        restored = self.shortcut_by_action(destination, EDITOR.id, "Save")

        self.assertEqual(restored.uses, 5)
        self.assertEqual(self.stored_days(destination, restored.id),
                         [("2026-06-01", 1), ("2026-06-03", 1)])
        history = dict(destination.usage_history(restored.id, today=date(2026, 6, 3)))
        self.assertEqual(history[date(2026, 6, 1)], 1)
        self.assertEqual(history[date(2026, 6, 2)], 0)
        self.assertEqual(history[date(2026, 6, 3)], 1)
        self.assertEqual(sum(history.values()), 2)

    def test_undo_restore_removes_imported_daily_history(self):
        """Undo a successful backup restore after daily history was written.

        Removing the import batch should delete the restored shortcut and cascade
        away the dated rows that arrived with it.
        """
        source = self.add_app_shortcut(self.store, EDITOR, (17, 83), "Save")
        self.store.increment(source.id, date(2026, 7, 4))
        self.store.increment(source.id, date(2026, 7, 4))
        document = self.export_apps(self.store, [EDITOR])

        destination = Store(Path(self.path.parent) / "undo.sqlite3")
        self.addCleanup(destination.close)
        added = self.restore(document, destination)
        restored = self.shortcut_by_action(destination, EDITOR.id, "Save")
        self.assertEqual(added, 1)
        self.assertEqual(self.stored_days(destination, restored.id), [("2026-07-04", 2)])

        batch = destination.import_history()[0]["id"]
        destination.undo_import(batch)

        self.assertFalse(any(row.id == restored.id for row in destination.shortcuts()))
        self.assertEqual(self.stored_days(destination, restored.id), [])
        self.assertEqual(
            destination.db.execute("SELECT COUNT(*) FROM shortcut_usage WHERE shortcut_id=?",
                                   (restored.id,)).fetchone()[0],
            0)
