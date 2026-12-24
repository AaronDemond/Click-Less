# Application architecture

{{Describe the application, the runtime it uses, and which responsibilities belong to separate windows, processes or services.}}

## Lifecycle

| Stage | Entry point or symbol | Responsibility |
| --- | --- | --- |
| Startup | {{Source link and symbol}} | {{Initialization order and prerequisites}} |
| Open a window | {{Source link and symbol}} | {{Resources created and their owner}} |
| Shutdown | {{Source link and symbol}} | {{Save, cancel and dispose order}} |

## Module boundaries

| Module | Owns | May call | Access through | Evidence |
| --- | --- | --- | --- | --- |
| {{Name}} | {{Responsibility}} | {{Dependencies}} | {{Public interface}} | {{Source or decision link}} |

## Where to extend the app

{{Identify the closest existing feature to copy, where it registers, and any boundaries enforced by tests or tooling.}}

Trace one action in [data flow](DATA_FLOW.md). Record mutable data in [state management](STATE_MANAGEMENT.md).
