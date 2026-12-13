# Third-party notices

Kiln's own source (Kiln is a working name; the project was called Quanta until December 2026), game specifications, world generator, prefab definitions and brand vectors in this repository
are original project work. Nothing below is modified; each item is used under its own licence. Versions and declared
licences were read on 2026-12-13 from the lockfiles, `toolchain.json` and each installed package's own metadata
(`node_modules\<package>\package.json`, the Python `*.dist-info` folders). They have not been legally reviewed.
"To confirm" marks a licence that could not be confirmed from the installed package itself. Full licence texts are not
copied here: the last column says where each one is in the installed tree after `scripts\setup.ps1`. The complete
pinned list, including packages for other platforms, is in [DEPENDENCIES.md](DEPENDENCIES.md).

## Runtimes that run the product

These are downloaded by `scripts\setup.ps1` into `.tools\` (not committed) and run Kiln itself, not only its development.

| Component | Version | Licence | Licence text in the installed tree | What it runs |
|---|---|---|---|---|
| Godot Engine | 4.7.2-stable | MIT (stated by `Godot_v4.7.2-stable_win64_console.exe --help`); bundles third-party components listed in Godot's own `COPYRIGHT.txt` | Not present: the Godot download contains only the executables. To confirm: add Godot's `LICENSE.txt` and `COPYRIGHT.txt` | Every game window, Kiln Studio, game checks and exports |
| Node.js | 26.15.0 | MIT; bundled components under their own licences | `.tools\node-v26.15.0-win-x64\LICENSE` | The web app server (`next start`) and its build |
| npm (bundled with Node.js) | 11.21.3 | Artistic-2.0 | `.tools\node-v26.15.0-win-x64\node_modules\npm\LICENSE` | Installs the web packages during setup |
| CPython | 3.13.18 (3.13 pinned) | PSF-2.0, with the licences of bundled components in the same file | `.tools\python\cpython-3.13.18-windows-x86_64-none\LICENSE.txt` | The local platform API, compiler and world generator |
| uv | 0.13.15 | Apache-2.0 OR MIT, to confirm (no licence file in the download) | Not present in `.tools\uv` | Installs Python and the Python packages during setup |

## Web application (npm packages installed on Windows x64)

| Package | Version | Licence (as declared) | Licence text in the installed tree |
|---|---|---|---|
| @img/colour | 1.1.0 | MIT | `apps\platform-web\node_modules\@img\colour\LICENSE.md` |
| @img/sharp-win32-x64 | 0.35.6 | Apache-2.0 AND LGPL-3.0-or-later | `apps\platform-web\node_modules\@img\sharp-win32-x64\LICENSE` |
| @next/env | 16.5.1 | MIT | `apps\platform-web\node_modules\@next\env\license.md` |
| @next/safe-image-optimization | 0.0.5 | MIT | `apps\platform-web\node_modules\@next\safe-image-optimization\license.md` |
| @next/safe-image-optimization-win32-x64-msvc | 0.0.5 | MIT | `apps\platform-web\node_modules\@next\safe-image-optimization-win32-x64-msvc\license.md` |
| @next/swc-win32-x64-msvc | 16.5.1 | MIT | `apps\platform-web\node_modules\@next\swc-win32-x64-msvc\license.md` |
| @swc/helpers | 0.5.24 | Apache-2.0 | `apps\platform-web\node_modules\@swc\helpers\LICENSE` |
| baseline-browser-mapping | 2.11.44 | Apache-2.0 | `apps\platform-web\node_modules\baseline-browser-mapping\LICENSE.txt` |
| caniuse-lite | 1.0.30001833 | CC-BY-4.0 | `apps\platform-web\node_modules\caniuse-lite\LICENSE` |
| client-only | 0.0.1 | MIT | none in the package; licence declared in `apps\platform-web\node_modules\client-only\package.json` |
| detect-libc | 2.1.2 | Apache-2.0 | `apps\platform-web\node_modules\detect-libc\LICENSE` |
| nanoid | 3.3.20 | MIT | `apps\platform-web\node_modules\nanoid\LICENSE` |
| next | 16.5.1 | MIT | `apps\platform-web\node_modules\next\license.md` |
| picocolors | 1.1.1 | ISC | `apps\platform-web\node_modules\picocolors\LICENSE` |
| postcss | 8.5.23 | MIT | `apps\platform-web\node_modules\postcss\LICENSE` |
| react | 19.3.1 | MIT | `apps\platform-web\node_modules\react\LICENSE` |
| react-dom | 19.3.1 | MIT | `apps\platform-web\node_modules\react-dom\LICENSE` |
| scheduler | 0.28.0 | MIT | `apps\platform-web\node_modules\scheduler\LICENSE` |
| semver | 7.8.6 | ISC | `apps\platform-web\node_modules\semver\LICENSE` |
| sharp | 0.35.6 | Apache-2.0 | `apps\platform-web\node_modules\sharp\LICENSE` |
| source-map-js | 1.3.0 | BSD-3-Clause | `apps\platform-web\node_modules\source-map-js\LICENSE` |
| styled-jsx | 5.1.6 | MIT | `apps\platform-web\node_modules\styled-jsx\license.md` |

`@next/swc-win32-x64-msvc` is the compiler used by the web build; it stays in the installed tree.

### Libraries inside sharp's Windows binary (LGPL)

`@img/sharp-win32-x64` 0.35.6 is declared `Apache-2.0 AND LGPL-3.0-or-later`. Its `lib\` folder holds
`libvips-42.dll` and `libvips-cpp-8.18.8.dll`, a prebuilt **libvips 8.18.8 (LGPL-3.0-or-later)** with the libraries
whose versions are listed in `apps\platform-web\node_modules\@img\sharp-win32-x64\versions.json`. The package README
(same folder) lists their licences: glib, pango, fribidi, libheif, librsvg, libexif and proxy-libintl under LGPLv3;
cairo under MPL 1.1; aom, cgif, expat, fontconfig, freetype, harfbuzz, highway, lcms, libarchive, libffi, libimagequant,
libnsgif, libpng, libtiff, libultrahdr, libwebp, libxml2, mozjpeg, pixman and zlib-ng under permissive licences.
The libraries are separate DLLs loaded at run time and are not modified.

Licence text: only the Apache-2.0 text is present (`apps\platform-web\node_modules\@img\sharp-win32-x64\LICENSE`).
**To confirm before any distribution:** add the LGPL-3.0 (and GPL-3.0 it incorporates), MPL-1.1 and the permissive
licence texts for these libraries, and where their source code can be obtained (the sharp-libvips project).

## Local platform API (Python packages, runtime)

| Package | Version | Licence (as declared) | Licence text in the installed tree |
|---|---|---|---|
| annotated-doc | 0.0.7 | MIT | `.venv\Lib\site-packages\annotated_doc-0.0.7.dist-info\licenses\LICENSE` |
| annotated-types | 0.8.0 | MIT | `.venv\Lib\site-packages\annotated_types-0.8.0.dist-info\licenses\LICENSE` |
| anyio | 4.16.0 | MIT | `.venv\Lib\site-packages\anyio-4.16.0.dist-info\licenses\LICENSE` |
| attrs | 26.1.0 | MIT | `.venv\Lib\site-packages\attrs-26.1.0.dist-info\licenses\LICENSE` |
| click | 8.5.1 | BSD-3-Clause | `.venv\Lib\site-packages\click-8.5.1.dist-info\licenses\LICENSE.txt` |
| fastapi | 0.168.0 | MIT | `.venv\Lib\site-packages\fastapi-0.168.0.dist-info\licenses\LICENSE` |
| h11 | 0.16.0 | MIT License | `.venv\Lib\site-packages\h11-0.16.0.dist-info\licenses\LICENSE.txt` |
| idna | 3.22 | BSD-3-Clause | `.venv\Lib\site-packages\idna-3.22.dist-info\licenses\LICENSE.md` |
| jsonschema | 4.26.0 | MIT | `.venv\Lib\site-packages\jsonschema-4.26.0.dist-info\licenses\COPYING` |
| jsonschema-specifications | 2025.9.1 | MIT | `.venv\Lib\site-packages\jsonschema_specifications-2025.9.1.dist-info\licenses\COPYING` |
| opentelemetry-api | 1.46.1 | Apache-2.0 | `.venv\Lib\site-packages\opentelemetry_api-1.46.1.dist-info\licenses\LICENSE` |
| pydantic | 2.14.4 | MIT | `.venv\Lib\site-packages\pydantic-2.14.4.dist-info\licenses\LICENSE` |
| pydantic-core | 2.50.5 | MIT | `.venv\Lib\site-packages\pydantic_core-2.50.5.dist-info\licenses\LICENSE` |
| referencing | 0.37.0 | MIT | `.venv\Lib\site-packages\referencing-0.37.0.dist-info\licenses\COPYING` |
| rpds-py | 2026.9.1 | MIT | `.venv\Lib\site-packages\rpds_py-2026.9.1.dist-info\licenses\LICENSE` |
| starlette | 1.10.0 | BSD-3-Clause | `.venv\Lib\site-packages\starlette-1.10.0.dist-info\licenses\LICENSE.md` |
| typing-extensions | 4.16.0 | PSF-2.0 | `.venv\Lib\site-packages\typing_extensions-4.16.0.dist-info\licenses\LICENSE` |
| typing-inspection | 0.4.5 | MIT | `.venv\Lib\site-packages\typing_inspection-0.4.5.dist-info\licenses\LICENSE` |
| uvicorn | 0.56.0 | BSD-3-Clause | `.venv\Lib\site-packages\uvicorn-0.56.0.dist-info\licenses\LICENSE.md` |

## Optional hosted interpreter (Python group `hosted-ai`)

Installed only with `uv sync --locked --group hosted-ai` or `scripts\setup.ps1 -HostedAI`, and used only when the
owner turns it on. `httpx2-jsfetch`, also in this group's lockfile entries, is not installed on Windows.

| Package | Version | Licence (as declared) | Licence text in the installed tree |
|---|---|---|---|
| anthropic | 2.17.0 | Apache Software License (package classifier); the package also ships LICENSE-MIT, to confirm | `.venv\Lib\site-packages\anthropic-2.17.0.dist-info\licenses\LICENSE`, `.venv\Lib\site-packages\anthropic-2.17.0.dist-info\licenses\LICENSE-MIT` |
| docstring-parser | 0.18.0 | MIT License | `.venv\Lib\site-packages\docstring_parser-0.18.0.dist-info\licenses\LICENSE.md` |
| httpcore2 | 2.18.1 | BSD-3-Clause | `.venv\Lib\site-packages\httpcore2-2.18.1.dist-info\licenses\LICENSE.md` |
| httpx2 | 2.18.1 | BSD-3-Clause | `.venv\Lib\site-packages\httpx2-2.18.1.dist-info\licenses\LICENSE.md` |
| jiter | 0.19.0 | MIT | `.venv\Lib\site-packages\jiter-0.19.0.dist-info\licenses\LICENSE` |
| sniffio | 1.3.1 | MIT License, Apache Software License | `.venv\Lib\site-packages\sniffio-1.3.1.dist-info\LICENSE`, `.venv\Lib\site-packages\sniffio-1.3.1.dist-info\LICENSE.APACHE2`, `.venv\Lib\site-packages\sniffio-1.3.1.dist-info\LICENSE.MIT` |
| truststore | 0.10.5 | MIT | `.venv\Lib\site-packages\truststore-0.10.5.dist-info\licenses\LICENSE` |

## Fonts and engine components

| Component | Where it is used | Licence | Source |
|---|---|---|---|
| Unbounded and Rubik (variable TTFs from the Google Fonts sources) | Native runtime and Kiln Studio text, bundled in `apps/game-runtime/assets/fonts/` with `Unbounded-OFL.txt` and `Rubik-OFL.txt` | SIL Open Font License 1.1 | Kiln starter pack `fonts/`, unmodified; source of truth `assets/fonts/` |
| Godot default UI font (Open Sans) | Fallback only, if a bundled font cannot be read | SIL Open Font License 1.1 | Bundled with Godot |
| Jolt Physics | Physics engine selected in the Godot project (bundled with Godot) | MIT | Bundled with Godot |
| Rubik (variable `.woff2`: Latin, Latin Extended, Cyrillic, Latin italic) | Web interface text, self-hosted from `public/fonts/` | SIL Open Font License 1.1 (`assets/fonts/rubik/OFL.txt`) | Fontsource 5.3.1 builds from the Kiln starter pack, unmodified |
| Unbounded (variable `.woff2`: Latin, Latin Extended, Cyrillic) | Web display headings, self-hosted from `public/fonts/` | SIL Open Font License 1.1 (`assets/fonts/unbounded/OFL.txt`) | Fontsource 5.3.1 builds from the Kiln starter pack, unmodified |

Fonts are served from the application itself. The product makes no request to any font, script, analytics or image
host: the Content-Security-Policy allows only `'self'`.

## Development and test only (installed, not used by the running product)

| Package | Version | Licence (as declared) | Licence text in the installed tree |
|---|---|---|---|
| @axe-core/playwright | 4.14.1 | MPL-2.0 | `apps\platform-web\node_modules\@axe-core\playwright\LICENSE` |
| @playwright/test | 1.66.0 | Apache-2.0 | `apps\platform-web\node_modules\@playwright\test\LICENSE`, `apps\platform-web\node_modules\@playwright\test\NOTICE` |
| @types/node | 26.6.12 | MIT | `apps\platform-web\node_modules\@types\node\LICENSE` |
| @types/react | 19.3.3 | MIT | `apps\platform-web\node_modules\@types\react\LICENSE` |
| @types/react-dom | 19.3.0 | MIT | `apps\platform-web\node_modules\@types\react-dom\LICENSE` |
| @typescript/typescript-win32-x64 | 7.0.2 | Apache-2.0 | `apps\platform-web\node_modules\@typescript\typescript-win32-x64\LICENSE`, `apps\platform-web\node_modules\@typescript\typescript-win32-x64\NOTICE.txt` |
| axe-core | 4.14.1 | MPL-2.0 | `apps\platform-web\node_modules\axe-core\LICENSE`, `apps\platform-web\node_modules\axe-core\LICENSE-3RD-PARTY.txt` |
| csstype | 3.2.4 | MIT | `apps\platform-web\node_modules\csstype\LICENSE` |
| playwright | 1.66.0 | Apache-2.0 | `apps\platform-web\node_modules\playwright\LICENSE`, `apps\platform-web\node_modules\playwright\NOTICE` |
| playwright-core | 1.66.0 | Apache-2.0 | `apps\platform-web\node_modules\playwright-core\LICENSE`, `apps\platform-web\node_modules\playwright-core\NOTICE` |
| typescript | 7.0.2 | Apache-2.0 | `apps\platform-web\node_modules\typescript\LICENSE`, `apps\platform-web\node_modules\typescript\NOTICE.txt` |
| undici-types | 8.9.0 | MIT | `apps\platform-web\node_modules\undici-types\LICENSE` |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) | `.venv\Lib\site-packages\certifi-2026.11.20.dist-info\licenses\LICENSE` |
| colorama | 0.4.6 | BSD License | `.venv\Lib\site-packages\colorama-0.4.6.dist-info\licenses\LICENSE.txt` |
| httpcore | 1.0.9 | BSD-3-Clause | `.venv\Lib\site-packages\httpcore-1.0.9.dist-info\licenses\LICENSE.md` |
| httpx | 0.29.0 | BSD-3-Clause | `.venv\Lib\site-packages\httpx-0.29.0.dist-info\licenses\LICENSE.md` |
| iniconfig | 2.3.1 | MIT | `.venv\Lib\site-packages\iniconfig-2.3.1.dist-info\licenses\LICENSE` |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | `.venv\Lib\site-packages\packaging-26.4.dist-info\licenses\LICENSE`, `.venv\Lib\site-packages\packaging-26.4.dist-info\licenses\LICENSE.APACHE`, `.venv\Lib\site-packages\packaging-26.4.dist-info\licenses\LICENSE.BSD` |
| pluggy | 1.7.0 | MIT License | `.venv\Lib\site-packages\pluggy-1.7.0.dist-info\licenses\LICENSE` |
| pygments | 2.21.0 | BSD-2-Clause | `.venv\Lib\site-packages\pygments-2.21.0.dist-info\licenses\AUTHORS`, `.venv\Lib\site-packages\pygments-2.21.0.dist-info\licenses\LICENSE` |
| pytest | 9.2.0 | MIT | `.venv\Lib\site-packages\pytest-9.2.0.dist-info\licenses\LICENSE` |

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
