# Security review: web relay, API, packages and native New game

> Simulated review. Written by an AI reviewer acting as a senior application security engineer, from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

## Verdict

**7.5 / 10** for a local-only pre-alpha. The basics are better than most products at this stage. Requests are checked for Host and Origin at both layers. The token is random and compared in constant time. JSON parsing rejects duplicate keys, deep nesting and oversized bodies. SQL is parameterised. Game packages are an allowlist of hashed data files that the API and the runtime each verify. In the browser I could not break the relay with rebinding, a foreign origin, encoded paths or the image optimiser. The main weakness is design rather than a bug: the relay's checks are browser hints, so the bearer token protects nothing from a local non-browser process. That model has to be replaced, not hardened, before anything is hosted.

## What I tested

- About 45 curl probes against Sandbox B (web 3116, API 8796), covering Host, Origin, `Sec-Fetch-Site`, `X-Quanta-Client`, `x-middleware-subrequest`, `X-Forwarded-Host`, encoded and dot-segment paths, query passthrough, body depth and size, duplicate and unknown keys, CORS preflight, and the `/_next/image` optimiser.
- One sandbox project (`p-f9c8865496e3`) with HTML, BBCode and a right-to-left override in its name, rendered in headless Chrome, plus a dump of localStorage, sessionStorage and cookies.
- Code reading: `route.ts`, `proxy.ts`, `next.config.ts`, `lib/api.ts`, `app.py`, `config.py`, `store.py`, `bridge.py`, `hosted_ai.py`, `compiler.py`, `canonical.py`, `package_loader.gd`, `new_game.gd`, `scripts/setup.ps1`, `scripts/_common.ps1`, `scripts/dev.ps1`, `toolchain.json`, `package.json`, `pyproject.toml`.
- I did not call launch, playtest, editor or studio endpoints, as the brief requires.

## Findings

**1. Medium locally, high for the hosted future: the relay gives any local process full API access without the token.** OBSERVED.
`curl -s http://127.0.0.1:3116/api/q/settings`, sent with no headers, returned 200 and the full settings. `curl -X PUT -H "Origin: http://127.0.0.1:3116" -H "X-Quanta-Client: web" -H "Content-Type: application/json" -d '{"ui_volume":40}' .../api/q/settings` returned 200. A browser cannot forge either check, but any process on the machine can. That includes other Windows users and a script started by a compromised npm package in another project. The same route reaches `POST /releases/{id}/launch` and `POST /studio/new-game` (INFERRED from `route.ts` lines 25-31 and `app.py` 1109-1172; not called). So the per-run token (`config.py` 51) only guards port 8796, while port 3116 holds it and exposes everything.
*Fix:* for local builds, bind the relay to a secret that only the browser holds, for example an HttpOnly, SameSite=Strict cookie set when `dev.ps1` opens the first page through a one-time URL. Reject GETs that lack `Sec-Fetch-Site: same-origin`. For hosted builds, replace this with real sessions and CSRF tokens. Do not carry `X-Quanta-Client` forward as an authentication factor.

**2. Medium for the hosted future, low locally: the CSP allows `'unsafe-inline'` scripts.** OBSERVED in `curl -I http://127.0.0.1:3116/`: `script-src 'self' 'unsafe-inline'`. With this policy, an XSS bug becomes full script execution. React escaping held in my test (finding 6), so this is defence in depth, not an open hole.
*Fix:* issue a per-request nonce in `proxy.ts` and use `'nonce-…' 'strict-dynamic'`. Next supports this pattern.

**3. Low: project names accept bidi and control characters.** OBSERVED. `POST /api/q/projects` with name `sec-<img …> [b]bold[/b] ‮dlrow` was stored, and the page shows it with the U+202E override active. `clean_name` (`app.py` 222-226) only collapses whitespace, while `display_name` (`app.py` 61) does reject non-printable characters. In a shared Discover listing this allows title spoofing.
*Fix:* apply the `isprintable()` rule in `clean_name` too, and strip the U+202A-202E and U+2066-2069 ranges from names, preset titles and release titles.

**4. Low: the API accepts `Host: testserver` in normal runs.** OBSERVED. `curl -H "Host: testserver" http://127.0.0.1:8796/health` returned 200. The source is `config.py` 38, which adds `"testserver"` unconditionally. On Windows, LLMNR or NetBIOS can resolve a single-label name to a LAN attacker, which gives a small rebinding opening. The token still protects every route except `/health`.
*Fix:* add `testserver` only from the test fixture.

**5. Low: the API grants CORS to the web origin, but no browser code ever calls it directly.** OBSERVED. An `OPTIONS /settings` with `Origin: http://127.0.0.1:3116` returned `access-control-allow-origin` and allowed `Authorization` (`app.py` 131-135). The browser never holds the token, so this grant is unused attack surface.
*Fix:* remove the CORS block from the API. Only the relay talks to it.

**6. Info, good result: stored text renders safely.** OBSERVED. The project heading and `kiln.last_project` in localStorage both show the literal `<img src=x onerror=…>`, and no `img[src=x]` element was created (screenshot `shots/2325092-xss-project.png` in my scratch folder). The only `dangerouslySetInnerHTML` (`components/ui.tsx` 37) renders static icon SVG from `lib/kiln-icons`. The native studio uses no `RichTextLabel` or BBCode, so names cannot inject markup there either.

**7. Low: child Godot processes inherit the API's whole environment except `QUANTA_*`.** INFERRED from `bridge.py` 68-72. When hosted AI is enabled, `ANTHROPIC_API_KEY` is passed to every game window.
*Fix:* build the child environment from an allowlist (`SYSTEMROOT`, `TEMP`, `PATH`, and the token only when `with_token` is set).

**8. Low: the native New game screen trusts `package_ref` from the API.** INFERRED from `new_game.gd` 675: `_drafts.path_join(String(res["data"]["package_ref"]))` is not checked against the 64-hex pattern. The API URL is pinned to `http://127.0.0.1:<int>` (line 129), and the package loader still verifies the allowlist, hashes and symlinks, so this is defence in depth.
*Fix:* check the value against `^[0-9a-f]{64}$` before joining it.

**9. Low: `npm ci` runs dependency install scripts.** INFERRED from `scripts/setup.ps1` 59. Exact pins, the lockfile, `uv sync --locked` and SHA-256/512 checks on Node, uv and Godot are all in place.
*Fix:* add `--ignore-scripts` if no dependency needs a postinstall step. Otherwise allowlist the ones that do.

## What is done well

- The relay checks Host itself instead of trusting only `proxy.ts`. My rebinding Host, `x-middleware-subrequest` and `/_next/image?url=/api/q/...` attempts all returned 403. The image optimiser answered with "internal response is invalid".
- Path segments are restricted to `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$`, and `redirect: "error"` is set. `%2F`, `%5C`, `%3F`, a leading dot and absolute-URL segments all returned 400. A `%2e%2e` segment is resolved by the URL parser before routing, so it only ever reaches another `/api/q` route.
- `parse_strict` rejects duplicate keys and non-finite literals, and has a 32-level depth limit. Depths of 400 and 100,000 both returned a clean 400, a 1.1 MB body returned 413, and unknown setting keys returned 400.
- Both the compiler (`_safe_join`, junction and symlink checks, atomic staging) and the GDScript loader verify packages against an exact file allowlist with sizes and hashes. Package contents never reach `load()` or a process argument.
- The token is 32 bytes from `RandomNumberGenerator`, lives only in the environment, is removed from the shell in `finally`, is redacted from runtime output, and goes to Godot through the environment rather than argv. No token appeared in any response, in `artifacts/`, `docs/` or `scripts/`.
- Error messages name only a relative log path. The API log records the path without the query string.
- Saved presets (50), usage events (20,000) and hosted AI calls (100 a day) all have caps.

## Recommended next steps

1. Bind the relay to a browser-held secret and require `Sec-Fetch-Site` on GETs (finding 1). Medium effort.
2. Write the hosted authentication design now, before any sharing work, so the relay pattern does not become the production model. Large effort.
3. Use a nonce-based CSP (finding 2). Small effort.
4. Apply one text-sanitising rule to names, titles and preset titles (finding 3). Small effort.
5. Remove the API CORS grant and `testserver`, and build child environments from an allowlist (findings 4, 5 and 7). Small effort.
6. Validate `package_ref` in the native client and add `--ignore-scripts` (findings 8 and 9). Small effort.

## Not covered

- Launch, playtest, editor and studio endpoints were not exercised (brief rule), so I made no runtime process tests.
- Godot `HTTPRequest` redirect behaviour and the hosted AI request path were not tested live.
- I made no dependency CVE scan, because it needs an outside service.
- The Windows file ACLs on `.quanta/` and their visibility to other local users were not checked.
