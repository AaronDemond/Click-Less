# Click Less

Learn keyboard shortcuts while you work. Click Less is a Windows desktop app that combines occasional practice prompts, focused training sessions, and a searchable shortcut reference.

Build your own library or import shortcuts from Markdown. Organize them by application and category, choose what to practice, and look up an action whenever you need it.

## Get started

### Run the executable

Open `Clickless.exe` on a 64-bit Windows 10 or Windows 11 computer. The packaged app runs without a separate Python installation.

1. Choose **Add Shortcut**, select an application, and save a shortcut and its action. Use **Browse** for an unlisted application, or **System Wide** for shortcuts that work across applications.
2. Add more shortcuts manually or use **Import** to load a Markdown table.
3. Press **Begin**, choose **All eligible shortcuts** or **Favorites only**, select your applications, and press **Start**.

Automatic practice starts stopped each time you open the app. Keep Click Less running to receive prompts. Minimize the window to continue working; closing the window exits the app. The system tray menu also lets you begin or end practice and quit.

### Run from source

You need 64-bit Windows 10 or 11, Python 3.10 or newer, PowerShell, and internet access to install dependencies.

From the project directory, run:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m clickless
```

If the `py` launcher is unavailable, use `python -m venv .venv` for the first command. After setup, only the last command is needed to start the app.

## Manage your shortcut library

Each shortcut belongs to an application and a category. The editor supports three input types:

| Type | What to record | Examples |
| --- | --- | --- |
| Key combination | Keys pressed together | `Ctrl+C`, `Alt+Tab` |
| Typed sequence | Characters typed in order; case-sensitive | `g$`, `tY` |
| Individual key | One character, named key, or modifier | `x`, `F5`, `Right Arrow`, `Shift` |

To record a modifier on its own, press and release it without another key.

Choose **Add Shortcut** or a row’s pencil icon to open the editor. Choose **Save** to keep changes or **Cancel** to discard them. Use the plus button beside **Category** to create a category for the selected application, and the trash icon to delete a shortcut.

Within each application, shortcuts must have both unique keys and unique action descriptions across all categories. Key combinations match regardless of key order. Action descriptions are case-sensitive and ignore leading and trailing whitespace. Different applications can use the same shortcut.

The leftmost checkbox enables or disables a shortcut for practice. Check **Favorite** to include it in favorites-only sessions. Favorites save immediately and stay marked when you restart the app. Marking a favorite leaves the enable checkbox unchanged.

Choose **Priority** directly in the table from **1** (lowest) to **10** (highest). Changes save immediately. Existing, new, and imported shortcuts start at **5**.

Higher priorities appear more often in automatic practice and Train. Priority 10 carries **3.25 times** the weight of priority 5.

For bulk changes, use **Ctrl+click** to select separate rows or **Shift+click** to select a range. Then choose **Check**, **Uncheck**, or **Delete** below the table. Deleting multiple rows asks for confirmation.

## Practice while you work

Press **Begin** and choose **All eligible shortcuts** or **Favorites only** for this session. Leave **All applications** checked, or select individual applications. Press **Start** to begin and **End** to stop. The application picker remembers your last confirmed choice. System Wide shortcuts follow the same favorites filter within the applications you select.

In **Settings**, configure the prompt chance, interval in minutes, response time, and shortcut display mode. When an eligible application is active, Click Less may display a small, always-on-top prompt.

**Times Used** counts each matching shortcut while Click Less is running and you work in the listed application. System Wide shortcuts count across applications. Unchecked shortcuts still count, even with practice stopped. Training and responses to automatic prompts never count. Automatic practice consumes the prompted shortcut so the active application does not perform its action.

## Train in a focused session

Choose **Train** and optionally check **Favorites only** to limit the session to enabled favorites. Select **Random app** or **Choose app**, choose one or more categories, set the response time, and optionally enable **Hard mode** to hide the shortcut keys. Switch to the selected application to begin.

Each correct response earns a point and advances to the next prompt. Use **Skip** or **Escape** to skip without scoring. If Escape is the answer, use **Skip**. Training does not change **Times Used**.

**Click Less blocks the requested shortcut in the target app while the prompt is active.** Other shortcuts can still change or close your work. For example, when asked for **Ctrl+S**, pressing **Ctrl+Shift+S** can still open Save As.

## Find a shortcut

With Click Less running, press **Ctrl+Alt+Shift+S** from another application to open **Shortcut Finder**. The search field is focused immediately. Type part of an action, browse results with the arrow keys, and press **Escape** to close the finder.

Results include the active application's shortcuts and System Wide shortcuts, including entries that are disabled or muted for practice.

You can also describe what you want to do, such as “get my tab back.” Keyword matches appear immediately, followed by related saved actions after a short pause. Finder uses a bundled English MiniLM model that loads in the background at startup. Searches stay on your device, and keyword search remains available if the model cannot load.

## Back up and restore shortcuts

Choose **Export** (**Ctrl+E**). All applications with shortcuts start checked, including **System Wide**. Uncheck any apps you want to leave out, then choose **Export** and save one Markdown file. Searching the list only changes which apps you see.

The file contains a readable table for each selected app and embedded restore data. It preserves key combinations, typed sequences, reference entries, categories, favorites, priority, practice status and usage counts. It also contains local application paths. Keep it private and unedited. Settings and import history are separate from the backup.

Choose **Import** (**Ctrl+I**), open the backup, review the apps and choose **Import**. Click Less adds missing applications using their saved executable paths. It skips shortcuts whose keys or actions already exist in that application, including the built-in System Wide examples. **Undo import** reverses additions one app at a time.

## Import shortcuts from Markdown

Choose **Import**, select a UTF-8 Markdown file, choose the destination application, and review the preview.

The importer reads every Markdown table containing columns named **Shortcut**, **Action**, and **Category**. Column order and capitalization do not matter. Extra columns and content outside those tables are ignored.

```markdown
| Shortcut | Action | Category |
| --- | --- | --- |
| Ctrl+Shift+T | Restore closed tab | Navigation |
| x | Close tab | Navigation |
| X | Restore tab | Navigation |
| g$ | Switch to last tab | Tab Management |
| F5 | Refresh | Navigation |
```

Use `+` between keys in a combination. Adjacent printable characters form a typed sequence when there is more than one character. A single character or named key is an individual key. Named keys include **Enter**, **Space**, **Right Arrow**, **Num Pad -**, and **F5**.

The import skips rows whose keys or action descriptions match an existing shortcut or an earlier accepted row in the file. Skipped rows leave existing shortcuts unchanged. Practice shortcuts start enabled and unmuted, with a priority of **5** and zero uses. Missing categories are created for the destination application.

### Reference shortcuts

Typed sequences of four or more characters default to **Reference**. A Vim expression such as `f{char}` appears in a single keycap. Named keys, combinations and sequences up to three characters keep their usual behavior. Existing **Improper format** entries and unsupported imports also appear under **Reference**.

Reference shortcuts appear in the main table with practice controls disabled. They never appear in Train or automatic practice. From the destination app, press **Ctrl+Alt+Shift+S** and search by action, expression or **Reference**.

To practice a long sequence literally, click the pencil, check **Practice as typed sequence**, choose a category and save. This setting survives restarts. Uncheck it to return the sequence to **Reference**. You can also choose this option when adding a sequence. Importing a row with the category **Reference** or **Improper format** keeps it out of practice by default.

### Undo an import

Choose **Undo import** to remove the remaining shortcuts from a recorded import, including subsequent edits and usage counts. Unused categories created by that import are also removed. Unrelated shortcuts and skipped duplicates remain.

Import history is available for imports made since the history feature was added.

## Customize the appearance

Open **Settings → Color scheme** to preview Classic (the default), Light, Midnight Forest, Amethyst, or GitHub Dark. **Save** remembers your choice. **Cancel** or closing Settings restores the previous appearance.

Press **Ctrl+Shift+C** to customize background, text, accent, and border colors. Save to make **Custom** available in Settings. Switching to a preset keeps your saved custom colors. **Reset colors** previews Classic.

For new UI work, follow the [color scheme guide](Docs/ColorSchemes.md).

The window supports standard Windows dragging, resizing, and snapping. The shortcut editor opens in a separate dialog.

## Keyboard reference

Except for the global Finder shortcut, these commands apply within Click Less.

| Shortcut | Action |
| --- | --- |
| Ctrl+A | Add a shortcut |
| Ctrl+T | Open or stop training |
| Ctrl+B | Begin or end automatic practice |
| Ctrl+I | Import Markdown |
| Ctrl+E | Export a backup |
| Ctrl+Shift+I | Undo an import |
| Ctrl+S | Open Settings |
| Ctrl+Shift+C | Customize colors |
| F1 | Open Help |
| Ctrl+F | Focus the editor's application picker |
| Ctrl+O | Browse for an application executable |
| Ctrl+Shift+N | Add a category |
| Ctrl+Shift+E | Check selected shortcuts |
| Ctrl+Shift+D | Uncheck selected shortcuts |
| Ctrl+Shift+Delete | Delete selected shortcuts |
| Alt+S / Alt+C | Save / cancel shortcut changes |
| Enter on the focused Save button | Save shortcut changes |
| Escape | Remove focus in the main window |
| Ctrl+Alt+Shift+S | Open Shortcut Finder from another application |

In the editor's application picker, type the beginning of an application's name to select it.

## Local data and application access

Shortcut data, categories, settings, import history, and usage counts are stored in:

```text
%LOCALAPPDATA%\Clickless\shortcuts.sqlite3
```

Some elevated or protected applications cannot be monitored unless Click Less runs with matching privileges. For applications started through a launcher, you may need to select the executable that is actually running. Keyboard monitoring is Windows-specific.

## Build the executable

After setting up the source environment, install PyInstaller and run the build script from the project directory:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

The script verifies the bundled search model assets and replaces `Clickless.exe` in the project root. Close the app before rebuilding.

Keep a single compiled copy of the app in the project root. `.venv`, `build`, `dist`, and generated executable files are local build outputs and should not be committed.
