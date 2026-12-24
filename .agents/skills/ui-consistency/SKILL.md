---
name: ui-consistency
description: Check desktop controls, focus, themes and layout. Use only for an explicitly requested read-only review.
---

# UI consistency

Work read-only. Return findings in chat. Never edit code or documentation, create files, run builds, change Git state or run commands with side effects.
Read applicable instructions and only relevant docs, code and tests. Respect the requested scope. Verify paths and follow renamed equivalents. Focus on ShortcutMaster. Default to the relevant current changes or the main flow if clean.

1. Compare the target view with a similar screen. Start with `shortcutmaster/ui.py`, `theme.py`, `widgets.py` and the relevant dialog. Identify shared controls and style resources.
2. Check spacing, typography, icon variants, button order and the distinction between hover, focus, pressed and disabled states. Look for hardcoded overrides that break a supported theme.
3. Trace Tab, Shift+Tab, Enter, Escape and focus restoration. Check long labels, resizing and high DPI constraints. Cite the existing component or token to reuse. Label visual checks requiring a live Windows session.

Report confirmed findings first, by impact. Give a file and line or symbol, a concrete failure scenario and a minimal remedy. Separate hypotheses and unverified checks. If clear, state what you inspected and any gaps. Keep it brief.
