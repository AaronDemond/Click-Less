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

## Training shortcut consumption

**Fixed in source, native verification pending.** Before `81246ae`, answering a Train prompt could also run the command in the target app. For example, Ctrl+S could save the document while earning a point. [MainWindow.arm_prompt](../clickless/ui.py) now reserves the current answer through [PracticeInterception](../clickless/interception.py) in both modes. See the [Train check](features/TRAIN.md#evidence-and-repeatable-check) for a harmless reproduction.

**Regression coverage.** [PromptInterceptionTests](../tests/test_prompt_interception.py) simulates the hook callback for held keys, automatic repeats, extra modifiers, app switches, prompt changes, skip, stop, expiry, overlapping sequences and Escape. [ImportTests.test_dialog_and_editor](../tests/test_import.py) correctly expects the old automatic reservation to clear on entering Train, but its later loop still expects active training answers to pass through. That assertion conflicts with the fix.

**Standalone modifiers.** [WindowsObserver._listen](../clickless/windows.py) detects a solo modifier on release. The hook uses the interception result for usage tracking, but only suppresses release for keys already in `suppressed`. A score alone cannot establish that the target never received the modifier. Native delivery of standalone modifiers remains unverified.

## Grouped catalog checkbox

**Open in source at `bc0f859`.** In **Applications → Show all applications**, leave one group collapsed and another expanded, with a practice row in each. The header promises to toggle visible shortcuts. [MainWindow.apply_filter](../clickless/ui.py) collects `visible_practice_ids` before checking grouped expansion. `toggle_group` clears highlighting but leaves that set unchanged. Clicking the header can therefore persist changes to hidden rows. Use an individual row checkbox to limit the change.

To verify a fix, toggle the header after collapsing and reopening a group. Confirm only matching rows in expanded groups change and the header reflects that same set. Keep the broader [footer command](features/CATALOG.md#navigation-and-selection) separate.

## Help and action labels

**Open in source at `bc0f859`.** Open F1 and compare [show_help](../clickless/ui.py) with [Train](features/TRAIN.md). Help says training executes real actions. The ready dialog and interception path reserve the requested answer. Unrelated commands can still reach the target. See [native verification limits](#training-shortcut-consumption).

Help and the [README](../README.md) also direct users to bulk buttons below the table and a two-step practice chooser. Use the [row context menu](features/CATALOG.md#navigation-and-selection) and [single practice dialog](features/AUTOMATIC_PRACTICE.md#eligibility-and-timing). The footer calls automatic practice **Passive training** while the tray and dialog say **automatic practice**. Verify corrections against both entry points and distinguish explicit Reference from the typed-sequence override.

During Train, `choose_training` changes the button to **Stop Training** but leaves the **Train now (Ctrl+T)** tooltip and play icon. Verify that the label, tooltip and icon agree before, during and after a session.

## Theme and control feedback

**Open in source at `bc0f859`.** Choose a dark or custom scheme in Settings. [STYLE_TEMPLATE](../clickless/widgets.py) uses Light palette values for `settingsSave` even when other primary actions follow the preview. Compare Save and its hover state with the editor after changing Accent. The shared `primary`, `primary_hover`, `primary_border` and `on_primary` roles support this check.

In Light, the checked [FavoriteBox](../clickless/widgets.py) uses `#e9a200` against `#ffffff`, approximately 2.18∶1 by relative luminance. Against the selection color `#cfe2ff` the pair is 1.66∶1. These are [palette](../clickless/theme.py) calculations. Check a darker star or contrasting outline in normal and selected rows, retaining the filled versus outlined shapes.

## Catalog test mismatches

**Open at `bc0f859`, identified by inspection.** [UiTests.test_action_search_by_meaning](../tests/test_ui.py) accesses the removed `search_type` combo. The current toggle is `search_action`. Update the fixture before treating this check as evidence of current behavior.

## Accessibility and native input verification

Existing tests establish selected focus, naming, layout, wrapping and palette behavior. They do not establish a completed screen-reader, all-DPI, OS high-contrast or global-hotkey-conflict audit. Chart per-point detail is mouse-hover-driven; keyboard-equivalent point exploration is not established. [Sidebar drag coverage](features/CATALOG.md#table-order) includes persistence and Escape. Reordering still requires a pointer. Check group-header drag and column sort separately.

Offscreen UI fixtures disable monitoring/discovery. Direct matcher/interception assertions do not prove the full Windows hook's behavior for every modifier/layout or elevated target. See [accessibility](ui/ACCESSIBILITY.md) and [event handling](patterns/EVENT_HANDLING.md).

## Error recovery is not uniform

Editor save and import paths catch selected errors. Practice enable/disable, priority, and favorite restore their controls after a failed save. Other Store callers, including deletion and settings saves, do not all expose the same recovery behavior. Settings parsing is not comprehensive schema validation. No common logging/redaction or database-repair service is established.

This is a boundary description, not evidence of observed data loss. Future changes should test their actual error path rather than borrow guarantees from another handler. See [error handling](patterns/ERROR_HANDLING.md).

## Markdown import destination tests lag the heading-only UI

Ordinary Markdown import no longer shows a destination application list. Each table goes to the application named by a `## appname` heading followed by one blank line, or to System Wide when that layout is missing. A reported defect of the previous picker was that selecting more than one application copied the same rows into every selected app.

**Evidence:** [import_markdown](../clickless/ui.py) and [resolve_destination](../clickless/markdown_import.py) implement heading-only routing. [ImportTests](../tests/test_import.py) still includes destination-checklist helpers and cases such as `test_unheaded_table_imports_into_every_checked_app` and `test_unchecking_skips_a_headed_table_and_multi_app_commit_keeps_batches`. Those tests describe the removed picker. Heading-only dialog tests for the current UI were not rewritten after the picker was removed, so this page does not treat the routing change as a passing run.

## README color-guide navigation

README refers to Docs/ColorSchemes.md. The engineering layout places palette/control guidance in [DESIGN_SYSTEM](ui/DESIGN_SYSTEM.md) and behavior in [THEMES](features/THEMES.md). [ColorSchemes.md](ColorSchemes.md) now serves as a compatibility entry point, preserving the existing root link without duplicating guidance.

## Recording a confirmed issue

When a reproducible defect is established, record starting conditions, smallest reproduction, expected contract, actual result, affected environment, impact and a resolution check. Link an issue tracker if one owns the details. Keep suspected causes separate from confirmed findings and remove resolved entries from the active list only after verification.

## Stale .venv

`activate.bat` still has a stale `VIRTUAL_ENV` of `C:\Users\aaron\OneDrive\Desktop\.venv`. Calling `python.exe` directly is fine. Activating the venv can put the wrong `Scripts` folder on `PATH`.