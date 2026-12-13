# Save fixtures

`pre-kiln-afterlight.json` was written by the runtime as it was before the Kiln rebrand (commit `fffd497`), playing
`fixtures/afterlight.json` with `--mode=test --save-dir=...`. Release `r-a0a58b7b46884f338e591689`, inventory
`{camp_kit: 1}`. `tests/test_runtime.py::test_save_from_the_pre_kiln_build_still_loads` loads it with the current
runtime, so a rename can never strand a player's progress. Do not regenerate it with a newer runtime.
