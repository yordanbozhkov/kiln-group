"""Native editor (apps/game-runtime/studio) against a real HTTP API (AC12, AC13, E12).

The editor is started exactly as the launch bridge starts it (same arguments, token in the environment) plus
--selftest, which drives the editor's own UI code paths: pick, move, inspector edit, save, undo, redo, refused
edit, conflict, place, delete, validate, Kiln Director and play-in-editor. The assertions here then check the
server-side revision history independently of what the editor reported.

The windowed run also writes real screenshots. Set QUANTA_SKIP_WINDOWED=1 to run headless without them.
"""
import json
import os
import socket
import subprocess
import threading
import time

import httpx
import pytest
import uvicorn

from conftest import ROOT, TOKEN, godot_paths, make_settings, requires_godot
from quanta_api.app import create_app

pytestmark = requires_godot
EVIDENCE = ROOT / "artifacts" / "evidence"
SHOTS = EVIDENCE / "screenshots" / "native"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def live_api(tmp_path):
    """The real API on a loopback port, served by uvicorn in a thread for the duration of one test."""
    port = free_port()
    settings = make_settings(tmp_path, with_runtime=True, port=port)
    server = uvicorn.Server(uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning", access_log=False))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = "http://127.0.0.1:%d" % port
    client = httpx.Client(base_url=base, headers={"Authorization": "Bearer " + TOKEN}, timeout=60)
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            if client.get("/health").status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    else:
        raise AssertionError("API did not start")
    try:
        yield client, base, settings
    finally:
        client.close()
        server.should_exit = True
        thread.join(timeout=30)


def run_editor(base, settings, project_id, package, result, headless, extra=(), token=TOKEN):
    exe, console = godot_paths()
    argv = [str(console if headless else exe), *(["--headless"] if headless else []), "--path", str(settings.runtime_project), "--",
            "--mode=edit", "--package=" + package.as_posix(), "--project=" + project_id, "--api=" + base,
            "--drafts=" + (settings.data_dir / "drafts").as_posix(), "--selftest=1", "--result=" + result.as_posix(), *extra]
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("QUANTA_")}
    env["QUANTA_TOKEN"] = token
    return subprocess.run(argv, shell=False, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=240)


def test_native_editor_select_transform_save_undo_and_play(live_api, tmp_path):
    client, base, settings = live_api
    project = client.post("/projects", json={"template_id": "forest-survival", "name": "Editor test"},
                          headers={"Idempotency-Key": "studio-test-create"}).json()
    pid = project["id"]
    ref = client.post(f"/projects/{pid}/draft", json={}).json()["package_ref"]
    package = settings.data_dir / "drafts" / ref
    assert (package / "manifest.json").is_file()

    headless = os.environ.get("QUANTA_SKIP_WINDOWED") == "1"
    SHOTS.mkdir(parents=True, exist_ok=True)
    result_path = tmp_path / "studio-result.json"
    proc = run_editor(base, settings, pid, package, result_path, headless, extra=["--shots-dir=" + SHOTS.as_posix()])
    assert result_path.is_file(), "editor wrote no result\n" + proc.stdout[-3000:] + proc.stderr[-3000:]
    result = json.loads(result_path.read_text(encoding="utf-8"))
    (EVIDENCE / "native-editor-selftest.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    failed = [c for c in result["checks"] if not c["ok"]]
    assert result["ok"] and not failed and proc.returncode == 0, json.dumps(failed or result, indent=1) + proc.stdout[-2000:]
    assert len(result["checks"]) >= 20
    assert TOKEN not in proc.stdout and TOKEN not in proc.stderr          # the token is never printed

    # Independent check of what the editor actually did, from the server's own history.
    revisions = client.get(f"/projects/{pid}/revisions").json()["revisions"]
    kinds = [r["kind"] for r in reversed(revisions)]
    assert result["end_revision"] == revisions[0]["revision"] == len(revisions)
    assert kinds[0] == "create" or kinds[0] == "template" or revisions[-1]["revision"] == 1
    assert "undo" in kinds and "redo" in kinds and kinds.count("edit") >= 5   # move, inspector, place, delete, director
    summaries = " | ".join(r["summary"] for r in revisions)
    assert "Moved" in summaries or "transform" in summaries.lower()
    final = client.get(f"/projects/{pid}").json()
    walk = next(m for m in final["spec"]["modules"] if m["id"] == "movement")["config"]["walk_speed"]
    assert walk == 6                                                         # the approved Kiln Director change
    target = next(e for e in final["spec"]["entities"] if e["scale"][0] == 1.5)   # the redo'd inspector edit survived
    assert target["rotation_deg"][1] == 90
    assert all(isinstance(v, int) for v in [final["spec"]["world"]["seed"], final["spec"]["revision"]])   # integer fields stayed integers
    assert client.post(f"/projects/{pid}/validate", json={}).json()["releasable"] is True
    if not headless:
        shots = sorted(p.name for p in SHOTS.glob("native-editor-*.png"))
        assert len(shots) >= 5 and all((SHOTS / s).stat().st_size > 20_000 for s in shots), shots


def test_native_editor_refuses_to_run_without_the_local_api_contract(live_api, tmp_path):
    client, base, settings = live_api
    project = client.post("/projects", json={"template_id": "forest-survival"}, headers={"Idempotency-Key": "studio-test-create-2"}).json()
    ref = client.post(f"/projects/{project['id']}/draft", json={}).json()["package_ref"]
    package = settings.data_dir / "drafts" / ref
    # A non-loopback API address is refused before any request is made.
    out = tmp_path / "remote.json"
    proc = run_editor("http://example.invalid:80", settings, project["id"], package, out, headless=True)
    assert proc.returncode == 4 and json.loads(out.read_text(encoding="utf-8"))["ok"] is False
    # A wrong token cannot read or change the project.
    out = tmp_path / "token.json"
    proc = run_editor(base, settings, project["id"], package, out, headless=True, token="x" * 40)
    report = json.loads(out.read_text(encoding="utf-8"))
    assert proc.returncode == 4 and report["ok"] is False and report["revision"] == 0
    assert client.get(f"/projects/{project['id']}").json()["current_revision"] == 1
    # A tampered draft package is rejected by the same verifier the player uses.
    game = package / "game.json"
    game.write_bytes(game.read_bytes().replace(b'"max_players":1', b'"max_players":2'))
    out = tmp_path / "tamper.json"
    proc = run_editor(base, settings, project["id"], package, out, headless=True)
    report = json.loads(out.read_text(encoding="utf-8"))
    assert proc.returncode == 4 and report["ok"] is False and "hash" in (report.get("error", "") + proc.stdout).lower()


def run_new_game(base, settings, result, headless, extra=(), token=TOKEN):
    """New game in Kiln Studio, started as the launch bridge starts it (POST /studio/new-game) plus --selftest."""
    exe, console = godot_paths()
    argv = [str(console if headless else exe), *(["--headless"] if headless else []), "--path", str(settings.runtime_project), "--",
            "--mode=newgame", "--api=" + base, "--drafts=" + (settings.data_dir / "drafts").as_posix(),
            "--selftest=1", "--result=" + result.as_posix(), *extra]
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("QUANTA_")}
    env["QUANTA_TOKEN"] = token
    return subprocess.run(argv, shell=False, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=420)


def test_native_new_game_uses_the_same_registry_and_builds_a_game(live_api, tmp_path):
    """Spec 02: the native studio mirrors New game with the same registry and presets. The self-test picks cards,
    is blocked by a Coming choice, keeps it as a wish, fires a real build and opens the result in the editor."""
    client, base, settings = live_api
    headless = os.environ.get("QUANTA_SKIP_WINDOWED") == "1"
    SHOTS.mkdir(parents=True, exist_ok=True)
    result_path = tmp_path / "newgame-result.json"
    proc = run_new_game(base, settings, result_path, headless, extra=["--shots-dir=" + SHOTS.as_posix(), "--selftest-title=Studio new game"])
    assert result_path.is_file(), "New game wrote no result\n" + proc.stdout[-3000:] + proc.stderr[-3000:]
    result = json.loads(result_path.read_text(encoding="utf-8"))
    (EVIDENCE / "native-new-game-selftest.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    failed = [c for c in result["checks"] if not c["ok"]]
    assert result["ok"] and not failed and proc.returncode == 0, json.dumps(failed or result, indent=1) + proc.stdout[-2000:]
    assert len(result["checks"]) >= 18
    assert TOKEN not in proc.stdout and TOKEN not in proc.stderr          # the token is never printed
    assert "SCRIPT ERROR" not in proc.stdout + proc.stderr

    # The same registry the web app reads, and what the server itself recorded about the game that was fired.
    registry = client.get("/capabilities/registry", params={"engine": "godot"}).json()
    assert result["registry_version"] == registry["registry_version"]
    project = client.get("/projects/" + result["project"]).json()
    assert project["name"] == "Studio new game" and project["origin"]["kind"] == "preset"
    new_game = project["new_game"]
    assert new_game["preset"]["preset_id"] == "custom" and new_game["preset"]["camera"] == "first_person"
    assert new_game["preset"]["mood"]["time_of_day"] == "day" and project["spec"]["world"]["lighting"] == "day"
    assert [(w["dimension"], w["value"]) for w in new_game["wishes"]] == [("camera", "third_person")]   # wished for, never built
    job = client.get("/jobs/" + result["job"]).json()
    assert job["state"] == "succeeded" and any(s["name"] == "runtime_validation" and s["state"] == "succeeded" for s in job["stages"])
    release = project["current_build"]
    assert release and release["runtime_validated"] is True
    summary = client.get("/events/summary").json()
    assert summary["counts"].get("world.fired") == 1 and summary["counts"].get("newgame.opened", 0) >= 1
    assert {"subject": "camera.third_person", "count": 1} in summary["wishes"]
    if not headless:
        shots = sorted(p.name for p in SHOTS.glob("newgame-*.png"))
        assert len(shots) >= 6 and all((SHOTS / s).stat().st_size > 20_000 for s in shots), shots


def test_native_new_game_refuses_a_remote_api_and_reports_a_service_it_cannot_reach(live_api, tmp_path):
    client, base, settings = live_api
    out = tmp_path / "remote.json"
    proc = run_new_game("http://example.invalid:80", settings, out, headless=True)
    assert proc.returncode == 4 and json.loads(out.read_text(encoding="utf-8"))["ok"] is False
    # A wrong token loads nothing: the screen shows the failure state and creates nothing.
    out = tmp_path / "token.json"
    proc = run_new_game(base, settings, out, headless=True, token="x" * 40)
    report = json.loads(out.read_text(encoding="utf-8"))
    assert proc.returncode == 4 and report["ok"] is False
    assert client.get("/projects").json()["projects"] == [] or all(p["origin"]["kind"] != "preset" for p in client.get("/projects").json()["projects"])


def test_new_game_in_kiln_studio_is_opened_through_the_launch_bridge(live_api):
    """POST /studio/new-game starts the runtime in newgame mode with the API address and the token in the environment."""
    client, _base, settings = live_api
    seen = {}

    class FakeProc:
        stdout = iter(())
        def poll(self):
            return 0
        def wait(self):
            return 0
        def terminate(self):
            pass

    import quanta_api.bridge as bridge_module
    real = bridge_module.subprocess.Popen

    def fake_popen(argv, **kwargs):
        seen["argv"], seen["env"], seen["shell"] = argv, kwargs.get("env", {}), kwargs.get("shell")
        return FakeProc()
    bridge_module.subprocess.Popen = fake_popen
    try:
        res = client.post("/studio/new-game", json={}, headers={"Idempotency-Key": "studio-newgame-1"})
    finally:
        bridge_module.subprocess.Popen = real
    assert res.status_code == 202 and res.json()["kind"] == "newgame"
    assert "--mode=newgame" in seen["argv"] and ("--api=http://127.0.0.1:%d" % settings.port) in seen["argv"]
    assert not any(a.startswith("--package=") for a in seen["argv"]) and seen["shell"] is False
    assert seen["env"].get("QUANTA_TOKEN") == TOKEN and TOKEN not in " ".join(seen["argv"])   # token in the environment, never in arguments
