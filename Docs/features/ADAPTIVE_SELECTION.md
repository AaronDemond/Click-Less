# Adaptive selection

Adaptive Selection V1 chooses which eligible shortcut Passive training or Train shows next. It keeps catalog priority and also uses mixed recall from hidden Passive trials and Train hard-mode trials. It does not change Passive chance, interval, response time, shortcut display, eligibility, Score V1 percentages, or Times Used.

The agreed contract is [Adaptive Selection V1](../spec/Adaptive%20Selection%20V1.md). This page describes the implemented behavior.

## Implementation map

| Responsibility | Source and symbols | State / effects |
| --- | --- | --- |
| Mode formulas, cooldown, Skip filter | [selection.py](../../clickless/selection.py): `selection_settings`, `smoothed_accuracy`, `choose_adaptive_shortcut`, `apply_cooldown`, `apply_skip` | Pure choice among the current eligible set |
| Passive and Train attachment | [trainer.py](../../clickless/trainer.py): `Trainer._choose_shortcut`, `tick`, `choose_training_shortcut` | Replaces the old `priority_weight` draw. Records the shown shortcut ID in memory |
| Mixed accuracy and cooldown storage | [storage.py](../../clickless/storage.py): `mixed_trial_stats`, `cooldown_history`, `save_cooldown_history`, `_remap_cooldown_history` | Reads `practice_trials`. Stores cooldown IDs in metadata `selection_cooldown` |
| Settings and persistence | [ui.py](../../clickless/ui.py): `practice_dialog`, `bind_selection_store`, `persist_selection_history` | Writes selection keys into `practice_settings`. Saves cooldown after a prompt appears |
| Merge remap | `Store._merge_shortcut_usage` | Moves cooldown history IDs onto the surviving shortcut, keeping each display as its own entry |

## What is implemented

Settings offers three modes. Mode 1, compressed priority × failure rate, is the default.

| Mode | Draw |
| --- | --- |
| 1 | Weighted draw by `P^α × (1 + k(1 − A))` |
| 2 | Weighted draw by `w_p × (P / 10) + w_f × (1 − A)` |
| 3 | First choose Priority, Performance, or Random by the saved shares, then draw inside that pool |

`P` is catalog priority 1–10. `A` is Laplace-smoothed mixed accuracy, `(successes + 1) / (attempts + 2)`, from stored hidden Passive trials and Train hard-mode trials. A shortcut with no mixed trials starts at `A = 0.50`. Shown-key Passive prompts, Train without hard mode, Times Used, and unfair Passive interrupts that Score V1 does not store do not change `A`.

The accuracy window is lifetime by default. Recent uses that shortcut’s last `N` mixed trials by start time, not insert order. If fewer than `N` mixed trials exist, every mixed trial is used.

Cooldown `C` is shared by Passive and Train and survives restart. After a shortcut appears, it stays out until `min(C − 1, S − 1)` other currently eligible prompts have appeared, where `S` is the current eligible count. History IDs that are not eligible for this prompt stay stored and do not fill cooldown slots. A sole eligible shortcut remains selectable. Cooldown is applied before the mode draw. Train Skip is applied after cooldown and still avoids the skipped shortcut when another eligible shortcut remains, including when `C = 1`.

Mode 3 falls back from the performance pool to the priority pool when none of the shortcuts left after cooldown has mixed-trial history. One Train hard-mode trial is enough to keep the performance pool.

## How it is implemented

`Store.get_settings` still returns the older chance, interval, apps, seconds, and visibility defaults. Missing or invalid Adaptive Selection keys are filled by `selection_settings` when the Settings dialog opens and when Trainer chooses a shortcut. Saving Settings writes the selection keys with the other practice settings.

Trainer does not open Store. `MainWindow.bind_selection_store` gives Trainer `Store.mixed_trial_stats` and the saved cooldown list. Passive `tick` and Train `choose_training_shortcut` both call `_choose_shortcut`, which reads the current window’s mixed stats, applies cooldown and optional Skip, draws one shortcut, and appends that ID to the in-memory history. After the prompt is shown, `persist_selection_history` writes the list back to metadata.

`mixed_trial_stats` counts every stored `practice_trials` row for the shortcut. Score V1 already stores only hidden Passive trials and Train hard-mode trials, so that table is the mixed accuracy source. Recent order uses `started_at`, then trial ID.

Cooldown history keeps the last 1,000 displayed IDs so ineligible IDs can be skipped while still covering the maximum `C` of 100. Merge and practice-duplicate cleanup call `_remap_cooldown_history` after trials move. Deleted IDs can remain in history and match no current candidate.

The Settings dialog shows mode-specific knobs and hides recent `N` unless the window is recent. Mode 2 weights stay linked: editing one writes `1` minus that value into the other. Mode 3 Save stays disabled until each share is in range and the three shares add to 1 after rounding to two decimal places. Invalid visible fields disable Save and leave the previous saved values in place.

## Behavior

| Given | When | Then |
| --- | --- | --- |
| Default or unset selection keys | Passive or Train chooses | Mode 1, lifetime accuracy, `N = 20`, `C = 10` |
| Two eligible shortcuts with mixed history | Next prompt | Draw uses the selected mode’s weights after cooldown |
| Recent window and an older trial stored later | Next choice | Recent `A` follows start time |
| Mode 3 performance pool and no mixed history left | Next prompt | Falls back to the priority pool |
| Train Skip and another eligible shortcut | Next Train prompt | Skipped shortcut is not chosen |
| Settings values out of range or Mode 3 shares not adding to 1 | Save | Save stays disabled; previous saved values remain |

## Invariants

- Eligibility, Passive timing, and answer matching stay with [Automatic practice](AUTOMATIC_PRACTICE.md) and [Train](TRAIN.md).
- One prompt still shows one shortcut.
- Score V1 display stays raw and stays separate for Passive and Train.
- Catalog backups omit Adaptive Selection settings and cooldown history.
- Restored or undone mixed trials change `A` on the next selection.

## Evidence and gaps

[AdaptiveSelectionTests](../../tests/test_adaptive_selection.py) covers Mode 1 mixed weights, Settings save and reopen, recent start-time order, cooldown filtering and merge remap, Train Skip at cooldown 1, Mode 3 fallback, and the rule that shown-key prompts, non-hard Train, and Times Used leave mixed accuracy unchanged. Those checks were run for this implementation. They do not establish a live Passive or Train session on Windows.

Known gaps:

- [TrainerTests.test_automatic_practice_uses_priority](../../tests/test_core.py) and [test_training_weights_repeats_and_skip](../../tests/test_core.py) still assert the old `priority_weight` values and Train repeat reduction.
- [ManualSettingsTests](../../tests/test_manual_settings.py) still walks the Settings tab order from before Adaptive Selection and the later Times Used controls.
- `priority_weight` remains in [trainer.py](../../clickless/trainer.py) and is no longer used for selection.
- `get_settings` does not itself insert Adaptive Selection defaults. Callers that read raw stored JSON without `selection_settings` will not see those keys until Settings is saved.
- Invalid stored selection values fall back to defaults at choice time instead of blocking selection.
- A failed `save_cooldown_history` has no dedicated Settings-style recovery message.
- The Settings grid keeps hidden mode fields in place, so unused rows can leave empty cells.
- Native Windows review of the longer Settings form, Large mode, and live prompt order has not been done.

See [known issues](../KNOWN_ISSUES.md#adaptive-selection-v1) and [accessibility](../ui/ACCESSIBILITY.md#dialog-tab-order).
