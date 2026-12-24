# Testing conventions

## Verified commands

Record commands from the repository's scripts or continuous integration configuration. Mark commands that have yet to be run locally.

| Check | Working directory and command | Prerequisites | Success signal |
| --- | --- | --- | --- |
| Format or lint | {{Command}} | {{Tools}} | {{Expected result}} |
| Focused tests | {{Command and filter}} | {{Fixtures}} | {{Expected result}} |
| Integration tests | {{Command}} | {{Isolated resources}} | {{Expected result}} |
| Desktop smoke test | {{Launch steps}} | {{OS and display setup}} | {{Visible result}} |

## Adding coverage

{{Link one representative test. Explain naming, placement, fixture setup, isolation and teardown. Describe how to control time and background tasks without relying on arbitrary delays.}}

## Coverage by change

- **Behavior** — Check the main path, a failure and the relevant feature invariant.
- **Storage** — Check save, reopen and recovery using disposable data.
- **UI** — Check keyboard navigation, focus, resizing and supported themes where affected.
- **Background work** — Check repeated actions, cancellation and closing the window while work is pending.

Report what ran, what failed and which checks remain unverified. Link repeatable failures to [known issues](../KNOWN_ISSUES.md).
