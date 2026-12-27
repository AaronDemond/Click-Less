# Applications and discovery

Application records provide names, executable paths and aliases used to scope practice, usage and Finder. Discovery populates the picker. Editor Browse lets the user select an executable while adding a shortcut. **Fix linked app** lets the user correct a catalog app whose name or program file is wrong.

## Implementation map

| Responsibility | Source and symbols | State / effects |
| --- | --- | --- |
| Scan installed apps | [windows.py](../../clickless/windows.py): `discover_applications` | Reads App Paths and uninstall records. Shortcut files are not a name or icon source. |
| Identity and versions | `app_from_path`, `product_version`, `executable_version` | Path-derived IDs and version/product identity; does not launch discovered apps. |
| Schedule and apply | [ui.py](../../clickless/ui.py): `discover_apps`, `on_discovered`, `reload_installed_applications`, `browse_app` | Launch scan, Settings reload, and the editor Refresh command. Bridge delivery, then UI persistence and refresh. |
| Fix a linked app | `ChangeAppDialog`, `MainWindow.change_app`, [storage.py](../../clickless/storage.py): `change_application` | Renames a catalog app and, when the user browses to a file, stores that executable. Rebuilds observer matching after save. |
| Reconcile | [storage.py](../../clickless/storage.py): `merge_discovered_apps`, `remove_uninstalled_apps`, `_related_apps`, `_shortcut_conflicts`, `_collapse_practice_duplicates` | Merges version and related-app records first, then removes applications whose executable file is gone. |

## Behavior

Discovery runs once at launch when it is enabled. It runs again when the user chooses **Reload installed applications** in Settings, or **Refresh installed applications** on the editor's application menu. It does not repeat on a timer. A `discovering` flag prevents overlap. If Click Less is not running as administrator, Settings shows: "Click Less is not running as administrator. Some applications may not be visible."

The scan reads App Paths and uninstall entries in the user and machine registry, in both 32-bit and 64-bit views. An uninstall record supplies the installed name (`DisplayName`) and icon path (`DisplayIcon`, with any comma suffix removed). App Paths supply an executable and no installed name, so the file stem is only a fallback and yields when an uninstall record for that same executable is applied later. Shortcut files are ignored. A renamed Start Menu link cannot replace the installed name. The scan filters installer and helper executables and adds Notepad, Explorer, Command Prompt, and Windows PowerShell when the registry did not already find them. A registry failure yields a partial or empty result.

`app_from_path` normalizes and expands a supplied path, then derives a stable ID from the case-insensitive path. The same executable path keeps the same id, so an in-place update keeps that application's shortcuts and only refreshes the name and icon. Runtime matching checks the recorded executable and aliases with normalized absolute-path comparison. It does not select an application solely by its display name.

`on_discovered` applies a scan that changes stored state. A result whose ID is already stored updates that row's name, executable spelling and icon path in place through `upsert_apps`. That same-ID refresh does not create a second application or start version merge. Only a new ID is treated as a new application or version; `merge_discovered_apps` then runs and can still combine related records. Browse uses the same receiver, so choosing an already-known executable can refresh its stored fields. After merge or metadata updates, and after the uninstall removal below, the window reloads applications, clears cached icons, refreshes the picker and table, and reconfigures observer matching. A result that arrives after the window starts closing is discarded.

### Fix linked app

Default discovery stays unchanged. When the user notices that shortcuts are not registering, or that the catalog name is wrong, **Fix linked app** opens **Change app** for the selected application. The button sits on the catalog heading, immediately right of the disclosure arrow. It is hidden for System Wide and **Show all applications**.

Shortcut registration is fixed by linking the catalog app to the correct executable. The user does that with **Browse for program…** and choosing the `.exe` file. Runtime matching still uses that stored path and any aliases. The display name is a label only. See [usage tracking](USAGE_TRACKING.md#matching-boundaries).

The dialog also has an application-name field. Saving a new name changes the catalog label. If the typed name exactly matches another catalog app that already has an executable, save can bind to that app without browsing. That name-match path is current behavior. The intended recovery for a wrong or missing program is still to browse to the correct file. A blank name or `System Wide` is rejected and nothing is written. A typed name that matches another app with no executable stays in the dialog and asks the user to browse.

Browsing changes only the pending program file. The name already in the field is left as-is. On save, `change_application` stores the submitted name and sets `user_named`. Later discovery may refresh the executable spelling or icon, but `upsert_apps` keeps a user-named label. If the browsed file already belongs to another catalog app, shortcuts, categories and import history move onto that owner, practice conflicts follow the current merge rules, and the submitted name is kept on the surviving app. A pathless imported app such as **Grok Build** can therefore keep that heading after it is linked to `Cursor.exe`.

After a successful save, the window reloads applications, rebuilds observer matching and reports the outcome. A linked app shows `Linked “{app name}” to {exe file name}. Use a shortcut in that program to confirm registration.` Times Used still starts only after a saved non-Reference shortcut is used while that program is focused. A rename that leaves an existing executable in place shows that shortcuts still match that file. A save that leaves the executable blank shows that shortcuts cannot register until the app is linked to a program file. Cancel discards the draft.

### Removed when the executable is gone

Being absent from a scan is not an uninstall. An application stays when its executable file is still on disk, even if that scan did not list it. System Wide and any record with a blank executable, including an imported heading that never had a path, also stay.

After version merge, `remove_uninstalled_apps` deletes each remaining application whose executable path is non-empty and is no longer a file. That deletion removes its shortcuts, categories, aliases, and import batches. Shortcut usage cascades with the shortcut rows. Practice selections and `app_order` drop the removed id. If that application was the one being trained, training stops without a completion dialog. A newer install of the same product is merged first, so those shortcuts, categories, favorites, priority, usage, and the practice selection move to the newer path before the missing old file is removed. A display-name change, such as a former shortcut name versus the installed name, does not block that move when the product identity matches.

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

The preferred shortcut keeps its ID and every non-usage field, including favorite, priority, keys, action, category and practice settings. `_merge_shortcut_usage` adds lifetime totals independently of daily history and combines daily counts by date. Older-only dates survive; overlapping dates add together. Undated historical uses remain in the total without inventing dates. It also moves Score V1 trials and remaps Adaptive Selection cooldown history IDs onto the surviving shortcut. Each original cooldown display stays its own history entry after that remap. The donor row is then deleted, which also drops that donor's `imported_rows` membership.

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

A missing executable file is removed with its shortcuts, as described above. An outdated path that still exists can affect scope matching until a newer path is merged. Display-name equality is not a fallback. See [trust boundaries](../security/BOUNDARIES.md) for imported application paths.

## Evidence and repeatable check

[AppVersionMergeTests](../../tests/test_app_version_merge.py) covers separate/overlapping dates, newer settings, undated totals, restart/retry, rollback/overflow, import ownership, nonconflicting moves and action-before-keys recipient selection. [MergeDuplicateCleanupTests.test_reference_rows_are_exempt_from_duplicate_collapse](../../tests/test_merge_duplicate_cleanup.py) asserts that identical Reference rows survive a version merge. [MergeDuplicateCleanupTests](../../tests/test_merge_duplicate_cleanup.py) also covers equivalent practice chords, same-action collapse, related launcher/client merges, already-merged cleanup, allowed non-duplicates and usage transfer. Those tests use disposable databases and mocked version metadata; they do not exercise native discovery or version-resource parsing. [DiscoveryRefreshTests](../../tests/test_discovery_refresh.py) drives `on_discovered` with explicit application records whose executable files exist. It asserts same-ID name and icon updates, a same-ID scan that still writes metadata, a path-spelling change that keeps one ID, a new ID that still runs related-app merge, and empty or partial scans that keep those installed apps. Those checks do not start a live Windows scan. [DiscoveryIgnoresShortcutsTests](../../tests/test_discovery_ignores_shortcuts.py) uses a fake registry and asserts that the installed name wins over the file stem, a stored app whose file still exists is left unchanged when the registry omits it, installer and missing paths are rejected, and a new version path receives the older shortcut's category, favorite, priority, usage, and practice selection even when the display name changed. [DiscoveryScheduleTests](../../tests/test_discovery_ignores_shortcuts.py) in that same module asserts one launch scan, no repeating scan, a manual Settings reload, no scan when discovery is disabled, and that a result arriving after close is not applied. [UninstalledAppTests](../../tests/test_uninstalled_apps.py) asserts that a missing executable removes the application, its shortcuts, usage, category, practice selection, and sidebar order; an omitted app stays while its file exists; System Wide and a blank executable stay; a newer version receives the shortcuts before the old path is removed; and training on the removed app stops. Neither registry test reads the live uninstall list. [ChangeAppTests](../../tests/test_change_app.py) opens the real **Change app** dialog against a disposable store. It asserts a rename that keeps the same executable, a typed catalog name that binds a pathless app, rejected blank or reserved names, a pathless name match that asks the user to browse, a user-chosen name that survives a later discovery result, a browse merge that keeps the submitted heading and transfers usage, and Cancel plus the hidden button on System Wide and Show all applications. Those checks mock the file picker and do not prove native Times Used after a live browse. [TrainerTests.test_usage_sequences_stay_in_one_app_and_support_aliases](../../tests/test_core.py) separately verifies alias matching for usage.

Related-launcher identity and same-name installation detection still need separate controlled checks beyond the mocked launcher merge; Windows discovery itself needs a manual check. See [coverage gaps](../KNOWN_ISSUES.md).
