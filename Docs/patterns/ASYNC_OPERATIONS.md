# Background and asynchronous work

## Offline search

**Reference:** [SearchWindow](../../clickless/finder.py) and [search.worker](../../clickless/search.py). Each window owns its debounce/poll timers and future; the module owns one ThreadPoolExecutor and cached encoder. MainWindow and ShortcutFinder are separate consumers.

Immediate keyword ranking runs synchronously. After 140 ms, semantic work is submitted; a 25 ms timer reads a completed future and updates UI. No worker manipulates widgets or Store. Startup queues `load_model` through the same worker.

Replacing a request stops old timers, sets its cancellation Event, calls `future.cancel` and drops the pending reference. Encoder checks the Event between batches of 16 missing action embeddings. Cancellation does not interrupt an already-running ONNX call. Shared worker serialization means one window's current computation can delay another window's request.

Model load catches errors, logs and returns None; that result is cached. Search completion catches exceptions and preserves keyword results. There is no automatic model retry UI documented by this implementation.

**Shutdown boundary:** Finder's hide event cancels search and focus retries. MainWindow's close handler calls `cancel_search()` on the main window, then closes Finder. That stops each window's search timers and drops a pending future; it does not shut down the global executor, and it does not cancel search when the main window is only hidden to the tray. Losing focus of the main search field clears performed-key capture; it does not cancel action/semantic search.

## Application discovery

**Reference:** `MainWindow.discover_apps/on_discovered` in [ui.py](../../clickless/ui.py), [discover_applications](../../clickless/windows.py).

A daemon thread scans once at launch when discovery is enabled, and again when Settings **Reload installed applications** calls `discover_apps(manual=True)` or the editor **Refresh installed applications** command calls `discover_apps`. There is no repeating discovery timer. A `discovering` guard prevents overlap. Results cross `Bridge.apps_found`; Store writes and UI updates happen in the receiver. The receiver updates same-ID name, executable and icon fields in place, and runs merge only when the scan contains a new application ID. Names come from uninstall records, not shortcut files. After that merge, an application whose executable file is gone is removed with its shortcuts. An application omitted from the scan stays while its file still exists. See [application discovery](../features/APPLICATIONS.md#behavior).

Closing sets `_closing`. The worker checks that flag before emission; the receiver checks it again. The thread is not explicitly joined. Caught discovery failures yield partial or empty results rather than a user-facing retry workflow.

## Keyboard observer

**Reference:** `WindowsObserver.start/_listen/stop` in [windows.py](../../clickless/windows.py).

The daemon thread owns the Windows hook and message loop. UI callbacks use Bridge signals. `stop` sets a stopping Event, waits up to one second for readiness, posts WM_QUIT when a thread ID exists and joins with a two-second timeout. The loop's finally block unregisters the hotkey and unhooks the listener. A bounded join is not proof that every shutdown completes within that bound.

## Verification

| Scenario | Existing evidence / remaining check |
| --- | --- |
| New scope replaces pending search | [FinderTests.test_semantic_update_and_scope_change](../../tests/test_finder.py) asserts cancellation and new scope. |
| Main-table query cleared during work | [UiTests.test_action_search_by_meaning](../../tests/test_ui.py) checks cancellation. |
| Pre-cancelled semantic request | [SearchTests.test_cancelled](../../tests/test_search.py). |
| Model unavailable | Failure handling is present; keyword ranking has tests, but it does not by itself assert every loader-failure path. |
| Main window closes during work | [UiTests.test_close_cancels_in_flight_main_table_search](../../tests/test_ui.py) and the other close-search tests in that file assert timer/future cancellation and that a leftover `finish_search` does not change the table filter. Executor shutdown and process lifetime remain a [coverage gap](../KNOWN_ISSUES.md). |
| Native hook cleanup/discovery timeout | Source inspection establishes mechanisms; controlled Windows validation remains distinct. |

For new async consumers, identify the owner, request replacement, UI delivery and exit behavior explicitly. Do not copy a lifetime guarantee from a different window.
