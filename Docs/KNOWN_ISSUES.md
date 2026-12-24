# Gaps, disagreements and verification limits

This page separates source-supported limitations and documentation disagreements from unverified runtime behavior. It is not a list of reproduced failures, and no issue IDs, affected-version history or accepted resolutions are inferred.

## Legacy tables: handoff wording versus migration

**Prose:** [SHORTCUTMASTER_HANDOFF.md](../SHORTCUTMASTER_HANDOFF.md) says legacy Insights tables/metadata are inert and no tracking subsystem reads or updates them.

**Code:** [Store._reset_usage](../shortcutmaster/storage.py), called under the daily-usage migration marker, can clear daily_usage, reset habits counts and reset archived retired_shortcuts totals. Runtime Insights/recommendation tracking is absent, but “inert” is too broad if interpreted to include migration cleanup.

**Evidence:** [UsageGraphTests.test_same_day_uses_accumulate_and_survive_restart](../tests/test_usage_graph.py) constructs a legacy daily_usage table and asserts one-time reset/reopen behavior. Other legacy branches are not all established by that single test.

The baseline documents this exception without rewriting the root handoff or inventing a policy for legacy-data retention.

## Search shutdown lifecycle

**Resolved for window-owned search cancel:** [MainWindow.closeEvent](../shortcutmaster/ui.py) now calls `cancel_search()` before closing Finder and tearing down other services. That stops the main window's debounce and poll timers, sets its cancellation Event when a future is pending, and drops the pending reference. Closing the main window still closes Finder, whose [hideEvent](../shortcutmaster/finder.py) cancels Finder search and focus retries.

**Evidence:** [UiTests.test_close_cancels_in_flight_main_table_search](../tests/test_ui.py) asserts an in-flight table search is cancelled on close. `test_close_still_cancels_finder_search` asserts Finder cleanup still runs. `test_close_during_search_debounce_stops_delay`, `test_close_with_no_active_search` and `test_late_finish_search_after_close_keeps_filter` cover debounce, idle close and a leftover poll callback.

**Remaining:** The module-level [search.worker](../shortcutmaster/search.py) still has no explicit shutdown in that close path. Cancellation remains cooperative and does not interrupt an already-running ONNX call. Hide-to-tray does not cancel main-table search. These assertions do not measure process lifetime or prove the executor has stopped. Interpreter/executor cleanup is not an application-level shutdown contract.

## Discovery/version reconciliation coverage

[Store.merge_discovered_apps](../shortcutmaster/storage.py) combines conflicting practice shortcuts' lifetime and daily usage under the preferred shortcut, retaining its settings and import ownership, then runs practice-duplicate cleanup. [MergeDuplicateCleanupTests](../tests/test_merge_duplicate_cleanup.py) covers the current practice-only collapse, Reference exemption, related-app merge and cleanup winner. [AppVersionMergeTests.test_action_match_wins_over_different_key_match](../tests/test_app_version_merge.py) matches the current action-before-keys recipient order. The earlier Reference-collision and legacy same-action recipient tests were removed from that file. [ImportTests.test_finder_only_rows_reserve_recognizable_keys](../tests/test_import.py) still expects a saved Reference row to reserve recognizable practice keys. Native identity detection, executable metadata and launcher/alias reconciliation are not fully covered by these tests.

The scanner is also not a complete metadata refresh: [on_discovered](../shortcutmaster/ui.py) skips results without new IDs. Whether same-ID metadata changes should refresh is an open behavior question, not a defect established by a failing check. Old retired archives have no recovery UI and are not replayed. Daily history deleted by earlier conflict handling cannot be reconstructed by the new transfer path.

Native discovery still needs separate Windows validation. See [applications](features/APPLICATIONS.md).

## Accessibility and native input verification

Existing tests establish selected focus, naming, layout, wrapping and palette behavior. They do not establish a completed screen-reader, all-DPI, OS high-contrast or global-hotkey-conflict audit. Chart per-point detail is mouse-hover-driven; keyboard-equivalent point exploration is not established.

Offscreen UI fixtures disable monitoring/discovery. Direct matcher/interception assertions do not prove the full Windows hook's behavior for every modifier/layout or elevated target. See [accessibility](ui/ACCESSIBILITY.md) and [event handling](patterns/EVENT_HANDLING.md).

## Error recovery is not uniform

Editor save and import paths catch selected errors, and priority/favorite restore controls. Other Store callers do not all expose the same recovery behavior. Settings parsing is not comprehensive schema validation. No common logging/redaction or database-repair service is established.

This is a boundary description, not evidence of observed data loss. Future changes should test their actual error path rather than borrow guarantees from another handler. See [error handling](patterns/ERROR_HANDLING.md).

## README color-guide navigation

README refers to Docs/ColorSchemes.md. The engineering layout places palette/control guidance in [DESIGN_SYSTEM](ui/DESIGN_SYSTEM.md) and behavior in [THEMES](features/THEMES.md). [ColorSchemes.md](ColorSchemes.md) now serves as a compatibility entry point, preserving the existing root link without duplicating guidance.

## Recording a confirmed issue

When a reproducible defect is established, record starting conditions, smallest reproduction, expected contract, actual result, affected environment, impact and a resolution check. Link an issue tracker if one owns the details. Keep suspected causes separate from confirmed findings and remove resolved entries from the active list only after verification.
