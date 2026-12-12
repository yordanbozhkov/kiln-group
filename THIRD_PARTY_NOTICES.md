# Third-party notices

Quanta's own source, game specifications, world generator, prefab definitions and brand vectors in this repository
are original project work. Nothing below is modified; each item is used under its own licence. The complete list of
pinned packages with versions and declared licences is in [DEPENDENCIES.md](DEPENDENCIES.md), generated from the
lockfiles by `scripts/inventory.py`. Licences were read from package metadata and have not been legally reviewed.

## Shipped in or loaded by the running product

| Component | Where it is used | Licence | Source |
|---|---|---|---|
| Godot Engine 4.7.2 | Native runtime and editor executable (downloaded by `scripts/setup.ps1`, not committed) | MIT; bundles third-party components listed in Godot's own `COPYRIGHT.txt` | https://godotengine.org |
| Godot default UI font (Open Sans) | Text in the native runtime and editor | SIL Open Font License 1.1 | Bundled with Godot |
| Jolt Physics | Physics engine selected in the Godot project (bundled with Godot) | MIT | Bundled with Godot |
| Next.js, React, React DOM | Web application | MIT | npm |
| Geist Sans and Geist Mono (`geist` package) | Web interface and monospace text | SIL Open Font License 1.1 | npm, self-hosted from the package |
| Space Grotesk Variable (`@fontsource-variable/space-grotesk`) | Web display headings | SIL Open Font License 1.1 | npm, self-hosted from the package |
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
- **Brand.** The Quanta vectors in `assets/brand/` were supplied with the handoff. No registered-trademark symbol is
  used and no other company's marks, product names or imagery appear in the product.
- **Concept references.** Images supplied in the handoff under `assets/` and `design/` are art direction only. They
  are not displayed by the product and are kept separate from the actual screenshots in
  `artifacts/evidence/screenshots/`.
- **No generated code as content.** Game packages contain JSON and one raw height array. The runtime never loads
  scripts, scenes, native libraries or resource packs from a package.
