# State management

## Ownership map

| State | Authoritative owner | Lifetime / writers | Persistence and refresh |
| --- | --- | --- | --- |
| Applications, shortcuts, categories | [Store](../../clickless/storage.py) | Connection owned by main UI; mutations through Store methods | SQLite; category names are per `app_id`. A new app starts with none. Saving a shortcut or `add_category` inserts a name; `delete_many` and undo remove a name when that app has no remaining shortcut in it. UI caches rebuilt after relevant writes/discovery. |
| Import membership | Store `imports` / `imported_rows` | Persists across launches and later shortcut edits | Cascading row deletion; explicit batch undo. |
| Usage totals and dates | Store `shortcuts.uses` / `shortcut_usage` | UI handles observer IDs; backup restore writes both for newly inserted shortcuts | `increment` commits both; v2 backup restore writes payload totals and stored dates; graph queries per shortcut. |
| Practice preferences | Store metadata and `MainWindow.practice_settings` | Accepted picker and Settings writes | `practice_settings.apps` restricts the current scope. All apps and Favorites set it to null and retain the prior list in `last_apps`. Confirming Choose apps writes `apps` and removes `last_apps`. `Store.merge_discovered_apps` remaps and deduplicates both lists. `Store.remove_uninstalled_apps` drops removed ids from both lists and from `app_order`. Adaptive Selection mode, accuracy window, mode knobs and cooldown live in the same `practice_settings` blob after Settings save. Missing selection keys are filled by `selection_settings` until that save. Needs Practice minimum attempts, threshold, recent window and Lifetime/Recent choice also live in that blob. Missing Needs Practice keys are filled by `needs_practice_settings` at read time and are not written merely because a tab was opened. |
| Adaptive Selection cooldown | Store metadata `selection_cooldown` and `Trainer.cooldown_history` | Prompt display writes; merge remaps IDs | Shared by Passive and Train. Survives restart. Backup omits it. See [Adaptive selection](../features/ADAPTIVE_SELECTION.md). |
| Automatic-practice running/favorites mode | MainWindow / Trainer | Current process/session | Running starts false; favorites scope is not saved with preferences. |
| Prompt and sequence progress | `Trainer.pending`, `sequence_buffer` | Shared by automatic practice and Train, UI-controlled | Transient; Train takes precedence in `tick`. |
| Answer reservation | [PracticeInterception](../../clickless/interception.py) | UI arms, completes or clears it. The hook checks it under lock. | Only automatic practice can retain it beyond the prompt for repeat suppression. |
| Usage matching state | [UsageMatcher](../../clickless/usage.py) | Observer input path; replaced by `configure` | No persistence; resets on app/PID context changes, excluded input or ignored text-field typing. |
| Train score, app, category, last shortcut, hard mode | MainWindow | Current process/training session | Not stored as usage; timer and candidate selection read these fields. |
| Editor draft | Dialog widgets, `editing_id` and `practice_category` | Until save/reject | Saving creates/replaces Shortcut; cancelled draft is discarded. `practice_category` remembers the practice name while the row is classified as Reference in the editor. |
| Catalog navigation | `MainWindow.selected_apps`, `active_app`, `app_anchor`, `app_tabs` and `folded_apps` | Window lifetime | The first app leads the stack. Its order is independent of saved sidebar order. Discovery remaps selected IDs and the range anchor. Active tabs, including Needs Practice, are not saved. |
| Needs Practice scores | `MainWindow.needs_practice_stats` | Rebuilt from `Store.practice_score_stats` during catalog refresh | Window lifetime cache only. Counts, membership and percentages are derived. A failed read marks the list unavailable until Retry or a later successful refresh. |
| Table rows and controls | MainWindow / ShortcutDelegate | Window lifetime | `apply_filter` partitions nonreference shortcuts in the [current app scope](../features/CATALOG.md#navigation-and-selection) into `checked_ids` and `unchecked_ids` before filtering visible rows. Qt tracks row highlights separately. Mounted controls reflect the saved snapshot. |
| Catalog group order | Store `metadata.app_order` and `MainWindow.app_order` | Drag commit through `save_app_order`; merge remaps IDs | Survives restart. Apps missing from the list follow System Wide then name. Not part of backup. |
| Catalog column sort | `MainWindow.sort_column` / `sort_order`, plus `ordinary_sort` and `score_sort` | Header click; `resort_sorted_column` after usage, priority or favorite writes | Window lifetime only. Default Action, ascending. Showing Success Rate switches to the score-view sort. Hiding it restores the ordinary sort. Groups stay in app order. |
| Query, pending future, cancellation and timers | Each SearchWindow | Per main window or Finder instance; close cancels the owning window's request | Transient; no shared query state. |
| Encoder/cache | [search.worker](../../clickless/search.py) and cached `load_model` | Process-wide single executor | Bundled model files; in-memory embeddings only. |
| Theme | QApplication-owned Theme and module palette | App-wide preview and commit | Scheme, custom colors and [Large mode](../features/THEMES.md#large-mode) in metadata. Cancel restores prior appearance. |
| Reminder geometry | Store metadata / Reminder | Drag/resize completion | Revalidated/clamped for available screen geometry when presented. |

## Automatic practice → Train → ordinary observation

Starting Train calls `MainWindow.cancel_prompt` to drop any automatic prompt and grace period, stops capture and sets `observer.training`. Both modes use `arm_prompt` to replace the reservation, reset sequence progress in the interceptor and enable sequence listening when needed. Only Train sets `observer.skip_prompt`.

Ending Train clears the training flags, pending prompt and skip state, restores trainer configuration from practice settings, and hides the reminder. Automatic practice's running flag remains a separate state; the main timer returns to that mode if enabled. Training score never becomes usage count.

See [Train](../features/TRAIN.md) and [event routing](../patterns/EVENT_HANDLING.md).

## Persistence and synchronization

Shortcut and Application dataclasses are frozen. UI updates commonly use `dataclasses.replace`; editing a value in memory does not persist it. Store is authoritative across reloads and restarts.

The observer has its own derived matcher/target sets. Catalog changes that affect matching must refresh them through `observer.configure`; merely repainting a row is insufficient. A successful practice enable or disable reloads the shortcut snapshot and calls `observer.configure`, so practice targets follow the saved enabled flags. Priority and favorite changes update selection inputs in the main snapshot; they do not change the set of ordinary usage key patterns. A failed practice write does not reload that snapshot or reconfigure the observer.

SQLite's default connection thread ownership is retained. Worker callbacks cross to the UI through Bridge signals; search workers return indices and do not touch Store or widgets. Interception is the explicit lock-protected shared object. Observer flags and matcher replacement are shared directly; there is no general immutable snapshot protocol or lock around every flag.

Application-version and related-app practice conflicts transfer usage permanently to the preferred shortcut ID while preserving that recipient's settings and import membership. Cleanup of leftover practice duplicates keeps the highest `rowid` and likewise transfers usage. The donor's membership is removed by deletion. Undoing its old import does not subtract transferred usage; undoing the recipient's import deletes the combined record. Usage ownership is recorded in the [usage merge decision](../decisions/0001-version-shortcut-usage-merge.md). Duplicate selection is recorded in the [practice duplicate cleanup decision](../decisions/0002-practice-duplicate-merge-cleanup.md). Recipient order is recorded in the [merge recipient order decision](../decisions/0004-merge-recipient-action-before-keys.md).

## Failure and cancellation

Practice enable/disable, priority, and favorite handlers restore their controls after a failed save, with signals blocked so the restore does not write again. `update_enabled` does that from the current snapshot and returns before a showing reminder can be dismissed. The status text and retained observer state are specified in [error handling](../patterns/ERROR_HANDLING.md). Editor validation keeps the draft available. Import transactions roll back on non-duplicate failure. Theme preview is transient until accepted, but settings/color persistence is not one encompassing transaction for all UI actions.

Use `MainWindow.cancel_prompt` for immediate cleanup. It clears interception, skip state and sequence listening, calls `Trainer.cancel` and hides the reminder. Calling `Trainer.cancel` alone leaves the reservation intact. On success, `on_chord` calls `interception.complete` with the attempted prompt and observation time. Completion only changes the deadline if that same prompt still owns the reservation. See [data access](../patterns/DATA_ACCESS.md) and [documented gaps](../KNOWN_ISSUES.md#training-shortcut-consumption).
