# Error handling

Trace one failure from its origin to the point where the user can recover.

| Failure category | Detected by | Translated or handled by | User feedback | Recovery |
| --- | --- | --- | --- | --- |
| {{Failure}} | {{Symbol}} | {{Boundary and error type}} | {{Surface and message}} | {{Safe next step}} |

## Reference implementation

{{Link the error type, conversion site, reporting code and corresponding test. Describe which layer logs the failure and how duplicate messages are prevented.}}

## Edge cases

- **Cancellation** — {{How an intentional stop differs from a failure}}
- **Partial success** — {{Which work was saved and what a retry can repeat}}
- **Diagnostics** — {{Allowed fields, redaction and handling of sensitive paths}}
- **Avoid** — {{Known error-handling mistake and the supported alternative}}

## Verification

{{Describe a controlled failure, expected state, user feedback and diagnostic output.}}

See [trust boundaries](../security/BOUNDARIES.md).
