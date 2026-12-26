Click Less is a lightweight, completely offline application designed to help you learn, practice, and master the keyboard shortcuts that matter most to you. Rather than memorizing endless lists of shortcuts, Click Less helps you develop practical skills that naturally improve your everyday workflow.

Key features include:

- Passive Training: Learn and reinforce keyboard shortcuts naturally as you go about your day, using your favourite applications as usual without interrupting your workflow.
- Interactive Practice Mode: Actively sharpen your skills through an engaging, dedicated practice environment with multiple difficulty levels, allowing you to progressively improve your proficiency and build muscle memory.
- Semantic Shortcut Search: Find the shortcut you're looking for from within any application using natural English. Simply describe what you want to accomplish without needing to know the exact command name or keyboard combination.
- Personalized Shortcut Knowledge Base: Build and maintain your own collection of keyboard shortcuts tailored to the applications you use and the tasks you perform most frequently.
- Portable and Easy to Back Up: Your personal shortcut knowledge base requires only a few hundred kilobytes of storage, making it incredibly easy to back up, transfer between computers, or carry on a USB flash drive.
- Progress Tracking and Analytics: Monitor your shortcut usage and proficiency over time through informative graphs, charts, and statistics. See how frequently you use shortcuts, track your progress, and identify opportunities to improve your workflow.
- Completely Offline and Private: Everything runs locally on your computer. Click Less never connects to the internet, and your personal data remains entirely under your control.
- Lightweight and Efficient: Designed to operate with a minimal resource footprint so you can keep it running alongside your everyday applications.
- Free Forever: No subscriptions, recurring fees, or internet connection required.

Spend less time clicking, searching through menus, and repeating unnecessary actions, and more time getting things done.

<h1>Using Click Less</h1>
<hr>
<h2>Table of contents</h2>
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

<h2><a name="practice"></a>Practice and quick lookup</h2>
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

<h2><a name="add"></a>Add shortcuts</h2>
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

<table width="100%" cellspacing="0" cellpadding="12" style="margin-top: 16px;">
  <tr><td class="tip">
    <p><b>💡 Need a starting list?</b> Try this prompt in a free AI chat service, then verify the results before importing.</p>
    <p>List 15 Google Chrome shortcuts for Windows. Return only Markdown. Start with # Google Chrome,
    leave exactly one blank line, then make a table with only Shortcut, Action and Category columns.
    Use + between keys pressed together.</p>
    <p>Or download this skill, <a href="skills/create-shortcuts-import/SKILL.md">create-shortcuts-import</a>, and use it to instruct an AI to build you the list step by step.</p>
  </td></tr>
</table>

<h2><a name="edit"></a>Edit one or many</h2>
<p>Click the <b>pencil</b> to edit one shortcut. <b>Ctrl+click</b> individual rows to add or remove them
from a selection. For a range, click the first row and <b>Shift+click</b> the last.</p>
<p>Highlight two or more rows to open <b>Bulk actions</b>. Use <b>Category</b>, <b>Favorite</b>,
<b>Priority</b> or <b>Delete</b>, then confirm. Highlighting rows alone doesn’t activate them.</p>

<h2><a name="settings"></a>Adjust passive training</h2>
<p>Open <b>Settings</b> with the gear icon. Under <b>Automatic practice</b>, adjust these options.</p>
<ul>
  <li><b>Interval</b> — Minutes between checks for a prompt.</li>
  <li><b>Chance per interval</b> — At each eligible check, 0 means never, 0.5 means a 50% chance and 1 means always.</li>
  <li><b>Time to respond</b> — Seconds to answer each prompt.</li>
  <li><b>Shortcut display</b> — Show the keys, hide them, or reveal them on demand.</li>
</ul>

<h2><a name="favorites"></a>Priorities and favorites</h2>
<p>Set <b>Priority</b> from 1 to 10. Higher values make a shortcut more likely to appear in either mode.</p>
<p>Click the star beside each activated shortcut you want to learn first. To practice them together,
choose <b>Favorites</b> in Passive training or <b>Favorites only</b> in Train now.</p>
<p>Once you’ve learned a shortcut, click its star again to remove it from Favorites.
That keeps each session focused on the shortcuts you’re still learning.</p>

<h2><a name="usage"></a>Track everyday use</h2>
<p><b>Times used</b> counts shortcuts you use while working, even with practice off. Training answers don’t count.
Click the <b>chart</b> beside a shortcut for daily totals over 7 days, 30 days or all time.</p>

<h2><a name="backup"></a>Back up and restore</h2>
<p>Choose <b>Export</b>, check <b>All applications</b>, and save the Markdown file somewhere private.
It contains your shortcut library, usage history and application paths. It excludes settings and sidebar order.</p>
<p>To restore, choose <b>Import</b>, open the unedited backup, and select the apps to restore. Existing shortcuts are preserved.</p>
