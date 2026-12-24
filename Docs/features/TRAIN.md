# Train

Train is a focused sequence of prompts with a score. Correct shortcuts perform real actions in the foreground application. It shares matching and reminder components with automatic practice but does not share its input-suppression behavior.

## Implementation map

| Responsibility | Source and symbols |
| --- | --- |
| Setup and session ownership | [ui.py](../../shortcutmaster/ui.py): `choose_training`, `training_candidates`, `training_tick`, `finish_training` |
| Correct response / skip | `MainWindow.on_chord`, `skip_training`; observer `skip_prompt` |
| Weighted choice and matching | [trainer.py](../../shortcutmaster/trainer.py): `choose_training_shortcut`, `key_pressed` |
| Pass-through and usage exclusion | [windows.py](../../shortcutmaster/windows.py): `training`, `observe_usage`, hook callback |

## Setup and selection

Train requires at least one enabled, unmuted, nonreference shortcut. The dialog chooses Random app or Choose app, categories, optional favorites-only, hard mode and response time. Category matching is case-insensitive. Hard mode hides keys. Response time is 1–3600 seconds.

Random app selects an app for the session, not a new app for every prompt. The System Wide selection has special meaning in `training_candidates`: it initially draws from all apps; `training_tick` narrows to System Wide plus the active app. A specific app selection takes that app's rows. Document this implementation distinction rather than assuming automatic-practice scope rules apply unchanged.

Starting clears the old automatic prompt and interception reservations, stops editor capture, sets observer training mode and resets score/last selection. The user switches to the target app before the first prompt is created.

## Session transitions

| Given | Action | Result |
| --- | --- | --- |
| Waiting with no prompt | Eligible target app becomes active | Choose weighted candidate and start its deadline. |
| Correct response in target app | Matcher accepts | Increment session score, hide old reminder, immediately try next prompt. |
| Active prompt | Skip button or eligible Escape | Advance without score; next choice avoids skipped row when alternatives exist. |
| Prompt itself expects Escape | Press Escape | Treat as answer; use Skip button to skip. |
| Deadline expires | Timer/event observes expiry | End training and show score summary. |
| No candidates remain | Next selection | End with explanatory message. |
| Train command while active | Activate | Stop and summarize session. |

A pending training prompt retains its deadline while focus is elsewhere; it is not paused by switching away. Wrong-app input cannot complete it. This differs from automatic scheduling's pending-prompt cancellation rules.

Repeat weighting subtracts the minimum candidate weight from the previous row. Skipping sets that row's next weight to zero. A sole candidate remains selectable. Priority influences relative selection weight, not a guarantee of exact counts in a short run.

## Side effects and lifetime

Ordinary target shortcuts pass through and may modify or close target content. The special Escape skip is consumed when applicable. Observer training mode excludes all ordinary usage matching during training, not just successful answers. The score is transient and never added to stored usage.

Finishing restores trainer configuration from practice settings, clears training/pending/skip state and hides the reminder. The separate automatic-practice running flag determines whether automatic practice resumes on subsequent ticks.

## Evidence and repeatable check

[TrainerTests.test_training_weights_repeats_and_skip](../../tests/test_core.py) asserts weight changes and the single-candidate case. [ImportTests.test_dialog_and_editor](../../tests/test_import.py) drives the training setup and response path, asserts cleared interception and zero uses. This is not complete native-hook or modal-dialog coverage.

For an approved manual check, use a scratch document and harmless shortcuts: complete one prompt, skip one, switch away during a deadline, and end the session. Verify score and unchanged usage separately. See [testing conventions](../testing/CONVENTIONS.md) and [automatic practice](AUTOMATIC_PRACTICE.md).
