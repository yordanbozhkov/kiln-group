# Spec 04: Art and asset handling

**Goal:** the code never cares whether a picture is a placeholder or final art. Every piece of platform art has a stable ID, and replacing a placeholder is a file swap plus one line in a manifest.

---

## 1. Platform art vs game assets

| Kind | Examples | Where it lives | Rules |
|---|---|---|---|
| **Platform art** | Logo, icons, preset covers, option illustrations, empty and error scenes, firing frames, badges, Director avatar | `assets/brand/`, `assets/icons/`, `assets/art/` in the repo; copied into the web `public/` and the Godot project at build time | Owned by Kiln; never shipped inside builders' games |
| **Game assets** | Props, buildings, nature, characters, sounds placed in builders' games | The existing asset catalogue (`content/catalogue.json`, `asset.schema.json`) | Must carry a licence that lets builders ship commercial games |

## 2. The art manifest

`art/manifest.json` (in this pack) lists every platform art item:

```json
{
  "id": "cover.forest-camp-survival",
  "file": "placeholder/covers/forest-camp-survival.png",
  "kind": "preset_cover",
  "status": "placeholder",
  "alt": "Low-poly forest clearing at dusk with a small campfire",
  "size": [1280, 720],
  "source": { "type": "generated_in_house", "by": "Claude", "date": "2026-12-13", "licence": "Kiln-owned" }
}
```

- Code references art **by ID only** (`art("cover.forest-camp-survival")`), never by file path.
- `status` is `placeholder` or `final`. While anything is a placeholder, the art shows a small "Concept art" tag wherever it appears in the product or marketing.
- `source` records provenance: an artist contract, a tool and model, or a library licence. An item can't be marked `final` without a complete `source`.
- `alt` is required. Decorative art uses `"alt": ""` and is marked `aria-hidden`.

## 3. Replacing a placeholder

1. The artist delivers the file at the same size and format (or larger, same aspect ratio).
2. Put it under `art/final/...` and update the item's `file`, `status: "final"` and `source`.
3. CI checks: the file exists, its dimensions match, `alt` is present, `source` is complete for final items, and no file outside the manifest is referenced.

## 4. Formats and sizes

| Kind | Format | Size |
|---|---|---|
| Preset covers | PNG (keep the SVG source if vector) and WebP for the web | 1280 × 720 (16:9) |
| Option illustrations | SVG preferred, otherwise PNG | 320 × 200 |
| Scenes (empty, error, offline) | SVG | 640 × 400 |
| Firing frames | SVG, one per stage | 160 × 160 |
| Badges | SVG | 96 × 96 |
| Icons | SVG on a 24 px grid | See `icons/README.md` |

Web: serve WebP or AVIF with PNG fallback and lazy-load everything below the fold. Godot: import PNGs with mipmaps off for UI, SVGs at their display scale.

## 5. Art direction (summary of the art bible to come)

Cosy isometric or low-poly dioramas at dusk, lit by the kiln's fire. Palette from the tokens: night-sky and deepwater grounds, fire for warmth and action, lantern for glow, meadow and sea for nature, mist and snow for stone and highlights. No gore, neon, photorealism or real brands. Lighting comes from the upper left; soft shadows only.

## 6. What is still needed from artists

The placeholders in `art/placeholder/` hold every slot the specs need. Final versions are needed for: 12 preset covers, about 40 option illustrations, 6 scenes, the 5 firing frames, about 10 badges, the Director avatar in 4 states, the UI sound set and the menu music. See the roadmap's art and content workstream for priorities.
