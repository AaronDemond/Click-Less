# Accessibility

Current evidence is control-level: accessible names, keyboard handlers, focus policies, wrapping and selected contrast assertions. No completed screen-reader or display-scaling audit is established by this checkout.

## Implemented interaction mechanisms

| Interaction | Observed behavior | Source / evidence |
| --- | --- | --- |
| Editor entry | Opens with application picker focus; Ctrl+F focuses picker | [MainWindow.show_editor/focus_app_search](../../clickless/ui.py) |
| Save/cancel | Alt+S and Alt+C invoke the editor actions. [Enter and keypad Enter](KEYBOARD_SHORTCUTS.md) activate the focused Save or Cancel button. | [MainWindow.build_ui and eventFilter](../../clickless/ui.py) |
| Capture exit | Focus loss/editor close/app switch stops recording | MainWindow eventFilter/editor_closed/tick |
| Finder | Search focus/retries, Up/Down navigation, Escape dismissal | [ShortcutFinder](../../clickless/finder.py); [Finder tests](../../tests/test_finder.py) |
| Reminder | Nonactivating popup avoids taking keyboard focus | [Reminder](../../clickless/ui.py); [test_popup_cannot_accept_keyboard_focus](../../tests/test_ui.py) |
| Row controls | Accessible names refreshed with current action/ID | [ShortcutDelegate](../../clickless/widgets.py) |
| Catalog navigation | The app list accepts focus. The table uses `Qt.NoFocus`. Row controls have their own focus policies. Drag sidebar rows or group headers with the pointer. Escape cancels a drag. | [MainWindow.build_ui and _group_header_event](../../clickless/ui.py) |
| Shortcut type | Enter with the popup closed focuses text for Typed sequence or Reference and starts recording for the other types. | MainWindow.eventFilter |
| Settings, Train now and Passive training | [Dialog Tab order](#dialog-tab-order) and [focus styling](DESIGN_SYSTEM.md#dialog-focus-styling) | [configure_dialog_keyboard](../../clickless/ui.py) |
| Catalog column sort | Clickable header labels with sort-direction tooltips; enable/edit/delete columns are not sortable. Success Rate is sortable only while that column is visible | [CatalogHeader](../../clickless/ui.py), `sort_by_header` |
| Needs Practice tab and window | The fourth catalog tab exposes its scope and count in the accessible name. Success Rate cells keep the full percentage, fraction and description even when the visible text is short. Lifetime and Recent are checkable catalog tabs | [Needs Practice](../features/NEEDS_PRACTICE.md), `needs_practice_window_controls` |
| Icon buttons | Keep an accessible name and tooltip even when [only the artwork changes](DESIGN_SYSTEM.md#interaction-guide). Check keyboard focus after [pointer exit](../KNOWN_ISSUES.md#theme-and-control-feedback). | [icon_button and CatalogIconButton](../../clickless/widgets.py) |
| Long content | ElidingLabel retains full text; Finder wraps columns | [widgets.py](../../clickless/widgets.py), Finder ResultDelegate |
| Chart | Accessible name “Uses per day”; range buttons and textual footer | [DailyChart / UsageDialog](../../clickless/usage_dialog.py) |

## Dialog Tab order

Use [`configure_dialog_keyboard(dialog, *order)`](../../clickless/ui.py) when extending these dialogs. After creating the controls and setting their initial visibility and enabled state, pass them in reading order, including conditional controls and the individual action buttons. The helper links adjacent widgets with `setTabOrder` and focuses the first enabled control. Keep that first enabled control visible. Qt skips hidden and disabled stops during traversal and wraps at the ends.

| Entry point in MainWindow | Forward order, with conditional controls shown |
| --- | --- |
| Settings · `practice_dialog` | Color scheme → Large mode → Chance → Interval → Time to respond → Shortcut display → Selection mode → Accuracy window → Recent trial count → Cooldown → Priority strength → Poor-performance strength → Priority weight → Performance weight → Priority share → Performance share → Random share → Pool priority strength → Minimum lifetime attempts → Success threshold (%) → Recent attempt window → Reload installed applications → Clear Times Used → Save → Cancel |
| Train now · `choose_training` | Favorites only → Random app → Choose app → application picker → each shortcut category → Select all categories → Hard mode → Time per shortcut → Start → Cancel |
| Passive training · `choose_practice_apps` | All apps → Choose apps → Favorites → search → application list → Begin → Cancel |

Shift+Tab reverses these paths. Choosing apps in Passive training immediately focuses search. Shift+Tab from search returns to the preceding enabled mode. Begin is the default action and requires a checked application in this mode. With no visible results, `filter_apps` gives the list `Qt.NoFocus`. Tab and Shift+Tab skip it without clearing checked applications. Restoring matches restores `Qt.StrongFocus`. In Train, choosing an app reveals the picker at the next stop. Unavailable favorites and invalid Settings submissions disable their respective controls.

### Adding controls

- Use [`ModeButton`](../../clickless/ui.py) for mutually exclusive choices that each need a Tab stop. It restores `Qt.StrongFocus` on the group after Qt processes focus. Tabbing between options must leave the selected mode unchanged.
- Use [`TrainingCategoryList`](../../clickless/ui.py) when each checkbox needs a stop. Its `focusInEvent` chooses the first or last row by entry direction. `focusNextPrevChild` moves one row or hands traversal back to Qt at either boundary. Keep `NoSelection` so row selection does not obscure the checkbox cue. Use a plain `QListWidget` for a single stop with arrow navigation, as in Passive training.
- The helper assigns nonrepeating Return and keypad Enter shortcuts with `Qt.WidgetShortcut` to buttons, checkboxes and checkable lists. It calls `click()` or toggles the current visible item. Only pass lists intended for this behavior, since the helper also installs [`CheckListDelegate`](../../clickless/widgets.py). Leave text, numeric and combo input to Qt. Preserve dialog rejection on Escape and Cancel.
- Keep preview and persistence in the dialog owner. Cancel restores Settings previews and discards draft choices. Begin and Start should start a session only after acceptance and the existing eligibility checks.

### Checking a change

Walk both directions from the first stop through wraparound. Repeat with unavailable favorites, invalid Settings input, no search matches and a changed application. Try one category and several, including a row below the fold. Verify that Enter affects only the focused control, Escape closes an open picker before dismissing the dialog, and dismissal returns focus to a usable control. Check the [visual states](DESIGN_SYSTEM.md#dialog-focus-styling) while moving through the form.

See [Settings keyboard tests](../../tests/test_manual_settings.py) for traversal, preview and validation, and [practice dialog tests](../../tests/test_practice_dialog.py) for mode groups, category boundaries, list refresh and session actions. Those Settings keyboard tests still use the tab order from before Adaptive Selection and the Times Used controls; see [known issues](../KNOWN_ISSUES.md#adaptive-selection-v1). Follow [test approval rules](../testing/CONVENTIONS.md). These tests do not establish native Windows focus restoration. Qt skips hidden Adaptive Selection fields, including recent trial count while the window is lifetime and the knobs that belong to an unselected mode.

## Limits

An accessible name alone does not verify screen-reader role/value announcements. DailyChart's per-point detail is driven by mouse hover; a keyboard-equivalent point-navigation contract is not established. Catalog group reorder is the same: there is no keyboard command to move a group, and `GroupDragOverlay` is mouse-transparent with no accessible name. Reminder's nonfocus behavior helps keep typing in the target app but is not evidence that all its actions are accessible through assistive technology.

Theme tests compare selected role pairs and rendering changes. They do not certify every state, custom palette or OS high-contrast setting. Main-window sizing and popup clamping likewise do not certify all DPI configurations.

## Manual review recipe

Use synthetic catalog data. Record Windows version, scaling, input device and assistive software. Walk the sidebar, catalog tabs, footer, editor, row actions, Finder, Settings and chart using keyboard only; inspect tab/reverse-tab order, focus visibility and exit behavior. Check that recycled rows announce the current action and that modal rejection returns focus somewhere usable. Confirm that application groups cannot be reordered from the keyboard, that Escape cancels a drag, and that sortable headers remain reachable with a pointing device.

Repeat long labels and compact layouts at the scales under review. Test empty results, disabled reference controls and validation feedback. For screen readers, verify names, roles, values and changes rather than relying on visual labels.

These are unexecuted review steps. Keep suspected accessibility gaps separate from reproduced defects; use [KNOWN_ISSUES](../KNOWN_ISSUES.md) for the current evidence limits and [testing conventions](../testing/CONVENTIONS.md) for approval requirements.
