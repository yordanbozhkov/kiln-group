"""Typed authoring commands applied as pure functions: (spec, command) -> new spec.

Nothing is mutated in place. The caller validates the result and stores it as a new immutable revision;
a rejected command therefore leaves the project untouched.
"""
from __future__ import annotations

import copy

from .contracts import schema_errors
from .semantic import required_runtime

MUTATING = ("entity.transform", "entity.create", "entity.delete", "entity.update", "session.configure", "world.configure", "module.configure",
            "module.enable", "module.disable", "rule.create", "rule.delete", "game.describe", "content.replace")


class CommandError(Exception):
    def __init__(self, code: str, message: str, path: str = "", diagnostics: list[dict] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.path = path
        self.diagnostics = diagnostics or []


def validate_command(command: dict) -> None:
    errs = schema_errors("authoring-command", command)
    if errs:
        raise CommandError("command.schema", errs[0]["message"], errs[0]["path"], errs)


def _index(items: list[dict], key: str, value: str) -> int:
    for i, obj in enumerate(items):
        if obj[key] == value:
            return i
    return -1


def summarise(command: dict) -> str:
    name, p = command["command"], command["parameters"]
    if name == "entity.transform":
        return "Moved %s" % p["entity_id"]
    if name == "entity.create":
        return "Added %s %s" % (p["kind"], p["id"])
    if name == "entity.delete":
        return "Deleted %s" % p["entity_id"]
    if name == "entity.update":
        return "Changed %s" % p["id"]
    if name == "session.configure":
        return "Changed the session settings"
    if name == "world.configure":
        return "Updated world settings"
    if name in ("module.configure", "module.enable"):
        return "%s %s module" % ("Configured" if name == "module.configure" else "Enabled", p["id"])
    if name == "module.disable":
        return "Disabled %s module" % p["id"]
    if name == "rule.create":
        return "Added rule %s" % p["id"]
    if name == "rule.delete":
        return "Deleted rule %s" % p["id"]
    if name == "game.describe":
        return "Updated game details"
    if name == "content.replace":
        return "Updated " + ", ".join(sorted(p))
    if name == "revision.restore":
        return "Restored revision %d" % p["revision"]
    return name


_WORLD_WORDS = {"seed": "seed", "size_m": "size", "biome": "biome", "elevation_m": "elevation", "vegetation_density": "vegetation",
                "lighting": "lighting"}
_LIST_WORDS = {"objectives": "objective", "items": "item", "recipes": "recipe", "rules": "rule", "entities": "thing"}


def _short(value: object) -> str:
    text = str(value)
    return text if len(text) <= 24 else text[:23] + "\u2026"


def describe_change(before: dict, after: dict, command: dict) -> str:
    """What one edit changed, for the revision history: names and values, not only the kind of edit. Falls back to
    `summarise` when nothing more exact can be said. At most 200 characters."""
    name, p = command["command"], command["parameters"]
    parts: list[str] = []
    if name == "world.configure":
        parts = ["%s %s to %s" % (_WORLD_WORDS[k], _short(before["world"].get(k)), _short(after["world"].get(k)))
                 for k in _WORLD_WORDS if before["world"].get(k) != after["world"].get(k)]
        text = "World: " + ", ".join(parts) if parts else ""
    elif name == "module.configure":
        old = next((m["config"] for m in before["modules"] if m["id"] == p["id"]), {})
        new = next((m["config"] for m in after["modules"] if m["id"] == p["id"]), {})
        parts = ["%s %s to %s" % (k.replace("_", " "), _short(old.get(k)), _short(new.get(k))) for k in sorted(set(old) | set(new))
                 if old.get(k) != new.get(k)]
        text = "%s: %s" % (p["id"].capitalize(), ", ".join(parts)) if parts else ""
    elif name == "game.describe":
        if before.get("title") != after.get("title"):
            parts.append("title \"%s\" to \"%s\"" % (_short(before.get("title")), _short(after.get("title"))))
        if before.get("description") != after.get("description"):
            parts.append("description edited")
        text = "Game details: " + ", ".join(parts) if parts else ""
    elif name == "content.replace":
        for key in sorted(p):
            word = _LIST_WORDS.get(key, key)
            old = {row["id"]: row for row in before.get(key, [])}
            new = {row["id"]: row for row in after.get(key, [])}
            added, removed = [i for i in new if i not in old], [i for i in old if i not in new]
            changed = [i for i in new if i in old and new[i] != old[i]]
            reordered = not (added or removed or changed) and list(new) != list(old)
            bits = [label + " " + ", ".join(ids[:3]) + (" and %d more" % (len(ids) - 3) if len(ids) > 3 else "")
                    for label, ids in (("added", added), ("removed", removed), ("changed", changed)) if ids]
            if reordered:
                bits.append("order changed")
            if bits:
                parts.append("%ss: %s" % (word.capitalize(), "; ".join(bits)))
        text = ". ".join(parts)
    elif name == "entity.update":
        old = next((e for e in before["entities"] if e["id"] == p["id"]), {})
        keys = sorted(k for k in set(old) | set(p) if k not in ("position", "rotation_deg", "scale") and old.get(k) != p.get(k))
        parts = ["%s %s" % (k.replace("_", " "), ("removed" if k not in p else "set to " + _short(p[k]) if k not in old else
                                                   "%s to %s" % (_short(old[k]), _short(p[k])))) for k in keys]
        text = "%s: %s" % (p["id"], ", ".join(parts)) if parts else ""
    elif name == "session.configure":
        old, new = before["session"].get("time_limit"), p.get("time_limit")
        if old != new:
            parts.append("time limit removed" if new is None else "time limit %d s" % new["seconds"] if old is None
                         else "time limit %d s to %d s" % (old["seconds"], new["seconds"]) if old["seconds"] != new["seconds"]
                         else "time limit wording changed")
        parts += ["%s %s to %s" % (k.replace("_", " "), _short(before["session"].get(k)), _short(p.get(k)))
                  for k in ("max_players", "mode", "friendly_fire") if before["session"].get(k) != p.get(k)]
        text = "Session: " + ", ".join(parts) if parts else ""
    elif name == "entity.transform":
        old = next((e for e in before["entities"] if e["id"] == p["entity_id"]), None)
        text = "Moved %s to %s, %s" % (p["entity_id"], _short(p["position"][0]), _short(p["position"][2])) if old else ""
    else:
        text = ""
    return (text or summarise(command))[:200]


def apply(spec: dict, command: dict) -> dict:
    """Apply a schema-valid mutating command. Raises CommandError for semantic rejections."""
    name, p = command["command"], command["parameters"]
    if name not in MUTATING:
        raise CommandError("command.unsupported", "Command %s cannot be applied here" % name)
    out = copy.deepcopy(spec)
    if name == "entity.transform":
        i = _index(out["entities"], "id", p["entity_id"])
        if i < 0:
            raise CommandError("entity.unknown", "Entity %s does not exist" % p["entity_id"], "/parameters/entity_id")
        out["entities"][i].update(position=p["position"], rotation_deg=p["rotation_deg"], scale=p["scale"])
    elif name == "entity.create":
        if _index(out["entities"], "id", p["id"]) >= 0:
            raise CommandError("entity.exists", "Entity %s already exists" % p["id"], "/parameters/id")
        if len(out["entities"]) >= 10000:
            raise CommandError("entity.limit", "Entity limit reached")
        out["entities"].append(copy.deepcopy(p))
    elif name == "entity.delete":
        i = _index(out["entities"], "id", p["entity_id"])
        if i < 0:
            raise CommandError("entity.unknown", "Entity %s does not exist" % p["entity_id"], "/parameters/entity_id")
        refs = [o["id"] for o in out["objectives"] if o["type"] in ("reach", "defeat", "use") and o["target_id"] == p["entity_id"]]
        if refs:
            raise CommandError("entity.referenced", "Entity %s is the target of objective %s; change the objective first"
                               % (p["entity_id"], ", ".join(refs)), "/parameters/entity_id")
        del out["entities"][i]
    elif name == "entity.update":
        # Changes what a thing is (its lock, use step, cache, pickup, item), not where it is: entity.transform moves it.
        i = _index(out["entities"], "id", p["id"])
        if i < 0:
            raise CommandError("entity.unknown", "Entity %s does not exist" % p["id"], "/parameters/id")
        if out["entities"][i]["kind"] != p["kind"]:
            raise CommandError("entity.kind_change", "Entity %s is a %s; delete it and add a %s instead"
                               % (p["id"], out["entities"][i]["kind"], p["kind"]), "/parameters/kind")
        out["entities"][i] = copy.deepcopy(p)
    elif name == "session.configure":
        out["session"] = copy.deepcopy(p)
    elif name == "world.configure":
        from .director import change_world      # one rule for every world change (ENG-10)
        try:
            out, _moved = change_world(out, p)
        except ValueError as exc:
            raise CommandError("director.placement_failed", "This world has no room for the game's objects: %s" % exc, "/parameters")
    elif name == "module.configure":
        i = _index(out["modules"], "id", p["id"])
        if i < 0:
            raise CommandError("module.not_enabled", "Module %s is not enabled" % p["id"], "/parameters/id")
        out["modules"][i] = copy.deepcopy(p)
    elif name == "module.enable":
        if _index(out["modules"], "id", p["id"]) >= 0:
            raise CommandError("module.already_enabled", "Module %s is already enabled" % p["id"], "/parameters/id")
        out["modules"].append(copy.deepcopy(p))
    elif name == "module.disable":
        i = _index(out["modules"], "id", p["id"])
        if i < 0:
            raise CommandError("module.not_enabled", "Module %s is not enabled" % p["id"], "/parameters/id")
        del out["modules"][i]
    elif name == "rule.create":
        if _index(out["rules"], "id", p["id"]) >= 0:
            raise CommandError("rule.exists", "Rule %s already exists" % p["id"], "/parameters/id")
        out["rules"].append(copy.deepcopy(p))
    elif name == "rule.delete":
        i = _index(out["rules"], "id", p["id"])
        if i < 0:
            raise CommandError("rule.unknown", "Rule %s does not exist" % p["id"], "/parameters/id")
        del out["rules"][i]
    elif name == "game.describe":
        out.update(copy.deepcopy(p))
    elif name == "content.replace":
        for key, value in p.items():
            out[key] = copy.deepcopy(value)
    # A change that starts using newer game data (a tool requirement, a use step, a time limit) raises the runtime
    # version the game declares, so an older player refuses it instead of misreading it. It is never lowered.
    try:
        need = required_runtime(out)
        if tuple(int(x) for x in str(out["runtime_version"]).split(".")) < tuple(int(x) for x in need.split(".")):
            out["runtime_version"] = need
    except (KeyError, TypeError, ValueError, AttributeError):
        pass    # a malformed spec is reported by validation, which runs on the result
    return out
