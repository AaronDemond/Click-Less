---
name: learning-shortcuts
description: Use for every change to the Learning Shortcuts desktop app, also called ShortcutMaster, including its code, assets, and build configuration. Do not use for unrelated shortcut projects.
---

# Learning Shortcuts

- Keep the single authoritative app codebase in `C:\Users\aaron\OneDrive\Desktop\ShortcutMaster`. Make changes there; do not create another codebase or checkout for this app.
- After every app change, rebuild and replace `C:\Users\aaron\OneDrive\Desktop\ShortcutMaster\ShortcutMaster.exe` using `build.ps1` from the project root. Verify the build succeeds and the executable is present. Report any failure instead of claiming the executable is updated.
- Keep only one compiled copy of the ShortcutMaster app executable. This does not refer to executables belonging to Python, dependencies, or build tools. Do not remove files elsewhere without first verifying they are duplicate app builds.
- If the running app prevents replacement, force quit the process for the canonical `ShortcutMaster.exe` and retry the build. Do not terminate unrelated processes.
