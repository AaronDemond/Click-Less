# Show Correct Keys V1

**Status** - Draft specification for review\
**Date** - 2026-12-27\
**Product** - Click Less / Learning Shortcuts\
**Scope** - Show the right shortcut after a hidden-key prompt is missed, in Train and in Passive training\
**Builds on** - [Needs Practice Training V1](Needs%20Practice%20Training%20V1.md), [Score V1](Score%20V1.md), [Train](../features/TRAIN.md) and [Automatic practice](../features/AUTOMATIC_PRACTICE.md)

## 1. User experience

A prompt asks for **Save** with the keys hidden. You run out of time. Instead of vanishing, the reminder stays where it is for three seconds and shows **Ctrl + S**. Then training moves on.

- **In Train with Hard mode**, the same happens when you skip. When the session ends, the closing message lists each shortcut you missed with its keys.
- **In Passive training**, the reminder shows the keys for three seconds and closes. You carry on working.

Scoring does not change. A miss is recorded as it is today, and looking at the answer adds nothing.

### Agreed behavior

| Decision | V1 contract |
| --- | --- |
| Train, Hard mode | Show the keys for about three seconds after a timeout or skip, then continue. |
| Passive training | Show the keys after a miss too. Added on 2026-12-27. |
| End of a Train session | List the missed shortcuts and their keys. |
| Scoring | Unchanged. |
| Left out | Retyping the answer, and automatic repeats of missed shortcuts. |

### Decisions proposed by this spec

| Decision | Proposed V1 behavior | Section |
| --- | --- | --- |
| What counts as a miss in Passive | Running out of time. Closing the reminder or switching applications hides it at once, as today. | [2](#2-when-the-answer-is-shown) |
| Pressing the shown shortcut | Click Less blocks it while the answer is on screen, so trying it cannot save, close or delete anything. | [3.2](#32-pressing-keys-while-the-answer-is-shown) |
| Moving on sooner | In Train, **Next** or Escape ends the wait early. | [3.3](#33-moving-on-sooner) |
| Ordinary Train | It still ends at the first timeout. The answer appears in the closing message. | [4.2](#42-ordinary-train-sessions) |
| Length of the list | Up to 10 shortcuts, then a count of the rest. | [4.3](#43-the-closing-message) |

## 2. When the answer is shown

The rule is: **the prompt was missed, the keys were still hidden, and the session has not ended.**

| Event | Train, Hard mode | Passive, Hide shortcut or Reveal button |
| --- | --- | --- |
| Correct answer | No answer view | No answer view |
| Time runs out | Shown in a Needs Practice session. An ordinary session ends instead. | Shown |
| Skip button or Escape | Shown | Not available in Passive |
| Reminder closed with X | The session ends. The shortcut is in the closing list. | Hidden at once |
| Application switched before time ran out | The prompt keeps running, as today | Hidden at once |
| Session or Passive training stopped | The session ends. An open prompt is in the closing list. | Hidden at once |
| **Reveal shortcut** clicked, then time runs out | Not available in Hard mode | Hidden at once, because the keys were already showing |

Nothing changes when the keys were visible from the start: Train with Hard mode off, or Passive with **Show shortcut**.

Closing the Passive reminder is stored as a miss by [Score V1](Score%20V1.md), but it also means “go away”. Holding it on screen for another three seconds would ignore that.

If time runs out in Passive and another application is already in front, record the miss as today and hide the reminder without showing the answer.

## 3. The answer view

### 3.1 What it looks like

Reuse the open reminder at its current position and size. Do not open a second window, and do not call `present` again, since that can move it.

| Part | During the answer view |
| --- | --- |
| Heading | **Missed · here is the shortcut**, or **Skipped · here is the shortcut** |
| Action | Unchanged |
| Middle | The key caps replace “Recall the shortcut from memory” or the **Reveal shortcut** button |
| Footer, Train | “Editor · Continues in 3s” |
| Footer, Passive | “Editor · Closes in 3s” |
| Skip button, Train | **Next · Esc**, or **Next** when the shown shortcut is Escape itself |
| Close button | Unchanged |

- Use one constant, `ANSWER_SECONDS = 3.0`. It is not a setting in V1. The main timer ticks every 250 ms, so the view can last up to a quarter of a second longer.
- The three seconds start when the answer appears, not at the prompt's deadline.
- The reminder still never takes keyboard focus.
- The result is stated in words, so it does not depend on color.

### 3.2 Pressing keys while the answer is shown

People will try the shortcut as soon as they see it. In Train, the reservation on the requested shortcut is released when a prompt ends, so without a change that key press would reach the application. After a missed **Close window**, it would close the window.

While the answer is on screen, keep blocking the shown shortcut in the prompt's application, in both modes. Other keys work normally.

| Input during the answer view | Result |
| --- | --- |
| The shown shortcut, in the prompt's application | Blocked. No point, no trial, no Times Used. The view stays until its time is up. |
| The shown shortcut, in another application | Works normally |
| Any other shortcut | Works normally |
| Characters of a shown typed sequence | Matching characters are blocked, as during a prompt |

The reservation ends with the view in both modes. In Passive, this replaces the present three-second grace period after a timeout and lasts at least as long. The grace period after a correct answer stays.

### 3.3 Moving on sooner

In Train, clicking **Next** or pressing Escape in the prompt's application ends the view and continues. That Escape is consumed. If the shown shortcut is Escape, pressing it is blocked under section 3.2 and only the button moves on.

In Passive, the X closes the view. Escape is left alone, as it is during a Passive prompt.

### 3.4 What ends the view

| Event | Result |
| --- | --- |
| Three seconds pass | Train continues when the target application is in front. Passive hides the reminder. |
| **Next** or Escape in Train | Continue now |
| X in Train, Stop Training, or Ctrl+T in Click Less | End the session. No extra miss, because the prompt was already settled. |
| X in Passive, stopping Passive training, or starting Train | Hide the reminder. Nothing is stored. |
| Switching applications in Passive | Hide the reminder. Nothing is stored. |
| Switching applications in Train | The view finishes its time. The next prompt waits for the target application. |
| Saving changed practice settings in Passive | Hide the reminder, as for an open prompt |
| The shown shortcut is edited, turned off or deleted | Saving an edit ends a Train session or hides the Passive reminder, as today. Otherwise the view finishes its time. |

No new prompt can appear during the view. In Passive, hold the scheduler while the answer is shown. The interval can be as short as 6 seconds while a prompt can last much longer, so the next prompt may already be due.

## 4. Train sessions

### 4.1 Needs Practice sessions

After a timeout, keep the current order: store the miss, count it, apply the Skip rule and check whether anyone is there. Then show the answer instead of choosing the next prompt.

If the unattended rule ends the session, do not show the view. The missed shortcuts are in the closing message. Because the answer view sits between prompts, an unattended session at 30 seconds per prompt now ends after about 63 seconds instead of 60. It still stores two misses.

### 4.2 Ordinary Train sessions

With Hard mode on, a skip shows the answer and continues. A timeout still ends the session with “Time is up”, and the closing message shows the missed keys. This keeps the rule agreed on 2026-12-27 that ordinary Train ends at its first timeout.

### 4.3 The closing message

In every Hard mode session with at least one miss, add the list below the result:

> Training stopped
>
> Editor: 7 successful shortcuts, 3 missed.
>
> Shortcuts to review:\
> Save: Ctrl + S (missed 2 times)\
> Find in files: Ctrl + Shift + F

- **Included:** timeouts, skips, and a prompt still open when the session ends. These are the events a Needs Practice session already counts as missed.
- **Order:** most misses first, then the order in which they were first missed.
- **Repeats:** list a shortcut once. Add the count only when it is two or more.
- **Limit:** show 10, then “and 4 more”.
- **System Wide sessions** can prompt for several applications. Add the application's name to a line when it differs from the one in the result.
- **Result line:** ordinary sessions keep their current wording, without a missed count. Only the list is added.
- **No misses, or Hard mode off:** the message is the same as today.

Read the action and keys from the catalog when the session ends, so a shortcut that was just edited shows its new keys. Leave a deleted shortcut off the list. The missed count does not change.

Format keys with `key_text` in [finder.py](../../clickless/finder.py), which already handles combinations and typed sequences. Show the message as plain text, because an action can contain characters such as `<`.

## 5. Scoring

No stored outcome changes, and nothing is written during the answer view.

| Event | Stored outcome |
| --- | --- |
| Timeout | `fail` |
| Skip in Train | `skip` |
| Anything during the answer view | Nothing |

Settle the prompt **before** showing its keys. `record_score_outcome` reads `reminder.revealed`, so showing the keys through `Reminder.reveal` first would store the miss as if the user had clicked **Reveal shortcut**.

### A small existing gap to close

A Passive miss can be lost today. If the requested shortcut is pressed after the deadline but before the next timer tick, `Trainer.key_pressed` clears the prompt. The following tick then finds no prompt and stores nothing. The window is about a quarter of a second.

The answer view would disappear in the same case, so both paths must share one Passive timeout handler. As a result, these late misses will be recorded, as Score V1 intends. This was found by reading the code and has not been reproduced.

## 6. State and storage

No database, backup or setting change is needed.

| Value on `MainWindow` | Purpose | Cleared |
| --- | --- | --- |
| `answer_prompt` | A `Prompt` for the missed shortcut and executable. `started` is now and `deadline` is three seconds later. `None` when no answer is shown. | In `cancel_prompt`, and when the view ends |
| `training_missed_ids` | Miss count per shortcut ID, in order of first miss, for Hard mode sessions | At session start and end |

Keep `trainer.pending` empty during the view. Much of the app treats a pending prompt as unsettled and would record another miss.

## 7. Failure states

| Condition | Response |
| --- | --- |
| The miss cannot be saved | Show the answer anyway and continue, as Train does today. |
| The catalog cannot be read when the session ends | Build the list from the shortcuts already in memory. |

## 8. Implementation map

| Area | Source and current symbols | Change |
| --- | --- | --- |
| Reminder | [ui.py](../../clickless/ui.py): `Reminder` | Add a method that shows the keys, heading and answer countdown without setting `revealed`. |
| Start and end of the view | [ui.py](../../clickless/ui.py): `arm_prompt`, `cancel_prompt` | Add one method to start the view and one to end it. Clear `answer_prompt` in `cancel_prompt`. |
| Train | [ui.py](../../clickless/ui.py): `handle_training_timeout`, `skip_training`, `training_tick`, `finish_training`, `_forget_removed_apps` | Show the answer before continuing, hold new prompts, and build the list. |
| Passive | [ui.py](../../clickless/ui.py): `tick`, `on_chord` | Add the shared timeout handler, hold the scheduler and hide on an application switch. |
| Escape | [ui.py](../../clickless/ui.py): `on_chord` | Accept Escape for `answer_prompt` when `trainer.pending` is empty. |
| Unchanged | [trainer.py](../../clickless/trainer.py), [interception.py](../../clickless/interception.py), [windows.py](../../clickless/windows.py), [storage.py](../../clickless/storage.py) | None expected |

**Blocking needs no new mechanism.** Call `interception.arm(answer_prompt, training=True)` in both modes. That blocks the shown shortcut until the deadline with no grace period afterward. In Train, also set `observer.skip_prompt` to `answer_prompt`, so the hook consumes Escape within the same three seconds.

**Details that are easy to miss**

- `tick` hides the reminder whenever it is visible with no pending prompt. Unless the answer view is checked first, Passive answers will vanish within 250 ms.
- `cancel_prompt` hides the reminder and clears the reservation. Call it before starting the view, never after.
- Set `observer.sequence_listening` to false during the view. Interception still reads the characters it needs.
- `finish_training` counts an extra miss when a prompt is pending. Read that prompt's ID before `cancel_prompt` clears it.
- `save` calls `finish_training` before it reloads the catalog, so `self.shortcuts` can still hold the old keys. Read from `Store` for the list.
- An Escape pressed before the answer appeared must not close it. Compare `observed_at` with `answer_prompt.started`.
- Reset the **Skip** label and heading for the next prompt. `training_tick` already sets both.

**Suggested order**

1. Add the reminder method and the start and end of the view.
2. Connect Train timeouts and skips, including **Next** and Escape.
3. Add the shared Passive timeout handler and the scheduler hold.
4. Add the closing list.

### Layout

Check the view at the minimum reminder size of 300 by 150, in every theme and in Large mode. The longer headings may be shortened with an ellipsis there, which `ElidingLabel` already does. The key caps must stay fully visible.

## 9. Verification

### 9.1 Proposed tests

This is a proposal, not approval to write tests. [AGENTS.md](../../AGENTS.md) requires the plan to be confirmed before any test is written or run, and only the new tests should be run.

**Standard behavior**

1. **Needs Practice timeout.** A missed prompt stores one `fail`, shows its keys, and gives way to the next prompt after three seconds.
2. **Passive timeout.** With **Hide shortcut**, a missed prompt stores one `fail`, shows its keys, and closes after three seconds.
3. **Closing list.** One shortcut missed twice and another skipped once are listed in that order, with the right keys and count.

**Edge cases**

4. **Trying the answer is harmless.** Pressing the shown shortcut is blocked in Train and Passive. It adds no point, trial or use. Once the view ends, the shortcut works again.
5. **Moving on.** Escape and **Next** each continue at once and store nothing extra. When Escape is the shown shortcut, it does not move on.
6. **Stopping during the view.** Stop Training adds no second miss for the shortcut on screen.
7. **Leaving in Passive.** Switching applications or closing the reminder hides the answer at once. Closing or switching before the deadline never shows it.
8. **Keys already visible.** Train with Hard mode off, Passive with **Show shortcut**, and a revealed prompt show no answer view.
9. **No overlap.** A Passive prompt that is already due waits until the answer closes.
10. **Late key in Passive.** Pressing the shortcut just after the deadline stores one `fail` and shows the answer.
11. **Ordinary Train.** A timeout still ends the session, and the message contains the missed shortcut's keys.
12. **Unusual text.** An action containing `<b>` appears literally. A deleted shortcut is left out. The eleventh missed shortcut becomes “and 1 more”.

### 9.2 Existing checks affected

From reading them, none should need changing. They cover skips and timeouts, so they are the ones to watch:

- [test_prompt_interception.py](../../tests/test_prompt_interception.py), [test_adaptive_selection.py](../../tests/test_adaptive_selection.py) and [test_adaptive_selection_spec.py](../../tests/test_adaptive_selection_spec.py) expect the next prompt immediately after a skip. They run with Hard mode off, where nothing changes.
- [test_score_v1.py](../../tests/test_score_v1.py) skips and times out in Hard mode, but checks the stored outcomes, which do not change.

### 9.3 Manual check on Windows

In a scratch document, with a separate data folder, use two harmless shortcuts. In a Needs Practice session, let one time out and press its keys while they are shown. Skip the other and press Escape to move on. Stop and read the list. Then run Passive training with **Hide shortcut** and the shortest interval, miss a prompt, and switch applications during the next answer. Repeat at the smallest reminder size and in Large mode.

### 9.4 Documentation affected

If this is built, these pages will be out of date. Update them only when asked: [Train](../features/TRAIN.md), [Automatic practice](../features/AUTOMATIC_PRACTICE.md), [Event handling](../patterns/EVENT_HANDLING.md) and [Keyboard shortcuts](../ui/KEYBOARD_SHORTCUTS.md). Section 10 of [Needs Practice Training V1](Needs%20Practice%20Training%20V1.md) lists this feature as outside its version and would need a link here.

## 10. Outside this version

- Asking the user to type the answer before continuing
- Repeating missed shortcuts later in the same session
- A setting for how long the answer stays, or for turning it off
- A list of missed shortcuts for Passive training
- Letting ordinary Train continue after a timeout
- Starting a new session from the closing list

V1 is complete when a user who misses a hidden shortcut, in Train or Passive training, sees the right keys before moving on, can safely try them, and has the same score as before.
