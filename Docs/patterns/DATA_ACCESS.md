# Data access

**Canonical implementation:** [Store](../../clickless/storage.py), called by [MainWindow](../../clickless/ui.py). The default database is `%LOCALAPPDATA%\Clickless\shortcuts.sqlite3`; `CLICKLESS_DATA_DIR` or the launcher's `--data-dir` changes its directory. Tests pass explicit disposable paths or `:memory:`.

## Reads and writes

| Operation | Entry point | Observed guarantee |
| --- | --- | --- |
| Read catalog | `applications`, `shortcuts`, `categories` | New immutable values; references excluded from shortcuts unless requested. |
| Save row(s) | `save`, `save_many` | Classification, validation and duplicate checks within `_shortcut_transaction`. |
| Import | `upsert_apps`, `import_shortcuts`, `import_backup` | Markdown import may create heading-named apps, then `import_shortcuts` groups by `app_id` with one undo batch per app in one transaction; conflicts skipped, accepted IDs recorded; backup restore also writes validated daily rows for inserted IDs; non-duplicate failures roll back transaction. |
| Fix linked app | `change_application` | Renames the app, optionally stores a browsed executable, and moves shortcuts onto an existing owner of that path. The submitted name is kept and `user_named` is set. Failures raise `AppChangeError` and leave the previous catalog unchanged. |
| Delete / bulk enable | `delete_many`, `set_enabled` | Transactional batches; `delete_many` also drops a category name for that app when no remaining shortcut uses it; reference category protected from bulk enable. |
| Usage | `increment`, `stored_usage`, `usage_history` | Total/day increment together; `stored_usage` returns saved dates without gap filling; graph reads fill date gaps. |
| Preferences | `save_settings`, `save_color_scheme`, `save_large_mode`, `save_app_order`, geometry/color helpers | JSON or scalar metadata; separate calls do not form a global UI transaction. |
| Adaptive Selection accuracy and cooldown | `mixed_trial_stats`, `cooldown_history`, `save_cooldown_history` | Mixed stats read stored `practice_trials`. Cooldown IDs live in metadata `selection_cooldown`. |
| Needs Practice counts | `practice_score_stats` | Returns lifetime and selected-window `(successes, attempts)` for each requested ID. A successful read with no trials is `(0, 0)`. `mixed_trial_stats` uses the same batched read and keeps its older return shape. |

SQLite enables foreign keys and WAL. `_shortcut_transaction` uses BEGIN IMMEDIATE when not already in a transaction so duplicate checks and writes are kept together across connections. `DuplicateShortcut` is a specialized integrity error; imports catch it to skip practice conflicts, while unexpected errors abort the enclosing transaction.

## Shortcut and metadata storage

This is the owning page for how shortcuts and metadata are stored. Merge behavior is documented in [application merge and cleanup](../features/APPLICATIONS.md#merge-and-duplicate-cleanup).

| Table | What it stores | Notes |
| --- | --- | --- |
| `applications` | App ID, name, executable, icon path, `user_named` | System Wide uses ID `system`. `user_named` keeps a label saved from **Fix linked app** when later discovery upserts the same ID. |
| `app_aliases` | Extra executables for one app | Used for runtime matching and related launcher merges. |
| `shortcuts` | One saved shortcut | See the field list below. |
| `shortcut_usage` | Daily Times Used by shortcut ID and local date | Cascades when the shortcut is deleted. |
| `categories` | Per-app category names | Names compare case-insensitively. A new application has none until a shortcut is saved or `add_category` inserts a name. `categories(app_id)` omits Reference. There is no shared default list. |
| `imports` | Import batch ID, app, filename, timestamp, created categories | Survives after member shortcuts are deleted. |
| `imported_rows` | Shortcut ID to import batch | Cascades when the shortcut is deleted. |
| `practice_trials` | Score V1 hidden Passive and Train hard-mode trials | Adaptive Selection and Needs Practice read these rows. Cascade on shortcut delete. |
| `metadata` | Named JSON or marker values | Practice settings, Adaptive Selection cooldown history, colors, geometry, catalog `app_order`, initialization and one-time migrations. |

Each `shortcuts` row stores `id`, `app_id`, `keys`, `action`, `category`, `muted`, `enabled`, `uses`, `priority`, `favorite` and `sequence_override`. `keys` is a JSON list of integers. Practice chords are stored as canonical sorted virtual keys. Typed sequences begin with `-1`. Explicit Reference text begins with `-3`. `_write_shortcut` keeps an existing row's `uses`; usage changes go through `increment` or merge transfer.

Practice uniqueness is enforced in Python by `_practice_conflict`, not by a SQLite unique constraint. Store initialization rebuilds an older `shortcuts` table when it still has `UNIQUE(app_id, keys)`, so identical Reference encodings can coexist. Reference rows skip `_practice_conflict` and are omitted from ordinary usage matching, so they do not record Times Used. `shortcuts_by_action` remains an index only.

`metadata` is a key/value table. Store reads JSON blobs such as `practice_settings`, color preferences and `app_order`, and uses insert-once markers such as `initialized`, `organic_usage_v1` and `shortcut_usage_v1`. `app_order` is a list of application ID strings. `app_order()` ignores a missing, non-list or invalid JSON value. Version merge remaps IDs in that list and drops duplicates. Backup does not export it. `practice_settings` may also hold Adaptive Selection keys after Settings save, and Needs Practice keys after a Settings save or Lifetime/Recent change. `get_settings` still fills only the older chance, interval, apps, seconds and visibility defaults. `needs_practice_settings` fills missing or invalid Needs Practice keys at read time without rewriting the stored JSON. `selection_cooldown` is a JSON list of recently displayed shortcut IDs. Merge remaps those IDs onto surviving shortcuts. Backup does not export cooldown history or Needs Practice preferences.

Existing-row updates preserve uses instead of replacing them from the passed Shortcut. Backup restore inserts the payload total on a new row, then writes that shortcut's validated `shortcut_usage` dates when the v2 history is present. Skipped duplicates keep their existing totals and dates. Foreign-key cascades remove import membership and daily history when shortcuts are deleted. Category names are not cascaded from `shortcuts`. `delete_many` drops a name when a deleted shortcut used it and no remaining shortcut in that app still uses it. `undo_import` drops unused names recorded on that batch. `add_category` can leave a name that no shortcut uses; deleting unrelated rows does not remove it.

`_write_shortcut` still stores a blank category as `General`. The editor rejects a blank practice category before `Store.save`, so that substitution is not the Add Shortcut path. Direct Store writes and import rows that classify to an empty name can still create General.

## Migration and compatibility

Store initialization creates missing tables/columns and uses metadata markers for one-time usage resets and initial example seeding. Priority, favorite and sequence override have defaults. It normalizes old muted flags and reference classification while preserving IDs and import membership. It also drops the legacy shortcut key uniqueness constraint when that constraint is still present.

Deleting all examples is persistent because initialization metadata prevents reseeding. Legacy duplicate actions remain editable when their conflicting field is unchanged. Read the actual migration before changing schema defaults: a dataclass default alone does not upgrade existing rows.

Daily-usage migration can still clear leftover legacy aggregate tables; [KNOWN_ISSUES](../KNOWN_ISSUES.md) records that cleanup. There is no centralized numbered migration framework or automatic repair utility established here.

## Failure and recovery

Transactions provide rollback for their own writes. `set_enabled` updates the batch inside one transaction and skips the Reference category. UI recovery differs by caller: editor save shows an inline error, import/backup shows a warning, and practice enable/disable, priority, and favorite restore controls. Other writes do not all have equivalent local exception handling. Do not claim that every disk-full/read-only failure is handled gracefully. See [error handling](ERROR_HANDLING.md).

Settings JSON errors are partly tolerated, but `get_settings` is not a full schema/type validator. Geometry and theme helpers perform their own normalization. Validation at one input boundary must not be assumed to cover all metadata.

Prefer Store methods to direct SQL in UI features. Existing tests use SQL deliberately to construct migration fixtures; that is not the production write pattern.

## Verification

[StoreTests](../../tests/test_core.py) checks defaults, migrations, priority validation, duplicate rules and persistent deletion. [AdaptiveSelectionTests](../../tests/test_adaptive_selection.py) checks mixed-trial stats, recent start-time order, cooldown persistence and merge remap. [AppCategoryStoreTests](../../tests/test_app_categories.py) checks empty new-app lists, first-save and first-import names, and that Reference is stored but not offered. [ImportTests.test_atomic_save](../../tests/test_import.py) exercises rollback. [UsageGraphTests.test_same_day_uses_accumulate_and_survive_restart](../../tests/test_usage_graph.py) verifies total/day migration and reopening. [BackupUsageTests](../../tests/test_backup_usage.py) verifies v2 daily-history restore, v1 totals-only restore, duplicate skip and undo cascade.

Use disposable data and approved focused checks. No live database is necessary to inspect or document schema. See [trust boundaries](../security/BOUNDARIES.md) and [state ownership](../architecture/STATE_MANAGEMENT.md).
