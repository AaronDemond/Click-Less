"""Export headings and backup import after the H1 application-heading change.

These tests use disposable Stores. They never open the live Click Less catalog.
"""
import tempfile
import unittest
import uuid
from pathlib import Path

from clickless.backup import format_backup, parse_backup
from clickless.storage import Application, Shortcut, Store


EDITOR = Application("editor", "Editor", r"C:\Editor\editor.exe")
NOTES = Application("notes", "Notes", r"C:\Notes\notes.exe")
MARKED = Application("marked", "Notes|Draft*", r"C:\Marked\marked.exe")


class BackupExportHeadingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.store = Store(self.root / "source.sqlite3")
        self.addCleanup(self.store.close)

    def add_shortcut(self, app, keys, action, **fields):
        """Save one catalog row on a disposable application record."""
        self.store.upsert_apps([app])
        shortcut = Shortcut(uuid.uuid4().hex, app.id, keys, action, **fields)
        self.store.save(shortcut)
        return next(row for row in self.store.shortcuts(include_references=True)
                    if row.app_id == app.id and row.action == action)

    def export_apps(self, apps):
        """Write the same Markdown snapshot the Export action would save."""
        selected = {app.id for app in apps}
        shortcuts = [row for row in self.store.shortcuts(include_references=True)
                     if row.app_id in selected]
        return format_backup(apps, shortcuts, self.store.stored_usage())

    def visible_lines(self, document):
        """Return the readable backup lines that sit above the restore comment."""
        return document.split("<!-- Click Less backup", 1)[0].splitlines()

    def restore(self, document, name):
        """Parse a backup and commit every recognized application group."""
        groups = parse_backup(document)
        self.assertIsNotNone(groups)
        destination = Store(self.root / name)
        self.addCleanup(destination.close)
        added = destination.import_backup(list(groups.values()), "backup.md")
        return destination, added

    def app_shortcuts(self, store, app_id):
        return [row for row in store.shortcuts(include_references=True) if row.app_id == app_id]

    def test_single_app_export_uses_h1_heading(self):
        """Exporting one application must label its table with an H1 heading.

        Import now binds a shortcut table to the application named by a level-1
        heading. A backup that still wrote ``## Editor`` would show the old
        format and would no longer match the importer's heading rule. This
        test exports a single Editor shortcut and checks that the visible
        document contains ``# Editor``, one blank line, and the table header,
        with no leftover ``## Editor`` line.
        """
        self.add_shortcut(EDITOR, (17, 83), "Save", category="Files")
        document = self.export_apps([EDITOR])
        lines = self.visible_lines(document)

        self.assertIn("# Editor", lines)
        heading_at = lines.index("# Editor")
        self.assertEqual(lines[heading_at + 1], "")
        self.assertTrue(lines[heading_at + 2].startswith("| Shortcut | Action | Category |"))
        self.assertNotIn("## Editor", lines)
        self.assertFalse(any(line.startswith("## ") for line in lines))

    def test_export_then_import_restores_shortcut_fields(self):
        """A current export must import back into a second empty catalog.

        The user-facing round trip is Export, then Import of that same file.
        After restore, the destination should contain the Editor shortcut with
        the saved keys, category, enabled flag, favorite flag, priority, and
        Times Used total. The assertion stays on the exported Editor row.
        """
        saved = self.add_shortcut(
            EDITOR, (17, 83), "Save", category="Files",
            enabled=False, favorite=True, priority=8)
        self.store.increment(saved.id)
        saved = next(row for row in self.store.shortcuts() if row.id == saved.id)
        document = self.export_apps([EDITOR])

        destination, added = self.restore(document, "round-trip.sqlite3")
        restored = self.app_shortcuts(destination, EDITOR.id)

        self.assertEqual(added, 1)
        self.assertEqual(len(restored), 1)
        row = restored[0]
        self.assertEqual(row.keys, saved.keys)
        self.assertEqual(row.action, "Save")
        self.assertEqual(row.category, "Files")
        self.assertFalse(row.enabled)
        self.assertTrue(row.favorite)
        self.assertEqual(row.priority, 8)
        self.assertEqual(row.uses, saved.uses)

    def test_multi_app_export_keeps_separate_h1_sections(self):
        """Each exported application must keep its own H1 heading and restore target.

        A mixed catalog is the usual Export case: Editor and Notes both have
        rows, so the file should contain ``# Editor`` and ``# Notes`` as
        separate sections. Importing that file into another Store should put
        Save only in Editor and Find only in Notes, rather than merging the
        tables or dropping one application.
        """
        self.add_shortcut(EDITOR, (17, 83), "Save", category="Files")
        self.add_shortcut(NOTES, (17, 70), "Find", category="Editing")
        document = self.export_apps([EDITOR, NOTES])
        lines = self.visible_lines(document)

        self.assertIn("# Editor", lines)
        self.assertIn("# Notes", lines)
        self.assertLess(lines.index("# Editor"), lines.index("# Notes"))
        self.assertFalse(any(line.startswith("## ") for line in lines))

        destination, added = self.restore(document, "two-apps.sqlite3")
        editor_rows = self.app_shortcuts(destination, EDITOR.id)
        notes_rows = self.app_shortcuts(destination, NOTES.id)

        self.assertEqual(added, 2)
        self.assertEqual([row.action for row in editor_rows], ["Save"])
        self.assertEqual([row.action for row in notes_rows], ["Find"])
        self.assertEqual({app.id for app in destination.applications()
                          if app.id in {EDITOR.id, NOTES.id}},
                         {EDITOR.id, NOTES.id})

    def test_escaped_application_name_survives_h1_export(self):
        """Markdown characters in an app name must be escaped in the H1 heading.

        Export writes application names through the same cell escaping used by
        table values, so ``Notes|Draft*`` becomes ``# Notes&#124;Draft&#42;``.
        The restore payload still carries the original name. This test checks
        both the escaped visible heading and that import recreates the
        application under the unescaped catalog name.
        """
        self.add_shortcut(MARKED, (17, 83), "Save", category="Files")
        document = self.export_apps([MARKED])
        lines = self.visible_lines(document)

        self.assertIn("# Notes&#124;Draft&#42;", lines)
        self.assertNotIn("# Notes|Draft*", lines)
        self.assertNotIn("## Notes", "".join(lines))

        destination, added = self.restore(document, "escaped-name.sqlite3")
        restored_app = next(app for app in destination.applications() if app.id == MARKED.id)
        restored = self.app_shortcuts(destination, MARKED.id)

        self.assertEqual(added, 1)
        self.assertEqual(restored_app.name, "Notes|Draft*")
        self.assertEqual([row.action for row in restored], ["Save"])

    def test_legacy_h2_backup_is_rejected(self):
        """An older backup that still uses ## application headings must fail.

        Earlier exports wrote ``## Editor`` above each table. Those files can
        still contain a valid Click Less title and restore payload, so a
        payload-only check would accept them. Import must instead raise before
        any rows are restored. This test rewrites a current export back to the
        old H2 heading and asserts that parse_backup raises ValueError.
        """
        self.add_shortcut(EDITOR, (17, 83), "Save", category="Files")
        current = self.export_apps([EDITOR])
        legacy = current.replace("# Editor\n", "## Editor\n", 1)

        self.assertIn("## Editor", legacy.splitlines())
        self.assertIn("<!-- Click Less backup v2", legacy)
        with self.assertRaises(ValueError) as raised:
            parse_backup(legacy)
        self.assertIn("##", str(raised.exception))

        destination = Store(self.root / "legacy-h2.sqlite3")
        self.addCleanup(destination.close)
        self.assertEqual(self.app_shortcuts(destination, EDITOR.id), [])
