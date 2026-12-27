# Needs Practice

Needs Practice is a fourth catalog tab. It lists shortcuts whose combined Passive and Train recall is below the saved success target, and it shows the selected-window success rate. It does not change which shortcut is prompted, Score V1 display, or Times Used.

The agreed contract is [Needs Practice V1](../spec/Needs%20Practice%20V1.md). This page describes the implemented behavior.

## Implementation map

| Responsibility | Source and symbols | State / effects |
| --- | --- | --- |
| Settings, classification, score text, sort keys | [needs_practice.py](../../clickless/needs_practice.py): `needs_practice_settings`, `classify_shortcut`, `format_needs_practice_score`, `score_sort_key`, `empty_state` | Pure rules. No Qt and no Store reads |
| Trial counts | [storage.py](../../clickless/storage.py): `practice_score_stats`, `mixed_trial_stats` | Reads committed `practice_trials`. Recent order is `started_at DESC, id DESC` |
| Catalog tab, window controls, column, empty states | [ui.py](../../clickless/ui.py): `catalog_tabs`, `needs_practice_window_controls`, `apply_filter`, `fill_score_cell`, `choose_needs_practice_window` | Tab ID 3. Shared Lifetime/Recent choice. Success Rate is logical column 10 |
| Settings dialog | `MainWindow.practice_dialog` | Three integer fields after Adaptive Selection and before Installed applications |
| Live refresh | `record_score_outcome`, `reload`, `import_backup`, `schedule_needs_practice_refresh` | Recalculates from stored trials after a committed change |

## What is implemented

The main strip and every stacked strip add **Needs Practice (count)** after **Favorites**. The catalog still opens on **All shortcuts**. A zero count leaves the tab enabled.

Defaults for a missing or invalid preference are minimum lifetime attempts 10, success threshold 60, recent window 20, and Recent. Allowed values are integers 1–1,000 for each attempt count and 1–100 for the threshold. The window is exactly `recent` or `lifetime`.

A shortcut can appear only when it is in the current application scope, is not Reference, has at least the minimum lifetime scored attempts, and has a selected-window success rate strictly below the threshold. Disabled and muted shortcuts can qualify. Equality meets the target. Lifetime uses every stored trial. Recent uses up to `N` of that shortcut’s latest trials, or every trial when fewer than `N` exist. The lifetime minimum still applies in Recent.

The tab count is the number of qualifying shortcuts in that strip’s scope, before search. Search then hides non-matching rows without changing the count. When Needs Practice is selected, **Lifetime** and **Recent (N)** appear under that strip. Switching the window writes `needs_practice_window` immediately and updates every open strip.

The **Success Rate** column appears when any expanded section uses Needs Practice. While it is visible, every expanded section shows the selected-window percentage and fraction, or **—** when the row is Reference or has too few lifetime attempts. A failed score read shows **Needs Practice (—)** and **Could not load practice scores. Try again.** with Retry.

Settings shows **Minimum lifetime attempts**, **Success threshold (%)**, and **Recent attempt window**. Save writes those three integers with the other practice settings. A save that changes only Needs Practice keys does not settle a Passive prompt or call `Trainer.configure`.

## Behavior

| Given | When | Then |
| --- | --- | --- |
| Defaults and Recent | A nonreference shortcut has 10 lifetime misses | The tab includes it at **0.00% (0/10)** |
| Defaults and Recent | The same shortcut later reaches exactly 60% in the selected window | It leaves the list |
| Recent (20) | Lifetime is 50/120 and the last 20 trials are all successes | Recent leaves it out. Lifetime shows **41.67% (50/120)** |
| Needs Practice selected | The user chooses Lifetime | The window is saved and every open strip uses Lifetime |
| Any expanded section uses Needs Practice | The table is shown | Success Rate is visible for every expanded section |
| No expanded section uses Needs Practice | The table is shown | Success Rate hides and the ordinary catalog sort returns |
| Settings changes only the success threshold | Save | The list updates. A pending prompt is not interrupted by that save alone |
| Score read fails | Needs Practice is selected | The tab shows **Needs Practice (—)** and the retry message |

## Scoring and eligibility

One attempt is one committed `practice_trials` row for the current shortcut ID. Passive Hide or Reveal, and Train hard mode, count when Score V1 stores the trial. Shown-key Passive prompts, Train without hard mode, Times Used, and ordinary usage do not add attempts.

`classify_shortcut` excludes Reference rows, marks a shortcut insufficient below the lifetime minimum, and otherwise compares `100 * successes < threshold * attempts` with integers. Display rounding does not decide membership. A qualifying rate that would round up to the threshold is shown with a leading `<`, for example **<60.00% (5999/9999)**.

Empty states are chosen in this order: Reference-only scope, not enough practice data, all evaluated shortcuts meeting the target, then no search matches. The not-enough-data message names the saved minimum and says that shown-key practice does not count.

## Table order

The catalog opens with the ordinary Action sort. The first time Success Rate becomes visible in a session, rows sort by exact success rate ascending within each application. Unscored rows stay after scored rows in both directions. Equal rates, and unscored rows, break ties by action then shortcut ID, both ascending even when the rate direction reverses.

The window keeps two session sorts: the ordinary catalog sort and the score-view sort. Restart returns to Action ascending, and the next score view starts at lowest rate first. Sort is not saved.

## Settings and persistence

`needs_practice_settings` fills defaults for missing or invalid keys. A boolean, numeric string, float, or out-of-range value falls back for that key only. Startup does not rewrite the stored JSON to insert the defaults.

The four keys live in `practice_settings`: `needs_practice_min_attempts`, `needs_practice_threshold_percent`, `needs_practice_recent_n`, and `needs_practice_window`. Catalog backups omit them. Restored or undone trials can change the list without importing another computer’s thresholds.

A failed window or Settings write keeps the last committed values and reports **Could not save Needs Practice settings.**

## Invariants

- Needs Practice membership comes from committed mixed trials, not from Times Used or Adaptive Selection’s smoothed accuracy.
- Reference shortcuts never enter the list.
- The tab count ignores the current search.
- Success Rate visibility and sort apply to the whole shared tree.
- Changing only Needs Practice settings does not reconfigure the trainer.
- Score V1 dialogs keep their separate Passive and Train percentages.

## Evidence and gaps

No dedicated Needs Practice test file exists yet. The checks below are recipes, not a passing run.

In an isolated store, record 10 hidden Passive misses for one shortcut, open Needs Practice, and confirm the row and **Needs Practice (1)**. Switch to Lifetime and back. Save a 70% threshold and confirm a pending prompt is not cancelled by that save alone. Restore a backup that adds trials to an existing shortcut and confirm the list updates without restarting.

Native Windows review of the fourth tab, Success Rate column, empty-state wrapping, and Large mode has not been done. See [testing conventions](../testing/CONVENTIONS.md) and [known issues](../KNOWN_ISSUES.md#needs-practice-v1).
