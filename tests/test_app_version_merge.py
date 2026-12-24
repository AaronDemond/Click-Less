"""Version reconciliation against disposable data; no discovery, UI or live database.

Version metadata is mocked so each test exercises Store's actual merge transaction
without depending on installed software or Windows executable resources.
"""
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import patch

from shortcutmaster.storage import Application, Shortcut, Store


class AppVersionMergeTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "shortcuts.sqlite3"
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.close())
        self.versions = {"old-app": 1, "new-app": 3}
        self.store.upsert_apps([
            Application(app_id, "Editor", rf"C:\Editor\{version}\editor.exe")
            for app_id, version in self.versions.items()
        ])

    def merge(self):
        def identity(app):
            return ("editor-family", (True, (self.versions[app.id],), app.id))
        with patch("shortcutmaster.windows.product_version", side_effect=identity):
            return self.store.merge_discovered_apps([])

    def save_pair(self, *, old_keys=(17, 75), new_keys=(17, 75), **new_settings):
        old = Shortcut("old", "old-app", old_keys, "Open search", priority=9, favorite=True)
        new = Shortcut("new", "new-app", new_keys, "Open search", **new_settings)
        self.store.save_many([old, new])
        return old, new

    def use(self, shortcut, day, count):
        for _ in range(count):
            self.store.increment(shortcut.id, date.fromisoformat(day))

    def rows(self):
        return {row.id: row for row in self.store.shortcuts(include_references=True)}

    def days(self, shortcut_id):
        return dict(self.store.db.execute(
            "SELECT day,uses FROM shortcut_usage WHERE shortcut_id=? ORDER BY day", (shortcut_id,)))

    def snapshot(self):
        """Capture all persisted tables, including import ownership and app remapping."""
        return list(self.store.db.iterdump())

    def test_separate_dates_preserve_combined_usage(self):
        """An ordinary upgrade keeps the newer ID and all recorded dates.

        The donor disappears only after both its lifetime count and daily rows
        have moved. No replacement archive is necessary for successful transfers.
        """
        old, new = self.save_pair()
        self.use(old, "2026-01-02", 4)
        self.use(new, "2026-01-04", 2)
        self.assertEqual(self.merge(), {"old-app": "new-app"})
        rows = self.rows()
        self.assertNotIn(old.id, rows)
        self.assertEqual(rows[new.id], replace(new, uses=6))
        self.assertEqual(self.days(new.id), {"2026-01-02": 4, "2026-01-04": 2})
        self.assertEqual(self.days(old.id), {})
        self.assertIsNone(self.store.db.execute(
            "SELECT name FROM sqlite_master WHERE name='retired_shortcuts'").fetchone())
        self.assertEqual(self.store.usage_history(new.id, today=date(2026, 1, 4)),
                         [(date(2026, 1, 2), 4), (date(2026, 1, 3), 0), (date(2026, 1, 4), 2)])

    def test_overlapping_dates_keep_all_newer_settings(self):
        """Sum same-day uses, while the newer row wins every non-usage field.

        Both favorite directions matter: the policy is newer-wins, not logical
        OR. Different keys/categories and a long-sequence override must survive.
        """
        for favorite in (False, True):
            suffix = str(favorite)
            old = Shortcut("old-" + suffix, "old-app", (112 + int(favorite),),
                           "Action " + suffix, "Older category", enabled=True,
                           priority=10, favorite=not favorite)
            new = Shortcut("new-" + suffix, "new-app", (-1, *map(ord, "abcd" + suffix)),
                           old.action, "Newer category", enabled=False, muted=True,
                           priority=2, favorite=favorite, sequence_override=True)
            self.store.save_many([old, new])
            self.use(old, "2026-02-01", 3)
            self.use(new, "2026-02-01", 2)
        before = self.rows()
        self.merge()
        for favorite in (False, True):
            sid = "new-" + str(favorite)
            self.assertEqual(self.rows()[sid], replace(before[sid], uses=5))
            self.assertEqual(self.days(sid), {"2026-02-01": 5})

    def test_action_match_wins_over_different_key_match(self):
        """A donor matching two newer rows transfers to the same action only.

        The key-matching row must retain its own total/history; assigning the
        donor to both would double-count usage and blur distinct actions.
        """
        old, action = self.save_pair(new_keys=(17, 80))
        key = Shortcut("key-match", "new-app", old.keys, "Other action")
        self.store.save(key)
        for row, count in ((old, 4), (action, 2), (key, 1)):
            self.use(row, "2026-03-01", count)
        self.merge()
        self.assertEqual(self.rows()[action.id].uses, 6)
        self.assertEqual(self.days(action.id), {"2026-03-01": 6})
        self.assertEqual(self.rows()[key.id].uses, 1)
        self.assertEqual(self.days(key.id), {"2026-03-01": 1})

    def test_key_only_matches_include_reference_encodings(self):
        """Different actions still collide by canonical keys, including references.

        Check both directions of reference-versus-chord matching and ordinary
        combinations. A reference recipient must retain its reference flags.
        """
        pairs = []
        for index, text in enumerate(("Ctrl+K", "Ctrl+L", "Ctrl+M")):
            chord = (17, 75 + index)
            reference = (-3, *map(ord, text))
            old = Shortcut(f"old-{index}", "old-app", reference if index == 0 else chord,
                           f"Older action {index}")
            new = Shortcut(f"new-{index}", "new-app", reference if index == 1 else chord,
                           f"Newer action {index}", favorite=True, priority=8).classified()
            self.store.save_many([old, new])
            self.use(old, "2026-03-02", 2)
            pairs.append((old, new))
        self.merge()
        for old, new in pairs:
            self.assertNotIn(old.id, self.rows())
            self.assertEqual(self.rows()[new.id], replace(new, uses=2))
            self.assertEqual(self.days(new.id), {"2026-03-02": 2})

    def test_legacy_duplicate_actions_have_stable_recipient(self):
        """Legacy action duplicates choose matching keys, then earliest rowid.

        Such duplicates cannot be created through today's save API, so the
        fixture deliberately emulates older persisted data with SQL. The same
        donor must never fan out to more than one recipient.
        """
        first = Shortcut("first", "new-app", (112,), "Shared action")
        second = Shortcut("second", "new-app", (113,), "Temporary action")
        keyed = Shortcut("keyed", "old-app", second.keys, "Shared action")
        fallback = Shortcut("fallback", "old-app", (114,), "Temporary donor")
        self.store.save_many([first, second, keyed, fallback])
        with self.store.db:
            self.store.db.execute("UPDATE shortcuts SET action='Shared action' WHERE id IN ('second','fallback')")
        self.use(keyed, "2026-03-03", 3)
        self.use(fallback, "2026-03-03", 5)
        self.merge()
        self.assertEqual(self.rows()[first.id].uses, 5)
        self.assertEqual(self.rows()[second.id].uses, 3)
        self.assertEqual(self.days(first.id), {"2026-03-03": 5})
        self.assertEqual(self.days(second.id), {"2026-03-03": 3})

    def test_undated_totals_are_not_reconstructed_from_daily_history(self):
        """Historical/imported totals can legitimately exceed recorded daily uses.

        Preserve those totals independently and do not invent dates for the
        missing portion. Existing retired archives must not be replayed.
        """
        old, new = self.save_pair()
        self.use(old, "2026-03-04", 2)
        self.use(new, "2026-03-04", 1)
        with self.store.db:
            self.store.db.execute("UPDATE shortcuts SET uses=120 WHERE id='old'")
            self.store.db.execute("UPDATE shortcuts SET uses=3 WHERE id='new'")
            self.store.db.execute("CREATE TABLE retired_shortcuts(id TEXT PRIMARY KEY, original TEXT)")
            self.store.db.execute("INSERT INTO retired_shortcuts VALUES('archive', '{\"uses\":999}')")
        self.merge()
        self.assertEqual(self.rows()[new.id].uses, 123)
        self.assertEqual(self.days(new.id), {"2026-03-04": 3})
        self.assertEqual(tuple(self.store.db.execute("SELECT * FROM retired_shortcuts").fetchone()),
                         ("archive", '{"uses":999}'))

    def test_multiple_versions_restart_and_rediscovery_do_not_repeat_usage(self):
        """Merge three versions into the preferred row exactly once.

        Reopening and rediscovering the empty older app records must not replay
        usage or depend on an in-memory marker to prevent double counting.
        """
        old, new = self.save_pair()
        self.versions["middle-app"] = 2
        middle_app = Application("middle-app", "Editor", r"C:\Editor\2\editor.exe")
        self.store.upsert_apps([middle_app])
        middle = Shortcut("middle", middle_app.id, old.keys, old.action)
        self.store.save(middle)
        for row, count in ((old, 2), (middle, 3), (new, 4)):
            self.use(row, "2026-03-05", count)
        self.merge()
        self.assertEqual(self.rows()[new.id].uses, 9)
        self.assertEqual(self.merge(), {})
        self.store.close()
        self.store = Store(self.path)
        self.store.upsert_apps([
            Application(app_id, "Editor", rf"C:\Editor\{version}\editor.exe")
            for app_id, version in self.versions.items()
        ])
        self.merge()
        self.assertEqual(self.rows()[new.id].uses, 9)
        self.assertEqual(self.days(new.id), {"2026-03-05": 9})
        self.assertNotIn(old.id, self.rows())
        self.assertNotIn(middle.id, self.rows())

    def test_write_failure_and_count_overflow_roll_back_merge(self):
        """Keep all persisted state when transfer fails or counts cannot fit.

        A temporary trigger rejects daily insertion after the total was updated.
        Separate cases overflow lifetime and same-day counts, ensuring SQLite
        cannot silently promote an overflowing sum to a floating-point value.
        """
        old, new = self.save_pair()
        self.use(old, "2026-03-06", 1)
        self.use(new, "2026-03-06", 1)
        for failure in ("write", "total", "daily"):
            with self.subTest(failure=failure):
                with self.store.db:
                    self.store.db.execute("UPDATE shortcuts SET uses=1")
                    self.store.db.execute("UPDATE shortcut_usage SET uses=1")
                    if failure == "total":
                        self.store.db.execute("UPDATE shortcuts SET uses=? WHERE id='new'", (2**63 - 1,))
                    if failure == "daily":
                        self.store.db.execute("UPDATE shortcut_usage SET uses=? WHERE shortcut_id='new'", (2**63 - 1,))
                if failure == "write":
                    self.store.db.execute("""CREATE TEMP TRIGGER reject_transfer
                        BEFORE INSERT ON shortcut_usage WHEN NEW.shortcut_id='new'
                        BEGIN SELECT RAISE(ABORT, 'injected transfer failure'); END""")
                before = self.snapshot()
                error = sqlite3.IntegrityError if failure == "write" else ValueError
                with self.assertRaises(error):
                    self.merge()
                self.assertEqual(self.snapshot(), before)
                if failure == "write":
                    self.store.db.execute("DROP TRIGGER reject_transfer")

    def test_import_undo_follows_surviving_shortcut_ownership(self):
        """Usage becomes permanent history of the newer import's shortcut.

        Undoing the donor batch must not subtract transferred counts or remove
        the survivor. Undoing the survivor's batch removes its combined history.
        """
        old = Shortcut("old", "old-app", (17, 75), "Open search", "Old category")
        new = Shortcut("new", "new-app", old.keys, old.action, "New category")
        old_batch = self.store.import_shortcuts([old], "old.md")
        new_batch = self.store.import_shortcuts([new], "new.md")
        self.use(old, "2026-03-07", 2)
        self.use(new, "2026-03-07", 3)
        self.merge()
        self.assertEqual(self.store.imported_ids(old_batch), set())
        self.assertEqual(self.store.imported_ids(new_batch), {new.id})
        self.assertEqual(self.store.undo_import(old_batch), 0)
        self.assertEqual(self.rows()[new.id].uses, 5)
        self.assertEqual(self.days(new.id), {"2026-03-07": 5})
        self.assertEqual(self.store.undo_import(new_batch), 1)
        self.assertNotIn(new.id, self.rows())
        self.assertEqual(self.days(new.id), {})

    def test_nonconflicting_rows_keep_identity_metadata_and_membership(self):
        """A shortcut with no destination conflict simply moves to the newer app.

        Preserve its ID, preference fields, total/history and import membership;
        unrelated applications and saved practice scope must stay consistent.
        """
        old = Shortcut("move", "old-app", (112,), "Unique action", "Custom category",
                       enabled=False, priority=8, favorite=True)
        newer = Shortcut("keep", "new-app", (113,), "Different action", priority=2)
        batch = self.store.import_shortcuts([old], "old.md")
        self.store.save(newer)
        other_app = Application("other-app", "Other", r"C:\Other\other.exe")
        self.store.upsert_apps([other_app])
        unrelated = replace(old, id="unrelated", app_id=other_app.id)
        self.store.save(unrelated)
        self.use(old, "2026-03-08", 3)
        settings = self.store.get_settings()
        settings["apps"] = ["old-app", "other-app"]
        self.store.save_settings(settings)
        self.merge()
        self.assertEqual(self.rows()[old.id], replace(old, app_id="new-app", uses=3))
        self.assertEqual(self.rows()[newer.id], newer)
        self.assertEqual(self.rows()[unrelated.id], unrelated)
        self.assertEqual(self.days(old.id), {"2026-03-08": 3})
        self.assertEqual(self.store.imported_ids(batch), {old.id})
        self.assertEqual(self.store.import_history()[0]["app_id"], "new-app")
        self.assertEqual(self.store.get_settings()["apps"], ["new-app", "other-app"])


if __name__ == "__main__":
    unittest.main()
