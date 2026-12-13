"""SQLite persistence: projects, immutable revisions, jobs, releases, library, idempotency, settings, saved presets, local events.

WAL mode, foreign keys and explicit transactions. Every query that touches user data takes an owner and
filters on it. Revisions are append-only: undo, redo and restore create new revisions from prior content.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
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
]
MAX_SAVED_PRESETS = 50
MAX_EVENTS_PER_OWNER = 20000
USAGE_PREFIX = "newgame."          # New game usage counts; everything else in the log is builder progress


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class NotFound(Exception):
    pass


class Conflict(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details or {}


class Store:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA synchronous=NORMAL")
        self._migrate()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _migrate(self) -> None:
        with self._lock:
            self._db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
            done = {r[0] for r in self._db.execute("SELECT version FROM schema_migrations")}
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

    def rename_project(self, owner: str, project_id: str, name: str) -> dict:
        with self.tx() as db:
            self._project_row(owner, project_id)
            db.execute("UPDATE projects SET name = ?, updated_at = ? WHERE id = ? AND owner = ?", (name, now(), project_id, owner))
        return self.get_project(owner, project_id)

    def delete_project(self, owner: str, project_id: str) -> dict:
        """Soft delete. Releases, their packages and save state are intentionally retained."""
        with self.tx() as db:
            self._project_row(owner, project_id)
            db.execute("UPDATE projects SET deleted_at = ? WHERE id = ? AND owner = ?", (now(), project_id, owner))
            kept = db.execute("SELECT COUNT(*) FROM releases WHERE project_id = ? AND owner = ?", (project_id, owner)).fetchone()[0]
        return {"deleted": project_id, "releases_retained": kept}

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
                        kind: str = "edit", content_from: int | None = None) -> dict:
        """Optimistic-concurrency append. kind: edit | restore | undo | redo."""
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
            db.execute("UPDATE projects SET current_revision = ?, updated_at = ? WHERE id = ?", (new_rev, ts, project_id))
        return self.get_revision(owner, project_id, new_rev)

    # ---- idempotency ------------------------------------------------------------------------------
    def idempotent_get(self, owner: str, scope: str, key: str, request_hash: str) -> tuple[int, dict] | None:
        row = self._one("SELECT * FROM idempotency WHERE owner = ? AND scope = ? AND key = ?", (owner, scope, key))
        if row is None:
            return None
        if row["request_hash"] != request_hash:
            raise Conflict("idempotency.mismatch", "This idempotency key was already used with a different request")
        return row["status_code"], json.loads(row["response"])

    def idempotent_put(self, owner: str, scope: str, key: str, request_hash: str, status_code: int, response: dict) -> None:
        with self.tx() as db:
            db.execute("INSERT OR IGNORE INTO idempotency VALUES (?,?,?,?,?,?,?)",
                       (owner, scope, key, request_hash, status_code, json.dumps(response), now()))

    # ---- jobs ---------------------------------------------------------------------------------------
    @staticmethod
    def _job_dict(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["stages"] = json.loads(d["stages"])
        d["error"] = json.loads(d["error"]) if d["error"] else None
        d.pop("owner")
        return d

    def create_job(self, owner: str, project_id: str, base_revision: int, idempotency_key: str) -> tuple[dict, bool]:
        with self.tx() as db:
            self._project_row(owner, project_id)
            existing = db.execute("SELECT * FROM jobs WHERE owner = ? AND idempotency_key = ?", (owner, idempotency_key)).fetchone()
            if existing is not None:
                if existing["project_id"] != project_id or existing["base_revision"] != base_revision:
                    raise Conflict("idempotency.mismatch", "This idempotency key was already used with a different request")
                return self._job_dict(existing), False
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

    def update_job(self, job_id: str, **fields) -> None:
        """Worker-side update (the worker only handles job ids it dequeued for the owning user)."""
        for key in ("stages", "error"):
            if key in fields and fields[key] is not None:
                fields[key] = json.dumps(fields[key])
        fields["updated_at"] = now()
        cols = ", ".join("%s = ?" % k for k in fields)
        with self.tx() as db:
            db.execute("UPDATE jobs SET %s WHERE id = ?" % cols, (*fields.values(), job_id))
            if "state" in fields:
                db.execute("UPDATE usage SET status = ? WHERE job_id = ?", (fields["state"], job_id))

    def request_cancel(self, owner: str, job_id: str) -> dict:
        with self.tx() as db:
            row = db.execute("SELECT state FROM jobs WHERE id = ? AND owner = ?", (job_id, owner)).fetchone()
            if row is None:
                raise NotFound("job")
            if row["state"] == "queued":
                db.execute("UPDATE jobs SET state = 'cancelled', updated_at = ? WHERE id = ?", (now(), job_id))
                db.execute("UPDATE usage SET status = 'cancelled' WHERE job_id = ?", (job_id,))
            elif row["state"] == "running":
                db.execute("UPDATE jobs SET state = 'cancel_requested', updated_at = ? WHERE id = ?", (now(), job_id))
        return self.get_job(owner, job_id)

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
            sql += " AND listed = 1"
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

    def progress_facts(self, owner: str, project_id: str | None = None) -> dict:
        """What builder progress is counted from (see progress.py): rows that were written when the thing happened.

        Without a project, games Kiln installed itself (origin "showcase") are left out: the builder did not make
        them. With a project, only that project's rows are returned, whatever its origin. Deleted projects still
        count, because what was done in them was done.
        """
        own = {r["id"]: json.loads(r["origin"]).get("kind") for r in self._all("SELECT id, origin FROM projects WHERE owner = ?", (owner,))}

        def keep(pid: str | None) -> bool:
            if pid is None or pid not in own:
                return False
            return pid == project_id if project_id is not None else own[pid] != "showcase"
        worlds, failed = [], []
        for r in self._all("SELECT j.project_id, j.state, j.error, j.updated_at, j.base_revision, r.revision, r.runtime_validated, r.summary "
                           "FROM jobs j LEFT JOIN releases r ON r.id = j.release_id WHERE j.owner = ? AND j.state IN ('succeeded','failed') "
                           "ORDER BY j.updated_at", (owner,)):
            if not keep(r["project_id"]):
                continue
            if r["state"] == "succeeded" and r["summary"] is not None:
                worlds.append({"project_id": r["project_id"], "revision": r["revision"], "at": r["updated_at"],
                               "checked": bool(r["runtime_validated"]), "biome": json.loads(r["summary"]).get("biome")})
            elif r["state"] == "failed" and r["error"] and json.loads(r["error"]).get("code") == "game_check.failed":
                failed.append({"project_id": r["project_id"], "revision": r["base_revision"], "at": r["updated_at"]})
        published = [{"project_id": e["project_id"], "revision": e["data"].get("revision"), "at": e["created_at"]}
                     for e in self.events(owner, ("release.published",)) if keep(e["project_id"])]
        # Releases published before publishing was logged: the listed flag and its time are the record.
        seen = {(p["project_id"], p["revision"]) for p in published}
        for r in self._all("SELECT project_id, revision, listed_at FROM releases WHERE owner = ? AND listed = 1 AND listed_at IS NOT NULL", (owner,)):
            if keep(r["project_id"]) and (r["project_id"], r["revision"]) not in seen:
                published.append({"project_id": r["project_id"], "revision": r["revision"], "at": r["listed_at"]})
        launches = []
        for r in self._all("SELECT l.kind, COALESCE(l.project_id, r.project_id) AS project_id, l.started_at FROM launches l "
                           "LEFT JOIN releases r ON r.id = l.release_id WHERE l.owner = ? AND l.kind IN ('play','playtest','editor') "
                           "AND l.state IN ('running','exited')", (owner,)):
            if keep(r["project_id"]):
                launches.append({"kind": r["kind"], "project_id": r["project_id"], "at": r["started_at"]})
        edits = [{"project_id": r["project_id"], "at": r["created_at"]} for r in self._all(
            "SELECT v.project_id, v.created_at FROM revisions v JOIN projects p ON p.id = v.project_id "
            "WHERE p.owner = ? AND v.kind = 'edit'", (owner,)) if keep(r["project_id"])]
        return {"worlds": worlds, "failed": failed, "published": published, "launches": launches, "edits": edits}

    def counts(self, owner: str) -> dict:
        def n(sql: str) -> int:
            return self._one(sql, (owner,))[0]
        return {"projects": n("SELECT COUNT(*) FROM projects WHERE owner = ? AND deleted_at IS NULL"),
                "releases": n("SELECT COUNT(*) FROM releases WHERE owner = ?"),
                "listed_releases": n("SELECT COUNT(*) FROM releases WHERE owner = ? AND listed = 1"),
                "jobs": n("SELECT COUNT(*) FROM jobs WHERE owner = ?"),
                "library": n("SELECT COUNT(*) FROM library WHERE owner = ? AND saved = 1")}
