---
name: search-review
description: Inspect search ranking, model assets and latency. Use only for an explicitly requested read-only review.
---

# Search review

Work read-only. Return findings in chat. Never edit code or documentation, create files, run builds, change Git state or run commands with side effects.
Read applicable instructions and only relevant docs, code and tests. Respect the requested scope. Verify paths and follow renamed equivalents. Focus on ShortcutMaster. Default to the relevant current changes or the main flow if clean.

1. Trace query normalization, candidate selection, scoring and display in `shortcutmaster/search.py`, `finder.py` and their callers. Identify the intended ranking rules first.
2. Compare exact shortcuts, partial names, aliases, punctuation, blank queries and ties. Check stale results after edits or rapidly changing queries.
3. Verify references to model and tokenizer assets, offline or missing-model behavior, caching, invalidation and UI-thread blocking. Check that failures leave a usable recovery path.
4. Give a small sample catalog and a query that exposes each issue. Separate cold start from repeated searches. Avoid invented timings or ranking expectations.

Report confirmed findings first, by impact. Give a file and line or symbol, a concrete failure scenario and a minimal remedy. Separate hypotheses and unverified checks. If clear, state what you inspected and any gaps. Keep it brief.
