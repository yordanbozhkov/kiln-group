"""Offline JSON Schema (draft 2020-12) validation against the contracts in /contracts."""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from . import CONTRACTS_DIR

SCHEMA_NAMES = ("game", "world", "module", "asset", "authoring-command", "release-manifest", "preset", "capability-registry",
                "blueprint", "blueprint-biomes", "blueprint-themes")
_BASE = "https://quanta.invalid/contracts/"


@lru_cache(maxsize=1)
def _registry() -> tuple[Registry, dict[str, dict]]:
    schemas: dict[str, dict] = {}
    resources = []
    for name in SCHEMA_NAMES:
        schema = json.loads((CONTRACTS_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
        schemas[name] = schema
        resource = Resource.from_contents(schema)
        resources.append((schema["$id"], resource))
    # quanta.invalid is an identifier only: every $ref resolves from this in-memory store, never the network.
    return Registry().with_resources(resources), schemas


@lru_cache(maxsize=None)
def validator(name: str) -> Draft202012Validator:
    registry, schemas = _registry()
    Draft202012Validator.check_schema(schemas[name])
    return Draft202012Validator(schemas[name], registry=registry)


def schema(name: str) -> dict:
    return _registry()[1][name]


def schema_errors(name: str, instance: Any, limit: int = 25) -> list[dict]:
    """Return structured schema violations ({code, message, path}); empty list means valid."""
    out = []
    for err in sorted(validator(name).iter_errors(instance), key=lambda e: list(e.absolute_path))[:limit]:
        # Report the most specific sub-error for oneOf/anyOf so messages stay actionable.
        best = err
        while best.context:
            best = min(best.context, key=lambda e: (-len(e.absolute_path), len(e.message)))
        path = "/" + "/".join(str(p) for p in best.absolute_path)
        message = best.message
        if len(message) > 300:
            message = message[:297] + "..."
        out.append({"code": "schema." + str(best.validator), "message": message, "path": path, "severity": "error"})
    return out
