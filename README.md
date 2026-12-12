# Click Less — quick start

Click Less is a Windows app for learning keyboard shortcuts through reminders and training sessions. For full details, see [README.md](README.md).

## Set up and run

Requires 64-bit Windows 10 or 11, Python 3.10 or newer with `pip` and `venv`, and internet access to install packages. In PowerShell, open the cloned repository folder and run:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m shortcutmaster
```

If `py` is unavailable, use `python -m venv .venv`. For later runs, use the last command only.

## Import shortcuts

Click **Import** next to **Add Shortcut**, open a UTF-8 Markdown file, and choose one destination application. Review the preview and click **Import** to save the ready rows. Cancel leaves your shortcuts unchanged.

| Shortcut | Action | Category |
| --- | --- | --- |
| Ctrl+Shift+T | Restore closed tab | Navigation |
| x | Close tab | Navigation |
| X | Restore tab | Navigation |
| g$ | Switch to last tab | Tab Management |
| F5 | Refresh | Navigation |

Every Markdown table with these three headers counts. Header order and capitalization do not matter. Extra columns, unrelated tables, prose and fenced code blocks are ignored.

- **Key combination** uses a plus between keys, such as `Ctrl+C` or `Alt + Tab`.
- **Typed sequence** uses consecutive characters, such as `g$` or `tY`, up to 32 characters.
- **Individual key** uses a single character or named key such as `Enter`, `Space`, `Shift`, `Right Arrow` or `Num Pad -`. Case matters. Tap and release a modifier by itself to record or practice it. Use `\|` for a literal pipe inside a table.

The preview explains invalid rows. The first valid occurrence wins and existing shortcuts keep their usage counts and settings. New categories belong to the destination app. Imported shortcuts start enabled and unmuted, with 75% frequency and zero uses.

## Build the executable

After setup, run:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

Double-click the resulting `ShortcutMaster.exe`. Close the app before rebuilding. The executable, `.venv`, and temporary build files are not included in Git.

## Use the app

Press **Ctrl+Alt+Shift+S** in any application while ShortcutMaster is running to open **Shortcut finder**. Type any part of an action to narrow the list, use **↑** and **↓** to browse, and press **Esc** to return. The search ignores capitalization and includes all saved shortcuts for the active application and System Wide, regardless of practice settings.

- Select an application, then click **Add Shortcut**. Record a key combination or enter a typed sequence, describe its action, select a category, and save. Use **+** to add a category. Existing shortcuts save edits automatically.
- Enable shortcuts with their row checkboxes. Use **Settings** to choose reminder frequency, apps, response time, and whether the shortcut is shown. Revealing an answer forfeits the point.
- Choose **Train** for a timed session. Pick an application and categories, and optionally enable **Hard mode** to hide the shortcut. **Training executes real actions in the active app**, such as closing a tab. Automatic practice blocks the prompted shortcut. Training scores do not change the table's usage counts.
- Keep the app running for reminders. Minimize it or use the tray menu; closing the window exits.

Settings and usage counts are stored locally in `%LOCALAPPDATA%\ShortcutMaster\shortcuts.sqlite3`. Some protected or elevated apps cannot be monitored, and some launchers require selecting the actual running executable. See the full README for details.
