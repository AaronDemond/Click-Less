# Design system

Choose the treatment by control type first, then resolve the color from the active theme. A GitHub Dark pencil turns green, a focused Cancel button gets a blue border, and a focused blue Settings Save button gets a white border. All three behaviors belong to the same preset.

## Interaction guide

| Control | Rest | Hover and keyboard focus |
| --- | --- | --- |
| Help, Settings, usage graph, edit pencil, delete trash can | Theme text color on a transparent button | Tint the artwork with `icon_highlight` and scale it to 110% about its center. Leave the background and border clear. |
| Favorite | Hollow star when off, filled `favorite` star when on | Trace the star in `icon_highlight` and scale it to 110%. Keep the gold center on a favorite. The entire star control remains clickable, including the space between its points. |
| Priority | Right-align the value beside the down arrow. Reserve space for 10. | Hover anywhere on the picker or focus it to tint and scale the number and chevron together. Keep the dropdown list and click area at their normal size. |
| Text buttons and buttons with a text label, including Add shortcut | Follow the action's fill and border rules below | Keep the label, icon and layout at rest size. Use button feedback even if the label has a plus icon. |
| Fields and shortcut capture | Keep the field boundary visible | Outline the field once. An editable combo has one outer focus cue. Capture retains its highlight while recording. |
| Checkboxes and checkable list entries | Checked state uses fill and check mark | Outline the indicator. Keep the label outside the outline. Preserve row selection independently. |
| Sidebar and shortcut rows | Show the current selection with `selection` | Use `row_hover` for the row. The hovered control supplies its own cue. Moving the pointer must not change selection or a saved value. |

These icon rules apply to **Classic, Light and GitHub Dark**. Use them for new actions of the same kind. Disclosure arrows, menu commands, application artwork and icons inside labeled buttons have separate roles. Custom keeps its existing rendering path. See [interaction gaps](../KNOWN_ISSUES.md#theme-and-control-feedback) for exceptions and pending checks.

### Pointer and keyboard behavior

- Use one centered 1.10× drawing transform (`ICON_HIGHLIGHT_SCALE`) for both hover and focus. Never compound the two. Keep the row height, hit area, accessible name and neighboring controls stable.
- Remove pointer feedback immediately on leave. Moving from graph to star to Priority should leave one pointer highlight. Clear stale focus when returning an editor to the pool. A user navigating by keyboard still needs a visible cue until focus moves.
- Allow the pointer to enter the open Priority list. A mouse selection, including the same number, releases picker focus. Arrow-key navigation remains usable. Scrolling the table must not change a priority.
- Pressed, checked, focused and disabled are distinct states. Preserve pressed feedback where the button style defines it. A selected mode stays selected when focus moves. Disabled controls, including practice controls on Reference rows, should never invite activation.
- Check [keyboard traversal](ACCESSIBILITY.md#dialog-tab-order) and [editor commands](KEYBOARD_SHORTCUTS.md) alongside pointer behavior. Hover alone never opens a popup or commits a change.

## Theme application and states

[Theme.apply](../../clickless/theme.py) installs the Qt palette and the generated stylesheet, then emits `changed`. [MainWindow.configure_density](../../clickless/ui.py) composes `STYLE_TEMPLATE` with the optional `LARGE_STYLE`. [SCHEME_CONTROLS](../../clickless/widgets.py) adds `ICON_CONTROLS` for named presets and `CLASSIC_CONTROLS` for Classic. Check the final selector precedence in both densities.

Use `color(role)` at paint time and `$role` in Qt style sheets. Follow the [component catalog](COMPONENT_CATALOG.md) for helpers and [component conventions](../patterns/COMPONENTS.md#theme-aware-controls) for cache invalidation. Keep new colors in [the palette](../../clickless/theme.py). Update the [color reference](#preset-colors) with palette changes.

### Labeled buttons

- **Classic** — Add shortcut, Passive training, Stop passive and enabled Begin show the underlying surface through a 1 px `border` outline. Use `text` for the label and plus. Hover and focus use a 2 px green `dialog_focus` border. Preserve the transparent fill. Orange Train now and editor Save use `primary_hover` on hover and a black focus edge. Checked orange training modes also take a black focus edge.
- **Light and GitHub Dark** — Add shortcut uses the catalog outline and normal hover surface. Passive training, Stop passive and enabled Begin use `passive`, `passive_hover` and white text. Train now and editor Save use the preset's primary roles. Dialog and icon focus use different roles.
- **Settings Save** uses Light's blue primary, hover and border values plus white text across schemes. Use `blue_button_focus` on that fill. In GitHub Dark the border stays white during focused hover. Editor Save remains green with blue focus in GitHub Dark.
- **Custom** — [Custom palette mapping](../../clickless/theme.py) starts from the saved base. Background, Text, Accent and Borders override groups of roles. Changing the primary fill also recalculates its text contrast. Dialog and blue-button focus use black. Custom skips preset-specific stylesheet additions and icon scaling, even with a Classic base. Check the resulting contrast with the actual user colors.

### Dialog focus styling

Use `shortcutDialog` for Add/Edit Shortcut, `settingsDialog` for Settings, `trainingDialog` for Train now and `practiceDialog` for Passive training. The target for comparable fields and actions is a **2 px square outline** using `dialog_focus`, subject to the fill exceptions above. See [known selector gaps](../KNOWN_ISSUES.md#theme-and-control-feedback).

| Control | Implementation guidance |
| --- | --- |
| Dialog action buttons and mode buttons | Keep the fill. Reserve the extra border pixel on each side by reducing padding or reserving the border at rest. Keep `dialog_checked_border` distinct from focus. Preserve the separate editor Save/Cancel inset drawn by [ButtonFocusStyle](../../clickless/__main__.py). |
| Editor fields, Settings fields and Train application picker | For a 1 px to 2 px border change, vertical/horizontal padding goes from 5/10 to 4/9 px in compact mode and 9/16 to 8/15 px in Large mode. |
| Large mode, training options and typed-sequence override | Reserve 2 px on the checkbox indicator and change the edge color on focus. Retain checked fill and themed artwork. |
| Train categories and Passive training apps | [CheckListDelegate](../../clickless/widgets.py) paints inside the Train indicator and outside the smaller Passive indicator. Train keeps row selection off. Passive retains list selection. |

## Preset colors

For interactive controls, start with the [icon and focus colors](#interaction-colors). The tables list [`_ROLES`](../../clickless/theme.py) in preset order. Use the role name in code. The displayed hex values are reference values. For example, `hover` is a generic surface color. An icon uses `icon_highlight` instead. `focus` is the base catalog focus role, distinct from `dialog_focus`. For live preview, cancellation and persistence see [Themes](../features/THEMES.md).

| Role | Classic | Light | GitHub Dark |
| --- | --- | --- | --- |
| `window` | `#0c1013` | `#f6f8fc` | `#0d1117` |
| `window_mid` | `#090d10` | `#f1f5fb` | `#0d1117` |
| `window_end` | `#0e1317` | `#f8faff` | `#0d1117` |
| `surface` | `#101619` | `#ffffff` | `#0d1117` |
| `panel` | `#101518` | `#ffffff` | `#161b22` |
| `panel_mid` | `#0b0f12` | `#f8fafd` | `#161b22` |
| `raised` | `#171d21` | `#ffffff` | `#161b22` |
| `field_top` | `#1d2226` | `#ffffff` | `#0d1117` |
| `field` | `#15191c` | `#f6f8fc` | `#0d1117` |
| `button_top` | `#242a2e` | `#ffffff` | `#21262d` |
| `button` | `#191e22` | `#edf2fa` | `#21262d` |
| `group_top` | `#1b2125` | `#edf3fc` | `#161b22` |
| `group` | `#12171b` | `#e5ecf7` | `#161b22` |
| `border` | `#697078` | `#8292aa` | `#6e7681` |
| `divider` | `#41494e` | `#c3cedd` | `#30363d` |
| `row_line` | `#272e33` | `#dee5ef` | `#21262d` |
| `scroll_thumb` | `#4b5258` | `#8394ad` | `#484f58` |
| `text` | `#f4f4f5` | `#172338` | `#e6edf3` |
| `muted` | `#aab5c4` | `#465974` | `#9da7b3` |
| `disabled` | `#858f99` | `#617087` | `#848d97` |
| `accent` | `#ff9100` | `#1555bb` | `#58a6ff` |
| `emphasis` | `#ffb454` | `#124fae` | `#79c0ff` |
| `error` | `#ffb454` | `#ac241c` | `#ff7b72` |
| `primary` | `#ff9100` | `#1758c1` | `#238636` |
| `primary_hover` | `#ffab2f` | `#12489f` | `#287f3c` |
| `primary_border` | `#ffaa20` | `#104fac` | `#3fb950` |
| `on_primary` | `#070a0c` | `#ffffff` | `#ffffff` |
| `hover` | `#332414` | `#e3edff` | `#30363d` |
| `pressed` | `#472a0a` | `#cbdfff` | `#383f49` |
| `selection` | `#293946` | `#cfe2ff` | `#193961` |
| `menu_selection` | `#70400f` | `#d2e4ff` | `#1f4070` |
| `row_hover` | `#1b252d` | `#edf4ff` | `#1c2128` |
| `add_edge` | `#984400` | `#e7f1ff` | `#172d49` |
| `add_mid` | `#6d2b00` | `#d8e8ff` | `#13233a` |
| `add_border` | `#ffad00` | `#4279cc` | `#388bfd` |
| `key_top` | `#30363a` | `#ffffff` | `#30363d` |
| `key` | `#1c2125` | `#f0f4fa` | `#21262d` |
| `key_bottom` | `#101416` | `#dce5f3` | `#161b22` |
| `key_border` | `#777f85` | `#75849c` | `#6e7681` |
| `white` | `#ffffff` | `#ffffff` | `#ffffff` |
| `black` | `#000000` | `#000000` | `#000000` |
| `favorite` | `#ffbf33` | `#e9a200` | `#ffbf33` |
| `passive` | `#00863d` | `#00863d` | `#00863d` |
| `passive_hover` | `#006d35` | `#006d35` | `#006d35` |

### Interaction colors

| Role | Classic | Light | GitHub Dark |
| --- | --- | --- | --- |
| `focus` | `#006bff` | `#093b8e` | `#58a6ff` |
| `dialog_focus` | `#3fb950` | `#000000` | `#58a6ff` |
| `icon_highlight` | `#3fb950` | `#1555bb` | `#3fb950` |
| `blue_button_focus` | `#3fb950` | `#000000` | `#ffffff` |
| `dialog_checked_border` | `#0c1013` | `#104fac` | `#0d1117` |

## Desktop layout

[MainWindow._initial_size](../../clickless/ui.py) centers the window on the primary screen, up to 1672×941 with a 480×400 minimum. As width shrinks, Import and Export stack and the search field moves below the tabs. Long app headings elide with a tooltip. The editor scrolls and the reminder remains draggable and resizable.

`layout_footer` aligns the sidebar and catalog separators. Keep the selection count, **Clear selection** and **Select all** on one line. Both actions use underlined primary text with a left divider. The training buttons move below this line when search stacks or when the controls, margins and spacing exceed the available catalog width. This can happen at a wider window size in Large mode.

| Layout rule | Compact | Large mode |
| --- | --- | --- |
| Catalog row height | 36 px | 54 px |
| Stack search below this window width | 920 px | 1120 px |
| Narrow sidebar and compact controls below this width | 710 px | 820 px |

`resize_columns` hides Category below 870 px and Times used below 750 px of table viewport width. `reserve_scrollbar_space` keeps the right margin stable when vertical scrolling disappears. `AppSection` adjusts title spacing and accounts for the divider when a section folds. `CatalogHeader` uses bold text on `group`, aligns numeric columns and combines chart, edit and delete under **Actions**. See [catalog sorting](../features/CATALOG.md#table-order).

Long combo lists use Qt's own popup (`combobox-popup: 0`) so the menu starts at the field and extends downward. The shortcut editor's application list shows at most ten rows. The table [PriorityPicker](../../clickless/widgets.py) shows priorities 1 through 10 in one list, with no scrollbar and enough height that the last row is not clipped. See [component catalog](COMPONENT_CATALOG.md).

Use square edges for panels, fields, buttons, focus outlines, checkboxes and the capture frame. The catalog search field uses a 17 px radius in compact mode and 22 px in Large mode. Keycaps also retain rounded corners. On Windows 11, [square_window_frame](../../clickless/__main__.py) requests square native frames on top-level focus changes. [Corner checks](../../tests/test_square_corners.py) exercise control borders, capture, focus and theme changes. Native frames need a Windows check.

`STYLE_TEMPLATE` supplies the base rules. `LARGE_STYLE` adds larger type, spacing and controls. Use [Large mode](../features/THEMES.md#large-mode) to preview both sizes. See the [interaction gaps](../KNOWN_ISSUES.md#theme-and-control-feedback) before reusing button colors.

These are code-observed layout mechanisms. They do not establish a verified support matrix across DPI scales, multi-monitor transitions or screen readers.

Use Segoe UI from the shared stylesheet. The base size is 13 px in compact and 15 px in Large. Catalog controls, headings and row content have their own overrides. Keep paired actions in reading order, use the existing layout helpers, and preserve complete accessible labels when visible text elides.

## Verification

[SchemeTests.test_palettes_and_contrast](../../tests/test_color_schemes.py) compares selected palette roles; `test_live_preview` checks existing artwork and late-created labels. [UiTests](../../tests/test_ui.py) includes popup geometry/work-area and table width checks. [FinderTests.test_long_results_wrap_in_both_columns](../../tests/test_finder.py) covers long content.

### Catalog walkthrough

1. In each named preset, move from Help to Settings and from graph to pencil, trash, Favorite and Priority. Leave the row. Check that only the active artwork changes, then returns to rest. Repeat with a filled star, priorities 1 and 10, and a disabled Reference control.
2. Pick a new priority, pick the same value, dismiss the list with Escape and scroll until the control is reused. Check the row identity, saved value and focus after each action.
3. Tab and Shift+Tab with the pointer parked elsewhere. Open each dialog, move focus across a checked mode and an ordinary button, then use Enter, keypad Enter, Cancel and Escape. Verify the action and return focus. Keep popup list dismissal separate from dialog dismissal.
4. Preview all schemes, including a Custom base, then cancel. Repeat in Large mode and near each width threshold. Check icon color, text clipping, hover and pressed states, stable spacing and the two-digit Priority value at 100%, 125%, 150% and 200% Windows scaling.

Record the platform, scale and observed results. These are review steps. Static screenshots cannot establish hover transitions, keyboard restoration or screen-reader support. See [accessibility](ACCESSIBILITY.md) and [open gaps](../KNOWN_ISSUES.md#theme-and-control-feedback).
