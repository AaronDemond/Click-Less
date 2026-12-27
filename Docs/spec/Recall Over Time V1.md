# Recall Over Time V1

**Status** - Draft specification for review\
**Date** - 2026-12-27\
**Product** - Click Less / Learning Shortcuts\
**Scope** - Daily recall charts in the Recall scores window and in each shortcut's usage window\
**Builds on** - [Score V1](Score%20V1.md) and [Usage tracking](../features/USAGE_TRACKING.md)

## 1. User experience

Click the check mark in the title bar. Under the large Passive Recall and Training Recall percentages, a chart shows how well you remembered your shortcuts on each day.

Click the chart button on a shortcut. Under its uses-per-day chart, a second chart shows daily recall for that shortcut alone.

### Agreed behavior

| Decision | V1 contract |
| --- | --- |
| Recall scores window | The chart goes underneath Passive Recall and Training Recall. |
| Shortcut usage window | The chart goes underneath the uses-per-day chart. Both are visible together, with no switch between them. |
| Data | Calculated from attempts already saved. Nothing new is stored. |

### Decisions proposed by this spec

| Decision | Proposed V1 behavior | Section |
| --- | --- | --- |
| Passive and Training | Two separate lines, matching the two scores | [4.1](#41-lines-and-markers) |
| Date range | **7 days**, **30 days** and **All time**, opening on 7 days. In the usage window, one set of buttons controls both charts. | [3](#3-the-two-windows) |
| Days without practice | No marker. A faint dotted line joins the days on either side. | [4.1](#41-lines-and-markers) |
| Color range bar | Stays in the Recall scores window, below the new chart | [3.1](#31-recall-scores-window) |

## 2. Where the data comes from

**Daily recall can be calculated today.** The code confirms it:

- `practice_trials` in [storage.py](../../clickless/storage.py) has one row per scored attempt, including `shortcut_id`, `mode`, `started_at` and `scored`.
- `started_at` is the real clock time in milliseconds, so each attempt has a date.
- Backups already carry these rows, so restored history appears too.

No table, migration, backup or setting change is needed. The charts will include every attempt saved since scoring was introduced.

### 2.1 Calculation

For each day and mode:

> recall = successful attempts ÷ all scored attempts × 100

| Rule | Contract |
| --- | --- |
| Day | The computer's local calendar day when the prompt **started**. An attempt that starts at 23:59 and ends at 00:01 belongs to the first day. |
| Success and miss | As in Score V1. `scored = 1` is a success. Every other saved outcome is a miss. |
| Overall chart | Pool all shortcuts' attempts. Do not average the shortcuts' percentages. |
| Shortcut chart | Only that shortcut's attempts |
| No attempts | No value. Never 0%. |
| Not scored | Passive with **Show shortcut**, and Train with Hard mode off. These save no attempt. |
| Dates after today | Left out, as in the uses chart |

**Example.** On Monday, Copy is answered correctly 1 time in 1, and Paste 1 time in 9, all in Passive. Monday's overall Passive recall is 2 ÷ 10 = **20.00%**, not the 55.56% average of the two shortcuts.

Attempts are grouped using the computer's current time zone. After moving to another time zone, an old attempt made near midnight can move to the neighboring day. Times Used does not do this, because it saves the date itself.

### 2.2 What changes past values

| Event | Effect on the recall chart |
| --- | --- |
| Clear Times Used | None. The recall chart shows no reset marker. |
| Delete a shortcut or its application | Its attempts are deleted, so overall past days can change, as the overall score does today. |
| Merge duplicate shortcuts | Attempts move to the surviving shortcut. |
| Restore a backup, or undo the restore | The restored attempts appear, or disappear, on their original dates. |

## 3. The two windows

### 3.1 Recall scores window

From top to bottom:

1. The existing **Passive Recall** and **Training Recall** boxes
2. The heading **Recall over time**, with **7 days**, **30 days** and **All time** at the right
3. The recall chart, for all shortcuts
4. The detail line
5. The existing color range bar
6. **Close**

The large percentages stay all-time scores. The range buttons change only the chart and its detail line, so the two can differ. Add the tooltip “All scored attempts” to each percentage.

Open the window at about 680 by 600, instead of 560 by 340.

### 3.2 Shortcut usage window

From top to bottom:

1. The existing action name, application and keys
2. The existing Passive and Train recall percentages, with the range buttons moved to the right of this row
3. The heading **Uses per day**, its chart and its detail line
4. The heading **Recall over time**, its chart and its detail line
5. **Close**

- The range buttons control both charts. Both cover the same dates, and their plot areas line up, so a day sits directly above itself.
- For **All time**, both charts start at the earliest first use, Times Used reset or scored attempt. Earlier days with no use show 0 uses.
- With neither uses nor attempts, **All time** shows today only, as it does now.

Open the window at about 680 by 700, instead of 680 by 440.

### 3.3 Small screens

Do not open either window taller than the available screen area. When the content does not fit, put the charts and their detail lines in a scroll area. The scores, range buttons and **Close** stay outside it, so they are always reachable. Never shrink a chart below 160 pixels high.

This matters most in Large mode and at 150% display scaling, where a 1080p screen leaves roughly 700 pixels of usable height.

## 4. The recall chart

### 4.1 Lines and markers

| Element | Contract |
| --- | --- |
| Vertical axis | Always 0% to 100%, with lines at 0, 25, 50, 75 and 100. Do not zoom to fit the data. |
| Horizontal axis | Every calendar day in the range, with the uses chart's date-label rules |
| Passive | `accent` color, round markers |
| Training | A second color, square markers |
| Practised days next to each other | Joined by a solid line |
| Across days without practice | Joined by a faint dotted line, with no markers on the empty days |
| Same value on both lines | Both markers stay visible. Draw the Passive circle larger and hollow, around the Training square. |
| Legend | “Passive” and “Training” beside their markers, always shown |
| Fill under the line | None, because two fills would overlap |

- Always draw a marker on a practised day, even in long ranges. The uses chart drops markers when days are crowded, but a single isolated day would then be invisible here. Use smaller markers when days are close together.
- Do not use the red-to-purple score colors for the lines. Those describe how good a score is, not which kind it is.
- Shapes and the legend carry the difference, so it does not depend on color.

### 4.2 Detail line

Use `format_recall_score` for percentages, so they match the rest of the app.

| State | Text |
| --- | --- |
| Not hovering | “Dec 21, 2026 – Dec 27, 2026 · Passive 70.00% (14/20) · Training 62.50% (5/8)” |
| Hovering over a practised day | “Friday, Dec 25, 2026 · Passive 75.00% (3/4) · Training no score” |
| Hovering over a day without practice | “Thursday, Dec 24, 2026 · No scored practice” |

The totals when not hovering pool every attempt in the range. They are not an average of the daily percentages.

Showing the attempt count matters most for a single shortcut. It may be prompted only once or twice in a day, so its daily value can jump between 0% and 100%.

### 4.3 Empty and error states

| Condition | Text inside the chart |
| --- | --- |
| No scored attempts at all | “No scored practice yet. Use Hide shortcut or Reveal button in Passive, or Hard mode in Train.” |
| Attempts exist, but none in this range | “No scored practice in this range” |
| Only one mode has attempts | Draw that line. The other reads “no score” in the detail line. |
| Reference shortcut | “Reference shortcuts are not scored.” |
| Attempts cannot be read | “Could not load recall history.” The rest of the window keeps working. |

Keep the axes visible behind the text and wrap it, since it is longer than the uses chart's message.

## 5. Keeping the charts current

| Event while a window is open | Result |
| --- | --- |
| A scored attempt is saved | Update the percentages and the chart, using the selected range |
| The shortcut is used normally | Update both charts in its usage window, as `on_usage` does today |
| Import, restore, undo or delete | Update through the existing `refresh_scores` calls |
| Midnight passes | The next refresh moves the range forward. Calculate today once per refresh and use it for both charts. |
| Theme changes | Repaint in the new colors |

The selected range survives a refresh. It is not saved between openings, as today.

## 6. Implementation map

| Area | Source and current symbols | Change |
| --- | --- | --- |
| Daily counts | [storage.py](../../clickless/storage.py): `Store` | Add `recall_history`, described below. |
| Uses history | [storage.py](../../clickless/storage.py): `usage_history` | Add an optional `start` date, so **All time** can match the recall chart. Results without it stay the same. |
| Recall chart | New `clickless/recall_chart.py` | Add the chart widget, the detail text and the range buttons used by both windows. |
| Usage window | [usage_dialog.py](../../clickless/usage_dialog.py): `UsageDialog`, `DailyChart` | Rearrange the rows, add the second chart and share the left margin. |
| Recall scores window | [score_dialog.py](../../clickless/score_dialog.py): `ScoreDialog` | Insert the chart section between the score boxes and `range_bar`. |
| Refreshing | [ui.py](../../clickless/ui.py): `MainWindow.refresh_scores` | Make open usage windows redraw their recall chart too. |
| Second line color | [theme.py](../../clickless/theme.py): `_ROLES` | Add `chart_train`: `#5eead4` for Classic, `#00746c` for Light, `#5eead4` for GitHub Dark. |

### Reading the counts

`recall_history(shortcut_id=None, days=None, *, today=None)` returns only days with attempts, as `(successes, attempts)` for each mode:

```python
{"passive": {date(2026, 12, 25): (3, 4)}, "train": {}}
```

Let SQLite do the grouping, so a long history does not load every row into Python:

```sql
SELECT date(started_at/1000, 'unixepoch', 'localtime') AS day,
       mode, SUM(scored), COUNT(*)
FROM practice_trials
WHERE shortcut_id = ?          -- leave out for the overall chart
GROUP BY day, mode
HAVING day BETWEEN ? AND ?
ORDER BY day
```

A backup can contain an impossible date, because `_validated_trial` limits `started_at` only to a 64-bit number. SQLite returns no date for those rows, and `HAVING` drops them. They still count in the all-time percentage.

The existing index covers a single shortcut. The overall chart reads the whole table, as `recall_score` already does, so no new index is needed for V1.

### Details that are easy to miss

- `UsageDialog.refresh` calls `refresh_scores`. If `refresh_scores` is changed to call `refresh`, the two will call each other forever. Have `MainWindow.refresh_scores` call `dialog.refresh()` instead.
- Keep the names `chart`, `ranges` and `detail` for the uses chart. Existing tests read them.
- Keep `range_bar` second from the end of the Recall scores layout and the **Close** row last. An existing test checks both.
- `DailyChart` sizes its left margin from its largest count. Give both charts in the usage window the wider of the two margins, or their dates will not line up.
- `DailyChart` places a single day in the middle. Do the same.
- Range buttons need `setAutoDefault(False)`, as in the usage window, so Enter does not press the wrong one.
- Catch `sqlite3.Error` around the new read. `refresh_scores` also runs straight after an attempt is saved, and an error must not interrupt training.

### Suggested order

1. Add `recall_history` and the optional `start`.
2. Build the chart widget with its empty states.
3. Add it to the Recall scores window.
4. Rearrange the usage window and line up the two charts.
5. Connect the refreshes, then check small screens and Large mode.

## 7. Accessibility

- Name the chart “Recall per day”. Set its accessible description to the detail line shown when not hovering.
- Tab reaches the range buttons, then **Close**. Each button's accessible name includes its range.
- Hover details stay mouse-only, a limit the uses chart already has and [Known issues](../KNOWN_ISSUES.md) records. Keyboard movement between days is outside V1.

## 8. Verification

### 8.1 Proposed tests

This is a proposal, not approval to write tests. [AGENTS.md](../../AGENTS.md) requires the plan to be confirmed before any test is written or run, and only the new tests should be run.

**Standard behavior**

1. **Daily percentages.** Attempts on two days, in both modes, give the right successes and attempts for each day and mode.
2. **Recall scores window.** The chart sits below the two score boxes and pools all shortcuts. The example in section 2.1 gives 2 of 10.
3. **Usage window.** The recall chart sits below the uses chart and shows only that shortcut. Another shortcut's attempts do not change it.
4. **Range buttons.** One click changes both charts to the same first and last dates.
5. **Live update.** Saving an attempt while each window is open updates its chart and keeps the selected range.

**Edge cases**

6. **Days without practice.** An empty day has no value, while a day with only misses shows 0%.
7. **Midnight.** An attempt that starts just before local midnight belongs to that day, even if it ends after it.
8. **All time.** A first attempt before the first use moves both charts' start. With no history, both show today only.
9. **Clear Times Used.** The recall chart stays the same.
10. **Empty states.** No attempts, attempts outside the range, and a Reference shortcut each show their own message.
11. **Impossible or future dates.** Such attempts are left off the chart without an error.
12. **Failed read.** The chart shows its error text, and the window stays open.

### 8.2 Existing checks affected

From reading them, none should need changing if the names and order in section 6 are kept. The ones to watch are [test_score_dialog.py](../../tests/test_score_dialog.py), [test_usage_graph.py](../../tests/test_usage_graph.py), [test_times_used_reset.py](../../tests/test_times_used_reset.py) and [test_score_v1.py](../../tests/test_score_v1.py).

### 8.3 Manual check on Windows

With a separate data folder holding a few weeks of sample attempts, open both windows in every theme and in Large mode. Try all three ranges and hover over practised and empty days. Repeat at 150% display scaling, and check that **Close** is always reachable. Then leave the Recall scores window open, answer a hidden Passive prompt, and watch the chart update.

### 8.4 Documentation affected

If this is built, these pages will be out of date. Update them only when asked: [Usage tracking](../features/USAGE_TRACKING.md), [Component catalog](../ui/COMPONENT_CATALOG.md) and [Accessibility](../ui/ACCESSIBILITY.md). [Score V1](Score%20V1.md) lists charts of score over time as outside its version and would need a link here.

## 9. Outside this version

- Weekly averages or a smoothed trend line
- Charts for one application or category
- Goals, streaks and reminders
- Response-time charts
- Remembering the selected range
- Exporting a chart
- Scoring prompts that show their keys

V1 is complete when a user can open either window, see how their recall changed from day to day, and tell a day of misses from a day without practice.
