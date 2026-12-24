# Engineering index

Choose the row closest to your task. Follow related links only as needed. For a first visit, start with the [architecture overview](architecture/OVERVIEW.md).

| Task | Start here | Also check |
| --- | --- | --- |
| Locate an entry point or cross a module boundary | [Architecture](architecture/OVERVIEW.md) | [Decisions](decisions/TEMPLATE.md) |
| Trace a user action or event | [Data flow](architecture/DATA_FLOW.md) | [Event handling](patterns/EVENT_HANDLING.md) |
| Change shared or window-specific state | [State management](architecture/STATE_MANAGEMENT.md) | [Data access](patterns/DATA_ACCESS.md) |
| Run background work | [Async operations](patterns/ASYNC_OPERATIONS.md) | [Errors](patterns/ERROR_HANDLING.md) |
| Find an existing control | [Component catalog](ui/COMPONENT_CATALOG.md) | [Design system](ui/DESIGN_SYSTEM.md) |
| Create or extend a component | [Component conventions](patterns/COMPONENTS.md) | [Accessibility](ui/ACCESSIBILITY.md) |
| Add a command or key binding | [Keyboard shortcuts](ui/KEYBOARD_SHORTCUTS.md) | [Event handling](patterns/EVENT_HANDLING.md) |
| Define a feature or change its behavior | [Feature template](features/TEMPLATE.md) | [Change workflow](workflows/CHANGE.md) |
| Handle external input or sensitive data | [Trust boundaries](security/BOUNDARIES.md) | [Errors](patterns/ERROR_HANDLING.md) |
| Verify a fix or investigate a regression | [Testing](testing/CONVENTIONS.md) | [Known issues](KNOWN_ISSUES.md) |
| Resolve ambiguous language | [Glossary](GLOSSARY.md) | [Project overview](../README.md) |

## Feature directory

Copy the [feature template](features/TEMPLATE.md) to `features/<feature-name>.md` and link it here. Split large features into a folder with an overview, behavior and invariants when those topics need separate pages.

## Decision directory

Copy the [decision template](decisions/TEMPLATE.md) to `decisions/NNNN-short-title.md`. List each record here with its status and link to any replacement.

## Reading conventions

Double braces mark information to fill in. Replace them with verified details or remove irrelevant rows. An observation describes current code. A rule records an approved constraint. A proposal stays open until a decision is recorded.
