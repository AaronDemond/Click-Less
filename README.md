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

## Build the executable

After setup, run:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

Double-click the resulting `ShortcutMaster.exe`. Close the app before rebuilding. The executable, `.venv`, and temporary build files are not included in Git.

## Use the app

- Select an application, then click **Add Shortcut**. Record a key combination or enter a typed sequence, describe its action, select a category, and save. Use **+** to add a category. Existing shortcuts save edits automatically.
- Enable shortcuts with their row checkboxes. Use **Settings** to choose reminder frequency, apps, response time, and whether the shortcut is shown. Revealing an answer forfeits the point.
- Choose **Train** for a timed session. Pick an application and categories; optionally enable **Hard mode** to hide the shortcut. Training scores do not change the table's usage counts.
- Keep the app running for reminders. Minimize it or use the tray menu; closing the window exits.

Settings and usage counts are stored locally in `%LOCALAPPDATA%\ShortcutMaster\shortcuts.sqlite3`. Some protected or elevated apps cannot be monitored, and some launchers require selecting the actual running executable. See the full README for details.
