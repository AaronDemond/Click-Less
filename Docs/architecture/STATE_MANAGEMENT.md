# State management

## Ownership map

| State | Authoritative owner | Scope and lifetime | Allowed writers | Persistence |
| --- | --- | --- | --- | --- |
| {{Value}} | {{Source link and symbol}} | {{Control, window, session or app}} | {{Mutation API}} | {{Storage or transient}} |

## {{State transition}}

- **Before** — {{Required state and preconditions}}
- **Action** — {{Command, event or external change}}
- **After** — {{Result and affected observers}}
- **Failure or cancellation** — {{Restore, retain or discard behavior}}
- **Invariant** — {{Condition that must remain true and a test link}}

## Synchronization

{{Explain which thread or process owns writes, how other views refresh, how stale data is detected and when subscriptions end.}}

See [async operations](../patterns/ASYNC_OPERATIONS.md) and [data access](../patterns/DATA_ACCESS.md).
