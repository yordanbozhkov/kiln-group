# Dependency inventory

Package tables generated on 2026-12-13 from `uv.lock` and `apps/platform-web/package-lock.json` with the functions in
`scripts/inventory.py`, plus two columns: what each package is used for, and whether it is installed on this Windows
setup. Licences are copied from each package's own metadata and have not been legally reviewed. The toolchain table
and the notes below are maintained by hand until `scripts/inventory.py` writes them (running it now would restore the
old toolchain rows). The licence notices for everything that ships are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Toolchain (downloaded into `.tools/` by `scripts/setup.ps1`, checksums pinned in `toolchain.json`)

| Tool | Version | Licence | Use |
|---|---|---|---|
| Godot Engine | 4.7.2-stable | MIT (as stated by `godot --help`) | Runs every game: native runtime and editor. **Runs the product** |
| Node.js | 26.15.0 | MIT; bundles components under their own licences (see its `LICENSE`) | Runs the web app server (`scripts/dev.ps1`) and builds it. **Runs the product** |
| CPython | 3.13 pinned; 3.13.18 installed (managed by uv) | PSF-2.0 (see its `LICENSE.txt`) | Runs the platform API, compiler and tests. **Runs the product** |
| uv | 0.13.15 | Apache-2.0 OR MIT, to confirm (no licence file in `.tools/uv`) | Installs Python and the Python packages during setup |

## Notes

- **LGPL code in the web app.** `sharp` (used by Next.js for image optimisation) loads the prebuilt Windows binary
  `@img/sharp-win32-x64`, declared `Apache-2.0 AND LGPL-3.0-or-later`. Its `lib/` folder contains
  `libvips-42.dll` and `libvips-cpp-8.18.8.dll` (libvips 8.18.8, LGPL-3.0-or-later) together with libraries listed in
  its `versions.json` and README, several of them LGPL (glib, pango, fribidi, libheif, librsvg, libexif, proxy-libintl).
  Only the Apache-2.0 text ships in that package. See THIRD_PARTY_NOTICES.md.
- **Other platforms.** The npm lockfile lists builds for every platform; only the rows marked "yes" are installed on
  Windows x64. `httpx2-jsfetch` is not installed on Windows.
- **Optional hosted AI.** `anthropic` and the packages marked "optional: hosted-ai group" are installed only with
  `uv sync --group hosted-ai` (or `scripts\setup.ps1 -HostedAI`); setup keeps them once installed.
- **Removed.** `@fontsource-variable/rubik` and `@fontsource-variable/unbounded` are no longer dependencies; the web
  fonts are self-hosted files (see THIRD_PARTY_NOTICES.md).

## Python packages (36)

| Package | Version | Licence (as declared) | Use | Installed here |
|---|---|---|---|---|
| annotated-doc | 0.0.7 | MIT | transitive; runtime (API) | yes |
| annotated-types | 0.8.0 | MIT | transitive; runtime (API) | yes |
| anthropic | 2.17.0 | Apache Software License | direct; optional: hosted-ai group | yes |
| anyio | 4.16.0 | MIT | transitive; runtime (API) | yes |
| attrs | 26.1.0 | MIT | transitive; runtime (API) | yes |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) | transitive; development and tests only | yes |
| click | 8.5.1 | BSD-3-Clause | transitive; runtime (API) | yes |
| colorama | 0.4.6 | BSD License | transitive; development and tests only | yes |
| docstring-parser | 0.18.0 | MIT License | transitive; optional: hosted-ai group | yes |
| fastapi | 0.168.0 | MIT | direct; runtime (API) | yes |
| h11 | 0.16.0 | MIT License | transitive; runtime (API) | yes |
| httpcore | 1.0.9 | BSD-3-Clause | transitive; development and tests only | yes |
| httpcore2 | 2.18.1 | BSD-3-Clause | transitive; optional: hosted-ai group | yes |
| httpx | 0.29.0 | BSD-3-Clause | direct; development and tests only | yes |
| httpx2 | 2.18.1 | BSD-3-Clause | transitive; optional: hosted-ai group | yes |
| httpx2-jsfetch | 1.0 | to confirm (not installed on Windows) | transitive; optional: hosted-ai group | no |
| idna | 3.22 | BSD-3-Clause | transitive; runtime (API) | yes |
| iniconfig | 2.3.1 | MIT | transitive; development and tests only | yes |
| jiter | 0.19.0 | MIT | transitive; optional: hosted-ai group | yes |
| jsonschema | 4.26.0 | MIT | direct; runtime (API) | yes |
| jsonschema-specifications | 2025.9.1 | MIT | transitive; runtime (API) | yes |
| opentelemetry-api | 1.46.1 | Apache-2.0 | transitive; runtime (API) | yes |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | transitive; development and tests only | yes |
| pluggy | 1.7.0 | MIT License | transitive; development and tests only | yes |
| pydantic | 2.14.4 | MIT | transitive; runtime (API) | yes |
| pydantic-core | 2.50.5 | MIT | transitive; runtime (API) | yes |
| pygments | 2.21.0 | BSD-2-Clause | transitive; development and tests only | yes |
| pytest | 9.2.0 | MIT | direct; development and tests only | yes |
| referencing | 0.37.0 | MIT | transitive; runtime (API) | yes |
| rpds-py | 2026.9.1 | MIT | transitive; runtime (API) | yes |
| sniffio | 1.3.1 | MIT License, Apache Software License | transitive; optional: hosted-ai group | yes |
| starlette | 1.10.0 | BSD-3-Clause | transitive; runtime (API) | yes |
| truststore | 0.10.5 | MIT | transitive; optional: hosted-ai group | yes |
| typing-extensions | 4.16.0 | PSF-2.0 | transitive; runtime (API) | yes |
| typing-inspection | 0.4.5 | MIT | transitive; runtime (API) | yes |
| uvicorn | 0.56.0 | BSD-3-Clause | direct; runtime (API) | yes |

## npm packages (97)

| Package | Version | Licence (as declared) | Use | Installed here |
|---|---|---|---|---|
| @axe-core/playwright | 4.14.1 | MPL-2.0 | direct, development only | yes |
| @emnapi/runtime | 1.11.3 | MIT | transitive | no (other platform) |
| @img/colour | 1.1.0 | MIT | transitive | yes |
| @img/sharp-darwin-arm64 | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-darwin-x64 | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-freebsd-wasm32 | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-libvips-darwin-arm64 | 1.3.5 | LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-libvips-darwin-x64 | 1.3.5 | LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-libvips-linux-arm | 1.3.5 | LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-libvips-linux-arm64 | 1.3.5 | LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-libvips-linux-ppc64 | 1.3.5 | LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-libvips-linux-riscv64 | 1.3.5 | LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-libvips-linux-s390x | 1.3.5 | LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-libvips-linux-x64 | 1.3.5 | LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-libvips-linuxmusl-arm64 | 1.3.5 | LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-libvips-linuxmusl-x64 | 1.3.5 | LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-linux-arm | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-linux-arm64 | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-linux-ppc64 | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-linux-riscv64 | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-linux-s390x | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-linux-x64 | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-linuxmusl-arm64 | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-linuxmusl-x64 | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-wasm32 | 0.35.6 | Apache-2.0 AND LGPL-3.0-or-later AND MIT | transitive | no (other platform) |
| @img/sharp-webcontainers-wasm32 | 0.35.6 | Apache-2.0 | transitive | no (other platform) |
| @img/sharp-win32-arm64 | 0.35.6 | Apache-2.0 AND LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-win32-ia32 | 0.35.6 | Apache-2.0 AND LGPL-3.0-or-later | transitive | no (other platform) |
| @img/sharp-win32-x64 | 0.35.6 | Apache-2.0 AND LGPL-3.0-or-later | transitive | yes |
| @next/env | 16.5.1 | MIT | transitive | yes |
| @next/safe-image-optimization | 0.0.5 | MIT | transitive | yes |
| @next/safe-image-optimization-darwin-arm64 | 0.0.5 | MIT | transitive | no (other platform) |
| @next/safe-image-optimization-darwin-x64 | 0.0.5 | MIT | transitive | no (other platform) |
| @next/safe-image-optimization-freebsd-wasm | 0.0.5 | MIT | transitive | no (other platform) |
| @next/safe-image-optimization-linux-arm64-gnu | 0.0.5 | MIT | transitive | no (other platform) |
| @next/safe-image-optimization-linux-arm64-musl | 0.0.5 | MIT | transitive | no (other platform) |
| @next/safe-image-optimization-linux-riscv64-gnu | 0.0.5 | MIT | transitive | no (other platform) |
| @next/safe-image-optimization-linux-x64-gnu | 0.0.5 | MIT | transitive | no (other platform) |
| @next/safe-image-optimization-linux-x64-musl | 0.0.5 | MIT | transitive | no (other platform) |
| @next/safe-image-optimization-webcontainers-wasm | 0.0.5 | MIT | transitive | no (other platform) |
| @next/safe-image-optimization-win32-arm64-msvc | 0.0.5 | MIT | transitive | no (other platform) |
| @next/safe-image-optimization-win32-x64-msvc | 0.0.5 | MIT | transitive | yes |
| @next/swc-darwin-arm64 | 16.5.1 | MIT | transitive | no (other platform) |
| @next/swc-darwin-x64 | 16.5.1 | MIT | transitive | no (other platform) |
| @next/swc-linux-arm64-gnu | 16.5.1 | MIT | transitive | no (other platform) |
| @next/swc-linux-arm64-musl | 16.5.1 | MIT | transitive | no (other platform) |
| @next/swc-linux-x64-gnu | 16.5.1 | MIT | transitive | no (other platform) |
| @next/swc-linux-x64-musl | 16.5.1 | MIT | transitive | no (other platform) |
| @next/swc-win32-arm64-msvc | 16.5.1 | MIT | transitive | no (other platform) |
| @next/swc-win32-x64-msvc | 16.5.1 | MIT | transitive | yes |
| @playwright/test | 1.66.0 | Apache-2.0 | direct, development only | yes |
| @swc/helpers | 0.5.24 | Apache-2.0 | transitive | yes |
| @types/node | 26.6.12 | MIT | direct, development only | yes |
| @types/react | 19.3.3 | MIT | direct, development only | yes |
| @types/react-dom | 19.3.0 | MIT | direct, development only | yes |
| @typescript/typescript-aix-ppc64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-darwin-arm64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-darwin-x64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-freebsd-arm64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-freebsd-x64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-linux-arm | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-linux-arm64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-linux-loong64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-linux-mips64el | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-linux-ppc64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-linux-riscv64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-linux-s390x | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-linux-x64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-netbsd-arm64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-netbsd-x64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-openbsd-arm64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-openbsd-x64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-sunos-x64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-win32-arm64 | 7.0.2 | Apache-2.0 | transitive, development only | no (other platform) |
| @typescript/typescript-win32-x64 | 7.0.2 | Apache-2.0 | transitive, development only | yes |
| axe-core | 4.14.1 | MPL-2.0 | transitive, development only | yes |
| baseline-browser-mapping | 2.11.44 | Apache-2.0 | transitive | yes |
| caniuse-lite | 1.0.30001833 | CC-BY-4.0 | transitive | yes |
| client-only | 0.0.1 | MIT | transitive | yes |
| csstype | 3.2.4 | MIT | transitive, development only | yes |
| detect-libc | 2.1.2 | Apache-2.0 | transitive | yes |
| nanoid | 3.3.20 | MIT | transitive | yes |
| next | 16.5.1 | MIT | direct | yes |
| picocolors | 1.1.1 | ISC | transitive | yes |
| playwright | 1.66.0 | Apache-2.0 | transitive | yes |
| playwright-core | 1.66.0 | Apache-2.0 | transitive | yes |
| postcss | 8.5.23 | MIT | transitive | yes |
| react | 19.3.1 | MIT | direct | yes |
| react-dom | 19.3.1 | MIT | direct | yes |
| scheduler | 0.28.0 | MIT | transitive | yes |
| semver | 7.8.6 | ISC | transitive | yes |
| sharp | 0.35.6 | Apache-2.0 | transitive | yes |
| source-map-js | 1.3.0 | BSD-3-Clause | transitive | yes |
| styled-jsx | 5.1.6 | MIT | transitive | yes |
| tslib | 2.9.1 | 0BSD | transitive | no (other platform) |
| typescript | 7.0.2 | Apache-2.0 | direct, development only | yes |
| undici-types | 8.9.0 | MIT | transitive, development only | yes |
