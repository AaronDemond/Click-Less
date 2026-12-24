# Themes and custom colors

Settings previews Classic, Light, Midnight Forest, Amethyst and GitHub Dark. A saved custom palette adds Custom. Ctrl+Shift+C opens the four-color customization dialog.

## Implementation map

| Responsibility | Source and symbols | State |
| --- | --- | --- |
| Named palettes and tokens | [theme.py](../../shortcutmaster/theme.py): `SCHEMES`, `PALETTES`, `color`, `stylesheet` | Module active palette |
| Apply and notify | `Theme.apply`, `Theme.changed` | QApplication palette and stylesheet |
| Settings/custom dialogs | [ui.py](../../shortcutmaster/ui.py): `practice_dialog`, `customize` | Dialog preview values and previous scheme |
| Persist | [storage.py](../../shortcutmaster/storage.py): `save_color_scheme`, `get_colors`, `get_color_scheme` | Metadata |
| Dynamic artwork | [widgets.py](../../shortcutmaster/widgets.py): `ThemedIcon`, `set_icon`, `KeyCaps` | Re-rendered icons; paint-time color lookup |

## Behavior

| Given | When | Then |
| --- | --- | --- |
| Fresh preferences | Launch | Use Classic. |
| Settings open | Select preset | Preview across existing widgets without committing the scheme. |
| Preview active | Save | Persist scheme. |
| Preview active | Cancel/close | Restore previous scheme and custom colors. |
| Saved custom palette | Select preset | Keep custom metadata for later reuse. |
| Custom dialog | Reset colors | Preview Classic values; cancellation still restores previous appearance. |
| Unknown scheme or invalid custom data | Launch | Normalize usable values and fall back to Classic as needed. |
| Legacy four-color metadata without scheme ID | Launch | Resolve compatible custom appearance where applicable. |

Custom fields are Background, Text, Accent and Borders. Each maps to several semantic roles in a selected base palette; overriding Accent also selects contrasting primary-button text. This is not arbitrary per-widget styling.

Theme is QApplication-owned, and preview is application-wide. Theme changes update QPalette and the generated stylesheet, emit a signal for cached artwork and affect paint-time `color(role)` calls. A legacy event filter substitutes old custom literals only in custom mode.

## Extension rules

Use semantic roles and existing shared controls. Add a role consistently to palettes and consuming styles; do not hardcode a preset color in new painting logic. Use `set_icon` for artwork that must refresh. Keep persistence and transient preview separate.

The [design system](../ui/DESIGN_SYSTEM.md) owns token/control guidance; this page owns user behavior. [ColorSchemes.md](../ColorSchemes.md) preserves the README's guide link without duplicating those documents.

## Evidence and repeatable check

[SchemeTests](../../tests/test_color_schemes.py) asserts fresh options, live previews, save/reopen, rejected previews, legacy custom colors, invalid preferences, selected contrast comparisons and round trips. Those comparisons are not a complete accessibility audit.

For an isolated manual check, open Settings, preview multiple schemes, cancel, and compare appearance and stored scheme. Repeat with Save and reopen. Customize colors, switch to a preset, and verify Custom remains available. Inspect late-created labels, icons, keycaps and disabled rows as well as the main background.
