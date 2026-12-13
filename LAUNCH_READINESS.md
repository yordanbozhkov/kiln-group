# Kiln launch readiness

Working tracker for taking the pre-alpha (built as "Quanta") to a provisionally launch-ready Kiln build.
Started 13 December 2026 on branch `build/kiln`, from `fffd497`. Source of the rebrand: `docs/kiln/KILN_REBRAND_HANDOVER.md`.

Status keys: `[x]` done and verified, `[~]` partly done, `[ ]` not started, `[-]` deliberately not done (reason given).

## Review: where the build stood at the start

| Area | State at `fffd497` | Gap to Kiln and launch |
|---|---|---|
| Brand | Quanta: midnight + solar yellow, Space Grotesk + Geist, hex-cluster logo | Whole visual system and every visible name |
| Web shell | 224 px sidebar, top bar with search | Hotbar navigation with number keys, Kiln lockup, keycaps |
| Components | 1 px borders, flat buttons, 6 px radii | 2 px borders, press edges, keycaps, quest cards, firing loader, new toasts |
| Home | Hero over a runtime capture, studio tiles | Title-screen "world select", prompt console, voxel concept art |
| Job progress | Accurate stage list | Firing loader mapped to the real stages |
| Native runtime | Quanta theme constants, plain HUD | Dusk theme, Unbounded + Rubik, keycap prompts, firing loader on loading |
| Native editor | Works, self-tested; no drawn handles, centre placement | Dusk theme, Kiln Studio name, axis handles, click-to-place |
| AI | Deterministic keyword provider only | Hosted provider adapter behind the typed boundary (off by default), evaluation suite |
| Distribution | Dev scripts + launch-tested `Quanta.exe` export | `Kiln.exe`, icon, a portable package a non-developer can start |
| Launch material | Docs for developers | Privacy and terms drafts, licences page, launch checklist for the owner |

## Work items

### A. Kiln rebrand, phase 1 (handover §8 steps 1–5)

- [ ] A1 Tokens: `design/tokens/kiln.json`, `kiln.css`; quanta files marked superseded
- [ ] A2 Fonts: Unbounded + Rubik on the web (self-hosted Fontsource) and in Godot (bundled with OFL texts)
- [ ] A3 Web components: 2 px borders, press edge, keycap, toasts, inputs, game card with concept-art tag and fire Play
- [ ] A4 Brand assets: marks, lockups, app icon, favicon, multi-size `.ico`, 512 px PNG for Godot
- [ ] A5 Names: every visible Quanta / Game Director / Game Check (web, runtime, editor, API messages, script output)
- [ ] A6 Godot `config/name` = Kiln with `custom_user_dir_name` kept; test that a previous-build save still loads
- [ ] A7 Hotbar navigation (1–6), keycaps on real shortcuts only, quest cards, firing loader on real stages
- [ ] A8 Copy from handover §4 (one fire word per screen, literal errors)
- [ ] A9 Automated contrast check on key screens
- [ ] A10 Docs: brand, design system, UX, product, README; old renders archived; DECISIONS entry

### B. Phase 2 names

- [ ] B1 `Kiln.exe`, `kiln-server.x86_64`, export presets with the icon; every script and test reference

### C. Depth for launch

- [ ] C1 Title-screen home with voxel concept-art dioramas (labelled)
- [ ] C2 First-run quest card driven by real state
- [ ] C3 Native runtime: Dusk menus, HUD keycap prompts, loading firing loader, player settings
- [ ] C4 Native editor: axis handles, click-to-place
- [ ] C5 Hosted AI provider adapter, disabled by default, schema-validated, tested with a fake transport
- [ ] C6 Director evaluation suite (110 cases per AI_ARCHITECTURE.md) run against the deterministic provider
- [ ] C7 Launch pages: privacy notice, terms draft, licences (all marked draft / working name)
- [ ] C8 Portable Windows package with a one-click start
- [ ] C9 Owner launch checklist (company, trademark, signing, hosting, legal review)

### D. Verification

- [ ] D1 Full `scripts/test.ps1`, export launch tests, clean checkout
- [ ] D2 Screenshots at 1920, 1280, mobile and native
- [ ] D3 Build report "Kiln rebrand" section, ledger, this file final
