"""Runtime tests: these start the real Godot runtime (headless) against real compiled packages.

Covers AC05 (data-only packages), AC06 (rejection before load), AC07 (same runtime, different specs),
AC10/AC11 (domain invariants and save integrity, via the in-engine unit tests) and AC19 (no game-specific code).
"""
import copy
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
    # A GDScript runtime error aborts the test function but the runner still records the case as passed, so the
    # engine's own error line is the signal. Every test method in the file must also have reported a result.
    assert "SCRIPT ERROR" not in out, out[-4000:]
    declared = re.findall(r"^func (test_\w+)\(", (RUNTIME / "tests" / "unit_tests.gd").read_text(encoding="utf-8"), re.M)
    assert sorted(c["name"] for c in report["cases"]) == sorted(declared)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "godot-unit-tests.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def test_licences_mode_writes_the_engine_licence_text(tmp_path):
    """The exporter puts this file in every exported game folder; it must come from the engine itself."""
    godot = str(godot_paths()[1])
    out_file = tmp_path / "godot-licence.txt"
    proc = subprocess.run([godot, "--headless", "--path", str(RUNTIME), "--", "--mode=licences", "--out=" + str(out_file)],
                          shell=False, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, text=True,
                          encoding="utf-8", errors="replace")
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    text = out_file.read_text(encoding="utf-8")
    assert "Godot Engine" in text and "Permission is hereby granted, free of charge" in text and "\r" not in text
    assert len(text) > 10_000          # the engine's own notice plus its third-party components
    bad = subprocess.run([godot, "--headless", "--path", str(RUNTIME), "--", "--mode=licences", "--out=relative.txt"],
                         shell=False, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, text=True,
                         encoding="utf-8", errors="replace")
    assert bad.returncode != 0 and "absolute" in bad.stdout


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


_STORM = {"id": "storm", "event": "timer.completed", "seconds": 600, "condition": {"type": "always"},
          "action": {"type": "fail_session", "message": "The storm caught you."}, "frequency": "once_per_session"}


def test_a_game_with_rules_v2_loads_when_it_declares_runtime_0_1_2(tmp_path, fixtures):
    """3.4: the compiler raises the declared runtime for rules v2 and the runtime accepts the package."""
    from quanta_engine import RULES_RUNTIME_VERSION
    spec = copy.deepcopy(fixtures["afterlight"])
    spec["runtime_version"] = RULES_RUNTIME_VERSION
    spec["rules"].append(dict(_STORM))
    path = compiler.compile_spec(spec, tmp_path / "out")["path"]
    code, result, out = run_runtime("validate", tmp_path, path)
    assert code == 0 and result["ok"], out


def test_rules_v2_behind_an_older_declared_runtime_are_refused(tmp_path, package):
    reseal(package, mutate_game=lambda g: g["rules"].append(dict(_STORM)))
    expect_rejected(tmp_path, package, "package.game_invalid")
    code, result, out = run_runtime("validate", tmp_path, package)
    assert "rules added in runtime 0.1.2" in json.dumps(result), result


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
    # The same save offered to a different game is refused, and that game still plays from a clean state.
    other_dir = tmp_path / "saves" / "other"
    other_dir.mkdir(parents=True)
    shutil.copyfile(save_dir / "save.json", other_dir / "save.json")
    code, third, out = run_runtime("test", tmp_path, packages["showcase_sector_17"], extra=["--save-dir=" + other_dir.as_posix()])
    assert "different game" in third["load_message"], third["load_message"]
    assert code == 0 and third["ok"] and "camp_kit" not in third["inventory"]


def test_a_save_survives_publishing_a_new_version_of_the_game(tmp_path, fixtures):
    """3.7: the next release of the same game carries the progress over (the API keeps one save folder per game)."""
    first_pkg = compiler.compile_spec(copy.deepcopy(fixtures["afterlight"]), tmp_path / "v1")["path"]
    spec = copy.deepcopy(fixtures["afterlight"])
    spec["revision"] += 1
    spec["title"] += " (second version)"
    second_pkg = compiler.compile_spec(spec, tmp_path / "v2")["path"]
    save_dir = tmp_path / "saves" / "game"
    code, first, out = run_runtime("test", tmp_path, first_pkg, extra=["--save-dir=" + save_dir.as_posix()])
    assert code == 0 and first["saved"] is True, out
    code, second, out = run_runtime("test", tmp_path, second_pkg, extra=["--save-dir=" + save_dir.as_posix()])
    assert second["release_id"] != first["release_id"]
    assert code == 0 and second["load_message"] == "Progress carried over from the previous version", second["load_message"]
    assert second["ok"] and second["inventory"] == first["inventory"] and second["event_count"] < first["event_count"], out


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


# ---- improvement plan 2.10 and 2.12: single-goal games and the Kiln Check margin --------------------------------

@pytest.mark.parametrize("genre, biome", [("exploration", "island"), ("scavenging", "industrial")])
def test_a_game_without_quests_ends_on_the_step_that_needs_the_items(tmp_path, genre, biome):
    from quanta_engine import director
    spec = director.build_blueprint("p-goal%s" % genre[:4], "Goal", {"biome": biome, "genre": genre, "seed": 3,
                                                                    "loops": ["gathering", "crafting"]})
    assert [o["type"] for o in spec["objectives"]] == ["use"]
    path = compiler.compile_spec(spec, tmp_path / "pkg")["path"]
    code, result, out = run_runtime("test", tmp_path, path)
    assert result is not None, out
    assert code == 0 and result["ok"] and result["completed"], (result["errors"], out[-2000:])
    assert result["items_found"] > 0                     # the goal could not be met by walking to a marker


def test_a_big_scavenging_game_with_a_patrolling_drone_and_a_turret_is_playable(tmp_path):
    """3.6: the second guard of a 512 m scavenging map is a turret; Kiln Check still wins with margin."""
    from quanta_engine import RULES_RUNTIME_VERSION, director
    spec = director.build_blueprint("p-turret", "Turret", {"biome": "industrial", "genre": "scavenging", "seed": 3,
                                                          "size_m": 512, "loops": ["gathering", "crafting", "combat", "quests"]})
    assets = sorted(e["asset_id"] for e in spec["entities"] if e["kind"] == "npc")
    assert assets == ["builtin.sentry_patrol", "builtin.sentry_turret"] and spec["runtime_version"] == RULES_RUNTIME_VERSION
    path = compiler.compile_spec(spec, tmp_path / "pkg")["path"]
    code, result, out = run_runtime("test", tmp_path, path)
    assert result is not None, out
    assert code == 0 and result["ok"] and result["completed"], (result["errors"], out[-2000:])


def test_a_survival_game_with_hunger_and_cold_is_playable(tmp_path):
    """3.9: food along the way, fires off the route, the cold sooner at dusk; Kiln Check still wins."""
    from quanta_engine import RULES_RUNTIME_VERSION, director
    spec = director.build_blueprint("p-needs", "Needs", {"biome": "forest", "genre": "survival", "seed": 3,
                                                        "lighting": "dusk", "needs": True})
    assert any(m["id"] == "survival" for m in spec["modules"]) and spec["runtime_version"] == RULES_RUNTIME_VERSION
    path = compiler.compile_spec(spec, tmp_path / "pkg")["path"]
    code, result, out = run_runtime("test", tmp_path, path)
    assert result is not None, out
    assert code == 0 and result["ok"] and result["completed"], (result["errors"], out[-2000:])


def test_survival_needs_behind_an_older_declared_runtime_are_refused(tmp_path):
    from quanta_engine import director
    spec = director.build_blueprint("p-needs", "Needs", {"biome": "forest", "genre": "survival", "seed": 3, "needs": True})
    package = compiler.compile_spec(spec, tmp_path / "pkg")["path"]
    reseal(Path(package), mutate_game=lambda g: g.update(runtime_version="0.1.1"))
    code, result, out = run_runtime("validate", tmp_path, package)
    assert "survival needs added in runtime 0.1.2" in json.dumps(result), result


def test_new_hostile_stats_behind_an_older_declared_runtime_are_refused(tmp_path):
    from quanta_engine import director
    spec = director.build_blueprint("p-patrol", "Patrol", {"biome": "forest", "genre": "survival", "seed": 3, "hostile": True})
    package = compiler.compile_spec(spec, tmp_path / "pkg")["path"]
    reseal(Path(package), mutate_game=lambda g: g.update(runtime_version="0.1.1"))
    expect_rejected(tmp_path, package, "package.prefabs")
    code, result, out = run_runtime("validate", tmp_path, package)
    assert "hostile stats added in runtime 0.1.2" in json.dumps(result), result


def test_kiln_check_refuses_a_game_finished_with_seconds_to_spare(tmp_path, packages):
    """RT-12: a scripted run that only just beats the clock is not called playable."""
    package = tmp_path / "pkg"
    shutil.copytree(packages["showcase_last_coast"], package)   # the longest showcase run, with no clock of its own
    first, result, out = run_runtime("test", tmp_path, package)
    assert result is not None and result["ok"], out[-2000:]
    tight = max(60, int(result["sim_seconds"] / 0.85) + 1)       # finishes with about 15% left: under the 25% margin
    assert result["sim_seconds"] > tight * 0.75, "the run is too short for this test"
    reseal(package, mutate_game=lambda g: g["session"].__setitem__(
        "time_limit", {"seconds": tight, "label": "Dark in", "message": "Night fell."}))
    code, result, out = run_runtime("test", tmp_path, package)
    assert result is not None, out
    assert not result["ok"] and not result["failed"], result
    assert any("too little time to spare" in e for e in result["errors"]), result["errors"]
