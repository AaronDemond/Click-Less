# Applications and discovery

Application records provide names, executable paths and aliases used to scope practice, usage and Finder. Discovery populates the picker; Browse lets the user select an executable directly.

## Implementation map

| Responsibility | Source and symbols | State / effects |
| --- | --- | --- |
| Scan installed apps | [windows.py](../../clickless/windows.py): `discover_applications` | Reads App Paths and uninstall records. Shortcut files are not a name or icon source. |
| Identity and versions | `app_from_path`, `product_version`, `executable_version` | Path-derived IDs and version/product identity; does not launch discovered apps. |
| Schedule and apply | [ui.py](../../clickless/ui.py): `discover_apps`, `on_discovered`, `browse_app` | Daemon scan, Bridge delivery, UI-side persistence and refresh. |
| Reconcile | [storage.py](../../clickless/storage.py): `merge_discovered_apps`, `_related_apps`, `_shortcut_conflicts`, `_collapse_practice_duplicates` | Merges app records, aliases, shortcut ownership and saved practice selections, then repairs leftover practice duplicates. |

## Behavior

Discovery runs once at launch when it is enabled, and again when the user chooses **Reload installed applications** in Settings. It does not repeat on a timer. A `discovering` flag prevents overlap. The scan reads App Paths and uninstall entries in the user and machine registry, in both 32-bit and 64-bit views. An uninstall record supplies the installed name (`DisplayName`) and icon path (`DisplayIcon`, with any comma suffix removed). App Paths supply an executable and no installed name, so the file stem is only a fallback and yields when an uninstall record for that same executable is applied later. Shortcut files are ignored, including a renamed Start Menu link that points at the same executable. The scan filters installer and helper executables and adds Notepad, Explorer, Command Prompt, and Windows PowerShell when the registry did not already find them. A registry failure yields a partial or empty result.

`app_from_path` normalizes and expands a supplied path, then derives a stable ID from the case-insensitive path. Runtime matching checks the recorded executable and aliases with normalized absolute-path comparison. It does not select an application solely by its display name.

`on_discovered` applies every scan result that changes stored state. A result whose ID is already stored updates that row's name, executable spelling and icon path in place through `upsert_apps`. That same-ID refresh does not create a second application or start version merge. Only a new ID is treated as a new application or version; `merge_discovered_apps` then runs and can still combine related records. Browse uses the same receiver, so choosing an already-known executable can refresh its stored fields. An unchanged scan skips UI work. An empty or partial scan updates only the apps it returned and does not delete missing records. After a metadata or merge update, the window reloads applications, clears cached icons, refreshes the picker and table, and reconfigures observer matching.

## Merge and duplicate cleanup

This is the owning page for application merges and the practice-duplicate cleanup that follows them. Shortcut field layout lives in [shortcut and metadata storage](../patterns/DATA_ACCESS.md#shortcut-and-metadata-storage). Save-time uniqueness lives in [catalog invariants](CATALOG.md#keys-identity-and-invariants).

Related same-name launcher/client paths can merge when their installation relationship matches. Same-name unrelated installations must not be merged merely for sharing a name. Version identity uses package-family, versioned-directory or product metadata where available; preferred candidates rank installed executables and versions. Startup calls `merge_discovered_apps([])` before the catalog is shown. Later discovery calls it again only when the scan contains a new application ID.

A merge keeps the preferred application record. Shortcuts, categories and import batches move to that app, and saved practice selections and `app_order` IDs are remapped. Related launcher/client merges keep the donor executable as an alias. Version merges do not keep the older executable as an alias.

### Practice identity

Only practice rows participate in merge and cleanup duplicate checks. `_practice_rows` skips Reference encodings and unoverridden long sequences. Two practice rows in one app are duplicates when `practice_duplicate` finds the same canonical keys or the same exact action text.

Canonical keys ignore chord modifier order. Typed sequences keep character order and case, so `abc` and `ab` stay different. A simultaneous chord stays different from a typed sequence of those letters. Different applications may reuse the same keys and actions.

Reference rows never collide with each other or with practice rows, even when the Reference text parses to the same keys or uses the same action. Identical Reference rows may therefore remain after a merge. Those Reference rows also stay out of ordinary usage matching and do not record Times Used.

### Conflict handling during a merge

`_shortcut_conflicts` compares each older practice shortcut with the preferred app's practice shortcuts. A donor matches when keys or action collide. If several preferred rows match, the recipient is chosen in this order: the row that shares both keys and action, otherwise an action match, otherwise a key match. When more than one preferred row sits in the same tier, the earliest stored preferred-app row is used.

The preferred shortcut keeps its ID and every non-usage field, including favorite, priority, keys, action, category and practice settings. `_merge_shortcut_usage` adds lifetime totals independently of daily history and combines daily counts by date. Older-only dates survive; overlapping dates add together. Undated historical uses remain in the total without inventing dates. The donor row is then deleted, which also drops that donor's `imported_rows` membership.

Related launcher/client merges now finish when practice conflicts exist. They no longer skip the merge.

Nonconflicting rows, including every Reference row, retain their IDs and move normally. Import batches from the donor app are reassigned to the surviving app. Undoing a discarded donor import does not delete the surviving shortcut or subtract transferred usage. Undoing the surviving shortcut's own import still deletes that shortcut and its combined history.

### Cleanup after merges

After app records are reconciled, `_collapse_practice_duplicates` scans every remaining application, including catalogs that were merged in an earlier session. Practice rows that share keys or actions are grouped, including chains such as one row matching another by keys and a third by action. The highest `rowid` in the group is kept. Usage from the other rows is transferred onto that winner, then the older rows are deleted.

Cleanup uses stored row order, not the original application version. A merge that already deleted the older donor leaves only the preferred shortcut, so cleanup does not replace that merge winner unless leftover duplicates remain.

Usage updates, donor deletion, import remapping and cleanup share one immediate transaction. Invalid or overflowing counts abort the transaction rather than lose precision. Successful transfers do not create retired archives. Existing `retired_shortcuts` data is neither replayed nor changed. See [usage transfer](../decisions/0001-version-shortcut-usage-merge.md), [practice duplicate cleanup](../decisions/0002-practice-duplicate-merge-cleanup.md) and [merge recipient order](../decisions/0004-merge-recipient-action-before-keys.md).

### Edge cases

| Starting pair | After merge or cleanup | Why |
| --- | --- | --- |
| Practice `Ctrl+K` and practice keys stored as reversed `K+Ctrl` | One practice row remains | Canonical keys ignore chord order. |
| Practice `Ctrl+K` / `Copy` and practice `Ctrl+L` / `Copy` | One practice row remains | Same action is a duplicate even when keys differ. |
| Older `Ctrl+K` / `Open search`, newer `Ctrl+P` / `Open search`, and newer `Ctrl+K` / `Other action` | Donor usage moves to `Ctrl+P` / `Open search` | A both-keys-and-action match would win first; otherwise an action match beats a key-only match. |
| Reference `Ctrl+K` and practice `Ctrl+K` | Both remain | Reference rows are exempt. |
| Two identical Reference rows | Both remain | Reference rows may repeat. |
| Practice `abc` and practice `ab` | Both remain | Typed-sequence identity keeps the missing final character. |
| Practice `Ctrl+K` and practice `Ctrl+Shift+K` | Both remain | Extra modifiers change the chord. |
| Same practice chord in two different apps | Both remain | Uniqueness is per application. |
| Two leftover practice duplicates in an already-merged app | Highest `rowid` remains | Cleanup winner is the newest stored row. |
| Related launcher and client with conflicting practice rows | Apps merge and one practice identity remains | Related-app merges no longer skip conflicts. |

After a merge, the UI reloads `app_order` from Store, remaps current selection, collapsed groups and the current training app, reloads shortcuts and reconfigures observation. A same-ID metadata refresh reloads applications and reconfigures observation without remapping IDs. Prior-version executables are not automatically retained as launcher aliases; matching executable filenames among old aliases are cleaned up.

## Failure, lifetime and constraints

The worker does not write Store. Results cross Bridge and are ignored after `_closing`. The daemon thread is not joined at shutdown. Executable/version reads and registry discovery are Windows-specific, and foreground observation can be limited by process privileges.

A missing or outdated executable path affects scope matching; display-name equality is not a fallback. See [trust boundaries](../security/BOUNDARIES.md) for imported application paths.

## Evidence and repeatable check

[AppVersionMergeTests](../../tests/test_app_version_merge.py) covers separate/overlapping dates, newer settings, undated totals, restart/retry, rollback/overflow, import ownership, nonconflicting moves and action-before-keys recipient selection. [MergeDuplicateCleanupTests.test_reference_rows_are_exempt_from_duplicate_collapse](../../tests/test_merge_duplicate_cleanup.py) asserts that identical Reference rows survive a version merge. [MergeDuplicateCleanupTests](../../tests/test_merge_duplicate_cleanup.py) also covers equivalent practice chords, same-action collapse, related launcher/client merges, already-merged cleanup, allowed non-duplicates and usage transfer. Those tests use disposable databases and mocked version metadata; they do not exercise native discovery or version-resource parsing. [DiscoveryRefreshTests](../../tests/test_discovery_refresh.py) drives `on_discovered` with explicit application records and asserts same-ID name and icon updates, a same-ID scan that still writes metadata, a path-spelling change that keeps one ID, a new ID that still runs related-app merge, and empty or partial scans that keep stored apps. Those discovery-refresh checks do not start a live Windows scan. [DiscoveryIgnoresShortcutsTests](../../tests/test_discovery_ignores_shortcuts.py) uses a fake registry and asserts that the installed name wins over the file stem, a shortcut-only stored app is left unchanged, installer and missing paths are rejected, and a new version path receives the older shortcut's category, favorite, priority, usage, and practice selection even when the display name changed. [DiscoveryScheduleTests](../../tests/test_discovery_ignores_shortcuts.py) in that same module asserts one launch scan, no repeating scan, a manual Settings reload, no scan when discovery is disabled, and that a result arriving after close is not applied. Neither registry test reads the live uninstall list. [TrainerTests.test_usage_sequences_stay_in_one_app_and_support_aliases](../../tests/test_core.py) separately verifies alias matching for usage.

Related-launcher identity and same-name installation detection still need separate controlled checks beyond the mocked launcher merge; Windows discovery itself needs a manual check. See [coverage gaps](../KNOWN_ISSUES.md).
