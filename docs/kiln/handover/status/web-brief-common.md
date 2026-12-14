# Kiln web work after the 2026-12-13 review: rules for both web agents

Repository: <repo> (branch build/kiln). Web app: apps/platform-web
(Next.js 16.5.1, React 19, TypeScript). The finding list is docs/kiln/reviews/2026-12-13/RESPONSE.md: one table per
area, rows R-001..R-248 with columns ID | Finding | Sources | Where | Fix the reviewer proposed | Severity | Status |
What was done. The full review reports are next to it (INSIGHTS_REPORT.md and the specialist/customer files) if a
row needs more context. Design rules: docs/kiln/KILN_REBRAND_HANDOVER.md and docs/kiln (design system files).

## Tools
- Node: <repo>/.tools/node-v26.15.0-win-x64/node.exe (npm is next
  to it). Type check: from apps/platform-web run `"<node>" node_modules/typescript/bin/tsc --noEmit` (or the
  package's `typecheck` script). It must end with no errors before you hand back.
- Do NOT run `next build`, `next dev`, Playwright, `scripts\dev.ps1`, `scripts\test.ps1` or any server. Another
  agent works in the same checkout at the same time and the machine has 5.9 GB of RAM. The lead runs the build and
  the browser tests after you hand back. Do not stop any process. Ports 8765 and 3000 belong to someone else.
- Do not commit, do not touch git state, do not edit files outside apps/platform-web (exception: none; report
  anything needed elsewhere in your hand-back).
- Keep each file's existing line endings. Use the Edit tool with small exact replacements. Never rewrite a whole
  shared file (app/globals.css, lib/types.ts, lib/api.ts, tests/e2e/*.spec.ts, tests/e2e/helpers.ts): the other
  agent edits them too. Re-read the spot right before you edit it.
- No new dependencies unless your brief says so.

## Product rules that bind every change
- Honesty: never invent a number, a statistic, a percentage or a capability. Never show a tick, "Ready" or "Your
  own selection" for something the person did not do or Kiln cannot do. Planned features are shown as locked or
  "Coming". Any picture that is not a real capture keeps its "Concept art" tag.
- "Kiln" is a working name: no (R) or TM. Kiln builds first-person survival, exploration and scavenging games for
  Windows from a fixed asset catalogue; say so plainly where scope is described. No claim of AI generation: the
  description is read by keyword matching unless the optional hosted mode is on.
- Copy: sentence case; plain words; at most one fire word per screen and never in errors, costs, permissions or
  destructive actions. Error text says what happened and what to do next, never a raw status code.
- Colour: fire is the only action colour; lantern for focus and Ready; rose is danger and always comes with text or
  an icon; no gradients, glow or purple; 2px borders.
- Internal identifiers stay as they are: localStorage keys `quanta.*`, the event `quanta:motion`, header
  `X-Quanta-Client`, env vars `QUANTA_*`, test names.
- No telemetry, no external requests, nothing personal (for example description text) in a URL.
- Accessibility is part of done: keyboard reachable, visible focus, names on controls, no colour-only meaning.
- If a finding cannot be done in the web app, or is not true, do not fake it: say so in your hand-back.

## API changes already made (the web must follow them)
- 400 for a malformed body is now `{code: "request.invalid_field", message, path}`.
- `PATCH /projects/{id}` with `{name, expected_revision?}` renames by appending a revision: the response project
  has a new `current_revision`. The project title and name are one value now. Refresh project state after a rename.
- `GET /projects?limit&offset` returns `{projects, total, offset, limit...}`; each project's `latest_build.current`
  is true when the latest build matches the current content (also after undo/redo).
- `project.current_build` (may be null) is the build that matches the current revision's content. Use it instead of
  comparing `build.revision === project.current_revision`.
- `POST /projects/{id}/jobs` body may carry `rebuild: true`. Without it, the response is the running job with
  `reused: "running"` or the finished job with `reused: "built"` (HTTP 200) when that revision is already built or
  building. Show that plainly ("This version is already built") and offer "Build again" (rebuild: true).
- `POST /jobs/{id}/cancel` can answer 409 `job.finishing` ("too late to cancel"); show its message.
- `GET /projects/deleted` lists deleted projects `{projects: [{id, name, deleted_at, ...}]}`;
  `POST /projects/{id}/restore` brings one back. Deleting a project cancels its unfinished builds.
- Preset check: `check.reason` is the sentence to show when a preset cannot be built (falls back to the old fixed
  sentence when absent). `lib/newgame.ts` has a `BLOCKED_REASON` constant and tests/e2e/newgame.spec.ts asserts the
  old sentence.
- `POST /prompts/interpret` accepts `typing: true` for reads made while the person is still typing (never starts a
  hosted model call). Send it for debounced reads; omit it for an explicit step (opening Review, creating).
  Responses now carry:
    `understanding`: "full" | "partial" | "none"
    `unrecognised`: string[]  words that changed nothing (may include "no trees"-style phrases)
    `notes`: [{code: "language" | "nothing_matched", message}]
    `negated`: [{field, value, matched}]  things the words ruled out
    `interpreted[].source`: "keyword" | "close_match" | "choice" | "default" | "template" | "hosted_ai"
       (close_match: a misspelling read as a known word; show it as "read 'forrest' as forest")
    `unsupported`: [{term, message}]  now every unsupported word, plus counts and sizes that were not used
  With a `preset` in the request (the New game flow) the response also has
    `understood`: [{field, value, matched, close}]  words that agree with the choices
    `conflicts`: [{field, mentioned, matched, kept, message}]  words that disagree; the choices are kept.
       `field` is biome | lighting | genre | size_m | loops. Offer a one-click "switch to <mentioned>" where the
       flow can change that choice, next to the message.
- `POST /presets/match` returns `interpretation` with the same fields (`understanding`, `unrecognised`, `notes`,
  `negated`, `interpreted`, `unsupported`). Defaults no longer steer the match.
- Director `POST /projects/{id}/director` responses:
    proposal: `commands`, `changes`, `summary`, `skipped: [{text, message, suggestions[]}]` (parts of a compound
      request that were not applied; show them under the proposal), `destructive`, `note`, `blocked`
    unsupported: `message`, `suggestions: string[]` (nearest supported edits for this game; render each as a button
      that puts the text in the box or sends it), `supported: string[]` (the full list; keep it behind a
      disclosure), `note`.
- Kiln Check results may carry `game_check.stats: {min_health, distance_m, attacks, interactions}`.

## Hand-back format (your final message)
1. A table of every finding you were assigned: `R-id | Done / Partly / Not done / Not upheld | one or two plain
   sentences on what changed and where (file names)`. Be exact and honest; "Partly" says what is missing.
2. Changes to visible wording that the Playwright specs assert, and which spec lines you updated.
3. Anything you need from the lead or the other agent (shared files, API gaps).
4. What you checked (type check result) and what you could not check.
