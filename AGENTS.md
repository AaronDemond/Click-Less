# ShortcutMaster project instructions

For every change to the Learning Shortcuts (ShortcutMaster) app, use the `learning-shortcuts` skill at `skills\learning-shortcuts\SKILL.md`. Also, for every non mino modification you must write at least 5 tests. At minimum two tests for standard behaviour, and three tests for edge cases. Each test should have ample documentation. Before you write the tests, you should present to me, in your own words, what each of the tests you will write will verify. Only once I give the confirmation should you write the tests and run them.

# IMPORTANT
DO NOT RUN THE ENTIRE TEST SUIT UNLESS EXPLICITLY ASKED. I only want you to run the tests you wrote for this specific change.


# Documentation

- Before Making Changes
- Read Docs/INDEX.md.
- Identify documentation relevant to the current task.
- Inspect existing implementations before introducing new patterns.
- Prefer existing abstractions, utilities, and components.
- Identify affected architectural boundaries.

## Documentation Rules

- Update relevant documentation when implementation changes invalidate it.
- Document new reusable patterns.
- Record significant architectural decisions in docs/decisions/.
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

