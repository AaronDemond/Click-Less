---
name: storage-review
description: Check persistence, migrations, backup and recovery. Use only for an explicitly requested read-only review.
---

# Storage review

Work read-only. Return findings in chat. Never edit code or documentation, create files, run builds, change Git state or run commands with side effects.
Read applicable instructions and only relevant docs, code and tests. Respect the requested scope. Verify paths and follow renamed equivalents. Focus on ShortcutMaster. Default to the relevant current changes or the main flow if clean.

1. Trace a record from input through `shortcutmaster/storage.py`, `backup.py` and restore or import callers. Identify validation, commit boundaries and the authoritative copy.
2. Inspect save and reopen, interrupted writes, locked files, competing saves, malformed imports and older or unsupported schema versions. Check rollback, retry and migration idempotence.
3. Trace a backup through validation and restore. Determine whether invalid input can overwrite good data and whether recovery preserves IDs, links and settings. Give a disposable-fixture test and the expected surviving state. Never inspect or modify live user records or backups.

Report confirmed findings first, by impact. Give a file and line or symbol, a concrete failure scenario and a minimal remedy. Separate hypotheses and unverified checks. If clear, state what you inspected and any gaps. Keep it brief.
