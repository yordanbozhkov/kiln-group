# Bundled fonts

| File | Family | Licence | Source |
|---|---|---|---|
| `Unbounded-Variable.ttf` | Unbounded (variable weight; Latin, Latin Extended, Cyrillic) | SIL Open Font License 1.1, `Unbounded-OFL.txt` | Google Fonts source, from the Kiln starter pack |
| `Rubik-Variable.ttf` | Rubik (variable weight; Latin, Latin Extended, Cyrillic, Hebrew, Arabic) | SIL Open Font License 1.1, `Rubik-OFL.txt` | Google Fonts source, from the Kiln starter pack |

Unmodified copies of `assets/fonts/` at the repository root, written by `scripts/sync_assets.py`. The theme
(`ui/quanta_theme.gd`) preloads them as imported `FontFile` resources and makes one `FontVariation` per weight, so
they are packed into exported builds. MSDF is off: the variable fonts' overlapping contours render with holes under
Godot's MSDF generator, and dynamic rasterisation is already crisp at every size.
