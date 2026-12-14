# Instructions for coding agents

Read `docs/kiln/handover/HANDOVER.md` first and follow it. It holds the task, the owner's rules, how to work on this
machine (ports, memory, line endings), what is committed, what is uncommitted and unverified, and the ordered list
of what is left.

Short version of the rules that are easiest to break:

- Keep every file's own line endings (`.gitattributes` is `* -text`; hashes are pinned to bytes).
- Never stop processes you did not start. Ports 8765 and 3000 may belong to another build: use 8781 and 3011.
- One Godot at a time (about 5.9 GB of memory).
- Do not run `git stash`, `git checkout --` or `git clean` on the working tree until the uncommitted work described
  in the handover is committed.
- Never claim something works that was not run. No invented numbers. No paid API calls.
- Internal identifiers (`quanta_*`, `QUANTA_*`, `X-Quanta-Client`, `QuantaPreAlpha`) stay as they are.
