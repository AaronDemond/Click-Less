# 0006 · Ignore text-field typing in Times Used

**Status** — Accepted  
**Date** — 2026-12-26  
**Decision owner** — Project owner  
**Related records** — None

## Context

Times Used previously counted any matching ordinary key while Click Less ran. A saved shortcut such as `T`, `1` or a typed sequence could increment while the user was only entering text in a field. Combination shortcuts such as Ctrl+C still needed to count. Passive-prompt answers already stayed out of Times Used.

## Decision

When Click Less can tell that the foreground thread is accepting typed text, ordinary text-field input does not increment Times Used. That includes printable characters, Shift-typed letters and symbols, Space, Enter, Tab, Backspace, Delete, arrows, Home, End, and typed sequences. Ctrl, Alt and Win combinations still count, except AltGr text. Shift+Arrow in a text field is treated as text selection.

Detection is best-effort and always runs two checks. Win32 treats a known edit class or a live caret as text entry. UI Automation then inspects the focused element and treats an Edit, a class containing `textbox` or `urlbar-input`, or a writable ComboBox or Document as text entry. Either hit is enough. If both checks are unsure, Times Used keeps ordinary matching. Ignored field typing resets matcher progress so those characters cannot finish a later sequence. Answering a prompt remains practice, not Times Used. The owner later required the always-on UI Automation check after Win32 missed Firefox's URL bar.

## Alternatives and rationale

| Option | Benefits | Costs or risks | Why selected or declined |
| --- | --- | --- | --- |
| Keep counting every matching key | No new detection path | Typing inflates Times Used for typeable shortcuts | Declined by the project owner |
| Ignore typeable keys whenever detection is unsure | Fewer false counts in custom editors | Real single-key shortcuts would stop counting in unknown controls | Declined; unsure cases keep current counting |
| Ignore detected text-field typing and keep combinations | Typing no longer looks like shortcut use | Custom editors without Win32 or UI Automation text-input signals can still count typed keys | Accepted |
| Add always-on UI Automation after the Win32 check | Browser URL bars and similar custom fields can be classified | About 2 ms extra work per typeable key; a hung accessibility query remains a hook risk | Accepted after Firefox URL-bar typing still incremented Times Used |

## Consequences

Times Used is no longer a raw count of every matching key. Developers changing usage matching must keep the text-field exclusion in `observe_usage`, not only in `UsageMatcher.match`, and must keep both detectors running. Revisiting this choice would be justified if custom editors keep inflating counts or if either detector starts hiding real shortcuts.

## Evidence

The project owner asked that typeable text-field input stop counting, confirmed that the rule applies whenever Times Used is recorded, and accepted best-effort detection with ordinary counting when the focused control is unknown. After Firefox URL-bar typing still incremented Times Used, the owner asked that Win32 and UI Automation always both run. Canonical implementation: [text_field_typing](../../clickless/usage.py), [is_uia_text_input](../../clickless/windows.py), [WindowsObserver.text_input_focused and observe_usage](../../clickless/windows.py). Focused assertions: [TextFieldUsageTests](../../tests/test_text_field_usage.py). User-visible contract: [usage tracking](../features/USAGE_TRACKING.md).
