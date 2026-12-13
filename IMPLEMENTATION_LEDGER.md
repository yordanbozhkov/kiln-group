# Implementation ledger

One entry per phase of `IMPLEMENTATION_PLAN.md`. Status is one of: pass, partial, blocked, not started.
"Pass" means the gate was met and the evidence listed exists in this repository. Evidence paths are relative to
the repository root. The final verification run is recorded in `artifacts/evidence/summary.json` and
`artifacts/evidence/environment.json`; the numbers quoted below are from that run.

Commits (branch `build/pre-alpha`):

| Commit | Contents |
|---|---|
| `3f83250` | Handoff baseline and pinned toolchain manifest |
| `4a92366` | E01 to E05: toolchain, contracts, world generation, compiler, runtime vertical slice |
| `bf93a97` | E02 to E06: typed commands, director, API, job pipeline, launch bridge, Python suites |
| `54f3ad9` | E07 to E11: web app, studios, Discover, Library, dev and stop scripts |
| `32fc200` | E12, E17: native editor, browser suite, accessibility fixes, test script, documents |
| `debc0bd` | E20: exports, benchmark tooling, world-load fix |
| `a275f70` | Clean-checkout and export evidence, this ledger |
| `3bc541f` | Input probe mode and its tests |
| `2c43230` | Benchmark and soak evidence. **This is the commit the final `scripts\test.ps1` run verified** (223 passed and 1 skipped in pytest, 18 of 18 browser tests, typechecks and build) |
| later commits | Evidence, ledger and build report (see `BUILD_REPORT.md` for the exact final commit) |

Standard commands used throughout:

```
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1      install toolchain and dependencies, seed showcases
powershell -ExecutionPolicy Bypass -File scripts\test.ps1       all automated checks -> artifacts\evidence\
.venv\Scripts\python.exe -m pytest tests\<file>                 one Python suite
.venv\Scripts\python.exe scripts\benchmark.py                   measurements -> artifacts\evidence\benchmarks.json
powershell -ExecutionPolicy Bypass -File scripts\export.ps1     standalone exports -> build\, artifacts\evidence\export.json
```

---

## E01 Environment, repository, pinned dependencies, scripts: pass

- **Done.** Inspected the machine (Windows 11, Ryzen 5 3500U, 5.9 GB RAM, Radeon Vega 8). Initialised Git on a
  dedicated branch. Pinned Godot 4.7.2, Node.js 26.15.0, uv 0.13.15 and Python 3.13 in `toolchain.json` with
  checksums; everything installs into `.tools\` with no administrator rights. Lockfiles: `uv.lock`,
  `apps/platform-web/package-lock.json`. Scripts: `setup.ps1`, `dev.ps1`, `stop.ps1`, `test.ps1`, `export.ps1`.
- **Result.** `setup.ps1` was run again from a fresh `git clone` into an empty folder, followed by start, health
  check and stop. Output: `artifacts/evidence/clean-checkout.txt`.
- **Evidence.** `artifacts/evidence/environment.json`, `artifacts/evidence/clean-checkout.txt`, `toolchain.json`.
- **Deviations.** Godot 4.7.2 rather than 4.8.0 (D-001). Ports 8765 and 3000 were occupied on the build machine by
  an unrelated program, so development runs used other ports (D-024).

## E02 Schemas, fixtures, semantic validation, revision store: pass

- **Done.** JSON Schema 2020-12 contracts validated in Python and by a schema interpreter inside the runtime.
  Semantic validator (references, module dependencies, supply and capacity, reachability, rule loops, bounds).
  SQLite store with append-only revisions, optimistic concurrency and idempotency keys.
- **Result.** `tests/test_contracts.py`, `tests/test_semantic.py`, `tests/test_commands.py` pass, including the
  negative cases (unknown fields, script fields, unsafe paths, unsupported sizes) and the revision-conflict tests in
  `tests/test_api.py`.
- **Evidence.** `artifacts/evidence/pytest-junit.xml`.
- **Deviations.** `contracts/authoring-command.schema.json` was tightened (D-007).

## E03 Godot engine lab, terrain, controller: pass

- **Done.** Godot project with a heightfield terrain, first-person controller (walk, sprint, jump, crouch),
  interaction ray, lighting presets, MultiMesh props with collision.
- **Result.** The runtime launches natively and headless; the scripted player walks the terrain and interacts.
- **Evidence.** `artifacts/evidence/playthroughs/*.json`, `artifacts/evidence/screenshots/native/`,
  `artifacts/evidence/benchmarks.json` (baseline for this machine only).

## E04 Compiler, package loader, local storage: pass

- **Done.** Compiler writes a data-only package (manifest with per-file SHA-256 and sizes, game spec, world, terrain
  heights, instances, prefabs, provenance) into a content-addressed folder. The verifier exists twice: Python
  (compiler side) and GDScript (runtime side).
- **Result.** `tests/test_compiler.py` and the rejection tests in `tests/test_runtime.py` pass: tampered file,
  extra file, missing file, size mismatch, malformed manifest, unsupported runtime version, path traversal,
  disallowed file type, schema-invalid and semantically invalid specs with correct hashes. A rejected package
  never reaches gameplay. One test is skipped on this machine: the symlink test, because the Windows account
  cannot create symlinks.
- **Evidence.** `artifacts/evidence/pytest-junit.xml`.

## E05 Runtime objective loop, inventory, gathering, save and load: pass

- **Done.** Session with modules assembled from data (movement, interaction, inventory, gathering, loot, crafting,
  attributes, combat, objectives, rules). Objectives complete from state. Saves are atomic, keep a backup and are
  scoped to a release.
- **Result.** 30 runtime unit checks pass. The scripted player completes the full objective chain of all three
  fixtures and all three showcase releases in the real runtime. A separate input probe (`--mode=inputtest`) drives
  the interactive player with real key and mouse events: walk, sprint, strafe, jump, crouch, mouse look,
  inventory, pause and gather all behave as a player would see them (11 checks, two games).
- **Evidence.** `artifacts/evidence/godot-unit-tests.json`, `artifacts/evidence/playthroughs/`,
  `artifacts/evidence/input-probe-*.json`.

## E06 Thin web shell, API, project, blueprint, generate, launch: pass

- **Done.** FastAPI service on loopback, durable job pipeline with real stages, launch bridge that starts the
  pinned runtime with an argument list, timeout and output limit. Next.js app with a same-origin relay.
- **Result.** `tests/test_integration.py` passes: create, generate, Game Check, publish, launch, edit, undo,
  regenerate. The browser journey test does the same through the UI, including starting and stopping the real
  player window.
- **Evidence.** `artifacts/evidence/integration-journey.json`, `artifacts/evidence/e2e-results.json`.

## E07 Crafting, loot, combat, attributes, rules: pass

- **Done.** Atomic crafting, loot containers, melee combat with range and cooldown, health with a single death
  event, bounded rule engine (per-tick budget, depth limit, once-rules).
- **Result.** Unit checks cover atomicity, idempotent duplicate requests, single-winner pickup, rule bounds and
  self-triggering rules. Every biome and game-type combination builds a valid blueprint (`tests/test_director.py`).
- **Evidence.** `artifacts/evidence/godot-unit-tests.json`.
- **Limitation.** Combat has one hostile type (a sentry) and no showcase objective requires defeating it.

## E08 Three showcase releases: pass

- **Done.** Afterlight (forest survival, dusk), The Last Coast (island exploration, 512 m), Sector 17 (industrial
  scavenging, overcast) as data files in `content/showcases/`, seeded through the normal job pipeline.
- **Result.** One runtime executable plays all three; each has a different objective chain. A source scan test
  fails if any runtime or engine file mentions a showcase id.
- **Evidence.** `artifacts/evidence/playthroughs/showcase_*.json`, `tests/test_runtime.py::test_no_game_specific_branches_in_runtime_or_engine`.

## E09 Brand, design system, homepage, dashboard: pass

- **Done.** Tokens from `design/tokens` as CSS variables; self-hosted Geist and Space Grotesk; supplied Quanta
  vectors; home page with a real runtime capture; shell with navigation and search.
- **Result.** 21 routes render at 1920x1080, 1280x720 and 390x844 with no console errors, no horizontal overflow
  and no serious or critical axe findings.
- **Evidence.** `artifacts/evidence/screenshots/web/`.

## E10 Game Studio job experience: pass

- **Done.** Imagine, Define, Configure, Generate, Play steps. Real stage list with timings, cancellation, retry,
  failure reasons, conflict dialog.
- **Result.** Browser tests: cancellation never shows unfinished stages as complete and offers a retry; an edit
  from another window produces the conflict dialog instead of overwriting.
- **Evidence.** `artifacts/evidence/e2e-results.json`, `tests/test_api.py` job tests.

## E11 Game Director command tools: pass

- **Done.** Deterministic provider that turns supported phrases into typed command proposals with before and after
  values; approval required; unsupported and conflicting requests are named.
- **Result.** `tests/test_director.py` passes. The provider is labelled "not AI" in the API, the web app and the
  native editor.
- **Evidence.** `artifacts/evidence/screenshots/web/*/22-game-director-proposal.png`,
  `artifacts/evidence/screenshots/native/native-editor-04-director.png`.

## E12 Native editor: pass

- **Done.** `apps/game-runtime/studio/studio.gd`: scene list, viewport picking, move, rotate and scale tools,
  inspector, asset placement, delete, validate, Game Director, play-in-editor, save state, undo and redo.
- **Result.** `tests/test_studio.py` starts the real API on a loopback port and the real editor, which runs 21
  checks through its own UI code; the test then verifies the server-side revision history independently. A second
  test confirms the editor refuses a non-loopback API address, a wrong token and a tampered draft package.
- **Evidence.** `artifacts/evidence/native-editor-selftest.json`, `artifacts/evidence/screenshots/native/` (1280x720).
- **Limitations.** Single selection only. Tools work by dragging the object; there are no drawn axis handles.
  New objects are placed where the centre of the view meets the ground. No human has driven the editor by hand in
  this build: the self-test calls the same functions the mouse and keyboard handlers call.

## E13 World Studio: pass

- **Done.** Biome, size, lighting, seed, elevation and vegetation density with a real generated preview map;
  apply creates a revision and re-places authored objects if the terrain change requires it (D-017).
- **Result.** API tests for preview and apply; the browser journey changes elevation and lighting, regenerates and
  publishes the revised game.
- **Evidence.** `artifacts/evidence/screenshots/web/*/10-world-studio.png`.

## E14 Gameplay Studio: pass

- **Done.** Module enable, disable and configure from contract-derived fields; ordered objectives editor; typed
  rules editor.
- **Result.** Browser test: a rule is added and undone; disabling a module that others depend on is refused with
  the reason and nothing changes.
- **Evidence.** `artifacts/evidence/screenshots/web/*/11-gameplay-studio.png`.

## E15 Asset Studio: pass (import explicitly unavailable)

- **Done.** Built-in catalogue of 19 original primitive-composed assets with provenance, search and placement.
- **Result.** `tests/test_api.py::test_assets_have_provenance_and_import_is_disabled` passes.
- **Deviation.** External import is disabled and returns 501 (D-011).

## E16 Discover, Play, Library, local releases: pass

- **Done.** Discover lists actual local releases with search and filters; game page; Library; launch through the
  bridge; builds table per project.
- **Result.** Browser journey publishes, finds the game in Discover, adds it to the Library and launches it. A
  tampered installed package is refused before launch.
- **Evidence.** `artifacts/evidence/e2e-results.json`.

## E17 Hardening, UX and accessibility: partial

- **Done.** Negative tests for authorisation, ownership, origin, host, body limits, traversal and schema limits.
  Content-Security-Policy and security headers. Automated axe checks, keyboard focus-trap test, reduced-motion
  setting test, responsive checks.
- **Result.** All automated checks pass.
- **Why partial.** No manual audit was done: no screen-reader pass, no human keyboard walkthrough of every screen,
  no colour-contrast review beyond axe.

## E18 P1 survival, construction, NPC, character, audio, regions: partial

- **Done.** One experimental NPC type with chase and melee. Survival and construction are listed as planned and
  cannot be enabled. Character Studio and Sound Studio are explicit "planned" pages. No regional regeneration.
- **Next.** Hunger and stamina attributes, a placement module, region-scoped regeneration.

## E19 P1 private multiplayer experiment: not started

- The contract accepts only offline single-player; LAN and online modes are rejected by validation with a clear
  message. No networking code exists.

## E20 Benchmarks, exports, packaging: partial

- **Done.** `scripts/benchmark.py` measures generation, launch, frame rate and memory. `scripts/export.ps1`
  produces a Windows x64 build and a Linux x64 server build from the pinned export templates.
- **Result.** The exported Windows executable passes its 30 unit checks, validates an installed release and
  completes a scripted playthrough. The Linux build was produced but could not be started on this machine.
  A world-load problem found by the benchmark was fixed (a 512 m full-density world took about 46 s to load; now
  under 1 s).
- **Why partial.** Measurements are from one low-end laptop and are not a pass against recommended-hardware targets
  (D-026), and another program was using the GPU while they were taken (D-027). See `BUILD_REPORT.md` section 8.
- **Next.** Re-run `scripts\benchmark.py` on an idle machine and on the intended recommended hardware.
- **Evidence.** `artifacts/evidence/benchmarks.json`, `artifacts/evidence/export.json`, `artifacts/evidence/soak.json` if present.

## K1 Kiln rebrand and launch-readiness pass (13 December 2026): done, see BUILD_REPORT section 12

- **Scope.** `docs/kiln/KILN_REBRAND_HANDOVER.md` phases 1 and 2, plus depth for a provisional launch. Branch
  `build/kiln` from `fffd497`. Each step is a separate commit:
  `94de1ef` web rebrand, `fe87dc1` native rebrand, `7af04aa` services, scripts, tests and executable names,
  `d60d73d` optional hosted interpreter, `409373d` Director evaluation, `50feb2a` Kiln Studio handles and
  click-to-place, `4f90f0b` first-run quest and brand tests, `a35dab9` docs and launchers, `29a8c6a` player settings.
- **Results.** Director evaluation first run 97/110: three real defects (decimals dropped in edits, `1e9` read as 1,
  unsupported words missing), fixed; six case expectations were mine and wrong, corrected; now 110/110. The first
  full run after the rebrand failed one browser assertion that still expected the pre-rebrand unsupported copy;
  the assertion was updated to the new visible text.
- **Deviations.** Card Play buttons use fire on grids (D-035). Internal identifiers and the save folder keep the
  Quanta names (D-029).
- **Evidence.** `artifacts/evidence/director-eval.md`, `tests/test_brand.py`, `fixtures/saves/pre-kiln-afterlight.json`,
  `artifacts/evidence/screenshots/` (web and native), `artifacts/evidence/summary.json`.

## K2 Starter pack: brand assets, New game, game-style sections (13 December 2026): done, see BUILD_REPORT section 13

- **Scope.** `docs/kiln/KILN_NEXT_STEPS_HANDOVER.md` steps 1 to 5 and specs 01 to 04. Branch `build/kiln` from
  `7dedf20`. One commit per step: `6056858` brand assets, `4e9aa42` capability registry and presets, `4030f60` art by
  id, `55feda9` New game on the web, `5b084b5` New game in Kiln Studio, `5d59083` builder progress on the API,
  `c9c78a8` game-style sections on the web, then the verification and documents commit.
- **Results.** `scripts\test.ps1`: 346 Python tests passed and 1 skipped, typechecks and build pass, 40 of 40 browser
  tests. Export: `Kiln.exe` passes 33 unit checks, validation and a scripted playthrough.
- **Deviations.** Registry seed corrected for this repository (D-043); seven gallery pitches rewritten (D-044); MSDF
  fonts not enabled in the runtime (D-038); no WebP or AVIF covers (D-052); delete wording, edition actions and the
  silent sound hooks follow what the product really does (D-069, D-072, D-076); the Step 4 screens are web only.
- **Evidence.** `artifacts/evidence/summary.json`, `export.json`, `native-new-game-selftest.json`,
  `new-game-data-output.txt`, `capability-verification.md`, `screenshots/`, `tests/test_presets.py`,
  `tests/test_progress.py`, `apps/platform-web/tests/e2e/newgame.spec.ts` and `gameui.spec.ts`.
