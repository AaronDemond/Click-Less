# Train

Train gives you a series of timed prompts and a session score. Click Less consumes the requested chord or matching sequence characters in the target app. Other shortcuts can still act on your work.

## Implementation map

| Responsibility | Source and symbols |
| --- | --- |
| Setup and session ownership | [ui.py](../../clickless/ui.py): `choose_training`, `training_candidates`, `training_tick`, `finish_training` |
| Correct response / skip | `MainWindow.on_chord`, `skip_training`; observer `skip_prompt` |
| Next-shortcut choice and matching | [trainer.py](../../clickless/trainer.py): `choose_training_shortcut`, `key_pressed`; [Adaptive selection](ADAPTIVE_SELECTION.md) |
| Prompt routing | `MainWindow.arm_prompt`, `cancel_prompt` and [PracticeInterception](../../clickless/interception.py) |
| Hook and usage exclusion | [windows.py](../../clickless/windows.py) uses `skip_prompt` for Escape and checks `training` in `observe_usage` |

## Setup and selection

Choose **Train now** or press Ctrl+T. The time field sits beside **Start** and Cancel, with seconds in the label. During a session the footer action becomes **Stop Training**. Ctrl+T also stops the session.

Train requires at least one enabled, unmuted, nonreference shortcut. The dialog chooses Random app or Choose app, categories, optional favorites-only, hard mode and response time. Category matching is case-insensitive. Hard mode hides keys. Response time is 1–3600 seconds.

Random app selects an app for the session, not a new app for every prompt. The System Wide selection has special meaning in `training_candidates`: it initially draws from all apps; `training_tick` narrows to System Wide plus the active app. A specific app selection takes that app's rows. Document this implementation distinction rather than assuming automatic-practice scope rules apply unchanged.

Starting clears the old automatic prompt and interception reservations, stops editor capture, sets observer training mode and resets score/last selection. The user switches to the target app before the first prompt is created.

## Session transitions

| Given | Action | Result |
| --- | --- | --- |
| Waiting with no prompt | Eligible target app becomes active | Choose the next shortcut with Adaptive Selection and start its deadline. |
| Correct response in target app | Matcher accepts | Increment session score, hide old reminder, immediately try next prompt. |
| Active prompt | Skip button or eligible Escape | Advance without score; next choice avoids skipped row when alternatives exist. |
| Prompt itself expects Escape | Press Escape | Treat as answer; use Skip button to skip. |
| Deadline expires | Timer/event observes expiry | End training and show score summary. |
| No candidates remain | Next selection | End with explanatory message. |
| Train command while active | Activate | Stop and summarize session. |

A pending training prompt retains its deadline while focus is elsewhere; it is not paused by switching away. Wrong-app input cannot complete it. This differs from automatic scheduling's pending-prompt cancellation rules.

Shared Adaptive Selection cooldown decides ordinary Train repeats. Cooldown is applied first. After Skip, the next choice cannot be that skipped shortcut if another eligible shortcut exists, including when cooldown is 1. A sole remaining shortcut can still be chosen. Skip also counts as a displayed prompt in the shared cooldown history. Priority remains an input to the selected mode. It does not guarantee exact counts in a short run.

## Side effects and lifetime

Train has no grace period. Once a prompt is answered, skipped, stopped or expired, a fresh press of its shortcut can reach the app unless the next prompt requests it again. Holding the answer key through a prompt change still scores only once. See [event handling](../patterns/EVENT_HANDLING.md) for repeat and release handling.

While `observer.training` is set, even shortcuts that reach the app are excluded from Times Used. The score lasts only for the session.

Finishing restores trainer configuration from practice settings, clears training/pending/skip state and hides the reminder. The separate automatic-practice running flag determines whether automatic practice resumes on subsequent ticks.

## Evidence and repeatable check

[TrainerTests.test_training_weights_repeats_and_skip](../../tests/test_core.py) still asserts the old priority weights and repeat reduction; see [known issues](../KNOWN_ISSUES.md#adaptive-selection-v1). [AdaptiveSelectionTests.test_train_skip_avoids_the_skipped_shortcut_when_cooldown_is_one](../../tests/test_adaptive_selection.py) covers the current Skip rule. [PromptInterceptionTests](../../tests/test_prompt_interception.py) exercises the hook callback with simulated input. See [known gaps](../KNOWN_ISSUES.md#training-shortcut-consumption) for a conflicting older assertion and native verification limits.

In a scratch editor, enable Ctrl+A and another harmless shortcut for the editor, start Train, select part of a line and wait for a Ctrl+A prompt. Press Ctrl+A and hold A briefly. Expect one point and an unchanged selection. Once a different prompt appears, release and press Ctrl+A again. Expect Select All to work and Times Used to remain unchanged. See [testing conventions](../testing/CONVENTIONS.md).
