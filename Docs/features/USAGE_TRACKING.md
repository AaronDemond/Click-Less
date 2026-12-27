# Usage tracking and daily graph

Times Used measures matching ordinary keyboard input while Click Less runs. It is separate from practice success and Train score. The chart button opens daily history for one saved shortcut.

## Implementation map

| Responsibility | Source and symbols | State |
| --- | --- | --- |
| Observe and exclude modes | [windows.py](../../clickless/windows.py): `observe_usage`, `text_input_focused` | Observer flags, interception result, Win32 caret/class check and UI Automation focused-element check |
| Classify text-field typing | [usage.py](../../clickless/usage.py): `text_field_typing` | Key set and translated character for the current press |
| Match saved keys | [usage.py](../../clickless/usage.py): `UsageMatcher` | Chord maps, sequence tries and current prefix nodes |
| Persist and repaint | [ui.py](../../clickless/ui.py): `record_usage`; [storage.py](../../clickless/storage.py): `increment` | Total and daily counts in one transaction |
| Display history | [usage_dialog.py](../../clickless/usage_dialog.py): `UsageDialog`, `DailyChart` | Per-dialog shortcut ID and selected range |

## Matching boundaries

Disabled or muted practice rows still participate in ordinary usage matching. Reference entries do not: `UsageMatcher` skips `reference_only` rows, so those shortcuts record neither a Times Used total nor daily usage dates from ordinary input. App executable/aliases and System Wide are separate scopes and both can match one event. A catalog app with a blank executable has no path scope, so its shortcuts cannot record Times Used until the app is linked to a program file. Returned IDs are a set, preventing duplicate increments for the same row within one matching call.

A same-ID discovery refresh can update the stored executable spelling used for that matching. After the refresh, `on_discovered` rebuilds observer matching from the updated application records. A metadata-only refresh does not rewrite Times Used totals or daily history. See [application discovery](APPLICATIONS.md#behavior). Linking a pathless app through [Fix linked app](APPLICATIONS.md#fix-linked-app) also rebuilds matching from the stored executable.

The matcher rejects missing foreground/executable and Click Less's own process. Sequence progress resets on executable/PID change. Prefix nodes support overlapping saved sequences without keeping a general text log. Blocked practice input, training and recording reset matching state. Global Finder and performed-search capture also reset ordinary matching in their hook paths.

When `text_input_focused` reports a text field, `observe_usage` ignores ordinary field typing and resets matching state. That detector always runs `win32_text_input_focused` and `uia_text_input_focused`. Either hit is enough. Win32 treats a known edit class or a live caret as text entry. UI Automation treats a focused Edit, a class containing `textbox` or `urlbar-input`, or a writable ComboBox or Document as text entry. A read-only page Document is not a text field. `text_field_typing` treats a press as field typing when it produces a printable character, including Shift-typed letters and symbols, or when it is Space, Enter, Tab, Backspace, Delete, an arrow, Home or End. Shift+Arrow is field typing. Ctrl, Alt and Win combinations still match, except AltGr text. Typed sequences typed into a detected field do not count, and those ignored characters cannot finish a later sequence. If both detectors are unsure, matching continues as before. See [0006](../decisions/0006-ignore-text-field-typing-in-times-used.md).

The hook ignores injected keystrokes. OS hook behavior, keyboard layouts and protected/elevated applications remain platform constraints. Custom editors that expose neither a Win32 text-field signal nor a UI Automation text-input element can still count typed keys; that detection limit is recorded in [gaps and disagreements](../KNOWN_ISSUES.md#text-field-usage-detection).

## Persistence and graph behavior

`Store.increment` updates the total only if the row still exists, then upserts one count for the local calendar date. `usage_history` returns consecutive dates through today, filling inactive days with zero. Seven- and thirty-day ranges have fixed lengths; All time starts at the earliest stored day, or today for a never-used row.

The dialog reads its parent's Store. It listens for usage IDs and refreshes only when visible and matching its own ID. The chart offers hover details, integer count ticks, date labels and a zero-use message. It does not infer dates from a lifetime total.

Deleting a shortcut cascades its daily history. Editing preserves counts. Undoing an import deletes remaining imported IDs and their history.

Application-version reconciliation, related launcher/client merges and later practice-duplicate cleanup combine lifetime totals and daily counts into the surviving shortcut without changing its preferences. Matching dates are added; missing dates remain missing rather than being inferred from a lifetime total. See [application merge and cleanup](APPLICATIONS.md#merge-and-duplicate-cleanup) for recipient selection and import-undo ownership.

## Migration and backup

Two metadata markers distinguish legacy practice-inflated counts from later daily-history initialization. The daily-history migration resets totals and daily history together and also clears certain legacy aggregate tables/archive counts when present. That leftover-table cleanup is recorded in [gaps and disagreements](../KNOWN_ISSUES.md).

[Backup restore](BACKUP_RESTORE.md) now writes v2 payloads that include each shortcut's stored daily rows as well as the lifetime total. After a v2 restore, the graph reads those dates through `usage_history` and does not infer extra days from the total. A v1 backup still restores totals only when it passes current backup checks, including H1 application headings, so that older file can produce a positive total with an empty daily graph. Do not synthesize missing daily history for v1 files or for any undated remainder on a v2 row.

## Evidence and repeatable check

[UsageGraphTests](../../tests/test_usage_graph.py) asserts migration/restart accumulation, chronological dates, all empty ranges, leap-day/idle gaps and isolation between two open-graph event sources. [BackupUsageTests](../../tests/test_backup_usage.py) asserts that a v2 backup round-trip restores stored days for later `usage_history` reads, while a v1 backup leaves the daily table empty. [TrainerTests.test_usage_sequences_stay_in_one_app_and_support_aliases](../../tests/test_core.py) asserts sequence scope changes and aliases. [UiTests.test_usage_is_saved_and_refreshed](../../tests/test_ui.py) covers mode exclusions and disabled-row counts. [TextFieldUsageTests](../../tests/test_text_field_usage.py) asserts that detected text-field typing does not increment Times Used, combination shortcuts still count, unsure detection keeps counting, ignored sequence characters do not carry over, and a prompt for a typeable character still leaves Times Used unchanged. The same file also asserts that a Firefox-style `urlbar-input` ComboBox is enough when Win32 misses, that a Win32 hit still ignores typing when UI Automation misses, that both detectors always run, that a UI Automation Edit counts as text input, that a read-only Document does not, and that a UI Automation failure falls back to the Win32 result.

A repeatable isolated check can increment two saved rows on explicit synthetic dates, open one graph, and emit usage for both IDs. Confirm only the matching graph changes and totals survive reopening. Native observation requires a separately approved Windows check; the direct signal test does not install a keyboard hook.
