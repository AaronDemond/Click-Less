# Click Less

A Python / PySide6 Windows desktop app for learning keyboard shortcuts. The interface follows the supplied reference: dark three-column layout, application sidebar, grouped shortcut table, orange accents, keycaps, and a right-side editor.

## Requirements

- Windows 10 or 11 (64-bit).
- Python 3.10 or newer, with `pip` and `venv`. Install Python from [python.org](https://www.python.org/downloads/windows/); the Python launcher (`py`) is used below.
- Internet access to install Python packages.

The Git repository contains source code. It does **not** include the virtual environment or the compiled `ShortcutMaster.exe`.

## Set up and run from source

Open PowerShell in the cloned repository folder (the folder containing `requirements.txt` and `build.ps1`), then run:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m shortcutmaster
```

If `py` is unavailable, use `python -m venv .venv` with a Python 3.10+ installation. You do not need to activate the virtual environment. For later runs, only the final command is needed.

## Build and run the Windows executable

After setting up the virtual environment above, install the build tool and run the included script from the repository folder:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

The script creates `ShortcutMaster.exe` in the repository folder and uses `build/` for temporary files. Double-click the executable to run it; Python does not need to be installed on the machine running the built executable. Close a running copy before rebuilding, otherwise Windows may prevent replacement. The executable, virtual environment, and build files are ignored by Git.

## Setup your shortcuts

1. Select an application on the left. The list is discovered from Windows App Paths, installed-program entries, and Start Menu shortcuts. Search to narrow it; use **Browse for application** for an unlisted or portable `.exe`. Right-click the list to refresh discovery.
2. Click **Add Shortcut**, click **Press Shortcut**, and press the keys together. Enter an action, choose a category, frequency, and optional mute, then **Save**. Click **+** next to Category to add a category for the selected application. You can also type a category into the field and save the shortcut. New shortcuts are enabled automatically.
3. Click a pencil or a row to edit it on the right. Changes to an existing shortcut save automatically; **Save** and **Cancel** are shown when adding a new shortcut. The trash icon deletes the shortcut immediately.
4. The checkbox beside each row enables practice. Five System Wide examples are provided, initially disabled, with real usage counters starting at zero.
5. Select **System Wide** to see the complete library grouped by application, as in the reference. Selecting a specific application narrows the table and sets the destination for new shortcuts. Sidebar numbers are saved shortcut counts.


## Practice

- Keep ShortcutMaster running; minimizing it continues practice. Its tray menu can hide the window, pause/resume reminders, or quit. The title-bar close button fully exits and removes the listener.
- Windows foreground-process detection chooses shortcuts for the application currently in use, plus enabled System Wide shortcuts.
- Use **Settings** to choose the chance per interval (0 to 1), interval in minutes, applications, response time, and whether the shortcut is shown, hidden, or available through Reveal. A revealed prompt cannot award a point. Shortcut frequency weights the choice among eligible shortcuts; 0% excludes a shortcut.
- At each interval a single probability check is made. If the foreground application is selected and active, an eligible shortcut can be presented. System Wide shortcuts apply within selected applications. If no matching shortcut is eligible, no prompt appears.
- Correctly completing an automatic suggestion within the selected time adds one use; training successes do not change the usage counts.
- Prompts pause while you use ShortcutMaster or after 60 seconds of keyboard/mouse inactivity. The tray also provides an explicit pause control.
- 
## Train

If you prefer a more intense training session, click **Train** and choose **Random app** or **Choose app**. Only applications with enabled, unmuted shortcuts are offered. Select one or more shortcut categories using the checkboxes, or select all. For Random app, the app is selected from those with shortcuts in the chosen category. Switch to the selected application to begin immediately. Choose the time allowed for each shortcut (1 to 3,600 seconds), and optionally turn on **Hard mode** to hide the shortcut keys. Each success adds to your session score and brings up another prompt; when the chosen time expires, your score is displayed. The timer continues if you switch away. Click **Stop Training** or dismiss the prompt to end early and see your score. Frequency controls automatic reminders and does not restrict training. System Wide training begins when any other application is focused.

## Local data and Windows support

Settings and counts live in `%LOCALAPPDATA%\ShortcutMaster\shortcuts.sqlite3`. No account or network service is used. The keyboard observer keeps transient key-down state to detect combinations; it does not record typed text or save a keystroke log. Synthetic/injected keys are ignored.

Monitoring targets Windows 10/11 desktop programs. Some launchers and packaged apps run a different executable from their shortcut target; choose the actual running program's executable with **Browse for application** in that case. Windows security boundaries can prevent monitoring elevated/protected applications. Secure attention sequences such as Ctrl+Alt+Delete cannot be recorded. Key matching uses Windows virtual keys; keyboard layout changes may require re-recording punctuation shortcuts. Typed sequences support printable characters, including punctuation and spaces, such as `yT` and `g$`. Matching uses the foreground application’s keyboard layout and respects capitalization. Select **Typed sequence** in the editor and enter one or more characters. Multi-step combinations such as Ctrl+K, Ctrl+C are not supported.

