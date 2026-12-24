# Design system

**Source of truth:** [theme.py](../../clickless/theme.py) defines SCHEMES, PALETTES, role lookup and palette application. [widgets.py](../../clickless/widgets.py) defines STYLE_TEMPLATE and shared painted controls. These are canonical implementations; the project does not expose a separate complete spacing/typography token library.

## Visual roles

| Purpose | Existing roles / mechanism | Example |
| --- | --- | --- |
| App/window surfaces | window, window_mid, window_end, surface, panel, raised | Main window and dialog panels |
| Text hierarchy | text, muted, emphasis, disabled, error | Labels, shortcut emphasis, error feedback |
| Primary action | primary, primary_hover, primary_border, on_primary | Primary buttons via objectName/style |
| Focus | focus plus editor-specific focus painting | Field borders and ButtonFocusStyle |
| Selection | selection / QPalette.Highlight, text / HighlightedText | Table/Finder selection |
| Keycaps | key_top, key, key_bottom, key_border | KeycapLayout in the catalog, editor, reminder and Finder |
| Favorite and passive practice | favorite, passive, passive_hover, white | Checked star, Passive training and Begin |
| Separators and scrolling | border, divider, row_line, scroll_thumb | Panels, table and scrollbars |
| Typography/layout | STYLE_TEMPLATE and local layout values | Headings, muted text and dialog spacing |

These are examples from current role definitions, not an exhaustive list of every palette key. Add or reuse roles consistently across all palettes. For new controls prefer the nearest existing layout instead of inventing a new global spacing standard.

## Theme application and states

Theme.apply updates QApplication palette and stylesheet and emits changed. Paint-time color lookup and ThemedIcon refresh keep current controls aligned with previews. Disabled palette roles are set separately. Custom color compatibility can substitute legacy literals; new components should use roles directly.

Rest/hover/pressed/focus styles are defined in STYLE_TEMPLATE. The startup ButtonFocusStyle suppresses Qt's default button focus rectangle and explicitly draws focus for editor Save/Cancel. Do not assume every custom-painted widget exposes the same focus cue.

See [theme behavior](../features/THEMES.md) for commit/cancel and persistence. UI guidance here does not promise that all custom color combinations meet contrast targets.

## Desktop layout

[MainWindow._initial_size](../../clickless/ui.py) centers the window on the primary screen, up to 1672×941 with a 480×400 minimum. `layout_catalog` aligns the sidebar and catalog footers. As width shrinks, Import and Export stack, the search field moves below the tabs and the training controls move below the count. Long app headings elide with a tooltip. The editor scrolls and the reminder remains draggable and resizable.

| Layout rule | Compact | Large mode |
| --- | --- | --- |
| Catalog row height | 36 px | 54 px |
| Stack search and footer actions below this window width | 920 px | 1120 px |
| Narrow sidebar and compact controls below this width | 710 px | 820 px |

`resize_columns` hides Category below 870 px and Times used below 750 px of table viewport width. `reserve_scrollbar_space` keeps the right margin stable when vertical scrolling disappears. `AppSection` adjusts title spacing and accounts for the divider when a section folds. `CatalogHeader` uses bold text on `group`, aligns numeric columns and combines chart, edit and delete under **Actions**. See [catalog sorting](../features/CATALOG.md#table-order).

Use square edges for panels, fields, buttons, focus outlines, checkboxes and the capture frame. Only the shortcut keys inside use rounded corners. On Windows 11, [square_window_frame](../../clickless/__main__.py) requests square native frames on top-level focus changes. [Corner checks](../../tests/test_square_corners.py) exercise control borders, capture, focus and theme changes. Native frames need a Windows check.

`STYLE_TEMPLATE` supplies the base rules. `LARGE_STYLE` adds larger type, spacing and controls. Use [Large mode](../features/THEMES.md#large-mode) to preview both sizes. See the [theme exceptions](../KNOWN_ISSUES.md#theme-and-control-feedback) before reusing button colors.

These are code-observed layout mechanisms. They do not establish a verified support matrix across DPI scales, multi-monitor transitions or screen readers.

## Verification

[SchemeTests.test_palettes_and_contrast](../../tests/test_color_schemes.py) compares selected palette roles; `test_live_preview` checks existing artwork and late-created labels. [UiTests](../../tests/test_ui.py) includes popup geometry/work-area and table width checks. [FinderTests.test_long_results_wrap_in_both_columns](../../tests/test_finder.py) covers long content.

Manual review should compare keyboard focus, selection, errors, disabled rows, long labels and compact windows in each affected theme. Record actual platform/scale and result; do not infer a full accessibility pass from a rendered screenshot. See [accessibility](ACCESSIBILITY.md).
