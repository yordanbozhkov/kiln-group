"""Schema contract tests: positive fixtures, negative mutations and runtime contract parity."""
import copy
import json
from pathlib import Path

import pytest

from quanta_engine import CONTRACTS_DIR, REPO_ROOT
from quanta_engine.canonical import CanonicalError, canonical_bytes, canonical_hash, parse_strict
from quanta_engine.contracts import SCHEMA_NAMES, schema_errors, validator


@pytest.mark.parametrize("name", SCHEMA_NAMES)
def test_schemas_are_valid_draft_2020_12(name):
    validator(name)  # raises SchemaError when the contract itself is invalid


@pytest.mark.parametrize("name", ["afterlight", "last_coast", "sector_17"])
def test_game_fixtures_pass(fixtures, name):
    assert schema_errors("game", fixtures[name]) == []


@pytest.mark.parametrize("name", ["afterlight", "last_coast", "sector_17"])
def test_showcase_specs_pass(name):
    spec = json.loads((REPO_ROOT / "content" / "showcases" / f"{name}.json").read_text(encoding="utf-8"))
    assert schema_errors("game", spec) == []


def test_module_and_command_fixtures_pass():
    assert schema_errors("module", json.loads((REPO_ROOT / "fixtures" / "crafting-module.json").read_text())) == []
    assert schema_errors("authoring-command", json.loads((REPO_ROOT / "fixtures" / "transform-command.json").read_text())) == []


@pytest.mark.parametrize("name", ["afterlight", "last_coast", "sector_17"])
def test_unsupported_world_size_rejected(fixtures, name):
    spec = copy.deepcopy(fixtures[name])
    spec["world"]["size_m"] = 1024
    assert schema_errors("game", spec)


@pytest.mark.parametrize("name", ["afterlight", "last_coast", "sector_17"])
def test_unexpected_script_field_rejected(fixtures, name):
    spec = copy.deepcopy(fixtures[name])
    spec["script"] = "OS.execute('calc')"
    assert schema_errors("game", spec)
    spec = copy.deepcopy(fixtures[name])
    spec["entities"][0]["script"] = "res://evil.gd"
    assert schema_errors("game", spec)


def test_unknown_module_and_command_rejected(fixtures):
    spec = copy.deepcopy(fixtures["afterlight"])
    spec["modules"].append({"id": "teleport", "version": "1.0.0", "config": {}})
    assert schema_errors("game", spec)
    cmd = {"command": "os.execute", "command_version": 1, "project_id": "afterlight", "expected_revision": 1,
           "idempotency_key": "example-0001", "parameters": {}}
    assert schema_errors("authoring-command", cmd)


@pytest.mark.parametrize("command,parameters", [
    ("entity.transform", {"entity_id": "tree_01", "position": [0, 0, 0], "rotation_deg": [0, 0, 0]}),          # scale missing
    ("entity.transform", {"entity_id": "tree_01", "position": [0, 0, 0], "rotation_deg": [0, 0, 0], "scale": [0, 1, 1]}),
    ("entity.transform", {"entity_id": "../x", "position": [0, 0, 0], "rotation_deg": [0, 0, 0], "scale": [1, 1, 1]}),
    ("entity.delete", {"entity_id": "tree_01", "extra": True}),
    ("module.disable", {"id": "not_a_module"}),
    ("game.describe", {}),
    ("content.replace", {"entities": []}),
    ("revision.restore", {"revision": 0}),
    ("world.configure", {"seed": 1}),
])
def test_invalid_command_payloads_rejected(command, parameters):
    cmd = {"command": command, "command_version": 1, "project_id": "afterlight", "expected_revision": 1,
           "idempotency_key": "example-0001", "parameters": parameters}
    assert schema_errors("authoring-command", cmd)


@pytest.mark.parametrize("path", ["../game.json", "/etc/passwd", "world/../../x.json", "C:/x.json", "world\\x.json",
                                  "game.json/", ".hidden.json", "a b.json", "world/terrain"])
def test_manifest_rejects_unsafe_paths(path):
    manifest = {"schema_version": "0.1.0", "release_id": "r-x", "project_id": "p", "revision": 1, "runtime_version": "0.1.0",
                "game_sha256": "0" * 64, "files": [{"path": path, "sha256": "0" * 64, "bytes": 1}]}
    assert schema_errors("release-manifest", manifest)


def test_runtime_contract_copies_are_identical():
    for name in ("game.schema.json", "world.schema.json", "release-manifest.schema.json"):
        assert (CONTRACTS_DIR / name).read_bytes() == (REPO_ROOT / "apps" / "game-runtime" / "contracts" / name).read_bytes(), \
            f"{name} drifted; run scripts/sync_contracts.py"


def test_new_game_data_in_the_runtime_project_matches_the_source():
    """Contracts, the capability registry and the gallery presets: one source, byte-identical copies for Godot."""
    import subprocess
    import sys
    proc = subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "sync_contracts.py"), "--check"], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout


def test_canonical_json_rules():
    assert canonical_bytes({"b": 1, "a": [1.0, 2.5, True, None, "é"]}) == '{"a":[1,2.5,true,null,"é"],"b":1}'.encode()
    assert canonical_hash({"x": 4}) == canonical_hash({"x": 4.0})
    for bad in ('{"a": NaN}', '{"a": Infinity}', '{"a": 1, "a": 2}', '{"a": ', "[" * 100 + "]" * 100):
        with pytest.raises(CanonicalError):
            parse_strict(bad)
    with pytest.raises(CanonicalError):
        parse_strict("[" + "1," * 100 + "1]", max_bytes=50)
    with pytest.raises(CanonicalError):
        canonical_bytes({"a": float("inf")})
