"""Export a published game to a folder (review finding R-189): the Windows player, the data package, a start file
and the notices. The export is refused, with nothing left behind, when the player is missing or does not start
the game. Only the last test needs the real exported player and the Godot runtime."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import OTHER_TOKEN, Api, has_godot, make_settings
from quanta_api import exporter
from quanta_api.app import create_app
from quanta_engine import compiler, director
from test_api import new_project, wait_job

ROOT = Path(__file__).resolve().parents[1]


def fake_player(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name in exporter.PLAYER_FILES:
        (folder / name).write_bytes(b"not a real player: " + name.encode())
    return folder


def a_package(tmp_path: Path) -> tuple[Path, dict]:
    spec = director.build_blueprint("p-000000000001", "Salt & Sand: 100%", {"biome": "island", "genre": "exploration", "seed": 3})
    out = compiler.compile_spec(spec, tmp_path / "packages")
    return Path(out["path"]), {"id": "r-" + out["manifest_hash"][:12], "manifest_hash": out["manifest_hash"],
                               "runtime_version": spec["runtime_version"]}


def export(tmp_path, package, release, check, player=None, title="Salt & Sand: 100%", **more):
    return exporter.export_game(exports_dir=tmp_path / "exports", player_dir=player or fake_player(tmp_path / "player"),
                                package_dir=package, release=release, title=title, owner="local-dev",
                                notices=ROOT / "THIRD_PARTY_NOTICES.md", check=check, **more)


def test_licence_texts_travel_with_the_game_and_the_engines_own_text_is_required(tmp_path):
    package, release = a_package(tmp_path)
    texts = tmp_path / "LICENSES"
    texts.mkdir()
    (texts / "font-rubik.txt").write_text("SIL OPEN FONT LICENSE", encoding="utf-8")
    (texts / "npm-next-16.5.1.txt").write_text("not part of an exported game", encoding="utf-8")

    def engine(player_exe, out_file):
        assert player_exe.name == "Kiln.exe" and player_exe.parent.name.startswith(".staging-")
        out_file.write_text("Godot Engine\n" + "x" * 2000, encoding="utf-8")
        return True
    done = export(tmp_path, package, release, lambda exe, pkg: {"ok": True}, licences=texts, engine_licence=engine)
    folder = Path(done["path"])
    assert sorted(p.name for p in (folder / "licences").iterdir()) == ["ENGINE-LICENCES.txt", "font-rubik.txt"]
    assert done["licences"] == ["ENGINE-LICENCES.txt", "font-rubik.txt"]
    assert "ENGINE-LICENCES.txt" in (folder / "README.txt").read_text(encoding="utf-8")
    # A player that cannot write the engine's licence text: nothing is exported, nothing is left behind.
    other = tmp_path / "second"
    with pytest.raises(exporter.ExportError) as refused:
        exporter.export_game(exports_dir=other, player_dir=fake_player(tmp_path / "player2"), package_dir=package, release=release,
                             title="T", owner="local-dev", notices=None, check=None, licences=texts,
                             engine_licence=lambda exe, out: False)
    assert refused.value.code == "export.player_outdated" and not [p for p in other.iterdir()]


def test_the_folder_holds_everything_needed_and_nothing_executable_in_the_package(tmp_path):
    package, release = a_package(tmp_path)
    seen = []
    done = export(tmp_path, package, release, lambda exe, pkg: seen.append((exe, pkg)) or {"ok": True})
    folder = Path(done["path"])
    assert folder.parent == tmp_path / "exports" and done["player_checked"] is True
    assert seen and seen[0][0].name == "Kiln.exe" and seen[0][1].name == "game"      # the copies were checked, not the originals
    names = sorted(p.name for p in folder.iterdir())
    assert names == ["Kiln.exe", "Kiln.pck", "NOTICES.txt", "Play Salt Sand 100.cmd", "README.txt", "game", "kiln-export.json"]
    compiler.verify_package(folder / "game")
    assert {p.suffix for p in (folder / "game").rglob("*") if p.is_file()} <= {".json", ".bin"}      # data only, no programs
    start = (folder / "Play Salt Sand 100.cmd").read_bytes()
    assert b"\r\n" in start and b"--mode=play" in start and b"%~dp0game" in start and b"&" not in start.replace(b"\r\n", b"")
    assert b"--save-dir=%KILN_SAVES%" in start and (b"\\games\\" + json.loads((folder / "game" / "manifest.json").read_text(encoding="utf-8"))["project_id"].encode()) in start  # outside, one per game
    readme = (folder / "README.txt").read_text(encoding="utf-8")
    assert "not been tested on other computers" in readme and "not signed" in readme
    marker = json.loads((folder / "kiln-export.json").read_text(encoding="utf-8"))
    assert marker["release_id"] == release["id"] and marker["bytes"] > 0
    assert not list((tmp_path / "exports").glob(".staging-*"))


def test_exporting_again_replaces_only_our_own_folder(tmp_path):
    package, release = a_package(tmp_path)
    first = export(tmp_path, package, release, lambda exe, pkg: {"ok": True})
    (Path(first["path"]) / "note.txt").write_text("old", encoding="utf-8")
    second = export(tmp_path, package, release, lambda exe, pkg: {"ok": True})
    assert second["path"] == first["path"] and not (Path(second["path"]) / "note.txt").exists()
    # A folder of the same name that is not an export is left alone.
    (Path(second["path"]) / exporter.MARKER).unlink()
    third = export(tmp_path, package, release, lambda exe, pkg: {"ok": True})
    assert third["path"] != second["path"] and Path(second["path"]).is_dir()


def test_an_export_in_use_is_left_whole_and_reported_as_such(tmp_path, monkeypatch):
    """Plan 1.17 (API-10): the earlier folder is renamed aside, never deleted first. When Windows refuses the rename
    because the game is running, nothing is changed and the builder is told the folder is in use."""
    package, release = a_package(tmp_path)
    first = export(tmp_path, package, release, lambda exe, pkg: {"ok": True})
    (Path(first["path"]) / "note.txt").write_text("old", encoding="utf-8")
    real_rename = Path.rename

    def locked(self, target):
        if self == Path(first["path"]):
            raise PermissionError(32, "The process cannot access the file because it is being used by another process")
        return real_rename(self, target)
    monkeypatch.setattr(Path, "rename", locked)
    with pytest.raises(exporter.ExportError) as caught:
        export(tmp_path, package, release, lambda exe, pkg: {"ok": True})
    assert caught.value.code == "export.in_use" and "in use" in caught.value.message
    assert (Path(first["path"]) / "note.txt").read_text(encoding="utf-8") == "old"        # the earlier folder is whole
    assert [p.name for p in (tmp_path / "exports").iterdir() if p.name.startswith(".")] == []  # no staging left behind


@pytest.mark.parametrize("result, code", [
    ({"ok": False, "error_code": "package.runtime_version", "error_message": "needs a newer runtime"}, "export.player_outdated"),
    ({"ok": False, "error_code": "export.check_no_result", "error_message": "No result."}, "export.check_failed"),
])
def test_a_player_that_does_not_start_the_game_leaves_no_folder(tmp_path, result, code):
    package, release = a_package(tmp_path)
    with pytest.raises(exporter.ExportError) as caught:
        export(tmp_path, package, release, lambda exe, pkg: result)
    assert caught.value.code == code and "export.ps1" in caught.value.message
    assert list((tmp_path / "exports").iterdir()) == []


def test_a_missing_player_or_a_damaged_package_is_refused(tmp_path):
    package, release = a_package(tmp_path)
    with pytest.raises(exporter.ExportError) as caught:
        export(tmp_path, package, release, None, player=tmp_path / "nothing-here")
    assert caught.value.code == "export.player_missing"
    (package / "game.json").write_text("{}", encoding="utf-8")
    with pytest.raises(exporter.ExportError):
        export(tmp_path, package, release, None)
    assert not (tmp_path / "exports").exists() or list((tmp_path / "exports").iterdir()) == []


@pytest.mark.parametrize("title, expected", [("Salt & Sand: 100%", "Salt Sand 100"), ("CON", "game"), ("../../evil", "evil"),
                                             ("   ", "game"), ("\u0418\u0433\u0440\u0430", "game"), ("a" * 90, "a" * 40)])
def test_names_are_safe_for_a_folder_and_a_command_file(title, expected):
    assert exporter.safe_name(title) == expected
    text = exporter.start_file(exporter.safe_name(title), "a" * 64)
    assert "%" not in text.replace("%~dp0", "").replace("%APPDATA%", "").replace("%KILN_SAVES%", "")
    with pytest.raises(exporter.ExportError):
        exporter.start_file("game", "not-a-hash & calc")


def published(api):
    project = new_project(api)
    job = wait_job(api, api.post(f"/projects/{project['id']}/jobs", {"expected_revision": project["current_revision"]}).json()["id"])
    assert job["state"] == "succeeded", job
    release = api.post(f"/projects/{project['id']}/releases", {"confirm": True})
    assert release.status_code == 200, release.text
    return release.json()["id"]


def test_export_through_the_api(tmp_path):
    settings = make_settings(tmp_path, player_dir=fake_player(tmp_path / "player"), export_check=False)
    with TestClient(create_app(settings)) as client:
        api = Api(client)
        release_id = published(api)
        assert api.get("/exports").json() == {"exports": [], "folder": str(settings.exports_dir), "player_built": True}
        done = api.post(f"/releases/{release_id}/export")
        assert done.status_code == 201, done.text
        body = done.json()
        assert Path(body["path"]).is_dir() and body["player_checked"] is False and "owner" not in body
        listed = api.get("/exports").json()["exports"]
        assert [e["release_id"] for e in listed] == [release_id]
        other = Api(client, OTHER_TOKEN)
        assert other.get("/exports").json()["exports"] == []
        assert other.post(f"/releases/{release_id}/export").status_code == 404


def test_export_is_refused_plainly_when_the_player_is_not_built_or_does_not_run(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, player_dir=tmp_path / "no-player"))) as client:
        api = Api(client)
        release_id = published(api)
        refused = api.post(f"/releases/{release_id}/export")
        assert refused.status_code == 409 and refused.json()["code"] == "export.player_missing"
        assert api.get("/exports").json()["player_built"] is False
    # A file named Kiln.exe that is not a program: the real check runs, fails, and nothing is left behind.
    settings = make_settings(tmp_path / "second", player_dir=fake_player(tmp_path / "bad-player"))
    with TestClient(create_app(settings)) as client:
        api = Api(client)
        release_id = published(api)
        refused = api.post(f"/releases/{release_id}/export")
        assert refused.status_code == 409 and refused.json()["code"] == "export.check_failed", refused.text
        assert api.get("/exports").json()["exports"] == []
        assert not list(settings.exports_dir.glob("*"))


@pytest.mark.skipif(not (has_godot() and (ROOT / "build" / "windows" / "Kiln.exe").is_file()), reason="needs the exported Windows player")
def test_the_real_exported_player_starts_an_exported_game(tmp_path):
    """The whole path with the real player: export, then the copied Kiln.exe validates the copied package."""
    settings = make_settings(tmp_path, with_runtime=True)
    with TestClient(create_app(settings)) as client:
        api = Api(client)
        release_id = published(api)
        done = api.post(f"/releases/{release_id}/export")
        if done.status_code == 409 and done.json()["code"] == "export.player_outdated":
            pytest.skip("the exported player is older than the engine: run scripts\\export.ps1")
        assert done.status_code == 201, done.text
        assert done.json()["player_checked"] is True
