"""Behaviour added or corrected after the review panel of 13 December 2026 (reports in git history, tag pre-cleanup-2026-12-14).

Each test names the finding it answers. They run without the Godot runtime unless marked.
"""
import json
import os
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import ROOT, Api, make_settings
from quanta_api.app import clean_text, create_app
from quanta_engine import presets, runtime_accepts
from test_api import new_project, wait_job


def fire(api, project_id, revision, **extra):
    r = api.post(f"/projects/{project_id}/jobs", dict({"expected_revision": revision}, **extra))
    assert r.status_code in (200, 202), r.text
    return r


def build(api, project_id, revision):
    job = wait_job(api, fire(api, project_id, revision).json()["id"])
    assert job["state"] == "succeeded", job
    return job


# ---- idempotency ---------------------------------------------------------------------------------------------
def test_the_same_key_never_makes_two_projects_even_when_sent_at_once(api):
    headers = dict(api.headers(), **{"Idempotency-Key": "same-key-for-everyone"})
    body = {"preset": presets.gallery_preset("forest-camp-survival")}
    answers: list = []

    def send():
        answers.append(api.client.post("/projects", json=body, headers=headers))
    threads = [threading.Thread(target=send) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert [a.status_code for a in answers] == [201] * 8
    assert len({a.json()["id"] for a in answers}) == 1
    assert len(api.get("/projects").json()["projects"]) == 1


def test_a_failed_request_gives_its_key_back(api):
    headers = dict(api.headers(), **{"Idempotency-Key": "key-used-twice-0001"})
    bad = api.client.post("/projects", json={"template_id": "no-such-template"}, headers=headers)
    assert bad.status_code == 404
    # The same key with a different body is a new request, because the first one did nothing.
    assert api.client.post("/projects", json={"template_id": "forest-survival"}, headers=headers).status_code == 201


def test_publish_honours_its_key_and_lists_one_version(api):
    project = new_project(api)
    build(api, project["id"], 1)
    headers = dict(api.headers(), **{"Idempotency-Key": "publish-key-000001"})
    first = api.client.post(f"/projects/{project['id']}/releases", json={"confirm": True}, headers=headers)
    again = api.client.post(f"/projects/{project['id']}/releases", json={"confirm": True}, headers=headers)
    assert first.status_code == 200 and again.status_code == 200 and first.json()["id"] == again.json()["id"]
    assert api.get("/profile").json()["counts"]["releases_shipped"] == 1
    assert len([r for r in api.get("/releases").json()["releases"] if r["project_id"] == project["id"]]) == 1


def test_finished_requests_are_forgotten_after_a_day_and_unfinished_ones_at_start(api):
    store = api.client.app.state.store
    new_project(api)
    assert store.idempotent_claim("local-dev", "scope", "pending-key-0001", "h")[0] == "claimed"
    with store.tx() as db:
        db.execute("UPDATE idempotency SET created_at = '2000-01-01T00:00:00.000Z' WHERE scope = 'project.create'")
    assert store.idempotent_sweep(unfinished=True) == 2
    assert store.idempotent_claim("local-dev", "scope", "pending-key-0001", "h")[0] == "claimed"


# ---- one title -----------------------------------------------------------------------------------------------
def test_a_game_has_one_title_whichever_way_it_is_renamed(api):
    project = new_project(api, name="First name")
    pid = project["id"]
    renamed = api.patch(f"/projects/{pid}", {"name": "Second name"}).json()
    assert renamed["name"] == renamed["spec"]["title"] == "Second name" and renamed["current_revision"] == 2
    assert api.get(f"/projects/{pid}/revisions").json()["revisions"][0]["kind"] == "rename"
    # The same name again changes nothing.
    assert api.patch(f"/projects/{pid}", {"name": "Second name"}).json()["current_revision"] == 2
    # Changing the title in Game Studio changes the project name too.
    described = api.command(pid, "game.describe", {"title": "Third name"}, 2)
    assert described.status_code == 200, described.text
    assert api.get(f"/projects/{pid}").json()["name"] == "Third name"
    assert [p["name"] for p in api.get("/projects").json()["projects"]] == ["Third name"]
    # Undo takes the title back with everything else.
    assert api.post(f"/projects/{pid}/undo", {"expected_revision": 3}).status_code == 200
    after = api.get(f"/projects/{pid}").json()
    assert after["name"] == after["spec"]["title"] == "Second name"
    # A rename is not "changing one thing" for the setup quests.
    assert api.patch(f"/projects/{pid}", {"name": "x", "expected_revision": 1}).status_code == 409


def test_an_old_project_whose_two_titles_differ_is_reconciled_at_start(tmp_path):
    with TestClient(create_app(make_settings(tmp_path))) as client:
        api = Api(client)
        pid = new_project(api, name="Kept name")["id"]
        with client.app.state.store.tx() as db:        # the state the old rename left behind: name changed, title not
            db.execute("UPDATE projects SET name = 'Renamed the old way' WHERE id = ?", (pid,))
    with TestClient(create_app(make_settings(tmp_path))) as client:
        after = Api(client).get(f"/projects/{pid}").json()
        assert after["name"] == after["spec"]["title"] == "Renamed the old way" and after["current_revision"] == 2


@pytest.mark.parametrize("name", ["a\x00b", "bell\x07", "\u200b\u200b", "\ufeff", "   ", "x" * 101, "\u202e"])
def test_names_without_anything_visible_or_with_control_characters_are_refused(api, name):
    r = api.post("/projects", {"template_id": "forest-survival", "name": name})
    assert r.status_code == 400 and r.json()["code"] == "request.invalid_field" and r.json()["path"] == "/name"


def test_names_are_stored_without_direction_overrides_and_composed():
    assert clean_text("Safe \u202edlrow\u202c name", 100) == "Safe dlrow name"
    assert clean_text("  two\t\n words  ", 100) == "two words"
    assert clean_text("e\u0301" * 60, 100) == "\u00e9" * 60          # sixty accented letters are sixty characters
    assert clean_text("\u0645\u0631\u062d\u0628\u0627", 100) == "\u0645\u0631\u062d\u0628\u0627"


# ---- revisions and errors ----------------------------------------------------------------------------------
def test_a_huge_or_malformed_revision_is_a_clean_error(api):
    pid = new_project(api)["id"]
    huge = api.get(f"/projects/{pid}/revisions/99999999999999999999999")
    assert huge.status_code == 404 and huge.json()["code"] == "not_found"
    assert api.get(f"/projects/{pid}/revisions/0").status_code == 404
    words = api.get(f"/projects/{pid}/revisions/abc")
    assert words.status_code == 400 and words.json()["code"] == "request.invalid_field" and "detail" not in words.json()
    assert api.get("/projects?limit=0").status_code == 400


def test_unknown_description_choices_are_refused_not_ignored(api):
    r = api.post("/projects", {"prompt": "a forest survival game", "choices": {"biome": "lava"}})
    assert r.status_code == 400 and r.json()["path"] == "/choices/biome" and "lava" in r.json()["message"]
    r = api.post("/director/interpret", {"prompt": "a forest survival game", "choices": {"weather": "rain"}}, idem=False)
    assert r.status_code == 400 and r.json()["code"] == "request.unknown_field"
    assert api.post("/projects", {"prompt": "a forest survival game", "choices": {"biome": "forest"}}).status_code == 201


def test_usage_seconds_are_bounded(api):
    for bad in (1e308, -5, 86401, True):
        r = api.post("/events", {"kind": "newgame.fired", "data": {"seconds": bad}}, idem=False)
        assert r.status_code == 400, bad
    assert api.post("/events", {"kind": "newgame.fired", "data": {"seconds": 42.5}}, idem=False).status_code == 202
    assert api.get("/events/summary").json()["fired"] == {"count": 1, "median_seconds": 42.5}


def test_the_blocked_message_names_the_status_that_blocks():
    def reason(*statuses):
        return presets.blocked_reason([{"status": s} for s in statuses])
    assert reason("coming") == "Remove or change the choices marked Coming to build this game."
    assert reason("unavailable") == "Remove or change the choices marked Not in this engine to build this game."
    assert reason("unavailable", "coming") == "Remove or change the choices marked Coming or Not in this engine to build this game."
    assert reason() is None
    blocked = next(p for p in presets.gallery() if not presets.check(p)["can_generate"])
    check = presets.check(blocked)
    assert check["reason"] and all(presets.STATUS_LABELS[c["status"]] in check["reason"] for c in check["blocking"])


# ---- builds and progress -----------------------------------------------------------------------------------
def test_one_build_per_revision_and_one_world_per_build(api):
    pid = new_project(api)["id"]
    first = build(api, pid, 1)
    again = fire(api, pid, 1)
    assert again.status_code == 200 and again.json()["id"] == first["id"] and again.json()["reused"] == "built"
    assert len(api.get(f"/jobs?project_id={pid}").json()["jobs"]) == 1
    profile = api.get("/profile").json()
    assert profile["counts"]["worlds_fired"] == 1
    # Asking for a rebuild runs the job, but the same build is still one world.
    forced = fire(api, pid, 1, rebuild=True)
    assert forced.status_code == 202 and wait_job(api, forced.json()["id"])["state"] == "succeeded"
    after = api.get("/profile").json()
    assert after["counts"]["worlds_fired"] == 1 and after["xp"] == profile["xp"]


def test_a_copy_that_changed_nothing_earns_nothing(api):
    pid = new_project(api)["id"]
    build(api, pid, 1)
    assert api.post(f"/projects/{pid}/releases", {"confirm": True}).status_code == 200
    before = api.get("/profile").json()
    copy = api.post(f"/projects/{pid}/duplicate", {}).json()
    build(api, copy["id"], 1)
    assert api.post(f"/projects/{copy['id']}/releases", {"confirm": True}).status_code == 200
    after = api.get("/profile").json()
    assert after["xp"] == before["xp"] and after["counts"] == before["counts"]
    # The copy's own setup quests still see what was done in it.
    quests = {q["id"]: q["done"] for q in api.get(f"/projects/{copy['id']}/quests").json()["quests"]}
    assert quests["fire"] and quests["ship"]
    # Change the copy and it is a different game: it counts.
    changed = api.command(copy["id"], "game.describe", {"description": "A different game now."}, 1)
    assert changed.status_code == 200, changed.text
    build(api, copy["id"], 2)
    assert api.get("/profile").json()["counts"]["worlds_fired"] == before["counts"]["worlds_fired"] + 1


def test_deleting_a_project_cancels_its_builds_and_can_be_undone(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, job_stage_delay_s=0.3))) as client:
        api = Api(client)
        pid = new_project(api, name="Short lived")["id"]
        job_id = fire(api, pid, 1).json()["id"]
        assert api.delete(f"/projects/{pid}").status_code == 200
        assert wait_job(api, job_id)["state"] == "cancelled"
        assert api.get("/profile").json()["counts"]["worlds_fired"] == 0
        assert api.get(f"/projects/{pid}").status_code == 404
        assert [p["name"] for p in api.get("/projects/deleted").json()["projects"]] == ["Short lived"]
        back = api.post(f"/projects/{pid}/restore", {}, idem=False)
        assert back.status_code == 200 and back.json()["name"] == "Short lived"
        assert api.get("/projects/deleted").json()["projects"] == []
        assert api.post(f"/projects/{pid}/restore", {}, idem=False).status_code == 404


def test_undo_and_redo_keep_the_build_of_the_content_they_return_to(api):
    pid = new_project(api)["id"]
    first = build(api, pid, 1)
    assert api.command(pid, "game.describe", {"description": "Edited once."}, 1).status_code == 200
    assert api.get(f"/projects/{pid}").json()["current_build"] is None
    second = build(api, pid, 2)
    assert api.post(f"/projects/{pid}/undo", {"expected_revision": 2}).status_code == 200
    undone = api.get(f"/projects/{pid}").json()
    assert undone["current_revision"] == 3 and undone["current_build"]["id"] == first["release_id"]
    assert api.post(f"/projects/{pid}/redo", {"expected_revision": 3}).status_code == 200
    redone = api.get(f"/projects/{pid}").json()
    assert redone["current_revision"] == 4 and redone["current_build"]["id"] == second["release_id"]
    # The build can be published from the revision that returned to it, and firing it again builds nothing new.
    assert fire(api, pid, 4).json()["reused"] == "built"
    assert api.post(f"/projects/{pid}/releases", {"confirm": True}).json()["id"] == second["release_id"]
    listed = [p for p in api.get("/projects").json()["projects"] if p["id"] == pid][0]
    assert listed["latest_build"]["current"] is True


def test_a_cancel_is_honoured_or_refused_never_accepted_and_ignored(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, job_stage_delay_s=0.4))) as client:
        api = Api(client)
        pid = new_project(api)["id"]
        job_id = fire(api, pid, 1).json()["id"]
        deadline = time.time() + 30
        while api.get(f"/jobs/{job_id}").json()["stage"] != "delivery" and time.time() < deadline:
            time.sleep(0.05)
        late = api.post(f"/jobs/{job_id}/cancel", idem=False)
        assert late.status_code == 409 and late.json()["code"] == "job.finishing"
        assert wait_job(api, job_id)["state"] == "succeeded"


# ---- configuration, runtime bridge ----------------------------------------------------------------------------
def test_a_second_api_on_the_same_data_folder_is_refused(tmp_path):
    settings = make_settings(tmp_path)
    held = settings.claim_data_dir()
    try:
        with pytest.raises(RuntimeError, match="already running on this data folder"):
            make_settings(tmp_path).claim_data_dir()
    finally:
        held.close()
    make_settings(tmp_path).claim_data_dir().close()


def test_only_the_api_s_own_address_is_an_accepted_host(tmp_path):
    from quanta_api.config import Settings
    plain = Settings(data_dir=tmp_path / "d", tokens={"t" * 40: "local-dev"})
    assert "testserver" not in plain.allowed_hosts and plain.allowed_hosts == ("127.0.0.1:8765", "localhost:8765")


def test_runtime_version_rule():
    assert runtime_accepts("0.1.0", "0.1.0") and runtime_accepts("0.1.0", "0.1.3")
    assert not runtime_accepts("0.1.4", "0.1.3") and not runtime_accepts("0.2.0", "0.1.3")
    assert not runtime_accepts("1.1.0", "0.1.3") and not runtime_accepts("0.1", "0.1.3") and not runtime_accepts("x.y.z", "0.1.3")
    assert not runtime_accepts(None, "0.1.3") and not runtime_accepts("0.1.-1", "0.1.3")


def test_a_game_window_does_not_inherit_keys_from_the_api_environment(api, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-not-a-real-key")
    monkeypatch.setenv("SOME_OTHER_SECRET", "value")
    bridge = api.client.app.state.bridge
    env = bridge._env(False)
    assert "ANTHROPIC_API_KEY" not in env and "SOME_OTHER_SECRET" not in env and "QUANTA_TOKEN" not in env
    assert "PATH" in {k.upper() for k in env}
    assert bridge._env(True)["QUANTA_TOKEN"]


def test_a_stopped_headless_run_keeps_its_output_and_leaves_no_child_behind(api, tmp_path):
    bridge = api.client.app.state.bridge
    pid_file = tmp_path / "child.pid"
    child = "import time; time.sleep(60)"
    parent = ("import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', %r]); "
              "open(%r, 'w').write(str(p.pid)); print('started', flush=True); time.sleep(60)") % (child, str(pid_file))
    started = time.time()
    run = bridge._run_bounded([sys.executable, "-c", parent], timeout_s=3)
    assert run["timed_out"] and run["returncode"] is None and "started" in run["output"]
    assert time.time() - started < 20
    child_pid = int(pid_file.read_text())
    for _ in range(50):                      # the child was started by the process we ran; it must be gone too
        if not _alive(child_pid):
            break
        time.sleep(0.1)
    assert not _alive(child_pid)
    flag = {"n": 0}

    def cancel():
        flag["n"] += 1
        return flag["n"] > 2
    run = bridge._run_bounded([sys.executable, "-c", "import time; print('hello', flush=True); time.sleep(60)"], 30, cancel)
    assert run["cancelled"] and not run["timed_out"] and "hello" in run["output"]


def _alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)       # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return code.value == 259                                              # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def test_projects_list_reads_progress_once_and_pages(api):
    ids = [new_project(api, name="Game %d" % n)["id"] for n in range(3)]
    build(api, ids[0], 1)
    store = api.client.app.state.store
    calls = {"n": 0}
    original = store._progress_rows

    def counted(owner):
        calls["n"] += 1
        return original(owner)
    store._progress_rows = counted
    try:
        listed = api.get("/projects").json()
    finally:
        store._progress_rows = original
    assert calls["n"] == 1 and listed["total"] == 3
    assert {p["id"]: p["quests"]["done"] for p in listed["projects"]}[ids[0]] == 1
    page = api.get("/projects?limit=2&offset=2").json()
    assert len(page["projects"]) == 1 and page["total"] == 3 and page["offset"] == 2


# ---- build identity and evidence hygiene (R-212, R-213) -------------------------------------------------------------
def test_one_version_everywhere_and_health_names_the_build(api, tmp_path):
    import json
    import re
    import tomllib
    from pathlib import Path
    from quanta_api.app import build_identity
    root = Path(__file__).resolve().parents[1]
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    assert re.fullmatch(r"\d+\.\d+\.\d+", version)
    assert tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"] == version
    assert json.loads((root / "apps" / "platform-web" / "package.json").read_text(encoding="utf-8"))["version"] == version
    assert 'config/version="%s"' % version in (root / "apps" / "game-runtime" / "project.godot").read_text(encoding="utf-8")
    presets = (root / "apps" / "game-runtime" / "export_presets.cfg").read_text(encoding="utf-8")
    assert re.findall(r'application/(?:file|product)_version="([^"]*)"', presets) == [version + ".0"] * 2
    # The runtime contract version is a separate number, but every copy of it must agree.
    from quanta_engine import RUNTIME_VERSION
    loader = (root / "apps" / "game-runtime" / "core" / "package_loader.gd").read_text(encoding="utf-8")
    assert re.search(r'const RUNTIME_VERSION := "([^"]+)"', loader).group(1) == RUNTIME_VERSION
    for path in (root / "content" / "capabilities.json", root / "content" / "modules.json",
                 root / "apps" / "game-runtime" / "content" / "capabilities.json"):
        assert '"runtime_version": "%s"' % RUNTIME_VERSION in path.read_text(encoding="utf-8"), path
    health = api.client.get("/health").json()
    assert health["version"] == version and (health["commit"] is None or re.fullmatch(r"[0-9a-f]{12}", health["commit"]))
    # Outside a Git checkout (an unpacked zip) there is a version and no commit; a packed ref is read too.
    (tmp_path / "VERSION").write_text("9.9.9\n", encoding="utf-8")
    assert build_identity(tmp_path) == {"version": "9.9.9", "commit": None}
    (tmp_path / "COMMIT").write_text("$Format:%H$\n", encoding="utf-8")           # a checkout: the placeholder is not a commit
    assert build_identity(tmp_path)["commit"] is None
    (tmp_path / "COMMIT").write_text("b" * 40 + "\n", encoding="utf-8")           # an unpacked zip: Git stamped it
    assert build_identity(tmp_path)["commit"] == "b" * 12
    (tmp_path / "COMMIT").unlink()
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (tmp_path / ".git" / "packed-refs").write_text("# pack-refs\n" + "a" * 40 + " refs/heads/main\n", encoding="utf-8")
    assert build_identity(tmp_path)["commit"] == "a" * 12


def test_evidence_never_keeps_this_computers_folder_names(tmp_path):
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("scrub_evidence", root / "scripts" / "scrub_evidence.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    repo, home = Path(r"C:\Users\someone\work\kiln"), Path(r"C:\Users\someone")
    text = ('at C:\\Users\\someone\\work\\kiln\\tests\\x.py and "C:\\\\Users\\\\someone\\\\work\\\\kiln\\\\a.json" and '
            "c:/users/someone/work/kiln/b and /c/Users/someone/.cache and C:\\Users\\someone\\AppData\r\n")
    cleaned = mod.scrub_text(text, repo, home)
    assert "someone" not in cleaned and cleaned.endswith("\r\n")
    assert cleaned.count("<repo>") == 3 and cleaned.count("<home>") == 2
    # Real outputs of this machine, whatever step of a run wrote them: the scrubber leaves no home folder in any of them.
    # (Evidence is generated, not committed; scripts\test.ps1 scrubs it at the end of the run, after this test.)
    for path in (root / "artifacts" / "evidence").rglob("*"):
        if path.is_file() and path.suffix in mod.TEXT:
            body = mod.scrub_text(path.read_text(encoding="utf-8", errors="replace"))
            assert str(Path.home()) not in body and str(Path.home()).replace("\\", "/") not in body, path.name


# ---- where data lives and which program plays a release (R-198, R-195) ---------------------------------------------
def test_data_stays_put_when_it_exists_and_new_installs_keep_it_outside_the_program_folder(tmp_path):
    from quanta_api.config import default_data_dir
    root = tmp_path / "program"
    (root / ".quanta").mkdir(parents=True)
    local = tmp_path / "local"
    assert default_data_dir({"LOCALAPPDATA": str(local)}, root) == local / "Kiln"            # a new install
    (root / ".quanta" / "quanta.db").write_bytes(b"x")
    assert default_data_dir({"LOCALAPPDATA": str(local)}, root) == root / ".quanta"          # existing data is never moved
    assert default_data_dir({"LOCALAPPDATA": str(local), "QUANTA_DATA_DIR": str(tmp_path / "chosen")}, root) == tmp_path / "chosen"
    assert default_data_dir({}, tmp_path / "elsewhere") == tmp_path / "elsewhere" / ".quanta"


def test_a_release_is_played_with_the_exported_player_only_when_asked(tmp_path):
    from quanta_api.bridge import RuntimeBridge
    player = tmp_path / "Kiln.exe"
    player.write_bytes(b"x")
    package = tmp_path / "pkg"
    plain = RuntimeBridge(make_settings(tmp_path, godot_exe=tmp_path / "godot.exe"), None)
    assert plain.launch_argv("play", package, ["--mode=play"])[0].endswith("godot.exe")
    asked = RuntimeBridge(make_settings(tmp_path, godot_exe=tmp_path / "godot.exe", play_exe=player), None)
    assert asked.launch_argv("play", package, ["--mode=play"]) == [str(player), "--", "--package=" + package.as_posix(), "--mode=play"]
    assert asked.launch_argv("edit", package, ["--mode=edit"])[0].endswith("godot.exe")       # the studio is not in the player's job
    missing = RuntimeBridge(make_settings(tmp_path, godot_exe=tmp_path / "godot.exe", play_exe=tmp_path / "gone.exe"), None)
    assert missing.launch_argv("play", package, [])[0].endswith("godot.exe")


# ---- revision history says what changed (R-028) -----------------------------------------------------------------
def test_revision_history_names_what_each_edit_changed(api):
    project = new_project(api)
    pid = project["id"]
    spec = api.get(f"/projects/{pid}").json()["spec"]
    world = dict(spec["world"], lighting="overcast" if spec["world"]["lighting"] != "overcast" else "day", size_m=512)
    assert api.command(pid, "world.configure", world, 1).status_code == 200
    movement = next(m for m in spec["modules"] if m["id"] == "movement")
    assert api.command(pid, "module.configure", {"id": "movement", "version": movement["version"],
                                                 "config": dict(movement["config"], walk_speed=6)}, 2).status_code == 200
    objectives = [dict(o) for o in spec["objectives"]]
    objectives[0]["label"] = "A new first step"
    assert api.command(pid, "content.replace", {"objectives": objectives[:-1]}, 3).status_code in (200, 422)
    summaries = [r["summary"] for r in api.get(f"/projects/{pid}/revisions").json()["revisions"]]
    assert any(s.startswith("World: ") and "lighting" in s and "size 256 to 512" in s for s in summaries), summaries
    assert any(s.startswith("Movement: walk speed") and "to 6" in s for s in summaries), summaries


def test_describe_change_lists_added_removed_and_changed_rows():
    from quanta_engine import commands, director
    spec = director.build_blueprint("p-000000000001", "T", {"biome": "forest", "genre": "survival", "seed": 4})
    objectives = [dict(o) for o in spec["objectives"]]
    objectives[0]["label"] = "Changed"
    removed = objectives.pop()
    command = {"command": "content.replace", "parameters": {"objectives": objectives}}
    after = dict(spec, objectives=objectives)
    text = commands.describe_change(spec, after, command)
    assert text.startswith("Objectives: ") and "removed " + removed["id"] in text and "changed " + objectives[0]["id"] in text
    same = commands.describe_change(spec, spec, {"command": "world.configure", "parameters": spec["world"]})
    assert same == "Updated world settings"                                 # nothing changed: the plain summary
    assert len(commands.describe_change(spec, dict(spec, title="x" * 100), {"command": "game.describe", "parameters": {"title": "x" * 100}})) <= 200


def test_a_deleted_projects_versions_leave_discover_and_return_on_restore(api):
    project = new_project(api)
    build(api, project["id"], 1)
    release = api.post(f"/projects/{project['id']}/releases", {"confirm": True}).json()

    def listed():
        return [r["id"] for r in api.get("/releases").json()["releases"]]
    assert release["id"] in listed()
    assert api.delete(f"/projects/{project['id']}").status_code == 200
    assert release["id"] not in listed()                                  # R-016: nothing orphaned in Discover
    assert api.post(f"/projects/{project['id']}/restore", {}).status_code == 200
    assert release["id"] in listed()


def test_no_web_dependency_needs_an_install_script():
    """Setup installs the web packages with --ignore-scripts (R-222). That is only safe while no locked package has
    an install script; one that gains a script must be looked at by a person, not run silently."""
    lock = json.loads((ROOT / "apps" / "platform-web" / "package-lock.json").read_text(encoding="utf-8"))
    with_scripts = sorted(name for name, entry in lock["packages"].items() if entry.get("hasInstallScript"))
    assert with_scripts == []
    setup = (ROOT / "scripts" / "setup.ps1").read_text(encoding="utf-8")
    assert "ci --no-audit --ignore-scripts" in setup and "install --no-audit --ignore-scripts" in setup


# ---- who wrote the description (R-071), and what the words ruled out next to a preset ----------------------------
def test_a_project_says_who_wrote_its_description(api):
    typed = api.post("/projects", {"prompt": "a forest survival game by Leo"}).json()
    assert api.get(f"/projects/{typed['id']}").json()["description_from"] == "prompt"
    from_template = new_project(api)
    assert api.get(f"/projects/{from_template['id']}").json()["description_from"] == "kiln"
    chosen = api.post("/projects", {"preset": presets.gallery_preset("forest-camp-survival")}).json()
    assert api.get(f"/projects/{chosen['id']}").json()["description_from"] == "kiln"
    done = api.command(chosen["id"], "game.describe", {"description": "Keep the camp fire lit and find the radio."}, 1)
    assert done.status_code == 200, done.text
    assert api.get(f"/projects/{chosen['id']}").json()["description_from"] == "written"


def test_words_ruled_out_are_returned_next_to_a_preset_and_worded_as_ruled_out():
    from quanta_engine import director
    preset = presets.gallery_preset("forest-camp-survival")
    compiled = presets.compile_params(preset)
    read = director.with_preset("a forest camp with no enemies", compiled["params"], director.interpret("a forest camp with no enemies", {}))
    assert [n["value"] for n in read["negated"]] == ["enemies"]
    if "combat" in compiled["params"].get("loops", []):
        message = next(c["message"] for c in read["conflicts"] if c["field"] == "loops")
        assert "rules out enemies" in message and "include combat" in message and "says enemies" not in message
    matched = director.interpret("after my boat sank I explore an island", {})
    island = presets.compile_params(presets.gallery_preset("salvage-island"))
    assert any(n["code"] == "story_detail" for n in director.with_preset("after my boat sank I explore an island", island["params"], matched)["notes"])
