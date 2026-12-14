"""SQLite persistence: projects, immutable revisions, jobs, releases, library, idempotency, settings, saved presets, local events.

WAL mode, foreign keys and explicit transactions. Every query that touches user data takes an owner and
filters on it. Revisions are append-only: undo, redo and restore create new revisions from prior content.
"""
from __future__ import annotations

import base64
import json
import sqlite3
import threading
import uuid
import zlib
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from quanta_engine.canonical import canonical_bytes, sha256_hex

MIGRATIONS: list[tuple[int, str]] = [
    (1, """
    CREATE TABLE projects (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, current_revision INTEGER NOT NULL,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, deleted_at TEXT, origin TEXT NOT NULL DEFAULT '{}');
    CREATE INDEX projects_owner ON projects(owner, deleted_at, updated_at);
    CREATE TABLE revisions (
        project_id TEXT NOT NULL REFERENCES projects(id), revision INTEGER NOT NULL, canonical_spec TEXT NOT NULL,
        spec_sha256 TEXT NOT NULL, parent_revision INTEGER, created_at TEXT NOT NULL, summary TEXT NOT NULL,
        kind TEXT NOT NULL, logical INTEGER NOT NULL, edit_parent INTEGER, redo_stack TEXT NOT NULL DEFAULT '[]',
        PRIMARY KEY (project_id, revision));
    CREATE TABLE jobs (
        id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), owner TEXT NOT NULL,
        base_revision INTEGER NOT NULL, state TEXT NOT NULL, stage TEXT, attempt INTEGER NOT NULL DEFAULT 0,
        error TEXT, idempotency_key TEXT NOT NULL, stages TEXT NOT NULL DEFAULT '[]', release_id TEXT,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE (owner, idempotency_key));
    CREATE TABLE assets (id TEXT PRIMARY KEY, hash TEXT NOT NULL, path TEXT NOT NULL, provenance TEXT NOT NULL, bytes INTEGER NOT NULL);
    CREATE TABLE releases (
        id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), owner TEXT NOT NULL,
        revision INTEGER NOT NULL, manifest_hash TEXT NOT NULL UNIQUE, runtime_version TEXT NOT NULL,
        created_at TEXT NOT NULL, summary TEXT NOT NULL, listed INTEGER NOT NULL DEFAULT 0, listed_at TEXT,
        runtime_validated INTEGER NOT NULL DEFAULT 0, capture INTEGER NOT NULL DEFAULT 0);
    CREATE INDEX releases_project ON releases(project_id, revision);
    CREATE TABLE library (
        owner TEXT NOT NULL, release_id TEXT NOT NULL REFERENCES releases(id), added_at TEXT NOT NULL, last_played TEXT,
        saved INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (owner, release_id));
    CREATE TABLE saves (
        release_id TEXT NOT NULL REFERENCES releases(id), player_id TEXT NOT NULL, schema_version INTEGER NOT NULL,
        state TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY (release_id, player_id));
    CREATE TABLE usage (job_id TEXT PRIMARY KEY REFERENCES jobs(id), provider TEXT NOT NULL, estimated REAL NOT NULL,
        actual REAL NOT NULL, status TEXT NOT NULL);
    CREATE TABLE idempotency (
        owner TEXT NOT NULL, scope TEXT NOT NULL, key TEXT NOT NULL, request_hash TEXT NOT NULL,
        status_code INTEGER NOT NULL, response TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (owner, scope, key));
    CREATE TABLE launches (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, kind TEXT NOT NULL, release_id TEXT, project_id TEXT,
        state TEXT NOT NULL, exit_code INTEGER, message TEXT, started_at TEXT NOT NULL, ended_at TEXT);
    CREATE TABLE settings (owner TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (owner, key));
    """),
    # 2: New game. Builders' saved presets, and a local event log (what was chosen, what was fired). Additive only:
    #    projects made before this keep working and count as origin "blank". The log never leaves this machine.
    (2, """
    CREATE TABLE presets (
        owner TEXT NOT NULL, preset_id TEXT NOT NULL, preset TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        PRIMARY KEY (owner, preset_id));
    CREATE TABLE events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, kind TEXT NOT NULL, project_id TEXT, subject TEXT,
        data TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL);
    CREATE INDEX events_owner ON events(owner, kind, created_at);
    """),
    # One open build per revision, kept by the database itself. Older duplicates (from before this rule) are closed.
    (3, """
    UPDATE jobs SET state = 'cancelled' WHERE state IN ('queued','running','cancel_requested') AND EXISTS (
        SELECT 1 FROM jobs j2 WHERE j2.owner = jobs.owner AND j2.project_id = jobs.project_id
        AND j2.base_revision = jobs.base_revision AND j2.state IN ('queued','running','cancel_requested')
        AND (j2.created_at < jobs.created_at OR (j2.created_at = jobs.created_at AND j2.id < jobs.id)));
    CREATE UNIQUE INDEX jobs_one_open ON jobs(owner, project_id, base_revision)
        WHERE state IN ('queued','running','cancel_requested');
    """),
    # Accounts (accounts.py). A user's id is what every owned row's `owner` column holds when accounts are on; the
    # local build keeps its single "local-dev" owner and never writes these tables. Session ids and sign-in states are
    # stored only as hashes. No password, e-mail address or birth date is stored.
    (4, """
    CREATE TABLE users (
        id TEXT PRIMARY KEY, status TEXT NOT NULL CHECK (status IN ('pending_age','active')), created_at TEXT NOT NULL,
        adult_confirmed_at TEXT);
    CREATE TABLE identities (
        issuer TEXT NOT NULL, subject TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL,
        PRIMARY KEY (issuer, subject));
    CREATE TABLE sessions (
        id_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), csrf TEXT NOT NULL, created_at TEXT NOT NULL,
        expires_at REAL NOT NULL, revoked_at TEXT);
    CREATE INDEX sessions_user ON sessions(user_id);
    CREATE TABLE sign_ins (
        state_hash TEXT PRIMARY KEY, nonce TEXT NOT NULL, verifier TEXT NOT NULL, expires_at REAL NOT NULL);
    """),
]
MAX_SAVED_PRESETS = 50
IDEMPOTENCY_HOURS = 24             # how long a finished request can be replayed by its key
IDEMPOTENCY_SWEEP_S = 3600         # while running, finished requests older than that are forgotten about this often
STORED_RESPONSE_PLAIN_BYTES = 16 * 1024   # larger stored answers (a full game spec) are kept compressed
BUSY_TIMEOUT_MS = 5000             # how long a write waits for another connection's lock before giving up
MIGRATION_BACKUPS_KEPT = 3
MAX_EVENTS_PER_OWNER = 20000
USAGE_PREFIX = "newgame."          # New game usage counts; everything else in the log is builder progress


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _pack(response: object) -> str:
    """A stored answer: plain JSON when small, "z:" and compressed JSON when large (review API-11). A replay gives
    back exactly the same answer either way."""
    text = json.dumps(response)
    if len(text) <= STORED_RESPONSE_PLAIN_BYTES:
        return text
    return "z:" + base64.b64encode(zlib.compress(text.encode("utf-8"), 6)).decode("ascii")


def _unpack(stored: str) -> object:
    if stored.startswith("z:"):
        return json.loads(zlib.decompress(base64.b64decode(stored[2:])).decode("utf-8"))
    return json.loads(stored)


class NotFound(Exception):
    pass


class Conflict(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details or {}


class Busy(Exception):
    """A limit on work in progress was reached (answered as 429)."""
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


class Store:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        # FULL: a finished revision or release survives a power cut, not only a crash (review API-16).
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA busy_timeout=%d" % BUSY_TIMEOUT_MS)
        self._path = db_path
        self._spec_keys: dict[tuple[str, int, bool], str] = {}      # revisions never change, so their hashes do not either
        self._migrate()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _migrate(self) -> None:
        with self._lock:
            self._db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
            done = {r[0] for r in self._db.execute("SELECT version FROM schema_migrations")}
            known = max(v for v, _sql in MIGRATIONS)
            if done and max(done) > known:
                # Written by a newer Kiln: running against it could lose what that version stored.
                raise RuntimeError("The Kiln database at %s was written by a newer version of Kiln (schema %d; this "
                                   "version knows up to %d). Use the newer Kiln, or restore a backup from the backups "
                                   "folder next to it." % (self._path, max(done), known))
            pending = [v for v, _sql in MIGRATIONS if v not in done]
            if done and pending:
                self._backup("before-v%d" % pending[0])
            for version, sql in MIGRATIONS:
                if version in done:
                    continue
                self._db.execute("BEGIN IMMEDIATE")
                try:
                    for statement in [s.strip() for s in sql.split(";") if s.strip()]:
                        self._db.execute(statement)
                    self._db.execute("INSERT INTO schema_migrations VALUES (?, ?)", (version, now()))
                    self._db.execute("COMMIT")
                except BaseException:
                    self._db.execute("ROLLBACK")
                    raise

    def _backup(self, label: str) -> Path | None:
        """A copy of the database next to it, taken before a migration changes its shape. The newest few are kept."""
        folder = self._path.parent / "backups"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / ("quanta-%s-%s.db" % (label, datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")))
            copy = sqlite3.connect(str(target))
            try:
                self._db.backup(copy)
            finally:
                copy.close()
            for old in sorted(folder.glob("quanta-*.db"), key=lambda p: p.stat().st_mtime, reverse=True)[MIGRATION_BACKUPS_KEPT:]:
                old.unlink(missing_ok=True)
            return target
        except (OSError, sqlite3.Error):
            return None          # a missing backup must not stop Kiln from starting; the migration itself is transactional

    def schema_version(self) -> int:
        with self._lock:
            return self._db.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]

    @contextmanager
    def tx(self):
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise

    def _one(self, sql: str, args: tuple) -> sqlite3.Row | None:
        with self._lock:
            return self._db.execute(sql, args).fetchone()

    def _all(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    # ---- projects & revisions -------------------------------------------------------------------
    @staticmethod
    def new_project_id() -> str:
        return "p-" + uuid.uuid4().hex[:12]

    def _project_row(self, owner: str, project_id: str) -> sqlite3.Row:
        row = self._one("SELECT * FROM projects WHERE id = ? AND owner = ? AND deleted_at IS NULL", (project_id, owner))
        if row is None:
            raise NotFound("project")
        return row

    @staticmethod
    def _project_dict(row: sqlite3.Row) -> dict:
        return {"id": row["id"], "name": row["name"], "current_revision": row["current_revision"],
                "created_at": row["created_at"], "updated_at": row["updated_at"], "origin": json.loads(row["origin"])}

    def create_project(self, owner: str, project_id: str, name: str, spec: dict, origin: dict) -> dict:
        spec = dict(spec, id=project_id, revision=1)
        text = canonical_bytes(spec).decode("utf-8")
        ts = now()
        with self.tx() as db:
            if db.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
                raise Conflict("project.exists", "A project with this id already exists")
            db.execute("INSERT INTO projects (id, owner, name, current_revision, created_at, updated_at, origin) VALUES (?,?,?,?,?,?,?)",
                       (project_id, owner, name, 1, ts, ts, json.dumps(origin)))
            db.execute("INSERT INTO revisions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (project_id, 1, text, sha256_hex(text.encode()), None, ts, "Created project", "create", 1, None, "[]"))
        return self.get_project(owner, project_id)

    def project_origin(self, owner: str, project_id: str) -> dict:
        """How a project was made, including a project that has since been deleted (its releases are kept)."""
        row = self._one("SELECT origin FROM projects WHERE id = ? AND owner = ?", (project_id, owner))
        return json.loads(row["origin"]) if row else {}

    def list_projects(self, owner: str) -> list[dict]:
        rows = self._all("SELECT * FROM projects WHERE owner = ? AND deleted_at IS NULL ORDER BY updated_at DESC", (owner,))
        return [self._project_dict(r) for r in rows]

    def get_project(self, owner: str, project_id: str) -> dict:
        return self._project_dict(self._project_row(owner, project_id))

    def reconcile_titles(self) -> int:
        """A game has one title. Projects from before that rule can hold a project name that differs from the game
        title in their blueprint: the name is what the builder sees everywhere, so it wins, as a new revision."""
        rows = self._all("SELECT p.id, p.owner, p.name, p.current_revision, v.canonical_spec FROM projects p JOIN revisions v "
                         "ON v.project_id = p.id AND v.revision = p.current_revision WHERE p.deleted_at IS NULL")
        fixed = 0
        for r in rows:
            spec = json.loads(r["canonical_spec"])
            if spec.get("title") != r["name"]:
                self.append_revision(r["owner"], r["id"], r["current_revision"], dict(spec, title=r["name"]),
                                     "Game title matched to the project name", "rename")
                fixed += 1
        return fixed

    def delete_project(self, owner: str, project_id: str) -> dict:
        """Soft delete. Releases, their packages and save state are intentionally retained, but the project's
        versions are no longer listed in Discover while it is deleted. Builds of the project that have not finished
        are cancelled, so nothing is built (or counted) for a project that is gone."""
        with self.tx() as db:
            self._project_row(owner, project_id)
            ts = now()
            db.execute("UPDATE projects SET deleted_at = ? WHERE id = ? AND owner = ?", (ts, project_id, owner))
            db.execute("UPDATE usage SET status = 'cancelled' WHERE job_id IN (SELECT id FROM jobs WHERE project_id = ? AND owner = ? "
                       "AND state = 'queued')", (project_id, owner))
            db.execute("UPDATE jobs SET state = 'cancelled', updated_at = ? WHERE project_id = ? AND owner = ? AND state = 'queued'",
                       (ts, project_id, owner))
            db.execute("UPDATE jobs SET state = 'cancel_requested', updated_at = ? WHERE project_id = ? AND owner = ? AND state = 'running'",
                       (ts, project_id, owner))
            kept = db.execute("SELECT COUNT(*) FROM releases WHERE project_id = ? AND owner = ?", (project_id, owner)).fetchone()[0]
        return {"deleted": project_id, "releases_retained": kept}

    def deleted_projects(self, owner: str) -> list[dict]:
        rows = self._all("SELECT * FROM projects WHERE owner = ? AND deleted_at IS NOT NULL ORDER BY deleted_at DESC", (owner,))
        return [dict(self._project_dict(r), deleted_at=r["deleted_at"]) for r in rows]

    def restore_project(self, owner: str, project_id: str) -> dict:
        with self.tx() as db:
            row = db.execute("SELECT 1 FROM projects WHERE id = ? AND owner = ? AND deleted_at IS NOT NULL", (project_id, owner)).fetchone()
            if row is None:
                raise NotFound("deleted project")
            db.execute("UPDATE projects SET deleted_at = NULL, updated_at = ? WHERE id = ? AND owner = ?", (now(), project_id, owner))
        return self.get_project(owner, project_id)

    def spec_key(self, project_id: str, revision: int, award: bool = False) -> str | None:
        """A hash of what a revision holds. For builds it leaves out only the revision number, so undoing, redoing or
        restoring back to content that was built finds that build. For awards it also leaves out the id and the title,
        so a copy that changed nothing is the same game as the one it was copied from."""
        cache_key = (project_id, revision, award)
        if cache_key in self._spec_keys:
            return self._spec_keys[cache_key]
        row = self._one("SELECT canonical_spec FROM revisions WHERE project_id = ? AND revision = ?", (project_id, revision))
        if row is None:
            return None
        spec = json.loads(row["canonical_spec"])
        for field_name in ("revision", "id", "title") if award else ("revision",):
            spec.pop(field_name, None)
        key = sha256_hex(canonical_bytes(spec))
        with self._lock:
            if len(self._spec_keys) > 8192:
                self._spec_keys.clear()
            self._spec_keys[cache_key] = key
        return key

    def build_for(self, owner: str, project_id: str, revision: int, builds: list[dict] | None = None) -> dict | None:
        """The build that holds a revision's content: the build of that revision, or of another revision with the
        same content (reached by undo, redo, restore, or by editing back)."""
        builds = builds if builds is not None else self.list_releases(owner, listed_only=False, project_id=project_id)
        exact = next((b for b in builds if b["revision"] == revision), None)
        if exact is not None or not builds:
            return exact
        wanted = self.spec_key(project_id, revision)
        same = [b for b in builds if wanted is not None and self.spec_key(project_id, b["revision"]) == wanted]
        return max(same, key=lambda b: b["revision"]) if same else None

    def get_revision(self, owner: str, project_id: str, revision: int | None = None) -> dict:
        project = self._project_row(owner, project_id)
        rev = project["current_revision"] if revision is None else revision
        row = self._one("SELECT * FROM revisions WHERE project_id = ? AND revision = ?", (project_id, rev))
        if row is None:
            raise NotFound("revision")
        return {"revision": row["revision"], "spec": json.loads(row["canonical_spec"]), "spec_sha256": row["spec_sha256"],
                "parent_revision": row["parent_revision"], "created_at": row["created_at"], "summary": row["summary"],
                "kind": row["kind"], "logical": row["logical"], "edit_parent": row["edit_parent"],
                "redo_stack": json.loads(row["redo_stack"])}

    def list_revisions(self, owner: str, project_id: str) -> list[dict]:
        self._project_row(owner, project_id)
        rows = self._all("SELECT revision, parent_revision, created_at, summary, kind, spec_sha256, logical, edit_parent, redo_stack "
                         "FROM revisions WHERE project_id = ? ORDER BY revision DESC", (project_id,))
        return [dict(r, redo_stack=json.loads(r["redo_stack"])) for r in map(dict, rows)]

    def history_state(self, owner: str, project_id: str) -> dict:
        cur = self.get_revision(owner, project_id)
        logical = self._one("SELECT edit_parent FROM revisions WHERE project_id = ? AND revision = ?", (project_id, cur["logical"]))
        return {"can_undo": logical is not None and logical["edit_parent"] is not None, "can_redo": bool(cur["redo_stack"]),
                "undo_to": logical["edit_parent"] if logical else None,
                "redo_to": cur["redo_stack"][0] if cur["redo_stack"] else None}

    def append_revision(self, owner: str, project_id: str, expected_revision: int, spec: dict, summary: str,
                        kind: str = "edit", content_from: int | None = None, remember: tuple | None = None) -> dict:
        """Optimistic-concurrency append. kind: edit | restore | undo | redo.

        `remember` is (scope, key, request_hash, respond): the answer `respond(revision)` gives is stored under the
        idempotency key in the same transaction as the revision, so a retry after the commit replays it instead of
        meeting a revision conflict."""
        with self.tx() as db:
            project = self._project_row(owner, project_id)
            current = project["current_revision"]
            if expected_revision != current:
                raise Conflict("revision.conflict", "The project changed since revision %d (now %d)" % (expected_revision, current),
                               {"expected_revision": expected_revision, "current_revision": current})
            cur_row = db.execute("SELECT logical, redo_stack FROM revisions WHERE project_id = ? AND revision = ?",
                                 (project_id, current)).fetchone()
            new_rev = current + 1
            if kind == "undo":
                parent = db.execute("SELECT edit_parent FROM revisions WHERE project_id = ? AND revision = ?",
                                    (project_id, cur_row["logical"])).fetchone()
                if parent is None or parent["edit_parent"] is None:
                    raise Conflict("history.nothing_to_undo", "There is nothing to undo")
                content_from = parent["edit_parent"]
                logical, edit_parent = content_from, None
                redo = [cur_row["logical"]] + json.loads(cur_row["redo_stack"])
            elif kind == "redo":
                stack = json.loads(cur_row["redo_stack"])
                if not stack:
                    raise Conflict("history.nothing_to_redo", "There is nothing to redo")
                content_from = stack[0]
                logical, edit_parent, redo = content_from, None, stack[1:]
            else:
                logical, edit_parent, redo = new_rev, cur_row["logical"], []
            if content_from is not None:
                src = db.execute("SELECT canonical_spec FROM revisions WHERE project_id = ? AND revision = ?",
                                 (project_id, content_from)).fetchone()
                if src is None:
                    raise NotFound("revision")
                spec = json.loads(src["canonical_spec"])
                if kind in ("undo", "redo"):
                    summary = "%s to revision %d" % ("Undo" if kind == "undo" else "Redo", content_from)
            spec = dict(spec, id=project_id, revision=new_rev)
            text = canonical_bytes(spec).decode("utf-8")
            ts = now()
            db.execute("INSERT INTO revisions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (project_id, new_rev, text, sha256_hex(text.encode()), current, ts, summary, kind, logical, edit_parent, json.dumps(redo)))
            # One title: the project name is the game title of the current revision, through every edit, undo and restore.
            title = spec.get("title")
            name = title if isinstance(title, str) and title else project["name"]
            db.execute("UPDATE projects SET current_revision = ?, updated_at = ?, name = ? WHERE id = ?", (new_rev, ts, name, project_id))
            if remember is not None:
                scope, key, request_hash, respond = remember
                answer = respond(self.get_revision(owner, project_id, new_rev))
                db.execute("INSERT INTO idempotency VALUES (?,?,?,?,?,?,?) ON CONFLICT(owner, scope, key) DO UPDATE SET "
                           "status_code = excluded.status_code, response = excluded.response WHERE idempotency.status_code = 0",
                           (owner, scope, key, request_hash, 200, _pack(answer), now()))
        return self.get_revision(owner, project_id, new_rev)

    # ---- idempotency ------------------------------------------------------------------------------
    def idempotent_get(self, owner: str, scope: str, key: str, request_hash: str) -> tuple[int, dict] | None:
        row = self._one("SELECT * FROM idempotency WHERE owner = ? AND scope = ? AND key = ?", (owner, scope, key))
        if row is None:
            return None
        if row["request_hash"] != request_hash:
            raise Conflict("idempotency.mismatch", "This idempotency key was already used with a different request")
        if row["status_code"] == 0:               # claimed by a request that has not finished
            return None
        return row["status_code"], _unpack(row["response"])

    def idempotent_claim(self, owner: str, scope: str, key: str, request_hash: str) -> tuple[str, tuple[int, dict] | None]:
        """Claim a key before doing the work it guards, in one transaction, so two requests with the same key can
        never both do the work. Returns ("claimed", None) when this caller should do it, ("replay", (status, body))
        when it is already done, or ("pending", None) while another request is still doing it."""
        with self.tx() as db:
            row = db.execute("SELECT * FROM idempotency WHERE owner = ? AND scope = ? AND key = ?", (owner, scope, key)).fetchone()
            if row is None:
                db.execute("INSERT INTO idempotency VALUES (?,?,?,?,?,?,?)", (owner, scope, key, request_hash, 0, "null", now()))
                return "claimed", None
        if row["request_hash"] != request_hash:
            raise Conflict("idempotency.mismatch", "This idempotency key was already used with a different request")
        if row["status_code"] == 0:
            return "pending", None
        return "replay", (row["status_code"], _unpack(row["response"]))

    def idempotent_put(self, owner: str, scope: str, key: str, request_hash: str, status_code: int, response: dict) -> None:
        with self.tx() as db:
            db.execute("INSERT INTO idempotency VALUES (?,?,?,?,?,?,?) ON CONFLICT(owner, scope, key) DO UPDATE SET "
                       "status_code = excluded.status_code, response = excluded.response WHERE idempotency.status_code = 0",
                       (owner, scope, key, request_hash, status_code, _pack(response), now()))

    def idempotent_release(self, owner: str, scope: str, key: str) -> None:
        """Give a claimed key back when the work failed, so the same request can be tried again."""
        with self.tx() as db:
            db.execute("DELETE FROM idempotency WHERE owner = ? AND scope = ? AND key = ? AND status_code = 0", (owner, scope, key))

    def idempotent_sweep(self, unfinished: bool = False) -> int:
        """Forget finished requests older than a day. With unfinished=True (at start-up) also drop claims a previous
        run never finished."""
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=IDEMPOTENCY_HOURS)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        with self.tx() as db:
            gone = db.execute("DELETE FROM idempotency WHERE created_at < ?", (cutoff,)).rowcount
            if unfinished:
                gone += db.execute("DELETE FROM idempotency WHERE status_code = 0").rowcount
        return gone

    # ---- accounts (accounts.py) ---------------------------------------------------------------------
    def sign_in_begin(self, state_hash: str, nonce: str, verifier: str, expires_at: float) -> None:
        with self.tx() as db:
            db.execute("DELETE FROM sign_ins WHERE expires_at < ?", (expires_at - 3600,))
            db.execute("INSERT INTO sign_ins VALUES (?, ?, ?, ?)", (state_hash, nonce, verifier, expires_at))

    def sign_in_take(self, state_hash: str, now_s: float) -> dict | None:
        """The pending sign-in for this state, removed as it is read: a state works once."""
        with self.tx() as db:
            row = db.execute("SELECT * FROM sign_ins WHERE state_hash = ?", (state_hash,)).fetchone()
            db.execute("DELETE FROM sign_ins WHERE state_hash = ?", (state_hash,))
        if row is None or row["expires_at"] < now_s:
            return None
        return dict(row)

    def user_for_identity(self, issuer: str, subject: str) -> dict:
        """The user signed in by this provider identity, made on first sign-in (waiting for the adult confirmation)."""
        with self.tx() as db:
            row = db.execute("SELECT u.* FROM identities i JOIN users u ON u.id = i.user_id WHERE i.issuer = ? AND i.subject = ?",
                             (issuer, subject)).fetchone()
            if row is not None:
                return dict(row)
            user_id = "u_" + uuid.uuid4().hex
            stamp = now()
            db.execute("INSERT INTO users (id, status, created_at) VALUES (?, 'pending_age', ?)", (user_id, stamp))
            db.execute("INSERT INTO identities VALUES (?, ?, ?, ?)", (issuer, subject, user_id, stamp))
            return dict(db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())

    def user(self, user_id: str) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None

    def confirm_adult(self, user_id: str) -> dict:
        with self.tx() as db:
            db.execute("UPDATE users SET status = 'active', adult_confirmed_at = COALESCE(adult_confirmed_at, ?) WHERE id = ?",
                       (now(), user_id))
            row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise NotFound("user")
        return dict(row)

    def session_create(self, id_hash: str, user_id: str, csrf: str, expires_at: float) -> None:
        with self.tx() as db:
            db.execute("INSERT INTO sessions (id_hash, user_id, csrf, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
                       (id_hash, user_id, csrf, now(), expires_at))

    def session(self, id_hash: str, now_s: float) -> dict | None:
        """A live session with its user, or None when it is unknown, ended, or revoked."""
        with self._lock:
            row = self._db.execute(
                "SELECT s.id_hash, s.user_id, s.csrf, s.expires_at, u.status FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE s.id_hash = ? AND s.revoked_at IS NULL AND s.expires_at > ?", (id_hash, now_s)).fetchone()
        return dict(row) if row else None

    def session_revoke(self, id_hash: str) -> None:
        with self.tx() as db:
            db.execute("UPDATE sessions SET revoked_at = ? WHERE id_hash = ? AND revoked_at IS NULL", (now(), id_hash))

    def session_sweep(self, now_s: float) -> int:
        """Forget sessions that ended more than a day ago and sign-ins that never came back."""
        with self.tx() as db:
            gone = db.execute("DELETE FROM sessions WHERE expires_at < ?", (now_s - 86400,)).rowcount
            gone += db.execute("DELETE FROM sign_ins WHERE expires_at < ?", (now_s,)).rowcount
        return gone

    # ---- jobs ---------------------------------------------------------------------------------------
    @staticmethod
    def _job_dict(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["stages"] = json.loads(d["stages"])
        d["error"] = json.loads(d["error"]) if d["error"] else None
        d.pop("owner")
        return d

    def create_job(self, owner: str, project_id: str, base_revision: int, idempotency_key: str,
                   max_unfinished: int | None = None) -> tuple[dict, bool]:
        """Queue a build, or return the one this key or this revision already has, all in one transaction: two clicks
        never queue two builds of one revision, and the limit on unfinished builds cannot be passed by racing.
        A returned build that is still going carries reused="running"."""
        with self.tx() as db:
            self._project_row(owner, project_id)
            existing = db.execute("SELECT * FROM jobs WHERE owner = ? AND idempotency_key = ?", (owner, idempotency_key)).fetchone()
            if existing is not None:
                if existing["project_id"] != project_id or existing["base_revision"] != base_revision:
                    raise Conflict("idempotency.mismatch", "This idempotency key was already used with a different request")
                return self._job_dict(existing), False
            running = db.execute("SELECT * FROM jobs WHERE owner = ? AND project_id = ? AND base_revision = ? AND state IN "
                                 "('queued','running','cancel_requested') ORDER BY created_at LIMIT 1",
                                 (owner, project_id, base_revision)).fetchone()
            if running is not None:
                return dict(self._job_dict(running), reused="running"), False
            if max_unfinished is not None:
                open_count = db.execute("SELECT COUNT(*) FROM jobs WHERE owner = ? AND state IN ('queued','running','cancel_requested')",
                                        (owner,)).fetchone()[0]
                if open_count >= max_unfinished:
                    raise Busy("quota.jobs", "At most %d generation jobs can be queued or running at once" % max_unfinished)
            job_id = "j-" + uuid.uuid4().hex[:16]
            ts = now()
            db.execute("INSERT INTO jobs (id, project_id, owner, base_revision, state, idempotency_key, created_at, updated_at) "
                       "VALUES (?,?,?,?,?,?,?,?)", (job_id, project_id, owner, base_revision, "queued", idempotency_key, ts, ts))
            db.execute("INSERT INTO usage VALUES (?,?,?,?,?)", (job_id, "local-deterministic", 0.0, 0.0, "queued"))
            row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._job_dict(row), True

    def get_job(self, owner: str, job_id: str) -> dict:
        row = self._one("SELECT * FROM jobs WHERE id = ? AND owner = ?", (job_id, owner))
        if row is None:
            raise NotFound("job")
        return self._job_dict(row)

    def list_jobs(self, owner: str, project_id: str | None = None, limit: int = 100) -> list[dict]:
        if project_id:
            rows = self._all("SELECT j.*, u.provider, u.estimated, u.actual FROM jobs j JOIN usage u ON u.job_id = j.id "
                             "WHERE j.owner = ? AND j.project_id = ? ORDER BY j.created_at DESC LIMIT ?", (owner, project_id, limit))
        else:
            rows = self._all("SELECT j.*, u.provider, u.estimated, u.actual FROM jobs j JOIN usage u ON u.job_id = j.id "
                             "WHERE j.owner = ? ORDER BY j.created_at DESC LIMIT ?", (owner, limit))
        return [self._job_dict(r) for r in rows]

    def update_job(self, job_id: str, when: tuple[str, ...] | None = None, **fields) -> bool:
        """Worker-side update (the worker only handles job ids it dequeued for the owning user). With `when`, the
        update is a compare-and-set: it only happens while the job is in one of those states, so a cancel that
        arrived in between is never overwritten. Returns whether the job was updated."""
        for key in ("stages", "error"):
            if key in fields and fields[key] is not None:
                fields[key] = json.dumps(fields[key])
        fields["updated_at"] = now()
        cols = ", ".join("%s = ?" % k for k in fields)
        guard = (" AND state IN (%s)" % ",".join("?" * len(when))) if when else ""
        with self.tx() as db:
            changed = db.execute("UPDATE jobs SET %s WHERE id = ?%s" % (cols, guard), (*fields.values(), job_id, *(when or ()))).rowcount
            if changed and "state" in fields:
                db.execute("UPDATE usage SET status = ? WHERE job_id = ?", (fields["state"], job_id))
        return bool(changed)

    def request_cancel(self, owner: str, job_id: str) -> dict:
        with self.tx() as db:
            row = db.execute("SELECT state, stage FROM jobs WHERE id = ? AND owner = ?", (job_id, owner)).fetchone()
            if row is None:
                raise NotFound("job")
            if row["state"] == "queued":
                db.execute("UPDATE jobs SET state = 'cancelled', updated_at = ? WHERE id = ?", (now(), job_id))
                db.execute("UPDATE usage SET status = 'cancelled' WHERE job_id = ?", (job_id,))
            elif row["state"] == "running":
                if row["stage"] == "delivery":
                    raise Conflict("job.finishing", "This build is already being delivered and can no longer be cancelled")
                db.execute("UPDATE jobs SET state = 'cancel_requested', updated_at = ? WHERE id = ?", (now(), job_id))
        return self.get_job(owner, job_id)

    def open_job(self, owner: str, project_id: str, revision: int) -> dict | None:
        """A build of this revision that has not finished yet, if there is one."""
        row = self._one("SELECT * FROM jobs WHERE owner = ? AND project_id = ? AND base_revision = ? AND state IN ('queued','running') "
                        "ORDER BY created_at DESC LIMIT 1", (owner, project_id, revision))
        return self._job_dict(row) if row else None

    def job_for_release(self, owner: str, release_id: str) -> dict | None:
        row = self._one("SELECT * FROM jobs WHERE owner = ? AND release_id = ? AND state = 'succeeded' ORDER BY updated_at DESC LIMIT 1",
                        (owner, release_id))
        return self._job_dict(row) if row else None

    def job_state(self, job_id: str) -> str | None:
        row = self._one("SELECT state FROM jobs WHERE id = ?", (job_id,))
        return row["state"] if row else None

    def unfinished_jobs(self) -> list[dict]:
        return [dict(r) for r in self._all("SELECT id, owner, attempt, state FROM jobs WHERE state IN ('queued','running','cancel_requested') ORDER BY created_at")]

    # ---- releases & library ---------------------------------------------------------------------------
    @staticmethod
    def _release_dict(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["summary"] = json.loads(d["summary"])
        d["listed"], d["runtime_validated"], d["capture"] = bool(d["listed"]), bool(d["runtime_validated"]), bool(d["capture"])
        d.pop("owner")
        return d

    def upsert_release(self, owner: str, release_id: str, project_id: str, revision: int, manifest_hash: str,
                       runtime_version: str, summary: dict, runtime_validated: bool) -> dict:
        with self.tx() as db:
            row = db.execute("SELECT * FROM releases WHERE id = ?", (release_id,)).fetchone()
            if row is None:
                db.execute("INSERT INTO releases (id, project_id, owner, revision, manifest_hash, runtime_version, created_at, summary, runtime_validated) "
                           "VALUES (?,?,?,?,?,?,?,?,?)", (release_id, project_id, owner, revision, manifest_hash, runtime_version, now(),
                                                         json.dumps(summary), int(runtime_validated)))
            elif row["owner"] != owner or row["manifest_hash"] != manifest_hash:
                raise Conflict("release.exists", "A different release already uses this id")
            elif runtime_validated and not row["runtime_validated"]:
                db.execute("UPDATE releases SET runtime_validated = 1 WHERE id = ?", (release_id,))
        return self.get_release(owner, release_id)

    def get_release(self, owner: str, release_id: str) -> dict:
        row = self._one("SELECT * FROM releases WHERE id = ? AND owner = ?", (release_id, owner))
        if row is None:
            raise NotFound("release")
        return self._release_dict(row)

    def list_releases(self, owner: str, listed_only: bool = True, project_id: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM releases WHERE owner = ?", [owner]
        if listed_only:
            # A deleted project's versions leave Discover with it and come back if the project is restored. The
            # showcase games have no project row of their own kind to delete, so they are unaffected.
            sql += " AND listed = 1 AND project_id NOT IN (SELECT id FROM projects WHERE deleted_at IS NOT NULL)"
        if project_id:
            sql += " AND project_id = ?"
            args.append(project_id)
        return [self._release_dict(r) for r in self._all(sql + " ORDER BY COALESCE(listed_at, created_at) DESC", tuple(args))]

    def set_release_flags(self, owner: str, release_id: str, **flags) -> dict:
        self.get_release(owner, release_id)
        with self.tx() as db:
            if "listed" in flags:
                db.execute("UPDATE releases SET listed = ?, listed_at = ? WHERE id = ? AND owner = ?",
                           (int(flags["listed"]), now() if flags["listed"] else None, release_id, owner))
            if "capture" in flags:
                db.execute("UPDATE releases SET capture = ? WHERE id = ? AND owner = ?", (int(flags["capture"]), release_id, owner))
        return self.get_release(owner, release_id)

    def publish_release(self, owner: str, project_id: str, release_id: str) -> tuple[dict, list[str]]:
        """List one build of a project and unlist whichever was listed before, in one transaction, so a crash can
        never leave a game with nothing listed. Returns the release and the ids it replaced."""
        with self.tx() as db:
            row = db.execute("SELECT listed, revision FROM releases WHERE id = ? AND owner = ? AND project_id = ?",
                             (release_id, owner, project_id)).fetchone()
            if row is None:
                raise NotFound("release")
            replaced = [r["id"] for r in db.execute("SELECT id FROM releases WHERE owner = ? AND project_id = ? AND listed = 1 AND id != ?",
                                                    (owner, project_id, release_id)).fetchall()]
            db.execute("UPDATE releases SET listed = 0, listed_at = NULL WHERE owner = ? AND project_id = ? AND listed = 1 AND id != ?",
                       (owner, project_id, release_id))
            if not row["listed"]:
                ts = now()
                db.execute("UPDATE releases SET listed = 1, listed_at = ? WHERE id = ? AND owner = ?", (ts, release_id, owner))
                db.execute("INSERT INTO events (owner, kind, project_id, subject, data, created_at) VALUES (?,?,?,?,?,?)",
                           (owner, "release.published", project_id, release_id, json.dumps({"revision": row["revision"]}), ts))
        return self.get_release(owner, release_id), replaced

    def library(self, owner: str) -> list[dict]:
        rows = self._all("SELECT l.release_id, l.added_at, l.last_played, l.saved FROM library l WHERE l.owner = ? "
                         "ORDER BY COALESCE(l.last_played, l.added_at) DESC", (owner,))
        return [dict(r, saved=bool(r["saved"])) for r in map(dict, rows)]

    def library_put(self, owner: str, release_id: str, saved: bool = True) -> dict:
        self.get_release(owner, release_id)
        with self.tx() as db:
            db.execute("INSERT INTO library (owner, release_id, added_at, saved) VALUES (?,?,?,?) "
                       "ON CONFLICT(owner, release_id) DO UPDATE SET saved = MAX(saved, excluded.saved)", (owner, release_id, now(), int(saved)))
        return next(e for e in self.library(owner) if e["release_id"] == release_id)

    def library_remove(self, owner: str, release_id: str) -> bool:
        with self.tx() as db:
            cur = db.execute("DELETE FROM library WHERE owner = ? AND release_id = ?", (owner, release_id))
            return cur.rowcount > 0

    def mark_played(self, owner: str, release_id: str) -> None:
        with self.tx() as db:
            db.execute("INSERT INTO library (owner, release_id, added_at, last_played, saved) VALUES (?,?,?,?,0) "
                       "ON CONFLICT(owner, release_id) DO UPDATE SET last_played = excluded.last_played", (owner, release_id, now(), now()))

    def record_save(self, release_id: str, player_id: str, schema_version: int, state: dict) -> None:
        with self.tx() as db:
            db.execute("INSERT INTO saves VALUES (?,?,?,?,?) ON CONFLICT(release_id, player_id) DO UPDATE SET "
                       "schema_version = excluded.schema_version, state = excluded.state, updated_at = excluded.updated_at",
                       (release_id, player_id, schema_version, json.dumps(state), now()))

    def get_save(self, release_id: str, player_id: str) -> dict | None:
        row = self._one("SELECT * FROM saves WHERE release_id = ? AND player_id = ?", (release_id, player_id))
        return dict(row, state=json.loads(row["state"])) if row else None

    # ---- launches, settings, assets ---------------------------------------------------------------------
    def create_launch(self, owner: str, kind: str, release_id: str | None, project_id: str | None) -> dict:
        launch_id = "l-" + uuid.uuid4().hex[:16]
        with self.tx() as db:
            db.execute("INSERT INTO launches (id, owner, kind, release_id, project_id, state, started_at) VALUES (?,?,?,?,?,?,?)",
                       (launch_id, owner, kind, release_id, project_id, "starting", now()))
        return self.get_launch(owner, launch_id)

    def update_launch(self, launch_id: str, **fields) -> None:
        cols = ", ".join("%s = ?" % k for k in fields)
        with self.tx() as db:
            db.execute("UPDATE launches SET %s WHERE id = ?" % cols, (*fields.values(), launch_id))

    def get_launch(self, owner: str, launch_id: str) -> dict:
        row = self._one("SELECT * FROM launches WHERE id = ? AND owner = ?", (launch_id, owner))
        if row is None:
            raise NotFound("launch")
        d = dict(row)
        d.pop("owner")
        return d

    def close_stale_launches(self) -> None:
        with self.tx() as db:
            db.execute("UPDATE launches SET state = 'exited', message = 'API restarted', ended_at = ? WHERE state IN ('starting','running')", (now(),))

    def get_settings(self, owner: str) -> dict:
        return {r["key"]: json.loads(r["value"]) for r in self._all("SELECT key, value FROM settings WHERE owner = ?", (owner,))}

    def put_settings(self, owner: str, values: dict) -> dict:
        with self.tx() as db:
            for key, value in values.items():
                db.execute("INSERT INTO settings VALUES (?,?,?) ON CONFLICT(owner, key) DO UPDATE SET value = excluded.value",
                           (owner, key, json.dumps(value)))
        return self.get_settings(owner)

    def reset_settings(self, owner: str) -> None:
        with self.tx() as db:
            db.execute("DELETE FROM settings WHERE owner = ?", (owner,))

    def sync_assets(self, records: list[dict]) -> None:
        with self.tx() as db:
            for r in records:
                db.execute("INSERT INTO assets VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET hash = excluded.hash, "
                           "provenance = excluded.provenance, bytes = excluded.bytes",
                           (r["id"], r["sha256"], "builtin:" + r["id"],
                            json.dumps({k: r[k] for k in ("source", "author", "license", "allowed_uses")}), r["bytes"]))

    # ---- saved presets -----------------------------------------------------------------------------------
    def list_presets(self, owner: str) -> list[dict]:
        rows = self._all("SELECT * FROM presets WHERE owner = ? ORDER BY updated_at DESC", (owner,))
        return [{"preset": json.loads(r["preset"]), "saved_at": r["updated_at"]} for r in rows]

    def get_preset(self, owner: str, preset_id: str) -> dict:
        row = self._one("SELECT * FROM presets WHERE owner = ? AND preset_id = ?", (owner, preset_id))
        if row is None:
            raise NotFound("preset")
        return {"preset": json.loads(row["preset"]), "saved_at": row["updated_at"]}

    def free_preset_id(self, owner: str, base: str, taken: set[str]) -> str:
        """`base`, or `base-2`, `base-3`... : the first id this builder and the gallery are not using."""
        used = taken | {r[0] for r in self._all("SELECT preset_id FROM presets WHERE owner = ?", (owner,))}
        candidate, n = base, 1
        while candidate in used:
            n += 1
            candidate = "%s-%d" % (base[:60], n)
        return candidate

    def save_preset(self, owner: str, preset: dict) -> dict:
        ts = now()
        with self.tx() as db:
            count = db.execute("SELECT COUNT(*) FROM presets WHERE owner = ?", (owner,)).fetchone()[0]
            if count >= MAX_SAVED_PRESETS:
                raise Conflict("preset.limit", "You can keep up to %d saved presets. Delete one to save another." % MAX_SAVED_PRESETS)
            db.execute("INSERT INTO presets (owner, preset_id, preset, created_at, updated_at) VALUES (?,?,?,?,?)",
                       (owner, preset["preset_id"], json.dumps(preset), ts, ts))
        return {"preset": preset, "saved_at": ts}

    def delete_preset(self, owner: str, preset_id: str) -> None:
        with self.tx() as db:
            if db.execute("DELETE FROM presets WHERE owner = ? AND preset_id = ?", (owner, preset_id)).rowcount == 0:
                raise NotFound("preset")

    # ---- local event log -----------------------------------------------------------------------------------
    def record_event(self, owner: str, kind: str, project_id: str | None = None, subject: str | None = None,
                     data: dict | None = None) -> None:
        with self.tx() as db:
            db.execute("INSERT INTO events (owner, kind, project_id, subject, data, created_at) VALUES (?,?,?,?,?,?)",
                       (owner, kind, project_id, subject, json.dumps(data or {}), now()))
            # Bounded: once an owner passes the cap, the oldest New game usage rows go first. Rows that builder
            # progress is counted from (worlds fired, checks, releases) are few and are never pruned.
            if kind.startswith(USAGE_PREFIX):
                db.execute("DELETE FROM events WHERE owner = ? AND kind LIKE ? AND id <= "
                           "(SELECT MAX(id) FROM events WHERE owner = ?) - ?",
                           (owner, USAGE_PREFIX + "%", owner, MAX_EVENTS_PER_OWNER))

    def has_event(self, owner: str, kind: str, project_id: str | None = None) -> bool:
        if project_id is None:
            return self._one("SELECT 1 FROM events WHERE owner = ? AND kind = ? LIMIT 1", (owner, kind)) is not None
        return self._one("SELECT 1 FROM events WHERE owner = ? AND kind = ? AND project_id = ? LIMIT 1",
                         (owner, kind, project_id)) is not None

    def events(self, owner: str, kinds: tuple[str, ...] | None = None, limit: int = MAX_EVENTS_PER_OWNER) -> list[dict]:
        sql, args = "SELECT * FROM events WHERE owner = ?", [owner]
        if kinds:
            sql += " AND kind IN (%s)" % ",".join("?" * len(kinds))
            args += list(kinds)
        rows = self._all(sql + " ORDER BY id ASC LIMIT ?", tuple(args + [limit]))
        return [{"id": r["id"], "kind": r["kind"], "project_id": r["project_id"], "subject": r["subject"],
                 "data": json.loads(r["data"]), "created_at": r["created_at"]} for r in rows]

    def clear_events(self, owner: str, prefix: str) -> int:
        with self.tx() as db:
            return db.execute("DELETE FROM events WHERE owner = ? AND kind LIKE ?", (owner, prefix + "%")).rowcount

    def _progress_rows(self, owner: str) -> tuple[dict[str, dict], dict[str, list[dict]]]:
        """Every recorded row progress is counted from, for all of an owner's projects, read in one pass.

        A world is a build that was produced: one per release, however many jobs led to it. A job that finished
        after its project was deleted is not counted. Each world and each published release carries a hash of the
        game it holds ("content"), so the same game is not counted twice across copies.
        """
        projects = {r["id"]: {"kind": json.loads(r["origin"]).get("kind"), "deleted_at": r["deleted_at"]}
                    for r in self._all("SELECT id, origin, deleted_at FROM projects WHERE owner = ?", (owner,))}

        def known(pid: str | None) -> bool:
            return pid is not None and pid in projects
        worlds, failed, built = [], [], set()
        for r in self._all("SELECT j.project_id, j.state, j.error, j.updated_at, j.base_revision, j.release_id, r.revision, "
                           "r.runtime_validated, r.summary FROM jobs j LEFT JOIN releases r ON r.id = j.release_id "
                           "WHERE j.owner = ? AND j.state IN ('succeeded','failed') ORDER BY j.updated_at", (owner,)):
            pid = r["project_id"]
            if not known(pid):
                continue
            gone = projects[pid]["deleted_at"]
            if gone is not None and r["updated_at"] > gone:
                continue
            if r["state"] == "succeeded" and r["summary"] is not None:
                if r["release_id"] in built:
                    continue
                built.add(r["release_id"])
                worlds.append({"project_id": pid, "revision": r["revision"], "at": r["updated_at"],
                               "checked": bool(r["runtime_validated"]), "biome": json.loads(r["summary"]).get("biome"),
                               "content": self.spec_key(pid, r["revision"], award=True)})
            elif r["state"] == "failed" and r["error"] and json.loads(r["error"]).get("code") == "game_check.failed":
                failed.append({"project_id": pid, "revision": r["base_revision"], "at": r["updated_at"]})
        published = [{"project_id": e["project_id"], "revision": e["data"].get("revision"), "at": e["created_at"]}
                     for e in self.events(owner, ("release.published",)) if known(e["project_id"])]
        # Releases published before publishing was logged: the listed flag and its time are the record.
        seen = {(p["project_id"], p["revision"]) for p in published}
        for r in self._all("SELECT project_id, revision, listed_at FROM releases WHERE owner = ? AND listed = 1 AND listed_at IS NOT NULL", (owner,)):
            if known(r["project_id"]) and (r["project_id"], r["revision"]) not in seen:
                published.append({"project_id": r["project_id"], "revision": r["revision"], "at": r["listed_at"]})
        for p in published:
            p["content"] = self.spec_key(p["project_id"], p["revision"], award=True) if isinstance(p["revision"], int) else None
        launches = []
        for r in self._all("SELECT l.kind, COALESCE(l.project_id, r.project_id) AS project_id, l.started_at FROM launches l "
                           "LEFT JOIN releases r ON r.id = l.release_id WHERE l.owner = ? AND l.kind IN ('play','playtest','editor') "
                           "AND l.state IN ('running','exited')", (owner,)):
            if known(r["project_id"]):
                launches.append({"kind": r["kind"], "project_id": r["project_id"], "at": r["started_at"]})
        edits = [{"project_id": r["project_id"], "at": r["created_at"]} for r in self._all(
            "SELECT v.project_id, v.created_at FROM revisions v JOIN projects p ON p.id = v.project_id "
            "WHERE p.owner = ? AND v.kind = 'edit'", (owner,)) if known(r["project_id"])]
        return projects, {"worlds": worlds, "failed": failed, "published": published, "launches": launches, "edits": edits}

    def progress_facts(self, owner: str, project_id: str | None = None) -> dict:
        """What builder progress is counted from (see progress.py): rows that were written when the thing happened.

        Without a project, games Kiln installed itself (origin "showcase") are left out: the builder did not make
        them. The same game built or published in more than one project (a copy that changed nothing) is counted
        once, the first time. With a project, only that project's rows are returned, whatever its origin. Deleted
        projects still count, because what was done in them was done.
        """
        projects, rows = self._progress_rows(owner)
        if project_id is not None:
            return {k: [r for r in v if r["project_id"] == project_id] for k, v in rows.items()}
        mine = {k: [r for r in v if projects[r["project_id"]]["kind"] != "showcase"] for k, v in rows.items()}
        for kind in ("worlds", "published"):
            seen, once = set(), []
            for r in sorted(mine[kind], key=lambda x: x["at"]):
                content = r.get("content") or (r["project_id"], r["revision"])
                if content not in seen:
                    seen.add(content)
                    once.append(r)
            mine[kind] = once
        return mine

    def progress_by_project(self, owner: str) -> dict[str, dict]:
        """progress_facts for every project at once (the Projects list needs each project's quests)."""
        projects, rows = self._progress_rows(owner)
        out = {pid: {k: [] for k in rows} for pid in projects}
        for kind, items in rows.items():
            for r in items:
                out[r["project_id"]][kind].append(r)
        return out

    def counts(self, owner: str) -> dict:
        def n(sql: str) -> int:
            return self._one(sql, (owner,))[0]
        return {"projects": n("SELECT COUNT(*) FROM projects WHERE owner = ? AND deleted_at IS NULL"),
                "releases": n("SELECT COUNT(*) FROM releases WHERE owner = ?"),
                "listed_releases": n("SELECT COUNT(*) FROM releases WHERE owner = ? AND listed = 1"),
                "jobs": n("SELECT COUNT(*) FROM jobs WHERE owner = ?"),
                "library": n("SELECT COUNT(*) FROM library WHERE owner = ? AND saved = 1")}
