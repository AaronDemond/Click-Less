# Background and asynchronous work

## {{Operation}}

- **Reference** — {{Entry point, worker and completion handler}}
- **Owner** — {{Lifetime and component responsible for cleanup}}
- **Execution** — {{Where work runs and how results reach the UI thread}}
- **Progress** — {{Busy state, feedback and which controls remain available}}
- **Repeated requests** — {{Queue, replace, ignore or combine and why}}
- **Exit** — {{Cancellation, timeouts, window closure and shutdown behavior}}
- **Avoid** — {{Blocking call or stale update and the supported approach}}

## Verification

| Scenario | Expected outcome | Test or manual check |
| --- | --- | --- |
| Older request finishes last | {{Visible result and owner state}} | {{Evidence}} |
| Window closes during work | {{Cleanup and late callback behavior}} | {{Evidence}} |
| Worker fails | {{Recovery and feedback}} | {{Evidence}} |

See [error handling](ERROR_HANDLING.md).
