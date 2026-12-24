# Trust boundaries

## Data and entry points

Inventory the inputs this application actually accepts. Consider opened files, clipboard content, deep links, interprocess messages, plugins and network responses.

| Input or asset | Origin | Receiving component | Validation or permission check | Failure behavior |
| --- | --- | --- | --- | --- |
| {{Data}} | {{Source}} | {{Source link and symbol}} | {{Control and evidence}} | {{Safe outcome}} |

## Sensitive data

| Category | Allowed storage | Access and lifetime | Logging and export rules |
| --- | --- | --- | --- |
| {{Category only}} | {{Storage mechanism}} | {{Reader and deletion policy}} | {{Redaction or omission}} |

## Review a change

- Identify which inputs, privileges, files and processes the change touches.
- Link the code that authorizes access and validates data before use.
- Describe how to test rejected input, denied permissions and cleanup with synthetic data.
- Record unresolved risks and the owner of the next decision. Keep secrets and private user data out of examples.

See [data access](../patterns/DATA_ACCESS.md) and [error handling](../patterns/ERROR_HANDLING.md).
