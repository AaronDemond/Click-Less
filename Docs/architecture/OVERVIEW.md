# Application architecture

Click Less is a Windows desktop application written in Python with PySide6. It keeps a user-maintained shortcut library in SQLite, observes keyboard input and the foreground application, presents practice prompts, and provides local keyword and semantic search. The installed command, Python module, and packaged executable converge on [main](../../clickless/__main__.py). [Project metadata](../../pyproject.toml), [dependencies](../../requirements.txt), and [build.ps1](../../build.ps1) define packaging.

This page describes current responsibilities, not a newly approved architecture. Insights, recommendations, mouse/clipboard tracking, and catalog-folder synchronization are not implemented features to extend.

## Lifecycle

| Stage | Entry point | Responsibility |
| --- | --- | --- |
| Launch | `main` in [__main__.py](../../clickless/__main__.py) | Parse optional data directory and screenshot arguments; create QApplication and Fusion-based focus style. |
| Single instance | `QLockFile` in `main` | Lock `app.lock` in the selected data directory. A second instance shows an information message and returns. |
| Initialize | `MainWindow.__init__` in [ui.py](../../clickless/ui.py) | Open Store, apply theme, reconcile stored applications, load snapshots, create trainer, observer, bridge, editor, reminder, Finder and tray. |
| Start services | `MainWindow.__init__` | Start keyboard observation and a 250 ms UI timer when monitoring is enabled; start one application discovery scan when enabled. Settings reload and the editor Refresh command scan again. There is no discovery timer. Automatic practice starts stopped. |
| Warm search | `main` → `worker.submit(load_model)` | Queue offline model loading after the event loop starts. Keyword lookup does not depend on model availability. |
| Hide/minimize | Tray actions and standard window controls | Keep the process and observation alive. Closing the main window exits rather than merely hiding it. |
| Close | `MainWindow.closeEvent` | Cancel an in-progress catalog group drag, cancel the main window search, disconnect its theme callback, close Finder, reject editor, mark closing, stop the tick timer and observer, close reminder, hide tray, close Store. A discovery result that arrives after closing is discarded. |
| Event loop exit | `main` | Release the single-instance lock and return the Qt exit code. |

Initialization exceptions are shown in a critical dialog and re-raised. Screenshot mode disables monitoring and discovery but still constructs the store and UI and queues model warmup; it is not a read-only inspection facility.

Shutdown has limits: discovery is a daemon thread guarded by `_closing`, not explicitly joined. Close cancels each window's search timers and pending future, but the module-level search executor has no explicit shutdown call there. See [async operations](../patterns/ASYNC_OPERATIONS.md) and [documented gaps](../KNOWN_ISSUES.md).

## Responsibility and dependency map

| Module | Owns | Main consumers and boundaries |
| --- | --- | --- |
| [storage.py](../../clickless/storage.py) | Immutable Application/Shortcut values; SQLite schema, migrations, validation, imports, settings and usage aggregates | UI owns the Store connection. Some application reconciliation calls Windows version helpers; canonical reference keys lazily call the Markdown parser. Storage is not completely platform-independent. |
| [ui.py](../../clickless/ui.py) | Main-window orchestration, dialogs, snapshots, command bindings, timers and tray | Coordinates persistence, observer, trainer and shared controls. Most feature controllers live here rather than in separate controller classes. |
| [windows.py](../../clickless/windows.py) | Discovery, foreground/process lookup, keyboard translation, hook, global hotkey, Win32 text-field detection and UI Automation focused-element detection | Observer thread emits callbacks through Bridge. Discovery results are applied on the UI side. |
| [trainer.py](../../clickless/trainer.py) | Scheduling, eligibility, Adaptive Selection draws and prompt matching | Injected clock/randomness support isolated tests. The UI also constructs Train prompts directly. |
| [selection.py](../../clickless/selection.py) | Mixed accuracy, cooldown, Skip filtering and the three Adaptive Selection modes | Trainer supplies candidates, settings, trial stats and cooldown history. Store owns the persisted trials and cooldown IDs. |
| [needs_practice.py](../../clickless/needs_practice.py) | Needs Practice settings, classification, score text and sort keys | MainWindow supplies shortcut rows and Store trial counts. Trainer and Adaptive Selection do not read tab membership. |
| [interception.py](../../clickless/interception.py) | One lock-protected answer reservation shared by Train and automatic practice | The UI sets the prompt and the observer checks input. Only automatic practice retains a grace period. |
| [usage.py](../../clickless/usage.py) | Matching ordinary input against saved chords/sequences and classifying text-field typing | No database writes; returns matching shortcut IDs. Field-typing exclusion happens in `observe_usage` before matching. |
| [finder.py](../../clickless/finder.py), [search.py](../../clickless/search.py) | Search-window lifecycle, result presentation, ranking and offline encoder | Two windows have separate query state but share one executor/model cache. |
| [markdown_import.py](../../clickless/markdown_import.py), [backup.py](../../clickless/backup.py) | External-text parsing and backup serialization/validation, including v2 daily usage rows | Produce values for Store; dialogs and file selection remain in UI. |
| [widgets.py](../../clickless/widgets.py), [theme.py](../../clickless/theme.py) | Reusable controls, delegate, icons, styles and live palettes | UI and auxiliary windows reuse these; custom painters resolve theme roles. |
| [usage_dialog.py](../../clickless/usage_dialog.py), [backup_dialog.py](../../clickless/backup_dialog.py) | Focused presentation of usage history and backup app selection | Usage dialog reads parent Store; backup dialog returns selected IDs. |

## Extension points

For a new shortcut field, inspect `Shortcut`, Store migration/read/write paths, editor and row controls, backup validation/serialization, and both practice and lookup eligibility. A field is not complete merely because the editor saves it.

For a new command, follow the [keyboard inventory](../ui/KEYBOARD_SHORTCUTS.md) and account for editor, global hook, and focused-control scopes. For a new row control, use `ShortcutDelegate` and its rebinding lifecycle. For a new external format, keep parsing separate from UI confirmation and transactional persistence.

Follow [data flow](DATA_FLOW.md), [state management](STATE_MANAGEMENT.md), and the [change workflow](../workflows/CHANGE.md) before crossing these boundaries.
