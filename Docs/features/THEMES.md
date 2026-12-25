# Themes and custom colors

Settings previews Classic, Light and GitHub Dark. A saved custom palette adds Custom. Ctrl+Shift+C opens the four-color customization dialog.

## Implementation map

| Responsibility | Source and symbols | State |
| --- | --- | --- |
| Named palettes and tokens | [theme.py](../../clickless/theme.py): `SCHEMES`, `PALETTES`, `color`, `stylesheet` | Module active palette |
| Apply and notify | `Theme.apply`, `Theme.changed` | QApplication palette and stylesheet |
| Settings/custom dialogs | [ui.py](../../clickless/ui.py): `practice_dialog`, `customize` | Dialog preview values and previous scheme |
| Persist | [storage.py](../../clickless/storage.py): `save_color_scheme`, `get_colors`, `get_color_scheme` | Metadata |
| Dynamic artwork | [widgets.py](../../clickless/widgets.py): `ThemedIcon`, `set_icon`, `KeyCaps` | Re-rendered icons; paint-time color lookup |

## Behavior

| Given | When | Then |
| --- | --- | --- |
| No saved scheme or custom colors | Launch | Use Light. Large mode defaults off. |
| Settings open | Select preset | Preview across existing widgets without committing the scheme. |
| Preview active | Save | Persist scheme. |
| Preview active | Cancel/close | Restore previous scheme and custom colors. |
| Saved custom palette | Select preset | Keep custom metadata for later reuse. |
| Custom dialog | Reset colors | Preview Classic values; cancellation still restores previous appearance. |
| Saved Midnight Forest or Amethyst | Launch | Fall back to Classic. The saved identifier stays unchanged until a new choice is saved. |
| Unknown scheme or invalid custom data | Launch | Normalize usable values and fall back to Classic as needed. |
| Legacy four-color metadata without scheme ID | Launch | Resolve compatible custom appearance where applicable. |

Custom fields are Background, Text, Accent and Borders. Each maps to several semantic roles in a selected base palette; overriding Accent also selects contrasting primary-button text. This is not arbitrary per-widget styling.

Theme is QApplication-owned, and preview is application-wide. Theme changes update QPalette and the generated stylesheet, emit a signal for cached artwork and affect paint-time `color(role)` calls. A legacy event filter substitutes old custom literals only in custom mode.

## Large mode

Settings places **Large mode** beside the color scheme and arranges automatic practice settings in two columns. `MainWindow.preview_density` updates the live layout and [shared styles](../ui/DESIGN_SYSTEM.md#desktop-layout). Cancel restores the starting size and scheme. Save writes `metadata.large_mode` as `1` or `0` through `Store.save_large_mode`. A missing flag keeps existing profiles compact. Changing only appearance leaves prompt timing and scope intact.

[LargeModeTests](../../tests/test_catalog_layout.py) covers preview, cancellation, restart and independence from practice preferences.

## Extension rules

Use semantic roles and existing shared controls. Add a role consistently to palettes and consuming styles; do not hardcode a preset color in new painting logic. Use `set_icon` for artwork that must refresh. Keep persistence and transient preview separate.

Use the [interaction guide](../ui/DESIGN_SYSTEM.md#interaction-guide) to choose between icon, button and field treatments. The [preset colors](../ui/DESIGN_SYSTEM.md#preset-colors) and [dialog exceptions](../ui/DESIGN_SYSTEM.md#dialog-focus-styling) are maintained there. The [color scheme guide](../ColorSchemes.md) links to both from the README.

## Evidence and repeatable check

[SchemeTests](../../tests/test_color_schemes.py) asserts fresh options, live previews, save/reopen, rejected previews, legacy custom colors, invalid preferences, selected contrast comparisons and round trips. Those comparisons are not a complete accessibility audit.

For an isolated manual check, open Settings, preview multiple schemes, cancel, and compare appearance and stored scheme. Repeat with Save and reopen. Customize colors, switch to a preset, and verify Custom remains available. Inspect late-created labels, icons, keycaps and disabled rows as well as the main background.
