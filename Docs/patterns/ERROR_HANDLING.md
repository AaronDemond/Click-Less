# Error handling

Error handling is boundary-specific. There is no single global error service or guaranteed retry policy. Trace the actual caller before documenting a recovery guarantee.

| Failure | Detection / handling | User feedback | Retained state / recovery |
| --- | --- | --- | --- |
| Startup exception | [main](../../shortcutmaster/__main__.py) catches initialization error, then re-raises | Critical dialog | No successful launch claimed. |
| Duplicate/invalid editor value | Store raises; `MainWindow.save` catches | Inline editor text | Draft remains open; correct fields and save again. |
| SQLite editor save failure | `MainWindow.save` | Could not save | Transaction rollback; draft retained. |
| Priority/favorite failure | Inline handlers catch ValueError/SQLite errors | Status message | Prior control restored with signals blocked. |
| Unreadable/malformed import | `import_markdown` catches file/parse error | Cannot read Markdown | No import commit. |
| Import/restore commit failure | Store transaction and UI catch | Import failed | Non-duplicate failure rolls back selected operation. |
| Export open/write/commit failure | QSaveFile path in `export_backup` | Export failed | No successful export reported; atomic commit mechanism used. |
| Semantic model/search failure | [search.py](../../shortcutmaster/search.py), [SearchWindow.finish_search](../../shortcutmaster/finder.py) | Keyword results remain; exception logged | Loader failure cached; no explicit in-app retry. |
| Hook installation failure | [WindowsObserver._listen](../../shortcutmaster/windows.py) → Bridge.error | Main status and error text | Monitoring unavailable; app UI can remain open. |
| Discovery exceptions handled by scanner | Scanner/worker | Often no dialog | Partial or empty discovery; future scheduled scans may retry. |

## Cancellation versus failure

Dialog rejection and file-picker cancellation return without the requested commit. Search cancellation stops polling and prevents stale request application; it is not reported as a user error. Stopping practice clears designated state; it does not mean the same thing as a persistence failure.

Import duplicates are intentional partial acceptance. Store records accepted IDs only, and UI reports added/skipped counts. A retry does not overwrite skipped rows. Undo operates on recorded membership, not on an attempt to reverse every external side effect.

## Limits and diagnostics

Some mutation paths, including selected bulk/category/settings operations, do not have the same local exception handling as editor save. Do not describe all persistence errors as recoverable in place. Startup migrations also are not an all-encompassing user-visible recovery workflow.

Semantic exceptions use Python logging; there is no documented application-specific rotating log/redaction system. User dialogs can include exception text and paths. Use synthetic paths and payloads in bug reports; do not paste live catalogs or personal data as diagnostics.

## Evidence and verification

[UiTests.test_duplicate_validation_preserves_data](../../tests/test_ui.py) asserts a validation failure preserves saved data. [ImportTests.test_atomic_save](../../tests/test_import.py) asserts rollback. [SchemeTests.test_invalid_preferences](../../tests/test_color_schemes.py) covers selected theme metadata failures.

A controlled approved failure check should assert both feedback and persisted state, not only the raised exception. Check retry behavior against unchanged synthetic data. Coverage for disk failure, native hook failure and loader exceptions must not be inferred from unrelated successful-path tests. See [coverage gaps](../KNOWN_ISSUES.md).
