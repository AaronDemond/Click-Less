# Project glossary

Use consistent terms for concepts that affect behavior or persisted data. Keep implementation procedures in the linked engineering pages.

| Term | Meaning in this app | Important distinction | Source |
| --- | --- | --- | --- |
| Click Less / Learning Shortcuts | This Windows desktop shortcut application | Project/skill names refer to the same checkout | [README](../README.md) |
| Catalog / shortcut library | User-saved app/category/shortcut records | User-maintained library records | [Catalog](features/CATALOG.md) |
| Application | A stored identity with executable and possible aliases | Name alone does not determine runtime scope | [Applications](features/APPLICATIONS.md) |
| Fix linked app | Catalog recovery action that can rename an app and bind it to a program file | Registration is fixed by the linked executable, not by the display name | [Applications](features/APPLICATIONS.md#fix-linked-app) |
| App order | Saved application IDs in sidebar and grouped catalog order | Dragging a sidebar row or group header persists this order. Column sorting and selecting a stack leave it unchanged. | [Catalog table order](features/CATALOG.md#table-order) |
| Category | Per-application name on shortcut rows and in the `categories` table | The same spelling in another application is a different category. A new application starts with none. Reference is reserved and is not offered for practice. | [Catalog](features/CATALOG.md) |
| System Wide | Special application ID `system` | Global usage/Finder scope; practice scope still has mode-specific filtering | [Automatic practice](features/AUTOMATIC_PRACTICE.md), [Train](features/TRAIN.md) |
| Enabled | Eligible for practice subject to other filters | Disabled rows can still accumulate ordinary usage | [Usage](features/USAGE_TRACKING.md) |
| Muted | Retained Shortcut field/legacy state used by eligibility | Not a current separate mute control; startup normalizes old muted rows | [Store](../clickless/storage.py), [controls tests](../tests/test_controls.py) |
| Favorite | Saved flag used by session filters | Does not enable practice automatically | [Catalog](features/CATALOG.md) |
| Priority | Integer 1–10 used as `P` in Adaptive Selection | Not historical frequency or search relevance | [Adaptive selection](features/ADAPTIVE_SELECTION.md) |
| Adaptive Selection | Mode that chooses the next eligible Passive or Train shortcut | Does not change eligibility, timing, Score V1 display or Times Used | [Adaptive selection](features/ADAPTIVE_SELECTION.md) |
| Mixed accuracy | Smoothed `A` from hidden Passive trials and Train hard-mode trials | Selection input only. Score V1 still shows Passive and Train percentages separately | [Adaptive selection](features/ADAPTIVE_SELECTION.md) |
| Needs Practice | Catalog tab of shortcuts below the saved recall target | Uses raw combined Passive and Train success, not Adaptive Selection’s smoothed accuracy. Does not change prompting | [Needs Practice](features/NEEDS_PRACTICE.md) |
| Success Rate | Catalog column with the selected-window percentage and fraction | Visible while any expanded section uses Needs Practice. Distinct from Score V1 dialog percentages | [Needs Practice](features/NEEDS_PRACTICE.md) |
| Selection cooldown | Shared Passive/Train history of recently shown shortcut IDs | Distinct from automatic-practice interception grace | [Adaptive selection](features/ADAPTIVE_SELECTION.md) |
| Reference | Lookup-only expression or unoverridden long sequence | May be duplicated; excluded from practice, Times Used recording and practice duplicate checks; still visible to lookup | [Catalog](features/CATALOG.md) |
| Practice duplicate | Two practice rows in one app that share canonical keys or exact action text | Reference rows are not practice duplicates | [Applications](features/APPLICATIONS.md#merge-and-duplicate-cleanup) |
| Improper format | Legacy reserved reference category | Compatibility input normalized toward Reference | [Import](features/MARKDOWN_IMPORT.md) |
| Typed sequence | Ordered, case-sensitive characters encoded after `-1` | Distinct from simultaneous virtual-key combinations | [Markdown parser](../clickless/markdown_import.py) |
| Sequence override | Saved opt-in to practice a long sequence literally | Does not make every arbitrary reference encoding a valid practice chord | [Reference tests](../tests/test_reference_shortcuts.py) |
| Automatic practice (Passive training) | Scheduled prompts with input interception | Begins stopped; separate from observation | [Automatic practice](features/AUTOMATIC_PRACTICE.md) |
| Train | Focused scored session | Consumes the current answer without grace. Score is transient. | [Train](features/TRAIN.md) |
| Times Used | Stored count of matched ordinary input | Not recorded for Reference rows or detected text-field typing; not practice success, Train score or proof target action succeeded | [Usage](features/USAGE_TRACKING.md) |
| Import batch | Persisted membership of added shortcut IDs for one app | Undo removes surviving IDs, including edited versions | [Import/undo](features/MARKDOWN_IMPORT.md) |
| Backup | Versioned Markdown catalog export with a hidden restore comment | Current exports write `# AppName` tables and a v2 comment with shortcut metadata, lifetime uses and stored daily dates; omits settings and original import history. A v1 comment restores totals without daily dates when the file still passes current checks. Visible `##` headings are rejected | [Backup](features/BACKUP_RESTORE.md) |
| Finder | Global lookup popup scoped at presentation | Main table shares search infrastructure but not its scope or ranked presentation | [Finder](features/FINDER.md) |
| Interception grace | Three seconds of repeat suppression after automatic practice success or timeout | Independent of scheduling cooldown. Ends early on replacement or clear. | [Automatic practice](features/AUTOMATIC_PRACTICE.md) |

These are observed distinctions, not new historical naming decisions. Record a future approved change affecting persisted names with the [decision template](decisions/TEMPLATE.md).
