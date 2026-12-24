# Automatic practice

Begin starts occasional prompts while the user works in eligible applications. End stops prompting. Ordinary usage observation has a separate lifetime and continues while practice is stopped.

## Implementation map

| Responsibility | Source and symbols |
| --- | --- |
| Session scope and settings | [ui.py](../../shortcutmaster/ui.py): `choose_practice_scope`, `choose_practice_apps`, `practice_dialog`, `set_practice_running` |
| Scheduling and matching | [trainer.py](../../shortcutmaster/trainer.py): `configure`, `tick`, `eligible`, `key_pressed` |
| Popup | `Reminder`, `MainWindow.tick`, `on_chord` in ui.py |
| Input reservation | [interception.py](../../shortcutmaster/interception.py): `PracticeInterception`; [windows.py](../../shortcutmaster/windows.py): hook callback |

## Eligibility and timing

The running flag starts false on every launch. Begin first chooses all eligible shortcuts or favorites only, then an application scope. Confirmed app scope persists; favorites-only is session state. Cancelling either chooser leaves the new session unstarted.

Candidates must be enabled, unmuted and nonreference, with favorite required when selected. They must belong to System Wide or match the active executable/alias. Explicit app selection first requires the foreground app to match a selected non-System app; System Wide shortcuts then participate inside that scope.

The UI ticks every 250 ms. Trainer uses monotonic time, a configured interval in minutes, a probability draw and weighted selection. It declines prompts when the foreground process is ShortcutMaster, no executable is known, idle time is at least 60 seconds, or the app has been stable for less than five seconds. Priority 5 has weight 1 and priority 10 weight 3.25.

Settings defaults are chance 0.5, interval 5 minutes, response 30 seconds and visible keys. UI bounds are chance 0–1, interval 0.1–1440 minutes and response 1–3600 seconds. Do not mistake Trainer's standalone initial 15-second check constant for configured application behavior: MainWindow calls `configure`.

## Prompt lifecycle and input effects

A Prompt contains the selected Shortcut, executable, start time and deadline. Pending prompts cancel on expiry, missing/ineligible row or foreground mismatch. Matching rejects pre-prompt or expired input, wrong app/own process and extra modifiers. Sequences maintain exact character progress.

Automatic practice arms a separate interception reservation. Matching chord input or matching sequence-prefix characters are consumed by the hook so the target app does not perform them. A reservation remains through a three-second grace period after its deadline; successful completion shortens the deadline to completion time. Cancelling Trainer alone does not necessarily remove that reservation.

Successful responses hide the reminder and update status. They do not increment Times Used. Ending automatic practice explicitly clears interception when Train is not active. Starting Train also clears reservations, including grace periods, before allowing real actions.

## Shared state and invariants

Train and automatic practice share Trainer and Reminder; Train takes precedence in the main timer. Reminder geometry is shared and persisted. Favorites-only candidates may disappear during a session; removing the active prompt's favorite clears relevant pending state.

See [mode routing](../patterns/EVENT_HANDLING.md) for input precedence and [state management](../architecture/STATE_MANAGEMENT.md) for persistence boundaries.

## Evidence and repeatable check

[TrainerTests](../../tests/test_core.py) asserts eligibility, priority weights, timeout, app changes, idle/stability thresholds and pre-prompt rejection. [UiTests.test_usage_is_saved_and_refreshed](../../tests/test_ui.py) checks that practice/grace/training input does not add ordinary uses. [ImportTests.test_dialog_and_editor](../../tests/test_import.py) checks that starting Train clears old interception.

A controlled check should use a disposable store and a harmless shortcut in a scratch target app: confirm no prompt before Begin, prompt eligibility under selected app scope, consumed response, unchanged usage count and End behavior. Real hook behavior needs Windows; pure Trainer assertions alone do not establish OS-level suppression.
