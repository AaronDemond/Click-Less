# Event handling

## {{Event or command}}

| Property | Contract |
| --- | --- |
| Intent | {{Request for work or notification of a completed change}} |
| Producer | {{Source link, symbol and dispatch condition}} |
| Payload | {{Type, required fields and validation}} |
| Consumers | {{Handlers and allowed side effects}} |
| Delivery | {{Thread, order, duplicate handling and reentrancy}} |
| Lifetime | {{Who registers and who removes subscriptions}} |

**Reference** — {{Link the producer, a handler and its tests.}}

**Avoid** — {{Describe a feedback loop or duplicate listener and the established prevention technique.}}

**Verify** — {{Open, close and reopen a view. Explain how to check the expected number of deliveries per action.}}

See [keyboard shortcuts](../ui/KEYBOARD_SHORTCUTS.md) for input routing.
