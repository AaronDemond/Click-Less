# Component conventions

Check the [component catalog](../ui/COMPONENT_CATALOG.md) before adding controls. The project uses ordinary PySide6 widgets, focused subclasses and a shared table delegate; it does not have a separate declarative component framework.

## Recycled table controls

**Reference:** [ShortcutDelegate](../../clickless/widgets.py), consumed by [MainWindow.sync_row_controls](../../clickless/ui.py).

The delegate pools persistent editors by column. MainWindow mounts controls for visible rows; scrolling and deletion release them to the pool. `setEditorData` assigns the current shortcut ID, updates accessible labels and sets values with signals blocked. `destroyEditor` uses the widget's stored column because a deleted index may already be invalid.

Callbacks read current `widget.sid`. Do not close over the original Shortcut in a recycled editor. Reference rows disable practice-related controls; rebinding must reset enabled state as well as value. A failed practice save restores only mounted enable checkboxes, from the current snapshot and with signals blocked. A row that is not mounted is left alone and shows that snapshot value when `setEditorData` runs. PriorityPicker ignores wheel events so table scrolling cannot accidentally persist a new priority.

Evidence: [UiTests.test_scrolling_rebinds_controls_and_keeps_offscreen_changes](../../tests/test_ui.py), `test_delete_preserves_unaffected_row_and_controls`, and `test_practice_persistence_failure_then_retry`.

## Theme-aware controls

**Reference:** `set_icon`, `ThemedIcon`, `icon_button`, `KeyCaps`, `ElidingLabel` in [widgets.py](../../clickless/widgets.py).

ThemedIcon is owned by its widget and refreshes cached artwork on Theme.changed. Custom painters call `color(role)` when painting. ElidingLabel preserves full text for resizing and uses plain text. icon_button sets tooltip and accessible name.

Use these helpers where their contract fits. A standalone painter such as DailyChart is an observed specialized component, not a mandate to build all visualization with that API. Tokens and sizing observations belong in [design system](../ui/DESIGN_SYSTEM.md).

## Dialog ownership

MainWindow owns its reusable editor and reminder, and creates operation-specific dialogs for import/settings/training. BackupDialog returns app IDs; it does not persist selection itself. UsageDialog reads the parent Store and is deleted on close.

Keep transient choices separate from Store writes until the operation's explicit acceptance point. Existing category/application creation has independent confirmation and persistence; do not promise a surrounding editor cancel will undo it. The editor category combo lists `Store.categories` for the selected application only, with placeholder text `No categories yet` when that list is empty. `+` / Ctrl+Shift+N writes through `Store.add_category` immediately for that application.

The catalog uses one `ShortcutTable`. In grouped view, `QFrame#groupHeader` is an item widget. For a stack, `AppSection` mounts a `CatalogHeader` on the same model. Keep `sync_columns` aligned with the main header, including hidden columns. `GroupDragOverlay` uses snapshots from the sidebar or grouped table viewport. `place_groups` restacks top-level items without destroying child rows. `apply_column_sort` closes persistent editors before `takeChildren` and remounts them afterward.

For shortcut artwork reuse [KeycapLayout](../../clickless/widgets.py). Give it `Shortcut.display_keys` so a lookup expression remains a single label. In a delegate, pass the same available width to measurement and painting to avoid clipping wrapped lines. Use `KeyCaps` for a widget that scales to fit one row or handles recording.

## Verification

For shared control changes, check creation, rebinding, disabled state, keyboard focus, theme change and close/reopen. Follow [testing approval](../testing/CONVENTIONS.md) before writing or running tests. Do not introduce a second row-control lifecycle to avoid understanding the existing delegate.
