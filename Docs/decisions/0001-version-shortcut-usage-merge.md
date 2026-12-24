# 0001 · Combine usage under the newer shortcut

**Status** — Accepted  
**Date** — 2026-12-24  
**Decision owner** — Project owner  
**Related records** — Recipient selection and Reference handling were later revised by [0002](0002-practice-duplicate-merge-cleanup.md). Recipient order was later revised by [0004](0004-merge-recipient-action-before-keys.md). Usage transfer and import-undo ownership in this record remain in force.

## Context

Version reconciliation previously archived an older conflicting shortcut row and deleted it. Daily usage was not archived and disappeared through cascading deletion. Users need continuous usage history while retaining the newer shortcut's preferences.

## Decision

The project owner requested additive lifetime and daily history under the newer shortcut, confirmed action-first matching when keys point to another row, and confirmed permanent recipient ownership for import undo.

Choose a recipient by exact case-sensitive action, otherwise canonical keys. For legacy repeated actions, prefer matching keys and then earliest destination row ID. Add totals independently from daily records; add overlapping days without synthesizing missing dates. Keep every newer non-usage field and ID. Transfer and delete within one transaction, rejecting invalid or overflowing counts. Existing version-selection rules determine which application is preferred.

## Alternatives and rationale

| Option | Tradeoff | Decision |
| --- | --- | --- |
| Keep only newer history | Simple but loses older usage | Rejected |
| Archive older daily history separately | Recoverable but does not provide combined active history | Not selected |
| Track reversible per-import contributions | Enables subtraction on old-import undo but adds ownership/schema complexity | Rejected by the owner's confirmed permanent-transfer choice |
| Add history under the newer ID | Continuous history with the newer shortcut's settings and existing schema | Accepted |

## Consequences

Undoing the donor import does not subtract usage. Undoing the recipient import deletes combined history. Successful transfers do not create new retired archives; existing archives remain untouched by reconciliation and are not replayed. Previously lost dates cannot be recovered. No public API or schema migration is required.

## Evidence

The project owner approved this policy and the implementation plan in the task conversation. Canonical implementation: [Store.merge_discovered_apps, _shortcut_conflicts and _merge_shortcut_usage](../../shortcutmaster/storage.py). Focused verification: [AppVersionMergeTests](../../tests/test_app_version_merge.py). User-visible behavior: [applications](../features/APPLICATIONS.md).
