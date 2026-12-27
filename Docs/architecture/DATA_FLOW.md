# Data flow

## Save a shortcut

| Step | Sender → receiver | Payload and validation | Result |
| --- | --- | --- | --- |
| 1 | Editor → `MainWindow.save` | Selected app, mode-specific keys, action, category and sequence override | Capture stops. A practice row with a blank category returns `Choose or enter a category for this application.` and does not call Store. Otherwise an immutable Shortcut is created or replaced. |
| 2 | UI → `Shortcut.classified` | Long sequences and reference encodings | Reference entries receive the reserved category and disabled practice state. |
| 3 | UI → `Store.save` → `save_many` | Shortcut value | A transaction encloses duplicate checks and writes. |
| 4 | Store → `_write_shortcut` | Nonempty keys/action, valid priority; practice rows also check app-scoped canonical keys and exact trimmed action | Persist row and insert the category name for that `app_id` only; existing usage totals are not overwritten on edit. Reference rows skip those duplicate checks. |
| 5 | UI → `reload` | Read authoritative rows, including references | Replace snapshot, reconfigure observer matching and refresh/rebind the table. |

Deleting shortcuts calls `Store.delete_many`, which removes a category name for that application when no remaining shortcut uses it. `after_removal` reloads the table and, if the editor is open, rebuilds the category list for the selected app.

Sources: [ui.py](../../clickless/ui.py), [storage.py](../../clickless/storage.py).

Validation or SQLite errors leave the editor open with a message. Cancel rejects the editor without saving its shortcut draft. Separately confirmed category/application additions have their own persistence calls; editor cancellation is not a transaction around all surrounding actions.

Evidence: [UiTests.test_duplicate_validation_preserves_data](../../tests/test_ui.py), `test_cancel_discards_edits`, [StoreTests.test_exact_action_conflicts_on_add_edit_and_move](../../tests/test_core.py), and [AppCategoryEditorTests.test_blank_category_does_not_invent_general](../../tests/test_app_categories.py).

## Enable or disable practice

| Step | Sender → receiver | Payload and validation | Result |
| --- | --- | --- | --- |
| 1 | Row checkbox, context menu, bulk binding or footer action → `update_enabled` | Resolve the [command scope](../features/CATALOG.md#navigation-and-selection). Select all passes `unchecked_ids` with `True`. Clear selection passes `checked_ids` with `False`. | Discard reference-only IDs and return if none remain. |
| 2 | UI → `Store.set_enabled` | Remaining IDs and the enabled flag | One transaction sets `enabled` on rows whose category is not Reference. |
| 3 | Failure: `ValueError` or `sqlite3.Error` | The checkbox may already show the new value | Status is `Could not save practice:` plus the exception. Mounted boxes are set back to the snapshot value with signals blocked. The snapshot, observer, and any showing reminder stay as they were. |
| 4 | Success | Store read of every shortcut, including references | Set mounted boxes to the saved value, replace `self.shortcuts`, call `observer.configure`, and dismiss a reminder whose pending shortcut was disabled. Status reports how many shortcuts changed. |

Sources: `MainWindow.update_enabled` in [ui.py](../../clickless/ui.py) and `Store.set_enabled` in [storage.py](../../clickless/storage.py). Recovery text and retained state are specified in [error handling](../patterns/ERROR_HANDLING.md). Evidence: the `test_practice_persistence_*` methods in [UiTests](../../tests/test_ui.py).

## Reorder catalog groups

| Step | Sender → receiver | Payload and validation | Result |
| --- | --- | --- | --- |
| 1 | Sidebar or group header → `_group_header_event` | Resolve the pressed app ID and wait for Qt's drag threshold. | Install the application event filter, switch cursor and snapshot the source viewport into `GroupDragOverlay`. |
| 2 | Mouse move → `_move_group_drag` | Global position | Edge auto-scroll. Other groups animate around a gap. Overlay follows the pointer. |
| 3 | Escape → `_cancel_group_drag` | Key press, not auto-repeat | Drop visuals, restore cursor, no Store write. |
| 4 | Left-button release in a new slot → `_finish_group_drag` | Drop index among visible groups | Queue `_commit_group_order` on the next timer turn so the header is not reparented during the release. |
| 5 | UI → `Store.save_app_order` then `place_groups` | Application IDs | On success refresh the sidebar and restore its scroll position. On SQLite failure clear drag visuals and [show a warning](../patterns/ERROR_HANDLING.md) before changing the displayed order. |

Column-header clicks stay in the UI: `sort_by_header` → `apply_column_sort`. They do not call Store. Details are on [catalog table order](../features/CATALOG.md#table-order). While Success Rate is visible, the same path sorts by exact selected-window rate. See [Needs Practice](../features/NEEDS_PRACTICE.md#table-order).

## Catalog → Needs Practice list

1. `apply_filter` reads normalized Needs Practice settings and `Store.practice_score_stats` for the current shortcut IDs.
2. `classify_shortcut` marks each nonreference row insufficient, unavailable, below target, or meeting the target.
3. Each strip’s **Needs Practice (count)** uses the qualifying IDs in that scope, before search. Visible rows also require the current search matches.
4. A committed trial, Settings save, window change, reload, restore, or undo schedules another read on the next UI turn. The list is not stored.

Sources: [needs_practice.py](../../clickless/needs_practice.py), [storage.py](../../clickless/storage.py), [ui.py](../../clickless/ui.py). See [Needs Practice](../features/NEEDS_PRACTICE.md).

## Import and undo

`MainWindow.import_markdown` reads UTF-8 text with optional BOM, attempts backup detection, and otherwise parses Markdown tables. `read_rows` binds a table to a `# appname` heading only when that heading is followed by exactly one blank line and then a three-column Shortcut/Action/Category table. `resolve_destination` sends that table to the matching application, or creates an application named by the heading; tables without that heading layout are skipped. There is no destination picker. Preview lists each row's resolved application and compares it with Store rows for that app only.

Acceptance upserts any heading-created apps that have ready rows, then passes candidates to `Store.import_shortcuts`. Store groups by `app_id`, rechecks conflicts under one transaction, records only accepted IDs in `imported_rows`, and records created categories in `imports` with one undo batch per application. Preview counts are not a guarantee of commit counts. UI reloads from Store after success.

Undo selects a persisted batch, confirms removal, then deletes remaining member shortcuts and cleans up unused categories. Edits do not sever membership; undo removes edited imported rows too. Shared category cleanup can be transferred to a later import. See [Markdown import](../features/MARKDOWN_IMPORT.md) and [backup restore](../features/BACKUP_RESTORE.md).

## Backup export and restore

`MainWindow.export_backup` reads shortcuts, including references, and `Store.stored_usage`. `format_backup` writes visible H1 application tables plus a hidden v2 JSON comment that carries each shortcut's catalog metadata, lifetime total and stored daily rows.

`MainWindow.import_markdown` detects that comment before ordinary table parsing. `parse_backup` accepts v1 or v2, rejects visible `##` application headings, validates fields, and for v2 also validates `usage_history`. After app selection, `Store.import_backup` inserts missing apps and non-duplicate shortcuts in one transaction, then writes daily rows only for newly inserted IDs. Skipped practice duplicates keep their existing totals and dates. Undo deletes restored shortcuts and cascades their daily history. Details are on [backup restore](../features/BACKUP_RESTORE.md).

## Passive or Train prompt → next shortcut

1. Passive `Trainer.tick` or Train `training_tick` builds the current eligible candidate set with the existing scope rules.
2. Trainer reads mixed Score V1 stats for those IDs and the saved cooldown history.
3. [Adaptive Selection](../features/ADAPTIVE_SELECTION.md) applies cooldown, optional Train Skip, then the selected mode draw.
4. The chosen shortcut ID is appended to cooldown history. MainWindow persists that list after the prompt is shown.
5. Eligibility, timing, matching and Score V1 recording stay on their existing paths. Selection reads stored trials; it does not write them.

Sources: [trainer.py](../../clickless/trainer.py), [selection.py](../../clickless/selection.py), [storage.py](../../clickless/storage.py), [ui.py](../../clickless/ui.py). Evidence: [AdaptiveSelectionTests](../../tests/test_adaptive_selection.py).

## Ordinary input → usage graph

1. The Windows hook ignores injected events and processes physical keyboard state.
2. `WindowsObserver.observe_usage` excludes blocked automatic-practice input, training and recording. If the press is ordinary text-field typing and `text_input_focused` reports a text field after always running both the Win32 and UI Automation checks, it resets matching and skips the increment. Otherwise it calls `UsageMatcher.match`. See [usage tracking](../features/USAGE_TRACKING.md).
3. The matcher compares app/System Wide scopes and returns shortcut IDs. It retains sequence-prefix positions, not a general typed-text history.
4. `Bridge.usage` delivers IDs to `MainWindow.record_usage`, which calls `Store.increment`, replaces the cached Shortcut value and updates the visible count.
5. An open `UsageDialog` subscribed to the same signal refreshes only for its own ID. The main-window connection is installed before dialog connections.
6. Store increments total and local-calendar-day counts together. The graph reads consecutive days with zero-filled gaps.

Sources: [windows.py](../../clickless/windows.py), [usage.py](../../clickless/usage.py), [ui.py](../../clickless/ui.py), [usage_dialog.py](../../clickless/usage_dialog.py). Evidence: [UsageGraphTests.test_another_shortcut_cannot_change_the_open_graph](../../tests/test_usage_graph.py).

## Version or related-app conflict → combined usage

`Store.merge_discovered_apps` uses `_shortcut_conflicts` to pick one practice recipient in the preferred application when keys or action collide. If several preferred rows match, the recipient is the row that shares both keys and action, otherwise an action match, otherwise a key match. Reference rows are ignored by that check. `_merge_shortcut_usage` adds the donor's total and upserts combined daily counts before deleting the donor. It also moves Score V1 trials and remaps Adaptive Selection cooldown history IDs onto the surviving shortcut. Each original cooldown display stays its own history entry after that remap. Related launcher/client merges follow the same collapse path. After app records are reconciled, `_collapse_practice_duplicates` repairs leftover practice duplicates and keeps the highest `rowid`. All reconciliation writes share an immediate transaction; failures roll them back. Lifetime totals are not reconstructed from dates, so undated history is retained.

The recipient's ID, settings and import ownership remain unchanged. Donor import batches move to the surviving app, but the discarded shortcut ID is not rebound onto the survivor. MainWindow's existing `on_discovered` reload then refreshes catalog snapshots and observer matching; a newly opened usage graph reads the combined dates from Store. The same receiver also reloads matching after a same-ID name, executable or icon update, without treating that update as a new version. Names come from the registry uninstall record, not from a shortcut file. After merge, `remove_uninstalled_apps` deletes an application whose executable file is gone, including its shortcuts and usage. An application the scan omitted stays while that file still exists. See [application discovery](../features/APPLICATIONS.md#behavior), [removed when the executable is gone](../features/APPLICATIONS.md#removed-when-the-executable-is-gone), [application merge and cleanup](../features/APPLICATIONS.md#merge-and-duplicate-cleanup) and [MergeDuplicateCleanupTests](../../tests/test_merge_duplicate_cleanup.py).

## Query → immediate results → delayed results

`SearchWindow.search_actions` cancels the previous request, snapshots normalized query/actions/labels, and displays `rank` results synchronously. A nonempty query with labels starts a 140 ms debounce. After that, one shared executor runs `semantic_matches`; a 25 ms UI timer polls completion.

The worker only returns indices. The owning window maps them into its own snapshot on the UI thread. New queries cancel old polling, set a cancellation Event and attempt future cancellation. Scope replacement, Finder hiding and main-window close also cancel. Cancellation is cooperative, including checks between encoding batches; an already-running model call is not forcibly interrupted.

Finder detaches/reinserts matching items in rank order and preserves a user-selected result when possible. The main table converts results to an ID set and filters its existing grouped order. A shared ranking implementation therefore does not imply identical presentation order.

Sources: [finder.py](../../clickless/finder.py), [search.py](../../clickless/search.py), `MainWindow.filter_table` and `MainWindow.closeEvent` in [ui.py](../../clickless/ui.py). Evidence: [FinderTests.test_semantic_update_and_scope_change](../../tests/test_finder.py), [UiTests.test_action_search_by_meaning](../../tests/test_ui.py) and [UiTests.test_close_cancels_in_flight_main_table_search](../../tests/test_ui.py).

Model load failures retain keyword lookup. Worker exceptions are logged and leave immediate results visible. See [async lifecycle limitations](../patterns/ASYNC_OPERATIONS.md).
