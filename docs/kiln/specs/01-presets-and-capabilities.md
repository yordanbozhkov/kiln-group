# Spec 01: Presets and the capability registry

**Goal:** a builder describes their game by choosing from menus before the first prompt. Every choice is checked against what the engine can really generate.

**Files in this pack:** `contracts/preset.schema.json`, `contracts/capability-registry.schema.json`, `data/capabilities.json` (registry seed), `data/presets/*.json` (12 gallery presets), `reference/capability_check.py` and `reference/validate_pack.py`.

Build this first. The New Game screen (Spec 02), the Kiln Director, Kiln Check, Discover and the marketing site all read from it.

---

## 1. Concepts

| Term | Meaning |
|---|---|
| **Preset** | An engine-neutral record of New Game choices: camera, genre, loops, art style, mood, world, players, platforms and engine. It's the seed of a game blueprint. |
| **Gallery preset** | A preset curated by Kiln (`origin: kiln_gallery`), shown as a card with cover art and, where one exists, a playable showcase. |
| **Saved preset** | A builder's own choices saved for reuse (`origin: builder_saved`). |
| **Capability registry** | One record per option (dimension + value) with a support status for each engine and the mapping into the game contracts. |
| **Support status** | `ready` (generated today), `preview` (generated, but with known gaps), `coming` (on the roadmap, not generated), `unavailable` (not suited to this engine). |

User-facing labels for the statuses are **Ready**, **Preview**, **Coming** and **Not in this engine**.

## 2. Where the files go

Contracts follow the existing convention in `contracts/README.md` (JSON Schema draft 2020-12, `$id` under `https://quanta.invalid/contracts/`). Keep the internal `quanta.invalid` identifiers until the planned internal rename.

```
contracts/preset.schema.json
contracts/capability-registry.schema.json
content/capabilities.json          <- from data/capabilities.json
content/presets/<preset_id>.json   <- from data/presets/
```

Add both schemas to `scripts/sync_contracts.py` (or the equivalent in each repo) so the API, web types and Godot loader stay in sync.

## 3. The capability registry

### 3.1 Seed status (verify before launch)

The seed in `data/capabilities.json` was built from the current contracts: `world.schema.json` (biomes forest, island and industrial; sizes 256 m and 512 m; lighting day, overcast and dusk), `game.schema.json` (genres survival, exploration and scavenging) and `content/modules.json` (module support states). In short:

| Dimension | Ready on Godot today | Preview | Everything else |
|---|---|---|---|
| Camera | First person (the current movement module) | | Coming |
| Genre | Survival, exploration, scavenging | Settlement (Codex runtime only) | Coming |
| Loops | Gathering, crafting, combat (no promised enemies), quests (objectives module) | | Coming |
| Art style | Low-poly (confirm against the asset catalogue) | | Coming; realistic is Not in this engine |
| Biome | Forest, island, industrial | | Coming |
| World size | Small (256 m), medium (512 m) | | Large is Coming |
| Time of day | Day, overcast, dusk | | Night and changing are Coming |
| Weather | Clear (no weather field in world.schema yet) | | Coming |
| Players | Single player | | Co-op Coming; MMO Not in this engine |
| Platform | Windows | Linux (build exists, unverified) | Coming; consoles Not in this engine |

**Task:** before launch, run each Ready option through a real generation and Kiln Check, then correct the seed. A status may only become `ready` when Kiln Check passes on a real run.

### 3.2 Rules

- The registry is **data**, loaded at start-up and versioned (`registry_version`). The UI never hard-codes a status.
- An option that isn't in the registry is treated as `unavailable`, never as ready.
- `maps_to` holds the engine-specific mapping into the game contracts. For example, `biome.forest` maps to `world.biome = "forest"` and `loop.quests` maps to the `objectives` module. The blueprint compiler uses it; the UI ignores it.
- `requires_modules` lists module IDs that must be enabled. The compiler adds them and their dependencies, following `module.schema.json` dependency rules.
- Changes to the registry ship with a version bump and a changelog line. Marketing pages and the Director read the same file, so nothing claims more than the runtime does.

## 4. The preset

### 4.1 Fields

See `contracts/preset.schema.json`. Required fields: `schema_version`, `preset_id`, `preset_version`, `origin`, `camera`, `genre`, `loops`, `art_style`, `mood`, `world`, `players`, `platforms` and `engine`. In v1, `engine` is always `"godot"`. In v2 it may be `null` until the engine recommender or the builder picks one.

### 4.2 From preset to blueprint

When the builder confirms the New Game screen:

1. Validate the preset against `preset.schema.json`.
2. Run the capability check for the chosen engine (§5). Refuse to generate if `can_generate` is false.
3. Build the generation request: the preset, plus the builder's first prompt, plus `registry_version`.
4. The compiler applies `maps_to` for every choice to produce the initial `game.json` and `world.json`, then lets the AI fill everything the preset doesn't fix (story, items, recipes, entities, objectives).
5. Store the preset (with `preset_version` and `registry_version`) on the project, so a project always knows which choices and which registry created it.
6. The Kiln Director treats the preset as constraints. A later prompt that conflicts with it ("make it a racing game") gets a proposal to change the preset, with its capability check, not a silent change.

### 4.3 Saved presets

- **Save these choices as a preset** on the Review step writes a `builder_saved` preset to the builder's account.
- Saved presets appear first in the gallery under "Yours".
- Sharing saved presets in Discover comes later. Plan the `origin` and an `author_id` (to be added to the schema then).

## 5. The capability check

Reference implementation: `reference/capability_check.py`. Port it to the platform API and mirror it in the web client for instant feedback.

- Flatten the preset into (dimension, value) choices.
- Look each one up in the registry for the selected engine.
- `overall` is the worst status found (ready < preview < coming < unavailable).
- `can_generate` is true when `overall` is `ready` or `preview`.
- For each choice that isn't ready, `alternatives` lists the engines where it is ready. In v1 this is always empty; in v2 it powers the "Ready in Unreal" hint.

**Preview** choices generate, but the Review step shows what's limited, using the registry `note`.
**Coming** choices can still be picked as a wish. They are stored in the project as `wishes` for roadmap planning, and the Review step lists them as "not built yet". They never block other choices.
**Unavailable** choices are shown but can't be selected. They explain why ("Not a good fit for Godot; Unreal in v2").

## 6. API (platform-api)

| Method and path | Purpose |
|---|---|
| `GET /api/capabilities?engine=godot` | Registry for one engine, with ETag caching |
| `GET /api/presets` | Gallery presets plus the builder's saved presets, each with its precomputed check |
| `POST /api/presets/check` | Body: a preset. Returns the check result |
| `POST /api/presets` | Save a builder preset |
| `POST /api/projects` | Accepts `{ preset, prompt }`. Validates, checks, then starts generation |

Errors follow the existing API style. A blocked check returns `422` with the blocking choices and their notes.

## 7. Tests

- `reference/validate_pack.py` as a CI step: schemas valid, every preset value exists in the registry, every preset tagged `launch` is fully `ready`.
- Unit tests for the check: unknown value, preview only, coming plus ready, unavailable.
- An end-to-end test per launch preset: create the project from the preset, generate, run Kiln Check, open the game in the player.
- A test that loads a project created before presets existed (no preset stored) and treats it as `origin: blank`.
