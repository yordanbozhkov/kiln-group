# Kiln icons

74 icons drawn for Kiln on a 24 px grid with a 2 px stroke, square caps and mitred joins, in `currentColor`. `preview.png` shows them all.

| File | Use |
|---|---|
| `svg/<name>.svg` | One file per icon. Import as React components (SVGR) or inline them |
| `sprite.svg` | All icons as `<symbol id="k-<name>">`, for `<svg><use href="/icons/sprite.svg#k-play"/></svg>` |
| `icons.json` | Machine-readable list: name, group and file |

Groups: Studios (the six hotbar studios), Navigation, Actions, Status and Kiln (product concepts such as kiln, fire, director, kiln-check, quest, inventory, release, kiln-cloud).

## Rules

- **Colour** comes from the parent text colour: `snow` by default, `haze` when muted, `fire` only for the active hotbar slot or the primary action. Never recolour individual strokes.
- **Sizes:** 18 px in buttons and inputs, 20 px in menus, 26–28 px in hotbar slots. Keep the stroke at 2 px at 24 px; scale the whole icon, not the stroke, for other sizes.
- **Accessibility:** decorative icons get `aria-hidden="true"`. An icon-only button needs an `aria-label` naming the action ("Undo", not "Arrow").
- **Godot:** import the SVGs with "Scale" set for the target size, or convert them to `.png` at 1x and 2x. Tint them with `modulate` using the colour tokens.
- **New icons** follow the same grid, stroke and caps. Keep 2 px clear of the edge (draw within 2..22) and avoid details smaller than 2 px.
- **Replace the lucide icons** in the web app with these where a Kiln icon exists. Lucide may stay for anything missing, set to stroke width 2.
