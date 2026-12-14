# Hosting foundations: design, with step 1 built behind a switch

Status: a design written on 2026-12-14 in answer to review findings R-225 to R-232 and R-224. **Step 1 (identity) is
built and tested, but switched off** (`QUANTA_AUTH=oidc` turns it on; see "Step 1 as built" below). Steps 2 to 4 are
not built, and the API still refuses to start in any environment but local development, so Kiln cannot be hosted
yet. Kiln today is a single-user program on one computer. This page exists so that the local shortcuts
are not mistaken for the hosted design, and so the order of work is agreed before any sharing feature is started.
Nothing here is a promise of dates. "Kiln" is a working name.

## What the local build does, and why it must not be hosted as it is

| Local shortcut | Why it is acceptable locally | Why it cannot be hosted |
|---|---|---|
| One owner, `local-dev`, named by a random token made at each start | One person, one computer, loopback only | No accounts, no sign-in, no way to tell people apart |
| The web app's relay adds the token to requests from the browser | The token never reaches page scripts | A relay that authenticates for the browser is not authentication of a person |
| SQLite file, forward-only migrations, a copy before each migration | One writer, easy to back up | No concurrent writers, no point-in-time recovery, no online migration |
| Build queue, rate limiter, one-window rule and the hosted-reader daily limit live in process memory | One process | Lost on restart, wrong with more than one process |
| Packages and captures in one content-addressed folder; `releases.manifest_hash` unique for everyone | One owner | Two people who build identical content collide; deletion needs reference counts |
| A full copy of the game spec per revision; JSON in TEXT columns filtered in Python | Small data, simple code | Cost grows with every edit; cannot be indexed |
| One 1,300-line `create_app` closure, hand-written validation, no `/v1`, OpenAPI off | Small surface, fully tested | Hard to version, document and review |
| No moderation of titles and descriptions | Nothing leaves the computer except a folder the person exports themselves | Text and games shown to other people need rules, review and a way to report |

`Settings.__post_init__` already refuses to start with the development identity when `environment` is not
`development`. That guard stays until the items below exist.

## Order of work

Each step is a gate for the next. Sharing features (links, a public Discover, remixing other people's games) start
only after step 4.

### 1. Identity (R-225, R-226, R-227)

- A `users` table: `id` (opaque, random), `created_at`, `status`, and whatever the chosen sign-in method needs.
  No free-text owner anywhere.
- Every owned table gets `owner_id` with a foreign key to `users`: `projects`, `jobs`, `releases`, `launches`,
  `library`, `events`, `settings`, `presets`, `idempotency`, and the three that have no owner today: `saves`
  (owner is the player), `assets`, `usage`.
- Sign-in by an established identity provider through OpenID Connect; Kiln stores no passwords.
- Sessions: an opaque, random session id in a cookie that is `HttpOnly`, `Secure`, `SameSite=Lax`, host-prefixed
  (`__Host-`), stored server-side with expiry and revocation. The API reads the session; the relay disappears.
- Cross-site request forgery: a per-session token required on every state-changing request, checked server-side,
  in addition to `SameSite` and an `Origin` check. The existing `Idempotency-Key` handling stays as it is.
- Authorisation stays where it is today, in the store: every query takes the owner and returns "not found" for
  another person's row. The tests that prove this for the second local token become the template.
- Ages and consent (finding R-239): the owner decided on 2026-12-14 that accounts are for adults, 18 and over, to
  start with. A new account can do nothing until its holder confirms they are 18 or older; only the time of that
  confirmation is stored, never a birth date. Whether a confirmation is enough for the chosen countries, or an age
  check by a provider is needed, is a legal question for the privacy and terms review below.

#### Step 1 as built (2026-12-14)

- `quanta_api/accounts.py`: OpenID Connect authorization code flow with PKCE (S256), `state` bound to the browser by
  a `__Host-` cookie and usable once, `nonce`, and checks of the ID token's issuer, audience, authorised party,
  expiry, issue time, nonce and subject. The ID token comes straight from the provider's token endpoint over TLS,
  which OpenID Connect Core 1.0 section 3.1.3.7 accepts in place of a signature check; tokens marked unsigned
  (`alg: none`) are refused anyway. Kiln asks only for the `openid` scope and keeps only issuer and subject.
- Store migration 4: `users` (id, status `pending_age` or `active`, created, adult confirmed at), `identities`
  (issuer, subject, user), `sessions` (hash of the session id, user, CSRF token, expiry, revoked) and `sign_ins`
  (hash of the state, nonce, PKCE verifier, expiry). Session ids and states are stored only as hashes.
- Routes: `GET /auth/login`, `GET /auth/callback`, `GET /auth/me` (who is signed in, and the CSRF token for the
  page), `POST /auth/confirm-adult` (`{"confirm_18_or_older": true}`), `POST /auth/logout`.
- With accounts on, every other route needs a live session; every change needs the `X-Kiln-CSRF` header; an
  account waiting for the adult confirmation reaches only the three `/auth/me|confirm-adult|logout` routes; the
  per-run bearer token is not accepted at all. The owner of every row is the user's id, so the existing per-owner
  authorisation in the store keeps one person's work from another (tests/test_accounts.py proves it, with a fake
  provider in the same process).
- Settings: `QUANTA_AUTH=oidc`, `QUANTA_OIDC_ISSUER`, `QUANTA_OIDC_CLIENT_ID`, `QUANTA_OIDC_CLIENT_SECRET`,
  `QUANTA_OIDC_REDIRECT_URI` (this API's `/auth/callback`), `QUANTA_OIDC_AFTER_LOGIN_URL`. Only `https` addresses are
  accepted, except on the loopback address for a local test provider.
- Not done yet in step 1: the `owner_id` foreign keys (rows still carry the owner as text, now a user id); owners for
  `saves`, `assets` and `usage`; the web app's sign-in screens (the web app still uses the local relay); account
  deletion and data export; choosing a provider. A hosted deployment would serve the API under the web app's own
  origin through a reverse proxy, so the session cookie is same-origin and the API still sends no CORS headers.

### 2. Data (R-230, R-231)

- PostgreSQL. Versioned migrations with a tool that supports online changes; every migration reversible or paired
  with a tested restore. Backups with point-in-time recovery, and a restore drill before launch.
- Revisions: keep full snapshots at intervals and store the typed authoring commands between them (the commands
  already exist and are deterministic), or keep full copies and compress them. Decide by measuring real projects.
- `origin`, job `stages` and `summary` become `jsonb` with indexes on the fields that are filtered.
- A migration path from a local SQLite data folder to an account ("bring my local projects") is a feature in its
  own right and needs its own design.

### 3. Work and files (R-228, R-229)

- Builds on a durable queue with leases: a worker takes a job for a limited time, renews the lease while it works,
  and another worker takes over when the lease runs out. Cancellation is a flag the worker polls, as today.
- Rate limits and daily limits in a shared store, keyed by user.
- The one-window rule is local only; hosted builds never open a window. Kiln Check runs headless in an isolated
  worker with no network and a fixed time limit, as the local bridge does with a job object and an environment
  allowlist.
- Packages and captures in object storage, addressed by content hash, with a reference table
  (`object_hash`, `release_id`). An object is deleted only when its last reference is. `manifest_hash` is unique
  per owner, not globally.
- Packages stay data only, verified by the compiler when written and by the runtime when loaded. That rule does
  not change with hosting.

### 4. Surface (R-232, R-224)

- Routers per area, request and response models, a `/v1` prefix, generated OpenAPI. Error bodies keep the shape
  used today: `{code, message, path?}`.
- Moderation before anything one person made is shown to another: written rules, automatic screening of titles and
  descriptions, a way to report, a person who reviews reports, and a way to take a game down. Which rules, and who
  reviews, are owner decisions. A word list on its own is not moderation and is not planned as one.
- Privacy and terms reviewed by a lawyer for the chosen audience and countries (finding R-233).

## What was done now

- The local relay was tightened (see the security rows of the review response) so that it is harder to mistake for
  an authentication design, and its file says it is local only.
- The API grants no cross-origin access, accepts only its own loopback host, and child processes get an
  allowlisted environment.
- This page.
- Step 1 (identity), built behind `QUANTA_AUTH=oidc` as described above.

## What this page does not cover

Payments, creator earnings, public pages, multiplayer servers, and running other engines. None of them is designed.
