<h1><img src="Docs/readme/click-less.svg" alt="Click Less"></h1>

<p>
Click Less is a lightweight Windows app designed to help you learn keyboard shortcuts faster and build muscle memory as you work. Can’t remember a shortcut? Simply describe what you want to do, like “bring back a closed tab,” and AI-powered semantic search will find it in seconds. Save and back up all your important shortcuts in one place, track how often you actually use them, and practice them right in the apps you use every day. Favorite the shortcuts you want to learn first, choose how often you’re prompted, and give the ones you keep forgetting a higher priority so they come up more often. Once you’ve memorized a shortcut, remove it from your favorites and move on to the next. Click Less runs quietly in the background, uses very few system resources, and is built around one simple idea — the more you use it, the more shortcuts you’ll find yourself using without even thinking about it.
</p>
<hr>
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

<h3>Add one</h3>
<p>Click <b>Add shortcut</b>. You’ll be prompted to pick an app and a type, enter the shortcut,
describe what it does, and enter a category. Click <b>Save</b>.</p>

<h3><a name="import"></a>Import a list</h3>
<p>Save a Markdown file (.md). Start with <b>#</b> followed by a space and the app name.
Leave exactly one blank line, then add a table with only <b>Shortcut</b>, <b>Action</b> and <b>Category</b> columns.</p>
<p>Repeat the block for each app. Other text can stay in the file.</p>
<ul>
  <li><a href="clickless/assets/example-1.md">Example 1</a> — One app with standard capitalization.</li>
  <li><a href="clickless/assets/example-2.md">Example 2</a> — Multiple apps, each with its own table.</li>
  <li><a href="clickless/assets/example-3.md">Example 3</a> — Multiple apps with notes between tables. App names and column headings match regardless of capitalization.</li>
</ul>

> [!TIP]
> **Need a starting list?** Try this prompt in a free AI chat service, then verify the results before importing.
>
> List 15 Google Chrome shortcuts for Windows. Return only Markdown. Start with # Google Chrome, leave exactly one blank line, then make a table with only Shortcut, Action and Category columns. Use + between keys pressed together.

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
