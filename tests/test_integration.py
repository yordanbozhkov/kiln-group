"""End-to-end: API + compiler + real Godot runtime. Create -> generate -> Kiln Check -> publish -> launch ->
edit -> undo -> regenerate (AC03, AC05, AC07, AC08, AC14, AC16, AC17).

The launch test opens a real runtime window for a few seconds. Set QUANTA_SKIP_WINDOWED=1 to skip it.
"""
import json
import os
import time

import pytest
from fastapi.testclient import TestClient

from conftest import ROOT, Api, make_settings, requires_godot
from quanta_api.app import create_app

pytestmark = requires_godot
EVIDENCE = ROOT / "artifacts" / "evidence"


def wait_job(api, job_id, timeout=400):
    deadline = time.time() + timeout
    job = None
    while time.time() < deadline:
        job = api.get(f"/jobs/{job_id}").json()
        if job["state"] in ("succeeded", "failed", "cancelled"):
            return job
        time.sleep(0.25)
    raise AssertionError("job did not finish: %s" % job)


def generate(api, project_id, revision):
    r = api.post(f"/projects/{project_id}/jobs", {"expected_revision": revision})
    assert r.status_code == 202, r.text
    job = wait_job(api, r.json()["id"])
    assert job["state"] == "succeeded", json.dumps(job, indent=1)[:3000]
    return job


def test_create_generate_edit_undo_regenerate(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, with_runtime=True))) as client:
        api = Api(client)
        assert api.get("/capabilities").json()["runtime_available"] is True
        created = api.post("/projects", {"prompt": "A forest survival game at dusk where I craft a camp", "name": "Dusk Camp"})
        assert created.status_code == 201, created.text
        project = created.json()
        pid = project["id"]

        # 1. Generate: every stage is real, including the runtime loading the package and a scripted playthrough.
        job = generate(api, pid, 1)
        stages = {s["name"]: s for s in job["stages"]}
        assert all(s["state"] == "succeeded" for s in stages.values()), stages
        assert "scripted player completed" in stages["runtime_validation"]["detail"]
        release1 = api.get(f"/releases/{job['release_id']}").json()
        assert release1["runtime_validated"] is True and release1["summary"]["game_check"]["ok"] is True
        assert len(release1["summary"]["game_check"]["objectives"]) == len(project["spec"]["objectives"])

        # 2. Publish locally; Discover lists the real release.
        api.post(f"/projects/{pid}/releases", {"confirm": True})
        assert [r["id"] for r in api.get("/releases").json()["releases"]] == [release1["id"]]

        # 3. Edit through the Kiln Director proposal + typed command path.
        proposal = api.post(f"/projects/{pid}/director", {"text": "make it overcast"}, idem=False).json()
        assert proposal["status"] == "proposal" and proposal["blocked"] == []
        edited = api.command(pid, proposal["commands"][0]["command"], proposal["commands"][0]["parameters"], 1)
        assert edited.status_code == 200 and edited.json()["spec"]["world"]["lighting"] == "overcast"
        moved = api.post(f"/projects/{pid}/director", {"text": "set walk speed to 6"}, idem=False).json()
        api.command(pid, moved["commands"][0]["command"], moved["commands"][0]["parameters"], 2)

        # 4. Undo the last edit; the earlier edit survives.
        undone = api.post(f"/projects/{pid}/undo", {"expected_revision": 3}).json()
        assert undone["revision"] == 4 and undone["spec"]["world"]["lighting"] == "overcast"
        assert next(m for m in undone["spec"]["modules"] if m["id"] == "movement")["config"]["walk_speed"] != 6

        # 5. Regenerate the revised game: a new immutable release, validated by the runtime again.
        job2 = generate(api, pid, 4)
        release2 = api.get(f"/releases/{job2['release_id']}").json()
        assert release2["id"] != release1["id"] and release2["revision"] == 4 and release2["runtime_validated"] is True
        assert release2["summary"]["lighting"] == "overcast" and release1["summary"]["lighting"] == "dusk"
        assert api.get(f"/releases/{release1['id']}").json()["installed"] is True      # the first release is untouched
        packages = [p for p in (client.app.state.settings.data_dir / "releases").iterdir() if p.name != ".staging"]
        assert len(packages) == 2

        EVIDENCE.mkdir(parents=True, exist_ok=True)
        (EVIDENCE / "integration-journey.json").write_text(json.dumps({
            "project": pid, "first_job": job, "second_job": job2,
            "releases": [release1, release2]}, indent=2), encoding="utf-8")


def test_three_templates_share_one_runtime(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, with_runtime=True))) as client:
        api = Api(client)
        results = {}
        for template in ("forest-survival", "island-exploration", "industrial-scavenging"):
            project = api.post("/projects", {"template_id": template}).json()
            job = generate(api, project["id"], 1)
            release = api.get(f"/releases/{job['release_id']}").json()
            results[template] = release["summary"]
            assert release["runtime_validated"] and release["summary"]["game_check"]["ok"]
        assert len({r["biome"] for r in results.values()}) == 3 and len({r["world_sha256"] for r in results.values()}) == 3
        assert len({json.dumps(r["objectives"]) for r in results.values()}) == 3


def test_draft_compile_and_tamper_detection_before_launch(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, with_runtime=True, game_check_enabled=False))) as client:
        api = Api(client)
        project = api.post("/projects", {"template_id": "forest-survival"}).json()
        draft = api.post(f"/projects/{project['id']}/draft", idem=False).json()
        assert draft["revision"] == 1 and len(draft["package_ref"]) == 64
        assert (client.app.state.settings.data_dir / "drafts" / draft["package_ref"] / "manifest.json").is_file()
        job = generate(api, project["id"], 1)
        package = next(p for p in (client.app.state.settings.data_dir / "releases").iterdir() if p.name != ".staging")
        with open(package / "world" / "terrain.bin", "r+b") as fh:
            fh.write(b"\x01\x02\x03\x04")
        r = api.post(f"/releases/{job['release_id']}/launch")
        assert r.status_code == 409 and r.json()["code"] == "package.hash"      # refused before any process starts
        assert client.app.state.bridge.active_launch() is None


@pytest.mark.skipif(os.environ.get("QUANTA_SKIP_WINDOWED") == "1", reason="windowed launch disabled by QUANTA_SKIP_WINDOWED")
def test_launch_bridge_starts_and_stops_the_real_player(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, with_runtime=True, game_check_enabled=False))) as client:
        api = Api(client)
        project = api.post("/projects", {"template_id": "island-exploration"}).json()
        job = generate(api, project["id"], 1)
        rid = job["release_id"]
        started = api.post(f"/releases/{rid}/launch")
        assert started.status_code == 202, started.text
        launch_id = started.json()["id"]
        try:
            again = api.post(f"/releases/{rid}/launch")
            assert again.status_code == 409 and again.json()["code"] == "launch.already_running"
            deadline, launch = time.time() + 90, None
            while time.time() < deadline:
                launch = api.get(f"/launches/{launch_id}").json()
                if launch["state"] != "starting":
                    break
                time.sleep(0.5)
            assert launch["state"] == "running", launch
            assert any('"state":"ready"' in line.replace(" ", "") for line in launch["output"])
            # A real start records an actual last-played time (nothing is invented before that).
            entry = next(e for e in api.get("/library").json()["entries"] if e["id"] == rid)
            assert entry["last_played"] is not None
        finally:
            assert api.post(f"/launches/{launch_id}/stop", idem=False).json()["stopping"] is True
        deadline = time.time() + 30
        while time.time() < deadline and api.get(f"/launches/{launch_id}").json()["state"] == "running":
            time.sleep(0.3)
        final = api.get(f"/launches/{launch_id}").json()
        assert final["state"] == "exited" and final["message"] == "Stopped from Kiln", final
        assert client.app.state.bridge.active_launch() is None
