# Testing conventions

## Authorization and scope

[AGENTS.md](../../AGENTS.md) requires at least five documented tests for a nonminor modification: at least two standard-behavior tests and three edge-case tests. Before writing tests, explain in plain language what each will verify and wait for user confirmation. Only then write and run them. Do not run the entire suite unless explicitly asked; run only tests written for that specific change within the approved scope.

This documentation baseline records existing assertions and proposed manual checks. It does not authorize test creation/execution, app launches or builds. Reading test code is not evidence that it currently passes.

For app changes, also follow the project [learning-shortcuts skill](../../skills/learning-shortcuts/SKILL.md), including its canonical build requirement. A documentation-only baseline does not rebuild the app.

## Test organization and fixtures

The current suite uses Python unittest in [tests](../../tests). There is no dedicated test-runner configuration in [pyproject.toml](../../pyproject.toml).

| Area | Existing files | What assertions establish |
| --- | --- | --- |
| Trainer/Store | [test_core.py](../../tests/test_core.py) | Scheduling, matching, selected migrations and validation. Two selection tests still expect the old priority-only weights; see [known issues](../KNOWN_ISSUES.md#adaptive-selection-v1) |
| Adaptive selection | [test_adaptive_selection.py](../../tests/test_adaptive_selection.py) | Mode 1 mixed weights, Settings persistence, recent start-time order, cooldown and merge remap, Train Skip at cooldown 1, Mode 3 fallback, and out-of-scope accuracy sources |
| Needs Practice | No dedicated test file yet | The catalog tab, Success Rate column, window choice and Settings thresholds are implemented. See [Needs Practice](../features/NEEDS_PRACTICE.md). Do not treat the source launch or an offscreen smoke check as a passing suite. |
| Prompt interception | [test_prompt_interception.py](../../tests/test_prompt_interception.py) | Captures the production hook callback with mocked Windows APIs. Simulated key events check forwarding, suppression and score changes without installing a system hook. |
| Main UI | [test_ui.py](../../tests/test_ui.py) | Editor, row reuse, filtering, counts, popup layout and main-window close cancelling table search |
| Import/undo | [test_import.py](../../tests/test_import.py), [test_bulk.py](../../tests/test_bulk.py) | Parsing, conflicts, atomic save and persistent batch undo. Several ImportTests still assume a destination checklist that ordinary Markdown import no longer shows; see [markdown import](../features/MARKDOWN_IMPORT.md) and [known issues](../KNOWN_ISSUES.md). |
| References | [test_reference_shortcuts.py](../../tests/test_reference_shortcuts.py) | Classification, override, lookup and practice exclusion |
| Finder/ranking | [test_finder.py](../../tests/test_finder.py), [test_search.py](../../tests/test_search.py) | Scope changes, cancellation, keyboard lookup, keyword and actual model matches |
| Controls/themes | [test_controls.py](../../tests/test_controls.py), [test_color_schemes.py](../../tests/test_color_schemes.py) | Layout/control state and preview/persistence/contrast cases |
| Usage graph | [test_usage_graph.py](../../tests/test_usage_graph.py) | Daily persistence, dates, empty graphs, gaps and per-ID refresh |
| Text-field usage | [test_text_field_usage.py](../../tests/test_text_field_usage.py) | Detected field typing is ignored, combinations still count, unsure detection keeps counting, prompt answers leave Times Used unchanged, and Win32 plus UI Automation both participate in detection |
| Backup usage restore | [test_backup_usage.py](../../tests/test_backup_usage.py) | v2 daily-history round-trip, v1 totals-only import, malformed history rejection, duplicate skip, undated remainder and undo cascade |
| Backup export headings | [test_backup_export_headings.py](../../tests/test_backup_export_headings.py) | H1 application headings, export-then-import field restore, multi-app restore, escaped application names and rejection of `##` backup headings |
| Version merging | [test_app_version_merge.py](../../tests/test_app_version_merge.py) | Combined history, metadata preservation, rollback, retries, undo ownership and action-before-keys recipient selection. |
| Merge duplicate cleanup | [test_merge_duplicate_cleanup.py](../../tests/test_merge_duplicate_cleanup.py) | Practice chord/action collapse, Reference exemption, related-app merges, already-merged cleanup and usage transfer |
| Discovery refresh | [test_discovery_refresh.py](../../tests/test_discovery_refresh.py) | Same-ID name, icon and path-spelling updates, new-ID merge, and empty or partial scans that keep apps whose executable file still exists |
| Discovery names and schedule | [test_discovery_ignores_shortcuts.py](../../tests/test_discovery_ignores_shortcuts.py) | Installed name instead of a shortcut name, launch-only scan, Settings reload, and no scan when discovery is disabled |
| Uninstalled applications | [test_uninstalled_apps.py](../../tests/test_uninstalled_apps.py) | Missing executable removes the app and its shortcuts; a file that still exists stays; version handoff precedes removal |
| Dropdown lists | [test_application_picker.py](../../tests/test_application_picker.py) | Application list opens under the field; priority list opens downward and fits 1 through 10 |
| Per-app categories | [test_app_categories.py](../../tests/test_app_categories.py) | Empty new-app lists, first-save and first-import names only, Reference excluded from the picker, editor isolation across apps, and blank save not creating General |

Tests create temporary directories or in-memory Stores. UI fixtures create/reuse QApplication, commonly set QT_QPA_PLATFORM to offscreen and construct MainWindow with monitor=False and discover=False. This avoids live keyboard hooks and discovery, but still exercises store/UI initialization.

Trainer tests inject a clock, RNG and own PID. Search UI tests explicitly start and await futures rather than waiting arbitrary debounce periods. Some search tests require the actual bundled model and its dependencies; they are not all mocked unit tests. Dialog tests patch QDialog.exec/file pickers to drive acceptance and rejection.

[UsageGraphTests](../../tests/test_usage_graph.py) is a useful documented-fixture example: each test explains user-visible intent, uses disposable dates/data and registers cleanup. Keep assertions outside Qt callbacks when possible so failures remain visible to the runner.

## Commands and execution status

The following are command references, **not checks executed by this documentation pass**.

| Purpose | Command / source | Prerequisites and limits |
| --- | --- | --- |
| Source launch | `.\.venv\Scripts\python.exe -m clickless` from [README](../../README.md) | Windows and installed dependencies; opens persistent app state unless isolated. |
| Build executable | `powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1` from README | Existing .venv, PyInstaller, bundled assets; replaces root executable. |
| Focused unittest syntax | `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_usage_graph.py -k test_daily_points_follow_calendar_order` | Derived from unittest and current test names, not a repository-maintained script or permission to run this existing test. Substitute only the newly written, approved test target for the active change. |

No configured lint/format command or CI workflow was identified in the inspected build metadata. Do not invent a mandatory toolchain from that absence.

## Coverage by change

For behavior, cover the normal path, failure and relevant invariant. For storage, include disposable save/reopen and rollback. For UI, include affected focus, rebinding, resizing and themes. For background work, include replacement, cancellation and closing while pending.

The project's minimum five tests does not mean five copies of implementation details: each needs a distinct behavior and explanation. Present the plan first. Do not expand the run to unrelated existing tests without authorization.

## Gaps and manual checks

[BackupUsageTests](../../tests/test_backup_usage.py) covers daily-history restore and related usage edge cases. Those assertions do not by themselves establish every catalog field, cross-app rollback, path rejection or backup app-selection filtering. [BackupExportHeadingTests](../../tests/test_backup_export_headings.py) covers H1 export headings and H2 backup rejection. Version-merge tests mock version identities, so they do not establish native discovery or executable-version parsing. [Discovery-refresh](../../tests/test_discovery_refresh.py), [discovery name and schedule](../../tests/test_discovery_ignores_shortcuts.py), and [uninstalled-application](../../tests/test_uninstalled_apps.py) tests drive `on_discovered` with explicit records or a fake registry. They do not read the live uninstall list. [Application and priority dropdown tests](../../tests/test_application_picker.py) check offscreen popup placement and that priorities 1 through 10 fit. They do not replace a look at the native Windows menu. [Catalog layout tests](../../tests/test_catalog_layout.py) check sidebar drag persistence, cancellation, stacking and density. Group-header drag and header-click sorting still need separate verification. Native hook installation, privilege behavior, global registration conflict and complete shutdown are not established by offscreen fixtures. Accessibility tests do not equal a screen-reader audit. See [KNOWN_ISSUES](../KNOWN_ISSUES.md) for evidence and consequences.

Feature pages provide repeatable manual recipes. They are unexecuted until a task explicitly performs them. Report exact selected checks, results and limitations; never describe an inspection as a passing run.
