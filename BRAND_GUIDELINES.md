# Kiln brand guidelines

**Kiln is a working name.** It replaced Quanta in December 2026 (DECISIONS D-029). It has not been cleared as a
trademark: never use ® or ™, and describe it as a working name in legal and marketing copy until clearance is done.
Source of truth for the rebrand: `docs/kiln/KILN_REBRAND_HANDOVER.md`.

## Names

| Thing | Name | Notes |
|---|---|---|
| Product | Kiln | The wordmark is set in capitals (KILN); running text always says "Kiln". |
| Native editor | Kiln Studio | |
| Player side | Kiln Play | Navigation label "Play". |
| Interpreter and edit assistant | Kiln Director | Labelled with the provider actually used (deterministic, or Claude when the owner turns it on). |
| Automated playthrough | Kiln Check | Only "passed" after the real runtime completed every objective. |
| Studios | Game, World, Gameplay, Asset, Character, Sound Studio | Character and Sound are planned and shown locked. |

Internal identifiers keep their pre-rebrand names on purpose (`quanta_engine`, `quanta_api`, `QUANTA_*` variables,
`X-Quanta-Client`, `quanta.*` storage keys, the `QuantaPreAlpha` save folder). Renaming them would move player data.

## Voice

Direct, warm, a little playful; never cute when something went wrong. Sentence case everywhere.

| Moment | Copy |
|---|---|
| Tagline | Build the game you've always wanted to play. |
| Brand line (marketing and loading screens) | Fire up a world. |
| Prompt label | What should we fire up? |
| Primary build button | Fire it (with an Enter keycap where Enter works) |
| Empty state | Your first world is waiting for the fire. |
| While building | Firing your world. plus the real stage, e.g. "Shaping the terrain." |
| Success, only after Kiln Check passed | Fired and ready to play. |
| Unsupported | That mechanic isn't ready for the kiln yet. |
| Errors | Literal: what failed and what to do. No metaphor. |
| Destructive actions | Name the target: "Delete Pine Hollow". |

At most one fire word per screen, and never in errors, costs, permissions or destructive actions.

## Logo

Files in `assets/brand/`, from the Kiln starter pack. Every wordmark is outlined, so no font is needed.

| Folder | Files |
|---|---|
| `logo/` | `kiln-mark-color.svg` (fire arch with a lantern voxel), `kiln-mark-snow.svg` and `kiln-mark-night.svg` (one colour), `kiln-lockup-snow.svg`, `kiln-lockup-night.svg`, `kiln-lockup-color-on-light.svg`, `kiln-wordmark-snow.svg`, `kiln-wordmark-night.svg`, each with a 1024 px PNG |
| `app-icons/` | `kiln-app-icon.svg`, PNGs from 32 to 1024 px, `kiln-app-icon.ico` (16 to 256 px), `godot-icon.png` |
| `web/` | `favicon.ico`, `favicon.svg`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `og-image.png` (1200 x 630) |
| top level | `logo-horizontal.svg`, `symbol-*.svg`, `app-icon.svg`: copies under the pre-rebrand names so old references keep working |

Clear space is a quarter of the mark's height; minimum size 16 px for the mark and 96 px for the lockup. Never
stretch, recolour, add an outline, glow or gradient. Icons: `assets/icons/` (74 icons, 24 px grid, 2 px stroke; rules
in its README). `scripts/sync_assets.py` copies all of this into the web app and the Godot project. Superseded files
are in `archive-quanta/` and `archive-kiln-phase1/` for history only.

## Imagery

Real runtime captures for anything playable. Anything else is labelled "Concept art" on the image itself. The voxel
dioramas use the scene palette (water #3A64A8, sand #F2D58A, grass #8CD47E, rock #C3CDDD, trees #4E9A55). Never
invent player counts, ratings, progress or prices.
