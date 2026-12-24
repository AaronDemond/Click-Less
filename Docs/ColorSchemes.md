# Color schemes

Use the shared Qt styles for every new component. A user can change the scheme while a reminder is visible, then open another dialog. Both must match the preview, and both must return to the previous appearance on Cancel.

## How to add a component

Start with a standard Qt widget. It inherits the application palette and stylesheet. Reuse an existing object name when the widget serves the same purpose.

```python
hint = QLabel("Choose an application")
hint.setObjectName("mutedText")
save = QPushButton("Save")
save.setObjectName("primary")
```

For a new visual treatment, add a selector to `STYLE_TEMPLATE` in [widgets.py](../shortcutmaster/widgets.py). Set the object name during construction. Keep local stylesheets limited to layout and typography.

```css
QFrame#summaryPanel { background: $panel; border: 1px solid $divider; }
```

Choose roles by purpose. Two roles can share a color in Classic and differ in another scheme. For example, GitHub Dark uses blue for accents and green for primary actions.

| Purpose | Roles |
| --- | --- |
| Windows, panels and lists | `window`, `panel`, `surface`, `raised` |
| Labels, hints and validation | `text`, `muted`, `disabled`, `error` |
| Borders, separators and focus | `border`, `divider`, `focus`, `accent` |
| Primary action | `primary` or `primary_hover` with `on_primary` |
| Interactive rows | `row_hover`, `selection` or `menu_selection` with `text` |
| Shortcut keys | `key_top`, `key`, `key_bottom`, `key_border` with `text` |

## Custom painting and icons

Resolve colors inside each paint call. A color cached in a constructor will keep the old scheme. Use the same roles in delegates, charts, reminders and shortcut keys.

```python
from .theme import color

# Inside paintEvent or a delegate's paint method
painter.setPen(color("key_border"))
painter.setBrush(color("key"))
```

For a button or label, use `set_icon(widget, "plus", "accent", 18)` from `widgets.py`. It regenerates the artwork when `Theme.changed` fires. For other cached artwork, connect a widget method to that signal and rebuild from the original source. Keep external application icons in their original colors. Qt stylesheet SVGs need contrasting variants because they do not inherit text color.

## Preview and persistence

[theme.py](../shortcutmaster/theme.py) defines the scheme IDs, display names and role values. `Theme.apply` updates the Qt palette, renders the stylesheet from its original template and signals artwork owners. New widgets inherit the result. Avoid applying a second theme in a child window or guessing roles from a color's hue or brightness.

Settings previews changes in memory. Save writes the stable ID to SQLite metadata under `color_scheme`. Cancel, Escape and window close restore the opening scheme. The separate `colors` entry retains Ctrl+Shift+C overrides and their base scheme. Existing profiles with custom colors keep them. Fresh profiles and unknown IDs use Classic.

## Extending the palettes

1. For a new scheme, append its stable ID and display name to `SCHEMES` and add one value to every row of `_ROLES` in the same order. For a new role, add one row with a value for each scheme. Strict transposition catches missing entries at startup.
2. Decide which custom color, if any, should control the role in `_custom_palette`. Map the corresponding Qt palette role in `_PALETTE_ROLES` when native Qt controls need it.
3. Check normal, focused, hovered, pressed, selected and disabled states. Aim for at least 4.5:1 contrast for normal text against each background, including gradient endpoints. Pair feedback colors with labels or icons.
4. Check a live switch between Light and a dark scheme with existing and newly opened widgets. Verify Cancel, Save and reopening. Update the scheme expectations and contrast pairs in [the focused tests](../tests/test_color_schemes.py) as needed. Follow the repository's test approval instructions in [AGENTS.md](../AGENTS.md).
