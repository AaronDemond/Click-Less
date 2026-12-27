# Gaps, disagreements and verification limits

This page separates source-supported limitations and documentation disagreements from unverified runtime behavior. It is not a list of reproduced failures, and no issue IDs, affected-version history or accepted resolutions are inferred.

## Legacy table cleanup during daily-usage migration

Runtime Insights/recommendation tracking is absent. [Store._reset_usage](../clickless/storage.py), called under the daily-usage migration marker, can still clear daily_usage, reset habits counts and reset archived retired_shortcuts totals.

**Evidence:** [UsageGraphTests.test_same_day_uses_accumulate_and_survive_restart](../tests/test_usage_graph.py) constructs a legacy daily_usage table and asserts one-time reset/reopen behavior. Other legacy branches are not all established by that single test.

This records migration cleanup of leftover tables. It does not invent a policy for long-term legacy-data retention.

## Search shutdown lifecycle

**Resolved for window-owned search cancel:** [MainWindow.closeEvent](../clickless/ui.py) now calls `cancel_search()` before closing Finder and tearing down other services. That stops the main window's debounce and poll timers, sets its cancellation Event when a future is pending, and drops the pending reference. Closing the main window still closes Finder, whose [hideEvent](../clickless/finder.py) cancels Finder search and focus retries.

**Evidence:** [UiTests.test_close_cancels_in_flight_main_table_search](../tests/test_ui.py) asserts an in-flight table search is cancelled on close. `test_close_still_cancels_finder_search` asserts Finder cleanup still runs. `test_close_during_search_debounce_stops_delay`, `test_close_with_no_active_search` and `test_late_finish_search_after_close_keeps_filter` cover debounce, idle close and a leftover poll callback.

**Remaining:** The module-level [search.worker](../clickless/search.py) still has no explicit shutdown in that close path. Cancellation remains cooperative and does not interrupt an already-running ONNX call. Hide-to-tray does not cancel main-table search. These assertions do not measure process lifetime or prove the executor has stopped. Interpreter/executor cleanup is not an application-level shutdown contract.

## Discovery/version reconciliation coverage

[Store.merge_discovered_apps](../clickless/storage.py) combines conflicting practice shortcuts' lifetime and daily usage under the preferred shortcut, retaining its settings and import ownership, then runs practice-duplicate cleanup. [MergeDuplicateCleanupTests](../tests/test_merge_duplicate_cleanup.py) covers the current practice-only collapse, Reference exemption, related-app merge and cleanup winner. [AppVersionMergeTests.test_action_match_wins_over_different_key_match](../tests/test_app_version_merge.py) matches the current action-before-keys recipient order. The earlier Reference-collision and legacy same-action recipient tests were removed from that file. Native identity detection, executable metadata and launcher/alias reconciliation are not fully covered by these tests.

[on_discovered](../clickless/ui.py) refreshes same-ID name, executable spelling and icon path, and treats only a new ID as a new application or version. Names come from registry uninstall records. Shortcut files are not a name source. There is no repeating discovery timer. After version merge, a stored application whose executable file is gone is removed with its shortcuts. [DiscoveryRefreshTests](../tests/test_discovery_refresh.py), [DiscoveryIgnoresShortcutsTests](../tests/test_discovery_ignores_shortcuts.py), [DiscoveryScheduleTests](../tests/test_discovery_ignores_shortcuts.py) and [UninstalledAppTests](../tests/test_uninstalled_apps.py) cover those paths with explicit records or a fake registry. They do not read the live uninstall list or parse live executable version resources. Old retired archives have no recovery UI and are not replayed. Daily history deleted by earlier conflict handling cannot be reconstructed by the new transfer path.

The application and priority dropdowns open under their fields. [ApplicationPickerTests and PriorityDropdownTests](../tests/test_application_picker.py) check that placement offscreen, including that priorities 1 through 10 fit. Those checks do not replace a look at the native Windows popup.

Native discovery still needs separate Windows validation. See [applications](features/APPLICATIONS.md).

[ChangeAppTests](../tests/test_change_app.py) covers **Fix linked app** rename, name-match bind, browse merge, submitted-name retention and discovery name lock against a disposable store. Those checks mock the file picker. They do not prove that Times Used increments after a live browse to the correct executable.

## Training shortcut consumption

**Fixed in source, native verification pending.** Before `81246ae`, answering a Train prompt could also run the command in the target app. For example, Ctrl+S could save the document while earning a point. [MainWindow.arm_prompt](../clickless/ui.py) now reserves the current answer through [PracticeInterception](../clickless/interception.py) in both modes. See the [Train check](features/TRAIN.md#evidence-and-repeatable-check) for a harmless reproduction.

**Regression coverage.** [PromptInterceptionTests](../tests/test_prompt_interception.py) simulates the hook callback for held keys, automatic repeats, extra modifiers, app switches, prompt changes, skip, stop, expiry, overlapping sequences and Escape. [ImportTests.test_dialog_and_editor](../tests/test_import.py) correctly expects the old automatic reservation to clear on entering Train, but its later loop still expects active training answers to pass through. That assertion conflicts with the fix.

**Standalone modifiers.** [WindowsObserver._listen](../clickless/windows.py) detects a solo modifier on release. The hook uses the interception result for usage tracking, but only suppresses release for keys already in `suppressed`. A score alone cannot establish that the target never received the modifier. Native delivery of standalone modifiers remains unverified.

## Grouped catalog checkbox

**Resolved by removing the header checkbox.** At `bc0f859`, the visible-row toggle in **Show all applications** could change saved practice checks in collapsed groups. [CatalogHeader](../clickless/ui.py) now leaves that cell empty. The [footer actions](features/CATALOG.md#navigation-and-selection) intentionally include collapsed groups.

[CatalogLayoutTests.test_blank_grouped_header](../tests/test_catalog_layout.py) clicks the former control location with one group expanded and another collapsed. It verifies that saved checks and group expansion stay unchanged.

## Help and action labels

**Open in source at `bc0f859`.** Open F1 and compare [show_help](../clickless/ui.py) with [Train](features/TRAIN.md). Help says training executes real actions. The ready dialog and interception path reserve the requested answer. Unrelated commands can still reach the target. See [native verification limits](#training-shortcut-consumption).

Help and the [README](../README.md) also direct users to bulk buttons below the table and a two-step practice chooser. Use the [row context menu](features/CATALOG.md#navigation-and-selection) and [single practice dialog](features/AUTOMATIC_PRACTICE.md#eligibility-and-timing). The footer calls automatic practice **Passive training** while the tray and dialog say **automatic practice**. Verify corrections against both entry points and distinguish explicit Reference from the typed-sequence override.

During Train, `choose_training` changes the button to **Stop Training** but leaves the **Train now (Ctrl+T)** tooltip and play icon. Verify that the label, tooltip and icon agree before, during and after a session.

## Theme and control feedback

Compare against the [interaction guide](ui/DESIGN_SYSTEM.md#interaction-guide). These findings come from inspecting the current working tree. Visual reproduction on Windows is pending unless specified.

### Confirmed differences

- **Keyboard focus can disappear on pointer exit.** Tab to Help or a row action, move the pointer onto it and then off it, and try activating it by keyboard. [CatalogIconButton.leaveEvent and ShortcutDelegate.eventFilter](../clickless/widgets.py) call `clearFocus()` without tracking how focus arrived. This also affects Favorite and the closed Priority picker in the delegate. The open picker has a guard. Track keyboard focus separately from pointer feedback so a pointer exit clears hover while keyboard navigation retains its target. Check the actual focus destination after closing a dialog.
- **Some dialog fields use the generic focus rule.** In Light, compare Train → Time per shortcut or Passive training → Choose apps → search with the Train application picker. [The forms](../clickless/ui.py) use `QDoubleSpinBox` and `QLineEdit` respectively. [STYLE_TEMPLATE](../clickless/widgets.py) gives them a 1 px accent edge instead of the 2 px black dialog edge. GitHub Dark has the same width difference. Extend the scoped dialog selectors and corresponding Large padding, keeping the spin box's internal editor free of a second outline.
- **Settings hint stays small in Large mode.** Toggle Large mode in [MainWindow.practice_dialog](../clickless/ui.py). The note beginning “System Wide shortcuts” has a local 10 px override while [LARGE_STYLE](../clickless/widgets.py) raises the base font to 15 px. Review its readability and wrapping at the minimum dialog width. Use the shared muted label styling and density rules to let the hint scale.
- **Light favorite contrast is low at rest.** Inspect a checked star in ordinary and selected rows. [FavoriteBox](../clickless/widgets.py) uses [`favorite`](../clickless/theme.py) against `surface` and `selection`. The calculated contrast is about 2.18∶1 and 1.66∶1 respectively. The blue hover stroke does not help at rest. Evaluate a darker gold or a contrasting resting outline while preserving the filled and hollow shapes.
- **Custom has no preset icon treatment.** Compare a named scheme with a Custom palette derived from it. `uses_icon_highlight` and `SCHEME_CONTROLS` in [widgets.py](../clickless/widgets.py) exclude Custom. Its icons use the legacy path, including the rectangular Favorite focus cue. The three named presets were the requested scope. Agree on a contrast-safe Custom highlight role before extending the behavior.
- **Settings Save ignores the custom accent.** In a Custom preview, change Accent and compare Settings Save with editor Save. [STYLE_TEMPLATE](../clickless/widgets.py) explicitly takes the former's fill and hover colors from Light. The blue button is intentional in the named schemes. Whether Custom should follow its own primary roles remains open.

### Verification gaps

- **Stale hover expectations.** [test_classic_hover_running](../tests/test_practice_dialog.py) expects `hover` fill on Classic's outlined actions, which now keep transparent backgrounds. [test_theme_switch_preserves_hover_and_checkbox](../tests/test_square_corners.py) paints a Help button style primitive directly, bypassing `CatalogIconButton.paintEvent`. Neither assertion verifies the final icon. Future checks should inspect the rendered widget, stroke, size and transparent surrounding area before and after pointer exit. No test failure is claimed here.
- **Editor Cancel coverage.** [MainWindow.eventFilter](../clickless/ui.py) now handles Return and keypad Enter on Cancel. [test_cancel_discards_edits](../tests/test_ui.py) clicks Cancel with the mouse. Verify keyboard rejection of a changed draft in Add and Edit, including focus after dismissal.
- **Pointer and scale checks remain open.** Earlier reports described a lingering action or Priority edge when moving to Favorite. Leave handling and editor cleanup exist in source. Repeat the [catalog walkthrough](ui/DESIGN_SYSTEM.md#verification) on Windows before marking the reports resolved. Include a live theme switch on a highlighted icon, mixed-DPI displays, and the return from Settings, Help and row dialogs.

## Catalog test mismatches

**Open at `bc0f859`, identified by inspection.** [UiTests.test_action_search_by_meaning](../tests/test_ui.py) accesses the removed `search_type` combo. The current toggle is `search_action`. Update the fixture before treating this check as evidence of current behavior.

## Accessibility and native input verification

Existing tests establish selected focus, naming, layout, wrapping and palette behavior. They do not establish a completed screen-reader, all-DPI, OS high-contrast or global-hotkey-conflict audit. Chart per-point detail is mouse-hover-driven; keyboard-equivalent point exploration is not established. [Sidebar drag coverage](features/CATALOG.md#table-order) includes persistence and Escape. Reordering still requires a pointer. Check group-header drag and column sort separately.

Offscreen UI fixtures disable monitoring/discovery. Direct matcher/interception assertions do not prove the full Windows hook's behavior for every modifier/layout or elevated target. See [accessibility](ui/ACCESSIBILITY.md) and [event handling](patterns/EVENT_HANDLING.md).

## Text-field usage detection

**Open limitation, native verification pending.** Win32 `GetGUIThreadInfo` missed Firefox's URL bar because that field is `MozillaWindowClass` with no Win32 caret. [WindowsObserver.text_input_focused](../clickless/windows.py) now always also asks UI Automation for the focused element. A live sample during that change saw the URL bar as a writable `urlbar-input` ComboBox. If both detectors are unsure, Times Used keeps ordinary matching. Custom editors that expose neither a Win32 text-field signal nor a UI Automation text-input element can still increment Times Used for typeable shortcuts.

[TextFieldUsageTests](../tests/test_text_field_usage.py) stubs the counting rules and mocks Win32/UI Automation results for the dual-detector cases. Those assertions do not prove that every live Notepad, browser or Electron field is detected. See [usage tracking](features/USAGE_TRACKING.md) and [0006](decisions/0006-ignore-text-field-typing-in-times-used.md).

## Score V1 recall scoring

These findings come from a read-only review of commit `7e1f684`. They are recorded for later handling. No fix or live Windows verification is claimed here.

### Confirmed code-audit findings

- **A failed trial write is silent and can record the wrong outcome later.** [MainWindow.record_score_outcome](../clickless/ui.py) catches `ValueError` and `sqlite3.Error` and returns without setting `recorded`. If two eligible prompts start in the same Unix millisecond, or the shortcut is already gone, the first insert can fail while the prompt still completes. A later timeout can then store `fail` instead of the original result, or store nothing.
- **Trial IDs can collide.** [MainWindow.begin_score_prompt](../clickless/ui.py) uses `int(time.time()*1000)` as the `practice_trials` primary key. Two prompts can share a millisecond, and a clock step backward can reuse an old ID. The insert then fails through the silent write path above.
- **A version merge can drop an in-flight trial.** [MainWindow.on_discovered](../clickless/ui.py) settles a prompt only when the app is about to be removed. If merge deletes the pending shortcut as a practice duplicate, [Store.record_trial](../clickless/storage.py) then fails because that shortcut ID is gone.
- **Undo of a merge-only restore can miss the pending-prompt rule.** [MainWindow.undo_import](../clickless/ui.py) scores a pending prompt only if its shortcut ID is in `imported_ids`. A restore that only merged trials onto an existing shortcut adds no imported shortcut IDs. If that existing shortcut is the pending prompt, undo can delete the imported trials first; `after_removal` then sees the shortcut still present and does not apply the undo scoring rule.

### Unverified checks

- Hover-marker behavior has no dedicated tests yet.
- Existing backup tests still describe v2 exports and were not re-run in the Score V1 review.
- Native prompt timing, reveal, and close-during-prompt were not rechecked on Windows in that review.

### UI consistency problems

- **The score dialog ignores Large mode type size.** [ScoreDialog.show_score](../clickless/score_dialog.py) hardcodes `font-size: 42px`. Other dialogs scale through `LARGE_STYLE`.
- **The usage popup still says “Train recall”.** [UsageDialog](../clickless/usage_dialog.py) labels the per-shortcut Train score `Train recall`, while the overall dialog says `Training Recall`.
- **The hover marker is mouse-only.** The Passive and Training boxes are not in the Tab order, so keyboard users cannot place the bar marker.
- **Score colors and the marker bypass theme roles.** Rating colors and the black/white marker are hardcoded. Custom and high-contrast themes cannot restyle them.

Live Windows checks for Large mode, narrow title-bar layout, and hover/focus on the score boxes were not run in the Score V1 review.

## Adaptive Selection V1

These findings come from the Adaptive Selection implementation and the focused tests written for it. Native Windows review of live prompt order was not run.

### Confirmed documentation and test gaps

- **Older Trainer tests still describe priority-only selection.** [TrainerTests.test_automatic_practice_uses_priority](../tests/test_core.py) expects weights `[1, 3.25]`. [test_training_weights_repeats_and_skip](../tests/test_core.py) expects the old Train repeat reduction. Current selection uses [Adaptive Selection](features/ADAPTIVE_SELECTION.md).
- **Settings keyboard tests still use the old tab order.** [ManualSettingsTests](../tests/test_manual_settings.py) walks Color scheme through Shortcut display, Reload, Save and Cancel. The current dialog also includes Adaptive Selection fields and Clear Times Used. See [dialog Tab order](ui/ACCESSIBILITY.md#dialog-tab-order).
- **`get_settings` does not fill Adaptive Selection defaults.** [Store.get_settings](../clickless/storage.py) still returns only the older practice defaults. [selection_settings](../clickless/selection.py) fills missing or invalid selection keys when Settings opens or Trainer chooses.
- **Cooldown history keeps 1,000 IDs.** The spec asked for enough history for the maximum cooldown of 100. The implementation stores 1,000 IDs so ineligible history entries can be skipped.
- **Unused `priority_weight` remains.** [trainer.py](../clickless/trainer.py) still defines the old helper. Selection no longer calls it.

### Unverified checks

- Live Passive and Train sessions on Windows were not used to watch Adaptive Selection order.
- The longer Settings form was not reviewed in Large mode or with a native Tab walk.
- A failed cooldown-history write has no dedicated recovery message.

## Needs Practice V1

The fourth catalog tab, Success Rate column, Lifetime/Recent choice and Settings thresholds are in source. No dedicated Needs Practice test file exists yet. Native Windows review of tab wrapping, empty-state height, Large mode and the Success Rate column has not been done. An offscreen source launch is not a passing suite. See [Needs Practice](features/NEEDS_PRACTICE.md).

## Error recovery is not uniform

Editor save and import paths catch selected errors. Practice enable/disable, priority, and favorite restore their controls after a failed save. Other Store callers, including deletion and settings saves, do not all expose the same recovery behavior. Settings parsing is not comprehensive schema validation. No common logging/redaction or database-repair service is established.

This is a boundary description, not evidence of observed data loss. Future changes should test their actual error path rather than borrow guarantees from another handler. See [error handling](patterns/ERROR_HANDLING.md).

## Markdown import destination tests lag the heading-only UI

Ordinary Markdown import no longer shows a destination application list. Each table goes to the application named by a `# appname` heading followed by one blank line. Tables that lack that layout are skipped. A reported defect of the previous picker was that selecting more than one application copied the same rows into every selected app.

**Evidence:** [import_markdown](../clickless/ui.py) and [resolve_destination](../clickless/markdown_import.py) implement heading-only routing. [ImportTests](../tests/test_import.py) still includes destination-checklist helpers and cases such as `test_unheaded_table_imports_into_every_checked_app` and `test_unchecking_skips_a_headed_table_and_multi_app_commit_keeps_batches`. Those tests describe the removed picker. Heading-only dialog tests for the current UI were not rewritten after the picker was removed, so this page does not treat the routing change as a passing run.

## README color-guide navigation

README refers to Docs/ColorSchemes.md. The engineering layout places palette/control guidance in [DESIGN_SYSTEM](ui/DESIGN_SYSTEM.md) and behavior in [THEMES](features/THEMES.md). [ColorSchemes.md](ColorSchemes.md) now serves as a compatibility entry point, preserving the existing root link without duplicating guidance.

## Recording a confirmed issue

When a reproducible defect is established, record starting conditions, smallest reproduction, expected contract, actual result, affected environment, impact and a resolution check. Link an issue tracker if one owns the details. Keep suspected causes separate from confirmed findings and remove resolved entries from the active list only after verification.

## Stale .venv

`activate.bat` still has a stale `VIRTUAL_ENV` of `C:\Users\aaron\OneDrive\Desktop\.venv`. Calling `python.exe` directly is fine. Activating the venv can put the wrong `Scripts` folder on `PATH`.