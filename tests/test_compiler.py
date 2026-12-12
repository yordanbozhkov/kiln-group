"""Compiler and package verification: real manifests and hashes, immutability, tamper rejection (AC05/AC06/AC18)."""
import hashlib
import json
import os
import shutil

import pytest

from quanta_engine import compiler, director
from quanta_engine.canonical import canonical_bytes
from quanta_engine.contracts import schema_errors


@pytest.fixture()
def package(tmp_path, fixtures):
    return compiler.compile_spec(fixtures["afterlight"], tmp_path / "releases")


def rewrite_manifest(path, mutate):
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    mutate(manifest)
    (path / "manifest.json").write_bytes(canonical_bytes(manifest))


def test_manifest_is_real_and_complete(package):
    manifest = package["manifest"]
    assert schema_errors("release-manifest", manifest) == []
    assert {f["path"] for f in manifest["files"]} == set(compiler.ALLOWED_FILES)
    for entry in manifest["files"]:
        data = (package["path"] / entry["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"] and len(data) == entry["bytes"]
    assert package["path"].name == hashlib.sha256((package["path"] / "manifest.json").read_bytes()).hexdigest()
    assert manifest["game_sha256"] == hashlib.sha256((package["path"] / "game.json").read_bytes()).hexdigest()


def test_package_contains_provenance_and_no_code(package):
    assets = json.loads((package["path"] / "assets.json").read_text())["assets"]
    assert assets and all(schema_errors("asset", a) == [] for a in assets)
    assert all(a["license"] and a["author"] and a["source"] for a in assets)
    suffixes = {p.suffix for p in package["path"].rglob("*") if p.is_file()}
    assert suffixes <= {".json", ".bin"}
    for p in package["path"].rglob("*.json"):
        text = p.read_text(encoding="utf-8")
        assert "res://" not in text and ".gd\"" not in text and '"script"' not in text


def test_compile_is_deterministic_and_immutable(tmp_path, fixtures):
    a = compiler.compile_spec(fixtures["afterlight"], tmp_path / "a")
    b = compiler.compile_spec(fixtures["afterlight"], tmp_path / "b")
    assert a["manifest_hash"] == b["manifest_hash"] and a["manifest"]["release_id"] == b["manifest"]["release_id"]
    before = {p.name: p.stat().st_mtime_ns for p in a["path"].rglob("*") if p.is_file()}
    again = compiler.compile_spec(fixtures["afterlight"], tmp_path / "a")           # reuses, never rewrites
    assert again["path"] == a["path"]
    assert before == {p.name: p.stat().st_mtime_ns for p in a["path"].rglob("*") if p.is_file()}
    assert not any((tmp_path / "a" / ".staging").iterdir())


def test_revision_change_produces_distinct_release(tmp_path, fixtures):
    spec2 = dict(fixtures["afterlight"], revision=2)
    a = compiler.compile_spec(fixtures["afterlight"], tmp_path)
    b = compiler.compile_spec(spec2, tmp_path)
    assert a["manifest"]["release_id"] != b["manifest"]["release_id"] and a["path"] != b["path"]
    compiler.verify_package(a["path"])


def test_invalid_spec_is_not_compiled(tmp_path, fixtures):
    spec = json.loads(json.dumps(fixtures["afterlight"]))
    spec["objectives"][0]["quantity"] = 9999
    with pytest.raises(compiler.CompileError) as exc:
        compiler.compile_spec(spec, tmp_path / "releases")
    assert any(d["code"] == "supply.insufficient" for d in exc.value.diagnostics)
    assert not [p for p in (tmp_path / "releases").glob("*") if p.name != ".staging"] if (tmp_path / "releases").exists() else True


def expect(path, code):
    with pytest.raises(compiler.PackageError) as exc:
        compiler.verify_package(path)
    assert exc.value.code == code, exc.value.code


def test_tampered_file_hash_mismatch(package):
    with open(package["path"] / "world" / "terrain.bin", "r+b") as fh:
        fh.write(b"\x00\x00\x01\x02")
    expect(package["path"], "package.hash")


def test_tampered_game_spec(package):
    game = package["path"] / "game.json"
    game.write_bytes(game.read_bytes().replace(b'"Afterlight"', b'"Afterglow!"'))
    expect(package["path"], "package.hash")


def test_extra_and_missing_files(package, tmp_path):
    (package["path"] / "payload.gd").write_text("extends Node")
    expect(package["path"], "package.unlisted_file")
    (package["path"] / "payload.gd").unlink()
    (package["path"] / "world" / "entities.json").unlink()
    expect(package["path"], "package.file_missing")


def test_manifest_path_traversal_and_disallowed_files(package):
    rewrite_manifest(package["path"], lambda m: m["files"].append({"path": "extra.pck", "sha256": "0" * 64, "bytes": 1}))
    expect(package["path"], "package.file_set")


def test_manifest_traversal_blocked_by_schema(package):
    rewrite_manifest(package["path"], lambda m: m["files"][0].update(path="../../outside.json"))
    expect(package["path"], "package.manifest_schema")


def test_unsupported_runtime_version(package):
    rewrite_manifest(package["path"], lambda m: m.update(runtime_version="9.0.0"))
    expect(package["path"], "package.runtime_version")


def test_malformed_and_missing_manifest(package):
    (package["path"] / "manifest.json").write_text("{not json")
    expect(package["path"], "package.manifest_malformed")
    (package["path"] / "manifest.json").unlink()
    expect(package["path"], "package.manifest_missing")


def test_size_mismatch(package):
    with open(package["path"] / "world" / "instances.json", "ab") as fh:
        fh.write(b" ")
    expect(package["path"], "package.size")


def test_symlinked_file_rejected(package, tmp_path):
    target = package["path"] / "diagnostics.json"
    outside = tmp_path / "outside.json"
    shutil.copyfile(target, outside)
    target.unlink()
    try:
        os.symlink(outside, target)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted for this Windows account")
    expect(package["path"], "package.symlink")


def test_all_templates_compile(tmp_path):
    for template in director.TEMPLATES:
        spec = director.build_blueprint("p-" + template["id"], template["name"], dict(template["params"], seed=3))
        out = compiler.compile_spec(spec, tmp_path)
        compiler.verify_package(out["path"])
