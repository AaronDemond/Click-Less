# Adaptive Selection V1

**Status** — Spec  
**Date** — 2026-12-26  
**Product** — Click Less / Learning Shortcuts  
**Scope** — Adaptive weighted selection for Passive training and Train

This spec records the agreed first version of adaptive shortcut selection. It is not implemented yet. Current app behavior is described only where Adaptive Selection V1 must attach to it.

## Goal

Passive training and Train currently choose the next shortcut mainly from user priority. Adaptive Selection V1 keeps that priority control and also learns from hidden Passive recall.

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
| Current Passive weights | [priority_weight](../../clickless/trainer.py) | Replaced by the selected Adaptive Selection V1 mode |
| Train candidate choice | [Train](../features/TRAIN.md), [Trainer.choose_training_shortcut](../../clickless/trainer.py), [MainWindow.training_tick](../../clickless/ui.py) | Same candidate set. The next shortcut uses the selected mode, shared cooldown, and the existing Skip avoid rule. |
| Shortcut priority | Catalog priority 1–10, default 5 | `P` in every mode |
| Hidden Passive recall | [Score V1](Score%20V1.md), `practice_trials` | Source of accuracy `A` |
| Settings | [MainWindow.practice_dialog](../../clickless/ui.py), `practice_settings` | Mode, accuracy window, mode knobs, and cooldown |
| Catalog storage | [Store](../../clickless/storage.py), default `%LOCALAPPDATA%\Clickless\shortcuts.sqlite3` | Settings and cooldown history stay in the same database |

## Out of scope for Adaptive Selection V1

- Changing Passive chance, interval, response time, or shortcut display
- Changing which shortcuts are eligible
- Learning from Times Used
- Learning from Train trials
- Learning from shown-key Passive prompts
- Changing Score V1 percentages, trial storage, or score display
- A fourth selection mode
- Application-level priority

## Shared selection inputs

Every mode uses the same inputs.

| Symbol | Meaning |
| --- | --- |
| `P` | That shortcut’s catalog priority, integer 1–10 |
| `A` | Smoothed hidden Passive accuracy, from 0 to 1 |
| Eligible set | The shortcuts that current Passive or Train rules already allow for this prompt |

Eligibility stays as it is today. Adaptive Selection V1 only ranks or draws among those eligible shortcuts.

### Accuracy source

`A` comes only from stored hidden Passive trials:

- Passive **Hide shortcut**
- Passive **Reveal button**

These do not feed `A`:

- Passive **Show shortcut**
- Train trials, including hard mode
- Times Used
- Unfair Passive interrupts that Score V1 does not store

If the current Passive display is **Show shortcut**, selection still reads the shortcut’s existing hidden-trial history. Showing the keys does not add new accuracy data.

Train selection uses this same Passive hidden-trial accuracy. Train results do not change which shortcut Train or Passive shows next.

### Lifetime and recent windows

Settings offer two accuracy windows. The default is lifetime.

| Window | Trials used for one shortcut |
| --- | --- |
| Lifetime | Every stored hidden Passive trial for that shortcut |
| Recent | That shortcut’s most recent `N` stored hidden Passive trials |

`N` is a user-typed integer. The default is 20. Allowed values are 1 through 1,000.

If recent mode is on and a shortcut has fewer than `N` hidden Passive trials, selection uses every hidden Passive trial that shortcut does have.

### Smoothed accuracy

Displayed Score V1 percentages stay raw `successes / attempts`.

Selection uses smoothed accuracy:

`A = (successes + 1) / (attempts + 2)`

`successes` and `attempts` are counted inside the chosen window.

| Hidden Passive history in the chosen window | Smoothed `A` |
| --- | --- |
| No trials | 0.50 |
| 1 success | 0.667 |
| 1 miss | 0.333 |
| 8 successes, 2 misses | 0.75 |
| 50 successes, 0 misses | 0.981 |
| 0 successes, 50 misses | 0.019 |

A shortcut with no hidden Passive trials starts at 50%. Early trials move `A`, and a long history pulls `A` close to the raw percentage.

Failure rate is `1 − A`.

## Shared cooldown

After a shortcut is displayed, it stays out of selection until enough other prompts have been displayed.

The cooldown setting `C` is a user-typed integer. The default is 10. Allowed values are 1 through 100.

`C = 10` means: after a shortcut appears, 9 other prompts must appear before that shortcut can appear again.

Rules:

- Cooldown counts every prompt that actually appeared, in Passive or Train.
- Show shortcut, hide, reveal, timeout, dismiss, skip, success, and interrupt all count.
- Passive and Train share one cooldown history.
- That history is kept across app restarts.
- The history stores recently displayed shortcut IDs, enough of them for the maximum allowed `C`.

Let `S` be the number of currently eligible shortcuts. The effective number of blocked prior displays is `min(C − 1, S − 1)`.

- If `S = 1`, that sole shortcut remains selectable.
- If `S` is smaller than `C`, cooldown shrinks to the current eligible set. A shortcut can return only after every other currently eligible shortcut has appeared.

Cooldown is applied before the mode’s draw. The mode then chooses among the shortcuts that remain.

When a shortcut is merged or cleaned up onto a surviving shortcut, cooldown history IDs move to the surviving ID. Deleted shortcut IDs can remain in history; they simply match no current candidate.

## Mode 1 — Compressed priority × failure rate

This is the default mode.

`W = P^α × (1 + k(1 − A))`

| Symbol | Meaning | Default | Allowed values |
| --- | --- | --- | --- |
| `P` | User-selected shortcut priority | catalog value | 1–10 |
| `α` | Strength of priority | 0.7 | 0.0–3.0 |
| `k` | Strength of poor performance | 1.5 | 0.0–10.0 |
| `A` | Smoothed accuracy | computed | 0–1 |

`P^α` raises that shortcut’s own priority to the user-set strength `α`. A higher `α` makes priority differences stronger. `α = 0` gives every shortcut the same priority base, because any positive `P^0 = 1`.

The failure term is at least 1. A mastered shortcut keeps its priority base. A weaker shortcut of the same priority is multiplied upward. `k = 0` turns the failure term off, so Mode 1 then uses priority only.

Selection is one weighted random draw using `W` among the shortcuts left after cooldown.

Worked defaults, `α = 0.7`, `k = 1.5`:

| Priority `P` | Smoothed `A` | Weight `W` |
| --- | --- | --- |
| 10 | 1.00 | 5.012 |
| 10 | 0.50 | 8.771 |
| 10 | 0.00 | 12.530 |
| 5 | 0.50 | 5.399 |
| 5 | 0.00 | 7.713 |
| 1 | 0.00 | 2.500 |

A new shortcut uses `A = 0.50` until hidden Passive trials arrive.

## Mode 2 — Weighted average

Mode 2 treats priority and weakness as two separate scores and adds them.

`W = w_p × (P / 10) + w_f × (1 − A)`

| Symbol | Meaning | Default |
| --- | --- | --- |
| `w_p` | Priority weight | 0.6 |
| `w_f` | Performance weight | 0.4 |
| `P / 10` | Priority scaled onto 0.1–1.0 | from catalog priority |
| `1 − A` | Smoothed failure rate | computed |

The user can edit both weights. Each weight is from 0 to 1, and the two weights must add to 1.

If `w_f = 0`, Mode 2 uses priority only. If `w_p = 0`, Mode 2 uses weakness only.

Selection is one weighted random draw using `W` among the shortcuts left after cooldown.

With the defaults:

| Priority `P` | Smoothed `A` | Weight `W` |
| --- | --- | --- |
| 10 | 1.00 | 0.60 |
| 10 | 0.00 | 1.00 |
| 5 | 0.50 | 0.50 |
| 5 | 0.00 | 0.70 |
| 1 | 0.00 | 0.46 |

## Mode 3 — Separate selection pools

Mode 3 does not combine priority and performance into one weight. Each prompt first chooses a pool, then chooses a shortcut inside that pool.

| Pool | Default share | How the shortcut is chosen |
| --- | --- | --- |
| Priority | 0.6 | Weighted draw by `P^α` |
| Performance | 0.3 | Weighted draw by weakness `1 − A` |
| Random | 0.1 | Uniform draw |

The user can edit the three shares. Each share is from 0 to 1, and the three shares must add to 1. A share of 0 means that pool is never chosen.

Mode 3 has its own `α`, with the same default 0.7 and the same allowed range 0.0–3.0 as Mode 1. That `α` applies only to the priority pool.

The performance pool uses smoothed `A`. A shortcut with no hidden Passive trials has weakness `0.50`.

If the performance pool is chosen, and none of the shortcuts left after cooldown has any stored hidden Passive trial, that prompt falls back to the priority pool. Smoothed 50% is a cold-start placeholder. The performance pool waits until at least one remaining shortcut has real hidden-trial history.

If the chosen pool’s share is available and the fallback rule does not apply, the draw stays inside that pool.

## Train Skip

Train keeps the current Skip rule.

After the user skips a Train prompt, the next Train choice cannot be that skipped shortcut if another eligible shortcut exists. Cooldown still applies. A sole remaining shortcut can still be chosen.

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
| Mode 1 `α` | 0.0 through 3.0 |
| Mode 1 `k` | 0.0 through 10.0 |
| Mode 3 `α` | 0.0 through 3.0 |
| Mode 2 weights | each 0 through 1, and the two weights add to 1 |
| Mode 3 shares | each 0 through 1, and the three shares add to 1 |

Settings reject a value outside its allowed range. The previous saved value stays in place until a valid value is saved.

Defaults for a new or unset store:

| Setting | Default |
| --- | --- |
| Mode | Mode 1 |
| Accuracy window | Lifetime |
| Recent `N` | 20 |
| Cooldown `C` | 10 |
| Mode 1 `α` | 0.7 |
| Mode 1 `k` | 1.5 |
| Mode 2 weights | 0.6 and 0.4 |
| Mode 3 shares | 0.6, 0.3, and 0.1 |
| Mode 3 `α` | 0.7 |

Saving Settings writes these values with the other practice settings. The next Passive or Train choice uses the saved values.

Catalog backups continue to omit settings. Adaptive Selection V1 settings and cooldown history stay in the local store.

## Invariants

- Passive timing, eligibility, and answer matching stay as they are today.
- Train candidate scope stays as it is today.
- The next shortcut is chosen by the selected mode, after cooldown.
- `P` is the shortcut’s catalog priority.
- `A` uses hidden Passive trials only.
- Shown-key Passive prompts and Train trials do not change `A`.
- Times Used does not change selection.
- Selection accuracy is smoothed. Displayed Score V1 percentages stay raw.
- Lifetime accuracy is the default window. Recent accuracy uses the last `N` hidden Passive trials of that shortcut.
- A shortcut with no hidden Passive trials has smoothed `A = 0.50`.
- Mode 1 is the default mode.
- Mode 2 weights add to 1. Mode 3 shares add to 1.
- `N` is an integer from 1 through 1,000. Cooldown `C` is an integer from 1 through 100.
- Mode 1 `α` and Mode 3 `α` are from 0.0 through 3.0. Mode 1 `k` is from 0.0 through 10.0.
- Cooldown is shared by Passive and Train, counts every shown prompt, and survives restart.
- If fewer shortcuts are eligible than the cooldown requires, cooldown shrinks to that eligible set.
- Train Skip still avoids an immediate repeat of the skipped shortcut when another eligible shortcut exists.
- One prompt still shows one shortcut.

## Deferred

These can wait for a later selection version:

- learning from Train accuracy
- learning from Times Used
- learning from shown-key practice
- application-level priority
- response-time or fluency as a selection signal
- showing the computed weight or pool in the prompt UI
