# Click Less project instructions

For every non mino modification you must write at least 5 tests. At minimum two tests for standard behaviour, and three tests for edge cases. Each test should have ample documentation. Before you write the tests, you should present to me, in your own words, what each of the tests you will write will verify. Only once I give the confirmation should you write the tests and run them.

# IMPORTANT
NEVER BUILD THE EXECUTABLE. Do not run `build.ps1`, PyInstaller, or replace `Clickless.exe`. Always run and verify from source: `.\.venv\Scripts\python.exe -m clickless`

DO NOT RUN THE ENTIRE TEST SUIT UNLESS EXPLICITLY ASKED. I only want you to run the tests you wrote for this specific change.


# Documentation

- Before Making Changes
- Read Docs/INDEX.md.
- Identify documentation relevant to the current task.
- Inspect existing implementations before introducing new patterns.
- Prefer existing abstractions, utilities, and components.
- Identify affected architectural boundaries.

## Documentation Rules

- Write or modify documentation only when the user explicitly asks for documentation changes. A request to implement a plan, change the app, or update tests does not by itself authorize documentation changes, even if documentation becomes outdated or a skill recommends updating it.
- When an implementation change makes documentation outdated, report the affected documentation to the user instead of modifying it without an explicit request.
- When documentation changes are explicitly requested, update relevant documentation, document new reusable patterns, and record significant architectural decisions in docs/decisions/ as appropriate.
- Read documentation as needed without treating that as permission to change it. Modify AGENTS.md or other instruction files only when the user explicitly asks for those instruction changes.
- Reference actual source files and canonical implementations.
- Do not document speculative functionality as implemented.
- Do not duplicate information across documentation files.
- Do not modify architectural rules merely to justify a conflicting implementation.


# Implementation Rules

- Do not introduce competing architectural patterns without justification.
- Do not duplicate existing functionality.
- Follow established naming and file organization conventions.
- Use existing design tokens and reusable UI components.
- Preserve backward compatibility unless explicitly instructed otherwise.
- Never silently weaken security or validation requirements.

