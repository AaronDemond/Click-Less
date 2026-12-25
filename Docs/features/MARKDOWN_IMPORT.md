# Markdown import and undo

Import adds rows from user-selected Markdown tables. The destination application is taken from the import file, not from a picker in the dialog. Name the application with this exact layout immediately above each table:

```markdown
# appname

| Shortcut | Action | Category |
| --- | --- | --- |
| Ctrl+C | Copy | Editing |
```

That is a level-1 heading (`# appname`), then one blank line, then a recognized Shortcut/Action/Category table. Apps must be specified that way in the input file or the table is skipped. A heading with no blank line, two or more blank lines, a different heading level, or extra table columns is not a proper import table.

Each table imports into one application only. Rows are not copied into every app in the catalog. A heading that matches an existing application name (case-insensitive) uses that app. A proper heading that does not match creates an application record named by the heading. Undo removes the remaining rows belonging to a recorded import, including their later edits. Backup detection shares the Import entry point but follows the separate [backup restore](BACKUP_RESTORE.md) path, which restores catalog metadata from the hidden comment and, for v2 files, stored daily usage dates. Ordinary Markdown table import still starts accepted practice rows at zero uses.

## Implementation map

| Responsibility | Source and symbols |
| --- | --- |
| File selection and preview dialog | [ui.py](../../clickless/ui.py): `import_markdown` |
| Table parsing, heading binding and destination | [markdown_import.py](../../clickless/markdown_import.py): `read_rows`, `resolve_destination`, `app_from_heading`, `parse_keys`, `preview` |
| Commit and history | [storage.py](../../clickless/storage.py): `upsert_apps`, `import_shortcuts`, `_import_batch`, `import_history`, `imported_ids` |
| Undo confirmation and cleanup | `MainWindow.undo_import`, `Store.undo_import` |

## Destination

`read_rows` yields a heading with each accepted data row. `resolve_destination` maps that heading:

| Given | Then |
| --- | --- |
| `# appname`, one blank line, then a recognized table | Import that table into the application named `appname`. |
| Heading text matches an existing application name | Use that existing app (case-insensitive). |
| Proper heading, no matching application | Create an application named by the heading, then import into it. The new record has no executable until the user links one, usually by browsing to the correct file in [Fix linked app](APPLICATIONS.md#fix-linked-app). |
| No heading, `##` or deeper heading, extra blank lines, heading jammed against the table, or extra columns | Skip the table. |

There is no destination application list in the preview dialog. The preview Application column reports the resolved name. New heading-created apps are written with `upsert_apps` only after the user confirms Import, and only for destinations that have ready rows.

## Parsing and preview

The file is read as UTF-8 with optional BOM. A table is recognized only when it sits under a proper H1 heading and has exactly one each of Shortcut, Action and Category headers, regardless of header order or case. Extra columns prevent the table from binding. Surrounding prose is ignored. The parser extracts text and inline-code content; it does not render HTML or follow links.

Named keys and aliases map to virtual keys. A single printable character is case-sensitive character input. Multiple adjacent printable characters become a sequence. Combinations require distinct modifiers separated by plus signs and a final recognized key. Unsupported expressions, missing fields, reserved categories and long sequences can become Reference entries rather than being discarded as ordinary validation failures.

Preview compares each accepted practice candidate with existing practice rows in that table's destination app and with earlier accepted practice rows for the same app. Reference candidates skip that duplicate check and do not reserve keys or actions. An identical Reference expression or action can therefore be imported even when the destination already has that Reference row or a practice row with the same recognizable keys. Skipped practice duplicates do not reserve additional keys/actions. Category names are matched case-insensitively against known names.

## Commit, history and undo

| Given | When | Then |
| --- | --- | --- |
| Preview has accepted rows | Confirm Import | Missing heading apps are upserted, then Store rechecks conflicts in a transaction and records only newly inserted IDs. |
| Rows resolve to more than one application | Commit | One transaction; one undo batch per application. |
| Conflicts arise after preview | Commit | Conflicting rows are skipped; accepted rows still form the batch. |
| All rows conflict | Commit | No new batch is created. |
| Non-duplicate database/validation failure | Commit | Transaction rolls back; UI reports no shortcuts imported. |
| User cancels file/preview dialog | Cancel | No batch is written and heading-created apps are not upserted. |
| Imported rows were edited or used | Undo their batch | Remaining member IDs are deleted with their current contents and usage. |
| Imported rows already deleted | Undo | Only remaining members count toward removed rows. |
| Created category is still in use | Undo | Keep it; if appropriate, transfer cleanup responsibility to another import. |

Ordinary accepted practice rows begin enabled, unmuted, priority 5 and zero uses. Reference classification overrides practice eligibility. Imported Reference rows also start at zero uses and do not record Times Used afterward. History includes filename, timestamp, app and new categories; it survives restart. A heading-created application starts with no categories; only accepted rows add names for that app, and a skipped duplicate does not create its category. Ordinary Markdown import skips practice duplicates instead of overwriting them; Reference rows are not treated as those duplicates. Undo removes imported shortcuts and unused created categories; it does not remove application records created from headings.

## Invariants and evidence

Store revalidation is authoritative; never treat the preview as permission to bypass `_write_shortcut`. Undo membership is based on IDs, not current text or keys. One Markdown table never imports into more than one application.

[MarkdownImportSectionTests](../../tests/test_markdown_import_sections.py) asserts H1 heading binding, skipped H2 and unheaded tables, blank-line rules and extra-column rejection. [ImportTests](../../tests/test_import.py) asserts table detection, key aliases, commit-time conflicts and atomic save behavior. Current preview and `_write_shortcut` exempt Reference rows from practice duplicate checks. Several ImportTests still drive a destination checklist that `import_markdown` no longer shows, and some still use `##` fixtures; heading-only routing for the current dialog is not established by those tests. [AppCategoryStoreTests.test_first_import_batch_adds_only_categories_from_accepted_shortcuts](../../tests/test_app_categories.py) asserts a new app receives only accepted import categories. [BulkTests.test_undo_after_restart](../../tests/test_bulk.py) checks persistence of undo. [UiTests.test_import_and_undo_preserve_other_groups](../../tests/test_ui.py) covers unaffected table groups.

A repeatable isolated check is to import a file with `# Chrome`, a blank line and a table, plus a second table with no heading; confirm Chrome rows land only in Chrome and the unheaded table is skipped. Follow [testing conventions](../testing/CONVENTIONS.md); no execution is implied by these descriptions.
