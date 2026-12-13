# Fonts

Both families are licensed under the SIL Open Font License 1.1 (see `OFL.txt` in each folder). They can be bundled in the web app, the native Studio, the player and shipped games. Keep `OFL.txt` next to the files and list both fonts in `THIRD_PARTY_NOTICES.md`.

| Family | Role | Weights used | Files |
|---|---|---|---|
| Unbounded | Display: titles, game names, quest titles, Kiln Director name | 700, 800 | `unbounded/Unbounded-Variable.ttf` (all weights), web subsets as `.woff2` |
| Rubik | Interface: all other text | 400, 500, 600, 700 | `rubik/Rubik-Variable.ttf`, `rubik/Rubik-Italic-Variable.ttf`, web subsets as `.woff2` |

The `.woff2` files are variable fonts split by script: `latin`, `latin-ext` and `cyrillic` (Ukrainian and Russian), so the web only downloads what a page uses.

## Web

Either install the pinned packages `@fontsource-variable/unbounded@5.3.1` and `@fontsource-variable/rubik@5.3.1` (the same files), or self-host from this folder:

```css
@font-face {
  font-family: "Unbounded";
  src: url("/fonts/unbounded-latin-wght-normal.woff2") format("woff2-variations");
  font-weight: 200 900;
  font-style: normal;
  font-display: swap;
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD;
}
@font-face {
  font-family: "Unbounded";
  src: url("/fonts/unbounded-cyrillic-wght-normal.woff2") format("woff2-variations");
  font-weight: 200 900;
  font-style: normal;
  font-display: swap;
  unicode-range: U+0301, U+0400-045F, U+0490-0491, U+04B0-04B1, U+2116;
}
/* Repeat the same pattern for latin-ext and for Rubik (weights 300 900, plus the italic file). */

:root {
  --font-display: "Unbounded", "Arial Black", system-ui, sans-serif;
  --font-ui: "Rubik", system-ui, -apple-system, "Segoe UI", sans-serif;
}
```

Preload only the two latin files on the first page: `<link rel="preload" href="/fonts/rubik-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>`.

## Godot

1. Copy `Unbounded-Variable.ttf` and `Rubik-Variable.ttf` into `res://assets/fonts/`.
2. Create a `FontVariation` resource for each weight you need (Rubik 400, 500, 600, 700; Unbounded 700, 800). Set `variation_opentype = {"wght": <weight>}`.
3. In the theme builder (`quanta_theme.gd` or its Kiln successor), set `Theme.default_font` to Rubik 400, and assign Unbounded 800 to title labels through a theme type variation such as `TitleLabel`.
4. Turn on MSDF rendering for display sizes above 32 px, so large titles stay crisp when scaled.
