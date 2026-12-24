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

Merging moves shortcuts, categories and import membership to the retained app and remaps saved practice selections. Conflicting rows in a recognized version merge are copied to `retired_shortcuts` before deletion from the active catalog. Non-version merges with conflicts are skipped. This archive is a storage mechanism; no recovery UI is established by this code.

The UI remaps current selection, collapsed groups and the current training app, reloads shortcuts and reconfigures observation. Prior-version executables are not automatically retained as launcher aliases; matching executable filenames among old aliases are cleaned up.

## Failure, lifetime and constraints

The worker does not write Store. Results cross Bridge and are ignored after `_closing`. The daemon thread is not joined at shutdown. Executable/version reads and registry discovery are Windows-specific, and foreground observation can be limited by process privileges.

A missing or outdated executable path affects scope matching; display-name equality is not a fallback. See [trust boundaries](../security/BOUNDARIES.md) for imported application paths.

## Evidence and repeatable check

No dedicated discovery/version-merge assertions were identified in the current tests. [TrainerTests.test_usage_sequences_stay_in_one_app_and_support_aliases](../../tests/test_core.py) verifies alias matching for usage, not discovery reconciliation.

A future approved check should use synthetic Application values and mocked version metadata with a disposable Store: compare related launchers, unrelated same-name installs, and conflicting version upgrades; inspect preserved rows, import membership and remapped selections. Windows discovery itself needs a controlled manual check. These checks are proposed validation, not executed evidence. See [coverage gaps](../KNOWN_ISSUES.md).
