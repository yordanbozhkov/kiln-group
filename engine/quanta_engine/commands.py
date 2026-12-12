"""Typed authoring commands applied as pure functions: (spec, command) -> new spec.

Nothing is mutated in place. The caller validates the result and stores it as a new immutable revision;
a rejected command therefore leaves the project untouched.
"""
from __future__ import annotations

import copy

from .contracts import schema_errors

MUTATING = ("entity.transform", "entity.create", "entity.delete", "world.configure", "module.configure",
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
        refs = [o["id"] for o in out["objectives"] if o["type"] in ("reach", "defeat") and o["target_id"] == p["entity_id"]]
        if refs:
            raise CommandError("entity.referenced", "Entity %s is the target of objective %s; change the objective first"
                               % (p["entity_id"], ", ".join(refs)), "/parameters/entity_id")
        del out["entities"][i]
    elif name == "world.configure":
        out["world"] = copy.deepcopy(p)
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
    return out
