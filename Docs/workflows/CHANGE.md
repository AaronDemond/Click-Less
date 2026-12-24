# Make a consistent change

## 1. Locate the pattern

Use the [index](../INDEX.md) to find the affected feature, owning module and nearest working example. Read the relevant tests and identify the behavior that must remain stable.

## 2. Choose the smallest useful change

Prefer the existing extension point. If two implementations disagree, check the accepted decision and the behavior under test. Record unresolved differences. For a substantial new choice, use the [decision template](../decisions/TEMPLATE.md).

## 3. Implement and verify

Update the implementation and its checks together. Use [testing conventions](../testing/CONVENTIONS.md). For visible changes, exercise the relevant input methods and window states.

Before creating or running tests, follow the plan-and-confirmation requirement in [AGENTS.md](../../AGENTS.md), detailed in testing conventions. Do not broaden an approved focused run to the entire suite. A documentation-only baseline uses source/link review and does not start the app, run tests or build.

For app changes, use the project [learning-shortcuts skill](../../skills/learning-shortcuts/SKILL.md). Keep the authoritative checkout and single root executable. Documentation changes must not quietly alter those instructions or architectural constraints.

## 4. Update the owning page

| What changed? | Where to record it |
| --- | --- |
| User-visible behavior or invariant | Relevant feature page and test |
| Shared implementation pattern | Pattern page and reference implementation |
| Module boundary or data owner | Architecture page and relevant decision |
| Reusable control or key binding | Catalog or shortcut inventory |
| New page or moved file | Index and incoming links |

If the documented contract still holds, leave the page alone.

## 5. Hand off

Summarize the outcome, tests run, checks skipped, documentation changes and any decision still needed. Keep the handoff in the task or review thread.

## Source and build workflow

The [README](../../README.md) owns environment setup and end-user launch instructions. [pyproject.toml](../../pyproject.toml) declares Python 3.10+ and package metadata; [requirements.txt](../../requirements.txt) pins runtime dependencies. The console GUI entry and [run.py](../../run.py) both call [shortcutmaster.__main__.main](../../shortcutmaster/__main__.py).

The documented source launch is `.\.venv\Scripts\python.exe -m shortcutmaster`. It opens persistent app state unless an explicit disposable data directory is supplied. The `--screenshot` option still constructs a Store and UI; it is not a read-only inspection command.

The documented packaging command is `powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1`. It requires the project .venv, PyInstaller and bundled assets. [build.ps1](../../build.ps1) verifies model/tokenizer hashes, packages with one-file/windowed settings, includes search licenses, excludes huggingface_hub and writes ShortcutMaster.exe to the project root. A nonzero packaging exit raises an error. The app-change skill requires successful replacement and verification of the canonical executable; a failed build must be reported as failed.

These commands are recorded from the checkout, not evidence of execution. Do not install dependencies or run packaging merely to establish documentation coverage.

## Documentation ownership

Preserve the existing `Docs/` casing. AGENTS.md refers to `docs/decisions/`; the actual directory is `Docs/decisions/`, which the index and relative links use. Do not create a second tree to match a spelling variation.

Feature behavior belongs in its feature page; shared state/flow belongs in architecture; recurring implementation examples belong in patterns. Link instead of copying whole explanations. Record genuinely approved significant choices in the decision directory, without inventing retrospective decisions from source shape. Existing root handoff and retired-design guides are contextual evidence; unresolved disagreements belong in [KNOWN_ISSUES](../KNOWN_ISSUES.md).
