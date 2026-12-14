# Handover: finishing the response to the first review wave

Written 14 December 2026 for whoever continues this work (the owner intends to continue in Codex). It assumes no
memory of the earlier sessions. Read sections 1 to 4 before changing anything.

"Kiln" is a working name for a local pre-alpha (formerly "Quanta"). Nothing in this repository is production-ready
and nothing here claims to be.

## 1. The task you are finishing

The owner's instruction, word for word:

> Execute ALL required changes and improvements following the first wave of reviews. Do not stop until everything we
> found from the reviews is implemented and the product is upgraded as a result of the review insights.

"The reviews" are the twenty reports and the insights report in `docs/kiln/reviews/2026-12-13/`. Every finding has a
row in `docs/kiln/reviews/2026-12-13/RESPONSE.md` (248 rows, R-001 to R-248). **All 242 open rows still say "Open"
in that file.** The outcomes are known and written down in `docs/kiln/handover/status/` but have not been merged
into the file. Merging them is step 7 below.

The work was split between a coordinator and five helpers. All five have stopped. Their hand-backs are in
`docs/kiln/handover/status/`:

| File | Covers | Verified by the coordinator |
|---|---|---|
| `coordinator-api-understanding-export.txt` | API and data, description reading, Kiln Director, export, launcher, repository, security, hosting, docs, owner rows | Yes, by tests named in each row, except rows marked "(verify)" or "NOT DONE YET" |
| `web-a-newgame-home-docs.txt` | New game, Review, home, Discover, game page, Docs, legal pages | Type check and build only. Never seen in a browser |
| `web-b-shell-a11y-relay.txt` | Shell, studios, shortcuts, accessibility, relay security, Publish and export UI | Type check and build only. Never seen in a browser |
| (missing) `game-content-runtime.txt` | Game content, play, sound, runtime rows | Never written: see section 5 |
| `decisions-draft.txt` | Draft rows D-078 to D-098 for `DECISIONS.md` | Not yet added to `DECISIONS.md` |
| `web-brief-common.md` | The rules and API notes the web helpers worked from | Reference only |

The licence helper's work is committed and verified (`fd364c6`); its outcomes are in the coordinator's file under
R-209, R-210 and R-222.

## 2. Rules that still apply (from the owner; do not relax them)

Scope and safety:

- No destructive changes, system-wide security changes, credential harvesting, paid API calls, live billing, public
  deployment or publication. Install ordinary dependencies only within granted permissions.
- Work only in this repository (`quanta-anthropic/quanta-handoff`). Do not touch the sibling `quanta-openai` folder.
- Another Kiln/Quanta build may be running on this computer on ports **8765 and 3000** and may be using the GPU.
  Never stop it. Use other ports for anything you start: API **8781**, web **3011**
  (`scripts\dev.ps1 -ApiPort 8781 -WebPort 3011`). The test script uses 8791 and 3111.
- Stop only processes you started yourself, by process id.
- Loopback only; a random token per start, never committed; owner checks on every action; packages are data only
  and are validated by the compiler and again by the runtime; external import stays disabled; child processes only
  from approved executables with argument lists, time limits and no shell; no telemetry; secrets outside the
  repository; logs redacted.
- Never put personal data (for example the text of a description) in a URL.

Honesty:

- Never claim something works that was not run. "Compiles" is not "works".
- No invented numbers: no fake player statistics, no fake percentages, no frame-rate claims (the GPU is shared).
- Do not claim binaries exist if the export failed. Do not claim production readiness.
- Never claim general natural-language understanding from keyword matching. The reader is keyword matching and the
  product says so.
- No game-specific code branches by showcase id (a test scans for it).
- Every placeholder picture keeps its "Concept art" tag. Planned features are shown locked, labelled "Coming", with
  no dates.
- The trademark is not cleared: no (R) or TM marks.

Rebrand rules (`docs/kiln/KILN_REBRAND_HANDOVER.md`):

- User-facing text says Kiln. **Internal identifiers stay**: packages `quanta_engine` and `quanta_api`, schema ids,
  `localStorage` keys `quanta.*`, the event `quanta:motion`, environment variables `QUANTA_*`, the header
  `X-Quanta-Client`, test names, and Godot's `custom_user_dir_name="QuantaPreAlpha"` (changing it would lose player
  settings and saves).
- Never lose player data. New project fields are optional; old projects need a migration.
- Copy: at most one fire word per screen, never in errors, costs, permissions or destructive actions. Sentence case.
  Fire is the only action colour; lantern for focus and Ready; rose for danger, always with text or an icon. No
  gradients, glow or purple. 2 px borders.
- Do not rewrite historical reports. Add new sections. Log decisions in `DECISIONS.md` and the build report.
- Commit each step separately. Keep the test, browser-test and export suites green.

Questions for the owner, not for you to decide: who Kiln is for (R-239); prompt-first or preset-first (R-240);
whether export stays in the alpha (R-241); content or understanding first (R-242); which art style the asset
catalogue really is; whether settlement becomes a `game.schema` genre; the seven rewritten gallery pitches and four
removed showcase links (D-044).

## 3. Working on this machine

- Windows 11, PowerShell. About 5.9 GB of memory: **run one Godot at a time**, and do not run the web build, the
  Python suite and Godot together.
- Tools are inside the repository, not on PATH:
  - Python: `.venv\Scripts\python.exe` (there is no `python3`).
  - Node: `.tools\node-v26.15.0-win-x64\node.exe` (npm beside it).
  - Godot: `.tools\godot\Godot_v4.7.2-stable_win64_console.exe`.
- Scripts (all take `-ExecutionPolicy Bypass -File`): `scripts\setup.ps1`, `scripts\dev.ps1`, `scripts\stop.ps1`,
  `scripts\test.ps1` (`-SkipWindowed`, `-SkipE2E`), `scripts\export.ps1`, `scripts\package.ps1`,
  `scripts\move-data.ps1`, `scripts\diagnostics.ps1`.
- This checkout has **no `.tools\setup-complete.json`**. `Start Kiln.cmd` will therefore run the whole of
  `scripts\setup.ps1` once (5 to 15 minutes; it re-seeds the showcase games, which needs Godot). `scripts\dev.ps1`
  only warns. Data for this checkout is in `.quanta\` and stays there.
- Kiln is not running. Nothing started by the earlier sessions is left running (checked at hand-over, section 8).

### Line endings: the one mistake that breaks things silently

The repository has mixed line endings on purpose. `.gitattributes` says `* -text`: Git never converts, because
content hashes (packages, golden files, lock files) are pinned to bytes. **Every edit must keep the file's own line
endings.**

- Do not use `sed -i` with `\r`, and do not use Python `write_text` or `open(..., "w")` without `newline=""`.
- `docs/kiln/handover/tools/edit_keep_eol.py FILE PAIRS.py` does exact, once-only replacements and keeps endings
  (`PAIRS = [(old, new), ...]` in the second file).
- Check with `file <path>` or `git diff --stat` (a whole-file diff means the endings flipped; restore with
  `git checkout -- <path>` and redo the edit).
- Known endings: `services/platform-api/quanta_api/*.py`, `engine/quanta_engine/director.py`, `reading.py`,
  `README.md`, `DECISIONS.md`, `BUILD_REPORT.md`, `LAUNCH_READINESS.md`, `scripts/*.ps1`,
  `tests/test_review_fixes.py`, `tests/test_understanding.py`, `tests/test_export_game.py` are CRLF.
  `scripts/seed.py`, `scripts/inventory.py`, `tests/test_hosted_ai.py`, `tests/test_inventory.py`, `LICENSES/*`,
  the files in `docs/kiln/` written on 14 December are LF. `*.cmd` must be CRLF.

### Running tests without being misled

- Quick Python suite (no Godot):
  `.venv\Scripts\python.exe -m pytest tests -k "not runtime and not integration and not studio" -q -p no:cacheprovider`
- Piping pytest through a filter can hide the summary. Redirect to a file and read the exit code.
- Set `PYTHONIOENCODING=utf-8` when a script prints non-ASCII text.
- Web: in `apps\platform-web`, `node node_modules\typescript\bin\tsc --noEmit` and
  `node node_modules\next\dist\bin\next build` (use the repository's Node).
- Everything: `scripts\test.ps1` (Python suites including runtime, web type check and build, browser tests on a
  throwaway stack, inventory check). 10 to 15 minutes, opens game windows unless `-SkipWindowed`.

## 4. Where the repository stands

Branch `build/kiln`. No remote. `main` is far behind and is not used.

Commits made in this pass, oldest first (each ends with a co-author line):

| Commit | What |
|---|---|
| `3de2dbe` | The review panel's reports and the insights report |
| `32bf92f` | Runtime: saves, pause, hostiles, gamepad actions, prop chunks |
| `d148e7d` | Launcher: setup marker, safe restart, log rotation, diagnostics |
| `89b1bff` | API and data: one title, one build per revision, safe retries |
| `7cf789b` | Understanding: negation, plurals, misspellings, honest gaps |
| `ab531cc` | The response log (248 rows, all "Open") |
| `b972c34` | Export to a folder, build identity, data outside the program folder |
| `ce663fd` | Packaging script, release checklist, guides, hosting design |
| `f3e2d86` | Start notices a moved program folder |
| `fd364c6` | Licences: generated inventory, licence texts, texts in exported games |
| `9b124c8` | Packaged zips carry their commit |
| `9bd4faf` | Setup installs web packages without running install scripts |
| `c3067d8` | Web: both web helpers' work in one commit (see section 6) |
| `f7ae09f` | Diagnostics script satisfies the relay's session rule |

Commits after these are listed in section 5, which was written last.

## 5. Game content, runtime and the API changes that travel with them

**This part is NOT committed and NOT verified.** The content helper was told to stop at a safe point but had not
handed back when the session ran out of usage, so there is no `status/game-content-runtime.txt`. Treat everything
below as unknown until you check it yourself.

Uncommitted in the working tree (see `git status`):

- Content helper's files: `apps/game-runtime/**` (including new `audio/`, `core/credits.gd`,
  `default_bus_layout.tres`), `content/**`, `contracts/game.schema.json`, `engine/quanta_engine/__init__.py`,
  `compiler.py`, `semantic.py`, the blueprint part of `director.py`, `scripts/build_showcases.py`,
  `artifacts/evidence/godot-unit-tests.json` and `playthroughs/*`. `RUNTIME_VERSION` is now "0.1.1" in
  `engine/quanta_engine/__init__.py`.
- Coordinator's files, tested (`tests/test_review_fixes.py` and `tests/test_understanding.py` passed on 14 December):
  `services/platform-api/quanta_api/app.py` and `store.py`, `engine/quanta_engine/presets.py`, `commands.py`
  (`describe_change`), the reading part of `director.py`, `scripts/eval_newcomer.py`, both test files,
  `artifacts/evidence/newcomer-eval.*` and `director-eval.*`. They are uncommitted only because `commands.py` and
  `director.py` are shared with the content helper's unverified work.

Known when the session ended:

- `tests/test_presets.py::test_template_and_prompt_blueprints_are_unchanged_by_loop_support` failed (pinned
  blueprints say runtime_version 0.1.0, the code says 0.1.1). The helper was asked to fix it; unknown whether it did.
- Unknown: whether `--mode=licences --out=` exists in `apps/game-runtime/main.gd` (the exporter requires it),
  whether the Credits screen works (`core/credits.gd` exists), whether sound plays, whether the crouch capsule
  (R-159) and the content wording (R-175, R-176) were done, where the audio files came from and their licence, and
  which pinned files were regenerated. The requests sent to the helper are quoted in section 7 step 4 and in the
  web status files.

First thing to do: `git status`, `git diff --stat`, check that no Godot process from this work is running, run the
quick Python suite and the Godot unit checks, read the diff of `apps/game-runtime` and `content`, then commit the
content work and the coordinator's API work as two commits. Do not run `git checkout`, `git stash` or `git clean` on
this tree before that: the uncommitted work exists nowhere else.

If the helper finished after this was written, its report may be in the session's task output, which is outside
the repository and may no longer exist. Do not rely on it.

## 6. The web app: committed, builds, never seen in a browser

Commit `c3067d8` holds both web helpers' work. What is known:

- `tsc --noEmit` passes and `next build` passes (run by the coordinator on 14 December after both helpers stopped).
- **Nothing was opened in a browser.** Every layout, focus, keyboard, sticky-bar, forced-colours, print and 320 px
  claim in the two web status files is unverified.
- **The browser tests are expected to fail until the specs are updated.** The relay now requires, on every method,
  the header `X-Quanta-Client: web` and the per-start cookie `kiln_session` (set by loading any page), and refuses
  requests whose `Sec-Fetch-Site` is present and not `same-origin`. Specs that call the relay directly do not do
  this yet. Exact lines, in `apps/platform-web/tests/e2e/`:
  - `screens.spec.ts` lines 10 to 11 (`targets()`): no header, no cookie. Line 88: navigation name "Primary" is now
    "All pages".
  - `journey.spec.ts` line 198: GET without the header. About line 213: after "Reload latest" the Title field now
    keeps unsaved text.
  - `states.spec.ts` line 9 (`beforeAll` post without the cookie); lines 158 to 165 (the relay security test:
    without a cookie every case now answers 403 `forbidden.session`, so the expected `forbidden.origin` fails. Get
    the cookie first, and add cases for GET without the header and for no cookie).
  - `gameui.spec.ts` line 11 (`resetSettings`), 294, 329, 355: header present, cookie missing. Lines 97 to 103:
    inventory slots are `option`, not `button`, and `aria-pressed` is now `aria-selected`. Line 358:
    "Level N" is now "Builder level N". Line 310: "What Kiln Director understands" is now a `<summary>`. Lines 401
    and 414 count buttons in `.game-over`, which may now also hold a "Details" `<summary>`.
  - The first web helper already updated `newgame.spec.ts`, `journey.spec.ts` lines 23 to 32 and `screens.spec.ts`
    texts (home "Build a small game and play it on this PC.", Review "Review your game", Download "The Kiln player",
    new target `20b-docs-parents`). Its new tests assume the hosted reader is off.
  - The simplest fix for the cookie: load a page first (`await page.request.get("/")` or `await request.get("/")`
    in the same context), then send the header.
- The nonce-based content security policy is opt-in (`QUANTA_CSP_NONCE=1` at build and at run time) and has never
  been built or run. The default is still the static policy with `'unsafe-inline'` (R-217 stays "Partly").
- ESLint was never installed (R-140 open). `package.json` and `package-lock.json` are unchanged in this pass.
- Docs no longer says "no audio". If sound does not ship (section 5), put that limitation back in
  `apps/platform-web/app/docs/page.tsx`.
- The Privacy page describes the `kiln_session` cookie and says the hosted reader receives the description plus
  biome, genre and time of day. Keep it in step with `proxy.ts` and `quanta_api/hosted_ai.py`.
- Shared files both helpers edited: `app/globals.css` (blocks appended at the end, in order: first helper's
  `@media print`, then the second helper's block) and `lib/types.ts`.
- API gaps the web helpers hit and that are still open: the settings schema accepts only six shortcut actions with
  single-character values (blocks R-110 and R-129 rebinding); no size parameter for captures (R-136); `/diagnostics`
  does not return the data-folder path.

## 7. What is left, in order

Do these in order. Commit after each one. Do not skip the checks.

1. **Make the Python suite green** if section 5 lists failures:
   `.venv\Scripts\python.exe -m pytest tests -k "not runtime and not integration and not studio" -q -p no:cacheprovider`.
2. **Update the browser-test specs** listed in section 6, then run the browser tests through `scripts\test.ps1`
   (they need a throwaway stack, which the script starts on ports 8791 and 3111). Fix what the tests show: this is
   the first time the new web pages run in a browser, so expect real defects, not only spec drift.
3. **Run `scripts\test.ps1` in full** and make it pass. It also runs the runtime tests, the inventory check and the
   evidence scrub. One Godot at a time: nothing else heavy while it runs.
4. **Re-export the player: `scripts\export.ps1`.** `build\windows\Kiln.exe` and `Kiln.pck` on this machine are from
   13 December and are older than the runtime source. It needs the export templates
   (`scripts\setup.ps1 -ExportTemplates`, about 1 GB, if they are not already in `.tools`). Then:
   - Run the real-player export test: `pytest tests/test_export_game.py -k real_exported` (it is skipped when the
     player or Godot is missing, and skips itself on `export.player_outdated`: a skip is not a pass).
   - The exporter refuses a player that cannot write the engine's licence text (`--mode=licences --out=`). Whether
     that runtime mode exists is stated in section 5. If it does not, either add it
     (`docs/kiln/handover/status/game-content-runtime.txt` has the specification) or the export feature does not
     work. Do not weaken the check.
   - Once the new player exists, write the export templates' licence text with it into
     `LICENSES/added/tool-godot-export-templates-4.7.2.stable.txt` (run `build\windows\Kiln.exe --headless --
     --mode=licences --out=<absolute path>`, add a two-line "Source:" header like the one in
     `LICENSES/added/tool-godot-4.7.2-stable.txt`), then `scripts\inventory.py --licences` and `--licences --check`.
   - Try one export end to end from the Publish page and start the exported folder. Exported folders have never
     been run on a second computer; keep saying so.
5. **Evidence.** Take the showcase captures again (R-178) and record the playthroughs again on the shipped showcase
   games (R-235). Until that run exists, both rows stay "Not done". `scripts\scrub_evidence.py` runs at the end of
   the test and export scripts; a test fails if a home path returns to `artifacts/evidence`.
6. **A clean-checkout check** (optional but asked for by the reviews): clone to a new folder, set `QUANTA_DATA_DIR`
   to a new empty folder, run `scripts\setup.ps1`, then `scripts\test.ps1`. This is the first run of
   `npm ci --ignore-scripts` and of the setup marker on a clean tree. Record the cold-cache time honestly.
7. **Fill in `docs/kiln/reviews/2026-12-13/RESPONSE.md`.** For each of the 248 rows set Status (Done, Partly, Not
   done with the reason, Not upheld) and "What was done", from the status files. Rules:
   - A row covered by more than one file (for example R-035: reader in the coordinator's file, display in web A)
     gets one merged sentence and the weaker status.
   - A web claim that was never seen in a browser is "Done" only after step 2 or 3 showed it; otherwise write
     "Built; not checked in a browser".
   - Rows marked "(verify)" or "NOT DONE YET" in the coordinator's file must be checked first.
   - R-150 to R-164 (runtime): verified in code by the coordinator on 14 December: R-150 (no save while failed),
     R-151 (prop chunks with a visibility range), R-152 (same major.minor, patch same or lower), R-153 partly (named
     input actions with gamepad defaults; no rebinding screen), R-154 (save on window close), R-155 (clock stops in
     the inventory), R-156 (line of sight and steering), R-157 partly (Kiln Check records minimum health, distance,
     attacks and interactions), R-160 (unknown biome or lighting is refused), R-161 (comment corrected; see
     section 5 for the exported-saves note). Not done: R-158 (module typing), R-162 (crash handler), R-163
     (collision nodes), R-164 (platform reach). R-159 (crouch capsule): see section 5.
   - The file is UTF-8 with LF. The table columns are
     `ID | Finding | Sources | Where | Fix the reviewer proposed | Severity | Status | What was done`. Change only the
     last two cells of each row, by script, and check that the row count is still 248.
8. **Reports.** Add the rows from `status/decisions-draft.txt` to `DECISIONS.md` (after D-077, same four columns,
   CRLF), plus rows for the web and content decisions (relay session cookie and header; single-key switch stored in
   the browser; opt-in nonce policy; the runtime version bump and what it pins). Add section 14 to
   `BUILD_REPORT.md` (do not edit earlier sections). Update `LAUNCH_READINESS.md`: new owner items (the missing LGPL,
   GPL and MPL texts before any redistribution of the web packages; history still holds the old evidence paths; the
   CI file has never run; exported folders untested on a second computer; the four owner decisions above). State
   these numbers exactly: the newcomer evaluation is 17 of 17 development and 38 of 40 fresh; the set was written
   by the builder of the reader, not by outside people; the first run on the fresh set was 39 of 40 under a looser
   grader that was then tightened.
9. **Regenerate `DEPENDENCIES.md`** only if `package.json`, the lock files or `toolchain.json` changed
   (`scripts\inventory.py`, on a machine with `-HostedAI` installed, as this one is), then `--check`.
10. **Start Kiln for the owner** on the alternate ports and say so:
    `powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 -ApiPort 8781 -WebPort 3011`.

Open rows that nobody started and that are within reach without the owner: R-140 (ESLint), R-138 (server-rendered
404 for an unknown project), R-147 (stylesheet reorganisation), R-149, R-030 to R-033 web display of the progress
rules, R-110 and R-129 (need the settings API to accept more shortcut actions), R-136 (capture size parameter),
R-020 (delete for good), R-158, R-162, R-163.

Rows that must stay "Not done" with their reason: R-053 and R-055 (need paid model calls), R-191 and R-193 (need
hosting or tracking), R-197 and R-201 (installer, custom export templates), R-224 to R-232 (hosting: design only, in
`docs/kiln/HOSTING_FOUNDATIONS.md`), R-233, R-239 to R-247 (owner, lawyer or real people).

## 8. Things that will bite if forgotten

- **The relay rule changes break any script or test that calls `/api/q/...` directly.** `scripts\diagnostics.ps1` was
  updated to load the home page first and send the header, but that change has not been run against a live Kiln.
- **The exported player is stale** until `scripts\export.ps1` runs again; exports made before that are refused or
  untested.
- **`engine/quanta_engine/director.py` and `commands.py` were edited by two parties**: the coordinator (reading and
  edit-parsing parts of `director.py`; `describe_change` in `commands.py`) and the content helper (the blueprint part
  of `director.py`, below the line `# ---- blueprint construction`; the runtime-version check in `commands.py`).
  Section 5 says how they were committed.
- **Hashes are pinned.** Changing content JSON, the schema, the catalogue or `RUNTIME_VERSION` changes package
  hashes and golden files. Regenerate with the project's own scripts (`scripts\build_showcases.py`,
  `scripts\sync_contracts.py`, `scripts\sync_assets.py`, `scripts\validate_presets.py`,
  `scripts\verify_capabilities.py`); never edit a hash by hand.
- **`apps/game-runtime/content` and `apps/game-runtime/contracts` are copies** of `content/` and `contracts/` made
  by the sync scripts. Edit the originals and sync.
- **The hosted description reader has never been called for real** (no paid calls were allowed). It is off by
  default and tested offline only.
- **Git history still contains the old evidence files** with this computer's folder names. Rewriting history is the
  owner's decision before the repository is ever shared.
- **`.github/workflows/ci.yml` has never run.** There is no remote.
- **`scripts\move-data.ps1`** was tried on test folders only; the moved-folder check in `dev.ps1` likewise.
- **Missing licence texts** are listed in `LICENSES/README.md`. Nothing may be typed, downloaded or invented into
  that folder; a text is added only from a file that really came with the software, or by the software printing it.

## 9. Final state at hand-over

- Last commit: the one that adds this file. Everything listed in section 5 is uncommitted on purpose.
- Kiln is not running. The coordinator started no server in this session.
- Not confirmed: whether the content helper left a Godot process running. Check with Task Manager or `tasklist`.
  Another build's Godot or Python may also be running on this computer (ports 8765 and 3000): do not stop those.
- `RESPONSE.md`, `DECISIONS.md`, `BUILD_REPORT.md` and `LAUNCH_READINESS.md` have NOT been updated for this pass.
- The session ended because its usage limit was reached, not because the work was complete.
