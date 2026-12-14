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
| 0 — Gates | In progress |
| 1 — Correctness | Not started |
| 2 — Honest and smooth | Not started |
| 3 — Content | Not started |
| 4 — Platform | Needs owner |
