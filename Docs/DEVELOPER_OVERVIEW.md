# ShortcutMaster developer overview

Last updated: December 27, 2026

## What it is

ShortcutMaster is the project folder for **Click Less**, an offline Windows desktop app that teaches keyboard shortcuts. The Python package, the command and the executable are all named `clickless`.

It does four jobs:

- **Catalog:** stores shortcuts per application in a local SQLite database, with Markdown import and backup.
- **Practice:** prompts for a shortcut while you work (Passive training) or in a timed session (Train now).
- **Lookup:** finds a shortcut in the active app by keyword or by meaning, using a bundled language model.
- **Tracking:** counts real shortcut use and scores practice recall.

It is written in Python 3.10+ with PySide6 (Qt). The package is about 9,800 lines, and `ui.py` holds 4,422 of them.

## Run and test it

Run the app from source; `AGENTS.md` tells coding agents never to build the executable. From the project folder in PowerShell, set up once:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Then start it against a throwaway data folder:

```powershell
.\.venv\Scripts\python.exe -m clickless --data-dir .preview-data
```

Without `--data-dir`, the source version opens your real library at `%LOCALAPPDATA%\Clickless\shortcuts.sqlite3`, the same file `Clickless.exe` uses. Only one copy can run per data folder, because startup locks `app.lock` there.

Call `python.exe` by its path, as above. `Docs/KNOWN_ISSUES.md` records that the activation script in this `.venv` points to the wrong folder.

### Tests

Tests use Python's built-in `unittest` and live in `tests/`. Run one file at a time:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_usage_graph.py
```

UI tests commonly start `MainWindow` with `monitor=False` and `discover=False`, so they install no keyboard hook and scan no apps. No lint, format or CI setup was found.

### Packaging

`build.ps1` checks the hashes of the search model files, then uses PyInstaller to replace `Clickless.exe` in the project folder. PyInstaller is not in `requirements.txt`, so install it separately.

## How the code is organized

`MainWindow` in `ui.py` coordinates everything. Background threads never touch widgets or the database: the observer and discovery send Qt signals through `Bridge`, and the search worker returns row numbers that a timer collects.

```mermaid
flowchart TD
    subgraph bg["Background threads"]
        O["Keyboard observer<br/>windows.py, interception.py, usage.py"]
        D["App discovery<br/>windows.py"]
        S["Search worker<br/>search.py"]
    end
    M["MainWindow (ui.py), on the Qt UI thread<br/>Owns timers, prompts, dialogs and the only database connection"]
    P["Practice logic<br/>trainer.py: when to prompt<br/>selection.py: what to prompt"]
    ST["Store (storage.py)<br/>Schema, validation, imports, usage counts, settings"]
    W["Other windows and controls<br/>finder.py, dialogs, widgets.py, theme.py"]
    DB[("shortcuts.sqlite3")]
    O <-->|"keys up, prompt down"| M
    D -->|"apps found"| M
    S <-->|"query, ranking"| M
    M --> P
    M --> ST
    M --> W
    ST --> DB
```

| Module | What it owns |
| --- | --- |
| `__main__.py` | Command-line options, single-instance lock, app style, startup |
| `ui.py` | Main window, most dialogs, prompts, timers, tray and command wiring |
| `storage.py` | `Application` and `Shortcut` values, SQLite schema, migrations, all reads and writes |
| `windows.py` | Keyboard hook, foreground app lookup, text-field detection, app discovery |
| `trainer.py` | Prompt timing, eligibility and answer matching |
| `selection.py` | Choosing the next shortcut from priority, accuracy and cooldown |
| `interception.py` | Keeping a practice answer from reaching the target app |
| `usage.py` | Matching ordinary typing against saved shortcuts |
| `finder.py`, `search.py` | Shortcut Finder window, keyword and semantic ranking |
| `markdown_import.py`, `backup.py` | Parsing imported tables, writing and validating backups |
| `widgets.py`, `theme.py` | Shared controls, icons, styles and color schemes |
| `*_dialog.py` | Backup, usage, usage reset and score dialogs |

`Docs/INDEX.md` maps each kind of task to the detailed page for it.

## How the main flows work

### A passive practice prompt

1. `MainWindow.tick` runs every 250 ms and passes the foreground app to `Trainer.tick`.
2. When the interval is up, the trainer checks that you are active and have stayed in the app for 5 seconds. It then applies the chance setting.
3. `choose_adaptive_shortcut` drops recently shown shortcuts and draws one from the rest.
4. `arm_prompt` reserves the answer in `PracticeInterception`, then the `Reminder` window appears.
5. The keyboard hook swallows the matching keys, so the target app does not act on them, and sends them to `MainWindow.on_chord`.
6. A correct answer closes the prompt. If the keys were hidden or shown only on request, `Store.record_trial` saves the result for the recall score.

Train now uses the same steps from `training_tick`, without the interval or chance, and records recall only in hard mode. It moves to the next shortcut after each correct answer and ends when one times out.

### Counting real use

1. The hook ignores injected keys, practice answers and editor recording.
2. `observe_usage` skips ordinary typing in a detected text field.
3. `UsageMatcher` compares the keys with shortcuts for the active app and System Wide, then emits matching IDs.
4. `MainWindow.record_usage` calls `Store.increment`, which updates the lifetime and daily counts together.

### Saving a shortcut

1. `MainWindow.save` builds an immutable `Shortcut` from the editor.
2. `Store.save` checks for duplicate keys or actions in that app and writes the row in one transaction.
3. `MainWindow.reload` reads the rows back and calls `observer.configure`, so the hook matches the new keys.

### Searching

Keyword matches show immediately. After a 140 ms pause, the search worker ranks the same actions by meaning and the window updates. If the model cannot load, keyword search still works.

## How to change it

Start from the row closest to your change, then read the matching page in `Docs/`.

| To change | Start in | Also update |
| --- | --- | --- |
| A shortcut field | `Shortcut` and the `Store` setup code in `storage.py` | `_write_shortcut`, the editor and row controls in `ui.py` and `widgets.py`, `backup.py` |
| When prompts appear | `Trainer.tick` in `trainer.py` | Settings in `MainWindow.practice_dialog` |
| Which shortcut is chosen | `selection.py` | `SELECTION_DEFAULTS` and the Settings fields |
| Key handling | `WindowsObserver` in `windows.py` | `interception.py`, `usage.py`, `MainWindow.on_chord` |
| A command inside the app | The hotkey list in `MainWindow.__init__` | Help text and `Docs/ui/KEYBOARD_SHORTCUTS.md` |
| A control in a shortcut row | `ShortcutDelegate` in `widgets.py` | The save method it calls in `ui.py` |
| Colors or styles | `theme.py` | `STYLE_TEMPLATE` and `LARGE_STYLE` in `widgets.py` |
| Backup contents | `format_backup` and `parse_backup` | A new version marker, while still reading older ones |

Three code rules prevent most mistakes:

- **Database:** go through `Store` methods from the UI thread, never direct SQL in UI code.
- **Threads:** send results from a background thread through a `Bridge` signal.
- **Row controls:** rows reuse their widgets, so use `widget.sid` and block signals when setting values.

`AGENTS.md` adds project rules. A change that isn't minor needs at least five tests: two for normal behavior and three for edge cases. The test plan is approved before the tests are written, and only those tests are run. Documentation changes only when asked.

## Known gaps

These come from reading the source. The app and its tests were not run for this overview.

### Behavior to watch

- **Missing apps are deleted with their data.** After each app scan, including the one at launch, `Store.remove_uninstalled_apps` removes any app whose program file is gone. Its shortcuts and usage history go too, so an app on an unplugged drive could lose its data.
- **Failed recall scores are silent.** `record_score_outcome` ignores a failed save. Trial IDs are millisecond timestamps, so two prompts in the same millisecond would collide.
- **Single modifier keys may reach the target app.** Answers such as Ctrl alone are detected on release, and the hook doesn't block the initial key press.

### Tests that no longer match the code

- `test_import.py` imports `row_destinations` and `suggested_app_ids`, which `markdown_import.py` no longer defines, so the file cannot load.
- `test_ui.py` uses `search_type`, a control that `ui.py` has replaced with `search_action`.
- `test_core.py` expects the priority-only weights used before Adaptive Selection.

### Docs that no longer match the code

- The backup docs describe format v2. `backup.py` now writes v4, which adds practice trials and usage resets.
- `Docs/workflows/CHANGE.md` and `Docs/testing/CONVENTIONS.md` point to a `learning-shortcuts` skill that isn't in `skills/`. They also describe a required build, which conflicts with `AGENTS.md`.

`Docs/KNOWN_ISSUES.md` has the longer list, including theme and accessibility items.
