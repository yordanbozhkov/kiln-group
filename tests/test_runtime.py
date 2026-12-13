"""Runtime tests: these start the real Godot runtime (headless) against real compiled packages.

Covers AC05 (data-only packages), AC06 (rejection before load), AC07 (same runtime, different specs),
AC10/AC11 (domain invariants and save integrity, via the in-engine unit tests) and AC19 (no game-specific code).
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from conftest import ROOT, godot_paths, requires_godot
from quanta_engine import compiler
from quanta_engine.canonical import canonical_bytes, sha256_hex

pytestmark = requires_godot
RUNTIME = ROOT / "apps" / "game-runtime"
SHOWCASES = ROOT / "content" / "showcases"
EVIDENCE = ROOT / "artifacts" / "evidence"


def run_runtime(mode, tmp_path, package=None, extra=(), timeout=300):
    result = tmp_path / ("result-%s-%d.json" % (mode, len(list(tmp_path.glob("result-*")))))
    argv = [str(godot_paths()[1]), "--headless", "--fixed-fps", "60", "--path", str(RUNTIME), "--", "--mode=" + mode,
            "--result=" + result.as_posix(), *extra]
    if package is not None:
        argv.append("--package=" + Path(package).as_posix())
    proc = subprocess.run(argv, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=timeout, text=True, encoding="utf-8", errors="replace")
    data = json.loads(result.read_text(encoding="utf-8")) if result.is_file() else None
    return proc.returncode, data, proc.stdout


@pytest.fixture(scope="module")
def packages(tmp_path_factory, fixtures):
    root = tmp_path_factory.mktemp("packages")
    out = {name: compiler.compile_spec(spec, root)["path"] for name, spec in fixtures.items()}
    for path in SHOWCASES.glob("*.json"):
        out["showcase_" + path.stem] = compiler.compile_spec(json.loads(path.read_text(encoding="utf-8")), root)["path"]
    return out


@pytest.fixture()
def package(tmp_path, packages):
    """A private, mutable copy of one valid package."""
    dst = tmp_path / "pkg"
    shutil.copytree(packages["afterlight"], dst)
    return dst


def reseal(path, mutate_game=None, mutate_manifest=None):
    """Rewrite game.json and/or the manifest with *correct* hashes, to get past integrity and test deeper checks."""
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    if mutate_game:
        game = json.loads((path / "game.json").read_text(encoding="utf-8"))
        mutate_game(game)
        data = canonical_bytes(game)
        (path / "game.json").write_bytes(data)
        manifest["game_sha256"] = sha256_hex(data)
        for f in manifest["files"]:
            if f["path"] == "game.json":
                f["sha256"], f["bytes"] = sha256_hex(data), len(data)
    if mutate_manifest:
        mutate_manifest(manifest)
    (path / "manifest.json").write_bytes(canonical_bytes(manifest))


# ---- domain unit tests inside the engine ---------------------------------------------------------------------

def test_engine_unit_tests_pass(tmp_path):
    code, report, out = run_runtime("unit", tmp_path, extra=["--tmp-dir=" + (tmp_path / "saves").as_posix()])
    assert report is not None, out
    failed = [c for c in report["cases"] if not c["ok"]]
    assert code == 0 and not failed, failed
    assert report["passed"] >= 30
    (ROOT / "artifacts" / "evidence").mkdir(parents=True, exist_ok=True)
    (ROOT / "artifacts" / "evidence" / "godot-unit-tests.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


# ---- package acceptance and rejection ---------------------------------------------------------------------------

def test_valid_package_is_accepted(tmp_path, packages):
    code, result, out = run_runtime("validate", tmp_path, packages["afterlight"])
    assert code == 0 and result["ok"] and result["files"] == 8, out
    assert result["release_id"].startswith("r-")


def expect_rejected(tmp_path, path, code_expected):
    code, result, out = run_runtime("validate", tmp_path, path)
    assert code == 3, out
    assert result["ok"] is False and result["error_code"] == code_expected, result
    assert '"state":"rejected"' in out.replace(" ", "") and '"state":"ready"' not in out.replace(" ", "")


def test_missing_package_and_missing_argument(tmp_path):
    expect_rejected(tmp_path, tmp_path / "does-not-exist", "package.missing")
    code, result, _ = run_runtime("validate", tmp_path)
    assert code == 2 and result["error_code"] == "args.package_missing"


def test_tampered_terrain_rejected(tmp_path, package):
    with open(package / "world" / "terrain.bin", "r+b") as fh:
        fh.seek(100)
        fh.write(b"\x7f\x7f\x7f\x7f")
    expect_rejected(tmp_path, package, "package.hash")


def test_tampered_game_spec_rejected(tmp_path, package):
    game = package / "game.json"
    original = game.read_bytes()
    tampered = original.replace(b'"max_players":1', b'"max_players":2')
    assert tampered != original and len(tampered) == len(original)      # same size, different content
    game.write_bytes(tampered)
    expect_rejected(tmp_path, package, "package.hash")


def test_extra_file_rejected(tmp_path, package):
    (package / "extra.gd").write_text("extends Node\nfunc _init():\n\tOS.execute('calc', [])\n")
    expect_rejected(tmp_path, package, "package.unlisted_file")


def test_extra_file_in_subdirectory_rejected(tmp_path, package):
    (package / "world" / "payload.pck").write_bytes(b"GDPC")
    expect_rejected(tmp_path, package, "package.unlisted_file")


def test_missing_file_rejected(tmp_path, package):
    (package / "world" / "instances.json").unlink()
    expect_rejected(tmp_path, package, "package.file_missing")


def test_size_mismatch_rejected(tmp_path, package):
    with open(package / "prefabs.json", "ab") as fh:
        fh.write(b"\n")
    expect_rejected(tmp_path, package, "package.size")


def test_malformed_and_missing_manifest_rejected(tmp_path, package):
    (package / "manifest.json").write_text("{\"schema_version\": ")
    expect_rejected(tmp_path, package, "package.manifest_malformed")
    (package / "manifest.json").unlink()
    expect_rejected(tmp_path, package, "package.manifest_missing")


def test_unsupported_runtime_version_rejected(tmp_path, package):
    reseal(package, mutate_manifest=lambda m: m.update(runtime_version="0.2.0"))
    expect_rejected(tmp_path, package, "package.runtime_version")


def test_manifest_path_traversal_rejected(tmp_path, package):
    reseal(package, mutate_manifest=lambda m: m["files"][0].update(path="../../outside.json"))
    expect_rejected(tmp_path, package, "package.manifest_schema")


def test_manifest_listing_a_disallowed_file_rejected(tmp_path, package):
    (package / "bonus.json").write_text("{}")
    reseal(package, mutate_manifest=lambda m: m["files"].append(
        {"path": "bonus.json", "sha256": sha256_hex(b"{}"), "bytes": 2}))
    expect_rejected(tmp_path, package, "package.path")       # not on the runtime's file allowlist


def test_correctly_hashed_but_schema_invalid_spec_rejected(tmp_path, package):
    reseal(package, mutate_game=lambda g: g.update(script="res://evil.gd"))
    expect_rejected(tmp_path, package, "package.game_schema")


def test_correctly_hashed_but_semantically_invalid_spec_rejected(tmp_path, package):
    def break_reference(game):
        game["objectives"][0]["target_id"] = "no_such_item"
    reseal(package, mutate_game=break_reference)
    expect_rejected(tmp_path, package, "package.game_invalid")


def test_manifest_identity_must_match_spec(tmp_path, package):
    reseal(package, mutate_manifest=lambda m: m.update(project_id="someone-else"))
    expect_rejected(tmp_path, package, "package.identity")


def test_rejected_package_never_reaches_gameplay(tmp_path, package):
    (package / "extra.gd").write_text("extends Node")
    code, result, out = run_runtime("test", tmp_path, package)
    assert code == 3 and result["ok"] is False and "objectives" not in result


# ---- same runtime, different validated specs ------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["afterlight", "last_coast", "sector_17",
                                  "showcase_afterlight", "showcase_last_coast", "showcase_sector_17"])
def test_scripted_player_completes_objective_chain(tmp_path, packages, name):
    code, result, out = run_runtime("test", tmp_path, packages[name])
    assert result is not None, out
    assert code == 0 and result["ok"] and result["completed"], (result["errors"], out[-2000:])
    spec = json.loads((packages[name] / "game.json").read_text(encoding="utf-8"))
    assert result["game_id"] == spec["id"]
    assert [o["id"] for o in result["objectives"]] == [o["id"] for o in spec["objectives"]]
    assert all(o["completed"] for o in result["objectives"])
    assert result["rule_guards"] == {"depth_hits": 0, "budget_exceeded": 0}
    evidence = ROOT / "artifacts" / "evidence" / "playthroughs"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / (name + ".json")).write_text(json.dumps(result, indent=2), encoding="utf-8")


def test_save_persists_and_is_release_scoped(tmp_path, packages):
    save_dir = tmp_path / "saves" / "afterlight"
    code, first, out = run_runtime("test", tmp_path, packages["showcase_afterlight"], extra=["--save-dir=" + save_dir.as_posix()])
    assert code == 0 and first["saved"] is True and (save_dir / "save.json").is_file(), out
    saved = json.loads((save_dir / "save.json").read_text(encoding="utf-8"))
    assert saved["schema_version"] == 1 and saved["release_id"] == first["release_id"]
    # Second start of the same release loads the save: the chain is already complete, nothing is re-collected.
    code, second, out = run_runtime("test", tmp_path, packages["showcase_afterlight"], extra=["--save-dir=" + save_dir.as_posix()])
    assert code == 0 and second["load_message"] == "Save loaded" and second["ok"], out
    assert second["inventory"] == first["inventory"] and second["sim_seconds"] >= first["sim_seconds"]
    assert second["event_count"] < first["event_count"]
    # The same save offered to a different release is refused, and that game still plays from a clean state.
    other_dir = tmp_path / "saves" / "other"
    other_dir.mkdir(parents=True)
    shutil.copyfile(save_dir / "save.json", other_dir / "save.json")
    code, third, out = run_runtime("test", tmp_path, packages["showcase_sector_17"], extra=["--save-dir=" + other_dir.as_posix()])
    assert "different release" in third["load_message"], third["load_message"]
    assert code == 0 and third["ok"] and "camp_kit" not in third["inventory"]


def test_corrupt_save_falls_back_cleanly(tmp_path, packages):
    save_dir = tmp_path / "saves" / "corrupt"
    save_dir.mkdir(parents=True)
    (save_dir / "save.json").write_text("{\"schema_version\": 1, \"release_id\": ")
    code, result, out = run_runtime("test", tmp_path, packages["afterlight"], extra=["--save-dir=" + save_dir.as_posix()])
    assert code == 0 and result["ok"] and result["load_message"] == "", out


@pytest.mark.skipif(os.environ.get("QUANTA_SKIP_WINDOWED") == "1", reason="windowed runtime disabled by QUANTA_SKIP_WINDOWED")
@pytest.mark.parametrize("name", ["showcase_afterlight", "showcase_sector_17"])
def test_real_keyboard_and_mouse_input_drives_the_player(tmp_path, packages, name):
    """The interactive player is driven with real key and mouse events (not scripted intents): AC07."""
    result = tmp_path / "input.json"
    argv = [str(godot_paths()[1]), "--resolution", "1280x720", "--position", "60,60", "--path", str(RUNTIME), "--",
            "--mode=inputtest", "--package=" + Path(packages[name]).as_posix(), "--result=" + result.as_posix()]
    proc = subprocess.run(argv, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=180, text=True, encoding="utf-8", errors="replace")
    assert result.is_file(), proc.stdout[-2000:]
    report = json.loads(result.read_text(encoding="utf-8"))
    (EVIDENCE / ("input-probe-%s.json" % name.replace("showcase_", ""))).write_text(json.dumps(report, indent=2), encoding="utf-8")
    failed = [c for c in report["checks"] if not c["ok"]]
    assert proc.returncode == 0 and report["ok"] and not failed, json.dumps(failed, indent=1)
    assert len(report["checks"]) >= 10


# ---- source scans ------------------------------------------------------------------------------------------------------

def runtime_sources():
    return [p for p in RUNTIME.rglob("*.gd") if ".godot" not in p.parts]


def test_no_game_specific_branches_in_runtime_or_engine():
    names = re.compile(r"afterlight|last[ _]coast|sector[ _]17", re.IGNORECASE)
    scanned = runtime_sources() + list((ROOT / "engine" / "quanta_engine").glob("*.py")) + \
        list((ROOT / "services" / "platform-api" / "quanta_api").glob("*.py"))
    assert len(scanned) > 25
    hits = [str(p.relative_to(ROOT)) for p in scanned if names.search(p.read_text(encoding="utf-8"))]
    assert hits == [], "showcase names must only appear in data: %s" % hits


def test_runtime_never_loads_code_from_packages():
    forbidden = re.compile(r"load_resource_pack|GDExtension|OS\.execute|OS\.create_process|OS\.shell_open|Expression\.new|"
                           r"JavaScriptBridge|ClassDB\.instantiate|str_to_var|bytes_to_var_with_objects")
    hits = {str(p.relative_to(ROOT)): forbidden.findall(p.read_text(encoding="utf-8")) for p in runtime_sources()}
    assert {k: v for k, v in hits.items() if v} == {}
    # Dynamic load() is only ever used with literal res:// script paths, never with package data.
    dynamic = re.compile(r"(?<![a-z_])load\(([^)]*)\)")
    for p in runtime_sources():
        for arg in dynamic.findall(p.read_text(encoding="utf-8")):
            assert arg.strip().startswith('"res://'), "%s: load(%s)" % (p.name, arg)


def test_gameplay_modules_have_no_io_or_network_access():
    forbidden = re.compile(r"FileAccess|DirAccess|HTTPRequest|HTTPClient|StreamPeer|ResourceLoader|OS\.|Engine\.get_singleton")
    for p in (RUNTIME / "gameplay").glob("*.gd"):
        assert not forbidden.search(p.read_text(encoding="utf-8")), p.name
    # Network access exists only in the native studio (loopback API client).
    net = re.compile(r"HTTPRequest|HTTPClient|StreamPeerTCP|WebSocketPeer|ENetMultiplayerPeer")
    users = sorted({p.relative_to(RUNTIME).parts[0] for p in runtime_sources() if net.search(p.read_text(encoding="utf-8"))})
    assert users in ([], ["studio"]), users


def test_save_from_the_pre_kiln_build_still_loads(tmp_path, packages):
    """A save written by the runtime before the Kiln rebrand (commit fffd497) loads unchanged (handover: never lose player data)."""
    old = ROOT / "fixtures" / "saves" / "pre-kiln-afterlight.json"
    saved = json.loads(old.read_text(encoding="utf-8"))
    save_dir = tmp_path / "saves" / "pre-kiln"
    save_dir.mkdir(parents=True)
    shutil.copyfile(old, save_dir / "save.json")
    code, result, out = run_runtime("test", tmp_path, packages["afterlight"], extra=["--save-dir=" + save_dir.as_posix()])
    assert result is not None, out
    assert result["release_id"] == saved["release_id"], "the fixture package must compile to the release the old save names"
    assert code == 0 and result["load_message"] == "Save loaded" and result["ok"], out
    assert result["inventory"].get("camp_kit") == 1                       # progress from the old build is still there


def test_project_keeps_the_pre_rebrand_save_folder():
    """Saves and settings live in user://, which custom_user_dir_name maps to %APPDATA%/QuantaPreAlpha. It must not change."""
    text = (RUNTIME / "project.godot").read_text(encoding="utf-8")
    assert 'config/custom_user_dir_name="QuantaPreAlpha"' in text and 'config/use_custom_user_dir=true' in text
    assert 'config/name="Kiln"' in text
