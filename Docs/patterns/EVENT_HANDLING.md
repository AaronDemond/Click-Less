# Event handling and input routing

## Observer → UI

[Bridge](../../clickless/ui.py) is the Qt boundary for applications found, chords, usage IDs, performed-search keys, Finder invocation and errors. MainWindow connects handlers during initialization, before starting the observer. Worker-side callbacks emit these signals; handlers perform UI and Store work on the receiving side.

Chord payloads carry keys, Foreground and observed monotonic time. Matching uses the observation time so queued pre-prompt input cannot complete a newer prompt. Usage payloads are shortcut IDs, not arbitrary typed text.

The observer's callback lifetime follows the main window and its Windows message loop. UsageDialog adds a QObject-bound usage slot and uses delete-on-close. Theme-aware icons similarly connect via widget-owned QObject helpers.

## Input modes

| Mode | Target-app input | Ordinary usage | Owner / cleanup |
| --- | --- | --- | --- |
| Normal work, practice stopped | Passes through | Matches saved app and System Wide rows, including disabled practice rows, except detected text-field typing | UsageMatcher context resets on app/PID change or ignored field typing. |
| Automatic prompt/grace | Matching chord or sequence-prefix input consumed | Blocked input excluded | PracticeInterception reservation, completion/deadline and explicit clear. |
| Train | Consume the current answer and eligible Escape skip | All input excluded while `observer.training` | No grace after completion or expiry. Skip and stop clear the reservation. |
| Editor recording | Captured own-app keys consumed | Recording excluded | stop_capture, focus loss, editor close or app switch. |
| Main-table performed search | Captured foreground search keys consumed | Matching state reset | FocusIn installs search_capture; FocusOut clears it. |
| Finder hotkey | Registered global hotkey or hook fallback | Hook fallback resets matcher | Finder refocus/presentation; native unregistration at observer exit. |

Canonical code: [WindowsObserver._listen/observe_usage](../../clickless/windows.py), [PracticeInterception](../../clickless/interception.py), [MainWindow.on_chord/eventFilter](../../clickless/ui.py).

## Precedence and edge cases

The hook ignores injected input. On nonmodifier key-down, Finder handling precedes performed-search capture; training Escape skip precedes ordinary matching/capture. It computes interception before ordinary usage. After interception, `observe_usage` can still drop detected text-field typing before `UsageMatcher.match`. That detection always runs the Win32 caret/class check and the UI Automation focused-element check. Recording, sequence-listening and target-chord delivery then determine emitted chord events.

For a chord, `PracticeInterception.intercept` requires the exact key set, including modifiers, and the same executable path as the prompt. For a sequence it keeps the longest suffix that can start the answer. For example, typing `aaab` for `aab` consumes all four characters and completes once. A character that cannot continue or restart the sequence passes through. The hook uses the same foreground and observation time for interception and sequence delivery.

A suppressed nonmodifier key stays suppressed through repeat and release even when scoring advances the prompt. Standalone modifiers follow a [different release path](../KNOWN_ISSUES.md#training-shortcut-consumption). Character translation uses the foreground keyboard layout. Chord comparisons use normalized virtual modifiers.

Finder can be refocused without replacing its query. Escape is context-specific: canceling an in-progress catalog group drag (application event filter, consumed), main-window focus clearing, recording cancellation or individual-key input, performed-search query, Finder dismissal, or Train skip/answer. See [keyboard inventory](../ui/KEYBOARD_SHORTCUTS.md).

While a group drag is active, the same filter also consumes left-button move and release so the overlay keeps the pointer after it leaves the header. Close calls `_cancel_group_drag` before tearing down the table.

## Prevent duplicate writes and stale controls

Row controls save from their own signals. During delegate rebinding, QSignalBlocker prevents setters from triggering saves. Recycled widget callbacks resolve current `widget.sid`, not the row that originally created the widget. Priority/favorite rollback also blocks signals.

Evidence: [UiTests.test_scrolling_rebinds_controls_and_keeps_offscreen_changes](../../tests/test_ui.py), `test_delete_preserves_unaffected_row_and_controls`, and [ImportTests.test_modifier](../../tests/test_import.py). For a new listener, check close/reopen and confirm one delivery per action; for a row control, check reuse after scrolling/deletion.
