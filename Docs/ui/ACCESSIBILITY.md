# Accessibility

Current evidence is control-level: accessible names, keyboard handlers, focus policies, wrapping and selected contrast assertions. No completed screen-reader or display-scaling audit is established by this checkout.

## Implemented interaction mechanisms

| Interaction | Observed behavior | Source / evidence |
| --- | --- | --- |
| Editor entry | Opens with application picker focus; Ctrl+F focuses picker | [MainWindow.show_editor/focus_app_search](../../clickless/ui.py) |
| Save/cancel | Alt+S/Alt+C; explicit Enter handling on focused Save | MainWindow build_ui/eventFilter; [ButtonFocusStyle](../../clickless/__main__.py) |
| Capture exit | Focus loss/editor close/app switch stops recording | MainWindow eventFilter/editor_closed/tick |
| Finder | Search focus/retries, Up/Down navigation, Escape dismissal | [ShortcutFinder](../../clickless/finder.py); [Finder tests](../../tests/test_finder.py) |
| Reminder | Nonactivating popup avoids taking keyboard focus | [Reminder](../../clickless/ui.py); [test_popup_cannot_accept_keyboard_focus](../../tests/test_ui.py) |
| Row controls | Accessible names refreshed with current action/ID | [ShortcutDelegate](../../clickless/widgets.py) |
| Catalog navigation | The app list accepts focus. The table uses `Qt.NoFocus`. Row controls have their own focus policies. Drag sidebar rows or group headers with the pointer. Escape cancels a drag. | [MainWindow.build_ui and _group_header_event](../../clickless/ui.py) |
| Shortcut type | Enter with the popup closed focuses text for Typed sequence or Reference and starts recording for the other types. | MainWindow.eventFilter |
| Passive training | Choose apps focuses search. Begin is the default and requires a checked app in that mode. | MainWindow.choose_practice_apps |
| Catalog column sort | Clickable header labels with sort-direction tooltips; enable/edit/delete columns are not sortable | [CatalogHeader](../../clickless/ui.py), `sort_by_header` |
| Icon buttons | Tooltip and accessible name supplied | widgets.icon_button |
| Long content | ElidingLabel retains full text; Finder wraps columns | [widgets.py](../../clickless/widgets.py), Finder ResultDelegate |
| Chart | Accessible name “Uses per day”; range buttons and textual footer | [DailyChart / UsageDialog](../../clickless/usage_dialog.py) |

## Limits

An accessible name alone does not verify screen-reader role/value announcements. DailyChart's per-point detail is driven by mouse hover; a keyboard-equivalent point-navigation contract is not established. Catalog group reorder is the same: there is no keyboard command to move a group, and `GroupDragOverlay` is mouse-transparent with no accessible name. Reminder's nonfocus behavior helps keep typing in the target app but is not evidence that all its actions are accessible through assistive technology.

Theme tests compare selected role pairs and rendering changes. They do not certify every state, custom palette or OS high-contrast setting. Main-window sizing and popup clamping likewise do not certify all DPI configurations.

## Manual review recipe

Use synthetic catalog data. Record Windows version, scaling, input device and assistive software. Walk the sidebar, catalog tabs, footer, editor, row actions, Finder, Settings and chart using keyboard only; inspect tab/reverse-tab order, focus visibility and exit behavior. Check that recycled rows announce the current action and that modal rejection returns focus somewhere usable. Confirm that application groups cannot be reordered from the keyboard, that Escape cancels a drag, and that sortable headers remain reachable with a pointing device.

Repeat long labels and compact layouts at the scales under review. Test empty results, disabled reference controls and validation feedback. For screen readers, verify names, roles, values and changes rather than relying on visual labels.

These are unexecuted review steps. Keep suspected accessibility gaps separate from reproduced defects; use [KNOWN_ISSUES](../KNOWN_ISSUES.md) for the current evidence limits and [testing conventions](../testing/CONVENTIONS.md) for approval requirements.
