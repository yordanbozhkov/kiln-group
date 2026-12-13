# Kiln launch readiness

Tracker for taking the pre-alpha (built as "Quanta") to a provisionally launch-ready Kiln build.
Started 13 December 2026 on branch `build/kiln`, from `fffd497`. Source of the rebrand: `docs/kiln/KILN_REBRAND_HANDOVER.md`.

Status keys: `[x]` done and verified, `[~]` partly done, `[ ]` not done, `[-]` deliberately not done (reason given).

**What "provisionally ready" means here:** the product works end to end on one Windows computer, looks and reads
like Kiln, is honest about what it can and cannot do, and has passed its automated checks. It is **not** a
production service: there are no accounts, no hosting, no payments, no signed installer, and no person other than
the build has played it. Part E lists what only the owner can do.

## Review: where the build stood at the start

| Area | State at `fffd497` | Now |
|---|---|---|
| Brand | Quanta: midnight and solar yellow, Space Grotesk and Geist, hexagon logo | Kiln Dusk tokens, Unbounded and Rubik, fire-arch mark, KILN wordmark, icons |
| Web shell | 224 px sidebar, top bar with search | Header with lockup, studio hotbar on keys 1 to 6, shortcut sheet (?) |
| Components | 1 px borders, flat buttons, 6 px radii | 2 px borders, press edges, keycaps, quest cards, firing loader, solid toasts |
| Home | Hero over a runtime capture, studio tiles | Title screen with prompt console, first-run quest, world select, labelled voxel concept art |
| Job progress | Accurate stage list | Firing loader driven by the same real stages |
| Native runtime | Quanta theme, plain HUD | Dusk theme, bundled fonts, keycap prompts, quest panel, firing loader while loading |
| Native editor | Worked; no drawn handles, centre placement | Kiln Studio: X and Z move handles, click-to-place, Dusk theme |
| AI | Deterministic keyword provider only | Same by default; optional Claude interpreter behind the typed boundary; 110-case evaluation |
| Distribution | Dev scripts and a launch-tested `Quanta.exe` | `Kiln.exe` with icon and version resources; one-click `Start Kiln.cmd` |
| Launch material | Developer docs | Privacy, terms (drafts) and licences pages; brand and design docs; owner checklist below |

## A. Kiln rebrand, phase 1 (handover section 8, steps 1 to 5)

- [x] A1 Tokens: `design/tokens/kiln.json`, `kiln.css`; `quanta.json` marked superseded (D-029)
- [x] A2 Fonts: Unbounded and Rubik self-hosted on the web and bundled in Godot with the OFL texts
- [x] A3 Web components: 2 px borders, press edges, keycaps, toasts, inputs, game cards with concept-art tag
- [x] A4 Brand assets: marks, lockups, app icon, favicon, multi-size `.ico`, 512 px PNG; Quanta files archived
- [x] A5 Names in the web app, runtime, Kiln Studio, API messages and script output (checked by `tests/test_brand.py`)
- [x] A6 Godot `config/name="Kiln"`, `custom_user_dir_name` kept; a save from `fffd497` loads (`tests/test_runtime.py`)
- [x] A7 Hotbar 1 to 6, keycaps only on working shortcuts, quest cards, firing loader on real stages
- [x] A8 Copy from handover section 4 (one fire word per screen, literal errors, sentence case)
- [x] A9 Automated contrast check: 24 colour pairs in `tests/test_brand.py`, plus axe scans in the browser tests
- [x] A10 Docs: brand guide, design system, UX and product specs, README; Quanta references archived; D-029 to D-035

## B. Phase 2 names

- [x] B1 `Kiln.exe` and `kiln-server.x86_64`, export presets with icon, product name and version (D-031)

## C. Depth for launch

- [x] C1 Title-screen home with labelled voxel concept-art scenes and real captures where they exist
- [x] C2 First-run quest on the home page, driven by real project, build and library state
- [x] C3 Native runtime: Dusk menus, keycap prompts, quest panel, firing loader while loading
- [x] C4 Kiln Studio: axis handles and click-to-place, covered by the editor self-test (23 checks)
- [x] C5 Hosted interpreter (Claude), off by default, schema-bound, re-validated, tested with a fake client and an
  offline transport. **No real call has been made**: the owner should try it once with their own credential.
- [x] C6 Kiln Director evaluation: 110 cases, 110 passed against the deterministic provider (`artifacts/evidence/director-eval.md`)
- [x] C7 Privacy notice, terms and licences pages, marked draft and working name
- [x] C8 One-click start (`Start Kiln.cmd`, `Stop Kiln.cmd`); the web app rebuilds itself when its source changed
- [-] C10 Signed installer: needs a code-signing certificate in the company's name (E3)
- [x] C11 Player settings: look sensitivity, invert look and field of view under Esc > Settings, saved in the user folder, clamped on load; unit and input-probe checks

## D. Verification

See the "Kiln rebrand" section of [BUILD_REPORT.md](BUILD_REPORT.md) for the commands and results.

- [x] D1 Full `scripts/test.ps1` (273 Python, 18 browser), export with launch tests (32 unit checks, validate, playthrough), clean checkout
- [x] D2 Screenshots at 1920, 1280, mobile and native (`artifacts/evidence/screenshots/`)
- [x] D3 Build report section 12, ledger entry K1, this file

## E. Owner checklist: only you can do these

Nothing below has been started by the build. Rough order: the first four block any public use.

| # | Item | Why it matters | Notes |
|---|---|---|---|
| E1 | **Trademark search for "Kiln"** in the EU (EUIPO), UK (UKIPO) and US (USPTO), classes 9, 41 and 42 | "Kiln" is a common word and is likely used by other software. Quanta was dropped for this reason. | Use a trademark attorney. If it is not clear, the brand is replaceable: names live in copy and assets, not in code identifiers (D-029). |
| E2 | **Company registration**, then a domain and a support email | Terms, privacy notice and signing certificates need a legal entity and address. | Fill the placeholders on `/terms` and `/privacy` (search for "working name" and "draft"). |
| E3 | **Code-signing certificate** (OV or EV) for `Kiln.exe` | Unsigned executables trigger Windows SmartScreen warnings. | Godot's export can sign with `signtool`; add the certificate path to `export_presets.cfg` on the build machine only, never in the repository. |
| E4 | **Legal review** of the terms, privacy notice and licence list | They are drafts written by the build, not by a lawyer. | `THIRD_PARTY_NOTICES.md` and `DEPENDENCIES.md` list every component and declared licence. |
| E5 | **Playtesting with people** | No person other than the build has played these games. Kiln Check proves the objectives can be completed, not that they are fun. | Suggested: 5 to 8 players, each makes one game from a description and plays one showcase; watch, don't help. |
| E6 | **Re-measure performance on an idle, representative PC** | All frame-rate figures were taken on a Ryzen 5 3500U while another program used the GPU (D-026, D-027). | `scripts/benchmark.py`; record the hardware. |
| E7 | **Try the hosted interpreter once** with your own Anthropic credential | It is tested offline only. | README, "Optional: hosted interpretation with Claude". Watch `.quanta\logs\hosted-ai-usage.jsonl`. Set the daily limit before sharing a build. |
| E8 | **Decide distribution**: portable zip, installer or a store | Sets the signing, update and support work. | `scripts/export.ps1` produces `build/windows/Kiln.exe`; the web platform currently runs from the repository. |
| E9 | **Accounts, hosting and payments** | Out of scope for this local pre-alpha (see COMMERCIAL_STRATEGY and INFRASTRUCTURE). | Needs a security review before anything is exposed beyond `127.0.0.1`. |
| E10 | **Security review** by someone other than the builder | Required before any network exposure. | SECURITY_REQUIREMENTS and the "Security boundaries" section of the README describe what is in place. |
