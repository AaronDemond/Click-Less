---
name: create-shortcuts-import
description: "Create a properly formatted Markdown file of keyboard shortcuts for import into the Click Less application. Use when the user wants shortcuts for a specific app, either by gathering them from knowledge/web or by extracting from uploaded screenshot images of shortcut lists."
type: workflow
lifecycle: active
---

# Create Shortcuts Import — Generate Click Less Compatible Markdown

Generate a downloadable Markdown file of keyboard shortcuts in the exact format required for import into the Click Less application. Supports two input modes: agent-gathered shortcuts or extraction from user-uploaded images.

## Core Workflow

Follow these steps in order. Always confirm the application name and input mode early.

### Step 1: Determine Application and Input Mode

1. Ask the user for the exact application name (spelling and capitalization as it should appear in the import file). Require an explicit answer if not provided.
2. Ask the user to choose the input mode:
   - **Gather mode**: Agent searches knowledge and the web for official or reliable shortcut lists.
   - **Images mode**: User will upload one or more images (screenshots) containing the shortcut lists. Process those images only.
3. Clarify scope if needed: all shortcuts, a specific category/subset, or as many as reasonably available. Prefer providing more shortcuts rather than fewer. Ask for clarification rather than guessing if the scope is ambiguous.

### Step 2: Collect Shortcuts

**Gather mode:**
- Search reliable sources (official documentation, reputable sites) for the application's keyboard shortcuts.
- Extract combinations, sequences, single-key, and reference-style shortcuts.
- Assign clear Action descriptions and logical Categories.
- Prefer official sources. Note any platform differences (Windows/macOS/Linux) if relevant; default to the most common or ask if unspecified.

**Images mode:**
- Instruct the user to upload the images if they have not already.
- For each uploaded image, use available image analysis tools to extract visible shortcut text accurately.
- Parse each entry into Shortcut, Action, and Category.
- Handle OCR imperfections carefully; cross-check obvious patterns and ask the user only if critical entries are unreadable.
- Do not invent shortcuts not present in the images.

### Step 3: Build the Markdown File

Create a Markdown file with one or more application blocks. Each block follows this exact structure:

```markdown
# ApplicationName

| Shortcut | Action | Category |
| --- | --- | --- |
| Ctrl + N | Create a new document | Files |
| Ctrl + S | Save the document | Files |
```

**Shortcut column rules:**
- **Combinations**: `Ctrl+N`, `Shift+Alt+F`, `Ctrl + {1-9}` (space around `+` is acceptable; keep concise).
- **Sequences**: consecutive keys without separators when appropriate (e.g. `yt`).
- **Single key**: single character or key name (e.g. `n`, `F5`).
- **Reference**: free-form text for non-parsed or complex cases.

**Action column**: Clear, concise description of what the shortcut does.

**Category column**: Short grouping label (e.g. Files, Navigation, Editing, View). Use consistent capitalization.

Include a blank line after each H1. Multiple applications are allowed in one file if the user requests them.

### Step 4: Review and Clean

Present the generated Markdown content (or a summary of entries) to the user.

Ask whether any shortcuts should be removed or corrected. Remove or edit exactly as requested, then regenerate the final file.

### Step 5: Deliver

Save the final Markdown as a downloadable `.md` file (e.g. `ApplicationName-shortcuts.md`) and provide it to the user.

## Example

```markdown
# Notepad

| Shortcut | Action | Category |
| --- | --- | --- |
| Ctrl + N | Create a new document | Files |
| Ctrl + S | Save the document | Files |

# Firefox

| Shortcut | Action | Category |
| --- | --- | --- |
| n | Create a new document | Files |
| Ctrl + S | Save the document | Files |
| yt | Duplicate tab | Nav |
| Ctrl + {1-9} | Focus something | Nav |
```

## Notes

- Always err on the side of including more valid shortcuts.
- Keep Categories consistent within an application.
- If images are provided, treat them as the source of truth.
- Platform-specific shortcuts should be labeled clearly in the Action or Category if mixed.
