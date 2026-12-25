# Error handling

Error handling is boundary-specific. There is no single global error service or guaranteed retry policy. Trace the actual caller before documenting a recovery guarantee.

| Failure | Detection / handling | User feedback | Retained state / recovery |
| --- | --- | --- | --- |
| Startup exception | [main](../../clickless/__main__.py) catches initialization error, then re-raises | Critical dialog | No successful launch claimed. |
| Duplicate/invalid editor value | Store raises; `MainWindow.save` catches | Inline editor text | Draft remains open; correct fields and save again. |
| SQLite editor save failure | `MainWindow.save` | Could not save | Transaction rollback; draft retained. |
| Priority or favorite failure | `update_priority` / `update_favorite` catch `ValueError` and `sqlite3.Error` | Warning names the field and exception | Prior control restored with signals blocked. |
| Practice enable/disable failure | [`update_enabled`](../../clickless/ui.py) catches `ValueError` and `sqlite3.Error` from [`Store.set_enabled`](../../clickless/storage.py) | Warning shows `Could not save practice:` and the exception | Each mounted checkbox returns to that shortcut's saved enabled value, with signals blocked. The handler returns before replacing the shortcut snapshot, calling `observer.configure`, or dismissing a reminder. |
| Unreadable/malformed import | `import_markdown` catches file/parse error, including `parse_backup` rejection of outdated `##` backup headings | Cannot read Markdown | No import commit. |
| Import/restore commit failure | Store transaction and UI catch | Import failed | Non-duplicate failure rolls back selected operation. |
| Export open/write/commit failure | QSaveFile path in `export_backup` | Export failed | No successful export reported; atomic commit mechanism used. |
| Semantic model/search failure | [search.py](../../clickless/search.py), [SearchWindow.finish_search](../../clickless/finder.py) | Keyword results remain; exception logged | Loader failure cached; no explicit in-app retry. |
| Hook installation failure | [WindowsObserver._listen](../../clickless/windows.py) → Bridge.error | Warning and editor error text | Monitoring unavailable; app UI can remain open. |
| Discovery exceptions handled by scanner | Scanner/worker | Often no dialog | Partial or empty discovery. The next launch or a manual reload can scan again. There is no timer retry. |

## Cancellation versus failure

Dialog rejection and file-picker cancellation return without the requested commit. Search cancellation stops polling and prevents stale request application; it is not reported as a user error. Stopping practice clears designated state; it does not mean the same thing as a persistence failure.

Import duplicates are intentional partial acceptance. Store records accepted IDs only, and UI reports added/skipped counts. A retry does not overwrite skipped rows. Undo operates on recorded membership, not on an attempt to reverse every external side effect.

## Limits and diagnostics

[MainWindow.show_warning](../../clickless/ui.py) opens a plain-text warning and updates the status action. `update_tray_tip` exposes the latest result through the tray tooltip. There is no persistent footer status line.

`_commit_group_order` catches SQLite errors before updating the sidebar or table order. It removes the drag overlay and reports the failed save. Deletion and Settings saves still lack uniform recovery. Startup migrations have separate failure paths.

Semantic exceptions use Python logging; there is no documented application-specific rotating log/redaction system. User dialogs can include exception text and paths. Use synthetic paths and payloads in bug reports; do not paste live catalogs or personal data as diagnostics.

## Evidence and verification

[UiTests.test_duplicate_validation_preserves_data](../../tests/test_ui.py) asserts a validation failure preserves saved data. [UiTests.test_practice_persistence_failure_restores_checkbox](../../tests/test_ui.py), `test_practice_persistence_failure_restores_mixed_selection`, `test_practice_persistence_failure_keeps_prompt`, and `test_practice_persistence_failure_then_retry` assert that a failed practice write restores each visible checkbox to its own saved value, leaves the pending prompt and observer targets in place, and does not write again while restoring. `test_practice_persistence_success_updates_targets` asserts that a successful disable still updates the row and practice targets. [ImportTests.test_atomic_save](../../tests/test_import.py) asserts rollback. [SchemeTests.test_invalid_preferences](../../tests/test_color_schemes.py) covers selected theme metadata failures.

A controlled approved failure check should assert both feedback and persisted state, not only the raised exception. Check retry behavior against unchanged synthetic data. Coverage for disk failure, native hook failure and loader exceptions must not be inferred from unrelated successful-path tests. See [coverage gaps](../KNOWN_ISSUES.md).
