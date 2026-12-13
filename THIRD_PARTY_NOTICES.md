# Third-party notices

Kiln's own source (Kiln is a working name; the project was called Quanta until December 2026), game specifications, world generator, prefab definitions and brand vectors in this repository
are original project work. Nothing below is modified; each item is used under its own licence. The complete list of
pinned packages with versions and declared licences is in [DEPENDENCIES.md](DEPENDENCIES.md), generated from the
lockfiles by `scripts/inventory.py`. Licences were read from package metadata and have not been legally reviewed.

## Shipped in or loaded by the running product

| Component | Where it is used | Licence | Source |
|---|---|---|---|
| Godot Engine 4.7.2 | Native runtime and editor executable (downloaded by `scripts/setup.ps1`, not committed) | MIT; bundles third-party components listed in Godot's own `COPYRIGHT.txt` | https://godotengine.org |
| Unbounded and Rubik (variable TTFs from the Google Fonts sources) | Native runtime and Kiln Studio text, bundled in `apps/game-runtime/assets/fonts/` with `Unbounded-OFL.txt` and `Rubik-OFL.txt` | SIL Open Font License 1.1 | Kiln starter pack `fonts/`, unmodified; source of truth `assets/fonts/` |
| Godot default UI font (Open Sans) | Fallback only, if a bundled font cannot be read | SIL Open Font License 1.1 | Bundled with Godot |
| Jolt Physics | Physics engine selected in the Godot project (bundled with Godot) | MIT | Bundled with Godot |
| Next.js, React, React DOM | Web application | MIT | npm |
| Rubik (variable `.woff2`: Latin, Latin Extended, Cyrillic, Latin italic) | Web interface text, self-hosted from `public/fonts/` | SIL Open Font License 1.1 (`assets/fonts/rubik/OFL.txt`) | Fontsource 5.3.1 builds from the Kiln starter pack, unmodified |
| Unbounded (variable `.woff2`: Latin, Latin Extended, Cyrillic) | Web display headings, self-hosted from `public/fonts/` | SIL Open Font License 1.1 (`assets/fonts/unbounded/OFL.txt`) | Fontsource 5.3.1 builds from the Kiln starter pack, unmodified |
| Anthropic Python SDK (`anthropic` 2.17.0) and its dependencies | Optional hosted interpreter, installed only with `uv sync --group hosted-ai` and used only when the owner turns it on | MIT (see inventory) | PyPI |
| FastAPI, Starlette, Pydantic, Uvicorn and their dependencies | Local platform API | MIT / BSD-3-Clause (see inventory) | PyPI |
| jsonschema, referencing, rpds-py | Contract validation | MIT | PyPI |

Fonts are served from the application itself. The product makes no request to any font, script, analytics or image
host: the Content-Security-Policy allows only `'self'`.

## Development and test only (not part of the running product)

| Component | Use | Licence |
|---|---|---|
| Playwright (`@playwright/test`) | Browser end-to-end tests, driving the locally installed Chrome | Apache-2.0 |
| axe-core (`@axe-core/playwright`) | Automated accessibility checks in the browser tests | MPL-2.0 |
| TypeScript, `@types/*` | Type checking | Apache-2.0 / MIT |
| pytest, httpx | Python tests | MIT / BSD-3-Clause |
| Node.js, uv, CPython | Toolchain | MIT / Apache-2.0 OR MIT / PSF-2.0 |

## Content

- **Game assets.** Every asset in the built-in catalogue is an original composition of primitive shapes defined as
  data in `content/catalogue.json`. There are no third-party meshes, textures, animations, audio files or fonts in game
  packages. Provenance is recorded per asset and shown in Asset Studio.
- **Brand.** The Kiln vectors in `assets/brand/` come from the Kiln rebrand handover (Appendix C); the `.ico` and PNG were rasterised from them with Godot. The earlier Quanta vectors are archived in `assets/brand/archive-quanta/`. No registered-trademark symbol is
  used and no other company's marks, product names or imagery appear in the product.
- **Concept references.** Images supplied in the handoff under `assets/` and `design/` are art direction only. They
  are not displayed by the product and are kept separate from the actual screenshots in
  `artifacts/evidence/screenshots/`.
- **No generated code as content.** Game packages contain JSON and one raw height array. The runtime never loads
  scripts, scenes, native libraries or resource packs from a package.
