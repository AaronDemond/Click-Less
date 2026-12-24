# {{Feature name}}

{{Describe the user goal, where the feature starts and what is outside its scope.}}

## Implementation map

| Responsibility | Source and symbol | Dependencies |
| --- | --- | --- |
| Entry point | {{Link}} | {{Commands or views}} |
| State owner | {{Link}} | {{Lifetime and storage}} |
| Side effects | {{Link}} | {{Files, services or events}} |

## Behavior

| Given | When | Then |
| --- | --- | --- |
| {{Starting state}} | {{Main user action}} | {{Visible outcome and persisted result}} |
| {{Unsaved change}} | {{Cancel or close}} | {{Expected state and focus}} |
| {{Failure condition}} | {{Action fails}} | {{Recovery and retained data}} |

## Invariants

- {{Condition that must hold across implementations}} — {{Test link or manual check}}

## Constraints and open questions

{{Link relevant design decisions, security boundaries, platform differences and known issues. Separate unconfirmed requirements from current behavior.}}

When copying this template, add the feature to the [index](../INDEX.md).
