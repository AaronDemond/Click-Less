# Keyboard shortcuts

**Registration point** — {{Link the command registry or platform binding code.}}

## Binding inventory

| Command ID | Default keys | Platform | Scope | Enabled when | Handler |
| --- | --- | --- | --- | --- | --- |
| {{ID}} | {{Chord}} | {{OS}} | {{Global, app, window or control}} | {{Condition}} | {{Source link}} |

## Conflict resolution

{{Document precedence between focused controls, dialogs, the active window and system-wide bindings. Include editable text, keyboard layouts, user overrides and unavailable combinations.}}

## Verification

- [ ] Trigger the command inside its scope and confirm it runs once.
- [ ] Try the same keys in a text field, modal dialog and another application. Compare with the intended scope.
- [ ] If remapping is supported, check duplicate detection, cancellation, persistence after restart and reset to defaults.
- [ ] If global bindings exist, check registration failure and release on exit.

Record platform-specific exceptions and link the relevant [event handlers](../patterns/EVENT_HANDLING.md).
