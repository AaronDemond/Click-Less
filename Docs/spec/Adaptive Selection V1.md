# Adaptive Selection V1

**Status** — Implemented  
**Date** — 2026-12-26  
**Product** — Click Less / Learning Shortcuts  
**Scope** — Adaptive weighted selection for Passive training and Train

This spec records the agreed first version of adaptive shortcut selection. The implemented behavior, source map and remaining gaps are on [Adaptive selection](../features/ADAPTIVE_SELECTION.md). Current attachment points below describe the code this version uses.

## Goal

Adaptive Selection V1 chooses the next Passive or Train shortcut from catalog priority and mixed recall from hidden Passive trials and Train hard-mode trials.

The user chooses one of three selection modes in Settings:

1. Compressed priority × failure rate
2. Weighted average
3. Separate selection pools

The chosen mode decides which eligible shortcut appears next. It does not change when a Passive prompt is offered, how long the user has to answer, or how Score V1 stores trials.

Times Used stays ordinary work usage. Selection does not learn from Times Used.

## Current attachment points

| Concern | Current source | Adaptive Selection V1 use |
| --- | --- | --- |
| Passive eligibility and timing | [Automatic practice](../features/AUTOMATIC_PRACTICE.md), [Trainer.tick](../../clickless/trainer.py) | Same candidate set and same chance/interval/idle rules. Only the choice among candidates changes. |
| Current Passive weights | [Trainer._choose_shortcut](../../clickless/trainer.py), [choose_adaptive_shortcut](../../clickless/selection.py) | The selected Adaptive Selection V1 mode. The old `priority_weight` helper is unused. |
| Train candidate choice | [Train](../features/TRAIN.md), [Trainer.choose_training_shortcut](../../clickless/trainer.py), [MainWindow.training_tick](../../clickless/ui.py) | Same candidate set. The next shortcut uses the selected mode, shared cooldown, and the existing Skip avoid rule. |
| Shortcut priority | Catalog priority 1–10, default 5 | `P` in every mode |
| Hidden Passive recall and Train hard-mode recall | [Score V1](Score%20V1.md), `practice_trials` | Pooled source of accuracy `A` |
| Settings | [MainWindow.practice_dialog](../../clickless/ui.py), `practice_settings` | Mode, accuracy window, mode knobs, and cooldown |
| Catalog storage | [Store](../../clickless/storage.py), default `%LOCALAPPDATA%\Clickless\shortcuts.sqlite3` | Settings and cooldown history stay in the same database |

## Out of scope for Adaptive Selection V1

- Changing Passive chance, interval, response time, or shortcut display
- Changing which shortcuts are eligible
- Learning from Times Used
- Learning from non-hard Train trials
- Learning from shown-key Passive prompts
- Changing Score V1 percentages, trial storage, or score display
- A fourth selection mode
- Application-level priority

## Shared selection inputs

Every mode uses the same inputs.

| Symbol | Meaning |
| --- | --- |
| `P` | That shortcut’s catalog priority, integer 1–10 |
| `A` | Smoothed mixed accuracy from hidden Passive trials and Train hard-mode trials, from 0 to 1 |
| Eligible set | The shortcuts that current Passive or Train rules already allow for this prompt |

Eligibility stays as it is today. Adaptive Selection V1 only ranks or draws among those eligible shortcuts.

### Accuracy source

`A` pools two stored trial sources for the same shortcut:

- Passive **Hide shortcut**
- Passive **Reveal button**
- Train hard-mode trials

These do not feed `A`:

- Passive **Show shortcut**
- Train trials without hard mode
- Times Used
- Unfair Passive interrupts that Score V1 does not store

A new store starts with **Show shortcut**. Shown-key Passive prompts add no Passive accuracy. Selection still reads the shortcut’s existing mixed-trial history, so Train hard-mode trials can still change `A` while Passive display stays on **Show shortcut**.

Passive selection and Train selection use this same mixed `A`. Score V1 continues to show Passive and Train percentages separately. Mixed `A` is a selection input only.

### Lifetime and recent windows

Settings offer two accuracy windows. The default is lifetime.

| Window | Trials used for one shortcut |
| --- | --- |
| Lifetime | Every stored hidden Passive trial and Train hard-mode trial for that shortcut |
| Recent | That shortcut’s most recent `N` stored trials from that mixed set, ordered by trial start time |

`N` is a user-typed integer. The default is 20. Allowed values are 1 through 1,000.

If recent mode is on and a shortcut has fewer than `N` mixed trials, selection uses every mixed trial that shortcut does have.

Recent order follows trial start time, including after a restore inserts older trials later. Insert order and restore order do not decide which trials are recent.

### Smoothed accuracy

Displayed Score V1 percentages stay raw `successes / attempts`, and Passive and Train stay separate there.

Selection uses smoothed mixed accuracy. Hidden Passive trials and Train hard-mode trials are pooled into one success count and one attempt count before smoothing:

`A = (successes + 1) / (attempts + 2)`

`successes` and `attempts` are counted inside the chosen window.

| Mixed history in the chosen window | Smoothed `A` |
| --- | --- |
| No trials | 0.50 |
| 1 success | 0.667 |
| 1 miss | 0.333 |
| 8 successes, 2 misses | 0.75 |
| 50 successes, 0 misses | 0.981 |
| 0 successes, 50 misses | 0.019 |

A shortcut with no mixed trials starts at 50%. Early trials move `A`, and a long history pulls `A` close to the raw mixed percentage.

Failure rate is `1 − A`.

## Shared cooldown

After a shortcut is displayed, it stays out of selection until enough other prompts have been displayed.

The cooldown setting `C` is a user-typed integer. The default is 10. Allowed values are 1 through 100.

`C = 10` means: after a shortcut appears, 9 other currently eligible prompts must appear before that shortcut can appear again.

Rules:

- Cooldown counts every prompt that actually appeared, in Passive or Train.
- Show shortcut, hide, reveal, timeout, dismiss, skip, success, and interrupt all count.
- An unfair Passive interrupt still counts as a displayed prompt for cooldown. It does not feed `A`.
- Passive and Train share one cooldown history.
- That history is kept across app restarts.
- The history stores recently displayed shortcut IDs, enough of them for the maximum allowed `C`.

Let `S` be the number of currently eligible shortcuts. The effective number of blocked prior displays is `min(C − 1, S − 1)`.

Cooldown looks only at recently displayed shortcuts that are eligible for the current prompt. History entries whose shortcut IDs are not in the current eligible set stay stored, and they do not fill the current prompt’s cooldown slots.

- If `S = 1`, that sole shortcut remains selectable.
- If `S` is smaller than `C`, cooldown shrinks to the current eligible set. A shortcut can return only after every other currently eligible shortcut has appeared.

Cooldown is applied before the mode’s draw. The mode then chooses among the shortcuts that remain.

When a shortcut is merged or cleaned up onto a surviving shortcut, cooldown history IDs move to the surviving ID. Each original display stays its own history entry after that remap, even when two entries now name the same surviving shortcut. Deleted shortcut IDs can remain in history; they simply match no current candidate.

## Mode 1 — Compressed priority × failure rate

This is the default mode.

`W = P^α × (1 + k(1 − A))`

| Symbol | Meaning | Default | Allowed values |
| --- | --- | --- | --- |
| `P` | User-selected shortcut priority | catalog value | 1–10 |
| `α` | Strength of priority | 0.70 | 0.00–3.00 |
| `k` | Strength of poor performance | 1.50 | 0.00–10.00 |
| `A` | Smoothed accuracy | computed | 0–1 |

`P^α` raises that shortcut’s own priority to the user-set strength `α`. A higher `α` makes priority differences stronger. `α = 0` gives every shortcut the same priority base, because any positive `P^0 = 1`.

The failure term is at least 1. A mastered shortcut keeps its priority base. A weaker shortcut of the same priority is multiplied upward. `k = 0` turns the failure term off, so Mode 1 then uses priority only.

Selection is one weighted random draw using `W` among the shortcuts left after cooldown.

Worked defaults, `α = 0.70`, `k = 1.50`. The `A = 1.00` and `A = 0.00` rows are formula bounds. Smoothed `A` stays above 0 and below 1 for any finite history.

| Priority `P` | Smoothed `A` | Weight `W` |
| --- | --- | --- |
| 10 | 1.00 (formula bound) | 5.012 |
| 10 | 0.50 | 8.771 |
| 10 | 0.00 (formula bound) | 12.530 |
| 5 | 0.50 | 5.399 |
| 5 | 0.00 (formula bound) | 7.713 |
| 1 | 0.00 (formula bound) | 2.500 |

A new shortcut uses `A = 0.50` until mixed trials arrive.

## Mode 2 — Weighted average

Mode 2 treats priority and weakness as two separate scores and adds them.

`W = w_p × (P / 10) + w_f × (1 − A)`

| Symbol | Meaning | Default |
| --- | --- | --- |
| `w_p` | Priority weight | 0.60 |
| `w_f` | Performance weight | 0.40 |
| `P / 10` | Priority scaled onto 0.1–1.0 | from catalog priority |
| `1 − A` | Smoothed failure rate | computed |

The user can edit either weight. Each weight is from 0.00 to 1.00, with two decimal places. The two weights stay linked: when one weight is set, the other becomes `1` minus that value.

If `w_f = 0`, Mode 2 uses priority only. If `w_p = 0`, Mode 2 uses weakness only.

Selection is one weighted random draw using `W` among the shortcuts left after cooldown.

With the defaults. The `A = 1.00` and `A = 0.00` rows are formula bounds. Smoothed `A` stays above 0 and below 1 for any finite history.

| Priority `P` | Smoothed `A` | Weight `W` |
| --- | --- | --- |
| 10 | 1.00 (formula bound) | 0.60 |
| 10 | 0.00 (formula bound) | 1.00 |
| 5 | 0.50 | 0.50 |
| 5 | 0.00 (formula bound) | 0.70 |
| 1 | 0.00 (formula bound) | 0.46 |

## Mode 3 — Separate selection pools

Mode 3 does not combine priority and performance into one weight. Each prompt first chooses a pool, then chooses a shortcut inside that pool.

| Pool | Default share | How the shortcut is chosen |
| --- | --- | --- |
| Priority | 0.60 | Weighted draw by `P^α` |
| Performance | 0.30 | Weighted draw by weakness `1 − A` |
| Random | 0.10 | Uniform draw |

The user can edit the three shares. Each share is from 0.00 to 1.00, with two decimal places. Save stays disabled until each share is in range and the three shares add to 1 after rounding to two decimal places. A share of 0 means that pool is never chosen.

Mode 3 has its own `α`, with the same default 0.70 and the same allowed range 0.00–3.00 as Mode 1. That `α` applies only to the priority pool.

The performance pool uses smoothed mixed `A`. A shortcut with no mixed trials has weakness `0.50`.

If the performance pool is chosen, and none of the shortcuts left after cooldown has any stored hidden Passive trial or Train hard-mode trial, that prompt falls back to the priority pool. Smoothed 50% is a cold-start placeholder. The performance pool waits until at least one remaining shortcut has real mixed-trial history. Train hard-mode history is enough, even when that shortcut has no hidden Passive trials.

If the chosen pool’s share is available and the fallback rule does not apply, the draw stays inside that pool.

## Train Skip

Train keeps the current Skip rule.

Cooldown is applied first. After the user skips a Train prompt, the next Train choice cannot be that skipped shortcut if another eligible shortcut exists. This Skip rule still applies when `C = 1`, because cooldown then blocks nobody. A sole remaining shortcut can still be chosen.

Skip also counts as a displayed prompt in the shared cooldown history.

The current Train repeat reduction, which subtracts the minimum candidate weight from the previous row, is replaced by the shared cooldown.

## Settings

These controls belong in Settings, with the other Automatic practice settings.

Always shown:

- selection mode: Mode 1, Mode 2, or Mode 3
- accuracy window: lifetime or recent
- recent trial count `N`, when the window is recent
- cooldown `C`

Shown for Mode 1:

- priority strength `α`
- poor-performance strength `k`

Shown for Mode 2:

- priority weight `w_p`
- performance weight `w_f`

Shown for Mode 3:

- priority share
- performance share
- random share
- priority strength `α`

Allowed values:

| Setting | Allowed values |
| --- | --- |
| Recent trial count `N` | integer 1 through 1,000 |
| Cooldown `C` | integer 1 through 100 |
| Mode 1 `α` | 0.00 through 3.00, two decimal places |
| Mode 1 `k` | 0.00 through 10.00, two decimal places |
| Mode 3 `α` | 0.00 through 3.00, two decimal places |
| Mode 2 weights | each 0.00 through 1.00, two decimal places, and the two weights add to 1 |
| Mode 3 shares | each 0.00 through 1.00, two decimal places, and the three shares add to 1 after rounding to two decimal places |

Settings reject a value outside its allowed range. The previous saved value stays in place until a valid value is saved.

Defaults for a new or unset store:

| Setting | Default |
| --- | --- |
| Mode | Mode 1 |
| Accuracy window | Lifetime |
| Recent `N` | 20 |
| Cooldown `C` | 10 |
| Mode 1 `α` | 0.70 |
| Mode 1 `k` | 1.50 |
| Mode 2 weights | 0.60 and 0.40 |
| Mode 3 shares | 0.60, 0.30, and 0.10 |
| Mode 3 `α` | 0.70 |

Saving Settings writes these values with the other practice settings. The next Passive or Train choice uses the saved values.

Catalog backups continue to omit settings. Adaptive Selection V1 settings and cooldown history stay in the local store. Restored or undone hidden Passive trials and Train hard-mode trials change mixed `A` on the next selection, because `A` follows the stored trials that exist after restore or undo.

## Invariants

- Passive timing, eligibility, and answer matching stay as they are today.
- Train candidate scope stays as it is today.
- The next shortcut is chosen by the selected mode, after cooldown.
- `P` is the shortcut’s catalog priority.
- `A` pools hidden Passive trials and Train hard-mode trials.
- Shown-key Passive prompts and non-hard Train trials do not change `A`.
- Times Used does not change selection.
- Selection accuracy is smoothed. Displayed Score V1 percentages stay raw and stay separate for Passive and Train.
- Lifetime accuracy is the default window. Recent accuracy uses the last `N` mixed trials of that shortcut, ordered by start time.
- A shortcut with no mixed trials has smoothed `A = 0.50`.
- A new store starts with Show shortcut, so Adaptive Selection V1 collects no new Passive accuracy until the user chooses Hide shortcut or Reveal button.
- Mode 1 is the default mode.
- Mode 2 weights add to 1. Mode 3 shares add to 1.
- `N` is an integer from 1 through 1,000. Cooldown `C` is an integer from 1 through 100.
- Mode 1 `α`, Mode 1 `k`, Mode 3 `α`, Mode 2 weights, and Mode 3 shares use two decimal places.
- Mode 1 `α` and Mode 3 `α` are from 0.00 through 3.00. Mode 1 `k` is from 0.00 through 10.00.
- Cooldown is shared by Passive and Train, counts every shown prompt, looks only at currently eligible shortcuts, and survives restart.
- Unfair Passive interrupts count for cooldown and do not feed `A`.
- If fewer shortcuts are eligible than the cooldown requires, cooldown shrinks to that eligible set.
- Train Skip still avoids an immediate repeat of the skipped shortcut when another eligible shortcut exists, including when `C = 1`.
- One prompt still shows one shortcut.

## Deferred

These can wait for a later selection version:

- learning from non-hard Train accuracy
- learning from Times Used
- learning from shown-key practice
- application-level priority
- response-time or fluency as a selection signal
- showing the computed weight or pool in the prompt UI
