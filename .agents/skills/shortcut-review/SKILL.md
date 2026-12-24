---
name: shortcut-review
description: Trace key routing, conflicts and focus handling. Use only for an explicitly requested read-only review.
---

# Shortcut review

Work read-only. Return findings in chat. Never edit code or documentation, create files, run builds, change Git state or run commands with side effects.
Read applicable instructions and only relevant docs, code and tests. Respect the requested scope. Verify paths and follow renamed equivalents. Focus on ShortcutMaster. Default to the relevant current changes or the main flow if clean.

1. Follow one chord from `shortcutmaster/interception.py` through normalization, registration, focus checks and dispatch. Inspect relevant UI, trainer and Windows integration code.
2. Compare global, window, dialog, text-entry and capture scopes. Check collisions, AltGr, modifier release, auto-repeat and whether one physical keypress can trigger twice or swallow ordinary typing.
3. Check failed registration, remapping, disabling, focus loss and shutdown for stale handlers. Give a minimal key sequence, focused control, expected receiver and observed or inferred result. Never register hooks, synthesize input or capture real keystrokes.

Report confirmed findings first, by impact. Give a file and line or symbol, a concrete failure scenario and a minimal remedy. Separate hypotheses and unverified checks. If clear, state what you inspected and any gaps. Keep it brief.
