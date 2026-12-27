# Finder and search

The global Shortcut Finder looks up saved actions for the application active at invocation plus System Wide. The main table searches the open apps, or the whole catalog in Show all applications. It also offers performed-key search.

## Implementation map

| Responsibility | Source and symbols |
| --- | --- |
| Global invocation | [windows.py](../../clickless/windows.py): RegisterHotKey/hook fallback; [ui.py](../../clickless/ui.py): `toggle_finder` |
| Window, scope and keyboard navigation | [finder.py](../../clickless/finder.py): `ShortcutFinder`, `present`, `dismiss`, `show_matches` |
| Per-window asynchronous state | `SearchWindow.search_actions`, `cancel_search`, `start_search`, `finish_search` |
| Ranking and offline model | [search.py](../../clickless/search.py): `rank`, `keyword_score`, `semantic_matches`, `Encoder` |
| Main table modes | `MainWindow.filter_table`, `reset_search`, `search_performed` |

## Scope and visible behavior

Ctrl+Alt+Shift+S opens Finder. Registered Windows hotkey delivery is preferred; a hook fallback handles registration conflicts. Already-visible Finder is refocused without replacing its query or scope. A fresh presentation reads current saved rows, selects executable/alias matches and System Wide, and clears the previous query.

Disabled and muted rows remain searchable. Reference labels include action, category and displayed expression; ordinary labels use the action. Scope is a presentation-time snapshot, not continuous tracking of whatever becomes foreground while Finder is open.

Up/Down browse visible ranked results while focus stays in the search field. Escape hides Finder and attempts to restore the prior foreground window. Losing activation hides it. Focus retries are bounded and stop on hide.

## Shortcut column

[ResultDelegate](../../clickless/finder.py) paints the same rounded [keycaps](../ui/COMPONENT_CATALOG.md) as the catalog. Chords show plus signs between keys. Typed sequences keep case and order without separators. Finder right-aligns the keys and wraps between them within 40% of the viewport. A long reference wraps inside one cap. The item retains plain text for its tooltip and the encoded keys for painting. Filtering recalculates column width from the remaining items.

[ShortcutKeycapTests](../../tests/test_shortcut_keycaps.py) compares catalog and Finder output and checks narrow sequences and long expressions.

## Immediate and delayed search

Immediate ranking favors exact, prefix and substring matches, then token prefixes, aliases and limited typo tolerance. Blank input returns the scope. Literal matches take priority over semantic similarity; ties retain input order.

A 140 ms debounce submits semantic comparison to a single process-wide executor. Each window polls its own future every 25 ms. The bundled English MiniLM ONNX model loads in the background at startup and uses CPU execution. It encodes missing action texts in batches, caches embeddings and adds context to selected terse actions without changing stored text.

New query, new Finder scope or hiding Finder cancels the prior request using timer stops, a cancellation Event and future cancellation. Closing the main window also cancels the table search through `MainWindow.closeEvent`, then closes Finder. Hide-to-tray leaves the main window process alive and does not cancel that table search. Losing focus of the main search field does not cancel action/semantic search. Running encoding is cooperative; checks occur between batches and before returning. Model-load failure is logged and cached as unavailable; keyword results remain. Search exceptions retain immediate results.

Finder displays ranked order and preserves an explicitly navigated selection if it survives. Main-table action search uses the same returned matches as a set, preserving grouped catalog order (saved `app_order`, then column sort inside each group) instead of reordering by relevance. When a section uses [Needs Practice](NEEDS_PRACTICE.md), those matches are intersected with the current qualifying IDs. The tab count still ignores the search.

## Performed-key search

Click the magnifier or use **Applications → Search by actual shortcut**. Switching modes clears the query and focuses the field. The main table's alternate mode captures input only while its search field has focus in the foreground main window. The hook consumes captured keys. It filters exact chords or typed-sequence prefixes and bypasses semantic search. Escape is captured as an Escape query and then clears focus from the field. Focus loss clears capture.

MainWindow and Finder share only worker/model infrastructure, not query text, timers, pending futures or result maps.

## Invariants, evidence and gaps

[FinderTests.test_semantic_update_and_scope_change](../../tests/test_finder.py) asserts delayed results, retained selection and cancellation on new scope. `test_repeated_hotkey_refocuses_without_losing_query` asserts refocus semantics. [SearchTests](../../tests/test_search.py) checks keyword fallback, thresholds without artificial result cap/padding, model matches and pre-cancelled requests. [ReferenceShortcuts.test_finder_matches_expression_category_and_action_in_scope](../../tests/test_reference_shortcuts.py) checks reference lookup scope.

A repeatable isolated UI check sets a query, starts its pending search, replaces scope and verifies the old cancellation Event is set and old results cannot populate the new scope. Test code already exercises this pattern; native foreground permissions still require Windows review.

[UiTests.test_close_cancels_in_flight_main_table_search](../../tests/test_ui.py) asserts main-window close cancels a submitted table search. Close still does not shut down the shared executor. See [async operations](../patterns/ASYNC_OPERATIONS.md) and [coverage gaps](../KNOWN_ISSUES.md).
