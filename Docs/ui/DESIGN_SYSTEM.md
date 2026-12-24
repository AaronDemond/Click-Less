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
| Keycaps | key_top, key, key_bottom, key_border | KeyCaps and reference expressions |
| Separators and scrolling | border, divider, row_line, scroll_thumb | Panels, table and scrollbars |
| Typography/layout | STYLE_TEMPLATE and local layout values | Headings, muted text and dialog spacing |

These are examples from current role definitions, not an exhaustive list of every palette key. Add or reuse roles consistently across all palettes. For new controls prefer the nearest existing layout instead of inventing a new global spacing standard.

## Theme application and states

Theme.apply updates QApplication palette and stylesheet and emits changed. Paint-time color lookup and ThemedIcon refresh keep current controls aligned with previews. Disabled palette roles are set separately. Custom color compatibility can substitute legacy literals; new components should use roles directly.

Rest/hover/pressed/focus styles are defined in STYLE_TEMPLATE. The startup ButtonFocusStyle suppresses Qt's default button focus rectangle and explicitly draws focus for editor Save/Cancel. Do not assume every custom-painted widget exposes the same focus cue.

See [theme behavior](../features/THEMES.md) for commit/cancel and persistence. UI guidance here does not promise that all custom color combinations meet contrast targets.

## Desktop layout

MainWindow's minimum is 480×400; it chooses an initial size and adapts toolbar columns/widths and table columns on resize. Shortcut editor is a separate dialog with scrolling. Reminder can be dragged/resized and fitted to available screen geometry. Finder caps its size to the current screen's available area, wraps long action/key text and limits its key column relative to viewport width.

Catalog group drag paints `GroupDragOverlay` with the `surface` role and snapshots of each visible group. The lifted header snapshot temporarily sets `QFrame#groupHeader` to `surface` with no border. `CatalogHeader` fills the active sort column with mixed `surface`/`accent` (0.22) and a 3 px accent underline, using DemiBold accent text instead of Qt's sort indicator. Theme.changed repaints the header viewport. Viewport grabs during drag are not a verified high-DPI contract.

These are code-observed layout mechanisms. They do not establish a verified support matrix across DPI scales, multi-monitor transitions or screen readers.

## Verification

[SchemeTests.test_palettes_and_contrast](../../tests/test_color_schemes.py) compares selected palette roles; `test_live_preview` checks existing artwork and late-created labels. [UiTests](../../tests/test_ui.py) includes popup geometry/work-area and table width checks. [FinderTests.test_long_results_wrap_in_both_columns](../../tests/test_finder.py) covers long content.

Manual review should compare keyboard focus, selection, errors, disabled rows, long labels and compact windows in each affected theme. Record actual platform/scale and result; do not infer a full accessibility pass from a rendered screenshot. See [accessibility](ACCESSIBILITY.md).
