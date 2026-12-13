# Quanta build report

Local-first Windows pre-alpha, built from the v1.0 handoff package on 12 December 2026.
Branch `build/pre-alpha`. This is not production software and makes no claim to be.

## 1. Executive summary

The required end-to-end journey works and is covered by automated tests that use the real components:

> open the web app, describe a game or pick a template, review and edit the blueprint, generate a validated
> data-only package, start the native runtime, play and complete the objectives, change the project, save a
> revision, undo, regenerate, publish locally and launch the revised game from Discover.

Afterlight, The Last Coast and Sector 17 run on the same runtime executable from three different validated
specifications. The native editor selects, places, moves, rotates, scales and deletes objects, saves each change
as a revision, undoes and redoes through the same history as the web app, and plays the game in place.

What is verified, and how:

| Check | Result |
|---|---|
| Python suites (contracts, validation, world generation, compiler, commands, director, API, runtime, editor, integration) | 223 passed, 1 skipped, 0 failed (the skip is a symlink test this Windows account cannot run) |
| Runtime unit checks inside Godot | 30 of 30 pass |
| Browser tests against a real throwaway stack (real API, compiler, runtime, production web build) | 18 of 18 pass, none flaky |
| Web typecheck, test typecheck, production build | pass |
| Setup, start, health check and stop from a fresh `git clone` | pass (setup 230 s) |
| Windows export, launch-tested; Linux server export | Windows pass; Linux built, not launched |

What this build is not:

- **Not AI generation.** Prompt interpretation and the Game Director are a deterministic keyword provider and are
  labelled as such everywhere. They support three biomes, three game types and a listed set of edits.
- **Not performance-validated.** All measurements come from one low-end laptop with integrated graphics, and
  another program was using the GPU during the benchmark. ENG01 is a baseline, not a pass.
- **Not multiplayer, not public.** Single-player, loopback only. "Publish" means "list on this computer".
- **Not manually reviewed.** No person has played the games, driven the editor or audited the interface by hand in
  this build. Input handling is covered by a probe that sends real key and mouse events, which is close but is not
  a human session. The morning checklist in section 10 is the manual pass that is still owed.

## 2. Exact commit

| | |
|---|---|
| Code verified by the final full run of `scripts\test.ps1` | `2c43230dc57b79ad29438ac9ea0004f5b78c5cdc` (clean working tree at the start of the run) |
| Commits after that | evidence files and this report only |
| Run record | `artifacts/evidence/summary.json`, `artifacts/evidence/environment.json` |

Environment of every result in this report: Windows 11 Home 10.0.26300, AMD Ryzen 5 3500U (8 logical processors),
5.9 GB RAM, AMD Radeon Vega 8 integrated graphics (driver 31.0.21024.2004), Godot 4.7.2.stable, Node.js 26.15.0,
Python 3.13.18, Chrome (installed channel) for the browser tests.

## 3. Phase status

Details, commands and evidence per phase are in [IMPLEMENTATION_LEDGER.md](IMPLEMENTATION_LEDGER.md).

| Phase | Deliverable | Status |
|---|---|---|
| E01 | Environment, repository, pinned dependencies, scripts | pass |
| E02 | Schemas, fixtures, semantic validation, revision store | pass |
| E03 | Godot engine lab, terrain, controller | pass |
| E04 | Compiler, package loader, safe local storage | pass |
| E05 | Runtime objective loop, inventory, gathering, save and load | pass |
| E06 | Thin web shell, API, blueprint, generate, launch | pass |
| E07 | Crafting, loot, combat, attributes, rules | pass |
| E08 | Three showcase releases on one runtime | pass |
| E09 | Brand, design system, homepage, dashboard | pass |
| E10 | Game Studio job experience | pass |
| E11 | Game Director command tools | pass |
| E12 | Native editor | pass |
| E13 | World Studio | pass |
| E14 | Gameplay Studio | pass |
| E15 | Asset Studio | pass; external import explicitly unavailable |
| E16 | Discover, Play, Library, local release management | pass |
| E17 | P0 hardening, UX and accessibility | partial: automated checks pass, no manual audit |
| E18 | P1 survival, construction, NPC, character, audio, regions | partial: one experimental NPC; the rest is shown as planned |
| E19 | P1 private multiplayer experiment | not started |
| E20 | Benchmarks, optimisation, exports, packaging | partial: measured on one contended low-end machine; Linux build not launched |

## 4. Acceptance criteria

Status is pass, partial, fail or not run. "Pass" means the listed evidence exists and was produced by the final run.

| ID | Gate | Status | Evidence |
|---|---|---|---|
| AC01 | Setup and launch from a documented clean checkout | pass | `artifacts/evidence/clean-checkout.txt`: fresh clone, `setup.ps1` exit 0 in 230 s, `dev.ps1`, health 200, three validated releases listed, `stop.ps1` |
| AC02 | Project CRUD, duplicate, persistent revision history | pass | `tests/test_api.py::test_project_crud_and_persistence_across_restart`, `::test_undo_redo_and_restore_are_new_revisions`; browser test "project management: duplicate, rename and delete with confirmation" |
| AC03 | Supported prompt or template creates a valid editable blueprint, development label | pass | `tests/test_director.py`, `tests/test_api.py::test_create_from_prompt_reports_interpretation`; browser journey; `test_provider_is_labelled_as_not_ai` |
| AC04 | Unsupported and conflicting requests are explicit | pass | `tests/test_director.py` (unsupported mechanics, unfamiliar and conflicting prompts); browser tests name the unsupported word "boats" and require an explicit choice |
| AC05 | Job produces an actual data-only package and immutable release | pass | `tests/test_compiler.py`, `tests/test_api.py::test_job_pipeline_produces_a_real_release`, `artifacts/evidence/integration-journey.json` (manifest hash, stage log) |
| AC06 | Runtime loads a valid release and rejects invalid, mismatched or unsupported ones | pass | `tests/test_runtime.py`: 14 rejection tests, and `test_rejected_package_never_reaches_gameplay` |
| AC07 | Movement, interaction, gathering, loot, crafting, objectives functional | pass (automated); manual play not run | `artifacts/evidence/playthroughs/` (scripted player completes every chain), `artifacts/evidence/input-probe-*.json` (real key and mouse events: walk, sprint, strafe, jump, crouch, look, inventory, pause, gather), `artifacts/evidence/godot-unit-tests.json` |
| AC08 | Three showcase specs, one runtime, no id branching | pass | `tests/test_runtime.py::test_scripted_player_completes_objective_chain`, `::test_no_game_specific_branches_in_runtime_or_engine`, `tests/test_integration.py::test_three_templates_share_one_runtime` |
| AC09 | Same seed, config and version give the same canonical world data | pass | `tests/test_worldgen.py`; the clean clone produced the same three manifest hashes as the main checkout (`clean-checkout.txt`) |
| AC10 | Revision conflict, undo and redo, save and reload, release isolation | pass | `tests/test_api.py::test_stale_revision_conflict_changes_nothing`, `tests/test_runtime.py::test_save_persists_and_is_release_scoped`, browser conflict test, editor self-test |
| AC11 | Invalid commands leave state unchanged | pass | `tests/test_api.py::test_invalid_commands_leave_project_unchanged` (parametrised), editor self-test "out-of-bounds move is refused and reverted" |
| AC12 | Rules bounded, inventory atomic, duplicate requests grant once | pass | `artifacts/evidence/godot-unit-tests.json`: `rule_budget_per_tick`, `self_triggering_rule_is_bounded`, `inventory_transactions_are_atomic`, `crafting_is_atomic`, `duplicate_interaction_request_grants_once`, `simultaneous_pickup_has_one_winner` |
| AC13 | Native editor select, place, transform, save, playtest | pass (automated self-test); not hand-driven | `tests/test_studio.py`, `artifacts/evidence/native-editor-selftest.json` (21 checks), `artifacts/evidence/screenshots/native/` |
| AC14 | Discover, search, Library launch an actual release | pass | Browser journey (publish, search, Library, real launch and stop), `tests/test_integration.py::test_launch_bridge_starts_and_stops_the_real_player` |
| AC15 | Asset catalogue and provenance; import safe or explicitly unavailable | pass | `tests/test_api.py::test_assets_have_provenance_and_import_is_disabled`; import returns 501 and the UI says why |
| AC16 | Quanta tokens, accurate enabled controls, no fake statistics | pass (automated and screenshot review); no design review by a person | `artifacts/evidence/screenshots/web/`; Discover and Usage state that no play counts or costs exist; planned features carry a "Planned" badge and no action |
| AC17 | Keyboard, focus, reduced motion, responsive web, 1280x720 editor | partial | Automated: focus-trap and Escape test, reduced-motion test, axe (no serious or critical findings on 21 routes at three sizes), no horizontal overflow at 390 px, editor screenshots at 1280x720. Not done: manual keyboard walkthrough, screen reader |
| AC18 | Authorisation, traversal, origin and token, schema and limit tests | pass | `tests/test_api.py` (token, origin, host, body limits, owner isolation), `tests/test_compiler.py` and `tests/test_runtime.py` (traversal, disallowed files), browser "local security boundary" tests |
| AC19 | Local only: no keys, charges or public deployment | pass | Both servers bind 127.0.0.1; no API keys exist in the repository or configuration; CSP `connect-src 'self'`; `test_request_log_contains_no_token`; the browser test asserts the token never reaches the page |
| AC20 | Reproducible tests, documented limitations, build report | pass | `scripts/test.ps1`, `artifacts/evidence/`, this report |
| ENG01 | 512 m full workload at 60 FPS average, 45 FPS 1% lows, under 4 GB RAM and VRAM on recommended hardware | not run on recommended hardware | Baseline on this laptop in section 8. Memory is far under the limit; frame rate is far under the target here |
| ENG02 | Local generation under 60 s, cached launch under 15 s | pass on this machine | Section 8: generation 5.3 to 11.9 s including the scripted Game Check; start to ready about 3 s |
| ENG03 | 60-minute soak without a crash | pass for rendering; gameplay not exercised | `artifacts/evidence/soak.json`: 60 minutes, 127,547 frames, exit code 0, engine memory 107.9 to 108.5 MB |
| ENG04 | Windows export and Linux headless export | partial | `artifacts/evidence/export.json`: Windows build passes unit, validate and scripted-play launch tests; Linux server build produced with checksums but not started |
| P101 | Regional regeneration preserves unrelated chunks | not implemented | Related evidence only: `test_density_change_preserves_terrain_chunks_heights` |
| P102 | Four-client authoritative session at 30 Hz | not started | No networking code |
| P103 | Survival, construction and NPC modules | partial | NPC chase and melee pass unit checks; survival and construction are not implemented and cannot be enabled |

## 5. Blockers and things that could not be done

| Item | Effect | What was done instead |
|---|---|---|
| Another program on the build machine was rendering continuously and using about 97% of the GPU during the benchmark and soak. It was not started by this build and was left alone. | Frame rates in section 8 are a lower bound and cannot be compared with an idle machine. | The benchmark records other programs' GPU use with each workload and flags the report as contended. Re-run `scripts\benchmark.py` on an idle machine. |
| Ports 8765 and 3000 were held by an unrelated program on the build machine. | The default ports could not be exercised here. | All runs used other ports through the documented options; the scripts stop with a clear message when a port is taken. |
| No recommended-hardware machine. | ENG01 cannot be judged. | Baseline recorded with full hardware details. |
| The Windows account cannot create symlinks. | One compiler test (symlinked package file) is skipped. | Path-traversal and unlisted-file rejection tests pass on both the compiler and runtime side; symlink handling itself is untested on this machine. |
| No Linux environment. | The Linux export was not launched. | Artifact and checksums recorded. |
| No person available. | Manual play, manual editor use and manual accessibility audit are not run. | Input probe with real events, editor self-test through its own UI code, axe checks. |

Nothing was simulated to cover a gap: where a step could not run it is marked above.

## 6. Security boundaries

Enforced and tested in this build:

- **Loopback only.** API and web app bind to 127.0.0.1 and reject unexpected `Host` headers.
- **Per-start token.** A random 256-bit token is created by `dev.ps1` for each start, passed to the two server
  processes through their environment, never written to disk, never logged, never sent to the browser. The browser
  uses a same-origin relay that adds the token server-side and enforces Origin, `Sec-Fetch-Site`, a custom header
  on state-changing requests, a path allowlist and a body limit.
- **Ownership checks** on every project, job, release, library and launch action, tested with a second identity.
- **Typed commands only.** Every change is a schema-validated command against an expected revision; invalid or
  stale commands change nothing.
- **Data-only packages.** A package is JSON plus one height array. It is hash-verified, size-checked,
  schema-validated and semantically validated by the compiler and again by the runtime before anything is built.
  The runtime never loads scripts, scenes, resource packs or native libraries from a package; a source scan test
  enforces this.
- **Process launching.** Only the pinned Godot executable is started, with an argument list, no shell, a timeout,
  an output limit and one interactive session at a time.
- **Native editor.** Accepts only a `http://127.0.0.1:<port>` API address and a token from its environment.
- **Browser.** Content-Security-Policy restricted to `'self'`, no framing, no third-party requests, no telemetry.
- **External import disabled** because isolated validation of untrusted files is not available.

Not covered, and should not be assumed:

- No independent security review or penetration test.
- The CSP allows inline scripts and styles, which the framework's hydration needs.
- Any program running as the same Windows user can read the server processes' environment and the local data.
- There is no account system: one local identity owns everything.
- The exported standalone executable is unsigned.

## 7. Deviations from the handoff

All are listed with reasons in [DECISIONS.md](DECISIONS.md). The ones a reviewer should know first:

- Godot 4.7.2 rather than the days-old 4.8.0 (D-001).
- `contracts/authoring-command.schema.json` was tightened; it is the only handoff file whose content changed (D-007).
  The handoff `README.md` was renamed to `HANDOFF.md` so the project README could take its place.
- The browser never holds the API token; a same-origin relay does (D-013).
- External asset import is disabled (D-011). Survival and construction are planned, not implemented (D-012).
- Publishing replaces the previously listed revision of the same game (D-006).
- Runtime screenshots on game cards use a raised camera (D-025).

## 8. Performance

Measured by `scripts/benchmark.py` on the build laptop: 1280x720 window, vsync off, stationary camera with a slow
pan, 20 s per run. **Another program was using about 97% of the GPU throughout**, so frame rates are a lower bound
for this machine. Full data: `artifacts/evidence/benchmarks.json`.

| Workload | Generation (full job incl. Game Check) | Start to ready | Quality | Avg FPS | 1% low FPS | Peak process RAM | Video memory |
|---|---|---|---|---|---|---|---|
| Afterlight, 256 m forest, 1,178 props | 5.3 s | 3.1 s | balanced | 19.0 | 8.1 | 306 MB | 117 MB |
| The Last Coast, 512 m island, 1,386 props | 10.8 s | 3.0 s | balanced | 19.8 | 8.1 | 312 MB | 121 MB |
| Sector 17, 256 m industrial, 440 props | 5.3 s | 3.2 s | balanced | 35.1 | 15.4 | 305 MB | 117 MB |
| 512 m forest at full density, 7,865 props | 11.9 s | 3.1 s | low | 22.5 | 12.9 | 328 MB | 87 MB |
| same | | 3.2 s | balanced | 21.0 | 11.2 | 329 MB | 122 MB |
| same | | 3.0 s | high | 17.4 | 7.8 | 330 MB | 170 MB |

Reading these numbers:

- **Frame rate is not a result to rely on.** With the GPU contended, frame time was roughly constant regardless of
  resolution, triangle count or quality, which shows the limit was GPU sharing, not Quanta's workload. An earlier
  short run on the same laptop before the other program started measured about 83 FPS on a 256 m showcase; that
  run was not saved as evidence and is mentioned only to explain the discrepancy.
- **Memory** is well inside the 4 GB targets in every run.
- **Generation and launch** are CPU-bound and meet ENG02 on this machine.
- **Fix made because of the benchmark.** The first benchmark run showed the 512 m full-density world taking about
  46 s to load. Prop colliders were all attached to one physics body, which the physics engine rebuilt repeatedly.
  They are now grouped per 32 m cell with shared shapes; the same world is built in under one second and the
  window is ready about 3 s after the process starts.

Soak: `artifacts/evidence/soak.json`. The 512 m full-density world rendered continuously for 60 minutes (127,547 frames, average 35.4 FPS with the GPU still contended) and exited normally. Across 60 one-minute samples engine memory stayed between 107.9 and 108.5 MB, video memory stayed at 121.6 MB and the node count did not change; peak process memory was 330 MB. Frame rate was lower in the first two minutes while other tests were running. The soak renders with a panning camera only. It does not play the game, so it says nothing about leaks in gameplay code over a long session.

## 9. Known limitations and remaining backlog

Product limits in this build:

- Three biomes (forest, island, industrial), three game types, single-player only, worlds of 256 m or 512 m.
- The Game Director understands a fixed vocabulary. It is not an AI model.
- Assets are original compositions of primitive shapes. There is no audio, no character customisation and no key
  rebinding. Sector 17's industrial world looks sparse.
- One hostile type. Survival needs, construction, regional regeneration and multiplayer are not implemented.
- Native editor: single selection, drag-based tools without drawn axis handles, placement at the view centre.
- One runtime window at a time. One save slot per release (automatic on completion, F5 for a quick save).
- The in-game "playtest" status line in the top-right corner has low contrast.
- Windows only. The web layout adapts to phone widths, but the player is a desktop program.
- `scripts\dev.ps1` returns normally in a terminal; if its output is piped to another program it does not return
  until Quanta stops, because the server processes inherit the pipe.

Backlog, in suggested order:

1. Manual review pass (section 10) and fixes from it.
2. Benchmarks on an idle machine and on the intended recommended hardware; then decide on level-of-detail and
   draw-distance work.
3. Visual pass on the industrial biome and terrain materials (requires a catalogue version bump so that existing
   worlds stay reproducible).
4. Editor: axis handles, multi-select, click-to-place.
5. P1: survival attributes, construction module, regional regeneration (P101), more NPC types (P103).
6. Audio.
7. A real AI provider behind the existing typed-command boundary, with the deterministic provider kept as fallback.
8. Safe asset import (isolated validation) before enabling the import endpoint.
9. P1 multiplayer experiment (P102). Signed installer and update channel.
10. Independent security review.

## 10. Morning review checklist

Commands are run from the repository root in PowerShell.

1. `powershell -ExecutionPolicy Bypass -File scripts\dev.ps1` (add `-ApiPort 8781 -WebPort 3011` if it reports that
   a port is in use). The browser opens on the home page.
2. Create: type "a forest survival game at dusk with boats where I gather wood". Confirm that "boats" is called
   out as unsupported, then create the blueprint.
3. Game Studio: change the title, save, and press "Generate game". Watch the stage list, then "Play in Quanta".
4. In the game window: move with W A S D, look with the mouse, gather with E, open the inventory with Tab, craft,
   and complete the objectives. Press Esc and quit.
5. Back in the browser: World Studio, change lighting or elevation and apply. Use Undo in the project header, then
   Redo. Open the Game Director and try "set walk speed to 6", then something unsupported such as "add dragons".
6. Playtest tab: "Open native editor". Select an object, drag it with the Move tool (W), check "Saved - revision N",
   press Ctrl+Z, press Play, then Esc and Quit to return.
7. Regenerate, play the revised game, then Publish > "Publish locally".
8. Discover: find the game, then launch Afterlight, The Last Coast and Sector 17 in turn.
9. Settings: check the diagnostics and the reduced-motion setting.
10. `powershell -ExecutionPolicy Bypass -File scripts\stop.ps1`
11. Optional: `powershell -ExecutionPolicy Bypass -File scripts\test.ps1` (about 10 minutes, opens game windows).
12. Compare what you saw with `artifacts/evidence/screenshots/`. Those are captures of this application, taken by
    the tests: `web/1920`, `web/1280`, `web/mobile` (22 or 23 images each) and `native/` (editor and in-editor play).
    The handoff's concept images under `design/` are separate and are not evidence.

Please record anything in steps 2 to 9 that does not behave as described: none of those steps has been performed
by a person yet.

## 11. Evidence index

| File | Contents |
|---|---|
| `artifacts/evidence/summary.json` | Result and duration of each step of the final `test.ps1` run |
| `artifacts/evidence/environment.json` | Hardware, OS, tool versions, commit and clean-tree flag at the start of that run |
| `artifacts/evidence/pytest-output.txt`, `pytest-junit.xml` | Python suite output and per-test results |
| `artifacts/evidence/e2e-output.txt`, `e2e-results.json` | Browser test output and per-test results |
| `artifacts/evidence/web-typecheck-output.txt`, `e2e-typecheck-output.txt`, `web-build-output.txt` | Typecheck and build output |
| `artifacts/evidence/godot-unit-tests.json` | 30 runtime unit checks |
| `artifacts/evidence/playthroughs/` | Scripted playthrough logs for three fixtures and three showcase releases |
| `artifacts/evidence/input-probe-*.json` | Real key and mouse input checks in the interactive player |
| `artifacts/evidence/native-editor-selftest.json` | 21 native editor checks |
| `artifacts/evidence/integration-journey.json` | API-level create, generate, edit, undo, regenerate record with stage logs |
| `artifacts/evidence/clean-checkout.txt` | Setup, start, checks and stop from a fresh clone |
| `artifacts/evidence/benchmarks.json`, `soak.json` | Measurements described in section 8 |
| `artifacts/evidence/export.json` | Export file list, checksums and launch tests |
| `artifacts/evidence/screenshots/` | Actual application screenshots |

## 12. Kiln rebrand and launch-readiness pass (13 December 2026)

Branch `build/kiln`, from `fffd497`. Sections 1 to 11 above describe the Quanta build and are left as written; this
section records what changed since. Source: `docs/kiln/KILN_REBRAND_HANDOVER.md`. Tracker with the owner's
checklist: [LAUNCH_READINESS.md](LAUNCH_READINESS.md). Decisions D-029 to D-035.

### What changed

| Area | Change |
|---|---|
| Brand | Quanta became **Kiln (working name, not trademark-cleared)**. Kiln Studio, Kiln Play, Kiln Director, Kiln Check. New mark, lockups, `.ico` and app icon; Quanta art archived. No ® or ™. |
| Design system | Dusk tokens (`design/tokens/kiln.json`), Unbounded and Rubik self-hosted, 2 px borders, press edges, keycaps, quest cards, firing loader, solid toasts. |
| Web | Title-screen home (prompt console, first-run quest, world select, labelled voxel concept art), header plus studio hotbar on keys 1 to 6, shortcut sheet, every page restyled, copy from handover section 4, privacy, terms and licences drafts. |
| Native runtime | Dusk theme with bundled fonts, firing loader while loading, keycap interaction prompts, quest panel, pause and end screens; player settings (look sensitivity, invert look, field of view) saved per computer. |
| Kiln Studio | Dusk theme, X and Z move handles, click-to-place for catalogue assets. |
| Kiln Director | 110-case evaluation (`scripts/eval_director.py`), which found and fixed real defects: decimals dropped in edits, `1e9` read as 1, missing unsupported words. Optional hosted interpreter through Claude, off by default (D-033). |
| Distribution | `Kiln.exe` and `kiln-server.x86_64` with icon, product name and version resources; `Start Kiln.cmd` and `Stop Kiln.cmd`; the web app rebuilds itself when its source changed. |
| Data | Internal identifiers and the `QuantaPreAlpha` save folder unchanged. A save written by `fffd497` is a fixture and loads in the current runtime. |
| Bug fixed in passing | The API's native-build check looked for `QuantaPlayer.exe`, a name the export never produced. |

### Verification

| Check | Result |
|---|---|
| Full `scripts\test.ps1` on `aa0bb73` | Python suites 273 passed, 1 skipped (a symlink test this Windows account cannot run); web typecheck, test typecheck and production build pass; browser tests 18 of 18 against a throwaway real stack, including axe scans at 1920, 1280 and mobile |
| Runs before that | First run: one browser assertion still expected pre-rebrand copy. Second run: axe reported the hotbar's accessible names did not contain their visible text, the mobile menu label had changed, and a new file tripped the runtime's no-dynamic-load scan. All fixed in the product, not by loosening tests |
| Runtime unit checks inside Godot | 32 of 32 |
| Kiln Director evaluation | 110 of 110 (first run 97) |
| Brand acceptance (`tests/test_brand.py`) | 24 contrast pairs, no old colours or visible names, no trademark symbols, native theme equals tokens, fonts bundled with licences |
| Save from the pre-rebrand build | loads (`fixtures/saves/pre-kiln-afterlight.json`) |
| Export on `ce0ef82` | `Kiln.exe` (product name Kiln, version 0.1.0.0, Kiln icon): 32 unit checks, package validation and a complete scripted playthrough pass. The export test found that fonts were not packed and that release engine builds parse settings differently; both fixed. Linux server built, not launched |
| Clean checkout of `ce0ef82` | fresh clone, `setup.ps1` exit 0 in 200 s, start, health 200, unauthenticated request 401, three validated releases with the same content hashes as the main checkout, stop (`artifacts/evidence/clean-checkout.txt`) |
| Screenshots | `artifacts/evidence/screenshots/web/{1920,1280,mobile}` (22 to 23 each) and `native/` (editor and runtime, including Settings) |

### Not done, or not verifiable here

- **No real hosted-AI call.** The Claude adapter is tested with a fake client and the real SDK over an offline
  transport. The owner should try it once (LAUNCH_READINESS E7).
- **No person has used the Kiln build.** Same as before: probes send real input events, Kiln Check plays the
  objectives, axe scans the pages, but nobody has played or reviewed it by hand.
- **Performance not re-measured.** The rebrand changes the interface, not the renderer. The frame-rate baseline in
  section 8 still stands, with its caveats.
- **Not signed, not hosted, no accounts.** These need the company (LAUNCH_READINESS part E).
