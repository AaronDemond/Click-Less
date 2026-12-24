# Shortcut catalog

The catalog is the user's saved library, edited through Add Shortcut, row controls and the shortcut editor. Lookup includes reference entries; practice eligibility is narrower.

## Implementation map

| Responsibility | Source and symbols | Dependencies |
| --- | --- | --- |
| Editor and row commands | [ui.py](../../clickless/ui.py): `add_shortcut`, `open_editor`, `save`, `add_category`, `update_categories`, `update_enabled`, `update_priority`, `update_favorite` | Store, capture observer, shared delegate |
| Values and validation | [storage.py](../../clickless/storage.py): `Shortcut`, `canonical_keys`, `practice_duplicate`, `_write_shortcut`, `classified`, `categories`, `add_category`, `delete_many` | SQLite transaction and per-app category table |
| Row controls | [widgets.py](../../clickless/widgets.py): `ShortcutDelegate`, `PriorityPicker`, `KeyCaps` | MainWindow callbacks; recycled widgets |
| Reference classification | Storage constants and properties; [markdown_import.py](../../clickless/markdown_import.py): `mode_for` | Key encoding, sequence override |

## Behavior

| Given | When | Then |
| --- | --- | --- |
| New entry | Save valid app, keys, action and a practice category | Persist with default priority 5, zero uses and enabled practice unless classified as reference. The saved category name is stored for that application only. |
| New application with no shortcuts | Open Add Shortcut for that app | The category list is empty. There is no shared default list such as Edit or General. |
| Practice save with a blank category | Save | The editor stays open with `Choose or enter a category for this application.` No shortcut is written and General is not created. |
| Existing entry | Edit and save | Retain ID, usage total and import membership; update editable fields. |
| Unsaved shortcut draft | Cancel or close editor | Stop recording and discard draft. Previously confirmed app/category additions are separate writes. |
| Last shortcut that used a category in that app | Delete | `delete_many` removes that name from the application's category list. The same spelling in another application is unchanged. |
| Category added with + and unused by any shortcut | Delete other rows | That unused name stays. `delete_many` only drops names that a deleted shortcut used and that no remaining shortcut in that app still uses. |
| Same app already owns a practice key or practice action | Add/edit/move a conflicting practice shortcut | Show validation error; existing rows remain unchanged. |
| Reference row repeats keys or an action already used in the app | Save or import that Reference row | The Reference row is accepted. Practice uniqueness does not apply to it. Identical Reference rows may also be saved more than once. |
| Reference row | Ordinary matching input while Click Less runs | Times Used is not recorded for that row. |
| Selected rows | Check/uncheck, or Ctrl+Shift+E / Ctrl+Shift+D | `update_enabled` writes the expanded selection and skips reference-only rows. A failed database write puts each visible practice checkbox back to that row's saved value and leaves the catalog snapshot, observer, and any showing reminder unchanged. |
| Selected rows | Delete | Apply to the selection. Deleting more than one row asks for confirmation. |
| Priority or favorite changes | Operate inline control | Save immediately; failed save restores prior control value and reports status. |
| Long typed sequence | Save without override | Classify as Reference. Explicit “Practice as typed sequence” permits literal practice. |

## Keys, identity and invariants

Key combinations use canonical sorted virtual-key tuples. Typed sequences begin with `-1` and retain character order/case; the marker does not count toward length. Explicit reference text begins with `REFERENCE_PREFIX` (`-3`). Long sequences are more than three characters, not more than three simultaneous keys.

Within an app, practice rows must keep unique canonical keys and unique exact trimmed action descriptions across categories. Actions are case-sensitive. Different apps may reuse keys and actions. Existing legacy practice duplicates can remain manageable because unchanged fields are not revalidated as new conflicts. Reference rows are exempt: they may repeat each other and may share keys or actions with practice rows. Merge and cleanup use the same practice-only rule; see [application merge and cleanup](APPLICATIONS.md#merge-and-duplicate-cleanup). Reference rows also stay out of ordinary usage matching, so they do not record Times Used; see [usage tracking](USAGE_TRACKING.md).

Category names belong to one application. `Store.categories(app_id)` returns stored names for that app, excluding Reference. Saving a shortcut inserts its category for that app. `add_category` can insert a name before any shortcut uses it. The same spelling in another application is a separate row. Example System Wide shortcuts still create Edit and Window for System Wide only.

Reference classification sets category to Reference, disables practice and clears muted/override flags. A long sequence with an explicit override is a practice entry and requires a nonreserved category. The editor can convert references back to practice. Lookup uses `include_references=True`; Store's default read excludes them. Reference is not offered in the practice category list.

Enable controls practice eligibility, not ordinary usage recording. Favorite does not imply enabled. Priority is an integer 1–10 and influences practice selection, not search rank. Existing counts are preserved by the update SQL rather than copied back from an old editor snapshot.

A practice checkbox can flip before `Store.set_enabled` returns. When that write raises `ValueError` or `sqlite3.Error`, visible boxes are set back from the in-memory snapshot with signals blocked, and the observer is not reconfigured. Rows with no mounted checkbox keep the snapshot value and show it when their editor is opened. The step order is in [Enable or disable practice](../architecture/DATA_FLOW.md#enable-or-disable-practice).

## Evidence and repeatable check

[Test core](../../tests/test_core.py) contains `test_duplicates_rejected_regardless_of_key_order`, `test_exact_action_conflicts_on_add_edit_and_move` and `test_existing_repeated_actions_survive_upgrade`. [UI tests](../../tests/test_ui.py) assert editor cancellation, validation preservation, immediate priority persistence and row rebinding. `test_practice_persistence_failure_restores_checkbox`, `test_practice_persistence_failure_restores_mixed_selection`, `test_practice_persistence_failure_keeps_prompt`, `test_practice_persistence_failure_then_retry`, and `test_practice_persistence_success_updates_targets` cover failed and successful practice writes. [AppCategoryStoreTests](../../tests/test_app_categories.py) and `AppCategoryEditorTests` assert an empty list on a new app, first-save and first-import names only, Reference excluded from the picker, editor isolation across apps, and that a blank save does not create General. [Reference tests](../../tests/test_reference_shortcuts.py) assert three/four-character classification, persistent override and exclusion despite stale flags. These are code assertions, not a claim of a current passing run.

In an isolated store, create two apps; save the same keys in each, then attempt a same-app practice key/action conflict. Save a Reference row with those same keys and confirm both remain. Edit one row's priority, reopen, and confirm persistence. Save a four-character sequence with and without override; compare disabled controls and Finder visibility. Save one shortcut in a new app, confirm only that category is listed, then delete it and confirm the name is gone for that app. Follow [test approval rules](../testing/CONVENTIONS.md) before writing or running checks.

For main-table action/performed-key search see [Finder and search](FINDER.md); for import membership see [Markdown import](MARKDOWN_IMPORT.md).
