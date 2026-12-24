# Component catalog

| User intent | Canonical component | Consumer | Boundary |
| --- | --- | --- | --- |
| Display or record shortcut keys | [KeyCaps](../../shortcutmaster/widgets.py) | Editor, rows, Reminder | Capture delegates keyboard observation; Reference displays as one expression. |
| Select practice priority | [PriorityPicker](../../shortcutmaster/widgets.py) | ShortcutDelegate | Values 1–10; wheel ignored; caller persists. |
| Show theme-aware icon action | [icon_button / set_icon](../../shortcutmaster/widgets.py) | Main UI and row actions | Accessible tooltip/name; refresh artwork on theme changes. |
| Show long title without losing full text | [ElidingLabel](../../shortcutmaster/widgets.py) | Reminder and UsageDialog | Plain text, retained full text, resized elision. |
| Reuse row controls while scrolling | [ShortcutDelegate](../../shortcutmaster/widgets.py) | Main table | Binds current ID; blocks value signals during refresh. |
| Draw application rows | [AppDelegate](../../shortcutmaster/widgets.py) | Application picker | App text/icon presentation. |
| Present practice prompt | [Reminder](../../shortcutmaster/ui.py) | Automatic practice and Train | Shared geometry; does not accept keyboard focus; specialized lifetime. |
| Browse ranked lookup results | [ResultsTree / ResultDelegate](../../shortcutmaster/finder.py) | ShortcutFinder | Wrapped action/key text, reference keycaps, main input retains focus. |
| Select backup apps | [BackupDialog](../../shortcutmaster/backup_dialog.py) | Export and restore | Filtering does not alter checked IDs. |
| Inspect daily history | [UsageDialog / DailyChart](../../shortcutmaster/usage_dialog.py) | Row chart button | Per-shortcut range/hover state; Store owned by parent. |

## Choosing and extending

Use KeyCaps for existing key encodings rather than assembling labels independently. `windows.key_labels` is the shared text conversion, including modifier ordering and reference display.

Use icon_button for compact actions that need consistent artwork and accessible naming. Calling `icon` alone creates a snapshot; `set_icon` adds live refresh behavior.

For row changes, inspect [component conventions](../patterns/COMPONENTS.md) and both creation and rebinding. Recycled controls must update identity, values, tooltips, accessible names and enabled state.

Reminder, DailyChart and backup selection are specialized implementations. Their existence is evidence of current design, not a general API contract for unrelated UI.

## Checks

[UI tests](../../tests/test_ui.py) cover row reuse, popup focus/geometry and table resizing. [Finder tests](../../tests/test_finder.py) cover wrapping and keyboard lookup. [Usage graph tests](../../tests/test_usage_graph.py) render empty/ranged charts. [Color scheme tests](../../tests/test_color_schemes.py) exercise live artwork and palette updates.

See [accessibility](ACCESSIBILITY.md) for unverified assistive-technology behavior and [design system](DESIGN_SYSTEM.md) for role selection.
