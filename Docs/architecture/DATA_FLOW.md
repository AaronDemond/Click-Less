# Data flow

Repeat this section for workflows that cross module or process boundaries. Start with a common action such as saving a preference, if supported.

## {{User action}}

**Trigger** — {{Entry point and preconditions}}

| Step | Sender → receiver | Payload and validation | Observable result | Source |
| --- | --- | --- | --- | --- |
| 1 | {{Control → handler}} | {{Input}} | {{Immediate feedback}} | {{Link and symbol}} |
| 2 | {{Handler → owner}} | {{Request}} | {{State transition}} | {{Link and symbol}} |
| 3 | {{Owner → view}} | {{Result or error}} | {{Final UI state}} | {{Link and symbol}} |

### Alternate paths

- **Failure** — {{What was committed, what can be retried and where the error appears}}
- **Cancellation** — {{Last safe cancellation point and resources released}}
- **Concurrent changes** — {{How the app handles stale or out-of-order results}}

**Evidence** — {{Integration test or reproducible manual check}}

See [event handling](../patterns/EVENT_HANDLING.md) and [data access](../patterns/DATA_ACCESS.md).
