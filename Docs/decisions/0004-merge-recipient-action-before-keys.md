# 0004 · Prefer action matches before key-only matches

**Status** — Accepted  
**Date** — 2026-12-24  
**Decision owner** — Project owner  
**Related records** — Revises recipient order after [0002](0002-practice-duplicate-merge-cleanup.md). [0001](0001-version-shortcut-usage-merge.md) still owns additive usage transfer and import-undo ownership. Practice-only uniqueness and Reference exemption from 0002 remain in force.

## Context

When an older practice shortcut matches more than one preferred-app practice row, merge must pick a single recipient. After 0002, `_shortcut_conflicts` preferred a both-keys-and-action match, then a key-only match, then an action-only match. That order sent a donor such as `Ctrl+K` / `Open search` onto a newer `Ctrl+K` / `Other action` row even when a newer `Open search` row also existed. The project owner asked that merge prefer keys and action, then action, then keys.

## Decision

If several preferred practice rows match a donor, choose the recipient in this order:

1. The row that shares both canonical keys and exact action.
2. Otherwise a row that shares the exact action.
3. Otherwise a row that shares canonical keys.

If more than one preferred row is in the chosen tier, use the earliest stored preferred-app row. Reference rows still do not participate in this check. Cleanup after the merge still keeps the highest `rowid` when leftover practice duplicates remain.

## Alternatives and rationale

| Option | Tradeoff | Decision |
| --- | --- | --- |
| Prefer keys before action | Keeps the donor with the same chord, even when another preferred row has the same action | Rejected by the owner's requested order |
| Prefer action before keys, after a both-fields match | Sends usage to the same described command when keys and action point at different preferred rows | Accepted |
| Merge the donor into every matching preferred row | Double-counts usage and blurs distinct shortcuts | Rejected |

## Consequences

A donor that matches one preferred row by action and another by keys transfers to the action match. A donor that matches only by keys still transfers to that key match. Later cleanup can still collapse leftover same-action or same-key practice rows under the newest `rowid`. No schema migration is required.

## Evidence

The project owner requested this recipient order and asked that documentation specify keys and action, then action, then keys. Canonical implementation: [Store._shortcut_conflicts](../../shortcutmaster/storage.py). Focused assertion: [AppVersionMergeTests.test_action_match_wins_over_different_key_match](../../tests/test_app_version_merge.py). User-visible behavior: [applications](../features/APPLICATIONS.md#conflict-handling-during-a-merge).
