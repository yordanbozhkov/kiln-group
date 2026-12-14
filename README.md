# Kiln: local pre-alpha

*Kiln is a working name (formerly Quanta); it is not trademark-cleared.* **Build the game you've always wanted to play.**

Kiln turns a short description or a template into an editable game blueprint, compiles it into a validated,
data-only game package, and runs it in a native 3D player. This repository is a **local-first pre-alpha for
Windows**. Everything runs on your computer; there are no accounts, no cloud services, no billing and no public
publishing.

Read [BUILD_REPORT.md](BUILD_REPORT.md) first: it says what works, what does not, and where the evidence is.
The original specification package is described in [HANDOFF.md](HANDOFF.md) (written when the project was called
Quanta). [LAUNCH_READINESS.md](LAUNCH_READINESS.md) lists what is ready and what the owner still has to do before launch.

## What you can do

- Start a game in **New game** (N): pick a preset from the gallery, or build your own in five steps (camera, genre,
  look, world, review), or just describe it ("a forest survival game at dusk where I gather wood"). Every option shows
  whether it is Ready, Preview or Coming, read from one capability registry (`content/capabilities.json`); options that
  are not built yet are visible but cannot be chosen. The same flow opens in Kiln Studio.
- Review and edit the blueprint: title, objectives, rules, modules, world settings, placed objects.
- Fire it: build a real game package, watch the actual pipeline stages, and play it in the Kiln window.
- Change the project (studio hotbar keys 1 to 6, Kiln Studio or the Kiln Director), undo, fire again and play the new version.
- Publish locally to Discover, add games to your Library, and launch the three showcase games
  (Afterlight, The Last Coast, Sector 17), which use the same runtime with different data.
- Follow setup quests in each project, see your builds as editions, and watch your builder level and badges on the
  Profile page. Every number there is counted from something Kiln recorded on this computer. Options (the gear in the
  header) has density, motion, graphics, interface sounds (silent until a sound set exists) and rebindable shortcuts.

The Kiln Director and prompt interpretation use a **deterministic keyword provider, not an AI model**, unless you
turn on the optional hosted interpreter (below). It understands the terms listed on the Docs page and tells you
which parts of a request it cannot do. Its 110-case evaluation is in `artifacts/evidence/director-eval.md`.

### Optional: hosted interpretation with Claude

Off by default. When on, new game descriptions are sent to Anthropic, and Claude may only choose from Kiln's
supported settings; the blueprint is still built and checked locally, edits stay deterministic, and any failure
falls back to the keyword provider with the reason shown. Usage is billed by Anthropic to the account that owns the
credential; Kiln does not show prices.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Only python -HostedAI
```

Setup keeps the package once it is installed. Then sign in with `ant auth login` (or set `ANTHROPIC_API_KEY`), set `QUANTA_HOSTED_AI=anthropic` (optionally
`QUANTA_HOSTED_AI_MODEL`, default `claude-opus-5-5`, `QUANTA_HOSTED_AI_DAILY_LIMIT`, default 100, and
`QUANTA_HOSTED_AI_TIMEOUT`, default 12 seconds) in the same terminal and start Kiln. Options (Storage and data)
shows whether it is on. A description is sent only when you open Review or create the game, never while you are
still typing. What Claude calls unsupported is shown with Kiln's own fixed sentence, never with the model's wording.
Token usage is logged to `logs\hosted-ai-usage.jsonl` in the data folder without the descriptions; the log is
capped at about 1 MB plus one older file.

## Requirements

- Windows 10 or 11, 64-bit. No administrator rights.
- About 1.5 GB of free disk space and an internet connection for the one-time setup download
  (a clean checkout measured 1.1 GB after setup).
- A GPU with Vulkan support for the native player (integrated graphics work at reduced frame rates).
- Google Chrome, only for the browser tests in `scripts\test.ps1`.

Nothing is installed system-wide. The pinned toolchain (Godot 4.7.2, Node.js, uv, Python 3.13) is downloaded into
`.tools\` and verified against the checksums in `toolchain.json`.

## Install

From the repository root, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

This downloads the toolchain, installs locked Python and npm dependencies, builds the web app, imports the Godot
project, and seeds the three showcase games (which generates their packages and runtime screenshots). Expect
5 to 15 minutes depending on the connection. It is safe to run again.

Add `-ExportTemplates` to also download the Godot export templates (about 1 GB), which are only needed for
building standalone executables.

## Start

Double-click **Start Kiln.cmd** in the repository folder. It runs `scripts\setup.ps1` whenever setup has not
finished (setup records its completion in `.tools\setup-complete.json` as its last step), re-runs the setup step
whose lock file changed since then, starts Kiln and opens the browser. If Kiln is already running, a second start
opens the running copy. **Stop Kiln.cmd** stops it. **Kiln Diagnostics.cmd** writes a zip of logs and versions,
with descriptions and project names left out, for sending to whoever gave you the build. The same from a terminal:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

This starts the local API on `127.0.0.1:8765` and the web app on `127.0.0.1:3000`, waits until both are healthy,
and opens the browser. A new random access token is created for each start and exists only in the two server
processes; it is never written to disk and never sent to the browser.

If a port is in use the script stops and says so. Choose others with:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 -ApiPort 8781 -WebPort 3011
```

Other options: `-NoBrowser`, `-DataDir <folder>`, `-SkipUpdate`, `-Dev` (Next.js development server instead of
the built app). Two copies can run side by side with different `-DataDir`, `-ApiPort` and `-WebPort`; a data folder
is locked by the copy that uses it. Logs keep the last five starts.

### Where your data is

Projects, built games, captures, exports and logs live in the data folder, printed on the "Data" line at start. An
existing `.quanta` folder in the repository stays in use. A new install keeps data in `%LOCALAPPDATA%\Kiln`, so
replacing the program folder with a newer version cannot delete it. `scripts\move-data.ps1` moves existing data
there on request. See [docs/kiln/DATA_AND_UNINSTALL.md](docs/kiln/DATA_AND_UNINSTALL.md), which also covers offline
use and removing Kiln, and [docs/kiln/TROUBLESHOOTING.md](docs/kiln/TROUBLESHOOTING.md).

### Export a game to a folder

A published version can be written to a folder that runs without Kiln: the Windows player, the game's data, a start
file and the notices. It needs the Windows player on this computer, built once with `scripts\export.ps1`
(which needs `scripts\setup.ps1 -ExportTemplates`). Before the folder is reported as written, the copied player is
started on the copied game. Exported folders have not been tested on other computers, and the player is not signed,
so Windows may warn about it. To play released games inside Kiln with that same player, set `QUANTA_PLAYER=export`
before starting.

## Stop

```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop.ps1
```

Stops only the two processes that `dev.ps1` started (checked by process id and start time). For a copy started
with `-DataDir`, pass the same `-DataDir`.

## Test

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

Runs the Python suites (contracts, validation, world generation, compiler, commands, API, Godot runtime, native
editor, integration), the web typecheck and build, and the browser tests against a throwaway real stack. Outputs
are written to `artifacts\evidence\`. The run takes roughly 10 to 15 minutes and briefly opens game windows.
Use `-SkipWindowed` to avoid windows, or `-SkipE2E` to skip the browser tests. Kiln does not need to be running,
and the tests use their own ports (8791, 3111) and data folders.

## First run walkthrough

The home page shows a "Your first world" quest that ticks off these steps from real project state.

1. **New game.** Type into "What should we fire up?" on the home page (Enter), or press N and pick a preset or
   "Blank game". Review shows what will be built and what is not available yet. Press "Fire it" (Enter).
2. **Game Studio.** The project opens with the build already running. The firing loader and stage list show what
   actually happens: validation, asset resolution, world generation, package compile,
   Kiln Check (a scripted playthrough in the real runtime) and delivery.
3. **Play.** Press "Play in Kiln" (P). The game opens in its own window.
4. **Change something.** Use the studio hotbar (1 to 4), the Kiln Director button, or Playtest > "Open native
   editor" for Kiln Studio. Every change is a new revision; Undo and Redo (Ctrl+Z, Ctrl+Shift+Z) are in the header.
5. **Fire again and publish.** Fire it again, then Publish > "Publish locally" to list it in Discover.

Press ? anywhere on the web app for the list of shortcuts.

### Controls in the player

| Action | Input |
|---|---|
| Move, look | W A S D or arrow keys, mouse |
| Sprint, jump, crouch | Shift, Space, Ctrl or C |
| Interact (gather, open) | E |
| Inventory and crafting | Tab |
| Attack (games with combat) | Left mouse button |
| Quick save | F5 |
| Pause, resume, quit | Esc |
| Look sensitivity, invert look, field of view | Esc > Settings (saved on this computer for every game) |

### Controls in the native editor

| Action | Input |
|---|---|
| Fly | Hold right mouse button, then W A S D, Q and E; mouse wheel changes speed |
| Select, move, rotate, scale tool | Q, W, E, R |
| Use a tool | Left click an object, or drag it with Move, Rotate or Scale |
| Move along one axis | With Move, drag the X (orange) or Z (blue) handle |
| Place a catalogue asset | Assets tab: choose it, press "Place by clicking", then click on the ground |
| Focus the selection | F |
| Save pending inspector changes | Ctrl+S |
| Undo, redo | Ctrl+Z, Ctrl+Shift+Z |
| Delete the selection | Delete |
| Cancel a drag or unsaved change | Esc |

## Repository layout

| Path | Contents |
|---|---|
| `apps/platform-web/` | Web app (Next.js, React, TypeScript). `tests/e2e/` holds the browser tests. |
| `apps/game-runtime/` | Godot project: player, scripted Kiln Check, capture, and Kiln Studio, the native editor (`studio/`). |
| `services/platform-api/` | Local API (FastAPI, SQLite): projects, revisions, jobs, releases, launch bridge. |
| `engine/quanta_engine/` | Contracts, semantic validation, world generation, compiler, typed commands, director. |
| `contracts/`, `fixtures/` | JSON Schema contracts and the three showcase fixtures from the handoff. |
| `content/` | Asset catalogue, module registry and showcase specifications (data only). |
| `scripts/` | `setup.ps1`, `dev.ps1`, `stop.ps1`, `test.ps1`, and helper scripts. |
| `tests/` | Python test suites. |
| `artifacts/evidence/` | Real test outputs, benchmark data and actual screenshots. |
| `.tools/`, `.venv/`, `.quanta/` | Toolchain, Python environment, and local data. Not committed. |

Local data (database, packages, saves, logs) lives in `.quanta\`. Deleting that folder resets Kiln; run
`scripts\setup.ps1` again to re-seed the showcases.

## Documents

| Document | Purpose |
|---|---|
| [BUILD_REPORT.md](BUILD_REPORT.md) | Status of every phase and acceptance criterion, with evidence and known limitations |
| [IMPLEMENTATION_LEDGER.md](IMPLEMENTATION_LEDGER.md) | Phase-by-phase record: commands, results, evidence, deviations |
| [DECISIONS.md](DECISIONS.md) | Engineering decisions and assumptions made during the build |
| [docs/kiln/reviews/2026-12-13/](docs/kiln/reviews/2026-12-13/) | The review panel's reports, the insights report and RESPONSE.md: every finding with what was done |
| [docs/kiln/RELEASE_CHECKLIST.md](docs/kiln/RELEASE_CHECKLIST.md) | One page: what to run before a tester build goes out, and how to withdraw one |
| [docs/kiln/HOSTING_FOUNDATIONS.md](docs/kiln/HOSTING_FOUNDATIONS.md) | Design for accounts, data and queues if Kiln is ever hosted. Design only; none of it is built |
| [DEPENDENCIES.md](DEPENDENCIES.md), [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), [LICENSES/](LICENSES/README.md) | Dependency inventory, notices, and the licence texts with the list of those still missing. The first and last are generated by `scripts\inventory.py` |
| [LAUNCH_READINESS.md](LAUNCH_READINESS.md) | What is ready for launch, and the owner's checklist (company, trademark, signing, legal) |
| [BRAND_GUIDELINES.md](BRAND_GUIDELINES.md), [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md), [docs/kiln/](docs/kiln/) | Kiln brand, Dusk design system and the rebrand handover |
| [HANDOFF.md](HANDOFF.md) and the specification files beside it | The original product, design and engineering baseline (Quanta era) |

## Security boundaries in this build

- Both servers bind to `127.0.0.1` only and check the `Host` header; the API also checks `Origin` and a per-start
  bearer token on every request, and grants no cross-origin access. The browser talks to a same-origin relay and
  never holds the token.
- Game packages are data only (JSON and one height array). They are hash-verified and schema-validated by the
  compiler and again by the runtime before anything is loaded. The runtime never loads scripts, scenes, native
  libraries or resource packs from a package.
- The API starts only the pinned Godot executable (and, for an export check or when asked, the exported player),
  with an argument list, a timeout, an output limit and an allowlisted environment, and stops it with everything it
  started. No shell.
- External asset import is disabled. There is no telemetry and the app makes no network requests to other hosts.

This is a pre-alpha for local evaluation. It is not production software and has not had a security review.
