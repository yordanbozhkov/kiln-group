"""Improvement plan phase 4, engineering hygiene (review API-11, API-16, WEB-15, WEB-17, API-17)."""
import sqlite3

import pytest

from quanta_api import store as store_module
from quanta_api.store import Store


def test_the_database_waits_for_locks_and_writes_through(tmp_path):
    db = Store(tmp_path / "kiln.db")
    try:
        assert db._db.execute("PRAGMA synchronous").fetchone()[0] == 2          # FULL
        assert db._db.execute("PRAGMA busy_timeout").fetchone()[0] == store_module.BUSY_TIMEOUT_MS
    finally:
        db.close()


def test_a_database_from_a_newer_kiln_is_refused_not_used(tmp_path):
    path = tmp_path / "kiln.db"
    Store(path).close()
    raw = sqlite3.connect(str(path))
    raw.execute("INSERT INTO schema_migrations VALUES (999, '2030-01-01T00:00:00.000Z')")
    raw.commit()
    raw.close()
    with pytest.raises(RuntimeError, match="written by a newer version of Kiln"):
        Store(path)


def test_large_stored_answers_are_compressed_and_replayed_exactly(tmp_path):
    db = Store(tmp_path / "kiln.db")
    try:
        big = {"spec": {"entities": [{"id": "e%05d" % n, "position": [n, 0, n]} for n in range(2000)]}}
        assert db.idempotent_claim("local-dev", "scope", "big-key-000001", "h")[0] == "claimed"
        db.idempotent_put("local-dev", "scope", "big-key-000001", "h", 200, big)
        raw = db._db.execute("SELECT response FROM idempotency WHERE key = 'big-key-000001'").fetchone()[0]
        assert raw.startswith("z:") and len(raw) < len(str(big)) / 3
        assert db.idempotent_claim("local-dev", "scope", "big-key-000001", "h") == ("replay", (200, big))
        small = {"ok": True}
        db.idempotent_claim("local-dev", "scope", "small-key-00001", "h")
        db.idempotent_put("local-dev", "scope", "small-key-00001", "h", 201, small)
        assert db._db.execute("SELECT response FROM idempotency WHERE key = 'small-key-00001'").fetchone()[0] == '{"ok": true}'
    finally:
        db.close()


def test_finished_requests_are_swept_while_kiln_runs(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from conftest import Api, make_settings
    from quanta_api import app as app_module
    monkeypatch.setattr(app_module, "IDEMPOTENCY_SWEEP_S", 0)
    with TestClient(app_module.create_app(make_settings(tmp_path))) as client:
        api = Api(client)
        store = client.app.state.store
        store.idempotent_claim("local-dev", "scope", "old-key-0000001", "h")
        store.idempotent_put("local-dev", "scope", "old-key-0000001", "h", 200, {"ok": True})
        with store.tx() as db:
            db.execute("UPDATE idempotency SET created_at = '2000-01-01T00:00:00.000Z' WHERE key = 'old-key-0000001'")
        assert api.post("/projects", {"template_id": "forest-survival"}, headers=api.headers(True)).status_code == 201
        assert store._db.execute("SELECT COUNT(*) FROM idempotency WHERE key = 'old-key-0000001'").fetchone()[0] == 0
