# Frontend engineering review: apps/platform-web

> Simulated review. Written by an AI reviewer acting as a staff frontend engineer (React, Next.js, TypeScript, web performance), from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

## Verdict

**7 / 10.** The web app is small (about 9,200 lines), strict TypeScript, with almost no dependencies, and its relay security is better than most production apps I have inherited. The main weakness is architectural: almost every page renders an empty shell and fetches its data after hydration. That causes the measured layout shift, generic titles, soft 404s and duplicate requests. The second weakness is caching: runtime screenshots of about 490 KB each are served `no-store` and downloaded again on every view. Nothing here blocks hands-on testing. Items 1 to 4 should be fixed before anyone else takes ownership.

## What I tested

- **Code:** the routing, data-loading, polling and listener code in `app/`, `components/` and `lib/`, plus the config files and `globals.css`. A script counted CSS class usage and units.
- **Build:** the existing `.next/static` output, not rebuilt.
- **Browser measurements** on Sandbox A, at 1366x768 and `--mobile`, on four pages. An `eval` step read navigation and resource timing, LCP and layout-shift entries (`PerformanceObserver`, `buffered: true`) and the DOM size. A second `eval` counted requests over 10 idle seconds.
- **Robustness:**
  - Error pages: unknown and malformed project ids, an unknown route, an unknown game, `/new/bogus`.
  - New game: reload, then back and forward.
  - Second tab: a conflicting `game.describe` posted from inside the page.
  - Polling: one build, with navigation away during it.

## Measurements

Headless Chrome on a shared, loaded machine, one run per cell. Good for relative weight, layout shift and request patterns. They are not real-world timings and do not cover INP.

| Page | Viewport | TTFB ms | FCP ms | LCP ms (element) | CLS (shifts) | Requests | Transfer KB | JS decoded KB | DOM nodes | Requests in 10 s idle |
|---|---|---|---|---|---|---|---|---|---|---|
| `/` | 1366x768 | 138 | 480 | 896 (img) | 0.004 (4) | 61 | 1,413 (images 1,035) | 780 | 490 | 0 |
| `/new` | 1366x768 | 21 | 236 | 236 (p) | 0.001 (2) | 78 | 862 | 780 | 487 | 0 |
| `/projects` | 1366x768 | 15 | 220 | 552 (img) | **0.180** (3) | 69 | 1,290 (images 911) | 780 | 1,369 | 0 |
| `/projects/sector_17` | 1366x768 | 33 | 192 | 344 (p) | **0.151** (3) | 62 | 395 | 838 | 418 | 0 |
| `/` | mobile | 26 | 444 | 444 (h1) | 0 | 43 | 1,053 (images 730) | 650 | 470 | 0 |
| `/new` | mobile | 19 | 160 | 160 (p) | 0 | 58 | 519 | 700 | 496 | 0 |
| `/projects` | mobile | 20 | 244 | 244 (p) | 0 | 56 | 658 | 726 | 1,376 | 0 |
| `/projects/sector_17` | mobile | 27 | 184 | 300 (p) | 0 | 49 | 352 | 733 | 412 | 0 |

Other figures:
- **Build output:** 40 JS files totalling 1,166 KB in `.next/static`. The largest chunks are 230 KB (React DOM), 171 KB (Next runtime) and 113 KB. There is one 56 KB CSS file.
- **Requests per page load:** 16 to 27 RSC prefetches per load on mobile. Only two fonts load, 85 KB together.
- **Job polling:** a running job was polled 11 times in 8 s. After client-side navigation away, no further requests were made.

## Findings

1. **Medium: runtime screenshots are never cached and are oversized.** OBSERVED: `GET /api/q/releases/r-e7bf…/capture` returns a 493,306-byte `image/png` with `Cache-Control: no-store`. The images are 1280x720 and displayed at about 350x199 (`naturalWidth` in the eval). They are content-addressed by `manifest_hash` (`app.py:1082`), so they never change. They account for 73% of home-page transfer, and every visit downloads them again. Change: send `private, max-age=31536000, immutable` (or an ETag equal to the manifest hash) from the API, and let the relay pass it through (`route.ts:120`). Also generate a 640 px WebP thumbnail for cards.
2. **Medium: layout shift on desktop data pages.** OBSERVED: CLS is 0.180 on `/projects` and 0.151 on the project page, above the 0.1 "good" threshold. The shift sources are `FOOTER.footer` (previous y 454, then pushed out of view) and then `DIV.grid-wide` with its `.fallback` tiles. The cause is that `<main>` is empty until client fetches resolve, so the footer paints in the viewport first. Change: give `<main>` a `min-height: calc(100vh - header)`, and size the skeletons (`Loading` in `ui.tsx`) to match the real content.
3. **Medium: the app is client-rendered throughout.** OBSERVED: 39 of 60 `.tsx` files are `"use client"`, and `Shell` wraps the whole tree. Every data page loads in `useEffect` after hydration, and prerendered HTML is a 6 KB shell. As a result, the project pages are titled "Projects · Kiln" whichever project is open. An unknown project returns HTTP 200 with an in-page "doesn't exist" message (a soft 404). Data arrives in a waterfall: HTML, then JS, then `/settings`, `/profile` and the page data. Change: render `app/projects/[id]/layout.tsx` on the server, calling the API with the token server-side (the relay already holds it). Add `generateMetadata` and `notFound()`, and pass the initial `Project` to the client provider.
4. **Medium: the polling loops can outlive their component.** INFERRED from code (I could not hit the timing window; normal navigation stopped cleanly). `poll()` in `app/projects/[id]/game/page.tsx:48-71` re-arms the timer from inside the async callback without checking for unmount. If the request is in flight during cleanup, a new 700 ms timer starts and keeps running while the job is live. On any error it also polls again every 700 ms indefinitely, with no backoff (line 68). `components/launch.tsx:21-32` has the same shape. Neither loop pauses for `document.hidden`. Change: add a mounted ref or AbortController, exponential backoff on errors, and a pause while the tab is hidden.
5. **Medium: hook rules are not enforced.** OBSERVED: eight files carry `eslint-disable … react-hooks/exhaustive-deps`, but ESLint is not installed. Bugs such as item 9 therefore go unnoticed. `tsconfig.json` also excludes `tests`. Change: add `eslint-config-next` with `react-hooks`, and type-check the tests.
6. **Medium: a slow API is reported as a stopped API.** OBSERVED in code: the relay waits up to 120 s (`route.ts:118`). On a timeout, the catch-all returns 502 "The local Kiln API is not running" (`route.ts:129-130`). `lib/api.ts` has no client-side timeout, so skeletons can spin for two minutes and then show the wrong cause. Change: map `TimeoutError` to 504 with a "taking longer than expected" message, and set a 15 to 20 s timeout on reads in `api()`.
7. **Low: error handling branches on message text.** OBSERVED: `useLoad` keeps only `err.message` (`ui.tsx:442`), so the project layout detects not-found with `loaded.error?.startsWith("No such")` (`layout.tsx:100`). `/projects/bad..id` shows "Invalid API path" with a Try again button that can never succeed. Change: keep the `ApiError` in `useLoad`, branch on `status`/`code`, and treat 400 and 404 as final.
8. **Low: redundant requests.** OBSERVED: `/profile` is fetched on every route change (`Shell.tsx:280`), and twice on `/projects`. Search downloads the whole `/projects` list on every keystroke (`Shell.tsx:88-95`). Change: a shared cache, or a `q` parameter.
9. **Low: stale closure in mutations.** OBSERVED in code: `ProjectProvider.run` spreads the render-time `project` (`project.tsx`), and the first of two overlapping commands clears `busy`. Change: functional update, in-flight counter.
10. **Low: conflict reload discards typed text.** OBSERVED: "Reload latest" replaced my unsaved title with the other tab's. Change: keep dirty fields.
11. **Low: about ten separate window `keydown` listeners** (Hotbar, six or more `useAction`, project layout, `new/[step]` twice, Settings, `game-ui.tsx`, `Dialog`). OBSERVED. `typing()` (`layout.tsx:26`) duplicates `shortcutBlocked` (`ui.tsx:236`). Change: one shortcut registry.
12. **Low: CSS structure.** OBSERVED: one 67.8 KB `globals.css` (736 dense lines, 300 classes). It uses five unrelated breakpoints (1180, 980, 900, 860, 560 px) and 78 hard-coded pixel font sizes. It is dark only (`color-scheme: dark`, no forced-colors rules). These classes are never referenced: `display-l`, `divider`, `split-3`, `panel-raised`, `key-on-fire`, `edition-*`. Change: breakpoint and type tokens, split by area.
13. **Low: the relay defaults to another session's port.** OBSERVED: `route.ts:69` falls back to `127.0.0.1:8765`. Change: fail closed when `QUANTA_API_URL` is unset.

## What is done well

- **Relay and proxy:** host, origin, `Sec-Fetch-Site` and custom-header checks, path-segment validation, a body cap, the token kept on the server, and a strict CSP. This closes DNS rebinding and CSRF on a localhost tool.
- **Optimistic concurrency:** `expected_revision` plus idempotency keys on every mutation. In my two-tab test, nothing was overwritten.
- **Loading and idle behaviour:** `useLoad` aborts superseded requests. All eight page views made zero idle requests, with no console errors or hydration warnings.
- **New game:** choices survive a reload (`sessionStorage`), and unknown steps redirect to `/new`.
- **Fonts and dependencies:** self-hosted subset variable fonts (only two load). Three runtime packages, strict TypeScript, almost no `any` and two non-null assertions.

## Recommended next steps

1. Cache and thumbnail screenshots (finding 1). Small.
2. Reserve space in `<main>` (finding 2). Small.
3. ESLint with hooks rules (findings 5, 9). Small.
4. Make polling safe on unmount (finding 4). Small.
5. Distinguish timeouts from outages; keep `ApiError` (findings 6, 7). Small.
6. Render the project workspace on the server (finding 3). Medium.
7. Add a shared fetch cache and a single shortcut registry (findings 8, 11). Medium.
8. Reorganise the CSS (finding 12). Medium to large.

## Not covered

- No rebuild, CPU profile, throttled network or INP measurement.
- No Lighthouse run.
- No accessibility audit beyond what the a11y tree showed.
- The polling race in finding 4 was not reproduced.
- The second tab was simulated with an in-page request, not a real second window.
- No native game windows were opened (blocked by the review rules).
