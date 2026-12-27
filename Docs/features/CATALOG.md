# Shortcut catalog

The catalog is the user's saved library, edited through Add Shortcut, row controls and the shortcut editor. Lookup includes reference entries; practice eligibility is narrower.

## Implementation map

| Responsibility | Source and symbols | Dependencies |
| --- | --- | --- |
| Editor and row commands | [ui.py](../../clickless/ui.py): `add_shortcut`, `open_editor`, `save`, `add_category`, `update_categories`, `update_enabled`, `update_priority`, `update_favorite` | Store, capture observer, shared delegate |
| Table order | [ui.py](../../clickless/ui.py): `ordered_app_ids`, `_group_header_event`, `_commit_group_order`, `sort_by_header`, `apply_column_sort`; [storage.py](../../clickless/storage.py): `app_order`, `save_app_order` | Group headers, `GroupDragOverlay`, `CatalogHeader` |
| Values and validation | [storage.py](../../clickless/storage.py): `Shortcut`, `canonical_keys`, `practice_duplicate`, `_write_shortcut`, `classified`, `categories`, `add_category`, `delete_many` | SQLite transaction and per-app category table |
| Row controls | [widgets.py](../../clickless/widgets.py): `ShortcutDelegate`, `PriorityPicker`, `KeyCaps` | MainWindow callbacks; recycled widgets |
| Reference classification | Storage constants and properties; [markdown_import.py](../../clickless/markdown_import.py): `mode_for` | Key encoding, sequence override |

## Navigation and selection

The sidebar lists applications with saved rows and their counts. An empty library falls back to System Wide. **Find an app** filters the sidebar by name without narrowing the current table. The **Applications** menu contains Show all applications, Settings, Customize colors, Help and Search by actual shortcut. Undo import appears when import history exists. Import and Export sit below the app list. Help, Settings and Add Shortcut sit beside the active app heading. **Fix linked app** sits on that heading, immediately right of the disclosure arrow, and opens the [fix linked app](APPLICATIONS.md#fix-linked-app) recovery dialog.

| Gesture or control | Result |
| --- | --- |
| Click an app | Show its shortcuts. **Applications → Show all applications** returns to the grouped catalog. |
| Ctrl+click | Add a section in click order or remove it. The last open app stays selected. |
| Shift+click | Replace the stack with the range from the anchor to the clicked app in visible sidebar order. Ctrl+Shift+click adds that range without duplicates. |
| Disclosure arrow | Fold or reopen one app. Its tab survives folding. The first app supplies the main heading and the default for Add Shortcut. |
| Fix linked app | Open **Change app** for the selected catalog application. Hidden for System Wide and Show all applications. |
| All shortcuts, Selected, Favorites, Needs Practice | Filter each open section independently by all rows, practice enabled, favorite, or [Needs Practice](NEEDS_PRACTICE.md) membership. One [shortcut search](FINDER.md) applies across the open apps. The Needs Practice count ignores the search. |

[MainWindow](../../clickless/ui.py) determines which shortcuts change according to the control used.

- **Highlighted rows** drive the table context menu and bulk keyboard commands. Ctrl and Shift extend the row selection. Clicking an already highlighted row can deselect it. Changing the search clears highlights.
- **Row checkboxes** change practice for one shortcut. If the row is highlighted, the change applies to all highlighted rows. The column above the checkboxes is blank in every view.
- **Select all** enables practice for every unchecked, nonreference shortcut in the selected applications. **Clear selection** disables every checked shortcut in the same applications. In **Show all applications**, both actions cover the entire library. Search, tabs, folded sections and collapsed groups never narrow these actions.
- The footer counts checked shortcuts in this scope. Each action is disabled when it has no rows to change. Both actions save the checks and preserve favorites and mute settings. [Train now](TRAIN.md) and [Passive training](AUTOMATIC_PRACTICE.md) still apply their own eligibility rules.

For example, select two apps, fold the second and search for one shortcut in the first. **Select all** checks eligible rows in both apps, including hidden rows. A third, unselected app keeps its saved checks. [SelectAllTests](../../tests/test_catalog_layout.py) covers this scope, persistence, training eligibility and footer layout.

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
| Highlighted rows | Check/uncheck, or Ctrl+Shift+E / Ctrl+Shift+D | `update_enabled` writes the expanded selection and skips reference-only rows. A failed database write puts each visible practice checkbox back to that row's saved value and leaves the catalog snapshot, observer, and any showing reminder unchanged. |
| Highlighted rows | Delete | Apply to the selection. Deleting more than one row asks for confirmation. |
| Priority or favorite changes | Operate inline control | Save immediately; failed save restores prior control value and reports status. |
| Long typed sequence | Save without override | Classify as Reference. Explicit “Practice as typed sequence” permits literal practice. |
| Sidebar or grouped table | Drag an application | Preview the move and release to save the [app order](#table-order). Escape or an unchanged slot leaves the saved order intact. |
| Sortable column header (Shortcut, Action, Category, Times Used, Priority, Favorite, Success Rate) | Click | Reorder shortcut rows inside each application group. The first click on a new column is ascending; a second click on the same column reverses. Enable, edit and delete columns do not sort. Success Rate is available only while that column is visible. |

## Table order

Application groups and shortcut rows have different order contracts.

Saved drag order is a JSON list of application IDs in `metadata.app_order`. `ordered_app_ids` applies that list first, then any missing apps with System Wide before the others by case-insensitive name. New apps therefore appear after the last dragged position, not at a random index. Version merge remaps IDs in that list; backup export does not include it.

Drag a sidebar row or a grouped table header past `QApplication.startDragDistance()`. A short sidebar click selects only on release. Dragging leaves the open sections in their chosen order. The overlay follows the pointer, animates the gap and scrolls at the viewport edge. Escape cancels. A changed drop defers the [write and sidebar refresh](../architecture/DATA_FLOW.md#reorder-catalog-groups) until after release.

The catalog opens sorted by Action in ascending order. `header_text` appends an up or down arrow to the active label. The tooltip names the direction. `apply_column_sort` closes persistent row editors, sorts children of each group, restores selection and scroll, then remounts controls. Ties use action text then shortcut ID. Usage, priority and favorite saves call `resort_sorted_column` so the current column stays ordered. Sort does not persist across restart. Main-table search still filters in grouped catalog order; it does not rank groups by relevance.

When any expanded section uses Needs Practice, Success Rate becomes visible and the score-view sort applies. Hiding that column restores the ordinary catalog sort. Details are on [Needs Practice](NEEDS_PRACTICE.md#table-order).

Reordering is pointer-only. [SidebarInteractionTests](../../tests/test_catalog_layout.py) covers animated and filtered moves, short clicks and Escape. `test_drag_preserves_stack` distinguishes saved app order from the open stack. Check header sorting separately.

To verify the distinction, open Alpha and Ctrl+click Beta. Choose Favorites in Beta, then drag Beta above Alpha in the sidebar. The stack should still start with Alpha and the Favorites filter should still apply only to Beta. See [StackedCatalogTests](../../tests/test_catalog_layout.py).

## Explicit references

In Add or Edit Shortcut, choose **Reference** and enter a nonblank expression. `editor_keys` preserves the text after the `-3` marker. Blank input keeps the draft open. The category field shows **Disabled** and the add-category button is unavailable. `mode_for` reopens an explicit reference in this mode. To make one practicable, change the type, supply valid keys and choose a practice category. Switching type clears the text. The override checkbox belongs to **Typed sequence** and resets when the sequence changes.

[Reference tests](../../tests/test_reference_shortcuts.py) cover round trips, empty input, switching back and exclusion from practice and usage.

## Keys, identity and invariants

Key combinations use canonical sorted virtual-key tuples. Typed sequences begin with `-1` and retain character order/case; the marker does not count toward length. Explicit reference text begins with `REFERENCE_PREFIX` (`-3`). Long sequences are more than three characters, not more than three simultaneous keys.

Within an app, practice rows must keep unique canonical keys and unique exact trimmed action descriptions across categories. Actions are case-sensitive. Different apps may reuse keys and actions. Existing legacy practice duplicates can remain manageable because unchanged fields are not revalidated as new conflicts. Reference rows are exempt: they may repeat each other and may share keys or actions with practice rows. Merge and cleanup use the same practice-only rule; see [application merge and cleanup](APPLICATIONS.md#merge-and-duplicate-cleanup). Reference rows also stay out of ordinary usage matching, so they do not record Times Used; see [usage tracking](USAGE_TRACKING.md).

Category names belong to one application. `Store.categories(app_id)` returns stored names for that app, excluding Reference. Saving a shortcut inserts its category for that app. `add_category` can insert a name before any shortcut uses it. The same spelling in another application is a separate row. Example System Wide shortcuts still create Edit and Window for System Wide only.

Reference classification sets category to Reference, disables practice and clears muted/override flags. A long sequence with an explicit override is a practice entry and requires a nonreserved category. The editor can convert references back to practice. Lookup uses `include_references=True`; Store's default read excludes them. Reference is not offered in the practice category list.

Enable controls practice eligibility, not ordinary usage recording. Favorite does not imply enabled. Priority is an integer 1–10 and influences practice selection, not search rank. Existing counts are preserved by the update SQL rather than copied back from an old editor snapshot.

A practice checkbox can flip before `Store.set_enabled` returns. When that write raises `ValueError` or `sqlite3.Error`, visible boxes are set back from the in-memory snapshot with signals blocked, and the observer is not reconfigured. Rows with no mounted checkbox keep the snapshot value and show it when their editor is opened. The step order is in [Enable or disable practice](../architecture/DATA_FLOW.md#enable-or-disable-practice).

## Evidence and repeatable check

[Test core](../../tests/test_core.py) contains `test_duplicates_rejected_regardless_of_key_order`, `test_exact_action_conflicts_on_add_edit_and_move` and `test_existing_repeated_actions_survive_upgrade`. [UI tests](../../tests/test_ui.py) assert editor cancellation, validation preservation, immediate priority persistence and row rebinding. `test_practice_persistence_failure_restores_checkbox`, `test_practice_persistence_failure_restores_mixed_selection`, `test_practice_persistence_failure_keeps_prompt`, `test_practice_persistence_failure_then_retry`, and `test_practice_persistence_success_updates_targets` cover failed and successful practice writes. [AppCategoryStoreTests](../../tests/test_app_categories.py) and `AppCategoryEditorTests` assert an empty list on a new app, first-save and first-import names only, Reference excluded from the picker, editor isolation across apps, and that a blank save does not create General. [Reference tests](../../tests/test_reference_shortcuts.py) assert three/four-character classification, persistent override and exclusion despite stale flags. These are code assertions, not a claim of a current passing run.

In an isolated store, create two apps; save the same keys in each, then attempt a same-app practice key/action conflict. Save a Reference row with those same keys and confirm both remain. Edit one row's priority, reopen, and confirm persistence. Save a four-character sequence with and without override; compare disabled controls and Finder visibility. Save one shortcut in a new app, confirm only that category is listed, then delete it and confirm the name is gone for that app. With two application groups, drag one header to a new slot, restart, and confirm the saved order; press Escape mid-drag and confirm no write. Click Action then Times Used and confirm rows reorder only inside each group. Follow [test approval rules](../testing/CONVENTIONS.md) before writing or running checks.

For main-table action/performed-key search see [Finder and search](FINDER.md); for import membership see [Markdown import](MARKDOWN_IMPORT.md).
