# Instructions for coding agents

Read `docs/KILN_AI_OVERVIEW.md` first: what Kiln is, how it is built, and the rules in its section 6. The README
covers install, start, stop and test.

Short version of the rules that are easiest to break:

- Keep every file's own line endings (`.gitattributes` is `* -text`; hashes are pinned to bytes).
- Never hand-edit a hash. Regenerate with the project's scripts after changing content, schemas or the runtime version.
- Never stop processes you did not start. If ports 8765 and 3000 are busy, use `scripts\dev.ps1 -ApiPort 8781 -WebPort 3011`.
- One Godot at a time on low-memory machines.
- Never claim something works that was not run. No invented numbers. No paid API calls without the owner's approval.
- Internal identifiers (`quanta_*`, `QUANTA_*`, `X-Quanta-Client`, `QuantaPreAlpha`) stay as they are.
- History before the December 2026 cleanup is at git tag `pre-cleanup-2026-12-14`.
