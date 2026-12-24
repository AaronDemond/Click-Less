# Backup and restore

Export saves selected applications' shortcuts into one Markdown file. Import recognizes the embedded backup payload and restores rows to their recorded applications. This is a catalog backup, not a copy of the entire database.

## Implementation map

| Responsibility | Source and symbols | State / effects |
| --- | --- | --- |
| Entry and file I/O | [ui.py](../../shortcutmaster/ui.py): `export_backup`, `import_markdown`, `import_backup` | Read Store, select file, show errors, refresh after restore. |
| App selection | [backup_dialog.py](../../shortcutmaster/backup_dialog.py): `BackupDialog` | Dialog-local check states; selected IDs returned on acceptance. |
| Format and validation | [backup.py](../../shortcutmaster/backup.py): `format_backup`, `parse_backup`, `_shortcut`, `_path` | Versioned comment payload and readable tables. |
| Atomic restore | [storage.py](../../shortcutmaster/storage.py): `import_backup` | One transaction across selected apps; separate undo batch per app. |

## Export contract

All apps with rows start selected, including System Wide. Filtering the app list only hides rows; it does not change check states or selected IDs. No selection disables confirmation.

Export reads all shortcuts including references. `format_backup` writes escaped human-readable tables and JSON inside the `ShortcutMaster backup v1` Markdown comment. Exact key encodings are preserved so ambiguous labels do not determine restore behavior. Comment-closing text is escaped in JSON. `QSaveFile` writes bytes and commits atomically; open/write/commit failure produces an Export failed message.

## What is preserved

The payload carries application ID/name/executable/aliases and each shortcut's keys, action, category, enabled/muted/favorite flags, priority, total uses and sequence override. Restore generates new shortcut IDs. An app's icon path is not exported separately; parsed non-System apps use the executable as icon path.

**Daily usage history is not included.** Neither `shortcut_usage` dates nor a distribution of the total across days is serialized. Restored totals therefore need not equal the graph's sum. Settings, custom colors, reminder geometry and prior import history are also outside the backup.

## Restore and validation

A recognized but malformed backup is rejected; it never falls back to importing visible tables into one arbitrary destination. The expected title/version marker, ending, record list and required fields are checked before confirmation.

Shortcut validation includes nonempty integer key lists, virtual-key ranges or valid character encodings, exact boolean types, integer priority 1–10, nonnegative bounded total uses, and a sequence override valid only for a long sequence. Reference classification is reapplied. Path validation rejects leading slash/backslash forms and paths without an .exe suffix; it is not a general proof that a path is absolute, installed, trusted or executable.

Store inserts missing application records and their aliases. Existing application records win for an already-present ID. Existing practice keys/actions are skipped, including built-in examples. Reference rows are not skipped for those collisions. All selected apps commit together, while each app with inserted rows gets its own import-history entry. Undo removes added shortcuts/categories according to [import rules](MARKDOWN_IMPORT.md); it does not remove newly created application records.

## Failure and cancellation

Cancel app selection or file selection before commit to leave data unchanged. Parse failure reports Cannot read Markdown. Store failure reports Import failed and rolls back the transaction. A duplicate-only selection reports skipped rows; it is not an overwrite operation.

Application paths in an export may expose local directory/user names. Use synthetic files for review and testing; see [trust boundaries](../security/BOUNDARIES.md).

## Evidence and repeatable check

No backup-specific test assertions were found in the current test files. Ordinary Markdown import tests do not establish backup round-trip correctness, cross-app rollback, path rejection, selection filtering or daily-history behavior.

For an approved future check, populate a disposable Store with multiple apps, references and nondefault fields; export a subset; restore into another disposable Store; compare preserved fields and duplicate skipping. Independently verify malformed payload rejection and that a graph has no restored daily points despite a nonzero total. This is a validation recipe, not a claim of execution or a commitment to write tests without approval.
