# Automatic practice

Automatic practice shows occasional prompts while the user works in eligible applications. Ordinary usage observation has a separate lifetime and continues while practice is stopped.

## Implementation map

| Responsibility | Source and symbols |
| --- | --- |
| Session scope and settings | [ui.py](../../clickless/ui.py): `choose_practice_apps`, `practice_dialog`, `set_practice_running` |
| Scheduling and matching | [trainer.py](../../clickless/trainer.py): `configure`, `tick`, `eligible`, `key_pressed` |
| Next-shortcut choice | [Adaptive selection](ADAPTIVE_SELECTION.md), [selection.py](../../clickless/selection.py) |
| Popup | `Reminder`, `MainWindow.tick`, `on_chord` in ui.py |
| Input reservation | [interception.py](../../clickless/interception.py): `PracticeInterception`; [windows.py](../../clickless/windows.py): hook callback |

## Eligibility and timing

Practice starts stopped. **Passive training**, Ctrl+B and the tray's **Begin automatic practice** open one dialog. Choose a mode and press **Begin**. Cancel leaves the session stopped and discards draft changes.

| Mode | Scope |
| --- | --- |
| All apps | Default each time. No application restriction. |
| Choose apps | Search eligible applications and check at least one to enable Begin. Filtering retains checks. System Wide rows participate within those apps. |
| Favorites | Eligible favorites across all apps for this session. Disabled when none qualify. |

The picker restores the [last confirmed app list](../architecture/STATE_MANAGEMENT.md#ownership-map) when returning to Choose apps. The catalog tabs do not set this scope. **Stop passive**, Ctrl+B or the tray's End action stops prompting. [PracticeDialogTests](../../tests/test_practice_dialog.py) covers all three modes, restoration, cancellation and missing favorites.

Candidates must be enabled, unmuted and nonreference, with favorite required when selected. They must belong to System Wide or match the active executable/alias. Explicit app selection first requires the foreground app to match a selected non-System app; System Wide shortcuts then participate inside that scope.

The UI ticks every 250 ms. Trainer uses monotonic time, a configured interval in minutes, a probability draw and [Adaptive Selection](ADAPTIVE_SELECTION.md). It declines prompts when the foreground process is Click Less, no executable is known, idle time is at least 60 seconds, or the app has been stable for less than five seconds. After those checks, the selected Adaptive Selection mode chooses among the eligible shortcuts, after shared cooldown. Catalog priority remains an input to that mode.

Settings defaults are chance 0.5, interval 5 minutes, response 30 seconds and visible keys. Adaptive Selection defaults are Mode 1, lifetime accuracy, recent `N = 20` and cooldown `C = 10`. UI bounds are chance 0–1, interval 0.1–1440 minutes and response 1–3600 seconds. Do not mistake Trainer's standalone initial 15-second check constant for configured application behavior: MainWindow calls `configure`.

## Prompt lifecycle and input effects

A Prompt contains the selected Shortcut, executable, start time and deadline. Pending prompts cancel on expiry, missing/ineligible row or foreground mismatch. Matching rejects pre-prompt or expired input, wrong app/own process and extra modifiers. Sequences maintain exact character progress.

The hook consumes the requested chord or matching sequence characters in the prompt app. Only automatic practice keeps blocking repeats for three seconds after success or timeout. This grace period starts at the observed answer time on success or at the deadline on timeout. During grace, the answer can no longer earn credit.

A successful response hides the reminder and updates status without increasing Times Used. Early cancellation, including a foreground mismatch detected before expiry, clears the reservation immediately. Ending automatic practice outside Train or starting Train also clears any remaining grace. A new prompt replaces the old reservation.

## Shared state and invariants

Train and automatic practice share Trainer, Reminder and Adaptive Selection cooldown history; Train takes precedence in the main timer. Reminder geometry is shared and persisted. Favorites-only candidates may disappear during a session; removing the active prompt's favorite clears relevant pending state.

See [mode routing](../patterns/EVENT_HANDLING.md) for input precedence and [state management](../architecture/STATE_MANAGEMENT.md) for persistence boundaries.

## Evidence and repeatable check

[TrainerTests](../../tests/test_core.py) asserts eligibility, timeout, app changes, idle/stability thresholds and pre-prompt rejection. `test_automatic_practice_uses_priority` still expects the old priority-only weights; see [known issues](../KNOWN_ISSUES.md#adaptive-selection-v1). [AdaptiveSelectionTests](../../tests/test_adaptive_selection.py) covers the current Mode 1 mixed-accuracy draw. [UiTests.test_usage_is_saved_and_refreshed](../../tests/test_ui.py) checks that practice/grace/training input does not add ordinary uses. [ImportTests.test_dialog_and_editor](../../tests/test_import.py) checks that starting Train clears old interception.

[PromptInterceptionTests](../../tests/test_prompt_interception.py) checks immediate repeat suppression after success and release after switching away and back across a practice tick.

A controlled check should use a disposable store and a harmless shortcut in a scratch target app: confirm no prompt before Begin, prompt eligibility under selected app scope, consumed response, unchanged usage count and End behavior. Real hook behavior needs Windows; pure Trainer assertions alone do not establish OS-level suppression.
