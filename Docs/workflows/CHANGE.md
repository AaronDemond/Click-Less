# Make a consistent change

## 1. Locate the pattern

Use the [index](../INDEX.md) to find the affected feature, owning module and nearest working example. Read the relevant tests and identify the behavior that must remain stable.

## 2. Choose the smallest useful change

Prefer the existing extension point. If two implementations disagree, check the accepted decision and the behavior under test. Record unresolved differences. For a substantial new choice, use the [decision template](../decisions/TEMPLATE.md).

## 3. Implement and verify

Update the implementation and its checks together. Use [testing conventions](../testing/CONVENTIONS.md). For visible changes, exercise the relevant input methods and window states.

## 4. Update the owning page

| What changed? | Where to record it |
| --- | --- |
| User-visible behavior or invariant | Relevant feature page and test |
| Shared implementation pattern | Pattern page and reference implementation |
| Module boundary or data owner | Architecture page and relevant decision |
| Reusable control or key binding | Catalog or shortcut inventory |
| New page or moved file | Index and incoming links |

If the documented contract still holds, leave the page alone.

## 5. Hand off

Summarize the outcome, tests run, checks skipped, documentation changes and any decision still needed. Keep the handoff in the task or review thread.
