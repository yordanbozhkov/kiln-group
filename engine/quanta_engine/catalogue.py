"""Built-in asset catalogue and module registry (trusted, repository-authored data)."""
from __future__ import annotations

import json
from functools import lru_cache

from . import CATALOGUE_VERSION, CONTENT_DIR
from .canonical import canonical_bytes, sha256_hex

_TRIANGLES = {"box": 12, "cylinder": 96, "cone": 48, "sphere": 224}
PREFAB_SHAPES = {"box": 3, "cylinder": 2, "cone": 2, "sphere": 1}  # shape -> size arity


@lru_cache(maxsize=1)
def _raw() -> dict:
    data = json.loads((CONTENT_DIR / "catalogue.json").read_text(encoding="utf-8"))
    if data["catalogue_version"] != CATALOGUE_VERSION:
        raise RuntimeError("catalogue version mismatch")
    return data


@lru_cache(maxsize=1)
def assets() -> dict[str, dict]:
    """id -> {record (asset.schema.json shape), prefab, category, kinds, tags}."""
    data = _raw()
    prov = data["provenance"]
    out = {}
    for a in data["assets"]:
        prefab_bytes = canonical_bytes(a["prefab"])
        record = {
            "id": a["id"], "name": a["name"], "sha256": sha256_hex(prefab_bytes), "format": "builtin",
            "bytes": len(prefab_bytes), "source": prov["source"], "author": prov["author"],
            "license": prov["license"], "allowed_uses": list(prov["allowed_uses"]),
            "triangles": sum(_TRIANGLES[p["shape"]] for p in a["prefab"]["parts"]),
        }
        out[a["id"]] = {"record": record, "prefab": a["prefab"], "category": a["category"],
                        "kinds": a["kinds"], "tags": a["tags"]}
    return out


def worldgen_profile(biome: str) -> dict:
    return _raw()["worldgen"][biome]


def provenance() -> dict:
    return dict(_raw()["provenance"])


def footprint_half_extents(asset_id: str) -> tuple[float, float]:
    fp = assets()[asset_id]["prefab"].get("footprint_m", 0.5)
    if isinstance(fp, list):
        return fp[0] / 2.0, fp[1] / 2.0
    return float(fp), float(fp)


@lru_cache(maxsize=1)
def module_registry() -> dict:
    data = json.loads((CONTENT_DIR / "modules.json").read_text(encoding="utf-8"))
    return {"support": data["support"], "modules": {m["id"]: m for m in data["modules"]}}
