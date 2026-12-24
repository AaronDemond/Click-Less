"""Practice-shortcut uniqueness after version merges, related-app merges, and cleanup.

These checks use disposable databases and mocked version metadata. They do not
start discovery, keyboard monitoring, or the desktop UI. Reference rows are
allowed to repeat; practice rows in one application are not.
"""
import json
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import patch

from shortcutmaster.storage import REFERENCE_PREFIX, Application, Shortcut, Store


class MergeDuplicateCleanupTests(unittest.TestCase):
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

    def merge_versions(self):
        def identity(app):
            return ("editor-family", (True, (self.versions[app.id],), app.id))
        with patch("shortcutmaster.windows.product_version", side_effect=identity):
            return self.store.merge_discovered_apps([])

    def rows(self, app_id=None):
        shortcuts = self.store.shortcuts(include_references=True)
        if app_id is None:
            return shortcuts
        return [row for row in shortcuts if row.app_id == app_id]

    def insert_raw(self, shortcut_id, app_id, keys, action, uses=0, **fields):
        """Insert a stored encoding that normal save would rewrite or reject."""
        values = {
            "category": "Edit", "muted": 0, "enabled": 1, "priority": 5,
            "favorite": 0, "sequence_override": 0, **fields,
        }
        self.store.db.execute(
            """INSERT INTO shortcuts(id,app_id,keys,action,category,muted,enabled,uses,
               priority,favorite,sequence_override) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (shortcut_id, app_id, json.dumps(list(keys)), action, values["category"],
             values["muted"], values["enabled"], uses, values["priority"],
             values["favorite"], values["sequence_override"]))
        self.store.db.commit()

    def use(self, shortcut_id, day, count):
        for _ in range(count):
            self.store.increment(shortcut_id, date.fromisoformat(day))

    def test_equivalent_practice_chords_collapse_on_version_merge(self):
        """Screenshot spelling differences still count as one practice chord.

        The older row is stored with reversed modifier order so the merge cannot
        rely on identical JSON. Only the newer shortcut remains, and its times
        used include the discarded row.
        """
        self.insert_raw("old", "old-app", (75, 17), "Older open", uses=4)
        self.store.save(Shortcut("new", "new-app", (17, 75), "Newer open",
                                 favorite=True, priority=8))
        self.assertEqual(self.merge_versions(), {"old-app": "new-app"})
        remaining = self.rows("new-app")
        self.assertEqual([row.id for row in remaining], ["new"])
        kept = remaining[0]
        self.assertEqual((kept.action, kept.favorite, kept.priority, kept.uses),
                         ("Newer open", True, 8, 4))
        self.assertNotIn("old", {row.id for row in self.rows()})

    def test_same_action_with_different_keys_collapses_on_version_merge(self):
        """Copy on Ctrl+K and Copy on Ctrl+L cannot both survive a version merge.

        The newer application keeps its keys, action, and settings. Usage from
        the older Copy row is added to that surviving shortcut.
        """
        old = Shortcut("old", "old-app", (17, 75), "Copy", priority=9, favorite=True)
        new = Shortcut("new", "new-app", (17, 76), "Copy", priority=2, favorite=False)
        self.store.save_many([old, new])
        self.use(old.id, "2026-04-01", 3)
        self.use(new.id, "2026-04-02", 1)
        self.merge_versions()
        remaining = self.rows("new-app")
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0].id, "new")
        self.assertEqual(remaining[0].keys, (17, 76))
        self.assertEqual(remaining[0].action, "Copy")
        self.assertEqual(remaining[0].priority, 2)
        self.assertFalse(remaining[0].favorite)
        self.assertEqual(remaining[0].uses, 4)

    def test_reference_rows_are_exempt_from_duplicate_collapse(self):
        """Reference shortcuts may repeat each other and may sit beside practice rows.

        A practice chord that collides with another practice chord still collapses.
        The Reference copies stay because they are lookup entries, not practice
        bindings.
        """
        reference = (REFERENCE_PREFIX, *map(ord, "Ctrl+K"))
        self.store.save(Shortcut("old-ref", "old-app", reference, "Older reference").classified())
        self.store.save(Shortcut("old-practice", "old-app", (17, 75), "Older practice"))
        self.store.save(Shortcut("new-ref-a", "new-app", reference, "Newer reference A").classified())
        self.store.save(Shortcut("new-ref-b", "new-app", reference, "Newer reference B").classified())
        self.store.save(Shortcut("new-practice", "new-app", (17, 75), "Newer practice"))
        self.merge_versions()
        remaining = {row.id: row for row in self.rows("new-app")}
        self.assertEqual(set(remaining), {"old-ref", "new-ref-a", "new-ref-b", "new-practice"})
        self.assertTrue(all(remaining[sid].reference_only for sid in
                            ("old-ref", "new-ref-a", "new-ref-b")))
        self.assertFalse(remaining["new-practice"].reference_only)
        self.assertNotIn("old-practice", remaining)

    def test_related_launcher_merge_collapses_practice_conflicts(self):
        """A launcher/client pair with conflicting practice rows still merges.

        The older related-app path skipped the merge whenever any conflict
        existed. The surviving application must keep one practice row for the
        shared action and still receive the launcher alias.
        """
        self.store.upsert_apps([
            Application("client", "Studio", r"C:\Studio\studio.exe"),
            Application("launcher", "Studio", r"C:\Studio\studio_launcher.exe"),
        ])
        self.store.save(Shortcut("client-copy", "client", (17, 75), "Copy"))
        self.store.save(Shortcut("launcher-copy", "launcher", (17, 76), "Copy"))
        remapped = self.store.merge_discovered_apps([])
        self.assertEqual(len(remapped), 1)
        survivor = next(iter(remapped.values()))
        remaining = [row for row in self.rows(survivor) if not row.reference_only]
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0].action, "Copy")
        apps = {app.id: app for app in self.store.applications()}
        self.assertIn(survivor, apps)
        self.assertEqual(len([app for app in apps.values() if app.name == "Studio"]), 1)

    def test_already_merged_cleanup_keeps_newest_rowid(self):
        """A catalog that already contains practice duplicates is repaired in place.

        Cleanup keeps the highest rowid, transfers times used onto that row, and
        leaves the older row's import membership behind with the discarded
        shortcut. The surviving import batch stays on the same application.
        """
        self.store.upsert_apps([Application("solo", "Solo", r"C:\Solo\solo.exe")])
        older = Shortcut("older", "solo", (17, 75), "Find", category="Search")
        batch = self.store.import_shortcuts([older], "older.md")
        self.insert_raw("newer", "solo", (75, 17), "Find later", uses=5,
                        category="Newer", favorite=1, priority=9)
        self.use("older", "2026-04-03", 2)
        self.store.merge_discovered_apps([])
        remaining = self.rows("solo")
        self.assertEqual([row.id for row in remaining], ["newer"])
        self.assertEqual(remaining[0].action, "Find later")
        self.assertEqual(remaining[0].category, "Newer")
        self.assertTrue(remaining[0].favorite)
        self.assertEqual(remaining[0].priority, 9)
        self.assertEqual(remaining[0].uses, 7)
        history = self.store.import_history()
        self.assertEqual(history[0]["app_id"], "solo")
        self.assertEqual(history[0]["filename"], "older.md")
        self.assertEqual(self.store.imported_ids(batch), set())
        self.assertEqual(self.store.undo_import(batch), 0)
        self.assertEqual([row.id for row in self.rows("solo")], ["newer"])

    def test_distinct_practice_shortcuts_are_kept(self):
        """Sequences, extra modifiers, and separate apps are not treated as duplicates.

        abc is longer than ab, Ctrl+Shift+K is not Ctrl+K, and two applications
        may still bind the same chord after cleanup runs.
        """
        self.store.upsert_apps([
            Application("one", "One", r"C:\One\one.exe"),
            Application("two", "Two", r"C:\Two\two.exe"),
        ])
        self.store.save(Shortcut("ab", "one", (-1, *map(ord, "ab")), "Prefix"))
        self.store.save(Shortcut("abc", "one", (-1, *map(ord, "abc")), "Word"))
        self.store.save(Shortcut("ctrlk", "one", (17, 75), "Open"))
        self.store.save(Shortcut("ctrlshiftk", "one", (17, 16, 75), "Open other"))
        self.store.save(Shortcut("other-app", "two", (17, 75), "Open"))
        self.store.merge_discovered_apps([])
        self.assertEqual({row.id for row in self.rows("one")},
                         {"ab", "abc", "ctrlk", "ctrlshiftk"})
        self.assertEqual({row.id for row in self.rows("two")}, {"other-app"})

    def test_collapsing_merge_preserves_usage_transfer(self):
        """Usage still adds by lifetime total and by day when duplicates collapse.

        The newer shortcut keeps every non-usage field. Overlapping dates add
        together, and a date that existed only on the older row is kept.
        """
        old = Shortcut("old", "old-app", (17, 75), "Older search", "Older",
                       enabled=True, priority=10, favorite=True)
        new = Shortcut("new", "new-app", (17, 76), "Older search", "Newer",
                       enabled=False, priority=2, favorite=False)
        self.store.save_many([old, new])
        self.use(old.id, "2026-04-04", 3)
        self.use(old.id, "2026-04-05", 1)
        self.use(new.id, "2026-04-05", 2)
        self.merge_versions()
        kept = self.rows("new-app")[0]
        self.assertEqual(kept.id, "new")
        self.assertEqual(kept, replace(new, uses=6))
        days = dict(self.store.db.execute(
            "SELECT day,uses FROM shortcut_usage WHERE shortcut_id=?", (new.id,)))
        self.assertEqual(days, {"2026-04-04": 3, "2026-04-05": 3})
        self.assertEqual(dict(self.store.db.execute(
            "SELECT day,uses FROM shortcut_usage WHERE shortcut_id=?", (old.id,))), {})


if __name__ == "__main__":
    unittest.main()
