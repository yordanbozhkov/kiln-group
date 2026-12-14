"""Genre content for the blueprint builder, as data (content/blueprints/*.json).

Each genre table lists its items, recipes, the entities to place and where, the objective chain, rules, and what the
optional gathering and crafting loops add. One biome table holds what differs per biome. Both are checked against
their contracts and against each other when first read, so a broken table fails at start-up with the reason, never
half-way through building a game. director.build_blueprint reads them; nothing here places anything.
"""
from __future__ import annotations

import json
from functools import lru_cache

from . import CONTENT_DIR, catalogue
from .contracts import schema_errors

BLUEPRINT_DIR = CONTENT_DIR / "blueprints"
GENRE_TABLES = ("survival", "gentle", "exploration", "scavenging")


class BlueprintError(ValueError):
    pass


def _read(name: str, contract: str) -> dict:
    path = BLUEPRINT_DIR / ("%s.json" % name)
    data = json.loads(path.read_text(encoding="utf-8"))
    errs = schema_errors(contract, data)
    if errs:
        raise BlueprintError("content/blueprints/%s.json is invalid: %s %s" % (name, errs[0]["path"], errs[0]["message"]))
    return data


@lru_cache(maxsize=1)
def biomes() -> dict[str, dict]:
    return _read("biomes", "blueprint-biomes")["biomes"]


@lru_cache(maxsize=None)
def table(name: str) -> dict:
    data = _read(name, "blueprint")
    if data["id"] != name:
        raise BlueprintError("content/blueprints/%s.json says its id is %s" % (name, data["id"]))
    for biome in biomes():
        _check(name, fill(data, biome_vars(biome)), biome)
    return data


@lru_cache(maxsize=1)
def themes() -> dict[str, dict]:
    """The closed theme list (improvement plan 3.2): {"collect": {...}, "guard": {...}}. Assets must be in the
    catalogue (guards must be hostiles), and no word may name two themes of one kind."""
    data = _read("themes", "blueprint-themes")
    assets = catalogue.assets()
    for kind in ("collect", "guard"):
        seen: dict[str, str] = {}
        for tid, theme in data[kind].items():
            for word in theme["words"]:
                if word in seen:
                    raise BlueprintError("content/blueprints/themes.json: %s names both %s and %s" % (word, seen[word], tid))
                seen[word] = tid
            for asset in theme.get("assets", []) + ([theme["keepsake"]["keep_asset"]] if "keepsake" in theme else []):
                if asset not in assets or (kind == "guard" and "npc" not in assets[asset]["kinds"]):
                    raise BlueprintError("content/blueprints/themes.json: theme %s uses %s, which is not a %s in the catalogue"
                                         % (tid, asset, "hostile" if kind == "guard" else "known asset"))
    return {"collect": data["collect"], "guard": data["guard"]}


def theme_vars(biome: str, theme: dict | None) -> dict[str, str]:
    """The biome's keepsake row, with a chosen collect theme in place of the biome's own keepsake."""
    values = biome_vars(biome)
    chosen = themes()["collect"].get((theme or {}).get("collect", ""))
    if chosen:
        values.update(chosen["keepsake"])
    return values


def biome_vars(biome: str) -> dict[str, str]:
    row = biomes()[biome]["keepsake"]
    return dict(row, wood_lower=row["wood_name"].lower())


def fill(value, values: dict[str, str]):
    """The table with every {placeholder} in its strings replaced (keys and values alike)."""
    if isinstance(value, str):
        return value.format(**values) if "{" in value else value
    if isinstance(value, list):
        return [fill(v, values) for v in value]
    if isinstance(value, dict):
        return {fill(k, values): fill(v, values) for k, v in value.items()}
    return value


def _check(name: str, t: dict, biome: str) -> None:
    """Cross-references a schema cannot see: every item, entity and objective a table names exists, assets are in
    the catalogue, and objectives inserted by a loop go before an objective that is there."""
    where = "content/blueprints/%s.json (%s)" % (name, biome)
    parts = [t] + [t["loops"][k] for k in ("gathering", "crafting") if k in t.get("loops", {})]
    items = {i["id"] for p in parts for i in p.get("items", [])}
    known_assets = set(catalogue.assets()) | {"@wood_asset"}
    entity_ids, objective_ids = set(), {o["id"] for o in t["objectives"]}
    for asset in t.get("guard_assets", []):
        if "npc" not in catalogue.assets().get(asset, {}).get("kinds", []):
            raise BlueprintError("%s: guard asset %s is not a hostile in the catalogue" % (where, asset))
    for p in parts:
        for e in p.get("entities", []):
            for asset in (e["asset"] if isinstance(e["asset"], list) else [e["asset"]]):
                if asset not in known_assets:
                    raise BlueprintError("%s: entity %s uses unknown asset %s" % (where, e["id"], asset))
            if "item" in e and e["item"] not in items:
                raise BlueprintError("%s: entity %s gives unknown item %s" % (where, e["id"], e["item"]))
            if ("count" in e) != ("%02d" in e["id"]):
                raise BlueprintError("%s: entity %s needs both a count and %%02d in its id, or neither" % (where, e["id"]))
            for key in ("requires_item", "bonus_item"):
                if key in e.get("extra", {}) and e["extra"][key] not in items:
                    raise BlueprintError("%s: entity %s needs unknown item %s" % (where, e["id"], e["extra"][key]))
            entity_ids.add(e["id"])
        for r in p.get("recipes", []):
            for io in r["inputs"] + [r["output"]]:
                if io["item_id"] not in items:
                    raise BlueprintError("%s: recipe %s names unknown item %s" % (where, r["id"], io["item_id"]))
        for step in p.get("objectives_before", []):
            if step["before"] not in objective_ids:
                raise BlueprintError("%s: a loop step goes before %s, which is not an objective" % (where, step["before"]))
            objective_ids.add(step["objective"]["id"])
        for eid, item in p.get("requires", {}).items():
            if eid not in entity_ids or item not in items:
                raise BlueprintError("%s: requires %s -> %s names something unknown" % (where, eid, item))
    for o in t["objectives"]:
        known = items if o["type"] in ("collect", "craft") else entity_ids
        if o["target_id"] not in known:
            raise BlueprintError("%s: objective %s targets unknown %s" % (where, o["id"], o["target_id"]))
    if t["goal"] not in objective_ids:
        raise BlueprintError("%s: the goal %s is not an objective" % (where, t["goal"]))
    for g in t["guard_points"]:
        if g not in entity_ids:
            raise BlueprintError("%s: guard point %s is not an entity" % (where, g))


def table_for(genre: str, gentle: bool) -> str:
    """The table a game is built from."""
    if genre == "exploration" and gentle:
        return "gentle"
    if genre not in GENRE_TABLES:
        raise BlueprintError("No content table for genre %s" % genre)
    return genre


def check_all() -> list[str]:
    """Reads every table (raising on the first problem) and returns their ids."""
    biomes()
    return [table(name)["id"] for name in GENRE_TABLES]
