# Trust boundaries

This is an inventory of implemented boundaries, not a security certification. Keep live shortcut data, personal executable paths and keyboard activity out of documentation examples.

## Inputs and assets

| Input / asset | Origin and receiver | Implemented handling | Limit |
| --- | --- | --- | --- |
| Markdown import | User-selected file → [read_rows](../../clickless/markdown_import.py) / `resolve_destination` / Store | Parse tables as data; extract text/code; do not render HTML or follow links; destination comes from a `# appname` heading plus one blank line; unmatched tables are skipped; unmatched headings can create application records; validate/deduplicate through Store | Heading text becomes an app name; unsupported content can become reference text; file-size/resource limits are not established here. |
| Backup payload | Selected file → [parse_backup](../../clickless/backup.py) | Require recognized v1 or v2 structure and typed fields, including v2 daily dates and counts; reject visible `##` application headings and malformed recognized backups without plain-table fallback | Validation is not authentication of the exporter or a guarantee of safe target-app actions. |
| Backup executable paths | JSON → backup._path → app records/icon provider | Reject leading slash/backslash forms and non-.exe suffixes | Not a full absolute-path/existence/trust validator. |
| App discovery | Windows registry App Paths, uninstall records, and file metadata → [windows.py](../../clickless/windows.py) | Filter executable candidates; read version resources without launching programs; shortcut files are not read | Local metadata may be stale; discovery is not executable approval. |
| Foreground/keyboard input | Windows APIs → WindowsObserver | Ignore injected input; translate using foreground layout; match saved patterns; exclude own process from usage; always read caret/focused-window class and the focused UI Automation element to skip detected text-field typing | Privilege and OS hook restrictions apply; matching observes, not confirms target action success. Caret, class and UI Automation checks do not store typed text. |
| SQLite metadata | Local file → [Store](../../clickless/storage.py) | Parameterized SQL; field-specific validation and migrations | Metadata validation varies by setting; local file access is not separately encrypted by the app. |
| Search model/tokenizer | Bundled assets → [Encoder](../../clickless/search.py) | Local ONNX CPU execution and tokenizer load | Runtime loader does not repeat build-script hash checks. |
| Packaged assets | Local build inputs → [build.ps1](../../build.ps1) | Verify expected model/tokenizer hashes before packaging | Hash checking here is a build integrity check, not a signature or remote update system. |

## Data categories and lifetime

| Category | Storage / lifetime | Export and observation |
| --- | --- | --- |
| Shortcut actions, keys, categories, flags, priority, favorite and sequence override | SQLite until deletion | Included in selected backup apps. |
| Application executable/alias paths | SQLite application records | Included in backups; can reveal directory and user names. |
| Usage totals and daily dates | SQLite shortcut/usage tables | v2 backups export totals and stored dates; a v1 comment restores totals only when the file still passes current backup checks, including H1 headings. Dates can reveal when shortcuts were used. |
| Import filenames and membership | SQLite imports/imported_rows | Not copied as original history in backups; restore creates new batches. |
| Theme/practice preferences and reminder geometry | SQLite metadata | Outside backup format. |
| Sequence matching progress | Observer memory | Prefix nodes, not a general keystroke log. |
| Query/action embeddings | Search worker memory | Local model computation; no network search call in this path. |

Current source does not implement Insights mouse/focus/clipboard tracking or predicted recommendations. Reading the active process for keyboard scope is still part of foreground observation. Legacy tracking tables can be touched by migration cleanup; see [wording disagreement](../KNOWN_ISSUES.md).

Both practice modes intercept the requested answer in the target application. An extra modifier, another executable or an expired reservation can let input reach the foreground application. A saved action description cannot validate what the target app will do. See [event handling](../patterns/EVENT_HANDLING.md) and [native input limits](../KNOWN_ISSUES.md#training-shortcut-consumption).

## Network and subprocess boundaries

Semantic search loads bundled files and compares locally. Dependency installation can require network access; that is separate from runtime search. Application discovery reads the local registry and does not start a shortcut-resolution process. No general plugin, remote catalog synchronization or live remote search interface is established by these modules.

## Reviewing a change

Identify inputs, privileges, files and processes touched. Follow actual parser/Store validation rather than relying only on dialog checks. Use synthetic imports and disposable databases to review rejection, rollback and cleanup. Never silently weaken validation to accommodate malformed input.

Error messages may contain exception details/paths, and semantic failures use Python logging. No project-wide redaction/log retention policy is implemented. Keep bug-report evidence sanitized and distinguish implementation observations from policies still requiring a decision.

See [data access](../patterns/DATA_ACCESS.md), [error handling](../patterns/ERROR_HANDLING.md), and [testing conventions](../testing/CONVENTIONS.md).
