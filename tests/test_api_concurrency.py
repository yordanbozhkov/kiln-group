"""Job and edit races from the 2026-12-14 review (improvement plan 1.9 to 1.11, 1.15). No Godot needed."""
import sqlite3
import threading

from fastapi.testclient import TestClient

from conftest import Api, make_settings
from quanta_api.app import create_app
from quanta_api.store import MIGRATIONS, Busy, Store
from quanta_engine import director


def project_in(store, pid="p-race00000000"):
    spec = director.build_blueprint(pid, "Race", {"biome": "forest", "genre": "survival", "seed": 4})
    store.create_project("local-dev", pid, "Race", spec, {"kind": "template", "template_id": "forest-survival"})
    return pid


# ---- 1.9 a cancel is never overwritten by the worker --------------------------------------------------------------
def test_job_state_updates_are_compare_and_set(tmp_path):
    store = Store(tmp_path / "q.db")
    pid = project_in(store)
    job, created = store.create_job("local-dev", pid, 1, "k1")
    assert created
    store.request_cancel("local-dev", job["id"])                     # queued -> cancelled at once
    assert store.update_job(job["id"], when=("queued", "running"), state="running") is False
    assert store.job_state(job["id"]) == "cancelled"
    store.close()


def test_a_cancel_between_reading_and_starting_the_job_is_honoured(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, job_stage_delay_s=0.2))) as client:
        api = Api(client)
        store = client.app.state.store
        pid = api.post("/projects", {"template_id": "forest-survival"}).json()["id"]
        real_get = store.get_job

        def get_then_cancel(owner, job_id):          # the worker reads the job; the builder cancels right after
            job = real_get(owner, job_id)
            if job["state"] == "queued" and job["attempt"] == 0:
                store.update_job(job_id, state="cancel_requested")
            return job
        store.get_job = get_then_cancel
        try:
            job = api.post(f"/projects/{pid}/jobs", {"expected_revision": 1}).json()
            for _ in range(200):
                state = store.job_state(job["id"])
                if state in ("cancelled", "succeeded", "failed"):
                    break
                threading.Event().wait(0.05)
        finally:
            store.get_job = real_get
        assert store.job_state(job["id"]) == "cancelled"
        assert api.get(f"/projects/{pid}/builds").json()["builds"] == []


# ---- 1.10 one open build per revision, decided in one transaction -------------------------------------------------
def test_two_requests_for_one_revision_queue_one_build(tmp_path):
    store = Store(tmp_path / "q.db")
    pid = project_in(store)
    first, created = store.create_job("local-dev", pid, 1, "a")
    second, created_again = store.create_job("local-dev", pid, 1, "b")
    assert created and not created_again and second["id"] == first["id"] and second["reused"] == "running"
    try:                                                   # the database itself refuses a second open build
        with store.tx() as db:
            db.execute("INSERT INTO jobs (id, project_id, owner, base_revision, state, idempotency_key, created_at, updated_at) "
                       "VALUES ('j-dupe', ?, 'local-dev', 1, 'queued', 'c', 'x', 'x')", (pid,))
        raise AssertionError("a second open build of one revision was stored")
    except sqlite3.IntegrityError:
        pass
    store.close()


def test_the_open_build_limit_is_checked_inside_the_transaction(tmp_path):
    store = Store(tmp_path / "q.db")
    pids = [project_in(store, "p-race0000000%d" % n) for n in range(3)]
    store.create_job("local-dev", pids[0], 1, "a", max_unfinished=2)
    store.create_job("local-dev", pids[1], 1, "b", max_unfinished=2)
    try:
        store.create_job("local-dev", pids[2], 1, "c", max_unfinished=2)
        raise AssertionError("the limit was passed")
    except Busy as exc:
        assert exc.code == "quota.jobs"
    store.close()


def test_migration_closes_duplicate_open_builds(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(str(path))
    for _version, sql in MIGRATIONS[:2]:
        db.executescript(sql)
    db.execute("CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
    db.executemany("INSERT INTO schema_migrations VALUES (?, 'x')", [(1,), (2,)])
    db.execute("INSERT INTO projects (id, owner, name, current_revision, created_at, updated_at, origin) "
               "VALUES ('p-1', 'o', 'n', 1, 'x', 'x', '{}')")
    for n, ts in enumerate(("2026-01-01", "2026-01-02")):
        db.execute("INSERT INTO jobs (id, project_id, owner, base_revision, state, idempotency_key, created_at, updated_at) "
                   "VALUES (?, 'p-1', 'o', 1, 'queued', ?, ?, ?)", ("j-%d" % n, "k%d" % n, ts, ts))
    db.commit()
    db.close()
    store = Store(path)
    assert store.schema_version() == 4            # 3: one open build per revision; 4: accounts
    assert [store.job_state("j-0"), store.job_state("j-1")] == ["queued", "cancelled"]
    store.close()


# ---- 1.11 a retried edit after the commit replays instead of conflicting ------------------------------------------
def test_a_retried_edit_replays_after_its_commit(tmp_path):
    with TestClient(create_app(make_settings(tmp_path))) as client:
        api = Api(client)
        pid = api.post("/projects", {"template_id": "forest-survival"}).json()["id"]
        command = {"command": "world.configure", "command_version": 1, "project_id": pid, "expected_revision": 1,
                   "idempotency_key": "edit-once-0001",
                   "parameters": dict(api.get(f"/projects/{pid}/revisions/1").json()["spec"]["world"], lighting="dusk")}
        store = client.app.state.store
        first = api.post(f"/projects/{pid}/commands", command)
        assert first.status_code == 200, first.text
        row = store._one("SELECT status_code FROM idempotency WHERE key = ?", ("edit-once-0001",))
        assert row is not None and row["status_code"] == 200
        again = api.post(f"/projects/{pid}/commands", command)
        assert again.status_code == 200 and again.json()["replayed"] is True and again.json()["revision"] == 2


# ---- 1.15 a crashed job tells the browser a short reason, not a traceback -------------------------------------------
def test_a_crashed_job_sends_no_trace_to_the_browser(tmp_path):
    with TestClient(create_app(make_settings(tmp_path))) as client:
        api = Api(client)
        pid = api.post("/projects", {"template_id": "forest-survival"}).json()["id"]
        runner = client.app.state.runner

        def boom(*_args):
            raise RuntimeError("C:\\Users\\someone\\secret path")
        runner._execute = boom
        job = api.post(f"/projects/{pid}/jobs", {"expected_revision": 1}).json()
        for _ in range(200):
            got = api.get(f"/jobs/{job['id']}").json()
            if got["state"] == "failed":
                break
            threading.Event().wait(0.05)
        assert got["state"] == "failed" and got["error"]["code"] == "job.internal"
        assert "trace" not in got["error"]["details"] and "Users" not in str(got["error"])


# ---- 1.12 malformed values answer 400, never 500 -----------------------------------------------------------------
BAD_VALUES = [10 ** 30, -(10 ** 30), [], ["x"], {}, {"a": 1}, True, 1.5, "x" * 3]


def test_malformed_values_never_answer_500(tmp_path):
    with TestClient(create_app(make_settings(tmp_path))) as client:
        api = Api(client)
        pid = api.post("/projects", {"template_id": "forest-survival"}).json()["id"]
        world = api.get(f"/projects/{pid}/revisions/1").json()["spec"]["world"]
        routes = [
            ("post", "/presets/match", {"prompt": "a forest"}),
            ("post", "/director/interpret", {"prompt": "a forest", "choices": {"biome": "forest"}, "typing": False}),
            ("post", "/projects", {"template_id": "forest-survival", "name": "A", "idempotency_key": "fuzz-key-0001"}),
            ("post", "/projects", {"prompt": "a forest", "choices": {"biome": "forest"}, "idempotency_key": "fuzz-key-0002"}),
            ("patch", f"/projects/{pid}", {"name": "B", "expected_revision": 1}),
            ("post", f"/projects/{pid}/jobs", {"expected_revision": 1, "idempotency_key": "fuzz-key-0003"}),
            ("post", "/world/preview", {"world": world}),
            ("post", f"/projects/{pid}/world", {"expected_revision": 1, "world": world, "idempotency_key": "fuzz-key-0004"}),
            ("post", f"/projects/{pid}/director", {"text": "make it dusk"}),
            ("post", f"/projects/{pid}/releases", {"revision": 1, "confirm": True, "idempotency_key": "fuzz-key-0005"}),
            ("put", f"/projects/{pid}/quests", {"dismissed": True}),
            ("post", "/events", {"kind": "newgame.opened", "subject": "x", "data": {}}),
        ]
        failures = []
        for method, path, body in routes:
            for key in body:
                for bad in BAD_VALUES:
                    sent = dict(body, **{key: bad})
                    if "idempotency_key" in sent and key != "idempotency_key":
                        sent["idempotency_key"] = "fuzz-%s-%s" % (key, abs(hash(repr(bad))) % 10 ** 8)
                    r = getattr(api, method)(path, sent)
                    if r.status_code >= 500:
                        failures.append("%s %s %s=%r -> %d" % (method, path, key, bad, r.status_code))
        assert failures == [], failures


def test_a_list_or_object_where_a_choice_is_expected_is_a_400(tmp_path):
    with TestClient(create_app(make_settings(tmp_path))) as client:
        api = Api(client)
        for bad in (["forest"], {"x": 1}, 10 ** 30):
            r = api.post("/director/interpret", {"prompt": "a forest", "choices": {"biome": bad}})
            assert r.status_code == 400, (bad, r.status_code, r.text)
            r = api.post("/projects", {"prompt": "a forest", "choices": {"biome": bad}})
            assert r.status_code == 400, (bad, r.status_code, r.text)


# ---- 1.13 a damaged package folder is moved aside and rebuilt ----------------------------------------------------
def test_a_damaged_package_folder_is_quarantined_and_rebuilt(tmp_path):
    from quanta_engine import compiler
    spec = director.build_blueprint("p-dmg000000000", "Damaged", {"biome": "forest", "genre": "survival", "seed": 6})
    first = compiler.compile_spec(spec, tmp_path / "drafts")
    (first["path"] / "game.json").write_bytes(b"{}")                      # damaged after it was written
    again = compiler.compile_spec(spec, tmp_path / "drafts")
    assert again["path"] == first["path"] and again["manifest_hash"] == first["manifest_hash"]
    compiler.verify_package(again["path"])
    assert len(list((tmp_path / "drafts" / ".quarantine").iterdir())) == 1


# ---- 1.16 one runtime window at a time; an editor window acts for its own owner ------------------------------------
def test_an_editor_window_gets_the_launching_owners_token(tmp_path):
    from conftest import OTHER_TOKEN, TOKEN
    from quanta_api.bridge import RuntimeBridge
    settings = make_settings(tmp_path)
    store = Store(settings.db_path)
    bridge = RuntimeBridge(settings, store)
    assert bridge._env(True, "local-dev")["QUANTA_TOKEN"] == TOKEN
    assert bridge._env(True, "other-dev")["QUANTA_TOKEN"] == OTHER_TOKEN
    assert "QUANTA_TOKEN" not in bridge._env(False, "other-dev")
    store.close()


def test_two_launches_at_once_start_one_window(tmp_path, monkeypatch):
    import sys
    from quanta_api.bridge import BridgeError, RuntimeBridge
    settings = make_settings(tmp_path)
    store = Store(settings.db_path)
    bridge = RuntimeBridge(settings, store)
    monkeypatch.setattr(bridge, "available", lambda: True)
    # A stand-in for the runtime window: a Python process that waits until it is stopped (started and stopped here).
    monkeypatch.setattr(bridge, "launch_argv", lambda *_a: [sys.executable, "-c", "import time; time.sleep(30)"])
    real_create = store.create_launch

    def slow_create(*args):                         # widen the window between the check and the start
        threading.Event().wait(0.3)
        return real_create(*args)
    monkeypatch.setattr(store, "create_launch", slow_create)
    results = []

    def go():
        try:
            results.append(bridge.launch("local-dev", "play", None, [])["id"])
        except BridgeError as exc:
            results.append(exc.code)
    threads = [threading.Thread(target=go) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    try:
        assert sorted(r for r in results if r == "launch.already_running") == ["launch.already_running"]
        assert len([r for r in results if r != "launch.already_running"]) == 1
    finally:
        for launch_id in [r for r in results if r != "launch.already_running"]:
            bridge.stop(launch_id)
        bridge.shutdown()
        store.close()
