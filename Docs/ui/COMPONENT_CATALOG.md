# Component catalog

| User intent | Canonical component | Consumer | Boundary |
| --- | --- | --- | --- |
| Display or record shortcut keys | [KeyCaps and KeycapLayout](../../clickless/widgets.py) | Editor, rows, Reminder, Finder delegate | KeyCaps handles recording and scaling. KeycapLayout measures and paints keys. |
| Show a stack of applications | [AppSection and AppTitle](../../clickless/ui.py) | MainWindow.sync_sections | Each section uses the shared table model and column widths. |
| Toggle a favorite | [FavoriteBox](../../clickless/widgets.py) | ShortcutDelegate | Star with a focus rectangle and a full control hit area. |
| Select practice priority | [PriorityPicker](../../clickless/widgets.py) | ShortcutDelegate | Values 1–10; wheel ignored; caller persists. The list opens downward from the cell and is tall enough to show every value. |
| Choose an application while adding a shortcut | `QComboBox#applicationPicker` in [ui.py](../../clickless/ui.py) | Shortcut editor | At most ten visible rows, small icons, opened directly under the field. |
| Show theme-aware icon action | [icon_button / set_icon](../../clickless/widgets.py) | Main UI and row actions | Accessible tooltip/name; refresh artwork on theme changes. |
| Show long title without losing full text | [ElidingLabel](../../clickless/widgets.py) | Reminder and UsageDialog | Plain text, retained full text, resized elision. |
| Reuse row controls while scrolling | [ShortcutDelegate](../../clickless/widgets.py) | Main table | Binds current ID; blocks value signals during refresh. |
| Sort catalog columns | [CatalogHeader](../../clickless/ui.py) | Main table | Shows direction in the active header label; sectionClicked → `sort_by_header`. |
| Drag application groups | [GroupDragOverlay](../../clickless/ui.py) plus `QFrame#groupHeader` | Sidebar and grouped table | Mouse-transparent overlay follows the active viewport. Commit through `save_app_order`. |
| Draw application rows | [AppDelegate](../../clickless/widgets.py) | Applications sidebar | App text, artwork, counts and drag snapshots. |
| Present practice prompt | [Reminder](../../clickless/ui.py) | Automatic practice and Train | Shared geometry; does not accept keyboard focus; specialized lifetime. |
| Browse ranked lookup results | [ResultsTree / ResultDelegate](../../clickless/finder.py) | ShortcutFinder | Wrapped actions and keycaps. Search retains focus. |
| Select backup apps | [BackupDialog](../../clickless/backup_dialog.py) | Export and restore | Filtering does not alter checked IDs. |
| Inspect daily history | [UsageDialog / DailyChart](../../clickless/usage_dialog.py) | Row chart button | Per-shortcut range/hover state; Store owned by parent. |

## Choosing and extending

Use KeyCaps for existing key encodings rather than assembling labels independently. `windows.key_labels` is the shared text conversion, including modifier ordering and reference display.

Use icon_button for compact actions that need consistent artwork and accessible naming. Calling `icon` alone creates a snapshot; `set_icon` adds live refresh behavior.

For row changes, inspect [component conventions](../patterns/COMPONENTS.md) and both creation and rebinding. Recycled controls must update identity, values, tooltips, accessible names and enabled state.

Reminder, DailyChart and backup selection are specialized implementations. Their existence is evidence of current design, not a general API contract for unrelated UI.

## Checks

[UI tests](../../tests/test_ui.py) cover row reuse, popup focus/geometry and table resizing. [ApplicationPickerTests and PriorityDropdownTests](../../tests/test_application_picker.py) check that the application list and the priority list open under their fields, and that priorities 1 through 10 fit without clipping. [Finder tests](../../tests/test_finder.py) cover wrapping and keyboard lookup. [Usage graph tests](../../tests/test_usage_graph.py) render empty/ranged charts. [Color scheme tests](../../tests/test_color_schemes.py) exercise live artwork and palette updates.

See [accessibility](ACCESSIBILITY.md) for unverified assistive-technology behavior and [design system](DESIGN_SYSTEM.md) for role selection.
