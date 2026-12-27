# Needs Practice V1

**Status** - Specification for implementation\
**Date** - 2026-12-27\
**Product** - Click Less / Learning Shortcuts\
**Scope** - A fourth catalog tab, a combined recall percentage and three configurable thresholds

## 1. User experience

Select an application in the Click Less catalog and choose **Needs Practice** immediately after **Favorites**. The tab shows which shortcuts you struggle to recall and how often you get each one right. When several applications are open, the success rate is shown for all of them so you can compare.

By default a shortcut appears once it has **at least 10 lifetime scored attempts** and **less than 60% success on its most recent 20 scored attempts**. If it has only 10 through 19 attempts, use all of them. Each row shows the percentage and the actual successes and attempts. The lowest success rate comes first within each application.

For example, a shortcut has 30 successes in its first 100 attempts and then 20 consecutive successes. **Lifetime** shows it at **41.67% (50/120)**. **Recent (20)** leaves it out because the last 20 were all successful. Switching back restores the Lifetime result immediately. Neither choice changes how Click Less selects the next prompt.

### Agreed behavior

| Decision | V1 contract |
| --- | --- |
| Tab order | **All shortcuts**, **Selected**, **Favorites**, **Needs Practice (count)** |
| Attempts | Pool scored Passive and Train attempts for each individual shortcut. Apply the minimum to lifetime history in both views. |
| Comparison | Success rate strictly below the configured percentage. Equality meets the target. |
| View | Choose **Lifetime** or **Recent (N)** above the table. Default to Recent and remember the choice across restarts. |
| Settings | Let the user change the minimum lifetime attempts, success threshold and recent window independently of Adaptive Selection. |
| Eligible rows | Include disabled shortcuts. Exclude Reference shortcuts. Update automatically as history changes. |
| Feedback | Show success rate for every open application whenever an expanded section uses this tab, with “—” where there is not enough data. Show a live count on the tab and four distinct empty states that say what to do next. |
| Training | No dedicated training action, training filter or change to the practice scheduler. |

### Implementation decisions for details left open

These are proposed V1 defaults for details outside the agreed behavior. The following sections specify how to implement them consistently.

- Share one window preference and one set of thresholds across the local catalog. Each open application keeps its own active tab.
- Count qualifying shortcuts before applying the table search or folding groups. A tab tells the user how many shortcuts need work, even while a search hides some.
- Include muted shortcuts under the same rule as disabled shortcuts. A mute continues to affect prompting.
- Use whole-number settings. Allow 1–1,000 for each attempt count and 1–100 for the target percentage.
- Use the existing two-decimal score style with a fraction. While the Success Rate column is visible, one sort applies to every open application. Remember it separately from the ordinary catalog sort during the current session.

### Reading guide

- [Scoring and eligibility](#2-scoring-and-eligibility) and [worked examples](#3-worked-examples) define the result.
- [Catalog behavior](#4-catalog-behavior), [the table](#5-success-rate-and-table-order) and [empty states](#6-empty-states) define what the user sees.
- [Settings](#7-settings-and-persistence) and [data access](#8-data-access-and-computation) define the stored preferences and derived data.
- [Updates](#9-updates-and-recovery), [interaction safety](#10-interaction-safety-and-accessibility) and [implementation map](#11-implementation-map) cover integration, failure handling and [backups](#94-backup-and-restore).

## 2. Scoring and eligibility

### 2.1 The unit of history

One attempt is **one committed row** in `practice_trials` for the current `Shortcut.id`. Lifetime means all such rows still in this database, including history retained by merge or restore. It has no time limit. Read the actual records even when the user has switched practice modes since earning them.

[Score V1](Score%20V1.md) owns which prompts produce trials. [Store.record_trial](../../clickless/storage.py) validates and commits a finished trial. [MainWindow.begin_score_prompt and record_score_outcome](../../clickless/ui.py) handle eligibility and settlement. The catalog consumes those records without running a second outcome detector.

| Event | Effect on this tab |
| --- | --- |
| Passive **Hide shortcut** or **Reveal button**, or Train hard mode | Count the trial once when Score V1 stores it. Starting a prompt alone changes nothing. |
| Stored `success` | Add one attempt and one success. |
| Stored `fail`, `reveal`, `skip`, `dismiss` or `interrupt` | Add one attempt and zero successes. Use the stored `scored` flag for arithmetic. |
| Reveal followed by correct input | The stored reveal remains one miss. No second attempt or success. |
| Passive interruption subject to the five-second rule | Below 5.0 seconds Score V1 discards it. At or above 5.0 seconds a stored interrupt counts as a miss. An explicit dismiss can count even earlier. |
| Shown-key Passive or Train without hard mode | No scored trial. Neither the lifetime minimum nor the recent window advances. |
| Wrong key before settlement, pending prompt, failed trial write | No new committed record, so no change. |
| Ordinary use, clearing Times Used, daily graphs, session points or a cooldown entry | No effect on recall history. |

A shortcut with 100 visible-key prompts and nine scored attempts still has nine attempts. Never infer missing trials from historical display counts or application usage. A stored record contributes irrespective of the current app focus, visibility setting, enabled flag, favorite flag or trainer configuration.

### 2.2 Which shortcuts can appear

1. Begin with the current catalog shortcuts in the application scope defined in section 4.
2. Exclude any row for which `Shortcut.reference_only` is true, even if it has stored trials, is enabled by stale data or has an unusual category. Use the property so sequence overrides follow existing classification.
3. Include all remaining types, including combinations, individual keys and practice-capable typed sequences. A disabled, muted, unfavorited, low-priority or rarely used shortcut can qualify. Do not call `Trainer.practice_candidate` to decide catalog membership.
4. Identify rows by shortcut ID throughout. Two applications may use the same keys or action text. They must receive independent histories, results and counts. Use the stored app ID for scope, including System Wide.
5. No priority weighting, recency decay, minimum per mode, cap on the number of results, manual pin, grace period or consecutive-failure rule applies.

### 2.3 Definitions and exact predicate

| Symbol | Meaning |
| --- | --- |
| `M` | Minimum lifetime scored attempts, default 10 |
| `T` | Success threshold in whole percentage points, default 60 |
| `N` | Maximum recent attempts per shortcut, default 20 |
| `L` | Lifetime attempt count for this shortcut |
| `S`, `A` | Successes and actual attempts in the selected window |
| Evaluated | In scope, nonreference and `L >= M`, with valid statistics |
| Qualifying | Evaluated and strictly below target, before search and folding |
| Matching | Qualifying and accepted by the current catalog search |

For **Lifetime**, use all `L` trials. For **Recent**, combine the two modes first, order that shortcut's trials by `started_at DESC, id DESC` and take the first `min(N, L)`. This is a count of trials, independent of dates, time zone and days elapsed. An older restored trial may change Lifetime without entering Recent. Use the same order as `Store.mixed_trial_stats`.

Sum the selected trials' `scored` values to get `S`. Count the selected rows to get `A`. Never divide by a configured window larger than the available history. Never take the last N of each mode separately or the last N trials across the entire app.

Use the following decision order. The statistics reader must distinguish a successful read with zero trials from an unavailable or inconsistent result.

```python
if shortcut.reference_only:
    return EXCLUDED
if lifetime_attempts < minimum_attempts:
    return INSUFFICIENT

expected = lifetime_attempts if window == "lifetime" else min(recent_n, lifetime_attempts)
if attempts != expected or attempts <= 0 or not 0 <= successes <= attempts:
    return UNAVAILABLE

below_target = 100 * successes < threshold_percent * attempts
return NEEDS_PRACTICE if below_target else MEETS_TARGET
```

This pseudocode assumes validated settings, a nonnegative lifetime count and a successful read. Handle read failures before entering the predicate. Use integer multiplication in Python for the comparison. Display rounding, floating-point tolerances and Adaptive Selection's smoothed accuracy must never decide membership.

At `L = M` the row is evaluated immediately. At exactly `T%` it leaves the tab. If a later miss drops it below target it returns. Recalculate from current history in either direction, including when undo reduces `L` below `M`.

## 3. Worked examples

All examples use nonreference rows, no search and the defaults unless a setting is given. Fractions represent successes divided by scored attempts. “Show” and “Exclude” describe the Needs Practice list. In a stack, another section can still display the score of an excluded shortcut under section 5.1.

| History | Selected view | Result and reason |
| --- | --- | --- |
| 0/0 | Either | Insufficient data. No percentage exists, so the score is “—” wherever the row is visible. |
| 0/9 | Either | One trial short of the minimum. |
| 0/10 | Either | Show **0.00% (0/10)**. A measured zero is a valid score. |
| 5/10 | Recent (20) | Show **50.00% (5/10)**. Only ten attempts exist. |
| 6/10 | Either | Exclude. Exactly 60% meets the target. |
| 7/10 | Either | Exclude. The target is exceeded. |
| Passive 1/2 plus Train 4/8 | Either | Show **50.00% (5/10)**. Neither mode needs ten trials on its own. |
| Passive 1/1 plus Train 4/9 | Either | Show **50.00% (5/10)**. Averaging the two mode percentages would incorrectly hide it. |
| 80/100 lifetime, including 8/20 most recent | Recent (20) | Show **40.00% (8/20)**. Lifetime would exclude it. |
| 50/120 lifetime, including 20/20 most recent | Lifetime | Show **41.67% (50/120)**. Recent would exclude it. |
| 11/20, followed by a success replacing the oldest miss | Recent (20) | The window becomes 12/20. Remove the row at exactly 60%. |
| 11/20, followed by a success replacing the oldest success | Recent (20) | Remain at 11/20. Counting another success without eviction would be wrong. |
| 29 lifetime attempts, last 20 all misses, M = 30 | Recent (20) | Insufficient even though the window is full. |
| 30 lifetime attempts, last 20 contain 9 successes, M = 30 | Recent (20) | Show **45.00% (9/20)**. A minimum larger than the window is valid. |
| 10 lifetime attempts, newest trial is a miss, N = 1 | Recent (1) | Show **0.00% (0/1)**. The next success removes it. |
| 9/10, T = 100 | Lifetime | Show **90.00% (9/10)**. Only a perfect result meets this target. |
| 1/100, T = 1 | Lifetime | Exclude at equality. A result of 0/100 qualifies. |
| 5,999/9,999 | Lifetime | Qualifies because 599,900 is less than 599,940. See section 5 for display near a rounding boundary. |

## 4. Catalog behavior

### 4.1 Tab placement and scope

Extend `catalog_tabs` in [ui.py](../../clickless/ui.py) so the main strip and every stacked strip use the same fourth checkable `CatalogTab`. Preserve IDs 0, 1 and 2. Give Needs Practice ID 3 and a named constant. Select by ID, never by the changing label. Keep the existing mutually exclusive behavior and startup tab. A zero count leaves the tab enabled so the user can inspect the explanation or change views.

| Catalog context | Scope of one Needs Practice count and result |
| --- | --- |
| One application | Shortcuts owned by that application only. Do not automatically add System Wide shortcuts. |
| System Wide | Only shortcuts owned by System Wide. |
| Show all applications | One tab count across all current applications, including System Wide once. Keep the saved application group order. Hide groups without matching rows. |
| Multiple applications open | Each strip counts only its own app. The first uses the main strip. Subsequent apps use their `AppSection` strips. Selecting Needs Practice in one leaves the other apps' active tabs alone. The Success Rate column and its sort apply to every open app, as section 5 describes. |
| Folded stacked section | Hide the section's controls and contents as usual. Keep the selected tab and recompute its count before it next becomes visible. |
| Empty catalog or application with no eligible rows | Keep the tab usable wherever a catalog strip exists. Count zero and choose the message using the order in section 6. |

Retain the catalog's existing rules for plain click, Ctrl-click, Shift-click, switching to Show all applications, sidebar ordering, drag, folding and restoring selected apps. Resolve the effective tab from `self.tabs.checkedId()` for grouped mode or the active app, and `app_tabs` for a later stacked app. Follow the existing selection lifecycle when an app leaves the stack. If a section moves into first position, rebind the main strip to its app ID, count and tab before painting. Never carry a removed app's data into its replacement.

Only the **window choice** and three numeric preferences gain persistence. Existing catalog view storage continues to own selected, folded and expanded app IDs. Do not persist active tabs, tab counts, highlights, rates or sort choices as new catalog state.

### 4.2 Lifetime and Recent controls

- When Needs Practice is selected, show two mutually exclusive controls directly below that tab strip and above its column headers, in the order **Lifetime**, **Recent (20)**. Substitute the saved `N`, including when Lifetime is selected. Keep both controls visible for an empty result.
- In a stack, place controls in each expanded section using this tab. They are synchronized views of one catalog-wide choice. A tooltip explains “Changes the score window for every open application.” Other sections have no window controls, but their visible success rates use the same window.
- Show exactly one selected choice. Activating it again does nothing. Switching choices persists the new window immediately and updates every strip count, qualifying set, score, fraction, sort and explanation together. Preserve the search, app scope, folds and other tab selections.
- Do not open Settings, restart practice, clear scores or require an Apply action to switch. Block signals while initializing or synchronizing peer controls. A single user action produces at most one preference write.
- Give the tab a dynamic tooltip. With defaults in Recent, use “Below 60% success over up to the last 20 scored attempts. Requires at least 10 lifetime scored attempts.” In Lifetime use “Below 60% success over all scored attempts. Requires at least 10 lifetime scored attempts.” Substitute actual values and use singular nouns for one.

### 4.3 Count, search and grouping

Compute these sets from a single result for each scope. An ID contributes at most once to each set.

| Set | Definition | UI use |
| --- | --- | --- |
| `P` | In-scope, nonreference IDs before search, whether or not they have attempts | Distinguishes a Reference-only scope from a lack of evidence |
| `E` | IDs in `P` that are evaluated | Distinguishes a lack of evidence from meeting the target. The size of `P` minus the size of `E` is the number of shortcuts without enough attempts |
| `Q` | IDs in `E` below the target | Use the size of this set for the Needs Practice tab count, even while another tab is active |
| `R` | `Q` intersected with the current catalog search matches, or all of `Q` without a search | Table contents and matching per-group row counts before folding |

Display a decimal count including zero, for example **Needs Practice (0)** or **Needs Practice (12)**. Use the actual count without a cap. Recalculate label width when digits change. The sidebar shortcut total and the footer's activated count keep their existing meanings.

Keep both action search and performed-key search. Reuse `filter_table`, `show_matches` and `apply_filter`. A match set of `None` means unrestricted. An empty set means the query matched nothing. Never use a truthiness fallback that converts an empty set into all IDs. Changing the tab or score window reuses current matches. The sidebar app-name filter continues to filter the sidebar alone.

Immediate keyword results and delayed semantic results each intersect the **current** qualifying IDs. Preserve catalog sort order. If the catalog or search scope changes, cancel stale work and rebuild the ID-to-index mapping through the existing [search lifecycle](../features/FINDER.md). Never map returned indices through a different candidate list. A score-only change does not require new embeddings or a new text search. Global Shortcut Finder stays independent.

In the grouped view, use existing filtered expansion behavior on entering the tab or changing the query. A manual collapse hides its children without changing `Q` or `R`. Do not force a group back open merely because a score or count updated. Keep the saved group order and the existing expansion policy on leaving filtered views. A collapsed group with matches is still a result.

**Example.** App A has 12 qualifying shortcuts and App B has four. Searching finds three in A and none in B. In a stack with both tabs active, A shows three rows and **Needs Practice (12)**. B shows the search message and **Needs Practice (4)**. In Show all applications, the tab reads **Needs Practice (16)** and only group A appears, with three matches. Clearing the search restores all 16.

## 5. Success Rate and table order

### 5.1 Cell content

Show a read-only **Success Rate** column immediately after **Shortcut** in visual order, before **Category** when Category is visible. Leave the existing activated checkbox, action, keycaps, category, usage, priority, favorite and row actions available under their usual rules. The column is visible whenever at least one expanded catalog section uses Needs Practice. While it is visible, fill it in for **every row of every expanded section**, whichever tab that section uses.

A cell displays the selected-window percentage and `(S/A)`, for example **45.00% (9/20)**. Do not substitute lifetime attempts for the fraction's denominator in Recent.

| Row | Cell | Tooltip and accessible description |
| --- | --- | --- |
| Evaluated, whether below, at or above the target | Percentage and fraction | The full description below |
| Fewer than M lifetime scored attempts | **—** | “Not enough data. 3 of 10 scored attempts.” Substitute actual values. |
| Reference | **—** | “Reference shortcuts are not scored.” |
| Scores loading or unavailable under section 9.3 | Blank | “Practice scores are not available.” Never use “—” here, because it means the read succeeded. |

- Format a normal percentage using `format_recall_score` in [storage.py](../../clickless/storage.py). Keep two decimal places. Right-align numeric values and give them the normal selected-row and theme text treatment.
- A qualifying value that would round up to the threshold must still look below it. For 5,999/9,999 at the default threshold, render **&lt;60.00% (5999/9999)**. For a positive rate that rounds to 0.00%, render **&lt;0.01%** with the fraction. An actual zero stays **0.00%**. Apply these guards only to this column. Render the less-than sign as plain text in Qt.
- Include a full tooltip and accessible description. For example, “Recent. 9 successes in the last 20 scored attempts. 47 lifetime scored attempts. Target 60%. Passive and Train combined.” When fewer than N exist, say “9 successes in 18 scored attempts available” and report the configured limit separately. For Lifetime, give the lifetime successes and attempts once.
- The combined percentage can differ from the two mode-specific percentages in the score and usage dialogs. Keep those dialogs unchanged. The graph action still opens the existing usage dialog.
- Showing a score in another section does not make that shortcut a Needs Practice result. It does not change `Q`, the tab count or which rows that section shows.
- When a row stops being evaluated, replace its percentage, accessible data, tooltip and sort value with the matching “—” state. Do not show zero or a stale fraction. When the column hides, clear its cell content.

### 5.2 Sort rules

Exactly one sort is in effect at a time, across every open application. While the Success Rate column is visible, use the score-view sort. While it is hidden, use the ordinary catalog sort.

| Action | Required order |
| --- | --- |
| Column first becomes visible in a session | Exact success rate ascending within each application. Keep application groups in their existing order. |
| Click Success Rate while ascending | Highest rate first. Click again to reverse. |
| Choose another sortable header | Apply it to every open application. Follow existing catalog first-click ascending and repeated-click reversal. Clicking Success Rate again from another sort starts ascending. |
| Change window, threshold, query or score | Reapply the chosen column and direction to the updated rows. Do not silently reset a user-chosen sort. |
| Column hides because no expanded section uses Needs Practice | Restore the ordinary catalog sort. Never leave rows ordered by a hidden score. |
| Column becomes visible again in the same session | Restore the last score-view sort. |
| Restart | Ordinary catalog opens with its existing Action sort. The score view returns to lowest success rate first. |

Compare exact ratios with `fractions.Fraction(S, A)` or cross-products. Use a numeric key once per row, outside the sort comparator. For equal rates break ties by `shortcut.action.casefold()` and then stable shortcut ID, both ascending even when the primary score direction reverses. Two different rates that round to the same text retain their mathematical order. Existing non-score columns keep their own tie behavior.

Rows showing “—” or a blank score always come after scored rows, in both directions. Order them by the same action and ID tie-break. Never construct a fraction with a zero denominator.

Maintain two remembered session sorts, one for each column state, and apply only the current one. A header click in any section updates the current sort for all sections. For example, app A uses Needs Practice and app B uses Favorites. Clicking **Success Rate** in either header reorders both apps, each within its own group. B still shows only its favorites. If A returns to All shortcuts, the column hides and both apps return to the ordinary sort. Header text, direction indicator, hover cursor and tooltip must match the current sort in every section.

### 5.3 Shared tree implementation

The catalog uses **one** `ShortcutTable` with a shared model and additional `CatalogHeader` instances in stacked sections. Avoid replacing it with a second table, duplicating shortcuts or repurposing Times Used.

1. Append a logical column for Success Rate, currently index 10. Preserve logical IDs 0–9, including the three action columns. Place the new section using its current visual index after the existing `configure_header` moves. Apply the same visual order to the main and stacked headers. Keep the three Actions sections adjacent.
2. Register the new title and sorting behavior. Use plain item data for the numeric column. Leave it out of `ShortcutDelegate.columns`, which manages persistent editors. Do not open an editor on score cells.
3. Show or hide the score column for the whole tree at once. Show it when any expanded catalog section uses Needs Practice and hide it otherwise. Use one common width, and the same label, sort arrow and click action in every section's header. Preserve horizontal alignment across the shared tree. Do not hide a column on an individual header if the underlying body still reserves its width.
4. Keep the shared header behavior. `CatalogHeader.paintSection` reads one shared header item and `configure_header` connects all clicks to one handler, which now fits because every section has the same title and sort. No per-section header state is needed. Update header tooltips and accessibility along with painting.
5. Extend `resize_columns` and `AppSection.sync_columns` for the new width. Reuse the existing responsive rules for Category and Times Used. Give the percentage enough width to remain legible. If space is tight, retain the percentage, elide the fraction first and expose the full text on hover and to assistive technology. Prefer horizontal scrolling to clipping required controls or obscuring the rate.
6. On sort changes, reuse the catalog's editor release, row reorder, hidden-state restoration and remount sequence. Apply the corrected visibility before restoring highlights. Keep header and row positions synchronized after a resize, density change, section change or scroll. A width change alone does not require reordering rows.

## 6. Empty states

Decide per active scope, after a successful read. A stacked app receives its own explanation. The single-app and Show all applications views use the main table's empty label. Evaluate in the following order and display the first matching message.

| Order | Condition | Heading | Body |
| --- | --- | --- | --- |
| 1 | `P` is empty and the scope has at least one Reference shortcut | **No shortcuts to practice here.** | Every shortcut here is a Reference shortcut. Reference shortcuts are for lookup and are not scored. |
| 2 | `E` is empty | **Not enough practice data yet.** | Complete at least 10 scored attempts on a shortcut to evaluate its performance.<br>Passive practice counts when Shortcut display is set to Hide shortcut or Reveal button. Train counts in hard mode. Practice with the keys showing does not count. |
| 3 | `E` has members and `Q` is empty | **You're all caught up!** | All evaluated shortcuts are meeting your performance target.<br>200 shortcuts don't have enough attempts yet. |
| 4 | `Q` has members and `R` is empty under an active search | **No matching shortcuts found.** | Try adjusting your search. |
| 5 | `R` has members | No message | Show matching rows subject to folding. |

Substitute the saved minimum for 10. At one, use “Complete at least 1 scored attempt on a shortcut to evaluate its performance.”

- **Reference only.** The first message never mentions attempts, because no number of attempts could make a Reference shortcut appear. A scope with even one nonreference shortcut skips it. In Show all applications it appears only when the whole catalog is Reference.
- **Not enough data.** The second message covers a new catalog and exclusively unscored prompts. Always include the line explaining what counts. Otherwise a user could practice for weeks with the keys showing and never learn why the list is empty.
- **Caught up.** The last line uses the actual size of `P` minus the size of `E` for that scope, including disabled and muted shortcuts and excluding Reference. At one, use “1 shortcut doesn't have enough attempts yet.” Omit the line at zero. Update the number as attempts are recorded or the minimum changes. For example, one shortcut that meets the target and 200 never tested must show the line with 200.

A search cannot cause the first three outcomes. If there were no qualifiers to begin with, clearing a search would not help.

Never show these messages for a folded section, a collapsed group with matches, a failed read or an in-progress refresh with no valid result. Other tabs retain their existing empty text. Update both `MainWindow.empty` and `AppSection.empty` where applicable. Enable wrapping and calculate height for the heading and every body line at the current width and font size. The existing single-row section height and fixed main label geometry can clip this text. Recalculate `fit_catalog` and section size hints after the text or available width changes.

## 7. Settings and persistence

### 7.1 Controls and validation

Add a **Needs Practice** section to the scrollable Settings panel in `MainWindow.practice_dialog`, after Adaptive Selection and before Installed applications. Include the help text “These settings control the Needs Practice list. They do not change which shortcuts are prompted.”

| Label | Default | Inclusive range | Help text |
| --- | ---: | ---: | --- |
| Minimum lifetime attempts | 10 | 1–1,000 | “A shortcut needs this many scored attempts across Passive and Train before it can appear.” |
| Success threshold (%) | 60 | 1–100 | “Show shortcuts with a success rate strictly below this percentage.” |
| Recent attempt window | 20 | 1–1,000 | “Use up to this many of each shortcut's latest scored attempts in Recent.” |

Use the existing `PracticeNumberEdit` with integer validation, zero decimals and step 1. Associate each caption with its input. Keep the percent sign in the label. Show all three fields in both views and in every selection mode. A changed N updates the Recent label while Lifetime remains selected. It does not change the Lifetime score.

- Accept only a complete whole-number value within range using the existing integer validator and locale. Do not accept blank input, fractional values, grouping separators, a pasted percent sign, scientific notation, negatives, zero or overflow as committed values. Apply the same validation to keyboard submission as to clicking Save.
- Allow temporary intermediate text during editing. Keep Save disabled if any new field or any other required setting is invalid. Show the allowed range alongside the affected field or as accessible feedback. Do not silently round, truncate, clamp typed values or convert an incomplete edit to zero. Arrow and wheel steps retain their existing bounded behavior.
- There is no ordering constraint between M and N. Neither changes the other. At N = 1 the newest scored attempt determines the percentage once the lifetime minimum is met. At T = 100 a perfect window still stays out. A zero threshold would make the list impossible to enter, so V1 excludes it.
- Initialize fields with effective saved values. Edits are local until Save. Cancel, Escape or closing without acceptance discards all three edits. Keep existing live theme previews and their cancellation behavior. A separately committed action such as reloading installed applications remains effective.
- Update `validate_fields`, change-signal wiring, the Save path and `configure_dialog_keyboard` together. Tab and Shift+Tab traverse the three fields in the order shown. They remain reachable in Large mode and on short screens.

### 7.2 Storage contract

Use the existing `metadata` row keyed by `practice_settings` through `Store.get_settings` and `Store.save_settings`. The following keys are proposed additions to that JSON object. The example is only the Needs Practice portion.

```json
{
  "needs_practice_min_attempts": 10,
  "needs_practice_threshold_percent": 60,
  "needs_practice_recent_n": 20,
  "needs_practice_window": "recent"
}
```

The first three values are JSON integers. The fourth accepts exactly `"recent"` or `"lifetime"`. Store 60 for 60%. Never reuse Adaptive Selection's `accuracy_window` or `recent_n`. Do not copy its defaults into these fields, or write a new preference when the user merely views a tab.

Use one normalizer for startup, reload and the dialog. A missing key uses its default. A present but invalid key falls back individually, preserving valid siblings. Reject booleans as integers, numeric strings, floating-point values, nulls, collections and out-of-range numbers in this new persisted schema. For example, a saved `true` minimum and valid N of 35 yield M = 10 and N = 35. Invalid window text yields Recent. Do not rewrite data on startup to fill defaults. Preserve the existing settings loader's recovery for unreadable JSON and distinguish database access errors from absent keys.

Preferences belong to the local database. They survive restarting, switching apps, merging apps and using Train or Passive. Catalog backup and restore retain the existing format. Restoring trials can change the list without importing another computer's thresholds. See [section 9.4](#94-backup-and-restore). No new shortcut field, schema migration, saved membership table or exported score is required.

### 7.3 Save without disturbing practice

`Store.save_settings` replaces the JSON object. Both the in-tab toggle and Settings must merge their changes into a fresh copy of the latest committed settings. Keep unrelated keys, including app scopes, `last_apps`, cooldown configuration, unknown compatible keys and selection parameters. A stale dialog snapshot must not restore removed app IDs or overwrite a newer window choice.

1. Validate the draft and prepare a candidate without mutating the live settings dictionary. A toggle changes just the window. A Settings save changes the three numbers and any other explicitly edited settings.
2. Determine whether any **effective practice behavior** changed. Compare normalized old and proposed practice values, excluding Needs Practice keys. Filling missing Adaptive Selection defaults on an older installation is not a user change to the trainer.
3. Save all changed practice-settings keys in one existing Store write. Publish the candidate to `MainWindow.practice_settings` and refresh dependent UI only after it succeeds. Avoid writes and expensive refreshes for unchanged values.
4. When only Needs Practice changes, skip `settle_passive_prompt`, `cancel_prompt` and `Trainer.configure`. The latter resets `next_check`. Preserve a pending prompt, deadline, visibility, answer reservations, Train score, current session, random selection state and cooldown. In particular, changing a threshold five seconds into a Passive prompt must never manufacture an interrupt.
5. If a real practice setting also changed, keep its existing behavior exactly once. Include any legitimately settled trial in the resulting refresh. Appearance-only adjustments retain their established behavior.
6. On a failed write, leave the last committed thresholds, counts and window in force. Restore all affected toggle controls with signals blocked. Report “Could not save Needs Practice settings.” using the existing warning mechanism, with a useful error detail. For a failed dialog save keep the draft available for correction or retry. Do not report success. A later score-read failure after a successful settings write follows section 9 and does not undo the saved preference.

## 8. Data access and computation

### 8.1 Boundaries

| Owner | Responsibility |
| --- | --- |
| [Store](../../clickless/storage.py) | Own SQLite reads, validated trial writes, settings persistence and existing restore, merge and undo transactions. |
| Pure calculation | Normalize view preferences, classify one shortcut from its counts and produce exact numeric sort data. Keep this logic independent of Qt and of random selection. |
| [MainWindow](../../clickless/ui.py) | Own the active window, current shortcut snapshot, effective tab per section, cached counts, search matches and coordinated refresh. |
| [Catalog widgets](../../clickless/widgets.py) and headers | Present the computed result. Existing editors remain bound to shortcut IDs. No database reads during painting. |
| [Trainer](../../clickless/trainer.py) and [Adaptive Selection](../../clickless/selection.py) | Continue consuming existing practice settings, eligibility and smoothed mixed statistics. No dependency on tab membership. |

One canonical classification function must drive the tab badge, visibility, sorting, displayed fraction and empty-state counts. Derive all of them from the same snapshot. Never calculate an individual score by reading the text of a graph, tooltip or table cell.

### 8.2 Obtaining counts

Use `Store.mixed_trial_stats(shortcut_ids, recent_n=None)` as the existing definition of mixed successes and attempts. It returns a mapping from shortcut ID to `(successes, attempts)`. Lifetime requires one pair. Recent always needs the lifetime count as well as the selected-window pair. Do not assume the recent count reveals the lifetime count when the window is full.

- For a single newly settled shortcut, request its lifetime pair. If Recent is active and `L > N` and `L >= M`, request its recent pair as well. When `L <= N`, reuse lifetime. A shortcut below M needs no recent read until it can qualify.
- For a full catalog refresh, the existing method currently issues a query per ID. Avoid repeating that cost across full catalogs, sections, searches and draws. Add a batched Store read or generalize the existing implementation, preserving the existing method's return shape and all trainer semantics. Reuse the same trial definition and ordering.
- Return both the lifetime count and selected counts from one consistent database snapshot. Build a mapping keyed by the requested IDs. A successful grouped query with no trial group for a requested, existing shortcut means zero trials. Deleted shortcuts are removed using the current catalog snapshot. A failed or interrupted query must never masquerade as an empty result.
- Restrict reads to relevant IDs when practical. Deduplicate them first. For an empty set return an empty mapping without executing SQL. Use bound parameters and bounded batches within the connection's variable limit. Do not interpolate app names, keys, search strings or numeric input into SQL.
- Keep the live Store connection on its owning thread. If work is deferred, follow the project's [async boundaries](../patterns/ASYNC_OPERATIONS.md). Never pass the UI connection or Qt items to a search or keyboard-hook worker.

The following Recent batch query illustrates two requested shortcut IDs. Generate one bound placeholder per ID in the batch and bind the validated N to `:n`. For Lifetime, a grouped `SUM(scored)` and `COUNT(*)` suffice without ranking.

```sql
WITH ranked AS (
    SELECT shortcut_id, scored,
           ROW_NUMBER() OVER (
               PARTITION BY shortcut_id
               ORDER BY started_at DESC, id DESC
           ) AS position
    FROM practice_trials
    WHERE shortcut_id IN (:id_1, :id_2)
)
SELECT shortcut_id,
       COUNT(*) AS lifetime_attempts,
       SUM(CASE WHEN position <= :n THEN scored ELSE 0 END) AS successes,
       SUM(CASE WHEN position <= :n THEN 1 ELSE 0 END) AS attempts
FROM ranked
GROUP BY shortcut_id
```

Apply the recent limit inside the aggregates. A global `LIMIT` would starve other shortcuts. Filtering rows to the recent window before counting lifetime would make M greater than N impossible. The query is illustrative. Equivalent batched reads must return the same counts as the canonical Store method.

### 8.3 Cache and refresh cost

Keep at most the statistics and derived state needed for the current catalog, keyed by ID and tagged with the relevant window, N and history revision. The data can be discarded and rebuilt. No trial lists or per-window percentages need persistent storage.

- Classify once per affected ID and aggregate counts by app. Use the same per-app results for the stacked and grouped views. Maintain rates for sorting as numeric values.
- When M or T changes, reuse valid statistics. Fetch any recent counts previously skipped for newly eligible IDs. A changed N invalidates old recent pairs, even if Lifetime is selected until the next switch.
- A settled trial invalidates that shortcut in **both** views. Re-read its window or account for eviction of the oldest entry correctly. Do not increment a full rolling denominator beyond N.
- Typing, repainting, resizing, scrolling, sorting, folding, hovering, idle timer ticks and ordinary usage events must not trigger fresh trial queries. Avoid database calls from header text generation, comparison functions and item delegates.
- If the catalog is hidden in the tray, updates may be coalesced. Bring the result up to date before presenting the catalog again. Never start an independent polling loop.

## 9. Updates and recovery

### 9.1 Refresh triggers

A visible result must update on the next safe UI turn after a successful change. The user should never need to reopen the app or switch away and back. Enqueue changes after commit and combine repeated notifications from the same operation. Preserve active practice and input responsiveness.

| Trigger | Required handling |
| --- | --- |
| Startup and initial catalog load | Load normalized preferences after startup reconciliation. Populate counts for the visible strips even if All shortcuts is active. Use existing trials immediately. |
| New committed trial | Invalidate its ID after `Store.record_trial` succeeds. Recompute its rate, eligibility, affected app count and grouped count. Insert, remove or reorder the row as needed. If the column is visible, also update the score wherever the row appears in another tab, including the change from “—” to a percentage. An active tab can become empty or gain its first row. |
| Repeated outcome notification or failed trial write | Do not increment a counter from an event. The committed records alone determine the result. Preserve Score V1's one-trial settlement behavior. |
| Window or threshold change | Apply the saved values to all scopes. Update the dynamic labels, descriptions, counts and open results even if no prompt has occurred. |
| Change apps, stack, fold or switch tabs | Rebind from the current catalog by app ID. Load missing data for a new scope. Preserve the shared window choice. If the Success Rate column appears or hides as a result, update every expanded section and apply the matching sort in the same UI update. |
| Search or delayed result | Recompute the intersection with current membership. Counts before search stay fixed. |
| Add a shortcut or ordinary Markdown import | New IDs with no history start below M. Never synthesize trials from imported usage or the presence of an identical key sequence. |
| Edit action, keys, category or owning app | Follow the actual saved ID and history. A surviving ID retains its trials. Move its contribution to the current app. Rebuild search matches and sort keys as needed. |
| Convert to Reference or remove a practice override | Exclude immediately if `reference_only` becomes true. Retain whatever history the existing Store preserves. Reevaluate if a later edit makes the same ID practice-capable again. |
| Toggle enabled, muted, favorite or change priority | The flag alone has no effect on membership. Refresh the affected controls and current sort. A real trial settled by an existing prompt rule can separately change membership. |
| Delete a shortcut or remove an application | Remove deleted IDs from statistics, counts, selection and pending refresh work. Existing deletion and cascade behavior governs history. Recreating identical text under a new ID does not revive the old score. |
| Linked-app repair, discovery merge or duplicate cleanup | Refresh from surviving IDs after the transaction, including trials moved by `Store._merge_shortcut_trials`. Pool those trials once and order them by start time. Never average two old percentages or add their badge counts. |
| Backup restore | Invalidate restored or merged histories on every successful restore. An existing shortcut can receive trials even when zero new shortcuts were inserted. Repeated trial IDs skipped by Store contribute no additional attempt. |
| Undo import | Reevaluate surviving shortcuts whose imported trials were removed, even if no shortcut row was deleted. Older trials can reenter a recent window. Remove any deleted rows from all caches. |
| Failed or cancelled import, edit or merge | Do not expose uncommitted rows. Keep or restore the last committed catalog, including any independent trial legitimately committed before the operation failed. |
| Clear Times Used or record normal usage | Preserve recall statistics. Let existing usage display and usage-column sorting update normally. |
| Theme, density or layout change | Recalculate widths, wrapped message heights, section geometry, icons and focus styling without changing data. |

**Integration detail.** `MainWindow.refresh_table(previous)` can reuse a row when the `Shortcut` value is unchanged. Trial history lives outside that value. Refresh score cells and membership independently of row creation or shortcut equality. Likewise, `MainWindow.import_backup` can call `refresh_scores()` without calling `reload()` when `added` is zero. Cover the history-only path explicitly. A transaction affecting unknown IDs can safely request one full statistics rebuild.

### 9.2 Applying a result safely

1. Capture the current shortcut IDs, effective settings and scope. On a catalog change discard invalid IDs and cancel obsolete search work first.
2. Obtain statistics and validate them. Build new sets and per-app counts before changing visible widgets. If a deferred response belongs to an older catalog or window, discard it. A late search result can change matches only for the query and candidate mapping that produced it.
3. Resolve each section's active tab. Update count labels for all visible strips, including inactive Needs Practice tabs. Recompute distinct row visibility, score fields, group totals and empty messages in one UI update.
4. Reorder affected children using the chosen sort. Refresh section headers, selected IDs, footer actions and visible editors. Use signal blockers and `try/finally` to restore updates even if a refresh is interrupted. Do not recursively activate tab handlers during programmatic synchronization.
5. Preserve user focus and scroll wherever possible. When a newly qualifying shortcut sorts above the viewport, keep the first visible surviving shortcut anchored. If its ID disappeared, prefer the next surviving row in the old order, then the preceding one. Clamp scroll to the new range. Do not auto-select a replacement.
6. Defer disruptive reordering until an editor signal returns or a group drag completes or cancels. Keep the latest committed change pending. Revalidate action targets against current IDs before writing. On window close cancel queued work or guard callbacks with the closing state before touching widgets or Store.

### 9.3 Failure states

A read failure is different from a genuine lack of practice data. Preserve unrelated tabs and practice even when this feature cannot refresh.

| Condition | Response |
| --- | --- |
| Trial query fails, snapshot is incomplete or counts are impossible | Mark affected scopes unavailable. Show **Needs Practice (—)** and, if selected, “Could not load practice scores. Try again.” Provide a Retry action that repeats the read with current preferences. Do not show a fabricated zero, congratulations or stale actionable rows. |
| Only one affected app is known | Its scope and any combined scope containing it are unavailable. Other complete app results remain usable. Do not publish a misleading partial grouped count. |
| No valid data yet during deferred initial load | Show **Needs Practice (…)** while pending. Avoid an empty-state flash. Replace the pending label with the actual count or the error state when the read finishes. A synchronous read needs no loading UI. |
| Retry, tab reactivation or later successful refresh | Rebuild affected statistics from Store and clear the error. Preserve the query, selected view and thresholds. Avoid retry loops on every timer tick. |
| Saved preference rejected or database write fails | Follow section 7.3. Do not switch one section while its peers continue showing another window. |
| Row or section disappears during refresh | Discard work for the missing ID. Resolve surviving app mappings before rebinding. Never attach a result to a row by its former index. |
| Search model unavailable | Retain the existing keyword matches and intersect them with the current qualifying set. Treat score reads independently. |

A failed display read must never be reported as a failed trial write. Keep the trial committed. Rendering failures must not trigger a second prompt settlement. Use the existing [error handling patterns](../patterns/ERROR_HANDLING.md) and avoid including raw shortcut histories in user-facing diagnostics.

### 9.4 Backup and restore

This section gathers the backup rules in one place. [Score V1](Score%20V1.md#backup-and-restore) owns how practice history is written, matched and undone.

**What a backup carries**

| Data | In the backup | Reason |
| --- | --- | --- |
| Practice history | Yes, for the selected applications | It is the only source of the results in this tab. |
| Needs Practice list, counts and percentages | No | They are recalculated from the history. |
| The three thresholds and the Lifetime or Recent choice | No | They stay on each computer. A new computer starts at 10 attempts, 60%, 20 recent attempts and Recent. |

**What happens on a restore**

- Merge restored attempts with existing ones in the order defined in section 2.3. Skip an attempt whose trial ID is already stored, so it is never counted twice.
- Evaluate the merged history with the thresholds and window already saved on this computer.
- Refresh after every successful restore, including one that adds history but no new shortcuts. This is the easiest case to miss. See the integration detail in section 9.1.
- A failed or cancelled restore changes no history, list, count or preference.
- Undoing an import removes the attempts that import added, then recalculates the list. Attempts that were already on an existing shortcut remain. A shortcut the import created is deleted with all its attempts.
- A backup made before practice history was included adds no attempts. Its new shortcuts start with none.

**Examples to test against**

All examples use the default thresholds.

| Starting point | Action | Expected result |
| --- | --- | --- |
| A backup has been restored once | Restore the same file again | The same attempts, percentages, list and counts as after the first restore. |
| 12/20 lifetime, so Recent (20) is also 12/20 | Restore 20 older attempts, all misses | Lifetime becomes **30.00% (12/40)** and shows the shortcut. Recent (20) stays at 12/20 and leaves it out. |
| Existing shortcut at 4/8 | Restore 1/2 from other attempts, with no new shortcuts | The shortcut appears at **50.00% (5/10)** and the tab count rises by one without reopening the app. |
| The previous result, 5/10 | Undo that import | The shortcut returns to 4/8, has too few attempts and leaves the list. |
| Empty install with matching settings | Restore a backup of every application | The same shortcuts, percentages and counts as on the original computer. Compare by application, keys and action, because restore assigns new shortcut IDs. |
| Empty install, original computer used a 70% threshold | Restore the backup | The history matches, but the list uses 60% until the user changes it. |
| Any existing list | A restore fails partway | The list, counts and settings are exactly as before. |

## 10. Interaction safety and accessibility

### 10.1 Selection and existing actions

There are three independent concepts in the catalog. Membership in Needs Practice comes from performance. Activation is the saved practice checkbox. Highlighting is the temporary selection for row operations. Never change any one merely to make it agree with another.

- Keep the checkbox, favorite, priority, graph, edit, delete, multi-selection and keyboard actions working through existing catalog handlers. The user can enable a disabled shortcut from this view. Enabling it leaves its score unchanged unless an independent scored event occurs.
- Preserve the current explicit tab-change and query-change selection behavior. For automatic refresh, window changes and sorting, retain only still-visible selected IDs. Clear hidden or removed rows, including a hidden current item, before re-enabling bulk actions. Recalculate the highlighted count and tooltips.
- For highlighted-row actions, filter out hidden rows, rows with a hidden or collapsed parent, out-of-scope rows and deleted IDs. For a Needs Practice section also require current membership and search visibility. Validate by stable ID immediately before applying an action. A control recycled after sorting must act on its newly bound ID.
- If the target set changes while a bulk confirmation is open, abort that action and ask the user to review the current selection. Never silently substitute different targets or delete a shortcut that left the requested selection.
- Preserve the separate [catalog-wide checkbox commands](../features/CATALOG.md#navigation-and-selection). **Select all** and **Clear selection** continue to operate on all eligible shortcuts in the selected applications, or the whole catalog in Show all applications. Neither the tab, search, collapsed groups nor folded sections narrow these commands. Keep their existing scope hints and activated total.
- An editor save can leave a shortcut outside the current filter. Save the edit normally and preserve the catalog's existing application navigation. Do not force the row visible, select a hidden item or scroll to a filtered-out row. If the user's save changes an active prompt, only existing practice rules may settle it.

### 10.2 Layout and input

- Reuse the existing [design system](../ui/DESIGN_SYSTEM.md), [component catalog](../ui/COMPONENT_CATALOG.md) and [accessibility conventions](../ui/ACCESSIBILITY.md). Provide visible keyboard focus, selected state, meaningful accessible names and descriptions, and text conveying the full result without relying on color.
- Expose the scope and count in the tab's accessible name and the chosen window in the controls' checked state. In a stack, distinguish controls by application name. Keep the full numeric result available even when the visible fraction is elided. A focus change alone performs no write.
- Allow keyboard navigation to the fourth tab and window choices using the same conventions as adjacent controls. Skip hidden controls. If a focused control disappears during folding or filtering, move focus to the nearest surviving tab or disclosure for that scope. Do not steal focus from search, the editor or the target application on a background update.
- Update the main `filters` grid, search placement, stretch columns, divider span, folded heading and `AppSection` strips together. The current layout reserves three tab positions. A fourth button must not overlap the search field or consume its spacer. Keep search available when the first stacked app is folded and a later app is open.
- Measure the actual label widths with current font metrics, including selected weight, count digits and Large mode. Use the existing stacked search layout when the single line would collide. If even the tab strip cannot fit, wrap between complete tabs in reading order, keeping Needs Practice immediately after Favorites. Keep the window controls on their own row. Recompute heights after changes.
- At the existing minimum window size, during resizing, in light and dark themes and with Large mode, keep the tab, both view choices, settings inputs and full empty-state text reachable. Preserve table horizontal scrolling and vertical editor virtualization. Do not introduce a new global shortcut or change performed-key capture.

## 11. Implementation map

The source references below identify existing attachment points. This document specifies future behavior. It does not claim the fourth tab already exists.

| Area | Source and current symbols | Change to make |
| --- | --- | --- |
| Catalog tabs and sections | [ui.py](../../clickless/ui.py) — `catalog_tabs`, `CatalogTab`, `AppSection`, `MainWindow.build_ui`, `filter_app_tab`, `sync_sections` | Introduce tab ID 3, dynamic per-scope labels, synchronized window controls and section-aware messages, including the Reference-only case and the count of shortcuts without enough attempts. |
| Scope and filtering | [ui.py](../../clickless/ui.py) — `choose_catalog_app`, `show_all_apps`, `filter_table`, `show_matches`, `apply_filter` | Resolve the effective tab per app and intersect membership with current search. Preserve the broader checkbox scope. |
| Search timing | [finder.py](../../clickless/finder.py) — `SearchWindow.search_actions`, `cancel_search`, `finish_search` | Keep the existing cancellation and result mapping. Apply current membership in the main catalog. |
| Table and sort | [ui.py](../../clickless/ui.py) — `CatalogHeader`, `configure_header`, `refresh_header_labels`, `sort_by_header`, `sort_value`, `apply_column_sort`, `resort_sorted_column` | Add one logical column, filled in for every expanded section while visible. Share one sort across sections and switch between the two remembered sorts when the column shows or hides, including deferred sorts. |
| Layout and row controls | [ui.py](../../clickless/ui.py) — `layout_catalog`, `position_app_heading`, `resize_columns`, `fit_catalog`, `sync_row_controls` and [widgets.py](../../clickless/widgets.py) — `ShortcutDelegate` | Size the fourth tab, messages and percentage. Preserve editor pooling and action bindings. |
| Preferences | [ui.py](../../clickless/ui.py) — `practice_dialog`, `PracticeNumberEdit`, `configure_dialog_keyboard` and [storage.py](../../clickless/storage.py) — `get_settings`, `save_settings` | Validate the three numeric edits, persist the window and distinguish display-only saves from trainer changes. |
| Statistics | [storage.py](../../clickless/storage.py) — `Shortcut.reference_only`, `mixed_trial_stats`, `format_recall_score` | Reuse the existing classification, pooled order and display convention. Return lifetime evidence alongside window counts. |
| Score and catalog changes | [ui.py](../../clickless/ui.py) — `record_score_outcome`, `refresh_scores`, `refresh_table`, `reload`, `import_backup`, `undo_import`, `after_removal`, `change_app` | Update from committed history, including edits and history-only restores. Handle discovery and cleanup paths that rebuild the table directly. |
| Highlight safety | [ui.py](../../clickless/ui.py) — `selected_ids`, `selection_changed`, `edit_selected`, `remove_shortcuts`, `update_enabled` | Remove stale highlighted targets without changing app-wide activation commands. |

### Suggested implementation order

1. Establish defaults, setting normalization, the mixed-count read and the pure classification rule. Keep the [Adaptive Selection contract](Adaptive%20Selection%20V1.md) intact.
2. Add the Settings section and shared window persistence. Separate display preference changes from trainer reconfiguration before wiring the toggle.
3. Integrate tab counts, scope, search and empty states. Use the existing tree and ensure other tabs still work when the count is zero or unavailable.
4. Add the score column, exact numeric sort, “—” states, shared sort and responsive sizing.
5. Connect trial settlement, restore, undo, merge, deletion and failure recovery. Recheck highlight safety and editor rebinding across live changes.

### V1 boundaries

The feature is complete when the same committed history, settings and scope always produce the same qualifying IDs, counts, fractions and order, including after restart or restore with the same sort choice. The list updates without manual maintenance. A user can see why a shortcut qualifies, why a list is empty, what kind of practice counts and how many shortcuts still lack enough attempts.

Dedicated training, automatic enabling, per-app thresholds, new prompt outcomes, score resets, changes to Adaptive Selection, historical trend graphs and backup format changes remain outside this version. Follow the project's [verification and approval rules](../testing/CONVENTIONS.md) before writing or running implementation tests.
