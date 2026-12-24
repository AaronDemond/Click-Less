# ShortcutMaster handoff

Insights and predicted shortcut recommendations were removed at the user's request on 2026-12-13. This includes mouse, focus and clipboard tracking, recommendation popups, catalog-folder synchronization and their settings and tray controls.

The shortcut library, manual Markdown import, training, automatic practice, application discovery and Finder's offline semantic search remain. Shortcuts explicitly saved or imported by the user are preserved. Legacy Insights database tables and metadata are inert; no tracking subsystem reads or updates them.

Use focused checks for changed behavior. Do not run the full test suite unless requested. Rebuild the root ShortcutMaster.exe with build.ps1 after app changes.

