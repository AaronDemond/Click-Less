# 0002 · Keep one practice shortcut after merge or cleanup

**Status** — Accepted  
**Date** — 2026-12-24  
**Decision owner** — Project owner  
**Related records** — Revises recipient selection in [0001](0001-version-shortcut-usage-merge.md); 0001 still owns additive usage transfer and import-undo ownership. Recipient order was later revised by [0004](0004-merge-recipient-action-before-keys.md).

## Context

Version merges previously compared canonical keys, including recognizable Reference expressions, and preferred an exact action match before a key match. Related launcher/client merges were skipped when any conflict existed. After those rules, a merged catalog could still keep two practice shortcuts that shared keys written in different encodings, or two practice shortcuts that shared an action. The project owner asked that a merged practice list contain no two shortcuts with the same keyboard identity or the same action, while allowing Reference rows to repeat.

## Decision

The project owner confirmed these rules in the task conversation:

- Practice rows in one application are duplicates when canonical keys match or exact action text matches.
- Reference rows never participate in those duplicate checks.
- A version merge or related launcher/client merge keeps the preferred application's shortcut and transfers Times Used.
- Discarded shortcut metadata is deleted, except usage. Donor import batches move to the surviving application.
- A later cleanup pass repairs already-merged catalogs and keeps the highest stored `rowid`.
- Chord spelling differences such as `Ctrl+K`, `ctrl+k`, `Control+K` and reversed modifiers are the same practice identity. `abc` remains different from `ab`.

## Alternatives and rationale

| Option | Tradeoff | Decision |
| --- | --- | --- |
| Keep raw JSON comparison | Misses equivalent encodings | Rejected |
| Treat Reference rows as practice collisions | Removes lookup copies the owner allowed to remain | Rejected |
| Skip related-app merges when conflicts exist | Leaves separate catalogs for the same installation | Rejected |
| Keep the newest stored practice row after cleanup | Works after original version records are gone | Accepted |
| Keep additive usage transfer from 0001 | Preserves Times Used while dropping other donor metadata | Accepted |

## Consequences

Save, import preview and merge now share the practice-only uniqueness rule. SQLite no longer unique-constrains `(app_id, keys)`, so identical Reference encodings can be stored. Older tests that expect Reference-versus-chord collisions or skipped launcher merges no longer describe current behavior. No public API change is required beyond the shortcuts-table rebuild that drops the old unique constraint.

## Evidence

The project owner approved this policy and the implementation plan in the task conversation. Canonical implementation: [Store.merge_discovered_apps, _shortcut_conflicts, _collapse_practice_duplicates, practice_duplicate and _write_shortcut](../../shortcutmaster/storage.py). Focused verification: [MergeDuplicateCleanupTests](../../tests/test_merge_duplicate_cleanup.py). User-visible behavior: [applications](../features/APPLICATIONS.md#merge-and-duplicate-cleanup).
