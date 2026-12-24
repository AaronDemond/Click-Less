---
name: release-check
description: Review Windows packaging and release evidence. Use only for an explicitly requested read-only review.
---

# Release check

Work read-only. Return findings in chat. Never edit code or documentation, create files, run builds, change Git state or run commands with side effects.
Read applicable instructions and only relevant docs, code and tests. Respect the requested scope. Verify paths and follow renamed equivalents. Default to the current ShortcutMaster Windows packaging configuration.

1. Compare `pyproject.toml`, requirements, `build.ps1`, `ShortcutMaster.spec` and the actual entry point. Trace version, runtime dependencies, dynamic imports and package paths.
2. Match runtime asset lookups to packaging rules and available manifests. Check icons, theme variants, model, tokenizer, notices and writable data paths. Distinguish missing evidence from missing files.
3. Check existing logs or test results for clean Windows startup outside the source tree, offline search, persistence after restart and version identity. Never build, execute binaries, sign, publish or install.
4. Mark each area Pass, Fail or Unverified. Require artifact-specific evidence for runtime claims. List blockers and the shortest manual smoke checks still needed.

Report confirmed findings first, by impact. Give a file and line or symbol, a concrete failure scenario and a minimal remedy. Separate hypotheses and unverified checks. If clear, state what you inspected and any gaps. Keep it brief.
