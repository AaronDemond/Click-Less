# 0005 · Use H1 backup headings and reject H2 backups

**Status** — Accepted  
**Date** — 2026-12-25  
**Decision owner** — Project owner  
**Related records** — Revises heading compatibility after [0003](0003-backup-daily-usage-history.md). Daily-history payload rules from 0003 remain in force.

## Context

Ordinary Markdown import binds a shortcut table to the application named by an H1 heading. Backup export still wrote `## AppName` above each visible table. The project owner asked that export use H1 headings, and later asked that older backups which still use H2 headings throw an error instead of restoring.

## Decision

Current exports write `# AppName`, one blank line, then that application's visible table. Restore still reads the hidden v1 or v2 comment. `parse_backup` rejects a recognized backup when the visible Markdown contains any H2 heading. A v1 comment can still restore totals only when the file otherwise passes current checks, including that heading rule.

## Alternatives and rationale

| Option | Tradeoff | Decision |
| --- | --- | --- |
| Keep writing `## AppName` | Visible export tables stay on the old heading level | Rejected by the owner's request |
| Write H1 headings and still restore H2 backups from the hidden comment | Old files would keep restoring even though their visible headings no longer match import | Rejected by the owner's later request |
| Write H1 headings and reject H2 backups | Current exports match ordinary import headings; historical `##` backups fail | Accepted |

## Consequences

A newly exported backup shows `# AppName` sections. Import of a recognized backup with `##` headings reports Cannot read Markdown and restores nothing. Historical v1 and v2 files that still use H2 headings are no longer importable. Synthetic v1 files rewritten from a current H1 export can still restore totals only. No schema migration is required.

## Evidence

The project owner requested H1 export headings and later requested that H2 backups throw an error. Canonical implementation: [format_backup, parse_backup and _uses_legacy_h2_headings](../../clickless/backup.py). Focused assertions: [BackupExportHeadingTests](../../tests/test_backup_export_headings.py). User-visible contract: [backup restore](../features/BACKUP_RESTORE.md).
