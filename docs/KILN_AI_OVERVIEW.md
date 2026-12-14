# Kiln AI: product and engineering overview

*Kiln is a working name (formerly Quanta). It is not trademark-cleared: no ® or ™ anywhere until it is.*

**Tagline:** Build the game you've always wanted to play. **Brand line:** Fire up a world.

This is the one document to read first. It explains what Kiln is, who it is for, what the finished product is meant
to become, how the current build is put together, and the rules every change must follow. The user guide for running
it is the [README](../README.md); the full history of how it got here (original specification package, build reports,
decision log, review panel) is preserved in git at tag `pre-cleanup-2026-12-14`. That history was rewritten on
2026-12-14 to drop ten generated evidence files and one line that named this computer and its user folder; nothing
else in it changed (authors, messages and the order of commits are as they were).

---

## 1. What Kiln is

Kiln turns an idea into a **real, playable PC game** that you can then edit and replay. You describe a game in a
sentence ("a forest survival game at dusk where I gather wood"), or pick a preset, or walk through five choices
(camera, genre, look, world, review). Kiln turns that into an editable **blueprint**, compiles it into a validated,
data-only **game package**, proves the package can actually be completed with an automated playthrough, and runs it
in a native 3D player built on Godot.

The distinction that matters: Kiln produces **actual playable data-driven games**, not generated videos, not
screenshots, not browser mock-ups. Every game uses the same runtime with different data, so anything Kiln can make
is something the runtime has really been proven to play.

### Who it is for

- **PC gamers with ideas and no coding background** (primary).
- Modders and hobbyist/game-jam creators who want a fast start they can then shape by hand.
- Indie creators prototyping a loop before committing to an engine.
- Players, who browse, play and remix what others made (once sharing exists).

Who Kiln is *for first* (beginners vs. creators vs. educators) is still an open owner decision; it changes the first
screen, the vocabulary and the safety model (see section 8).

### The product loop

1. **Describe or pick** — New game: prompt, preset gallery, or the five-step wizard. Every option shows its real
   status (Ready / Preview / Coming) from one capability registry; nothing that is not built can be chosen.
2. **Review** — see exactly what Kiln understood, what it used, and what it could not do. Approve before anything is built.
3. **Fire it** — the build pipeline runs real stages: blueprint validation → asset resolution → world generation →
   package compile → **Kiln Check** (a scripted playthrough in the real runtime) → delivery.
4. **Play** — the game opens in the Kiln player window.
5. **Change** — Game/World/Gameplay studios on the web, the **Kiln Director** edit assistant, or **Kiln Studio** (the
   native 3D editor). Every change is a typed command that produces a new immutable revision; undo/redo are revisions too.
6. **Fire again, publish** — publish locally to Discover, add to Library, export a published game to a standalone folder.

### Named parts of the product

| Name | What it is |
|---|---|
| Kiln | The platform as a whole (web app + local API + engine + runtime) |
| Kiln Studio | Native 3D editor (Godot), same commands and persistence as the web |
| Kiln Play | The player side: Discover, Library, game pages, the native player |
| Kiln Director | The interpreter and edit assistant. Deterministic keyword reader by default; optional hosted Claude interpreter |
| Kiln Check | Automated playthrough in the real runtime. A build is only "passed" when every objective was completed |
| Studios | Game, World, Gameplay, Asset (built); Character and Sound (planned, shown locked) |

---

## 2. Where Kiln is going (the final product)

The long-term aim is a platform where **creating a game is as accessible as playing one**: a specialised, product-first
creation tool joined to a shared discovery and library layer, the way game stores join discovery and play.

The end state, in order of ambition:

1. **A trustworthy local creator** (the current horizon). Windows-native 3D survival / exploration / scavenging games
   built from words or presets, editable by hand, honest about limits, with a one-click install and an update path.
2. **Real understanding of what people ask for.** A hosted model (Claude) interprets free-form descriptions and edit
   requests into the same closed, validated command set — model output is always untrusted data, never code. The
   deterministic reader stays as the offline fallback and safety net.
3. **Much more game.** More genres (platformer, RPG, settlement/colony, racing, competitive), more systems
   (survival needs, building, NPCs, vehicles, weather, day/night), more assets, sound everywhere — all as reusable,
   data-defined modules proven by Kiln Check, never game-specific code.
4. **Games that leave the computer.** Export to a standalone folder (exists, untested on other PCs) → signed installer
   and player → shareable links → hosted Discover with accounts, moderation and reporting.
5. **Multiplayer and a creator economy.** Private 2–4 player authoritative LAN first, then hosted servers; remixing
   with permission; later a marketplace. Commercial hypotheses (not commitments): free for players; Creator / Pro /
   Studio subscriptions (proposed €19.99 / €49.99 / €149.99 a month), metered paid generation with explicit budgets,
   hosting, and marketplace commissions. None of this may go live without validated demand, real costs, legal review
   and a company.

Things Kiln deliberately does **not** do: copy protected game IP, run arbitrary user or model code, invent statistics
or popularity, present concept art as engine output, or claim AI understanding where it is keyword matching.

---

## 3. How it is built

### Architecture at a glance

```
 Browser ──► Next.js web app (127.0.0.1:3000)
               │  same-origin relay /api/q/*  (session cookie + X-Quanta-Client header; holds the token server-side)
               ▼
            FastAPI platform API (127.0.0.1:8765, bearer token per start, Host/Origin allowlists)
               │  SQLite (WAL): projects, immutable revisions, jobs, releases, library, settings, events
               │  one bounded worker thread runs build jobs
               ▼
            Kiln engine (pure Python, no I/O beyond given folders)
               reading → director → presets → commands → semantic validation → worldgen → compiler
               │  writes data-only, hash-verified packages
               ▼
            Godot 4.7 runtime (one project, several modes)
               player · Kiln Check autopilot · capture · Kiln Studio editor · New game (native)
```

Everything runs on **loopback**. There are no cloud services, no billing, no telemetry and no public publishing in
the current build. Accounts (OpenID Connect sign-in, server-side sessions, adults only) exist in the API but are off
unless `QUANTA_AUTH=oidc` is set, and the API still refuses to run anywhere but local development; see
[HOSTING_FOUNDATIONS](kiln/HOSTING_FOUNDATIONS.md).

### Components

| Path | Tech | Responsibility |
|---|---|---|
| `apps/platform-web/` | Next.js 16, React 19, TypeScript | Home, New game, Review, studios, Director drawer, Discover, Library, Profile, Options, Docs, legal pages. Talks only to its own relay (`proxy.ts`), never to the API directly. Browser tests in `tests/e2e/` (Playwright) |
| `services/platform-api/quanta_api/` | Python 3.13, FastAPI, SQLite | `app.py` routes and security checks; `store.py` persistence (owner filter on every query, append-only revisions, idempotency); `jobs.py` the staged build pipeline; `bridge.py` safe launch of Godot (argument list, timeout, output cap, no shell); `exporter.py` standalone export; `progress.py` builder XP/levels/badges counted from recorded events; `hosted_ai.py` optional Claude interpreter |
| `engine/quanta_engine/` | Pure Python | `reading.py` words, plurals, misspellings, negation; `director.py` the keyword interpreter and blueprint builder; `blueprints.py` loads the genre and biome tables in `content/blueprints/` (items, recipes, placement, quest steps, goals; schema-checked, cross-references checked); `presets.py` presets + capability registry; `commands.py` typed authoring commands as pure functions; `semantic.py` validation beyond schema (references, module graph, rule loops, supply, reachability); `worldgen.py` deterministic seeded terrain/props; `compiler.py` immutable package writer; `canonical.py` canonical JSON + SHA-256 |
| `apps/game-runtime/` | Godot 4.7.2, typed GDScript | `core/` package loader (re-validates every package), settings, input actions; `gameplay/` session, objectives, modules (gathering, crafting, combat, inventory, survival needs…); `world/` world and prefab builders; `modes/` game, autopilot (Kiln Check), input probe; `studio/` Kiln Studio and native New game; `ui/` HUD and theme; `audio/` procedural sound; `save/` saves |
| `contracts/` | JSON Schema 2020-12 | `game`, `world`, `module`, `asset`, `authoring-command`, `preset`, `capability-registry`, `release-manifest`. Copied into the runtime by `scripts/sync_contracts.py` |
| `content/` | JSON data | `capabilities.json` (the single source of Ready/Preview/Coming), `catalogue.json` (assets), `modules.json`, `presets/`, `showcases/` (Afterlight, The Last Coast, Sector 17) |
| `assets/` | SVG/PNG/fonts | Brand, icons, placeholder art (always tagged "Concept art"), fonts. Synced into web and runtime by `scripts/sync_assets.py` |
| `design/tokens/` | JSON/CSS | Dusk design tokens (`kiln.json` authoritative). See [DESIGN_SYSTEM](kiln/DESIGN_SYSTEM.md), [BRAND_GUIDELINES](kiln/BRAND_GUIDELINES.md) |
| `evals/director/` | JSON | 110-case Director evaluation and the newcomer-style set |
| `fixtures/` | JSON | Showcase fixtures and old saves used by tests |
| `scripts/` | PowerShell, Python | setup, dev (start), stop, test, export, package, diagnostics, move-data, sync/validate/verify helpers, evaluations, inventory (licences) |
| `tests/` | pytest | Contracts, semantic, worldgen, compiler, commands, director, API, runtime (Godot), studio, integration, export, inventory |
| `LICENSES/`, `THIRD_PARTY_NOTICES.md`, `DEPENDENCIES.md` | | Licence texts, notices, generated dependency inventory (`scripts/inventory.py`) |

### The game package (the core contract)

A game is **data only**: `manifest.json` (every file with SHA-256 and size), the compiled spec, world data and one
height array. No scripts, scenes, native libraries or resource packs are ever loaded from a package. The compiler
validates against the schemas and the semantic checker; the runtime validates again (hashes, schema, runtime
version) before loading. Writes are atomic (staging folder then rename). Canonical JSON (`quanta-canonical-json-1`)
makes hashes reproducible, so the same revision always compiles to the same package.

Runtime compatibility: packages carry a runtime version; the runtime accepts the same major.minor with a patch that
is the same or lower (currently `0.1.2`, `engine/quanta_engine/__init__.py`). A game declares the lowest version that
understands what it uses (`semantic.required_runtime`), so generated games without the 0.1.2 rules still say `0.1.1`.

### Data model (SQLite)

Projects (owner, name, current revision), immutable revisions (canonical spec, parent), jobs (stages, attempts,
idempotency key), releases (revision, manifest hash, runtime version), library, saves per release, settings, saved
presets, local events (the source of every builder-progress number). Optimistic concurrency: every command carries
the expected revision; a stale one gets a clean 409 and changes nothing.

### The AI layer (honestly)

- **Default: deterministic keyword reader** (`reading.py` + `director.py`). It maps descriptions onto supported
  biomes, game types and settings, understands negation ("no enemies"), plurals and close misspellings, and lists
  what it could not use. It is labelled "not an AI model" wherever it appears. Edits from the Director come from a
  fixed vocabulary and are shown for approval before they apply.
- **Optional: hosted interpretation with Claude** (`hosted_ai.py`), off by default (`QUANTA_HOSTED_AI=anthropic`
  plus a credential). Claude may only choose from Kiln's closed set of supported values via structured output; the
  reply is validated again locally and every failure falls back to the keyword reader with the reason shown. Edits,
  compile, tests and publication stay deterministic. It has never been called for real (no paid calls were made).
- **Evaluation:** 110 Director cases graded only by deterministic checks (110/110 against the keyword provider —
  but they use the provider's own vocabulary), plus a newcomer-style set (17/17 development, 38/40 fresh; written by
  the builder of the reader, not outside people). Results are regenerated into `artifacts/evidence/` by the scripts.

### Security boundaries

- Both servers bind to `127.0.0.1` and check `Host`; the API also checks `Origin` and a per-start random bearer token
  that is never written to disk or sent to the browser. The browser talks to a same-origin relay that requires a
  per-start session cookie and the `X-Quanta-Client: web` header.
- Owner checks on every project/revision/job/release action, even locally. IDs are generated, never path fragments;
  paths are canonicalised and checked for root containment.
- Child processes only from approved executables, with argument lists, time limits, output caps, allowlisted
  environment and no shell. External asset import is disabled. Logs are redacted. No personal data in URLs.
- This is a pre-alpha for local evaluation. It has not had an independent security review.

### Toolchain

Pinned and checksum-verified in `toolchain.json`, downloaded into `.tools/` by `scripts/setup.ps1` (no admin rights,
nothing system-wide): Godot 4.7.2, Node.js 26.15, uv 0.13 with managed CPython 3.13. Python deps are locked in
`uv.lock`, web deps in `apps/platform-web/package-lock.json`. Data lives in `%LOCALAPPDATA%\Kiln`, or in `.quanta\` if
that folder exists in the repository, or wherever `QUANTA_DATA_DIR` points.

---

## 4. What works today, and what does not

Built and covered by automated tests: the full local loop (New game → Review → build with Kiln Check → play → edit →
rebuild → publish to Discover → Library), three showcase games and a twelve-card preset gallery (seven buildable, built on four core game loops) on one runtime, immutable
revisions with undo/redo and conflict handling, Kiln Studio (select/move/rotate/scale/place, undo, save, playtest),
builder progress, options and rebindable shortcuts, procedural game sound (new; not yet confirmed in play), export of a published game to a
folder.

Known limits (the honest list):

- Understanding is keyword matching; words change *content* only through short fixed lists (themes, survival needs);
  items, objectives and rules come from the genre tables.
- Content is thin: the presets reduce to a handful of quest chains; few ways to lose; two simple hostile types (a
  patrolling drone and a turret). Survival needs are hunger and warmth only, with no day/night cycle.
- A per-user Windows installer exists (`scripts\installer.ps1`, Inno Setup), and the player, Setup and uninstaller
  can be signed (`scripts\sign.ps1`), but Kiln has no certificate yet, so builds are unsigned and SmartScreen warns.
  Neither the installer nor an exported folder has been run on a second computer.
- Windows only, English only. The local build has one owner; with accounts on, each row's owner is a user id, but
  the job queue and rate limits are still in one process and the database is SQLite (hosting steps 2 to 4).
- No moderation of text — acceptable on one PC, a blocker before any sharing.
- Props are chunked and culled, small ones fade out and trees switch to a simpler version far away; frame rates have
  been measured on one PC only (`scripts/benchmark.py`), never on integrated graphics.
- Some licence texts are still missing, among them MPL-1.1 and the notices of the libraries inside sharp
  (`LICENSES/README.md`).
- Legal pages are honest drafts; the trademark is not cleared; no company exists yet.

The current review and test results are in [REVIEW_2026-12-14.md](REVIEW_2026-12-14.md); the plan is [IMPROVEMENT_PLAN.md](IMPROVEMENT_PLAN.md).

---

## 5. Running, testing and building

From the repository root in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1          # once: toolchain, deps, web build, showcases
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1            # start (or double-click "Start Kiln.cmd")
powershell -ExecutionPolicy Bypass -File scripts\test.ps1           # everything (10–15 min; -SkipWindowed, -SkipE2E)
powershell -ExecutionPolicy Bypass -File scripts\export.ps1         # Windows player (needs setup -ExportTemplates)
```

Quick Python suite without Godot (tests that start the runtime carry the `godot` marker):

```powershell
.venv\Scripts\python.exe -m pytest tests -m "not godot" -q -p no:cacheprovider
```

Web checks (in `apps\platform-web`, with the repository's Node in `.tools\`): `tsc --noEmit` and `next build`.
Generated outputs (test logs, screenshots, evaluation reports) go to `artifacts\evidence\`, which is not committed.

---

## 6. Rules every change must follow

Product honesty (this is the brand, and the reviews praised it most):

- Never claim something works that was not run. "Compiles" is not "works". No invented numbers, statistics,
  percentages or frame rates.
- Never claim general language understanding from keyword matching.
- Placeholder pictures keep their "Concept art" tag. Planned features are shown locked, labelled "Coming", no dates.
- No game-specific code branches by showcase id (a test scans for it). Every game is data on one runtime.

Engineering:

- **Line endings are pinned to bytes.** `.gitattributes` is `* -text`; content hashes, golden files and lock files
  depend on exact bytes. Keep each file's own line endings (many Python/PowerShell files and README are CRLF; `*.cmd`
  must be CRLF).
- Hashes are generated, never hand-edited. After changing content, schemas, the catalogue or `RUNTIME_VERSION`, run
  the project's scripts (`build_showcases.py`, `sync_contracts.py`, `sync_assets.py`, `validate_presets.py`,
  `verify_capabilities.py`). `apps/game-runtime/content` and `contracts` are generated copies.
- Internal identifiers keep their pre-rebrand names on purpose: `quanta_engine`, `quanta_api`, `QUANTA_*`,
  `X-Quanta-Client`, `quanta.*` storage keys, and Godot's `QuantaPreAlpha` user folder (renaming it would lose saves).
- Never lose player data: new project fields are optional and old projects get migrations.
- Packages stay data only, validated twice. Child processes only through the bridge rules above. Loopback only.
- One Godot at a time on low-memory machines; do not run the web build, the Python suite and Godot together there.

Brand and copy: sentence case; at most one fire word ("Fire it", "fired") per screen and never in errors, costs,
permissions or destructive actions; fire is the only action colour, lantern for focus and Ready, rose for danger
(always with text or icon); no gradients, glow or purple; 2 px borders. Details in
[BRAND_GUIDELINES](kiln/BRAND_GUIDELINES.md) and [DESIGN_SYSTEM](kiln/DESIGN_SYSTEM.md).

Owner decisions that are not for contributors to make: who Kiln is for first; prompt-first or preset-first; whether
export stays in the alpha; content or understanding first; the art style of the asset catalogue; trademark, company,
legal review, signing and any public release.

---

## 7. Repository map (after the December 2026 cleanup)

```
README.md                user guide: install, start, stop, test, controls
docs/KILN_AI_OVERVIEW.md this document
docs/kiln/               brand, design system, data & uninstall, troubleshooting, release checklist,
                         hosting design (future), specs 01–04 for presets, New game, game UI, art
apps/platform-web/       web app            services/platform-api/   local API
apps/game-runtime/       Godot runtime      engine/quanta_engine/    engine (pure Python)
contracts/ content/ assets/ design/tokens/ evals/ fixtures/ scripts/ tests/
LICENSES/ THIRD_PARTY_NOTICES.md DEPENDENCIES.md   legal
VERSION COMMIT toolchain.json pyproject.toml uv.lock
Start Kiln.cmd  Stop Kiln.cmd  Kiln Diagnostics.cmd
```

Removed in the cleanup (all still in git history at tag `pre-cleanup-2026-12-14`): the original Quanta-era
specification package (product, UX, technical, AI, security, world, gameplay, asset, infrastructure, commercial,
risk, acceptance and master build prompt), the build report, implementation ledger, decision log, launch readiness
list, rebrand and next-steps handovers, the agent handover with its status files, the 20-report review panel with
its response log, the starter pack readme, archived Quanta and phase-1 brand files, Quanta design tokens, concept
reference images, and the committed `artifacts/evidence/` outputs (now generated locally and ignored by git).

---

## 8. Open questions for the owner

1. Who is Kiln for first: young beginners, adult creators, or educators? (Drives safety, copy and the first screen.)
2. Prompt-first or preset-first New game?
3. Does export stay in the alpha, and is a signed installer the next release milestone?
4. Content first (more genres and systems) or understanding first (hosted model on by default)?
5. Which art style should the asset catalogue commit to?
6. When to clear the trademark and set up the company that legal pages and signing require.
