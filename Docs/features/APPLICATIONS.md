# Applications and discovery

Application records provide names, executable paths and aliases used to scope practice, usage and Finder. Discovery populates the picker; Browse lets the user select an executable directly.

## Implementation map

| Responsibility | Source and symbols | State / effects |
| --- | --- | --- |
| Scan installed apps | [windows.py](../../shortcutmaster/windows.py): `discover_applications` | Reads Windows registry, Start Menu shortcuts and executable metadata; invokes a hidden PowerShell scan. |
| Identity and versions | `app_from_path`, `product_version`, `executable_version` | Path-derived IDs and version/product identity; does not launch discovered apps. |
| Schedule and apply | [ui.py](../../shortcutmaster/ui.py): `discover_apps`, `on_discovered`, `browse_app` | Daemon scan, Bridge delivery, UI-side persistence and refresh. |
| Reconcile | [storage.py](../../shortcutmaster/storage.py): `merge_discovered_apps`, `_related_apps` | Merges app records, aliases, shortcut ownership and saved practice selections. |

## Behavior

Discovery runs initially and every 90 seconds while enabled. A `discovering` flag prevents overlap. It reads App Paths and uninstall entries in user/machine registry views, resolves Start Menu links, filters installer/helper executables, and adds known Windows applications when available. The Start Menu subprocess has a 25-second timeout. Scan failures handled by these paths yield partial or empty results.

`app_from_path` normalizes and expands a supplied path, then derives a stable ID from it. Runtime matching checks the recorded executable and aliases with normalized absolute-path comparison. It does not select an application solely by its display name.

The UI skips scan updates when IDs have not changed or no newly discovered IDs are present. Consequently, discovery is not a general metadata refresh for every existing record.

## Merge boundaries

Related same-name launcher/client paths can merge when their installation relationship matches. Same-name unrelated installations must not be merged merely for sharing a name. Version identity uses package-family, versioned-directory or product metadata where available; preferred candidates rank installed executables and versions.

Merging moves shortcuts, categories and import membership to the retained app and remaps saved practice selections. Non-version merges with conflicts are skipped. In a recognized version merge, `_shortcut_conflicts` selects one newer recipient per older shortcut: exact case-sensitive action first, otherwise canonical keys (including recognizable Reference expressions). Among legacy duplicate actions, matching keys win, then the earliest recipient row ID.

`_merge_shortcut_usage` adds lifetime totals independently of daily history and combines daily counts by date. The newer shortcut keeps its ID and every non-usage field, including favorite, priority, keys, action, category and practice settings. Older-only dates survive; overlapping dates add together. Undated historical uses remain in the total without inventing dates.

Usage updates and older-row deletion occur in the same immediate transaction as reconciliation. Invalid or overflowing counts abort the transaction rather than lose precision. The donor is deleted only after transfer, so repeated discovery cannot replay it. Nonconflicting rows retain their IDs and move normally.

The newer shortcut retains import ownership: undoing the older batch does not subtract transferred usage; undoing the newer batch deletes the surviving shortcut and combined history. Successful transfers no longer create retired archives. Existing `retired_shortcuts` data is neither replayed nor changed by reconciliation; previously lost daily history cannot be reconstructed. See the accepted [usage merge decision](../decisions/0001-version-shortcut-usage-merge.md).

The UI remaps current selection, collapsed groups and the current training app, reloads shortcuts and reconfigures observation. Prior-version executables are not automatically retained as launcher aliases; matching executable filenames among old aliases are cleaned up.

## Failure, lifetime and constraints

The worker does not write Store. Results cross Bridge and are ignored after `_closing`. The daemon thread is not joined at shutdown. Executable/version reads and registry discovery are Windows-specific, and foreground observation can be limited by process privileges.

A missing or outdated executable path affects scope matching; display-name equality is not a fallback. See [trust boundaries](../security/BOUNDARIES.md) for imported application paths.

## Evidence and repeatable check

[AppVersionMergeTests](../../tests/test_app_version_merge.py) covers separate/overlapping dates, newer settings, action-first and canonical-key matching, legacy ties, undated totals, restart/retry, rollback/overflow, import ownership and nonconflicting moves. The tests use disposable databases and mocked version metadata; they do not exercise native discovery or version-resource parsing. [TrainerTests.test_usage_sequences_stay_in_one_app_and_support_aliases](../../tests/test_core.py) separately verifies alias matching for usage.

Related-launcher identity and same-name installation detection still need separate controlled checks; Windows discovery itself needs a manual check. See [coverage gaps](../KNOWN_ISSUES.md).
