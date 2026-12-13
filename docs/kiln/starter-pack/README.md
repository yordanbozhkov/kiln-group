# Kiln starter pack

Everything Claude Code and Codex need for the next phase after the rebrand: brand asset files, fonts, the Kiln icon set, build specs, preset and capability data, reference code and placeholder art.

**Start with `KILN_NEXT_STEPS_HANDOVER.md`.** It is the task list. The specs explain each task in detail.

## Contents

| Folder or file | What it holds |
|---|---|
| `KILN_NEXT_STEPS_HANDOVER.md` | Task list for this phase, in order, with "done when" checks |
| `brand/logo/` | Kiln mark (colour, snow, night), lockups and wordmarks. All text is **outlined**, so no font is needed. SVG plus 1024 px PNG |
| `brand/app-icons/` | App icon SVG, PNGs from 32 to 1024 px, Windows `.ico` (16 to 256 px), Godot icon |
| `brand/web/` | `favicon.ico`, `favicon.svg`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, Open Graph image (1200 × 630) |
| `fonts/` | Unbounded and Rubik: variable TTFs for Godot, `.woff2` subsets (latin, latin-ext, cyrillic) for the web, OFL licences, setup guide |
| `icons/` | 74 Kiln icons (24 px grid, 2 px stroke): one SVG each, a sprite, `icons.json`, a preview sheet and rules |
| `specs/01-presets-and-capabilities.md` | The preset model, the capability registry, the capability check, API and tests |
| `specs/02-new-game-flow.md` | The New Game screen: entry points, eight steps, Review, states, copy, acceptance criteria |
| `specs/03-game-ui-components.md` | Game-style components for every section, builder levels, firing loader, companion panel |
| `specs/04-art-and-assets.md` | How platform art is referenced by ID, replaced and checked |
| `contracts/` | `preset.schema.json` and `capability-registry.schema.json` (JSON Schema 2020-12) |
| `data/capabilities.json` | Capability registry seed: 67 options, statuses for Godot, Unity and Unreal |
| `data/presets/` | 12 gallery presets: 7 launch (ready today), 1 preview, 4 coming |
| `reference/capability_check.py` | Reference implementation of the capability check, to port into the API |
| `reference/validate_pack.py` | Validates every preset and the registry; use it in CI |
| `art/manifest.json` | Every piece of platform art, by ID, with alt text and provenance |
| `art/placeholder/` | Placeholder art: 12 preset covers, 19 option illustrations, 6 scenes, 5 firing frames, 5 badges, 4 Kiln Director states |

## Checked

- `python reference/validate_pack.py` passes (needs `pip install jsonschema`).
- All SVGs render; PNG and ICO sizes are as listed.
- Fonts are the official Google Fonts sources and Fontsource 5.3.1 builds, licensed under the SIL Open Font License 1.1.

## Not in this pack (needs artists)

Final brand illustrations, preset covers, the Kiln Director character, UI sounds and menu music. The placeholders hold every slot so screens can be built now and the art swapped later without code changes.
