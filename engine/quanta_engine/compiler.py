"""Compiles a validated game spec into an immutable, data-only release package.

Package layout (allowlisted; anything else is rejected by both this module and the runtime):
  manifest.json            release-manifest.schema.json, lists every other file with SHA-256 and size
  game.json                canonical game spec (game_sha256 is the hash of these exact bytes)
  assets.json              provenance records (asset.schema.json) for every referenced catalogue asset
  prefabs.json             primitive definitions of those assets (data only, no scripts or resources)
  diagnostics.json         validation results recorded at compile time
  world/world.json         world metadata, resolved spawn, structures, chunk hashes
  world/terrain.bin        uint16 little-endian height samples
  world/instances.json     generated props
  world/entities.json      authored entities with resolved world positions
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
from pathlib import Path

from . import CANONICAL_ALGORITHM, CATALOGUE_VERSION, GENERATOR_VERSION, RUNTIME_VERSION, SCHEMA_VERSION, runtime_accepts
from . import catalogue
from .canonical import CanonicalError, canonical_bytes, canonical_hash, parse_strict, sha256_hex
from .contracts import schema_errors
from .semantic import INTERACTABLE_KINDS, has_errors, validate_spec, validate_world
from .worldgen import CELL_M, CHUNK_M, HEIGHT_BASE_CM, World, generate_cached as generate

ALLOWED_FILES = {
    "game.json": 2 * 1024 * 1024,
    "assets.json": 1024 * 1024,
    "prefabs.json": 1024 * 1024,
    "diagnostics.json": 1024 * 1024,
    "world/world.json": 2 * 1024 * 1024,
    "world/terrain.bin": 2 * 1024 * 1024,
    "world/instances.json": 16 * 1024 * 1024,
    "world/entities.json": 4 * 1024 * 1024,
}
MAX_PACKAGE_BYTES = 250 * 1024 * 1024
MANIFEST_MAX_BYTES = 256 * 1024


class CompileError(Exception):
    def __init__(self, diagnostics: list[dict]):
        super().__init__("spec has %d blocking diagnostics" % sum(1 for d in diagnostics if d["severity"] == "error"))
        self.diagnostics = diagnostics


class PackageError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def resolve_assets(spec: dict, world: World | None = None) -> tuple[list[dict], dict]:
    """Provenance records and prefab definitions for every asset the package will reference."""
    assets = catalogue.assets()
    used = {e["asset_id"] for e in spec["entities"]}
    if world is not None:
        used |= {p[0] for p in world.props} | {s["asset_id"] for s in world.structures}
    missing = sorted(a for a in used if a not in assets)
    if missing:
        raise CompileError([{"code": "ref.asset", "message": "Unknown asset %s" % m, "path": "/entities", "severity": "error"}
                            for m in missing])
    records = [assets[a]["record"] for a in sorted(used)]
    for rec in records:
        errs = schema_errors("asset", rec)
        if errs:
            raise CompileError(errs)
    return records, {a: assets[a]["prefab"] for a in sorted(used)}


def release_id_for(spec: dict, world: World) -> str:
    digest = canonical_hash({"project": spec["id"], "revision": spec["revision"], "game": canonical_hash(spec),
                             "world": world.world_sha256, "runtime": spec["runtime_version"]})
    return "r-" + digest[:24]


def build_files(spec: dict, world: World, diagnostics: list[dict]) -> dict[str, bytes]:
    """Produce every package file except the manifest."""
    records, prefabs = resolve_assets(spec, world)
    entities = []
    clear: list[tuple[float, float, float]] = []
    for e in spec["entities"]:
        x, y, z = e["position"]
        ground = world.height_m(x, z)
        entities.append({"id": e["id"], "position_cm": [int(round(x * 100)), int(round((ground + y) * 100)), int(round(z * 100))]})
        if e["kind"] in INTERACTABLE_KINDS or e["kind"] == "building":
            hx, hz = catalogue.footprint_half_extents(e["asset_id"])
            clear.append((x, z, max(hx, hz) + 1.2))
    asset_ids = sorted({p[0] for p in world.props})
    index = {a: i for i, a in enumerate(asset_ids)}
    instances, suppressed = [], 0
    for asset_id, x_cm, y_cm, z_cm, rot, scale in world.props:
        if any((x_cm / 100.0 - cx) ** 2 + (z_cm / 100.0 - cz) ** 2 < r * r for cx, cz, r in clear):
            suppressed += 1
            continue
        instances.append([index[asset_id], x_cm, y_cm, z_cm, rot, scale])
    cfg = spec["world"]
    world_doc = {
        "generator_version": GENERATOR_VERSION, "catalogue_version": CATALOGUE_VERSION,
        "seed": cfg["seed"], "size_m": world.size, "biome": cfg["biome"], "lighting": cfg["lighting"],
        "cell_m": CELL_M, "chunk_m": CHUNK_M, "samples": world.n, "height_base_cm": HEIGHT_BASE_CM,
        "water_level_cm": world.water_level_cm, "spawn_cm": list(world.spawn_cm),
        "structures": [{"id": s["id"], "asset_id": s["asset_id"], "position_cm": [s["x_cm"], s["y_cm"], s["z_cm"]],
                        "rot_deg": s["rot_deg"]} for s in world.structures],
        "chunks": world.chunk_hashes, "world_sha256": world.world_sha256,
        "counts": {"props": len(instances), "props_suppressed_near_entities": suppressed,
                   "structures": len(world.structures), "entities": len(entities)},
    }
    diag_doc = {"canonical_algorithm": CANONICAL_ALGORITHM, "diagnostics": diagnostics,
                "errors": sum(1 for d in diagnostics if d["severity"] == "error"),
                "warnings": sum(1 for d in diagnostics if d["severity"] == "warning")}
    return {
        "game.json": canonical_bytes(spec),
        "assets.json": canonical_bytes({"catalogue_version": CATALOGUE_VERSION, "assets": records}),
        "prefabs.json": canonical_bytes({"prefabs": prefabs}),
        "diagnostics.json": canonical_bytes(diag_doc),
        "world/world.json": canonical_bytes(world_doc),
        "world/terrain.bin": world.terrain_bytes(),
        "world/instances.json": canonical_bytes({"assets": asset_ids, "instances": instances}),
        "world/entities.json": canonical_bytes({"entities": entities}),
    }


def build_manifest(spec: dict, release_id: str, files: dict[str, bytes]) -> dict:
    manifest = {
        "schema_version": SCHEMA_VERSION, "release_id": release_id, "project_id": spec["id"],
        "revision": spec["revision"], "runtime_version": spec["runtime_version"],
        "game_sha256": sha256_hex(files["game.json"]),
        "files": [{"path": p, "sha256": sha256_hex(files[p]), "bytes": len(files[p])} for p in sorted(files)],
    }
    errs = schema_errors("release-manifest", manifest)
    if errs:
        raise CompileError(errs)
    return manifest


def write_package(root: Path, manifest: dict, files: dict[str, bytes]) -> tuple[Path, str]:
    """Atomically materialise the package at root/<manifest sha256>. Existing identical packages are reused.

    A folder that is there but fails verification (a damaged disk, a half-copied backup) is moved aside to
    root/.quarantine and built again, instead of blocking every later build of the same content. When two compiles
    of the same content race, the second finds the first one's verified folder and uses it."""
    root = root.resolve()
    manifest_bytes = canonical_bytes(manifest)
    manifest_hash = sha256_hex(manifest_bytes)
    final = root / manifest_hash
    if final.exists():
        try:
            verify_package(final)       # immutable: never rewrite, only confirm integrity
            return final, manifest_hash
        except PackageError:
            quarantine(root, final)
    staging = root / ".staging" / secrets.token_hex(8)
    staging.mkdir(parents=True)
    try:
        for rel, data in files.items():
            if rel not in ALLOWED_FILES or len(data) > ALLOWED_FILES[rel]:
                raise PackageError("package.file", "file %s is not allowed or too large" % rel)
            target = staging / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
        with open(staging / "manifest.json", "wb") as fh:
            fh.write(manifest_bytes)
            fh.flush()
            os.fsync(fh.fileno())
        verify_package(staging)
        try:
            os.replace(staging, final)
        except OSError:
            if not final.is_dir():
                raise
            verify_package(final)       # another compile of the same content got there first
            shutil.rmtree(staging, ignore_errors=True)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return final, manifest_hash


def quarantine(root: Path, folder: Path) -> Path:
    """Move a package folder that failed verification out of the way, keeping it for a look later."""
    aside = root / ".quarantine" / ("%s-%s" % (folder.name, secrets.token_hex(4)))
    aside.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(folder, aside)
    except OSError as exc:
        raise PackageError("package.in_use", "A damaged package folder could not be moved aside (%s). Close any Kiln game "
                           "window that uses it and try again." % exc.__class__.__name__)
    return aside


def compile_spec(spec: dict, root: Path) -> dict:
    """One-shot compile used by seeding, tests and draft previews. Raises CompileError on blocking diagnostics."""
    diags = validate_spec(spec)
    if has_errors(diags):
        raise CompileError(diags)
    world = generate(spec["world"])
    diags = diags + validate_world(spec, world)
    if has_errors(diags):
        raise CompileError(diags)
    files = build_files(spec, world, diags)
    manifest = build_manifest(spec, release_id_for(spec, world), files)
    path, manifest_hash = write_package(root, manifest, files)
    return {"path": path, "manifest": manifest, "manifest_hash": manifest_hash, "diagnostics": diags,
            "world_sha256": world.world_sha256}


def _safe_join(root: Path, rel: str) -> Path:
    if rel not in ALLOWED_FILES:
        raise PackageError("package.path", "path %r is not on the package allowlist" % rel)
    candidate = root / rel
    # Reject symlinks/junctions anywhere on the way and anything that resolves outside the package root.
    probe = candidate
    while probe != root:
        if probe.is_symlink() or (hasattr(probe, "is_junction") and probe.is_junction()):
            raise PackageError("package.symlink", "symlinks are not allowed in packages")
        probe = probe.parent
    resolved = candidate.resolve()
    if root not in resolved.parents:
        raise PackageError("package.traversal", "path escapes the package root")
    return resolved


def verify_package(path: Path) -> dict:
    """Validate manifest schema, allowlist, containment, sizes, hashes and the embedded game spec."""
    root = Path(path).resolve()
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise PackageError("package.manifest_missing", "manifest.json not found")
    raw = manifest_path.read_bytes()
    if len(raw) > MANIFEST_MAX_BYTES:
        raise PackageError("package.manifest_size", "manifest.json is too large")
    try:
        manifest = parse_strict(raw)
    except CanonicalError as exc:
        raise PackageError("package.manifest_malformed", str(exc)) from exc
    errs = schema_errors("release-manifest", manifest)
    if errs:
        raise PackageError("package.manifest_schema", errs[0]["message"])
    if not runtime_accepts(manifest["runtime_version"]):
        raise PackageError("package.runtime_version", "package targets runtime %s, this build is %s"
                           % (manifest["runtime_version"], RUNTIME_VERSION))
    listed = [f["path"] for f in manifest["files"]]
    if len(set(listed)) != len(listed):
        raise PackageError("package.duplicate_path", "manifest lists a path twice")
    if set(listed) != set(ALLOWED_FILES):
        raise PackageError("package.file_set", "manifest must list exactly the allowlisted package files")
    on_disk = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() or p.is_symlink()}
    extra = on_disk - set(listed) - {"manifest.json"}
    if extra:
        raise PackageError("package.unlisted_file", "unlisted file in package: %s" % sorted(extra)[0])
    total = 0
    for entry in manifest["files"]:
        target = _safe_join(root, entry["path"])
        if not target.is_file():
            raise PackageError("package.file_missing", "missing file %s" % entry["path"])
        size = target.stat().st_size
        total += size
        if size != entry["bytes"] or size > ALLOWED_FILES[entry["path"]] or total > MAX_PACKAGE_BYTES:
            raise PackageError("package.size", "size mismatch or limit exceeded for %s" % entry["path"])
        if sha256_hex(target.read_bytes()) != entry["sha256"]:
            raise PackageError("package.hash", "hash mismatch for %s" % entry["path"])
    game_bytes = (root / "game.json").read_bytes()
    if sha256_hex(game_bytes) != manifest["game_sha256"]:
        raise PackageError("package.game_hash", "game_sha256 does not match game.json")
    try:
        spec = parse_strict(game_bytes)
    except CanonicalError as exc:
        raise PackageError("package.game_malformed", str(exc)) from exc
    diags = validate_spec(spec)
    if has_errors(diags):
        first = next(d for d in diags if d["severity"] == "error")
        raise PackageError("package.game_invalid", first["message"])
    if spec["id"] != manifest["project_id"] or spec["revision"] != manifest["revision"]:
        raise PackageError("package.identity", "manifest identity does not match game.json")
    return manifest


def read_package_json(path: Path, rel: str) -> dict:
    return json.loads(_safe_join(Path(path).resolve(), rel).read_bytes().decode("utf-8"))
