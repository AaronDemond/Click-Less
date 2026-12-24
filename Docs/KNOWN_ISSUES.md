# Gaps, disagreements and verification limits

This page separates source-supported limitations and documentation disagreements from unverified runtime behavior. It is not a list of reproduced failures, and no issue IDs, affected-version history or accepted resolutions are inferred.

## Backup totals do not restore daily history

**Observed:** [format_backup/parse_backup](../shortcutmaster/backup.py) preserve each Shortcut's total uses but do not serialize Store's daily usage table. [usage_history](../shortcutmaster/storage.py) reads dated records independently.

**Implication:** A restored shortcut can show a positive total and an empty daily graph. README's promise to preserve usage counts applies to totals, not a full usage timeline. Whether a future backup version should include daily history is unresolved.

**Coverage:** No backup-specific assertions were found. Future validation should separately compare total fields, daily history, duplicate-only restore, malformed payload rejection and cross-app rollback. See [backup contract](features/BACKUP_RESTORE.md).

## Legacy tables: handoff wording versus migration

**Prose:** [SHORTCUTMASTER_HANDOFF.md](../SHORTCUTMASTER_HANDOFF.md) says legacy Insights tables/metadata are inert and no tracking subsystem reads or updates them.

**Code:** [Store._reset_usage](../shortcutmaster/storage.py), called under the daily-usage migration marker, can clear daily_usage, reset habits counts and reset archived retired_shortcuts totals. Runtime Insights/recommendation tracking is absent, but “inert” is too broad if interpreted to include migration cleanup.

**Evidence:** [UsageGraphTests.test_same_day_uses_accumulate_and_survive_restart](../tests/test_usage_graph.py) constructs a legacy daily_usage table and asserts one-time reset/reopen behavior. Other legacy branches are not all established by that single test.

The baseline documents this exception without rewriting the root handoff or inventing a policy for legacy-data retention.

## Search shutdown lifecycle

**Observed:** [ShortcutFinder.hideEvent](../shortcutmaster/finder.py) cancels its search and focus retries. [MainWindow.closeEvent](../shortcutmaster/ui.py) does not explicitly cancel its inherited search timers/future. The module-level [search.worker](../shortcutmaster/search.py) has no explicit shutdown in that close path.

**Unknown:** This source observation does not demonstrate a user-visible stale callback, delayed exit or hang. No dedicated main-window-close-during-search assertion was identified. Interpreter/executor cleanup is not an application-level cancellation contract.

**Resolution check:** Under an approved focused change, use a controlled pending future and close the main window; observe callback/timer behavior and process lifetime. Do not claim Finder scope-change tests cover shutdown.

## Discovery/version reconciliation coverage

[Store.merge_discovered_apps](../shortcutmaster/storage.py) combines conflicting practice shortcuts' lifetime and daily usage under the preferred shortcut, retaining its settings and import ownership, then runs practice-duplicate cleanup. [MergeDuplicateCleanupTests](../tests/test_merge_duplicate_cleanup.py) covers the current practice-only collapse, Reference exemption, related-app merge and cleanup winner. [AppVersionMergeTests](../tests/test_app_version_merge.py) still contains earlier action-first and Reference-collision assertions. Those older tests were not re-run as part of the documentation update. Native identity detection, executable metadata and launcher/alias reconciliation are not fully covered by these tests.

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
