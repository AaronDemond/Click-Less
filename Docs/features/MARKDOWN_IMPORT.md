# Markdown import and undo

Import adds rows from user-selected Markdown tables to a chosen application. Undo removes the remaining rows belonging to a recorded import, including their later edits. Backup detection shares the Import entry point but follows the separate [backup restore](BACKUP_RESTORE.md) path, which restores catalog metadata and, for v2 files, stored daily usage dates. Ordinary Markdown table import still starts accepted practice rows at zero uses.

## Implementation map

| Responsibility | Source and symbols |
| --- | --- |
| File selection, destination and preview dialog | [ui.py](../../shortcutmaster/ui.py): `import_markdown` |
| Table parsing and key interpretation | [markdown_import.py](../../shortcutmaster/markdown_import.py): `read_rows`, `parse_keys`, `preview` |
| Commit and history | [storage.py](../../shortcutmaster/storage.py): `import_shortcuts`, `_import_batch`, `import_history`, `imported_ids` |
| Undo confirmation and cleanup | `MainWindow.undo_import`, `Store.undo_import` |

## Parsing and preview

The file is read as UTF-8 with optional BOM. Every table with exactly one each of Shortcut, Action and Category headers is recognized, regardless of header order or case. Extra columns and surrounding prose are ignored. The parser extracts text and inline-code content; it does not render HTML or follow links.

Named keys and aliases map to virtual keys. A single printable character is case-sensitive character input. Multiple adjacent printable characters become a sequence. Combinations require distinct modifiers separated by plus signs and a final recognized key. Unsupported expressions, missing fields, reserved categories and long sequences can become Reference entries rather than being discarded as ordinary validation failures.

Preview compares each accepted practice candidate with existing practice rows in the destination app and with earlier accepted practice rows. Reference candidates skip that duplicate check and do not reserve keys or actions. An identical Reference expression or action can therefore be imported even when the destination already has that Reference row or a practice row with the same recognizable keys. Skipped practice duplicates do not reserve additional keys/actions. Category names are matched case-insensitively against known names. Changing destination recomputes the preview from Store.

## Commit, history and undo

| Given | When | Then |
| --- | --- | --- |
| Preview has accepted rows | Confirm Import | Store rechecks conflicts in a transaction and records only newly inserted IDs. |
| Conflicts arise after preview | Commit | Conflicting rows are skipped; accepted rows still form the batch. |
| All rows conflict | Commit | No new batch is created. |
| Non-duplicate database/validation failure | Commit | Transaction rolls back; UI reports no shortcuts imported. |
| User cancels file/preview dialog | Cancel | No batch is written. |
| Imported rows were edited or used | Undo their batch | Remaining member IDs are deleted with their current contents and usage. |
| Imported rows already deleted | Undo | Only remaining members count toward removed rows. |
| Created category is still in use | Undo | Keep it; if appropriate, transfer cleanup responsibility to another import. |

Ordinary accepted practice rows begin enabled, unmuted, priority 5 and zero uses. Reference classification overrides practice eligibility. Imported Reference rows also start at zero uses and do not record Times Used afterward. History includes filename, timestamp, app and new categories; it survives restart. Ordinary Markdown import skips practice duplicates instead of overwriting them; Reference rows are not treated as those duplicates.

## Invariants and evidence

Store revalidation is authoritative; never treat the preview as permission to bypass `_write_shortcut`. Undo membership is based on IDs, not current text or keys.

[ImportTests](../../tests/test_import.py) asserts table detection, key aliases, commit-time conflicts and atomic save behavior. Current preview and `_write_shortcut` exempt Reference rows from practice duplicate checks. [ImportTests.test_finder_only_rows_reserve_recognizable_keys](../../tests/test_import.py) still expects the earlier rule that a saved Reference row reserves recognizable practice keys. [BulkTests.test_undo_after_restart](../../tests/test_bulk.py) checks persistence of undo. [UiTests.test_import_and_undo_preserve_other_groups](../../tests/test_ui.py) covers unaffected table groups.

A repeatable isolated check is to import a synthetic table containing an accepted row, a duplicate and a reference; edit the accepted row; reopen the store; undo the batch; confirm unrelated rows and shared categories survive. Follow [testing conventions](../testing/CONVENTIONS.md); no execution is implied by these descriptions.
