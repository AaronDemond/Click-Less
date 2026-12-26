<p><img src="Docs/readme/banner-moonlight.svg" alt="Click Less" width="100%"></p>

<p>Click Less is a lightweight, completely offline application designed to help you learn, practice, and master the keyboard shortcuts that matter most to you. The app can be configured to train you passively or on demand, complete with tools such as semantic in app hotkey search, interesting performance metrics, and easy to use backup and restore tools. The app does not require an internet connection, and at any time you can take your data and leave - you are not locking in to a system.</p>

<p><img width="1667" height="973" alt="image" src="https://github.com/user-attachments/assets/cd581565-8edb-4575-93d6-bf110474f15c" /></p>

<p><b>Key features include:</b></p>
<ul>
  <li><img src="Docs/readme/key-feature-passive-training.svg" alt="Passive training while using any application"></li>
  <li><img src="Docs/readme/key-feature-interactive-practice.svg" alt="Interactive practice mode, with varying difficulty levels"></li>
  <li><img src="Docs/readme/key-feature-progress-tracking.svg" alt="Progress tracking and analytics"></li>
  <li><img src="Docs/readme/key-feature-search.svg" alt="Search, in plain english, for a shortcut while using any app without ever touching the mouse"></li>
  <li><img src="Docs/readme/key-feature-offline.svg" alt="Completely offline and private"></li>
  <li><img src="Docs/readme/key-feature-knowledge-base.svg" alt="Personal shortcut knowledge base"></li>
  <li><img src="Docs/readme/key-feature-configurable.svg" alt="Extremely configurable - train the shortcuts that matter most, or let the app decide."></li>
  <li><img src="Docs/readme/key-feature-portable.svg" alt="Portable and easy to back up"></li>
  <li><img src="Docs/readme/key-feature-free.svg" alt="Free forever"></li>
</ul>

<p>Spend less time clicking, searching through menus, and repeating unnecessary actions, and more time getting things done.</p>

<h1><img src="Docs/readme/installation.svg" alt="Installation"></h1>

<p>Click Less is a Windows desktop app. Until a ready-made download is published, you can build <code>Clickless.exe</code> yourself from this repository.</p>

<ol>
  <li>Download the project from <a href="https://github.com/AaronDemond/Click-Less">https://github.com/AaronDemond/Click-Less</a>. Use <b>Code → Download ZIP</b>, or clone the repository with Git. Unzip or open that folder.</li>
  <li>Install Python 3.10 or newer from <a href="https://www.python.org/downloads/">python.org</a>. During setup, check the box that adds Python to PATH.</li>
  <li>Open the project folder in File Explorer, click the address bar, type <code>powershell</code>, and press Enter.</li>
  <li>Run the following commands, one at a time:</li>
</ol>

<pre><code>python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install pyinstaller</code></pre>

<p>The first two commands install the app’s own libraries. The third installs PyInstaller, which turns the Python app into an EXE. PyInstaller is required by the build script, but it is not listed in <code>requirements.txt</code>.</p>

<ol start="5">
  <li>Build the .exe file by running this final command:</li>
</ol>

<pre><code>powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1</code></pre>

<p>If that succeeds, <code>Clickless.exe</code> appears in the project folder.</p>

<ol start="6">
  <li>Double-click <code>Clickless.exe</code> to run it, which should now be visible in your file explorer. You can also copy that one file to the Desktop, a USB drive, or another folder and open it from there. After that, you do not need Python, the project folder, or the build steps just to start the app.</li>
</ol>

<p>Windows may warn that the file is from an unknown publisher, because this build is not code-signed. The first launch can take a few seconds while the EXE unpacks itself. Your shortcut library is stored in your Windows user data folder, not inside the EXE, so moving the EXE does not move that saved library. If you later download a newer copy of the project, build a new <code>Clickless.exe</code> and replace the old one.</p>

<p>Soon, a pre-built app will be released for a single-click download from this repository and the Windows app store, at no cost.</p>

<h1><img src="Docs/readme/using-click-less.svg" alt="Using Click Less"></h1>

<h2><img src="Docs/readme/contents.svg" alt="Table of contents"></h2>
<table width="100%" cellspacing="0" cellpadding="3">
<tr><td width="50%"><a href="#practice">Practice and quick lookup</a></td>
<td><a href="#settings">Adjust passive training</a></td></tr>
<tr><td><a href="#add">Add shortcuts</a></td>
<td><a href="#favorites">Priorities and favorites</a></td></tr>
<tr><td><a href="#import">Import a list</a></td>
<td><a href="#usage">Track everyday use</a></td></tr>
<tr><td><a href="#edit">Edit one or many</a></td>
<td><a href="#backup">Back up and restore</a></td></tr>
</table>

<h2><a name="practice"></a><img src="Docs/readme/practice.svg" alt="Practice and quick lookup"></h2>

<p><b>Both training modes require activation.</b> Check <b>Activated</b> beside a shortcut.
<b>Activate all</b> and <b>Clear activated</b> apply to the selected apps, including hidden rows.</p>
<ul>
  <li><b>Passive training</b> gives occasional prompts while you work. Configure it in <b>Settings</b>.</li>
  <li><b>Train now</b> gives you active practice with a timer.</li>
  <li><b>Shortcut Finder</b> (<b>Ctrl+Alt+Shift+S</b>) searches the active app and <b>System Wide</b>,
  including unchecked shortcuts. Semantic search lets you describe an action like “bring back a closed tab.”
  Press <b>Esc</b> to return.</li>
</ul>
<p>While training, the prompted shortcuts don’t take effect in your app.</p>

<h2><a name="add"></a><img src="Docs/readme/add.svg" alt="Add shortcuts"></h2>

<p>Add one shortcut at a time or import a list. Click Less supports four types.</p>
<ul>
  <li><b>Key combination</b> — Press keys together, like Ctrl+T.</li>
  <li><b>Typed sequence</b> — Type characters in order, like gg.</li>
  <li><b>Individual key</b> — Press one key, like F5.</li>
  <li><b>Reference</b> — Save a reminder for lookup only. It can’t be activated.</li>
</ul>

<h3><img src="Docs/readme/add-one.svg" alt="Add one"></h3>
<p>Click <b>Add shortcut</b>. You’ll be prompted to pick an app and a type, enter the shortcut,
describe what it does, and enter a category. Click <b>Save</b>.</p>

<h3><a name="import"></a><img src="Docs/readme/import-list.svg" alt="Import a list"></h3>
<p>Save a Markdown file (.md). Start with <b>#</b> followed by a space and the app name.
Leave exactly one blank line, then add a table with only <b>Shortcut</b>, <b>Action</b> and <b>Category</b> columns.</p>
<p>Repeat the block for each app. Other text can stay in the file.</p>
<ul>
  <li><a href="clickless/assets/example-1.md">Example 1</a> — One app with standard capitalization.</li>
  <li><a href="clickless/assets/example-2.md">Example 2</a> — Multiple apps, each with its own table.</li>
  <li><a href="clickless/assets/example-3.md">Example 3</a> — Multiple apps with notes between tables. App names and column headings match regardless of capitalization.</li>
</ul>

> [!TIP]
> **Need a starting list of shortcuts to experiment with?** Try this prompt in a free AI chat service, then verify the results before importing.
>
> List 15 Google Chrome shortcuts for Windows. Return only Markdown. Start with # Google Chrome, leave exactly one blank line, then make a table with only Shortcut, Action and Category columns. Use + between keys pressed together.
>
> Or download this skill, [create-shortcuts-import](skills/create-shortcuts-import/SKILL.md), and use it to instruct an AI to build you the list step by step.

<h2><a name="edit"></a><img src="Docs/readme/edit.svg" alt="Edit one or many"></h2>

<p>Click the <b>pencil</b> to edit one shortcut. <b>Ctrl+click</b> individual rows to add or remove them
from a selection. For a range, click the first row and <b>Shift+click</b> the last.</p>
<p>Highlight two or more rows to open <b>Bulk actions</b>. Use <b>Category</b>, <b>Favorite</b>,
<b>Priority</b> or <b>Delete</b>, then confirm. Highlighting rows alone doesn’t activate them.</p>

<h2><a name="settings"></a><img src="Docs/readme/settings.svg" alt="Adjust passive training"></h2>

<p>Open <b>Settings</b> with the gear icon. Under <b>Automatic practice</b>, adjust these options.</p>
<ul>
  <li><b>Interval</b> — Minutes between checks for a prompt.</li>
  <li><b>Chance per interval</b> — At each eligible check, 0 means never, 0.5 means a 50% chance and 1 means always.</li>
  <li><b>Time to respond</b> — Seconds to answer each prompt.</li>
  <li><b>Shortcut display</b> — Show the keys, hide them, or reveal them on demand.</li>
</ul>

<h2><a name="favorites"></a><img src="Docs/readme/favorites.svg" alt="Priorities and favorites"></h2>

<p>Set <b>Priority</b> from 1 to 10. Higher values make a shortcut more likely to appear in either mode.</p>
<p>Click the star beside each activated shortcut you want to learn first. To practice them together,
choose <b>Favorites</b> in Passive training or <b>Favorites only</b> in Train now.</p>
<p>Once you’ve learned a shortcut, click its star again to remove it from Favorites.
That keeps each session focused on the shortcuts you’re still learning.</p>

<h2><a name="usage"></a><img src="Docs/readme/usage.svg" alt="Track everyday use"></h2>

<p><b>Times used</b> counts shortcuts you use while working, even with practice off. Training answers don’t count.
Click the <b>chart</b> beside a shortcut for daily totals over 7 days, 30 days or all time.</p>

<h2><a name="backup"></a><img src="Docs/readme/backup.svg" alt="Back up and restore"></h2>

<p>Choose <b>Export</b>, check <b>All applications</b>, and save the Markdown file somewhere private.
It contains your shortcut library, usage history and application paths. It excludes settings and sidebar order.</p>
<p>To restore, choose <b>Import</b>, open the unedited backup, and select the apps to restore. Existing shortcuts are preserved.</p>
