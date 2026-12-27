# Score V1

**Status** — Spec  
**Date** — 2026-12-25  
**Product** — Click Less / Learning Shortcuts  
**Scope** — First persisted recall score for hidden Passive prompts and Train hard-mode prompts

This spec records the agreed first version of shortcut scoring. It is not implemented yet. Current app behavior is described only where Score V1 must attach to it.

## Goal

Score V1 measures whether the user can recall a shortcut when the keys are not shown.

A stored trial is one finished eligible prompt. Percentages are derived from stored trials. The app shows:

- each shortcut’s Passive percentage and Train percentage in the graph popup
- both overall percentages at the top of the app

Times Used, the current Train session score, and ordinary work usage stay separate from Score V1.

## Current attachment points

| Concern | Current source | Score V1 use |
| --- | --- | --- |
| Passive prompt lifetime | [Automatic practice](../features/AUTOMATIC_PRACTICE.md), [trainer.py](../../clickless/trainer.py), [ui.py](../../clickless/ui.py) | Hidden Passive prompts become trials |
| Shortcut display | Settings **Show shortcut**, **Hide shortcut**, **Reveal button**; [Reminder.present](../../clickless/ui.py) | Only hide and reveal-button prompts are eligible |
| Reveal | [Reminder.reveal](../../clickless/ui.py) | Instant miss |
| Train | [Train](../features/TRAIN.md) | Only hard-mode prompts are eligible |
| Catalog storage | [Store](../../clickless/storage.py), default `%LOCALAPPDATA%\Clickless\shortcuts.sqlite3` | New tables in the same database |
| Graph popup | [UsageDialog](../../clickless/usage_dialog.py), opened from the row chart button | Per-shortcut percentages |
| Catalog heading | [MainWindow.build_ui](../../clickless/ui.py) title bar | Overall percentages |
| Merge / cleanup | [Applications](../features/APPLICATIONS.md#merge-and-duplicate-cleanup) | Trials move to the surviving shortcut |
| Backup | [Backup restore](../features/BACKUP_RESTORE.md) | Trial history is exported, merged, and undoable |

## Out of scope for Score V1

- Shown-key Passive prompts (**Show shortcut**)
- Train prompts without hard mode
- Charts of score over time
- A minimum attempt count before showing a percentage
- Scoring by response time
- Recording wrong keys pressed before the prompt ends
- Using the score to change which shortcut is prompted next
- Changing Times Used
- Persisting the current Train session counter as Score V1

Shown-key prompts are ignored. They are not stored and they do not change either percentage.

## Eligible trials

A prompt can become a Score V1 trial only when all of these are true:

1. The prompt is Passive with **Hide shortcut** or **Reveal button**, or Train with hard mode.
2. The keys start hidden.
3. The prompt reaches a stored ending.

Train hard mode hides the keys and has no **Reveal shortcut** button. Passive **Reveal button** starts hidden and can be revealed.

## Outcomes

Every stored trial has `scored` as `1` or `0`, and `outcome` as one of six labels.

| `outcome` | When it is written | `scored` | Counts as |
| --- | --- | --- | --- |
| `success` | Keys stayed hidden, **Reveal shortcut** was not clicked, and the correct answer arrived before the deadline | `1` | Success |
| `fail` | The timer ran out and **Reveal shortcut** was not clicked | `0` | Miss |
| `reveal` | The user clicked **Reveal shortcut** | `0` | Miss |
| `skip` | Train **Skip** or eligible Escape | `0` | Miss |
| `dismiss` | The user closed the reminder | `0` | Miss |
| `interrupt` | A Passive prompt was removed by an interrupt at 5.0 seconds or later, and the user had not already succeeded | `0` | Miss |

`scored = 1` means a hidden, unrevealed success. Every other stored trial has `scored = 0`.

A miss is any stored trial whose `outcome` is not `success`.

### Reveal

Clicking **Reveal shortcut** ends the trial immediately as `reveal`. Later typing of the correct keys does not turn that trial into a success. The reminder may stay on screen, but Score V1 has already recorded the miss. One prompt writes at most one trial.

### Dismiss

Dismiss is always a fail, including in under 5 seconds. In Train, closing the reminder currently stops the session. Score V1 still records `dismiss` for a pending hard-mode prompt, then the session ends as it does today.

### Skip

Skip exists in Train. A hard-mode skip is stored as `skip` and counts as a miss. If the prompt itself expects Escape, Escape remains the answer; Skip is the skip control.

### Success and timeout

A correct answer before the deadline, with keys still hidden and no Reveal, is `success`.

A timeout with no Reveal is `fail`. In Train, timeout still ends the session as it does today, and that last hard-mode prompt is stored as `fail`.

## Passive 5-second interrupt rule

Passive prompts can be removed before the user succeeds. Those endings use prompt age, measured from the moment the prompt appeared, on the same monotonic clock as the prompt start.

| Prompt age when the interrupt removes it | Result |
| --- | --- |
| Less than 5.0 seconds | Unfair finish. Do not store a trial. Do not change the percentage. |
| 5.0 seconds or later | Store `interrupt`, `scored = 0`. Count as a miss. |

If the user already succeeded, a later interrupt does not rewrite that success.

Passive interrupts covered by this rule:

- Switching away from the prompt’s app
- Stopping Passive training
- Starting Train, which clears a Passive prompt
- Disabling the prompted shortcut
- Deleting the prompted shortcut
- Saving practice settings
- Removing a favorite during a favorites-only session
- Removing the prompted app from the catalog

Dismiss is not an interrupt. Dismiss is always `dismiss`.

## Train app switching

Switching apps during Train does not cancel the prompt and is not an unfair finish. The reminder stays, and the timer keeps running. Input in the other app cannot complete the prompt.

- If the user returns and answers correctly before the deadline, a hard-mode trial can still be `success`.
- If the timer runs out, including while another app is in front, the trial is `fail`.

## Percentage calculation

Percentages are never stored as the source of truth. They are computed from stored trials.

For a chosen set of trials:

- successes = count of trials with `scored = 1`
- attempts = count of stored trials in that set
- percentage = successes / attempts

Overall percentages use pooled trials, not the average of per-shortcut percentages.

| Score | Trials included |
| --- | --- |
| Passive, one shortcut | That shortcut’s stored Passive trials |
| Passive, overall | Every stored Passive trial |
| Train, one shortcut | That shortcut’s stored Train hard-mode trials |
| Train, overall | Every stored Train hard-mode trial |

If a set has zero stored attempts, there is no percentage. The UI shows that no scored trials exist yet, rather than `0%` or `100%`.

When attempts exist, the display shows the percentage. Counts should remain available so `1/1` is not mistaken for a long history. Score V1 does not hide a percentage behind a minimum attempt count.

Passive and Train stay separate. Score V1 does not compute one blended overall percentage.

## Storage

Score V1 uses the existing SQLite database. It does not create a second database file. Writes go through `Store`.

### `practice_trials`

One row per stored trial.

| Column | Meaning |
| --- | --- |
| `id` | Stable trial ID. Required for backup merge and undo. |
| `shortcut_id` | Catalog shortcut. Foreign key to `shortcuts(id)` with cascade on delete. |
| `mode` | `passive` or `train` |
| `visibility` | Passive display at prompt start: `hide` or `reveal`. Train hard mode stores `hide`. |
| `started_at` | Local timestamp when the prompt appeared |
| `ended_at` | Local timestamp when the trial was stored |
| `outcome` | `success`, `fail`, `reveal`, `skip`, `dismiss`, or `interrupt` |
| `scored` | `1` or `0` |
| `revealed` | `1` if **Reveal shortcut** was clicked, otherwise `0` |
| `response_ms` | Milliseconds from prompt start to the stored ending, when known |
| `deadline_seconds` | Response window that applied to this prompt |

Rules:

- `scored` is `1` only when `outcome = success`.
- `outcome = reveal` requires `revealed = 1`.
- `outcome = success` requires `revealed = 0`.
- Train hard-mode trials never have `outcome = reveal`, because hard mode has no Reveal button.
- Unfair Passive interrupts write no row.
- Shown-key prompts write no row.
- A practice trial never increments Times Used.

`practice_stats` is optional. Score V1 can compute percentages from `practice_trials` directly.

### Trial identity and restore membership

Each trial keeps its own `id` across backup and restore.

A restore that adds trials onto an already existing shortcut must record those trial IDs against the import batch. Undo then removes only the trials that restore added.

Suggested membership table:

| Table | Meaning |
| --- | --- |
| `imported_trials` | `trial_id` to import batch. Used when restore merges trials onto a shortcut that already existed. |

If restore inserts a new shortcut, that shortcut’s trials cascade away when undo deletes the shortcut. If restore merges trials onto an existing shortcut, undo deletes the imported trial IDs and leaves the local trials.

## Delete, merge, and cleanup

Deleting a shortcut deletes its trials.

When app-version merge, related-app merge, or practice-duplicate cleanup keeps one shortcut and discards another, Score V1 trials move onto the surviving shortcut ID. The surviving shortcut keeps its own catalog settings. Combined percentages are recomputed from the combined trials.

This follows the same surviving-row idea as usage transfer, applied to trial rows rather than daily counts.

## Backup and restore

Backups include Score V1 trial history. Percentages are not the backup source of truth. Export writes the stored trials. Import restores those trials, then the app recomputes percentages.

Current backups write v2 and do not carry shortcut IDs. Restore creates new shortcut IDs. Score V1 backup therefore needs a new backup version that:

- keeps the current v2 catalog and daily-usage payload
- adds each shortcut’s stored trials, including trial IDs
- still reads v1 and v2 files
- treats missing trial history as empty, without inventing trials

Restore matching:

1. If the backup shortcut is new, insert it with a new shortcut ID and attach its trials to that new ID.
2. If the shortcut already exists under the current practice-duplicate rules, keep the local shortcut and merge in backup trials whose IDs are not already stored.
3. Recompute per-shortcut and overall percentages from the combined trials.
4. Importing the same backup twice must not duplicate trials. A trial ID already present is skipped.

Current backup restore skips a duplicate shortcut and keeps only the local Times Used history. Score V1 does not follow that skip rule for trials. Both histories belong to the user, so trial histories are merged.

Malformed trial history rejects the backup, the same way malformed daily usage rejects a v2 backup.

Undo:

- New restored shortcut: undo deletes the shortcut and its trials.
- Existing shortcut that received merged trials: undo removes only the trials added by that restore.
- Local trials already on that shortcut remain.

v1 and v2 backups restore with no Score V1 history.

## Display

### Top of the app

The catalog title bar shows both overall percentages:

- overall Passive percentage
- overall Train hard-mode percentage

These numbers are library-wide pooled scores. They stay visible at the top of the app.

### Graph popup

The row chart button still opens the existing shortcut usage popup. That popup keeps the daily Times Used graph and also shows that shortcut’s:

- Passive percentage
- Train hard-mode percentage

Times Used remains ordinary work usage. The Score V1 percentages are labeled as recall scores so they are not read as Times Used.

If a shortcut has no stored trials for one of the two scores, that score shows the empty state.

## Invariants

- Score V1 percentages come only from stored eligible trials.
- `scored` is `1` or `0`. `1` means hidden, unrevealed success.
- Reveal is an instant miss.
- Dismiss is always a miss.
- A Passive interrupt under 5.0 seconds is not stored.
- A Passive interrupt at 5.0 seconds or later is a stored miss if the user had not already succeeded.
- Train app switching does not cancel or unfairly finish a prompt.
- Shown-key prompts are ignored in Score V1.
- Train Score V1 uses hard-mode trials only.
- Passive and Train percentages stay separate.
- Overall percentages are pooled `successes / attempts`.
- Practice trials do not increment Times Used.
- Merge, cleanup, backup, and restore preserve trial history instead of dropping it.
- Undo of a merged restore removes only the trials that restore added.

## Deferred

These can wait for a later score version:

- score history charts
- minimum attempts before display
- response-time or fluency scoring
- wrong-answer tracking
- adaptive prompting from the score — later implemented separately as [Adaptive Selection V1](Adaptive%20Selection%20V1.md), which reads stored trials without changing Score V1 display
- shown-key practice scores
