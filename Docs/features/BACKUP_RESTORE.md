# Backup and restore

Export saves selected applications' shortcuts into one Markdown file. Import recognizes the embedded backup payload and restores rows to their recorded applications. This is a catalog backup, not a copy of the entire database.

## Implementation map

| Responsibility | Source and symbols | State / effects |
| --- | --- | --- |
| Entry and file I/O | [ui.py](../../clickless/ui.py): `export_backup`, `import_markdown`, `import_backup` | Read Store, select file, show errors, refresh after restore. |
| App selection | [backup_dialog.py](../../clickless/backup_dialog.py): `BackupDialog` | Dialog-local check states; selected IDs returned on acceptance. |
| Format and validation | [backup.py](../../clickless/backup.py): `format_backup`, `parse_backup`, `_uses_legacy_h2_headings`, `_shortcut`, `_usage_history`, `_path` | Versioned comment payload and readable tables. |
| Daily usage read/write | [storage.py](../../clickless/storage.py): `stored_usage`, `import_backup`, `_import_batch` | Export reads stored dates; restore writes dates only for newly inserted IDs. |
| Atomic restore | [storage.py](../../clickless/storage.py): `import_backup` | One transaction across selected apps; separate undo batch per app. |

## Export contract

All apps with rows start selected, including System Wide. Filtering the app list only hides rows; it does not change check states or selected IDs. No selection disables confirmation.

Export reads all shortcuts including references, plus `Store.stored_usage()` for dated counts. `format_backup` writes two layers into one Markdown file:

1. Visible Markdown. The file starts with `# Click Less backup`. Each selected application with rows then gets an H1 heading (`# AppName`), one blank line, and a table. Application names are escaped with the same cell rules used in the tables. The visible tables show Shortcut, Action, Category, Enabled, Favorite, Priority and Times used. They do not list each usage day.
2. A hidden restore comment at the bottom. Current exports write `<!-- Click Less backup v2` followed by JSON and `-->`. Markdown preview usually hides that comment, so the file can look like headings and tables only. The JSON payload is the restore source and keeps exact key encodings, application IDs, executable paths and aliases so the visible labels do not determine restore behavior. Comment-closing text is escaped in JSON.

`QSaveFile` writes bytes and commits atomically; open/write/commit failure produces an Export failed message.

## What is preserved

The v2 payload carries application ID, name, executable and aliases, and each shortcut's catalog fields:

| Field | Restored meaning |
| --- | --- |
| `keys` | Exact stored encoding for chords, typed sequences and Reference text |
| `action`, `category` | Saved description and category name |
| `enabled` | Practice eligibility |
| `muted` | Legacy muted flag |
| `favorite` | Favorite flag used by session filters |
| `priority` | Practice weight, integer 1–10 |
| `sequence_override` | Opt-in to practice a long typed sequence |
| `uses` | Lifetime Times Used total |
| `usage_history` | Stored `{day, uses}` rows only; unused gap days are omitted |

Restore generates new shortcut IDs. An app's icon path is not exported separately; parsed non-System apps use the executable as icon path. Categories are recreated from restored shortcut category names for that application only. Empty unused category names are not exported as a separate list. A restored application therefore receives only names used by the restored rows. Catalog `app_order` is not part of the backup payload, so restore does not reproduce dragged group sequence.

Settings, Adaptive Selection settings, Needs Practice thresholds and window choice, cooldown history, custom colors, reminder geometry and prior import history remain outside the backup. Restore creates new import batches rather than copying original import membership. Restored Score V1 trials change mixed accuracy on the next selection, because Adaptive Selection reads the trials that exist after restore. The same restored trials can change the [Needs Practice](NEEDS_PRACTICE.md) list, which is recalculated from history and this computer’s saved thresholds.

Daily history is serialized from `shortcut_usage`, not inferred from the lifetime total. If a shortcut's total is higher than the sum of its dated rows, both values are kept and the undated remainder stays undated. Restore does not invent missing days. After a v2 restore, `usage_history` can chart the restored dates, filling only the usual zero-count gaps between stored days.

A v1 backup uses the same visible Markdown shape and a `<!-- Click Less backup v1` comment. That JSON has no `usage_history`. Those restores keep the lifetime total and leave the daily table empty, so the graph can still show a positive total with no dated points. New exports write v2 only. A v1 comment still restores totals only when the file otherwise passes current backup checks, including the H1 heading rule below.

## Restore and validation

A recognized but malformed backup is rejected; it never falls back to importing visible tables into one arbitrary destination. The expected title, a v1 or v2 marker, ending, record list and required fields are checked before confirmation. `_uses_legacy_h2_headings` also inspects the visible Markdown above the restore comment. If that section contains any H2 heading, `parse_backup` raises `This Click Less backup uses outdated ## application headings.` Historical exports that labeled applications with `## AppName` therefore fail even when the hidden JSON is otherwise intact. An older app that only knows v1 treats a v2 file as an incomplete or unsupported backup rather than ordinary Markdown.

Visible backup tables are not an ordinary Markdown import source. They include extra columns beyond Shortcut, Action and Category, and restore reads the hidden comment instead. See [Markdown import](MARKDOWN_IMPORT.md) for ordinary table files.

Shortcut validation includes nonempty integer key lists, virtual-key ranges or valid character encodings, exact boolean types, integer priority 1–10, nonnegative bounded total uses, and a sequence override valid only for a long sequence. Reference classification is reapplied. Path validation rejects leading slash/backslash forms and paths without an .exe suffix; it is not a general proof that a path is absolute, installed, trusted or executable.

For v2, `_usage_history` also requires a list of day objects. Each day must be a canonical `YYYY-MM-DD` date, appear once, and carry an integer count from 1 through `2**63-1`. The daily sum must not exceed the shortcut total. A total may still exceed the daily sum.

Store inserts missing application records and their aliases. Existing application records win for an already-present ID. Existing practice keys/actions are skipped, including built-in examples. A skipped duplicate keeps its current total and daily history; backup dates are not merged onto that existing row. Reference rows are not skipped for those collisions, so a backup may restore another copy of an existing Reference shortcut. Reference rows still do not record Times Used from ordinary input after restore. Newly inserted shortcuts receive their validated daily rows in the same transaction. All selected apps commit together, while each app with inserted rows gets its own import-history entry. Undo removes added shortcuts and their cascaded daily history, plus unused created categories according to [import rules](MARKDOWN_IMPORT.md); it does not remove newly created application records.

## Failure and cancellation

Cancel app selection or file selection before commit to leave data unchanged. Parse failure reports Cannot read Markdown. Store failure reports Import failed and rolls back the transaction, including any daily rows written for that attempt. A duplicate-only selection reports skipped rows; it is not an overwrite operation.

Application paths in an export may expose local directory/user names. Daily dates reveal when shortcuts were used. Use synthetic files for review and testing; see [trust boundaries](../security/BOUNDARIES.md).

## Evidence and repeatable check

[BackupUsageTests](../../tests/test_backup_usage.py) asserts v2 round-trip of totals and stored days, separate histories across two apps, v1 totals-only restore from a rewritten current export, rejection of malformed daily history, duplicate skip that leaves existing dates unchanged, preservation of an undated remainder, and undo removal of restored daily rows. Those tests do not by themselves establish every catalog field, cross-app rollback, path rejection or app-selection filtering. [BackupExportHeadingTests](../../tests/test_backup_export_headings.py) asserts H1 application headings, export-then-import of shortcut fields, separate restore targets for two apps, escaped application names, and rejection of a backup rewritten to `## Editor`. Ordinary Markdown import tests still do not establish backup behavior.

A disposable check can save nondefault priority, favorite, enabled, category and sequence-override values, record uses on explicit dates, export the app, restore into another Store, and compare those fields plus `stored_usage`. Independently confirm that a current-format v1 file restores the total with no daily rows, that a skipped duplicate keeps the destination's own history, and that rewriting an export to `## AppName` is rejected. This documentation pass did not execute that manual check.
