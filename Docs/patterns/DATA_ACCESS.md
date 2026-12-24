# Data access

## {{Store or resource}}

**Reference** — {{Storage adapter, public interface and a caller}}

| Operation | Supported entry point | Guarantee |
| --- | --- | --- |
| Read | {{Source and symbol}} | {{Missing data, defaults and cache freshness}} |
| Write | {{Source and symbol}} | {{Validation, atomicity and concurrent writes}} |
| Upgrade | {{Source and symbol}} | {{Version detection, migration and recovery}} |

## Failure and recovery

{{Describe the expected behavior when storage is unavailable, read-only or malformed. Identify what can be retried without losing user changes.}}

**Avoid** — {{Bypass or duplicated access path and the risk it introduces}}

**Verify** — {{Isolated fixture, round-trip test, interrupted write and restart behavior}}

Link storage policies to [trust boundaries](../security/BOUNDARIES.md) and owners to [state management](../architecture/STATE_MANAGEMENT.md).
