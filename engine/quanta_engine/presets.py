"""Presets and the capability registry (docs/kiln/specs/01_presets_and_capability_registry.md).

A preset is an engine-neutral record of the New game choices. The capability registry (content/capabilities.json)
says, per engine, whether each choice can be generated today and how it maps into the game contracts. Both are
repository data, validated against their contracts when loaded. Nothing here hard-codes a status: an option that is
not in the registry is unavailable, never ready.
"""
from __future__ import annotations

import copy
import json
import re
from functools import lru_cache

from . import CONTENT_DIR, catalogue
from .canonical import canonical_hash
from .contracts import schema_errors

DEFAULT_ENGINE = "godot"
# Severity order: higher blocks more. The overall result is the worst status found.
SEVERITY = {"ready": 0, "preview": 1, "coming": 2, "unavailable": 3}
STATUS_LABELS = {"ready": "Ready", "preview": "Preview", "coming": "Coming", "unavailable": "Not in this engine"}
UNKNOWN_NOTE = "Not in the capability registry"
BLOCKED_MESSAGE = "Remove or change the choices marked Coming to build this game."


def blocked_reason(blocking: list[dict]) -> str | None:
    """What to do about a blocked set of choices, worded from the statuses that block it."""
    marks = [STATUS_LABELS[s] for s in ("coming", "unavailable") if any(c["status"] == s for c in blocking)]
    if not marks:
        return None
    return "Remove or change the choices marked %s to build this game." % " or ".join(marks)
# The order the New game screen shows the dimensions in, and whether one or several values are chosen.
DIMENSIONS = (
    {"id": "camera", "label": "Camera", "multiple": False},
    {"id": "genre", "label": "Genre", "multiple": False},
    {"id": "loop", "label": "Game loops", "multiple": True, "max": 6},
    {"id": "art_style", "label": "Art style", "multiple": False},
    {"id": "time_of_day", "label": "Time of day", "multiple": False},
    {"id": "weather", "label": "Weather", "multiple": False},
    {"id": "biome", "label": "Biome", "multiple": False},
    {"id": "world_size", "label": "World size", "multiple": False},
    {"id": "structure", "label": "Structure", "multiple": False},
    {"id": "player_mode", "label": "Players", "multiple": False},
    {"id": "platform", "label": "Platforms", "multiple": True},
)
# maps_to keys that become blueprint parameters. Every maps_to entry is also checked against the built game.
_PARAM_FOR = {"world.biome": "biome", "world.size_m": "size_m", "world.lighting": "lighting", "game.genre": "genre"}
_TAG_RANK = {"launch": 0, "preview": 1, "coming": 2, "v2": 3}
MAX_WISHES = 24


class PresetError(Exception):
    """A preset or registry problem with a stable code, safe to show to the builder."""

    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details or {}


# ---- loading ------------------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def registry() -> dict:
    data = json.loads((CONTENT_DIR / "capabilities.json").read_text(encoding="utf-8"))
    errors = schema_errors("capability-registry", data)
    if errors:
        raise RuntimeError("content/capabilities.json is invalid: %s %s" % (errors[0]["path"], errors[0]["message"]))
    seen: set[tuple[str, str]] = set()
    known_modules = catalogue.module_registry()["modules"]
    for cap in data["capabilities"]:
        key = (cap["dimension"], cap["value"])
        if key in seen:
            raise RuntimeError("content/capabilities.json lists %s.%s twice" % key)
        seen.add(key)
        for engine, support in cap["support"].items():
            wanted = list(support.get("requires_modules", []))
            if "module" in support.get("maps_to", {}):
                wanted.append(support["maps_to"]["module"])
            unknown = [m for m in wanted if m not in known_modules]
            if unknown and engine == DEFAULT_ENGINE:
                raise RuntimeError("content/capabilities.json: %s.%s names unknown module %s" % (key + (unknown[0],)))
    return data


def registry_version() -> str:
    return registry()["registry_version"]


def engine_of(preset: dict) -> str:
    """The engine a preset is checked against. Version 1 always builds on Godot; null means not chosen yet."""
    return preset.get("engine") or DEFAULT_ENGINE


def _index() -> dict[tuple[str, str], dict]:
    return {(c["dimension"], c["value"]): c for c in registry()["capabilities"]}


def registry_view(engine: str = DEFAULT_ENGINE) -> dict:
    """The registry for one engine, shaped for clients. maps_to is left out: only the compiler uses it."""
    reg = registry()
    if engine not in reg["engines"]:
        raise PresetError("engine.unknown", "No such engine: %s" % engine)
    options = []
    for cap in reg["capabilities"]:
        support = cap["support"].get(engine, {"status": "unavailable"})
        options.append({"dimension": cap["dimension"], "value": cap["value"], "label": cap["label"],
                        "description": cap.get("description", ""), "status": support["status"],
                        "note": support.get("note"), "requires_modules": list(support.get("requires_modules", [])),
                        "module": support.get("maps_to", {}).get("module"),
                        "ready_on": sorted(e for e, s in cap["support"].items() if e != engine and s.get("status") == "ready")})
    view = {"schema_version": reg["schema_version"], "registry_version": reg["registry_version"], "engine": engine,
            "engines": reg["engines"], "status_labels": STATUS_LABELS, "dimensions": list(DIMENSIONS),
            "defaults": blank_preset(), "options": options}
    view["etag"] = canonical_hash(view)[:32]
    return view


def preset_errors(preset: object) -> list[dict]:
    """Schema violations ({code, message, path}); an empty list means the preset is well formed."""
    return schema_errors("preset", preset)


@lru_cache(maxsize=1)
def _gallery() -> tuple[dict, ...]:
    out = []
    for path in sorted((CONTENT_DIR / "presets").glob("*.json")):
        preset = json.loads(path.read_text(encoding="utf-8"))
        errors = preset_errors(preset)
        if errors:
            raise RuntimeError("content/presets/%s is invalid: %s %s" % (path.name, errors[0]["path"], errors[0]["message"]))
        if preset["preset_id"] != path.stem or preset["origin"] != "kiln_gallery":
            raise RuntimeError("content/presets/%s must be a kiln_gallery preset named after its file" % path.name)
        out.append(preset)
    out.sort(key=lambda p: (min((_TAG_RANK.get(t, 9) for t in p.get("tags", [])), default=9), p.get("title", p["preset_id"])))
    return tuple(out)


def gallery() -> list[dict]:
    """Kiln's curated presets: launch first, then preview, coming and later versions."""
    return copy.deepcopy(list(_gallery()))


def gallery_preset(preset_id: str) -> dict | None:
    return next((copy.deepcopy(p) for p in _gallery() if p["preset_id"] == preset_id), None)


def blank_preset() -> dict:
    """The New game defaults (spec 02): first person; survival with gathering, crafting and quests; low-poly at dusk,
    clear; a small open forest; single player; Windows."""
    return {"schema_version": 1, "preset_id": "blank", "preset_version": "1.0.0", "origin": "blank",
            "camera": "first_person", "genre": "survival", "loops": ["gathering", "crafting", "quests"],
            "art_style": "low_poly", "mood": {"time_of_day": "dusk", "weather": "clear"},
            "world": {"biome": "forest", "size": "small", "structure": "open"},
            "players": {"mode": "single"}, "platforms": ["windows"], "engine": DEFAULT_ENGINE}


# ---- the capability check ------------------------------------------------------------------------------------

def preset_choices(preset: dict) -> list[tuple[str, str]]:
    """Flatten a preset into (dimension, value) pairs, in the order the New game screen shows them."""
    out = [("camera", preset["camera"]), ("genre", preset["genre"])]
    out += [("loop", v) for v in preset["loops"]]
    out += [("art_style", preset["art_style"]),
            ("time_of_day", preset["mood"]["time_of_day"]), ("weather", preset["mood"]["weather"]),
            ("biome", preset["world"]["biome"]), ("world_size", preset["world"]["size"]),
            ("structure", preset["world"]["structure"]), ("player_mode", preset["players"]["mode"])]
    out += [("platform", v) for v in preset["platforms"]]
    return out


def check(preset: dict, engine: str | None = None) -> dict:
    """Look every choice up in the registry. `overall` is the worst status; generation needs ready or preview."""
    engine = engine or engine_of(preset)
    index = _index()
    choices = []
    for dimension, value in preset_choices(preset):
        cap = index.get((dimension, value))
        if cap is None:
            # Unknown values are treated as unavailable, never as ready.
            choices.append({"dimension": dimension, "value": value, "label": value, "status": "unavailable",
                            "note": UNKNOWN_NOTE, "alternatives": []})
            continue
        support = cap["support"].get(engine, {"status": "unavailable"})
        alternatives = sorted(e for e, s in cap["support"].items() if e != engine and s.get("status") == "ready")
        choices.append({"dimension": dimension, "value": value, "label": cap["label"], "status": support["status"],
                        "note": support.get("note"), "alternatives": alternatives})
    overall = max((c["status"] for c in choices), key=SEVERITY.__getitem__)
    blocking = [c for c in choices if SEVERITY[c["status"]] >= SEVERITY["coming"]]
    return {"engine": engine, "registry_version": registry_version(), "overall": overall,
            "overall_label": STATUS_LABELS[overall], "can_generate": SEVERITY[overall] <= SEVERITY["preview"],
            "choices": choices, "blocking": blocking, "reason": blocked_reason(blocking),
            "limits": [c for c in choices if c["status"] == "preview"]}


def clean_wishes(wishes: object, engine: str = DEFAULT_ENGINE) -> list[dict]:
    """Coming choices the builder asked for. Each must be a registry option that is `coming` on this engine."""
    if not isinstance(wishes, list) or len(wishes) > MAX_WISHES:
        raise PresetError("wishes.invalid", "Wishes must be a list of at most %d choices" % MAX_WISHES)
    index, out, seen = _index(), [], set()
    for wish in wishes:
        if not isinstance(wish, dict) or set(wish) - {"dimension", "value"} or \
                not isinstance(wish.get("dimension"), str) or not isinstance(wish.get("value"), str):
            raise PresetError("wishes.invalid", "Each wish needs a dimension and a value")
        key = (wish["dimension"], wish["value"])
        cap = index.get(key)
        status = cap["support"].get(engine, {}).get("status") if cap else None
        if status != "coming":
            raise PresetError("wishes.invalid", "%s.%s is not a choice marked Coming" % key)
        if key not in seen:
            seen.add(key)
            out.append({"dimension": key[0], "value": key[1], "label": cap["label"]})
    return out


# ---- from preset to blueprint parameters ------------------------------------------------------------------------

def _module_closure(wanted: list[str]) -> list[str]:
    """The modules and everything they depend on (module.schema dependency rules), in registry order."""
    modules = catalogue.module_registry()["modules"]
    need: set[str] = set()
    stack = list(wanted)
    while stack:
        mid = stack.pop()
        if mid in need:
            continue
        need.add(mid)
        stack.extend(dep["id"] for dep in modules[mid]["dependencies"])
    return [mid for mid in modules if mid in need]


def compile_params(preset: dict, engine: str | None = None) -> dict:
    """Apply every choice's maps_to and requires_modules. Returns blueprint parameters (`params`), the modules the
    built game must enable (`modules`) and the contract fields it must end up with (`expect`).

    Raises PresetError("preset.blocked") when the check does not allow generation."""
    engine = engine or engine_of(preset)
    result = check(preset, engine)
    if not result["can_generate"]:
        raise PresetError("preset.blocked", result["reason"] or BLOCKED_MESSAGE, {"check": result, "blocking": result["blocking"]})
    index = _index()
    params: dict = {"loops": list(preset["loops"])}
    wanted: list[str] = []
    expect: dict[str, object] = {}
    for dimension, value in preset_choices(preset):
        support = index[(dimension, value)]["support"][engine]
        wanted += support.get("requires_modules", [])
        for key, mapped in support.get("maps_to", {}).items():
            if key == "module":
                wanted.append(mapped)
                continue
            if key in expect and expect[key] != mapped:
                raise PresetError("preset.conflict", "Two choices set %s to different values" % key)
            expect[key] = mapped
            if key in _PARAM_FOR:
                params[_PARAM_FOR[key]] = mapped
    missing = [name for name in ("biome", "genre") if name not in params]
    if missing:
        raise PresetError("registry.incomplete", "The registry has no mapping for the chosen %s" % missing[0])
    return {"engine": engine, "params": params, "modules": _module_closure(wanted), "expect": expect, "check": result}


def _lookup(spec: dict, dotted: str):
    root, *rest = dotted.split(".")
    node: object = spec if root == "game" else spec.get(root)
    for part in rest:
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def unmet(spec: dict, compiled: dict) -> list[str]:
    """What a built game spec fails to honour from the registry mapping. An empty list means every chosen option's
    maps_to field and required module is really in the game."""
    problems = []
    for key, mapped in compiled["expect"].items():
        actual = _lookup(spec, key)
        if actual != mapped:
            problems.append("%s is %r, expected %r" % (key, actual, mapped))
    enabled = {m["id"] for m in spec["modules"]}
    problems += ["module %s is not enabled" % mid for mid in compiled["modules"] if mid not in enabled]
    return problems


def drift(spec: dict, preset: dict, engine: str | None = None) -> list[dict]:
    """Where a game, as it stands now, differs from its New game choices (after edits in the studios or by the
    Director). Each entry names the choice, what it was, and what the game has now with that option's status."""
    engine = engine or engine_of(preset)
    try:
        compiled = compile_params(preset, engine)
    except PresetError:
        return []                      # the registry has moved on since this preset was made; nothing to compare
    index = _index()
    enabled = {m["id"] for m in spec["modules"]}
    labels = {d["id"]: d["label"] for d in DIMENSIONS}
    out = []

    def fields(support: dict) -> dict:
        return {k: v for k, v in support.get("maps_to", {}).items() if k != "module"}

    def option(cap: dict) -> dict:
        support = cap["support"].get(engine, {"status": "unavailable"})
        return {"value": cap["value"], "label": cap["label"], "status": support["status"], "note": support.get("note")}

    for dimension, value in preset_choices(preset):
        cap = index[(dimension, value)]
        support = cap["support"][engine]
        mapped = fields(support)
        if dimension == "loop":
            module = support.get("maps_to", {}).get("module")
            if module and module not in enabled:
                out.append({"dimension": dimension, "dimension_label": labels[dimension], "change": "removed",
                            "chosen": option(cap), "now": None})
            continue
        if not mapped or all(_lookup(spec, k) == v for k, v in mapped.items()):
            continue
        current = next((c for c in registry()["capabilities"] if c["dimension"] == dimension and fields(c["support"].get(engine, {}))
                        and all(_lookup(spec, k) == v for k, v in fields(c["support"][engine]).items())), None)
        out.append({"dimension": dimension, "dimension_label": labels[dimension], "change": "changed",
                    "chosen": option(cap), "now": option(current) if current else None})
    for cap in registry()["capabilities"]:
        support = cap["support"].get(engine, {})
        module = support.get("maps_to", {}).get("module")
        if cap["dimension"] == "loop" and cap["value"] not in preset["loops"] and module in enabled and module not in compiled["modules"] \
                and module != "objectives":
            out.append({"dimension": "loop", "dimension_label": labels["loop"], "change": "added", "chosen": None, "now": option(cap)})
    return out


# ---- from a first description to a starting preset -----------------------------------------------------------

_SETTERS = {"genre": lambda p, v: p.__setitem__("genre", v), "biome": lambda p, v: p["world"].__setitem__("biome", v),
            "world_size": lambda p, v: p["world"].__setitem__("size", v),
            "time_of_day": lambda p, v: p["mood"].__setitem__("time_of_day", v)}
_STARTING_LOOPS = {"survival": ["gathering", "crafting", "quests"], "exploration": ["quests"], "scavenging": ["quests"]}


def asked_fields(interpreted: list[dict]) -> set[str]:
    """The parameters a description really asked for, for `match`. A value filled in as a default is not a request,
    with one exception: the setting and the kind of game go together, so when the words fix one of them the usual
    partner for it (a scavenging game for an industrial yard) steers the match too. Daylight never does."""
    asked = {i["field"] for i in interpreted if i.get("source") != "default"}
    if asked & {"biome", "genre"}:
        asked |= {"biome", "genre"}
    return asked


def match(params: dict, engine: str = DEFAULT_ENGINE, asked: set[str] | None = None) -> dict:
    """The starting point for a typed description: the buildable gallery preset with the same genre and biome, or
    the blank preset adjusted to what the description fixed. `params` are interpreted blueprint parameters.

    `asked` names the parameters the description really asked for. A value the interpreter filled in as a default
    (daylight, the usual biome for a genre) is not a request and never steers the match. Without `asked`, every
    parameter counts, as before."""
    wanted = blank_preset()
    known = []
    for cap in registry()["capabilities"]:
        support = cap["support"].get(engine, {})
        if support.get("status") not in ("ready", "preview") or cap["dimension"] not in _SETTERS:
            continue
        for key, mapped in support.get("maps_to", {}).items():
            if key in _PARAM_FOR and params.get(_PARAM_FOR[key]) == mapped and (asked is None or _PARAM_FOR[key] in asked):
                _SETTERS[cap["dimension"]](wanted, cap["value"])
                known.append(cap["dimension"])
    if "genre" in known:
        wanted["loops"] = list(_STARTING_LOOPS.get(wanted["genre"], wanted["loops"]))
    if params.get("hostile") and "combat" not in wanted["loops"]:
        wanted["loops"].insert(len(wanted["loops"]) - 1, "combat")
    gentle = bool(params.get("gentle")) and wanted["genre"] == "exploration"
    if gentle:                              # the gentle walk: gathering and quests, nothing to craft or fight
        wanted["loops"] = ["gathering", "quests"]
    if not {"genre", "biome"} & set(known):
        return {"matched": "blank", "preset": blank_preset(), "known": []}

    def score(preset: dict) -> int:
        return (2 * (preset["mood"]["time_of_day"] == wanted["mood"]["time_of_day"] and "time_of_day" in known)
                + 2 * (preset["world"]["size"] == wanted["world"]["size"] and "world_size" in known)
                + (("combat" in preset["loops"]) == bool(params.get("hostile"))))
    same = [p for p in gallery() if p["genre"] == wanted["genre"] and p["world"]["biome"] == wanted["world"]["biome"]
            and check(p, engine)["can_generate"]
            and not (params.get("peaceful") and "combat" in p["loops"])        # "no enemies" never lands on a combat preset
            and not (params.get("hostile") and "combat" not in p["loops"])     # "with enemies" never lands on a game without
            and not (gentle and set(p["loops"]) != set(wanted["loops"]))]
    if same and {"genre", "biome"} <= set(known):
        best = max(same, key=score)
        # A gallery preset is only "the match" when it does not contradict anything the description fixed.
        if all(dict(preset_choices(best)).get(d) == dict(preset_choices(wanted)).get(d) for d in known):
            return {"matched": "gallery", "preset": best, "known": sorted(set(known))}
    wanted.update(preset_id="custom")
    return {"matched": "adjusted", "preset": wanted, "known": sorted(set(known))}


# ---- saved presets ---------------------------------------------------------------------------------------------

def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].strip("-")


def as_saved(preset: dict, title: str, preset_id: str) -> dict:
    """A builder's own copy of a set of choices. Gallery-only fields (cover, showcase, tags) are dropped."""
    out = {k: copy.deepcopy(v) for k, v in preset.items() if k not in ("cover", "showcase_id", "tags", "pitch")}
    out.update(preset_id=preset_id, preset_version="1.0.0", origin="builder_saved", title=title)
    return out


def summary(preset: dict) -> str:
    """One line describing the choices, built from registry labels."""
    index = _index()

    def label(dimension: str, value: str) -> str:
        cap = index.get((dimension, value))
        return cap["label"] if cap else value
    return "%s %s, %s, %s, %s" % (label("biome", preset["world"]["biome"]), label("genre", preset["genre"]).lower(),
                                  label("camera", preset["camera"]).lower(),
                                  label("time_of_day", preset["mood"]["time_of_day"]).lower(),
                                  label("world_size", preset["world"]["size"]).lower())
