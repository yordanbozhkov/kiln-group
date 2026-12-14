"""API tests against the real FastAPI app and a real SQLite database (AC03, AC04, AC08, AC12, AC16, AC18).

These run without the Godot runtime: the runtime_validation stage reports itself as skipped. The runtime path is
exercised in test_integration.py.
"""
import json
import time

import pytest
from fastapi.testclient import TestClient

from conftest import ORIGIN, OTHER_TOKEN, TOKEN, Api, make_settings
from quanta_api.app import create_app


def new_project(api, template="forest-survival", name=None):
    body = {"template_id": template}
    if name:
        body["name"] = name
    r = api.post("/projects", body)
    assert r.status_code == 201, r.text
    return r.json()


def wait_job(api, job_id, timeout=120):
    deadline = time.time() + timeout
    job = None
    while time.time() < deadline:
        job = api.get(f"/jobs/{job_id}").json()
        if job["state"] in ("succeeded", "failed", "cancelled"):
            return job
        time.sleep(0.1)
    raise AssertionError("job did not finish: %s" % job)


def build(api, project):
    r = api.post(f"/projects/{project['id']}/jobs", {"expected_revision": project["current_revision"]})
    assert r.status_code == 202, r.text
    job = wait_job(api, r.json()["id"])
    assert job["state"] == "succeeded", job
    return job


# ---- gatekeeping -------------------------------------------------------------------------------------------

def test_health_is_public_and_minimal(api):
    r = api.client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.headers["cache-control"] == "no-store" and "x-request-id" in r.headers


@pytest.mark.parametrize("path", ["/projects", "/capabilities", "/diagnostics", "/releases", "/library", "/settings", "/jobs", "/assets", "/templates"])
def test_every_other_route_requires_the_token(api, path):
    assert api.client.get(path).status_code == 401
    assert api.client.get(path, headers={"Authorization": "Bearer " + "x" * 40}).status_code == 401
    assert api.client.get(path, headers={"Authorization": TOKEN}).status_code == 401
    assert api.get(path).status_code == 200


def test_mutations_require_the_token(api):
    assert api.client.post("/projects", json={"template_id": "forest-survival"}).status_code == 401
    assert api.get("/projects").json()["projects"] == []


def test_cross_origin_requests_are_rejected(api):
    r = api.client.get("/projects", headers=api.headers(Origin="https://evil.example"))
    assert r.status_code == 403 and r.json()["code"] == "forbidden.origin"
    assert "access-control-allow-origin" not in r.headers
    r = api.client.post("/projects", json={"template_id": "forest-survival"}, headers=api.headers(True, Origin="http://localhost:9999"))
    assert r.status_code == 403
    assert api.get("/projects").json()["projects"] == []


def test_no_cors_is_granted_even_to_the_web_origin(api):
    # The browser never calls this API (it has no token): only the web relay and the native studio do. So the
    # web origin is accepted, but no CORS grant is sent and a preflight is not answered.
    r = api.client.get("/projects", headers=api.headers(Origin=ORIGIN))
    assert r.status_code == 200 and "access-control-allow-origin" not in r.headers
    pre = api.client.options("/projects", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"})
    assert pre.status_code == 405 and "access-control-allow-origin" not in pre.headers


def test_unexpected_host_header_is_rejected(api):
    r = api.client.get("/projects", headers=api.headers(Host="quanta.evil.example"))
    assert r.status_code == 403 and r.json()["code"] == "forbidden.host"   # DNS-rebinding defence


def test_malformed_and_oversized_bodies(api):
    h = api.headers(True, **{"Content-Type": "application/json"})
    for raw in (b"{not json", b'{"template_id": "forest-survival", "template_id": "x"}', b'[1,2]', b'{"a": NaN}'):
        r = api.client.post("/projects", content=raw, headers=h)
        assert r.status_code == 400 and r.json()["code"] == "request.malformed", raw
    big = b'{"prompt": "' + b"a" * (1024 * 1024 + 10) + b'"}'
    assert api.client.post("/projects", content=big, headers=h).status_code == 413
    r = api.post("/projects", {"template_id": "forest-survival", "admin": True})
    assert r.status_code == 400 and r.json()["code"] == "request.unknown_field"
    assert api.get("/projects").json()["projects"] == []


def test_unknown_route_and_errors_are_structured(api):
    r = api.get("/nope")
    assert r.status_code == 404 and set(r.json()) >= {"code", "message"}
    r = api.get("/projects/p-000000000000")
    assert r.status_code == 404 and r.json()["code"] == "not_found"


# ---- projects ------------------------------------------------------------------------------------------------

def test_project_crud_and_persistence_across_restart(tmp_path):
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        api = Api(client)
        project = new_project(api, name="  Pine   Hollow ")
        assert project["name"] == "Pine Hollow" and project["current_revision"] == 1
        assert project["spec"]["id"] == project["id"] and project["spec"]["title"] == "Pine Hollow"
        assert api.patch(f"/projects/{project['id']}", {"name": "Pine Ridge"}).json()["name"] == "Pine Ridge"
        dup = api.post(f"/projects/{project['id']}/duplicate", {}).json()
        assert dup["id"] != project["id"] and dup["name"] == "Pine Ridge copy" and dup["spec"]["id"] == dup["id"]
        assert dup["spec"]["entities"] == project["spec"]["entities"]
        spec_before = api.get(f"/projects/{project['id']}").json()["spec"]
    with TestClient(create_app(make_settings(tmp_path))) as client:          # "restart": new app, same data dir
        api = Api(client)
        listed = api.get("/projects").json()["projects"]
        assert {p["name"] for p in listed} == {"Pine Ridge", "Pine Ridge copy"}
        assert api.get(f"/projects/{project['id']}").json()["spec"] == spec_before
        assert api.delete(f"/projects/{dup['id']}").status_code == 200
        assert api.get(f"/projects/{dup['id']}").status_code == 404
        assert len(api.get("/projects").json()["projects"]) == 1


def test_create_from_prompt_reports_interpretation(api):
    r = api.post("/projects", {"prompt": "A foggy island exploration game with multiplayer"})
    assert r.status_code == 201
    body = r.json()
    assert body["spec"]["world"]["biome"] == "island" and body["spec"]["world"]["lighting"] == "overcast"
    assert body["interpretation"]["provider"]["ai"] is False
    assert any("Multiplayer" in u["message"] for u in body["interpretation"]["unsupported"])
    assert body["origin"]["kind"] == "prompt"


def test_unfamiliar_prompt_is_not_silently_templated(api):
    r = api.post("/projects", {"prompt": "a kart racer on the moon"})
    assert r.status_code == 422 and r.json()["code"] == "director.choice_required"
    assert r.json()["details"]["choices"][0]["field"] == "template"
    assert api.get("/projects").json()["projects"] == []
    r = api.post("/projects", {"prompt": "a kart racer on the moon", "choices": {"template": "island-exploration"}})
    assert r.status_code == 201 and r.json()["spec"]["world"]["biome"] == "island"


def test_create_is_idempotent(api):
    h = api.headers(True)
    a = api.post("/projects", {"template_id": "forest-survival"}, headers=h)
    b = api.post("/projects", {"template_id": "forest-survival"}, headers=h)
    assert a.status_code == b.status_code == 201 and a.json()["id"] == b.json()["id"]
    assert len(api.get("/projects").json()["projects"]) == 1
    c = api.post("/projects", {"template_id": "island-exploration"}, headers=h)
    assert c.status_code == 409 and c.json()["code"] == "idempotency.mismatch"
    r = api.post("/projects", {"template_id": "forest-survival"}, idem=False)
    assert r.status_code == 400 and r.json()["code"] == "idempotency.required"


def test_owner_isolation(api):
    project = new_project(api)
    other = Api(api.client, OTHER_TOKEN)
    assert other.get("/projects").json()["projects"] == []
    assert other.get(f"/projects/{project['id']}").status_code == 404
    assert other.patch(f"/projects/{project['id']}", {"name": "stolen"}).status_code == 404
    assert other.delete(f"/projects/{project['id']}").status_code == 404
    assert other.post(f"/projects/{project['id']}/jobs", {"expected_revision": 1}).status_code == 404
    assert other.post(f"/projects/{project['id']}/duplicate", {}).status_code == 404
    r = other.command(project["id"], "game.describe", {"title": "stolen"}, 1)
    assert r.status_code == 404
    assert api.get(f"/projects/{project['id']}").json()["spec"]["title"] == project["spec"]["title"]


# ---- commands, revisions, undo ---------------------------------------------------------------------------------

def transform(entity, dx=2.0):
    return {"entity_id": entity["id"], "position": [entity["position"][0] + dx, entity["position"][1], entity["position"][2]],
            "rotation_deg": entity["rotation_deg"], "scale": entity["scale"]}


def test_command_creates_new_revision(api):
    project = new_project(api)
    pid = project["id"]
    r = api.post(f"/projects/{pid}/director", {"text": "add a crate at 9, 9"}, idem=False).json()
    assert r["status"] == "proposal" and r["blocked"] == []
    assert api.get(f"/projects/{pid}").json()["current_revision"] == 1      # proposals never apply themselves
    applied = api.command(pid, r["commands"][0]["command"], r["commands"][0]["parameters"], 1)
    assert applied.status_code == 200 and applied.json()["revision"] == 2
    entity = next(e for e in applied.json()["spec"]["entities"] if e["kind"] == "prop")
    moved = api.command(pid, "entity.transform", transform(entity), 2)
    assert moved.status_code == 200 and moved.json()["revision"] == 3, moved.text
    spec = api.get(f"/projects/{pid}").json()["spec"]
    assert next(e for e in spec["entities"] if e["id"] == entity["id"])["position"][0] == entity["position"][0] + 2
    revisions = api.get(f"/projects/{pid}/revisions").json()["revisions"]
    assert sorted(r["revision"] for r in revisions) == [1, 2, 3]
    assert api.get(f"/projects/{pid}/revisions/1").json()["spec"] == project["spec"]     # old revisions are immutable


def test_stale_revision_conflict_changes_nothing(api):
    project = new_project(api)
    pid = project["id"]
    assert api.command(pid, "game.describe", {"title": "First"}, 1).status_code == 200
    r = api.command(pid, "game.describe", {"title": "Second"}, 1)
    assert r.status_code == 409 and r.json()["code"] == "revision.conflict"
    assert r.json()["details"] == {"expected_revision": 1, "current_revision": 2}
    current = api.get(f"/projects/{pid}").json()
    assert current["current_revision"] == 2 and current["spec"]["title"] == "First"


def test_duplicate_command_is_idempotent(api):
    project = new_project(api)
    pid = project["id"]
    a = api.command(pid, "game.describe", {"title": "Once"}, 1, key="same-key-0001")
    b = api.command(pid, "game.describe", {"title": "Once"}, 1, key="same-key-0001")
    assert a.status_code == b.status_code == 200 and b.json()["revision"] == 2 and b.json()["replayed"] is True
    assert api.get(f"/projects/{pid}").json()["current_revision"] == 2
    c = api.command(pid, "game.describe", {"title": "Different"}, 1, key="same-key-0001")
    assert c.status_code == 409 and c.json()["code"] == "idempotency.mismatch"


@pytest.mark.parametrize("name,parameters,status,code", [
    ("entity.transform", {"entity_id": "ghost", "position": [0, 0, 0], "rotation_deg": [0, 0, 0], "scale": [1, 1, 1]}, 422, "entity.unknown"),
    ("entity.transform", {"entity_id": "ghost", "position": [0, 0, 0]}, 400, "command.schema"),
    ("os.execute", {"cmd": "calc"}, 400, "command.schema"),
    ("module.enable", {"id": "survival", "version": "1.0.0", "config": {"hunger_enabled": True, "thirst_enabled": True}}, 422, "validation.failed"),
    ("module.disable", {"id": "inventory"}, 422, "validation.failed"),
    ("revision.restore", {"revision": 99}, 404, "not_found"),
])
def test_invalid_commands_leave_project_unchanged(api, name, parameters, status, code):
    project = new_project(api)
    r = api.command(project["id"], name, parameters, 1)
    assert r.status_code == status and r.json()["code"] == code, r.text
    after = api.get(f"/projects/{project['id']}").json()
    assert after["current_revision"] == 1 and after["spec"] == project["spec"]


def test_out_of_bounds_transform_is_rejected(api):
    project = new_project(api)
    entity = project["spec"]["entities"][0]
    r = api.command(project["id"], "entity.transform", dict(transform(entity), position=[4000, 0, 0]), 1)
    assert r.status_code in (400, 422), r.text
    assert api.get(f"/projects/{project['id']}").json()["current_revision"] == 1


def test_command_for_other_project_is_refused(api):
    a, b = new_project(api), new_project(api, "island-exploration")
    r = api.client.post(f"/projects/{a['id']}/commands", headers=api.headers(), json={
        "command": "game.describe", "command_version": 1, "project_id": b["id"], "expected_revision": 1,
        "idempotency_key": "cross-project-1", "parameters": {"title": "x"}})
    assert r.status_code == 403 and r.json()["code"] == "forbidden.project"


def test_undo_redo_and_restore_are_new_revisions(api):
    project = new_project(api)
    pid = project["id"]
    assert project["history"] == {"can_undo": False, "can_redo": False, "undo_to": None, "redo_to": None}
    api.command(pid, "game.describe", {"title": "A"}, 1)
    api.command(pid, "game.describe", {"title": "B"}, 2)
    undo = api.post(f"/projects/{pid}/undo", {"expected_revision": 3}).json()
    assert undo["revision"] == 4 and undo["spec"]["title"] == "A" and undo["history"]["can_redo"]
    undo = api.post(f"/projects/{pid}/undo", {"expected_revision": 4}).json()
    assert undo["revision"] == 5 and undo["spec"]["title"] == project["spec"]["title"] and not undo["history"]["can_undo"]
    r = api.post(f"/projects/{pid}/undo", {"expected_revision": 5})
    assert r.status_code == 409 and r.json()["code"] == "history.nothing_to_undo"
    redo = api.post(f"/projects/{pid}/redo", {"expected_revision": 5}).json()
    assert redo["revision"] == 6 and redo["spec"]["title"] == "A"
    redo = api.post(f"/projects/{pid}/redo", {"expected_revision": 6}).json()
    assert redo["revision"] == 7 and redo["spec"]["title"] == "B" and not redo["history"]["can_redo"]
    # A new edit after an undo clears the redo stack.
    api.post(f"/projects/{pid}/undo", {"expected_revision": 7})
    edited = api.command(pid, "game.describe", {"title": "C"}, 8).json()
    assert edited["revision"] == 9 and not edited["history"]["can_redo"]
    restored = api.command(pid, "revision.restore", {"revision": 1}, 9).json()
    assert restored["revision"] == 10 and restored["spec"]["title"] == project["spec"]["title"] and restored["spec"]["revision"] == 10
    assert len(api.get(f"/projects/{pid}/revisions").json()["revisions"]) == 10


def test_blueprint_edit_and_validation(api):
    project = new_project(api)
    pid = project["id"]
    spec = json.loads(json.dumps(project["spec"]))
    spec["objectives"][0]["label"] = "Collect firewood"
    r = api.post(f"/projects/{pid}/blueprint", {"expected_revision": 1, "spec": spec})
    assert r.status_code == 200 and r.json()["spec"]["objectives"][0]["label"] == "Collect firewood"
    spec["objectives"][0]["quantity"] = 5000
    r = api.post(f"/projects/{pid}/blueprint", {"expected_revision": 2, "spec": spec})
    assert r.status_code == 422 and r.json()["code"] == "validation.failed"
    assert any(d["code"] == "supply.insufficient" for d in r.json()["details"]["diagnostics"])
    spec["script"] = "evil"
    r = api.post(f"/projects/{pid}/blueprint", {"expected_revision": 2, "spec": spec})
    assert r.status_code == 422 and r.json()["code"] == "validation.schema"
    report = api.post(f"/projects/{pid}/validate", idem=False).json()
    assert report["releasable"] is True and report["revision"] == 2 and len(report["world_sha256"]) == 64


def test_world_preview_is_real_generated_data(api):
    project = new_project(api, "island-exploration")
    preview = api.get(f"/projects/{project['id']}/world/preview").json()
    assert preview["revision"] == 1 and preview["entities"] and all(e["reachable"] for e in preview["entities"])
    again = api.post("/world/preview", {"world": project["spec"]["world"]}, idem=False).json()
    assert again["world_sha256"] == preview["world_sha256"]
    bad = api.post("/world/preview", {"world": dict(project["spec"]["world"], size_m=4096)}, idem=False)
    assert bad.status_code == 422


# ---- jobs, releases, library -------------------------------------------------------------------------------

def test_job_pipeline_produces_a_real_release(api):
    project = new_project(api)
    job = build(api, project)
    assert [s["name"] for s in job["stages"]] == ["blueprint_validation", "asset_resolution", "world_generation", "compile",
                                                  "runtime_validation", "delivery"]
    states = {s["name"]: s["state"] for s in job["stages"]}
    assert states["runtime_validation"] == "skipped" and states["compile"] == "succeeded"   # no Godot in this fixture
    assert all(s["started_at"] and s["ended_at"] for s in job["stages"])
    release = api.get(f"/releases/{job['release_id']}").json()
    assert release["revision"] == 1 and release["installed"] and release["listed"] is False and release["runtime_validated"] is False
    data_dir = api.client.app.state.settings.data_dir
    packages = [p for p in (data_dir / "releases").iterdir() if p.name != ".staging"]
    assert len(packages) == 1 and (packages[0] / "manifest.json").is_file()
    usage = api.get("/jobs").json()
    assert usage["total_cost"] == 0 and usage["billing"] == "disabled" and usage["jobs"][0]["provider"] == "local-deterministic"


def test_job_idempotency_and_stale_revision(api):
    project = new_project(api)
    h = api.headers(True)
    a = api.post(f"/projects/{project['id']}/jobs", {"expected_revision": 1}, headers=h)
    b = api.post(f"/projects/{project['id']}/jobs", {"expected_revision": 1}, headers=h)
    assert a.status_code == 202 and b.status_code == 200 and a.json()["id"] == b.json()["id"]
    wait_job(api, a.json()["id"])
    assert len(api.get(f"/jobs?project_id={project['id']}").json()["jobs"]) == 1
    r = api.post(f"/projects/{project['id']}/jobs", {"expected_revision": 7})
    assert r.status_code == 409 and r.json()["code"] == "revision.conflict"


def test_job_cancellation_never_marks_unfinished_stages_complete(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, job_stage_delay_s=0.4))) as client:
        api = Api(client)
        project = new_project(api)
        job = api.post(f"/projects/{project['id']}/jobs", {"expected_revision": 1}).json()
        time.sleep(0.5)
        assert api.post(f"/jobs/{job['id']}/cancel").status_code == 200
        done = wait_job(api, job["id"])
        assert done["state"] == "cancelled" and done["release_id"] is None
        assert len(done["stages"]) < 6 and all(s["state"] == "succeeded" for s in done["stages"])
        assert api.get(f"/projects/{project['id']}/builds").json()["builds"] == []
        # A cancelled job can be followed by a fresh one that succeeds.
        retry = api.post(f"/projects/{project['id']}/jobs", {"expected_revision": 1}).json()
        assert wait_job(api, retry["id"])["state"] == "succeeded"


def test_job_queue_limit(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, job_stage_delay_s=0.3))) as client:
        api = Api(client)
        projects = [new_project(api) for _ in range(5)]
        codes = [api.post(f"/projects/{p['id']}/jobs", {"expected_revision": 1}).status_code for p in projects]
        assert codes[:3] == [202, 202, 202] and 429 in codes[3:]
        # Asking again for a revision that is already being built returns that build; nothing new is queued.
        again = api.post(f"/projects/{projects[0]['id']}/jobs", {"expected_revision": 1})
        assert again.status_code == 200 and again.json()["reused"] == "running"
        for j in api.get("/jobs").json()["jobs"]:
            api.post(f"/jobs/{j['id']}/cancel")


def test_failed_job_reports_stage_and_reason(api):
    project = new_project(api)
    store = api.client.app.state.store
    # Corrupt the stored revision behind the API's back so the worker (not the request path) has to catch it.
    broken = json.loads(json.dumps(project["spec"]))
    broken["objectives"][0]["quantity"] = 4000
    with store.tx() as db:
        db.execute("UPDATE revisions SET canonical_spec = ? WHERE project_id = ?", (json.dumps(broken), project["id"]))
    job = wait_job(api, api.post(f"/projects/{project['id']}/jobs", {"expected_revision": 1}).json()["id"])
    assert job["state"] == "failed" and job["error"]["code"] == "validation.failed" and job["release_id"] is None
    assert job["stages"][-1]["name"] == "blueprint_validation" and job["stages"][-1]["state"] == "failed"
    assert api.get("/releases").json()["releases"] == []


def test_publish_discover_library_flow(api):
    project = new_project(api, "industrial-scavenging", name="Yard Nine")
    r = api.post(f"/projects/{project['id']}/releases", {"confirm": True})
    assert r.status_code == 409 and r.json()["code"] == "release.build_required"      # nothing generated yet
    job = build(api, project)
    assert api.get("/releases").json()["releases"] == []                                # builds are not listed until published
    assert api.post(f"/projects/{project['id']}/releases", {"confirm": False}).status_code == 400
    listed = api.post(f"/projects/{project['id']}/releases", {"confirm": True}).json()
    assert listed["id"] == job["release_id"] and listed["listed"] is True
    discover = api.get("/releases").json()
    assert discover["total"] == 1 and discover["releases"][0]["summary"]["title"] == "Yard Nine"
    assert api.get("/releases?q=yard").json()["releases"] and api.get("/releases?q=zzzz").json()["releases"] == []
    assert api.get("/releases?biome=island").json()["releases"] == [] and api.get("/releases?genre=scavenging").json()["releases"]
    assert "players" not in json.dumps(discover).lower() and "rating" not in json.dumps(discover).lower()   # no invented stats
    rid = listed["id"]
    assert api.put(f"/library/{rid}").status_code == 200
    entries = api.get("/library").json()["entries"]
    assert len(entries) == 1 and entries[0]["id"] == rid and entries[0]["installed"] and entries[0]["last_played"] is None
    assert api.delete(f"/library/{rid}").status_code == 200 and api.get("/library").json()["entries"] == []
    assert api.delete(f"/library/{rid}").status_code == 404
    # Unlisting removes it from Discover but keeps the immutable package.
    assert api.delete(f"/releases/{rid}").json()["package_retained"] is True
    assert api.get("/releases").json()["releases"] == [] and api.get(f"/releases/{rid}").json()["installed"] is True
    other = Api(api.client, OTHER_TOKEN)
    assert other.get(f"/releases/{rid}").status_code == 404 and other.put(f"/library/{rid}").status_code == 404


def test_new_revision_needs_its_own_build(api):
    project = new_project(api)
    first = build(api, project)
    edited = api.command(project["id"], "game.describe", {"title": "Second cut"}, 1).json()
    view = api.get(f"/projects/{project['id']}").json()
    assert view["current_build"] is None and view["builds"] == 1
    second = build(api, dict(project, current_revision=edited["revision"]))
    assert second["release_id"] != first["release_id"]
    builds = api.get(f"/projects/{project['id']}/builds").json()["builds"]
    assert {b["revision"] for b in builds} == {1, 2}
    assert api.get(f"/releases/{first['release_id']}").json()["summary"]["title"] != "Second cut"   # old release untouched


def test_remix_creates_independent_project(api):
    project = new_project(api)
    job = build(api, project)
    remix = api.post(f"/releases/{job['release_id']}/remix", {})
    assert remix.status_code == 201, remix.text
    body = remix.json()
    assert body["id"] != project["id"] and body["origin"]["kind"] == "remix" and body["spec"]["entities"] == project["spec"]["entities"]


def test_launch_without_runtime_is_an_honest_error(api):
    project = new_project(api)
    job = build(api, project)
    r = api.post(f"/releases/{job['release_id']}/launch")
    assert r.status_code == 503 and r.json()["code"] == "runtime.unavailable"
    assert api.post(f"/projects/{project['id']}/playtest").status_code == 503
    assert api.get("/capabilities").json()["runtime_available"] is False


def test_tampered_package_is_refused_before_launch(api):
    project = new_project(api)
    job = build(api, project)
    package = next(p for p in (api.client.app.state.settings.data_dir / "releases").iterdir() if p.name != ".staging")
    game = package / "game.json"
    game.write_bytes(game.read_bytes().replace(b'"max_players":1', b'"max_players":9'))
    r = api.post(f"/releases/{job['release_id']}/launch")
    assert r.status_code == 409 and r.json()["code"] == "package.hash", r.text


# ---- assets, capabilities, settings ----------------------------------------------------------------------------

def test_assets_have_provenance_and_import_is_disabled(api):
    body = api.get("/assets").json()
    assert body["total"] == len(body["assets"]) >= 15
    for a in body["assets"]:
        assert a["license"] and a["author"] and a["source"] and len(a["sha256"]) == 64 and a["allowed_uses"]
    assert 0 < len(api.get("/assets?q=tree").json()["assets"]) < body["total"]
    assert api.get("/assets?q=zzzz").json()["assets"] == []
    r = api.post("/assets/import", {"path": "C:/x.glb"})
    assert r.status_code == 501 and r.json()["code"] == "import.unavailable"


def test_capabilities_are_explicit_about_support(api):
    caps = api.get("/capabilities").json()
    support = {m["id"]: m["support"] for m in caps["modules"]}
    assert support["survival"] == "experimental" and support["construction"] == "planned" and support["npc"] == "experimental"
    assert sum(1 for s in support.values() if s == "supported") == 9
    assert caps["provider"]["ai"] is False and caps["asset_import"]["available"] is False and caps["limits"]["max_players"] == 1


def test_settings_roundtrip_and_validation(api):
    assert api.get("/settings").json()["settings"]["graphics_quality"] == "balanced"
    assert api.put("/settings", {"graphics_quality": "low", "reduced_motion": "on"}).json()["settings"]["graphics_quality"] == "low"
    assert api.put("/settings", {"graphics_quality": "ultra"}).status_code == 422
    assert api.put("/settings", {"api_token": "x"}).status_code == 400
    assert Api(api.client, OTHER_TOKEN).get("/settings").json()["settings"]["graphics_quality"] == "balanced"
    assert api.delete("/settings").json()["settings"]["graphics_quality"] == "balanced"


def test_diagnostics_reports_real_counts(api):
    project = new_project(api)
    build(api, project)
    d = api.get("/diagnostics").json()
    assert d["counts"]["projects"] == 1 and d["counts"]["releases"] == 1 and d["counts"]["listed_releases"] == 0
    assert d["storage"]["releases"]["files"] == 9 and d["telemetry"] == "none" and d["network"] == "loopback only"


def test_request_log_contains_no_token(tmp_path):
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        api = Api(client)
        new_project(api)
        api.client.get("/projects", headers={"Authorization": "Bearer wrong-" + "z" * 40})
    log = (settings.data_dir / "logs" / "api.log").read_text(encoding="utf-8")
    assert log.count("\n") >= 2 and TOKEN not in log and "wrong-" not in log and "Bearer" not in log


def test_token_configuration_is_required(monkeypatch, tmp_path):
    from quanta_api.config import Settings
    from_env = Settings.from_env
    monkeypatch.delenv("QUANTA_TOKEN", raising=False)
    monkeypatch.setenv("QUANTA_DATA_DIR", str(tmp_path / "d"))
    with pytest.raises(Exception):
        from_env()
    monkeypatch.setenv("QUANTA_TOKEN", "short")
    with pytest.raises(Exception):
        from_env()


def test_world_apply_relayouts_objects_when_terrain_changes(api):
    created = api.post("/projects", {"prompt": "a large island exploration game"})
    assert created.status_code == 201, created.text
    project = created.json()
    pid, world = project["id"], project["spec"]["world"]
    assert world["size_m"] == 512
    same = api.post(f"/projects/{pid}/world", {"expected_revision": 1, "world": dict(world, lighting="dusk")}).json()
    assert same["revision"] == 2 and same["relayout"] is False and same["spec"]["entities"] == project["spec"]["entities"]
    # Shrinking the world leaves the far objectives outside it: applying must re-place every object, not fail.
    shrunk = api.post(f"/projects/{pid}/world", {"expected_revision": 2, "world": dict(world, size_m=256)})
    assert shrunk.status_code == 200, shrunk.text
    body = shrunk.json()
    assert body["relayout"] is True and body["spec"]["world"]["size_m"] == 256 and "re-placed" in body["summary"]
    assert [e["id"] for e in body["spec"]["entities"]] == [e["id"] for e in project["spec"]["entities"]]
    assert body["spec"]["entities"] != project["spec"]["entities"] and body["spec"]["objectives"] == project["spec"]["objectives"]
    assert all(abs(e["position"][0]) < 128 and abs(e["position"][2]) < 128 for e in body["spec"]["entities"])
    preview = api.get(f"/projects/{pid}/world/preview").json()
    assert all(e["reachable"] for e in preview["entities"])
    assert api.post(f"/projects/{pid}/validate", idem=False).json()["releasable"] is True
    bad = api.post(f"/projects/{pid}/world", {"expected_revision": 3, "world": dict(world, size_m=1024)})
    assert bad.status_code == 422 and api.get(f"/projects/{pid}").json()["current_revision"] == 3
    undone = api.post(f"/projects/{pid}/undo", {"expected_revision": 3}).json()
    assert undone["spec"]["world"]["size_m"] == 512 and undone["spec"]["entities"] == project["spec"]["entities"]


def test_publishing_a_newer_revision_replaces_the_listed_one(api):
    project = new_project(api, "forest-survival", name="Versions")
    first = build(api, project)
    api.post(f"/projects/{project['id']}/releases", {"confirm": True})
    edited = api.command(project["id"], "game.describe", {"title": "Versions two"}, 1)
    assert edited.status_code == 200
    second = build(api, api.get(f"/projects/{project['id']}").json())
    assert second["release_id"] != first["release_id"]
    published = api.post(f"/projects/{project['id']}/releases", {"confirm": True}).json()
    assert published["id"] == second["release_id"] and published["replaced"] == [first["release_id"]]
    assert [r["id"] for r in api.get("/releases").json()["releases"]] == [second["release_id"]]
    builds = api.get(f"/projects/{project['id']}/builds").json()["builds"]
    assert len(builds) == 2                                         # the older build still exists and is still installed
    assert api.get(f"/releases/{first['release_id']}").json()["installed"] is True
