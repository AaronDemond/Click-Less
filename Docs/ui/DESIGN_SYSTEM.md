# Design system

**Source of truth:** [theme.py](../../clickless/theme.py) defines SCHEMES, PALETTES, role lookup and palette application. [widgets.py](../../clickless/widgets.py) defines STYLE_TEMPLATE and shared painted controls. These are canonical implementations; the project does not expose a separate complete spacing/typography token library.

## Visual roles

| Purpose | Existing roles / mechanism | Example |
| --- | --- | --- |
| App/window surfaces | window, window_mid, window_end, surface, panel, raised | Main window and dialog panels |
| Text hierarchy | text, muted, emphasis, disabled, error | Labels, shortcut emphasis, error feedback |
| Primary action | primary, primary_hover, primary_border, on_primary | Primary buttons via objectName/style |
| Focus | `accent` for ordinary fields, `focus` for editor actions, `dialog_focus` for [specific dialog controls](#dialog-focus-styling) | STYLE_TEMPLATE, CheckListDelegate and ButtonFocusStyle |
| Selection | selection / QPalette.Highlight, text / HighlightedText | Table/Finder selection |
| Keycaps | key_top, key, key_bottom, key_border | KeycapLayout in the catalog, editor, reminder and Finder |
| Favorite and passive practice | favorite, passive, passive_hover, white | Checked star, Passive training and Begin |
| Separators and scrolling | border, divider, row_line, scroll_thumb | Panels, table and scrollbars |
| Typography/layout | STYLE_TEMPLATE and local layout values | Headings, muted text and dialog spacing |

These are examples from current role definitions, not an exhaustive list of every palette key. Add or reuse roles consistently across all palettes. For new controls prefer the nearest existing layout instead of inventing a new global spacing standard.

## Theme application and states

Theme.apply updates QApplication palette and stylesheet and emits changed. Paint-time color lookup and ThemedIcon refresh keep current controls aligned with previews. Disabled palette roles are set separately. Custom color compatibility can substitute legacy literals; new components should use roles directly.

Rest/hover/pressed/focus styles are defined in STYLE_TEMPLATE. The startup ButtonFocusStyle suppresses Qt's default button focus rectangle and explicitly draws focus for editor Save/Cancel. Do not assume every custom-painted widget exposes the same focus cue.

### Dialog focus styling

For Settings, Train now and Passive training, pair the [Tab order](ACCESSIBILITY.md#dialog-tab-order) with these rules in [`STYLE_TEMPLATE`, `LARGE_STYLE` and `CheckListDelegate`](../../clickless/widgets.py). Scope selectors to `settingsDialog`, `trainingDialog` or `practiceDialog`. Use `$dialog_focus` in stylesheets and `color("dialog_focus")` when painting. [The palette](../../clickless/theme.py) supplies Classic orange (`#ff9100`), GitHub Dark blue (`#58a6ff`) and black for Light and Custom. Use `dialog_checked_border` for resting mode buttons and checked Train or Large mode indicators so their borders remain distinct from focus. Keep the editor's [`ButtonFocusStyle`](../../clickless/__main__.py) separate.

| Control | Focus treatment |
| --- | --- |
| Mode buttons and dialog actions, including Cancel | Square 3 px solid border. In Settings the selector targets buttons inside `QDialogButtonBox`. Use `$blue_button_focus` on buttons with a blue fill, currently Settings Save. In GitHub Dark this gives them a white (`#ffffff`) border, including during hover. Green buttons and selected modes keep the blue focus border. Other schemes use their usual dialog focus color. Preserve the selected, hover and pressed fills. |
| Train application picker | Same 3 px border. Other combo boxes, line edits and the time spin box retain the ordinary 1 px `accent` focus border. |
| Large mode and Train checkboxes | Apply a 2 px border to `::indicator:focus` only. Reserve the same border width at rest. Leave the label outside the outline and retain the checked fill and themed check mark. |
| Train category rows | Match Favorites only. Share the indicator dimensions, checked fill and check artwork. The delegate paints a square 2 px border inside the indicator rectangle on the focused row. Keep the row free of selection highlighting. |
| Passive training application rows | The same delegate draws a 2 px outline outside the smaller indicator. The list retains its normal row selection. |

When increasing a border from 1 to 3 px, reduce padding by 2 px on each side to keep the content aligned. The Train picker shows both sizes. Its vertical and horizontal padding changes from 5 and 10 px to 3 and 8 px, or from 9 and 16 px to 7 and 14 px in Large mode. Check selector specificity in both style blocks.

Compare checked and unchecked indicators with Favorites only. Move focus while hovering the old control, then check disabled controls, long labels, dark and custom colors, and both densities at Windows display scaling. [`test_focus_theme_borders`](../../tests/test_practice_dialog.py) samples the focus color on buttons, checkboxes, lists and the Train picker in each preset. It does not verify exact geometry or contrast.

See [theme behavior](../features/THEMES.md) for commit/cancel and persistence. UI guidance here does not promise that all custom color combinations meet contrast targets.

## Desktop layout

[MainWindow._initial_size](../../clickless/ui.py) centers the window on the primary screen, up to 1672×941 with a 480×400 minimum. `layout_catalog` aligns the sidebar and catalog footers. As width shrinks, Import and Export stack, the search field moves below the tabs and the training controls move below the count. Long app headings elide with a tooltip. The editor scrolls and the reminder remains draggable and resizable.

| Layout rule | Compact | Large mode |
| --- | --- | --- |
| Catalog row height | 36 px | 54 px |
| Stack search and footer actions below this window width | 920 px | 1120 px |
| Narrow sidebar and compact controls below this width | 710 px | 820 px |

`resize_columns` hides Category below 870 px and Times used below 750 px of table viewport width. `reserve_scrollbar_space` keeps the right margin stable when vertical scrolling disappears. `AppSection` adjusts title spacing and accounts for the divider when a section folds. `CatalogHeader` uses bold text on `group`, aligns numeric columns and combines chart, edit and delete under **Actions**. See [catalog sorting](../features/CATALOG.md#table-order).

Long combo lists use Qt's own popup (`combobox-popup: 0`) so the menu starts at the field and extends downward. The shortcut editor's application list shows at most ten rows. The table [PriorityPicker](../../clickless/widgets.py) shows priorities 1 through 10 in one list, with no scrollbar and enough height that the last row is not clipped. See [component catalog](COMPONENT_CATALOG.md).

Use square edges for panels, fields, buttons, focus outlines, checkboxes and the capture frame. Only the shortcut keys inside use rounded corners. On Windows 11, [square_window_frame](../../clickless/__main__.py) requests square native frames on top-level focus changes. [Corner checks](../../tests/test_square_corners.py) exercise control borders, capture, focus and theme changes. Native frames need a Windows check.

`STYLE_TEMPLATE` supplies the base rules. `LARGE_STYLE` adds larger type, spacing and controls. Use [Large mode](../features/THEMES.md#large-mode) to preview both sizes. See the [theme exceptions](../KNOWN_ISSUES.md#theme-and-control-feedback) before reusing button colors.

These are code-observed layout mechanisms. They do not establish a verified support matrix across DPI scales, multi-monitor transitions or screen readers.

## Verification

[SchemeTests.test_palettes_and_contrast](../../tests/test_color_schemes.py) compares selected palette roles; `test_live_preview` checks existing artwork and late-created labels. [UiTests](../../tests/test_ui.py) includes popup geometry/work-area and table width checks. [FinderTests.test_long_results_wrap_in_both_columns](../../tests/test_finder.py) covers long content.

Manual review should compare keyboard focus, selection, errors, disabled rows, long labels and compact windows in each affected theme. Record actual platform/scale and result; do not infer a full accessibility pass from a rendered screenshot. See [accessibility](ACCESSIBILITY.md).
