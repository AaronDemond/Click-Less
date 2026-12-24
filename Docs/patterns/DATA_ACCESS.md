# Data access

**Canonical implementation:** [Store](../../shortcutmaster/storage.py), called by [MainWindow](../../shortcutmaster/ui.py). The default database is `%LOCALAPPDATA%\ShortcutMaster\shortcuts.sqlite3`; `SHORTCUTMASTER_DATA_DIR` or the launcher's `--data-dir` changes its directory. Tests pass explicit disposable paths or `:memory:`.

## Reads and writes

| Operation | Entry point | Observed guarantee |
| --- | --- | --- |
| Read catalog | `applications`, `shortcuts`, `categories` | New immutable values; references excluded from shortcuts unless requested. |
| Save row(s) | `save`, `save_many` | Classification, validation and duplicate checks within `_shortcut_transaction`. |
| Import | `import_shortcuts`, `import_backup` | Conflicts skipped, accepted IDs recorded; non-duplicate failures roll back transaction. |
| Delete / bulk enable | `delete_many`, `set_enabled` | Transactional batches; reference category protected from bulk enable. |
| Usage | `increment`, `usage_history` | Total/day increment together; reads fill date gaps. |
| Preferences | `save_settings`, `save_color_scheme`, geometry/color helpers | JSON or scalar metadata; separate calls do not form a global UI transaction. |

SQLite enables foreign keys and WAL. `_shortcut_transaction` uses BEGIN IMMEDIATE when not already in a transaction so duplicate checks and writes are kept together across connections. `DuplicateShortcut` is a specialized integrity error; imports catch it to skip conflicts, while unexpected errors abort the enclosing transaction.

Existing-row updates preserve uses instead of replacing them from the passed Shortcut. Foreign-key cascades remove import membership and daily history when shortcuts are deleted. Category cleanup for undo is explicit, not a cascade.

## Migration and compatibility

Store initialization creates missing tables/columns and uses metadata markers for one-time usage resets and initial example seeding. Priority, favorite and sequence override have defaults. It normalizes old muted flags and reference classification while preserving IDs and import membership.

Deleting all examples is persistent because initialization metadata prevents reseeding. Legacy duplicate actions remain editable when their conflicting field is unchanged. Read the actual migration before changing schema defaults: a dataclass default alone does not upgrade existing rows.

The handoff's legacy-table wording and migration behavior differ; [KNOWN_ISSUES](../KNOWN_ISSUES.md) records the distinction. There is no centralized numbered migration framework or automatic repair utility established here.

## Failure and recovery

Transactions provide rollback for their own writes. UI recovery differs by caller: editor save shows an inline error, import/backup shows a warning, and priority/favorite restores controls. Other writes do not all have equivalent local exception handling. Do not claim that every disk-full/read-only failure is handled gracefully.

Settings JSON errors are partly tolerated, but `get_settings` is not a full schema/type validator. Geometry and theme helpers perform their own normalization. Validation at one input boundary must not be assumed to cover all metadata.

Prefer Store methods to direct SQL in UI features. Existing tests use SQL deliberately to construct migration fixtures; that is not the production write pattern.

## Verification

[StoreTests](../../tests/test_core.py) checks defaults, migrations, priority validation, duplicate rules and persistent deletion. [ImportTests.test_atomic_save](../../tests/test_import.py) exercises rollback. [UsageGraphTests.test_same_day_uses_accumulate_and_survive_restart](../../tests/test_usage_graph.py) verifies total/day migration and reopening.

Use disposable data and approved focused checks. No live database is necessary to inspect or document schema. See [trust boundaries](../security/BOUNDARIES.md) and [state ownership](../architecture/STATE_MANAGEMENT.md).
