# Engineering index

Choose the row closest to your task. Follow related links only as needed. For a first visit, start with the [architecture overview](architecture/OVERVIEW.md).

| Task                                                    | Start here                                                                             | Also check                                             |
| ------------------------------------------------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| Locate an entry point or cross a module boundary        | [Architecture](architecture/OVERVIEW.md)                                               | [Decisions](decisions/TEMPLATE.md)                     |
| Trace a user action or event                            | [Data flow](architecture/DATA_FLOW.md)                                                 | [Event handling](patterns/EVENT_HANDLING.md)           |
| Change shared or window-specific state                  | [State management](architecture/STATE_MANAGEMENT.md)                                   | [Data access](patterns/DATA_ACCESS.md)                 |
| Find how shortcut and metadata user data is stored and accessed | [Data access](patterns/DATA_ACCESS.md) | [Shortcut and metadata storage](patterns/DATA_ACCESS.md#shortcut-and-metadata-storage), [State management](architecture/STATE_MANAGEMENT.md) |
| Run background work                                     | [Async operations](patterns/ASYNC_OPERATIONS.md)                                       | [Errors](patterns/ERROR_HANDLING.md)                   |
| Find an existing control                                | [Component catalog](ui/COMPONENT_CATALOG.md)                                           | [Design system](ui/DESIGN_SYSTEM.md)                   |
| Choose hover, focus and icon feedback or look up a preset color | [Interaction guide](ui/DESIGN_SYSTEM.md#interaction-guide) and [preset colors](ui/DESIGN_SYSTEM.md#preset-colors) | [UI review gaps](KNOWN_ISSUES.md#theme-and-control-feedback) |
| Create or extend a component                            | [Component conventions](patterns/COMPONENTS.md)                                        | [Accessibility](ui/ACCESSIBILITY.md)                   |
| Change dialog focus or Tab order                        | [Dialog Tab order](ui/ACCESSIBILITY.md#dialog-tab-order)                               | [Focus styling](ui/DESIGN_SYSTEM.md#dialog-focus-styling) |
| Add a command or key binding                            | [Keyboard shortcuts](ui/KEYBOARD_SHORTCUTS.md)                                         | [Event handling](patterns/EVENT_HANDLING.md)           |
| Define a feature or change its behavior                 | [Feature template](features/TEMPLATE.md)                                               | [Change workflow](workflows/CHANGE.md)                 |
| Handle external input or sensitive data                 | [Trust boundaries](security/BOUNDARIES.md)                                             | [Errors](patterns/ERROR_HANDLING.md)                   |
| Verify a fix or investigate a regression                | [Testing](testing/CONVENTIONS.md)                                                      | [Known issues](KNOWN_ISSUES.md)                        |
| Resolve ambiguous language                              | [Glossary](GLOSSARY.md)                                                                | [Project overview](../README.md)                       |
| Build or hand off an app change                         | [Change and build workflow](workflows/CHANGE.md)                                       | [Project skill](../skills/learning-shortcuts/SKILL.md) |
| Understand a disagreement or missing coverage           | [Gaps and verification limits](KNOWN_ISSUES.md)                                        | [Testing](testing/CONVENTIONS.md)                      |
| Follow the README color guide                           | [Color scheme guide](ColorSchemes.md)                                                  | [Design system](ui/DESIGN_SYSTEM.md)                   |

## Feature directory

| Capability / task | Owning page | Related boundary |
| --- | --- | --- |
| Edit, enable, favorite, prioritize, classify or categorize shortcuts | [Catalog](features/CATALOG.md) | [Store access](patterns/DATA_ACCESS.md), [row controls](patterns/COMPONENTS.md) |
| Select multiple apps, reorder the sidebar or sort shortcut columns | [Catalog navigation](features/CATALOG.md#navigation-and-selection) and [order](features/CATALOG.md#table-order) | [State](architecture/STATE_MANAGEMENT.md), [accessibility](ui/ACCESSIBILITY.md) |
| See which shortcuts are below the recall target | [Needs Practice](features/NEEDS_PRACTICE.md) | [Catalog](features/CATALOG.md), [Score V1](spec/Score%20V1.md), [Adaptive selection](features/ADAPTIVE_SELECTION.md) |
| Discover apps or reconcile executable versions/aliases | [Applications](features/APPLICATIONS.md) | [Background work](patterns/ASYNC_OPERATIONS.md) |
| Fix a catalog app whose name or program file is wrong | [Applications: fix linked app](features/APPLICATIONS.md#fix-linked-app) | [Usage tracking](features/USAGE_TRACKING.md), [Store access](patterns/DATA_ACCESS.md) |
| Find shortcut storage, duplicate rules, or merge/cleanup behavior | [Applications: merge and cleanup](features/APPLICATIONS.md#merge-and-duplicate-cleanup) | [Catalog uniqueness](features/CATALOG.md#keys-identity-and-invariants), [shortcut storage](patterns/DATA_ACCESS.md#shortcut-and-metadata-storage) |
| Import Markdown by `#` heading, skip conflicts or undo a batch | [Markdown import and undo](features/MARKDOWN_IMPORT.md) | [Data flow](architecture/DATA_FLOW.md) |
| Export or restore selected apps, including shortcut metadata and daily usage | [Backup and restore](features/BACKUP_RESTORE.md) | [Trust boundaries](security/BOUNDARIES.md), [usage tracking](features/USAGE_TRACKING.md) |
| Schedule prompts while working | [Automatic practice](features/AUTOMATIC_PRACTICE.md) | [Input routing](patterns/EVENT_HANDLING.md) |
| Choose the next Passive or Train shortcut | [Adaptive selection](features/ADAPTIVE_SELECTION.md) | [Automatic practice](features/AUTOMATIC_PRACTICE.md), [Train](features/TRAIN.md), [Score V1](spec/Score%20V1.md) |
| Run focused scored practice | [Train](features/TRAIN.md) | [Shared state](architecture/STATE_MANAGEMENT.md) |
| Count real usage or inspect daily history | [Usage tracking](features/USAGE_TRACKING.md) | [Data access](patterns/DATA_ACCESS.md), [backup restore](features/BACKUP_RESTORE.md), [text-field rule](decisions/0006-ignore-text-field-typing-in-times-used.md) |
| Look up actions or filter the main table | [Finder and search](features/FINDER.md) | [Cancellation](patterns/ASYNC_OPERATIONS.md) |
| Preview Large mode, save or customize appearance | [Themes](features/THEMES.md) | [Design system](ui/DESIGN_SYSTEM.md), [accessibility](ui/ACCESSIBILITY.md) |

For a new capability, copy the [feature template](features/TEMPLATE.md) to its owning page and link it here. Split large features into a folder only when behavior and invariants need separate pages. Keep shared mechanisms in the existing architecture/pattern pages instead of duplicating them.

## Decision directory

Copy the [decision template](decisions/TEMPLATE.md) to `decisions/NNNN-short-title.md`. List each record here with its status and link to any replacement.

- [0001 · Combine usage under the newer shortcut](decisions/0001-version-shortcut-usage-merge.md) — Accepted; additive history and import-undo ownership. Recipient selection was later revised by 0002 and 0004.
- [0002 · Keep one practice shortcut after merge or cleanup](decisions/0002-practice-duplicate-merge-cleanup.md) — Accepted; practice uniqueness, Reference exemption, related-app merges and newest-row cleanup. Recipient order was later revised by 0004.
- [0003 · Include daily usage dates in backups](decisions/0003-backup-daily-usage-history.md) — Accepted; v2 payload stores dated counts, v1 imports remain totals-only. Heading compatibility was later revised by 0005.
- [0004 · Prefer action matches before key-only matches](decisions/0004-merge-recipient-action-before-keys.md) — Accepted; merge recipients prefer keys and action, then action, then keys.
- [0005 · Use H1 backup headings and reject H2 backups](decisions/0005-h1-backup-headings.md) — Accepted; current exports write `# AppName`, and recognized backups with `##` headings are rejected.
- [0006 · Ignore text-field typing in Times Used](decisions/0006-ignore-text-field-typing-in-times-used.md) — Accepted; detected field typing is omitted, combinations still count, Win32 and UI Automation both run, and unsure detection keeps ordinary matching.

## Gaps
All potential bugs or bugs that may have been introduced with new changes should have an entry in this file: [[KNOWN_ISSUES]]
## Reading conventions

Double braces mark information to fill in. Replace them with verified details or remove irrelevant rows. An observation describes current code. A rule records an approved constraint. A proposal stays open until a decision is recorded.

Feature and engineering pages describe source-supported behavior and name existing test assertions. Neither a source link nor a test name means the app, test or build was executed. Repeatable checks are recipes until explicitly performed. Templates retain placeholders intentionally. Follow the [testing approval rules](testing/CONVENTIONS.md) before creating or running tests.
