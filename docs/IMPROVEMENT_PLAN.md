# Kiln AI: improvement plan

14 December 2026 · based on [REVIEW_2026-12-14.md](REVIEW_2026-12-14.md) (six code reviews plus a full test run on a
fresh clone). Finding IDs (ENG, API, WEB, RT, OPS, GD) refer to that document.

The plan is ordered so that each phase makes the next one safe: first make the checks trustworthy, then fix what is
wrong, then make the product honest and smooth, then grow the game. Phases 0 to 2 are implemented on this branch
straight after this plan; phase 3 starts here and continues; phase 4 needs owner decisions or outside resources.

Every item states where it lands and how it is checked. "Done" in the tracker means the check ran and passed, never
"compiles".

---

## Phase 0 — Make the gates trustworthy

Nothing else can be judged until the tests say something true. Today four Python tests are stale, the browser suite
reports one failure and skips everything else, the Godot unit tests can pass after a script error, and CI never runs
on a push.

| # | Change | Findings | Where | Check |
|---|---|---|---|---|
| 0.1 | Update the stale Python tests to the current blueprints and semantic codes; regenerate the licence list so it matches `LICENSES/added/` | ENG-11, test run | `tests/test_presets.py`, `tests/test_semantic.py`, `LICENSES/README.md` via `scripts/inventory.py --licences` | quick suite green |
| 0.2 | One relay helper for browser tests (load a page for the `kiln_session` cookie, send `X-Quanta-Client: web`); update the drifted copy and role assertions | WEB-1 | `apps/platform-web/tests/e2e/*.ts` | browser tests run past the journey and pass |
| 0.3 | Godot unit gate fails on `SCRIPT ERROR` or a case-count mismatch; a test runs `--mode=licences --out=` headless and checks the file | RT-1 | `tests/test_runtime.py`, `apps/game-runtime/tests/unit_tests.gd` | runtime suite green, licence file written |
| 0.4 | Godot-free tests no longer hidden by `-k` name matching: pytest markers; static runtime scans in their own file; `test_progress` Kiln Check test marked as needing Godot; `test_runtime` creates the evidence folder | OPS-3, OPS-4, OPS-12 | `tests/`, `pyproject.toml`, `ci.yml`, `scripts/test.ps1` | same tests run locally and in CI |
| 0.5 | CI on push to `main` and on pull requests, with concurrency; pinned Node on PATH; web built once; downloads cached; evidence uploaded on failure | OPS-2, OPS-6 | `.github/workflows/ci.yml` | a green run on GitHub |
| 0.6 | PowerShell 5.1 no longer aborts when a child writes to stderr (taskkill, Godot import, git) | OPS-1 | `scripts/stop.ps1`, `dev.ps1`, `setup.ps1`, `test.ps1`, `package.ps1` | scripts run under `powershell` 5.1 |
| 0.7 | One version source: the test also covers `export_presets.cfg` and every copy of the runtime version | OPS-7 | `tests/test_review_fixes.py` | test fails on any mismatch |
| 0.8 | The evidence privacy check scrubs first (or runs after the scrub), so it judges this run's files | OPS-12, test run | `tests/test_review_fixes.py`, `scripts/test.ps1` | passes with the repository inside the home folder |
| 0.9 | Find out why Kiln Studio's self-test placement check failed (`stash_01 at revision 5`) and fix the cause | test run | `apps/game-runtime/studio/studio.gd` | `test_studio.py` green twice in a row |

## Phase 1 — Fix what is wrong

Bugs that produce the wrong game, lose work, or answer with a 500.

**Description reader and Kiln Director** (`engine/quanta_engine/reading.py`, `director.py`, `presets.py`)

| # | Change | Findings |
|---|---|---|
| 1.1 | Negation stops at the first matched noun or at a preposition or conjunction ("no enemies in the forest" keeps the forest) | ENG-1 |
| 1.2 | Rename is detected before any other edit pattern; Director renames go through the same title cleaner; "and" inside a new title is not split | ENG-2, ENG-13 |
| 1.3 | "Faster" and "harder" edits about a hostile are refused instead of changing the player | ENG-3 |
| 1.4 | Peaceful, calm, walk and collect words route to the gentle exploration game; keepsake nouns (shells, flowers, offcuts) come from the content table and are never reported as unsupported; "flower", "quest", "cabin" removed from the unsupported lists | ENG-5, GD-4 |
| 1.5 | Hostile or peaceful wording is a dimension the gallery match must respect | ENG-6 |
| 1.6 | Bare "day"/"days" is not a lighting word; glued units ("2km", "512m") are read; ruled-out modifiers ("no hills") are reported or applied; decimal commas and over-long numbers are refused, not truncated | ENG-7, ENG-8, ENG-14 |
| 1.7 | Time limit estimated before quest steps are filtered; sentry objectives in order | ENG-15, ENG-16 |
| 1.8 | A Director request is one atomic batch: one revision, one undo, and the dry run checks exactly what will be applied | ENG-4, WEB-5 |

**Platform API** (`services/platform-api/quanta_api/`, `engine/quanta_engine/compiler.py`)

| # | Change | Findings |
|---|---|---|
| 1.9 | Job state changes are compare-and-set; a cancel can never be overwritten by the worker | API-1 |
| 1.10 | Job creation in one transaction with a partial unique index: one open build per revision | API-3 |
| 1.11 | The idempotency record is written in the same transaction as the revision it guards | API-4 |
| 1.12 | Malformed values answer 400, never 500 (huge integers, list or object where a string is expected) | API-5 |
| 1.13 | A damaged package folder is moved to quarantine and rebuilt; concurrent draft compiles reuse a verified result; draft errors are mapped | API-2, API-9, ENG-18 |
| 1.14 | No billed hosted read from the gallery match; Review re-reads only on arrival or on request | API-8, WEB-12 |
| 1.15 | Failed jobs send a short reason to the browser, not a traceback with home paths | API-15 |
| 1.16 | Launch check and process start under one lock; editor windows get the launching owner's token | API-14, API-7 |
| 1.17 | Export swaps folders atomically and reports "file in use" as such | API-10 |

**Runtime** (`apps/game-runtime/`)

| # | Change | Findings |
|---|---|---|
| 1.18 | "Keep exploring" keeps the game running; a rule-ended session says "ended", not "complete"; Retry availability is worked out when the end panel opens | RT-2, RT-3, RT-4 |
| 1.19 | Game pauses on focus loss | RT-6 |
| 1.20 | A failed setup frees the game node instead of erroring every frame | RT-10 |
| 1.21 | NPC slope limit uses the real slope | RT-11 |
| 1.22 | Save rotation checks rename results and never deletes the last good backup first | RT-15 |

## Phase 2 — Honest and smooth

The reviews praised honesty above everything else; these items close the places where it arrives late or slips.

| # | Change | Findings | Where |
|---|---|---|---|
| 2.1 | Errors inside dialogs are shown in the dialog (role=alert), not behind the backdrop | WEB-2 | `components/ui.tsx` and dialog callers |
| 2.2 | "Ready to play" only after Kiln Check passed; otherwise "Built, not checked in the runtime" | WEB-3 | `app/projects/[id]/game/page.tsx` |
| 2.3 | One shortcut list for the dialog and Options, with the true keys (Ctrl+Enter on Review) | WEB-4 | `components/Prefs.tsx`, `Shell.tsx`, `app/settings` |
| 2.4 | Fire-word pass: "Built / Not built yet / Build again" on project screens and in every error | WEB-6 | web components |
| 2.5 | One primary button per view: repeated Play buttons become secondary | WEB-7 | `GameCard.tsx`, Publish, Discover |
| 2.6 | New game registry load renews the session like every other call; storage access guarded; a global error page | WEB-8, WEB-9 | `lib/newgame.ts`, `Shell.tsx`, `Prefs.tsx`, `app/global-error.tsx` |
| 2.7 | Screen-reader politeness: the live description reading is not re-announced on every pause; toasts go through permanent live regions | WEB-10 | `newgame.tsx`, `ui.tsx` |
| 2.8 | Copy: no unmeasured "Under a minute"; plain words for the Director provider; "Planned:" on Coming pitches; capability notes stop naming other engines; promises that do not exist removed ("getting cold", "get past" when defeat is required) | WEB-13, WEB-14, GD-7, GD-8 | web, `content/` |
| 2.9 | Gameplay Studio tells the truth: "an object is destroyed" (not "a hostile is defeated"), unsupported timer event hidden, "use" objectives selectable with marker targets | GD-5 | `app/projects/[id]/gameplay/page.tsx`, `app.py` rule options |
| 2.10 | No degenerate games: a single-goal game ends on its final use step; gathered items are always needed; a semantic rule that every collected item is consumed or required; distinct industrial wood | GD-2, GD-10 | `director.py`, `semantic.py` |
| 2.11 | Order-aware supply and carry-weight checks; damage above zero when a defeat objective exists | ENG-9 | `semantic.py` |
| 2.12 | Kiln Check passes only with a margin a person could meet (time and health) | RT-12 | `autopilot.gd`, `jobs.py` |

## Phase 3 — More game, and words that change it

The largest product gap: seven buildable presets reduce to four errands, and typed words choose settings but never
content. These items turn the blueprint builder into data a person — or a hosted model — can fill.

| # | Change | Findings | Size |
|---|---|---|---|
| 3.1 | Genre content as schema-checked JSON (items, recipes, objective chain, labels, placement bands) read by the builder; one table per biome instead of eight | ENG-12, R-158 | L |
| 3.2 | Themes: a closed, catalogue-backed list per loop (what you collect, what you build, what guards it) that both readers fill and Review shows ("theme: shells, from 'shells'") | GD-1 | M |
| 3.3 | One engine function for world changes, used by the Director and World Studio (re-placement, time limit tied to lighting, content scaled to size) | ENG-10 | M |
| 3.4 | Rules v2: entity and kind conditions, win and fail actions, working `timer.completed` | GD-5/6 | M |
| 3.5 | Authoring for locks and keys, use steps, caches and the time limit (an `entity.update` command and inspectors) | GD-6 | M |
| 3.6 | Enemy patrols and a second archetype (turret or hazard zone) | GD-9, RT | M |
| 3.7 | Saves keyed by game, surviving republish, plus a 60-second autosave | RT-8, R-152 | M |
| 3.8 | Gallery restructure: duplicates merged or given a real hook; Coming presets in one row | GD-3 | S |
| 3.9 | Survival needs (warmth, hunger) and day/night with consequence, leading to a holdout mode | GD roadmap 9–10 | L |

## Phase 4 — Platform, and decisions for the owner

These need an owner decision, money, or outside resources, and are not started without them.

- **Hosted understanding by default** (API-6): typed exception handling, credential check at start, the model that
  actually answered reported, daily counter persisted, latency measured against the 12 s timeout. Needs paid calls to
  verify, so the owner must approve a budget.
- **Installer and signed player** (R-197, R-201), re-exported player tested on a second PC; the release tag `v0.1.0`.
- **Complete licence texts** (OPS-8): LGPL-3.0, GPL-3.0, MPL-1.1, the libraries inside sharp, `client-only`, Godot
  export templates — only from files that really came with the software.
- **Accessibility and input**: real crouch (RT-5), gamepad-complete interface (RT-7), toast log, reduce-flash, UI scale;
  measured layouts at 320 px and 1366×768.
- **Performance**: tree LOD, collider merging, shadow distance (RT-16), measured on target hardware.
- **Engineering hygiene**: ESLint (WEB-17), server-rendered 404s and page titles (WEB-15), nonce CSP by default
  (API-17), SQLite `synchronous=FULL` and `busy_timeout` (API-16), stored-response size and periodic sweeps (API-11).
- **Before any hosting or sharing**: accounts and per-owner tokens, moderation, a durable queue (R-224 to R-232,
  `docs/kiln/HOSTING_FOUNDATIONS.md`).
- **Git history**: `origin/main` still holds the old evidence files with this computer's host name and folder names.
  Rewriting public history is the owner's call.

Owner decisions that shape phases 3 and 4: who Kiln is for first; prompt-first or preset-first; whether export stays
in the alpha; content or understanding first; the catalogue's art style; trademark, company and legal review.

---

## Tracker

Status is updated as each item lands. Every "Done" names the check that ran.

| Phase | Status |
|---|---|
| 0 — Gates | Done, except 0.5's green run on GitHub (needs a push and a CI run) |
| 1 — Correctness | Done |
| 2 — Honest and smooth | Done, with the gaps listed below |
| 3 — Content | Done: 3.1, 3.3, 3.4, 3.5, 3.6, 3.7 and 3.8 in full; 3.2 and 3.9 scoped (see their rows). Checks for part 2: quick suite 505 tests, 502 passed and 1 skipped in the full run, and the 2 that failed there (an API test and two eval cases that still expected hunger to be refused) passed after their expectations were updated; Godot runtime and Studio files 44 of 44; browser suite with `tsc` and `next build` clean, 43 of 44 in the full run and the screens test 6 of 6 on its own after it was made to wait for entry animations before measuring contrast |
| 4 — Platform | In progress: built without the owner (rows below), then on 2026-12-14 the owner's go-ahead for lint, installer and signing, accounts (adults only) and the git history; the hosted-AI budget and the second-PC test stay with the owner |

Checks behind "Done" (all run on 14 December 2026 on this branch):

- Quick suite `pytest -m "not godot"` on the final code: 439 passed, 1 skipped, 0 failed.
- Browser suite (Playwright, production build) on the final code: 42 of 42 passed, with `tsc` for the app and the
  tests and `next build` clean.
- Godot: the unit gate (including new cases for Keep exploring, the "ended" panel, Retry and save rotation), the six
  scripted playthroughs, two single-goal games and the Kiln Check margin test: 10 passed. `test_studio.py`: 5 passed,
  twice in a row (0.9).
- `scripts/inventory.py --check` and `--licences --check`: up to date.

| # | Status | Check, and notes |
|---|---|---|
| 0.1–0.4, 0.6–0.8 | Done | quick suite; runtime gate fails on `SCRIPT ERROR` and on a case-count mismatch |
| 0.5 | Written | `ci.yml` rewritten; a green run needs the branch pushed and CI to run on GitHub |
| 0.9 | Done | the self-test waits while Studio is busy and picks a clear spot; `test_studio.py` green twice |
| 1.1–1.7 | Done | `tests/test_reading_fixes.py` (16), Director eval, newcomer eval 0.95 (2 misses, both from before). Differences from the plan: "collect" is not a gentle word (it chose a gentle game for scavenging requests); the clock is sized from the whole route; sentries are relabelled in route order, entity ids unchanged |
| 1.8 | Done | `POST /projects/{id}/director/apply`: all commands or none, one revision, one undo; `tests/test_honesty.py` |
| 1.9–1.17 | Done | `tests/test_api_concurrency.py`, `test_hosted_ai.py`, `test_export_game.py` |
| 1.18–1.22 | Done | Godot unit gate (new cases); slope limit not covered by its own case |
| 2.1 | Done | toasts move into an open dialog; browser suite |
| 2.2 | Done | the build toast and panel say "not checked" when Kiln Check did not run |
| 2.3 | Done | one `FixedShortcutRows` list for the dialog and Options; Ctrl+Enter on Review |
| 2.4 | Done | status badges say Built / Not built yet; errors say "build again". The primary button keeps its name, "Fire it" |
| 2.5 | Done | card Play buttons are plain; on Publish only the current build's Play is primary |
| 2.6 | Done | registry load renews the session; storage guarded; `app/global-error.tsx` |
| 2.7 | Done | the description reading announces only its one-line verdict; toasts read out through two live regions that are always on the page |
| 2.8 | Done | no "Under a minute"; plain Director badges; "Planned:" pitches; no "cold" or "get past"; capability notes no longer recommend other engines |
| 2.9 | Done | "an object is destroyed"; timer events not offered (`test_honesty.py`); "use" objectives with marker targets |
| 2.10 | Done, with gaps | single-goal games end on their use step (Godot test); a new `item.unused` warning; a game with one goal now leaves out items nothing needs and the pickups that give them (`test_blueprints.py`). Only the three loop sets named here changed (72 of 1,008 compared builds). Still open: distinct industrial wood, wood from caches without a tool, use steps that consume their item |
| 3.1 | Done | genre and biome content in `content/blueprints/` (four genre tables, one biome table), schema- and cross-reference-checked (`blueprints.py`, `tests/test_blueprints.py`). The table builder gave byte-identical games to the old code for 1,008 settings combinations (3 biomes × 2 sizes × 2 lightings × 2 seeds × 3 genres × loop, hostile and gentle variants) before the 2.10 change |
| 3.2 | Done, scoped | `content/blueprints/themes.json` (schema `blueprint-themes`): what the gentle walk collects (shells, flowers, offcuts) and what guards a game with combat (drones, turrets). Both readers pick only from it (the hosted model's answer has two closed enums), the builder applies it, and Review says it back ("Theme: sea shells, from 'shells'") only when the game uses it. Next to New game choices a theme counts only where the choices use it. No "what you build" theme: there is no building yet. `tests/test_themes.py` |
| 3.3 | Done | `director.change_world`, used by `world.configure` and World Studio: a size change re-places content, leaving dusk drops the clock, entering dusk adds the genre's clock (never for the gentle walk); `tests/test_world_change.py` |
| 3.4 | Done | runtime 0.1.2: timers (`seconds`), `entity_is` / `entity_kind_is`, `win_session` / `fail_session`. Games declare the lowest runtime they need, so generated games still say 0.1.1; the loader refuses v2 rules behind an older version. `tests/test_rules_v2.py`, 6 Godot unit cases, 2 loader tests, Gameplay Studio options |
| 3.5 | Done | `entity.update` (what a thing gives and needs, optional caches, health, use steps; its kind cannot change) and `session.configure` (the time limit); "Things in the world" and "Time limit" panels in Gameplay Studio. `tests/test_authoring_v2.py`, browser test. Not yet in Kiln Studio |
| 3.6 | Done | the sentry drone patrols its post (`patrol_radius_m`, `builtin.sentry_patrol`); big scavenging maps add a sentry turret (`builtin.sentry_turret`) that fires from 14 m after a wind-up that cover avoids. Reach above 4 m or a patrol needs runtime 0.1.2; `builtin.sentry` is unchanged so saved games keep loading. Fixed on the way: the runtime clamped every reach to 4 m. Godot tests: patrol loop, a turret hit and a dodge, a big scavenging game won by Kiln Check, an older declared runtime refused |
| 3.7 | Done | one save folder per game and player (`saves/games/<game>/<player>`, an older per-version save is copied over once); the runtime carries progress over from an earlier release of the same game and leaves out what it no longer has; a quiet save every 60 s of play. Godot unit cases, a republish playthrough (`test_runtime.py`), `tests/test_saves.py`. Exported games key saves by game too |
| 3.8 | Done | buildable presets get full cards; the five that can't be built share one compact "Not built yet" row. No two launch presets build the same objectives, items and rules (`tests/test_presets.py`); a stronger hook for the near pairs waits on 3.2 |
| 3.9 | Done, scoped | survival needs as an experimental option: a survival game whose description asks for hunger or cold gets hunger and warmth (`gameplay/survival.gd`), berry bushes and fires, and health loss while a bar is empty. The cold comes sooner when overcast and at dusk; that is the only day/night consequence. Not built: a day/night cycle, thirst (refused), and the holdout mode. `tests/test_needs.py`, Godot unit and scene tests, a dusk survival game with needs won by Kiln Check |
| 2.11 | Done | order-aware supply, carry judged per moment, `combat.no_damage`; `test_honesty.py` |
| 2.12 | Done | Kiln Check needs 25% of the clock and 20% of health left; Godot margin test, six showcases still pass |
| WEB-12 | Done | after the first read, Review re-reads quietly; only the button asks again |
| 4 hygiene | Done (lint: see "4 lint") | API-16: `synchronous=FULL`, a 5 s `busy_timeout`, a database written by a newer Kiln is refused with the way back. API-11: finished idempotent requests are swept about hourly while Kiln runs, and stored answers over 16 KB are kept compressed (replays are byte-for-byte the same answer). WEB-15: an unknown project answers HTTP 404 from the server (its own "This project doesn't exist" page), project tabs get their title from the server, 404 pages have an h1. API-17: the nonce CSP is the default (`QUANTA_CSP_NONCE=0` turns it off) and a browser test checks it; the cookie-less relay test already existed. WEB-17: no stray key listeners or unused components were left; the package description says Kiln. ESLint is not added: it needs about a hundred new npm packages and their licences, which is the owner's call. `tests/test_platform_hygiene.py` |
| 4 hosted | Done, not verified against the service | API-6: only the SDK's own errors count as "could not be reached"; any other exception is a Kiln defect, logged as one, said as one, and not counted against the day. A missing credential is reported at start without a call. The model that really answered is reported next to the one asked for. The daily count is kept on disk across restarts. Recent call times are shown against the 12 s timeout. All tested with a fake client: no paid call was made, so how the real service behaves is still unmeasured |
| 4 licences | Partly | GPL-3.0 and LGPL-3.0 added to `LICENSES/added/`, copied unchanged from the copies Git for Windows installs on this computer, each with a `Source:` line; the collector now accepts that line before a standard text. Still missing, because no file on this computer holds them: MPL-1.1, the notices and source offer for the libraries inside sharp, `client-only`, the Godot export templates (not installed), uv, and the bundled-component texts of three Python wheels |
| 4 input | Done | RT-5: crouching lowers the body (1.8 m to 1.15 m), and letting go under a low ceiling keeps the player crouched instead of pushing them through it. RT-7: the inventory focuses the first recipe that can be made, so a gamepad crafts with the D-pad and A, and focus stays on that recipe after crafting; B closes the inventory and steps back through pause sub-menus before resuming (Esc does the same in sub-menus); the controls legend and the action prompt switch to gamepad buttons when a pad is used and back on a key; the last 40 messages can be read again from pause > Recent messages; new settings "Reduce flashing" and "Interface size" (80-150%, scales menus and the HUD, not the 3D view), saved with the others. Godot unit tests check each, including that every button the HUD names is the one really bound |
| 4 layouts | Done | the walk through every route (render, no horizontal overflow, axe WCAG 2.1 AA, screenshot) now also runs at 1366x768 and at 320 px wide, the narrowest width WCAG reflow asks for. 1366x768 passed as it was; at 320 px the Options page scrolled sideways (its single column could not shrink below the storage table), fixed with `minmax(0, 1fr)`; every route then passed at 320 px and 390 px |
| 4 performance | Done, measured on this PC only | RT-16: tall props switch to a version with fewer sides past 96 m (to the chunk centre), with no shadow on balanced quality where shadows end at 90 m anyway (high keeps them); prop colliders are shapes of one body per 32 m cell instead of one node per part. Shadow distances are unchanged. `scripts/benchmark.py --seconds 20`, one run before and one after, no other GPU load: the 512 m full-density forest went from 98.8 to 122.8 fps average on balanced (1% low 78.8 to 101.0), 140.4 to 167.3 on low and 65.9 to 79.7 on high, with nodes 7,897 to 1,382, primitives 2.21 M to 1.06 M (balanced) and peak memory 338 to 326 MB. The three showcases moved 3-10%, which one run each cannot tell from noise. Integrated graphics and other PCs are still unmeasured |
| 4 lint | Done, with oxlint instead of ESLint | ESLint's TypeScript parser (typescript-eslint, used by eslint-config-next) requires TypeScript below 6.1 and cannot read this project's TypeScript 7, so oxlint 1.98.0 (MIT; 2 npm packages, versus about a hundred) is used with its eslint, typescript, react, jsx-a11y, nextjs, import and unicorn rules (`apps/platform-web/.oxlintrc.json`). Findings fixed: internal `<a>` links became `next/link`, two unused imports went; three deliberate exceptions are commented where they are. `npm run lint` and `scripts\test.ps1` (step web-lint) fail on any finding |
| 4 installer | Done, unsigned | `scripts\installer.ps1` builds `build\installer\Kiln-Setup-<version>-<commit>.exe` (Inno Setup 6.7.4, pinned with checksum and publisher signature check, installed portable under `.tools`): committed files plus a player exported from the same commit, per-user install without administrator rights, Start menu entries, an uninstaller that stops Kiln and keeps the data folder. `scripts\sign.ps1` signs with a certificate from the store or a .pfx (password from the environment only); tested with a throwaway self-made certificate (player, Setup and uninstaller all carried it), then deleted. A second `scripts\export.ps1` run used to fail two save checks on the previous run's saves, and the installer reused a player whose launch tests had failed; both fixed after `v0.1.0-rc.1` (the rc.1 installer was built from a fresh export: 90 of 90 unit checks). `v0.1.0-rc.1` failed its first start when started from Setup's last page (os error 448: programs started from Setup inherit RedirectionGuard, which blocks uv's Python folder link) and left Python caches behind on uninstall; both fixed on 2026-12-15 and tested from a fresh install started by Setup, through all downloads to a running Kiln, a restart, and an uninstall that left nothing but the data folder. Before that, only a silent install and uninstall had been tested on this PC: all committed files byte-identical, nothing left behind, no registry entry left. No certificate was bought, so releases are unsigned. `tests/test_installer.py` |
| 4 licences, part 2 | Done, except three SBOM texts | MPL-1.1, the sharp/libvips notices with each library's licence at the bundled version, how to get the LGPL sources, `client-only` (no licence file was ever published; its full content is quoted), uv, and the Godot export templates' own notices (written by the exported player). Left: component texts for jiter, pydantic-core and rpds-py, which need further downloads |
| 4 accounts | Step 1 built, off by default | OpenID Connect sign-in (code flow, PKCE, state and nonce, ID token checks), server-side sessions stored as hashes, CSRF header on every change, accounts for adults only (an account does nothing until its holder confirms they are 18 or older), per-user ownership through the existing store checks. `QUANTA_AUTH=oidc` turns it on; hosting steps 2 to 4, the web app's sign-in screens and a provider are not done. `tests/test_accounts.py` against a fake provider; `docs/kiln/HOSTING_FOUNDATIONS.md` |
| 4 history | Done | All branches and the `pre-cleanup-2026-12-14` tag rewritten: the ten generated evidence files that held this computer's host name and folder names are gone from every commit, and one line of a review doc was redacted. Authors, dates and messages unchanged. GitHub may keep the old commits reachable by their old ids until it collects them |
