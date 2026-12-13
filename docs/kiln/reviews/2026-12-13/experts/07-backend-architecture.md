# Backend and API architecture review

> Simulated review. Written by an AI reviewer acting as staff backend engineer and API architect, from a real test session against a sandbox copy of Kiln on 13 December 2026. Not a real person's opinion.

## Verdict

**Local pre-alpha: 7/10. Ready to be hosted: 2/10.**

For one user on one machine the service is careful. Every query filters on the owner, revision checks are correct, packages are written atomically and addressed by content, and the runtime is started without a shell. The weak points are concurrency and keeping the system running over time. Idempotency on project creation does not hold under concurrent requests. CPU-heavy work runs on the event loop, so one slow request stalls every other one, and the logs do not show it. Several tables and folders grow with no cleanup. Hosting would need a rebuild of identity, the job queue and storage. The owner-scoped data access is the part that would carry over.

## What I tested

- Code: `quanta_api` (all modules), `compiler.py`, `worldgen.py`, the web relay `app/api/q/[...path]/route.ts`, and the tests.
- On Sandbox B through the relay, with a thread-pool script:
  - bursts of 15 stale edits and 15 same-key edits on one project;
  - concurrent creates sharing one key (3 by prompt, 2 by preset);
  - 12 mixed edit, read and delete requests;
  - 20 parallel `GET /projects`, and one slow request alongside cheap ones;
  - read timings at about 6 and about 21 projects.

  I created 7 `be-` projects, started no builds, and read the sandbox `api.log`.

## Findings

1. **High. Idempotent create is not atomic. OBSERVED.** Three concurrent `POST /projects` with the same `Idempotency-Key` and body `{"prompt":"a small forest survival game","name":"be-dup"}` all returned 201 with three different ids (`p-3222c2cef067`, `p-3a47c40f908a`, `p-b7e0f72e16ee`). Two concurrent preset creates gave `p-552afd39e414` and `p-7db603efb4e6`. The cause is check-then-act across an `await`. `idempotent_get` runs at `app.py:606`, the interpreter or blueprint runs in a thread pool (`app.py:629`, `683`), and `idempotent_put` uses `INSERT OR IGNORE` (`store.py:277`), so the duplicates are silently dropped. A double-clicked "Fire it" or a client retry makes duplicate games. **Fix:** derive the project id from `(owner, key)`, so the second `create_project` raises `project.exists` and the handler returns the stored replay. Alternatively, insert a pending idempotency row inside the transaction before doing the work.

2. **High (hosting) / medium (local). Blocking work on the event loop. OBSERVED.** Every handler is `async def` but calls synchronous SQLite and engine code: `full_diagnostics`, `generate_cached`, `director.build_blueprint` (`app.py:640`, `867`, `877`, `894`, `914`). A `POST /world/preview` with a new seed took 980 ms. A plain `GET /settings` sent during it took 939 ms, against 7 to 9 ms when idle. Twenty parallel `GET /projects` were handled one at a time: 78 ms to 756 ms wall time. **Fix:** declare handlers `def`, so FastAPI runs them in its thread pool, or wrap engine calls in `run_in_threadpool`. The store's `RLock` already serialises database access.

3. **High (hosting). Single-owner assumptions throughout. OBSERVED in code.**
   - Identity: `config.py:11` `DEV_OWNER`, a token-to-owner dict, and `__post_init__` refuses any environment other than development. `owner` is free text, with no `users` table and no foreign key.
   - Tables with no owner column: `saves`, `assets`, `usage`.
   - Packages: `releases.manifest_hash` is globally `UNIQUE`, and packages and captures share one content-addressed folder, so deleting anything needs reference counting.
   - Process state: the queue is an in-process `queue.Queue` (`jobs.py:56`). The rate limiter (`app.py:108`), the one-window rule (`bridge.py:133`) and the hosted-AI daily limit (`hosted_ai.py:114`) live in memory and reset on restart.

   Expensive to undo: a full spec copy per revision, and JSON in TEXT columns (`origin`, `stages`, `summary`) that is filtered in Python rather than SQL.

4. **Medium. Two processes on one data folder. INFERRED.** Nothing stops a second API from starting on the same `.quanta`. Both would re-queue every unfinished job at start (`jobs.py:61`) and run the same build twice. Python's default 5 s lock timeout would then turn contention into 500s. **Fix:** take an exclusive lock file at startup and refuse to start a second instance. Later, claim jobs with `UPDATE … WHERE state='queued'` plus a lease.

5. **Medium. Job and process control.** OBSERVED in code: cancellation and shutdown are checked only between stages (`jobs.py:133-136`), so a cancel during `runtime_validation` (60 s plus 240 s) waits for the stage to finish. On timeout, all output is thrown away (`bridge.py:96-97`). INFERRED: `subprocess.run(timeout=)` kills only the `_console.exe` wrapper, so the real Godot process may outlive it, and a hard API kill orphans children. **Fix:** use a Job Object or `taskkill /T`, poll for cancellation during the stage, and keep the output tail.

6. **Medium. Unbounded growth and no cleanup. OBSERVED in code.**
   - `idempotency` has no expiry (`store.py:49-51`), and stores the full response, spec included, for every edit.
   - `drafts/` and crashed `.staging/` folders are never pruned. `hosted-ai-usage.jsonl` grows forever. `events` prunes only `newgame.*` rows (`store.py:521`).
   - Deleting a project is a soft delete (`store.py:190-196`). Revisions, jobs, still-listed releases, packages and captures all remain, and nothing can purge them.

   **Fix:** a 24 h expiry for idempotency rows, garbage collection for drafts and staging, and a "delete for good" path.

7. **Medium. Inconsistent error contract. OBSERVED.**
   - `GET /projects/p-3a47c40f908a/revisions/abc` returned FastAPI's default `{"detail":[{"type":"int_parsing",…}]}` with 422. Every other error uses `{code,message,path,details}`.
   - Similar validation failures return 400 in some places and 422 in others.
   - `preset.unmet` is a 500 (`app.py:697`).

   **Fix:** add a `RequestValidationError` handler and write down one status table.

8. **Medium. Idempotency keys required but not used. OBSERVED.** `POST /projects/{id}/releases` refused a request without a key (400 `idempotency.required`), yet it never stores the key (`app.py:1037`). The same is true for cancel, playtest, editor and new-game. Publishing also runs as several separate transactions: unlist the others, record the event, then list (`app.py:1049-1053`). A crash in between leaves no listed version. **Fix:** do it in one store transaction, and either honour the key or stop requiring it.

9. **Medium. Observability gaps. OBSERVED.**
   - The relay drops `X-Request-Id` (`route.ts:46-66`).
   - `api.log` stamps local time with no zone (`16:31`), while the database uses UTC (`14:31Z`).
   - The 939 ms stalls from finding 2 were logged as `0.9` ms, because timing starts inside the middleware.
   - `jobs.py` and `bridge.py` log nothing. Worker crashes go only to `jobs.error`, as a 1,500-character trace.

   **Fix:** forward the request id, log job stages with `job_id`, use UTC.

10. **Medium. No pagination, and N+1 on `/projects`. OBSERVED and INFERRED.** For each project, `GET /projects` calls `progress_facts` (`app.py:583`), which scans all of the owner's jobs, events, launches and revisions (`store.py:545-585`): O(projects × rows). The median went from 28 ms to 35 ms between about 6 and 21 projects (26 KB response). `/jobs` ignores `limit` and is capped at 100. **Fix:** compute the facts once per owner, and add cursor pagination.

11. **Low. Structure, migrations, shared state. OBSERVED in code.**
   - `app.py` puts all 1,227 lines (routes, rules, view assembly) inside one `create_app` closure. Validation is hand-rolled (`field`, `only`), there is no `/v1` prefix, and OpenAPI is off.
   - Migrations only go forward and split SQL on `;` (`store.py:112`). Nothing is backed up first, and there is no backup or restore anywhere. The upgrade from 1 to 2 is tested (`tests/test_presets.py:354`).
   - The world cache `worldgen._CACHE` (`:388-403`) is shared across threads without a lock.

   **Fix:** routers with Pydantic models, and a `sqlite3.backup` snapshot before each migration.

## What is done well

- **Revision checks hold under load (observed).** Fifteen edits at revision 1 gave one 200 and fourteen 409s, ending at revision 2. Fifteen same-key edits made one revision and fourteen replays. No burst produced a 5xx.
- **Owner scoping and package writes.** Every query is owner-scoped, the right base for tenancy. Packages are staged, fsynced, verified and moved into place with `os.replace` (`compiler.py:139-169`). Determinism is tested (`test_compiler.py:47`, reference world hash in `test_worldgen.py:22`).
- **Jobs and processes.** Job stages are durable and resume after a restart. The runtime gets an argument array with no shell, `QUANTA_*` variables are removed and tokens redacted. Strict JSON rejects duplicate keys.

## Recommended next steps

**Before public alpha**

1. Atomic idempotent create (finding 1). Small.
2. Engine work off the event loop (2). Small to medium.
3. Single-instance lock on the data folder (4). Small.
4. Process-tree kill and cancellation during a stage (5). Medium.
5. Idempotency expiry, draft and staging cleanup (6). Small.
6. Error handler, request id through the relay, job logging (7, 9). Small.

**Before hosting**

1. Accounts: a `users` table, an owner foreign key and real authentication. Large.
2. Postgres with versioned migrations and backups. Medium to large.
3. A real queue with leases. Medium.
4. Object storage with reference counting. Medium.
5. Routers, typed models, `/v1`, pagination. Medium.

## Not covered

- Build jobs, cancelling a running job, launches, playtest and capture: builds were off-limits on this sandbox and game windows are forbidden. Job findings come from reading the code.
- Timing at about 40 projects: the 8-project cap kept me at about 21, most of them made by others.
- Postgres behaviour, crash recovery under a hard kill, and running two API processes: inferred only.
