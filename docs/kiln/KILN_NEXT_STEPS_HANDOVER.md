# Kiln next steps: handover for Claude Code and Codex

**Status:** approved, 13 December 2026. **Follows:** `Kiln rebrand handover.md` (phase 1). **Applies to:** both working copies.

The rebrand gave Kiln its name, tokens and components. This phase starts three workstreams from the Kiln roadmap:

1. **Real brand assets** everywhere: logo files, app icons, fonts, the Kiln icon set.
2. **New Game setup with presets**, backed by an engine-neutral capability registry.
3. **Game-style sections**: the components that make each part of Kiln feel like a game's menus.

Everything needed is in this pack. Read `README.md` for the file map, then the four specs in `specs/`. This file is the task list.

---

## Ground rules (unchanged from the rebrand)

- User-facing first; internal identifiers (`quanta_*` packages, `quanta.invalid` schema IDs, storage keys) stay until the planned internal rename.
- Never lose player data. New project fields are optional, with migrations for old projects.
- No invented numbers anywhere: statuses come from the capability registry, stats from recorded events.
- Every placeholder picture keeps its "Concept art" tag until it's replaced with final art.
- Commit each step separately; keep the full test, e2e and export suites green.
- Log each step in `DECISIONS.md` and the build report.

## Step 1: Brand assets (small, do first)

- Copy `brand/` into `assets/brand/`, keeping the existing file names as copies so references don't break:
  - `logo-horizontal.svg` ← `brand/logo/kiln-lockup-snow.svg` (now **outlined**, no font needed)
  - `symbol-solar.svg` and `symbol-color.svg` ← `brand/logo/kiln-mark-color.svg`
  - `symbol-white.svg` ← `brand/logo/kiln-mark-snow.svg`; `symbol-black.svg` ← `brand/logo/kiln-mark-night.svg`
  - `app-icon.svg` ← `brand/app-icons/kiln-app-icon.svg`
- Web: `brand/web/favicon.ico`, `favicon.svg`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png` and `og-image.png` go into `public/`. Wire them in the root layout metadata (icons, Open Graph image, web manifest).
- Windows: use `brand/app-icons/kiln-app-icon.ico` for exported executables and the launcher (set it in `export_presets.cfg` and the launcher build).
- Godot: `brand/app-icons/godot-icon.png` (512 px) as `config/icon`.
- Fonts: follow `fonts/README.md`. Self-host or use the pinned Fontsource packages on the web; bundle the variable TTFs in Godot with `FontVariation` resources. Add both OFL licences to `THIRD_PARTY_NOTICES.md`.
- Icons: copy `icons/` into `assets/icons/`. Replace lucide icons with Kiln icons where one exists (see `icons/README.md`). The six studio icons go into the hotbar.

**Done when:** no old Quanta logo files are referenced, the favicon and app icons show the kiln mark, and both fonts load from local files in web and Godot.

## Step 2: Capability registry and presets (Spec 01)

- Add `contracts/preset.schema.json` and `contracts/capability-registry.schema.json` beside the existing contracts; include them in contract sync.
- Add `content/capabilities.json` (from `data/capabilities.json`) and `content/presets/*.json`.
- **Verify the seed** against the runtime: generate and run Kiln Check for every option marked `ready`, and correct any that fail. Note the differences between the two repos (settlement and barter exist only in the Codex runtime; mark them `preview` or `ready` per repo).
- Port `reference/capability_check.py` into the platform API; add the API endpoints in Spec 01 §6.
- Make the blueprint compiler accept a preset and apply each choice's `maps_to`.
- Store the preset and `registry_version` on new projects; treat old projects as `origin: blank`.
- Add `reference/validate_pack.py` (adapted to the repo paths) to CI.

**Done when:** `POST /api/projects` with any `launch` preset generates a game that passes Kiln Check, and a blocked preset returns 422 with its blocking choices.

## Step 3: New Game screen (Spec 02)

- Build the components it needs first (Spec 03 §1 and §7): OptionCard, StatusBadge, PresetCard, StepStrip, PickedSettingsBar, FiringLoader.
- Build `/new` with its eight steps, the Review step and the capability check, using the placeholder art referenced through `art/manifest.json` IDs (Spec 04).
- Wire every entry point: homepage prompt, "New game", empty save slot, Remix from Discover.
- Mirror the flow in the native Studio, using the same registry and presets.

**Done when:** the acceptance criteria in Spec 02 §8 pass.

## Step 4: Game-style sections (Spec 03)

In this order: SaveSlotCard (Projects), CompanionPanel (Kiln Director), QuestToast, InventoryGrid (asset library), QuestLog with setup quests, EditionCard (releases), PlayerCard with builder levels, OptionsMenu, GameOverScreen, UI sound hooks (silent until sounds exist).

**Done when:** each section uses its component, works by keyboard, and has a reduced-motion test.

## Step 5: Art plumbing (Spec 04)

- Copy `art/` into `assets/art/` and expose an `art(id)` helper on web and in Godot that reads `art/manifest.json`.
- Add the CI check for the manifest (files exist, sizes, alt text, provenance for final items).

## Out of scope for this phase

New engines (v2), Kiln Cloud, online co-op, new gameplay modules (third person, RPG systems, 2D). These need their own specs. The New Game screen shows them honestly as Coming.

## Questions to raise with the owner, not decide alone

- Which art style the current asset catalogue really is (the seed assumes low-poly).
- Whether settlement should become a `game.schema` genre in the Claude Code repo, to match the Codex runtime.
- Any registry option that fails verification and would remove a launch preset.
