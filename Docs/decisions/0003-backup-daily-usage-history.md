# 0003 · Include daily usage dates in backups

**Status** — Accepted  
**Date** — 2026-12-24  
**Decision owner** — Project owner  
**Related records** — Usage ownership after merge remains in [0001](0001-version-shortcut-usage-merge.md). Backup restore still skips practice duplicates rather than merging them. Heading compatibility was later revised by [0005](0005-h1-backup-headings.md).

## Context

Catalog backups already preserved each shortcut's lifetime Times Used total and other row metadata such as priority and favorite. They did not serialize `shortcut_usage` dates. A restored shortcut could therefore show a positive total and an empty daily graph. The project owner asked that export include the days shortcuts were used and that import restore those days so the graph can be charted.

## Decision

New exports write `Click Less backup v2`. Each shortcut payload keeps the existing catalog fields and adds `usage_history`: the stored daily rows only, without zero-filled gap days. Import restores those dates for newly inserted shortcuts. Lifetime totals stay independent of the daily sum, so an undated remainder is preserved and missing days are not invented. Existing v1 backups still import and restore totals only. Duplicate practice rows remain skipped and keep the destination's own history.

## Alternatives and rationale

| Option | Tradeoff | Decision |
| --- | --- | --- |
| Keep totals only | Simple, but graphs stay empty after restore | Rejected by the owner's request |
| Infer dates from the lifetime total | Would fabricate a timeline the Store never recorded | Rejected; usage tracking already refuses to infer dates from a total |
| Extend v1 in place | Older apps would fail on unexpected payload fields without a version signal | Not selected |
| Write v2 and keep reading v1 | New files carry dates; old files still restore | Accepted |

## Consequences

Readable backup tables still show the lifetime total, not each day. Daily dates now travel in the restore payload and can reveal when shortcuts were used. Malformed v2 history is rejected with the rest of the backup. Undo of a restore deletes the inserted shortcuts and cascades their restored dates. No schema migration is required.

## Evidence

The project owner requested daily-history export and restore, then asked that backup documentation describe shortcut metadata, Times Used and daily dates. Canonical implementation: [format_backup, parse_backup and _usage_history](../../clickless/backup.py), [Store.stored_usage and import_backup](../../clickless/storage.py). Focused assertions: [BackupUsageTests](../../tests/test_backup_usage.py). User-visible contract: [backup restore](../features/BACKUP_RESTORE.md).
