# Needs Practice Training V1

**Status** - Draft specification for review\
**Date** - 2026-12-27\
**Product** - Click Less / Learning Shortcuts\
**Scope** - A Train session limited to the shortcuts on the Needs Practice list\
**Builds on** - [Needs Practice V1](Needs%20Practice%20V1.md), [Score V1](Score%20V1.md), [Adaptive Selection V1](Adaptive%20Selection%20V1.md) and [Train](../features/TRAIN.md)

## 1. User experience

Open **Needs Practice** for an application and choose **Train these**. The Train window opens with that application selected, **Needs Practice only** checked and **Hard mode** on. Press **Start**, switch to the application, and every prompt is a shortcut from the list.

You can reach the same session from **Train now** by checking **Needs Practice only**, next to **Favorites only**.

For example, Editor shows **Needs Practice (12)**. Nine of those shortcuts are activated and three are turned off. The Train window says it will train nine and skip three. During the session you miss Save, and training moves on to another shortcut. You then answer Copy often enough to bring it above the target. The tab drops to **Needs Practice (11)**, but Copy stays in this session. The next session leaves it out.

### Agreed behavior

These points come from the recommendation this spec was requested for, plus the decision on missed prompts made on 2026-12-27.

| Decision | V1 contract |
| --- | --- |
| Entry points | A **Needs Practice only** choice in the Train window, and a **Train these** button on the Needs Practice tab that opens Train with it set. |
| Hard mode | On by default for these sessions, because Train records scores only in hard mode. |
| Session list | Fixed when the session starts. |
| Turned-off shortcuts | Skipped, with a visible count. Never activated automatically. |
| A missed prompt | Record the miss and continue ([section 5.2](#52-a-missed-prompt-does-not-end-the-session)). An ordinary Train session still ends at its first timeout. |
| Left out | Passive training, automatic activation and progress graphs. |

### Decisions proposed by this spec

These fill in details that were still open.

| Decision | Proposed V1 behavior | Section |
| --- | --- | --- |
| Walking away | End the session after two untouched prompts in a row. | [5.3](#53-stopping-when-nobody-is-there) |
| Search | **Train these** uses the whole list. The current search does not narrow it. | [3.1](#31-the-train-these-button) |
| Several applications | Each session trains one application, as Train does today. | [4.2](#42-which-application) |
| Both filters checked | Train only shortcuts that are on the list **and** are favorites. | [4.3](#43-combining-with-favorites-and-categories) |
| End-of-session message | Show successes and misses. | [5.5](#55-ending-the-session) |

## 2. Which shortcuts are trained

### 2.1 Definitions

| Term | Meaning |
| --- | --- |
| Listed | On the Needs Practice list now, using the saved thresholds and the saved **Lifetime** or **Recent** choice. This is `needs_practice_qualifies(shortcut)`, the rule that already drives the tab. |
| Trainable | Listed, and accepted by `Trainer.practice_candidate`: activated, unmuted and not Reference. |
| Turned off | Listed, but not trainable because it is not activated or is muted. |
| Session set | The trainable shortcut IDs captured when **Start** is accepted, after applying the application, favorites and category choices. |

Do not write a second scoring rule. The tab, the button, the Train window and the session set must all use the existing classification in [needs_practice.py](../../clickless/needs_practice.py). Selection keeps its own smoothed accuracy, which decides order and never membership.

### 2.2 Capturing the session set

1. When **Start** is accepted, re-read the statistics once with `refresh_needs_practice_stats()`. A Passive prompt can settle while the Train window is open, so the numbers shown in the window may be slightly old.
2. If the read fails, do not start. See [section 7](#7-failure-states).
3. Resolve the application as described in section 4.2, then store the matching trainable IDs as a `frozenset`.
4. If the set is empty, do not start. Show “No shortcuts match these choices.”
5. Continue with the existing start sequence, including settling any open Passive prompt. A miss recorded by that step does not change the set just captured.

### 2.3 What can change the set during a session

The set can lose shortcuts but never gains any.

| Event during the session | Effect |
| --- | --- |
| A shortcut reaches the target | It stays in the session. The tab count updates as usual. |
| Another shortcut falls below the target | It does not join. |
| The user changes a threshold or switches Lifetime / Recent | No effect on the session. The tab updates. |
| A session shortcut is turned off, and it is not the current prompt | It is not chosen again. If it is turned back on, it can be chosen again. |
| A shortcut that was off at the start is turned on | It does not join. |
| The shortcut in the current prompt is turned off or deleted | The session ends with “Training stopped”, as Train does today. |
| A shortcut is deleted, or an import is undone | Missing IDs are ignored. |
| A shortcut's category changes to one that was not chosen | It is not chosen again, as Train does today. |
| Favorites only is also on, and a shortcut loses its star | It is not chosen again, as Train does today. |
| Applications are merged | Continue with IDs that survive. An ID absorbed by a duplicate is dropped. The surviving duplicate joins only if it was already in the set. |

To get this behavior, keep filtering live candidates through `training_candidates` and add membership in the captured set as one more condition. Do not store copies of `Shortcut` objects.

## 3. The Needs Practice tab

### 3.1 The Train these button

Place **Train these** on the same row as **Lifetime** and **Recent (N)**, after them. It belongs to `needs_practice_window_controls`, so the main strip and each stacked section get their own button. It is visible only when that section uses Needs Practice and is not folded.

| Where it is pressed | Train opens with |
| --- | --- |
| One application, or that application's section in a stack | **Choose app** selected, with that application |
| System Wide | **Choose app** selected, with System Wide |
| Show all applications | **Random app** selected |

- The button uses every trainable shortcut in its scope. Search text and highlighted rows do not narrow it, just as the tab count ignores search.
- It opens the Train window. It does not start a session by itself, so the user can still change the time, categories or application.
- It writes no preference and does not change the search, sort, folding or active tab.

### 3.2 When the button is unavailable

Use [ActionHint](../../clickless/widgets.py), as **Activate all** does, so the reason is still available on hover or click. Check the conditions in this order.

| Condition | Button | Hint |
| --- | --- | --- |
| A training session is active | Disabled | Stop the current training session first. |
| Scores could not be read | Disabled | Practice scores are not available. |
| Nothing in scope is listed | Disabled | There are no shortcuts to train here. |
| Everything listed is turned off | Disabled | All of these shortcuts are turned off. Check the box beside a shortcut to include it. |
| At least one is trainable | Enabled | Train 9 Needs Practice shortcuts in Editor. |

Use “1 Needs Practice shortcut” for one. In Show all applications, end with “in 4 applications”, or name the application if there is only one.

Refresh availability whenever the tab counts refresh, and when a session starts or ends. Turning a listed shortcut on or off already calls `apply_filter`, so the button updates in the same pass.

## 4. The Train window

### 4.1 Needs Practice only

Add a **Needs Practice only** checkbox directly below **Favorites only**. Opening Train from **Train now** or Ctrl+T always starts with it unchecked. The choice is not remembered.

Read the statistics once when the window opens. Then enable the checkbox if at least one shortcut in the catalog is trainable. Otherwise disable it and show one of these notes, in the same style as the existing Favorites note.

| Condition | Note |
| --- | --- |
| Scores could not be read | Practice scores are not available. |
| Nothing is listed | No shortcuts are on the Needs Practice list. |
| Everything listed is turned off | Every shortcut on the Needs Practice list is turned off. |

While it is checked, show a summary that follows the other choices:

| Choices | Summary |
| --- | --- |
| One application, none turned off | Trains 9 shortcuts. |
| One application, some turned off | Trains 9 shortcuts. 3 more are turned off and will be skipped. |
| Random app, four applications match | Picks one of 4 applications with shortcuts to train. |
| Random app, one application matches | Name the application and use the matching one-application wording. |
| Nothing matches | No shortcuts match these choices. |

- The trained count applies the application, favorites and category choices.
- The turned-off count applies the application and favorites choices only. The category list contains only categories with something to train, so a turned-off shortcut's category may not be shown.
- Disable **Start** while nothing matches. Outside Needs Practice, **Start** keeps its current behavior.

### 4.2 Which application

A session still trains one application.

| Mode | Behavior with Needs Practice only |
| --- | --- |
| Choose app | List only applications that own at least one trainable shortcut. Keep the current selection if it still qualifies, otherwise select the first. |
| Random app | Pick from applications that own at least one trainable shortcut in the checked categories. |
| System Wide | Train only shortcuts owned by System Wide, in whichever other application is active. |

The System Wide row differs from ordinary Train, where System Wide also draws from the active application's own shortcuts. Here it must match what the System Wide tab shows. System Wide joins the random pick only when it owns a matching shortcut, which is also how Favorites only works.

### 4.3 Combining with Favorites and categories

**Favorites only** and **Needs Practice only** are independent. With both checked, a shortcut must satisfy both. Changing either one rebuilds the application list, then the categories, then the summary. Keep the chosen application where possible. As today, rebuilding the category list checks every category again.

If the combination leaves no applications, leave the picker and category list empty and let the summary explain. Do not uncheck a filter for the user.

### 4.4 Hard mode

- Checking **Needs Practice only** turns **Hard mode** on. Unchecking it restores the value Hard mode had before.
- The user can turn Hard mode off. Show this note while it is off: “Practice with the keys showing is not scored, so your Needs Practice list will not change.”
- A Needs Practice session must not change the Hard mode value remembered for ordinary sessions. Today `training_hard` is both the running value and the remembered one, so store the remembered value separately.
- **Time per shortcut** keeps its current behavior and is shared by both kinds of session.

Turning Hard mode off is useful for looking at the keys first. A session with it on then checks whether they were learned.

### 4.5 Keyboard and focus

- Add the checkbox to `configure_dialog_keyboard` after Favorites only. The order becomes Favorites only, Needs Practice only, Random app, Choose app, application picker, categories, Select all categories, Hard mode, Time per shortcut, Start, Cancel.
- A disabled checkbox is skipped by Tab, so the existing order is unchanged when there is nothing to train.
- When Train opens from **Train these**, put the initial focus on **Start**. Opened any other way, keep the current initial focus.
- Enter toggles the focused checkbox without closing the window, as for the others.

## 5. During the session

### 5.1 Starting and choosing prompts

The “Training ready” message for these sessions reads:

> Switch to Editor to begin. This session has 9 Needs Practice shortcuts, with 30 seconds for each.
>
> If you miss one, training continues with another. To finish, return to Click Less and choose Stop Training.
>
> Click Less blocks the requested shortcut. Other shortcuts still work in the active app.

The reminder heading adds the kind of session: **Training · Needs Practice · Hard mode · 7 successful**. Omit “Hard mode” when it is off.

[Adaptive Selection](../features/ADAPTIVE_SELECTION.md) chooses each prompt from the session set with its current mode, priority, cooldown and Skip rules. Nothing in that system changes. Two results are worth knowing:

- Cooldown shrinks to fit a small set. With the default cooldown of 10, a session of ten or fewer shortcuts settles into a repeating order that shows each one once per round.
- A session with one shortcut repeats it.

### 5.2 A missed prompt does not end the session

Train currently ends the first time a prompt runs out of time. That would make this feature nearly unusable, because every shortcut on the list is one the user often misses. If each prompt has a 60% chance of success, which is above anything on the list at the default threshold, a session would last 2.5 prompts on average. At 40% it would last fewer than two.

In a Needs Practice session, a timeout does this instead:

1. Settle the prompt as `fail`, exactly once.
2. Release the reserved keys and hide the reminder through `cancel_prompt`.
3. Apply the Skip rule to the missed shortcut, so it is not the very next prompt when another is available.
4. Check for an unattended session, as described in section 5.3.
5. Otherwise choose the next prompt. This happens only while the target application is in front, as today.

This applies with Hard mode on or off. A timeout is currently detected in three places: `training_tick`, `on_chord` and `skip_training`. All three must use one shared path, or some misses will still end the session. A key pressed after the deadline must never answer the prompt that follows.

Ordinary Train sessions, including Favorites only without Needs Practice, still end at the first timeout.

### 5.3 Stopping when nobody is there

Without a limit, a session left open would keep adding misses to shortcuts the user never saw. End it when **two prompts in a row time out with no keyboard or mouse input since the first of the two appeared**.

`Foreground.idle_seconds` already reports the time since the last input. Keep the start time of the first timed-out prompt in the current run:

```python
# Called after the timed-out prompt has been settled as a miss.
if self.training_timeout_start is None:
    self.training_timeout_start = prompt.started
elif foreground and foreground.idle_seconds >= now - self.training_timeout_start:
    self.finish_training("Training stopped because there was no keyboard or mouse input.")
    return
else:
    self.training_timeout_start = prompt.started
```

Reset the value to `None` on a correct answer, a skip, and at the start and end of a session.

| Situation, with 30 seconds per prompt | Result |
| --- | --- |
| The user tries wrong keys on every prompt and misses five in a row | The session continues. |
| The user sits still through one prompt, then tries the next | The session continues. |
| The user leaves just before a prompt appears | The session ends after that prompt and the next one, 60 seconds in. Two misses are stored. |
| The user leaves halfway through a prompt | The session ends after the next two prompts. Three misses are stored. |
| The user switches to another application | The open prompt can time out once. No new prompt appears until they return. |

### 5.4 Scores and misses

Score storage does not change. Trials are written by the existing path with mode `train`, and [Score V1](Score%20V1.md) remains the owner of what counts.

| Event in hard mode | Stored outcome | Counted in the session as |
| --- | --- | --- |
| Correct answer in time | `success` | Successful |
| Timeout | `fail` | Missed |
| Skip button or Escape | `skip` | Missed |
| Closing the reminder | `dismiss`, then the session ends | Missed |
| Stopping with a prompt open | `fail`, then the session ends | Missed |

The last row is an existing Score V1 rule, but it matters more here. These sessions usually end because the user stops them, so most sessions will finish with one extra miss on whichever prompt was open. V1 keeps the rule, because changing it would alter scoring for all of Train. See [section 10](#10-outside-this-version).

With Hard mode off, count successes and misses for the message but store no trials.

### 5.5 Ending the session

| Cause | Reason shown |
| --- | --- |
| **Stop Training**, Ctrl+T in Click Less, or closing the reminder | Training stopped |
| Section 5.3 applies | Training stopped because there was no keyboard or mouse input. |
| No session shortcut is still available | None of this session's shortcuts are available any more. |
| Saving an edit in the shortcut editor, or disabling or deleting the prompted shortcut | Training stopped, as today |

Follow the reason with the result, for example **Editor: 7 successful shortcuts, 3 missed.** Ordinary sessions keep their existing message.

Reaching the target on every shortcut does not end the session. Passive training resumes afterward under the existing rules.

## 6. State and storage

No database, backup or saved-setting change is needed.

| Session value on `MainWindow` | Purpose | Cleared |
| --- | --- | --- |
| `training_ids` | The session set. `None` means an ordinary session. | When the session ends |
| `training_missed` | Misses for the final message | At the next start |
| `training_timeout_start` | Section 5.3 | On an answer or skip, and at the start and end of a session |
| `training_hard_default` | Hard mode value remembered for ordinary sessions | Never. It lasts until the app closes, as `training_hard` does now. |

A session can end in two places: `finish_training`, and `_forget_removed_apps` when the trained application is removed. Clear `training_ids` in both. Leaving it set would silently restrict the next ordinary session.

Always test `training_ids is not None`. An empty set is a real restriction and must not be treated as “no filter”.

## 7. Failure states

| Condition | Response |
| --- | --- |
| Statistics cannot be read when Train opens | Disable **Needs Practice only** with its note. The rest of Train works. |
| Statistics cannot be read when **Start** is accepted | Do not start. Show “Could not load practice scores. Training did not start.” |
| Statistics are inconsistent for a shortcut | Treat scores as unavailable for any scope containing it, as the tab does. |
| Statistics cannot be read during a session | Continue. The set is already fixed. The tab shows its own error. |
| A trial cannot be saved | Keep the current Train behavior and continue. The session message can then show more attempts than were stored. |
| The application is removed during a session | End through `_forget_removed_apps`, as today, and clear the new state. |

## 8. Implementation map

| Area | Source and current symbols | Change |
| --- | --- | --- |
| Shared scope helper | [ui.py](../../clickless/ui.py): `needs_practice_qualifies`, `refresh_needs_practice_stats` | Add one method that returns trainable shortcuts, the turned-off count and whether scores are unavailable, for one application or all of them. Use it for the button and the window. Do not reuse `needs_practice_sets(None)` for “all”, because outside Show all applications it means the active application. |
| Tab button | [ui.py](../../clickless/ui.py): `needs_practice_window_controls`, `AppSection`, `update_needs_practice_tabs` | Add the button, connect it per scope and refresh its hint with the counts. |
| Train window | [ui.py](../../clickless/ui.py): `choose_training`, `configure_dialog_keyboard` | Add the checkbox, notes, summary, Hard mode handling and opening presets. |
| Candidates | [ui.py](../../clickless/ui.py): `training_candidates` | Add an optional `ids` filter that defaults to `None`, so existing callers are unaffected. |
| Session | [ui.py](../../clickless/ui.py): `training_tick`, `on_chord`, `skip_training`, `settle_train_prompt`, `finish_training`, `_forget_removed_apps` | Add the shared timeout path, miss count, idle stop, messages and cleanup. |
| Settings text | [ui.py](../../clickless/ui.py): `practice_dialog` | See below. |
| Unchanged | [trainer.py](../../clickless/trainer.py), [selection.py](../../clickless/selection.py), [storage.py](../../clickless/storage.py), [interception.py](../../clickless/interception.py) | None expected. |

**Details that are easy to miss**

- `train_button.clicked` is connected directly to `choose_training`, and Qt's `clicked` signal carries a checked value. If `choose_training` gains arguments, make them keyword-only so that value cannot be taken as an application or a preset.
- `settle_train_prompt` returns early when no prompt session is live, and clears it afterward. Counting a miss after that early return counts each missed prompt once.
- `choose_training` doubles as the stop command during a session. **Train these** is disabled then, and its handler should also return without stopping anything.
- Settings currently says “These settings control the Needs Practice list. They do not change which shortcuts are prompted.” The second sentence will no longer be accurate. Replace the note with “These settings control the Needs Practice list, including the shortcuts used by Needs Practice only in Train. They do not affect Passive training.”

**Suggested order**

1. Add the scope helper, the `ids` filter and the session values with their cleanup.
2. Add the shared timeout path and idle stop. Confirm ordinary sessions still end at the first timeout.
3. Add the Train window choice, summary and Hard mode handling.
4. Add the tab button, its hints and the opening presets.
5. Update the messages and the Settings note.

### Layout

Reuse the existing `CatalogButton`, checkbox, note and `trainingDialog` styles. At the minimum window size of 480 by 400, in every theme and in Large mode, **Train these** must stay fully visible. If it does not fit beside **Lifetime** and **Recent (N)**, move it to its own row below them instead of clipping or shrinking a label, and recalculate the section height. Give each button an accessible name with its scope, such as “Train Needs Practice shortcuts for Editor”.

## 9. Verification

### 9.1 Proposed tests

This is a proposal, not approval to write tests. [AGENTS.md](../../AGENTS.md) requires the plan to be confirmed before any test is written or run, and only the new tests should be run.

**Standard behavior**

1. **From the tab to a session.** With one weak and one strong shortcut in Editor, **Train these** opens Train on Editor with Needs Practice only and Hard mode on. After Start, only the weak shortcut is prompted.
2. **From Train now.** Checking Needs Practice only narrows the applications and categories to those with something to train. Unchecking it restores them and the earlier Hard mode value.
3. **Results are recorded.** One success and one timeout store one `success` and one `fail`, move the tab's percentage, and end with “1 successful shortcut, 1 missed” when no prompt is open.

**Edge cases**

4. **A timeout continues, but only here.** A Needs Practice session moves to another shortcut after a timeout. An ordinary session with the same shortcuts still ends.
5. **A late key is harmless.** A key pressed after the deadline records one miss and does not answer the next prompt.
6. **The set is fixed.** A shortcut that reaches the target stays in the session. One that becomes weak, or is turned on, does not join.
7. **Turned-off shortcuts.** The summary counts them, none is prompted, and none is activated. When all are turned off, the button is disabled with the correct reason.
8. **Nobody is there.** Two untouched timeouts end the session with exactly two misses. Two timeouts with input between them do not.
9. **No leftover filter.** After a session ends normally, and after its application is removed, an ordinary session can prompt every activated shortcut.
10. **System Wide.** A System Wide session prompts only System Wide shortcuts, even when the active application has weak ones.
11. **A score read fails.** Failure at Start shows the message and starts nothing. Ordinary training still works.

### 9.2 Existing checks affected

- `test_T060_settings_help_text_is_present` in [test_needs_practice_spec.py](../../tests/test_needs_practice_spec.py) expects the exact current Settings note, so the new wording requires updating it.
- The Tab order tests in [test_practice_dialog.py](../../tests/test_practice_dialog.py) use a catalog with no practice history. The new checkbox is disabled there and skipped, so they should still hold.

### 9.3 Manual check on Windows

In a scratch document, with a separate data folder, start a Needs Practice session with two harmless shortcuts. Answer one, let one time out, skip one, switch to another application and back, and then leave the computer untouched for two prompts. Confirm the reminder, the messages and the final counts. Repeat the tab and Train window at minimum size and in Large mode.

### 9.4 Documentation affected

If this is built, these pages will be out of date. Update them only when asked: [Train](../features/TRAIN.md), [Needs Practice](../features/NEEDS_PRACTICE.md), the dialog Tab order in [Accessibility](../ui/ACCESSIBILITY.md), and the in-app help. [Needs Practice V1](Needs%20Practice%20V1.md) says there is no dedicated training, and [Score V1](Score%20V1.md) says a Train timeout ends the session. Both statements would need a link to this spec.

## 10. Outside this version

- A Needs Practice choice in Passive training
- Activating shortcuts automatically
- Progress graphs or saved session history
- One session that covers several applications
- Training only the highlighted or searched rows
- Showing the correct keys after a miss, or listing missed shortcuts at the end
- Ending automatically when every shortcut reaches the target
- Changing how a prompt is scored when the user stops a session

The strongest follow-up is **showing the correct keys after a miss**. In V1, someone who does not know a shortcut has to look it up in the list or run a session with Hard mode off.

V1 is complete when a user can go from the Needs Practice list to a scored session containing only those shortcuts, miss some without being thrown out, and see the list change as a result.
