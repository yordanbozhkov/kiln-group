"""Kiln Director (formerly Game Director): deterministic local development provider.

This is NOT a general-purpose AI. It matches documented keywords, fills a blueprint from parameterised
templates and reports everything it could not interpret. Unsupported or conflicting requests produce
explicit diagnostics or a required choice, never an invented implementation.
"""
from __future__ import annotations

import re

from . import CATALOGUE_VERSION, GENERATOR_VERSION, RUNTIME_VERSION, SCHEMA_VERSION
from . import catalogue
from .canonical import canonical_hash
from .worldgen import Rng, World, generate_cached

PROVIDER = {"id": "local-deterministic", "label": "Deterministic development provider", "ai": False,
            "cost_per_job": 0, "note": "Keyword and template matching only. No model is called."}

BIOMES = {
    "forest": ["forest", "woods", "woodland", "pine", "wilderness", "grove"],
    "island": ["island", "coast", "coastal", "beach", "shore", "ocean", "sea", "tropical", "atoll"],
    "industrial": ["industrial", "factory", "facility", "warehouse", "sector", "refinery", "depot", "plant", "yard"],
}
GENRES = {
    "survival": ["survival", "survive", "craft", "crafting", "camp", "gather"],
    "exploration": ["exploration", "explore", "expedition", "rescue", "signal", "discover", "search"],
    "scavenging": ["scavenging", "scavenge", "loot", "salvage", "supplies", "extract", "extraction"],
}
LIGHTING = {
    "dusk": ["dusk", "sunset", "evening", "twilight", "golden hour"],
    "overcast": ["overcast", "cloudy", "fog", "foggy", "misty", "gloomy", "grey", "gray"],
    "day": ["day", "daytime", "sunny", "noon", "morning", "bright"],
}
MODIFIERS = {
    "size_512": ["large", "huge", "big", "vast", "512"],
    "size_256": ["small", "compact", "256"],
    "dense": ["dense", "thick", "lush", "overgrown"],
    "sparse": ["sparse", "barren", "open", "bare"],
    "hilly": ["hilly", "hills", "mountain", "mountainous", "rugged", "steep"],
    "flat": ["flat", "level", "plain"],
    "hostile": ["enemy", "enemies", "hostile", "hostiles", "drone", "drones", "sentry", "guard", "guards", "combat", "fight"],
}
UNSUPPORTED = [
    (["multiplayer", "co-op", "coop", "pvp", "online", "battle royale", "lan"], "Multiplayer isn't supported yet. Games are single-player and offline."),
    (["vehicle", "vehicles", "car", "cars", "driving", "racing", "race", "boat", "boats", "ship", "ships", "plane", "planes", "helicopter"], "Vehicles and racing aren't supported yet."),
    (["gun", "guns", "shooter", "rifle", "firearm", "firearms", "shooting", "bow", "bows", "rifles", "pistol", "pistols", "ranged"], "Ranged weapons aren't supported yet. Combat is basic melee only."),
    (["building", "base building", "construction", "build a base", "shelter placement"], "Construction isn't supported yet (planned module)."),
    (["hunger", "thirst", "temperature", "stamina", "starve"], "Survival needs (hunger, thirst) aren't supported yet (planned module)."),
    (["quest", "quests", "dialogue", "story", "conversation", "companions"], "Quests with dialogue aren't supported yet. Objectives are collect, craft, reach and defeat."),
    (["magic", "spell", "spells", "wizard"], "Magic systems aren't supported yet."),
    (["zombie", "zombies", "monster", "monsters", "animals", "wildlife", "dragon"], "Only one hostile type (sentry drone, experimental) is available."),
    (["night", "midnight", "dark"], "Night lighting isn't supported yet. Day, overcast and dusk are available."),
    (["rain", "rainy", "snow", "snowy", "snowstorm", "storm", "stormy", "thunderstorm", "blizzard", "weather"], "Weather isn't supported yet."),
    (["voxel", "destructible", "destruction", "mining", "mine", "dig", "terraform"], "Destructible or voxel terrain isn't supported yet."),
    (["economy", "trading", "trade", "trader", "shop", "shops", "money", "currency", "merchant"], "Economy and trading aren't supported yet."),
    (["third person", "third-person"], "Third-person view isn't supported yet. Games are first-person."),
    (["rpg", "leveling", "skills", "skill tree", "xp"], "RPG progression isn't supported yet."),
    (["desert", "arctic", "city", "space", "underwater", "cave", "dungeon", "swamp", "jungle"], "That biome isn't supported yet. Choose forest, island or industrial."),
    (["swim", "swimming", "fly", "flying", "climb", "climbing", "glide", "gliding"], "Swimming, flying and climbing aren't supported yet."),
]
MODULE_DEFAULTS = {"movement": {"walk_speed": 4.5, "sprint_speed": 7.5, "jump_height": 1.1}, "interaction": {"range_m": 3},
                   "attributes": {"max_health": 100}, "inventory": {"capacity_kg": 30}, "combat": {"damage": 12}}
DEFAULT_BIOME_FOR_GENRE = {"survival": "forest", "exploration": "island", "scavenging": "industrial"}
DEFAULT_GENRE_FOR_BIOME = {v: k for k, v in DEFAULT_BIOME_FOR_GENRE.items()}

TEMPLATES = [
    {"id": "forest-survival", "name": "Forest survival", "genre": "survival", "biome": "forest",
     "summary": "Gather wood, stone and fibre, craft a camp kit and reach the clearing.",
     "params": {"biome": "forest", "genre": "survival"}},
    {"id": "island-exploration", "name": "Island exploration", "genre": "exploration", "biome": "island",
     "summary": "Recover signal components across an island, then reach the tower and the rescue point.",
     "params": {"biome": "island", "genre": "exploration"}},
    {"id": "industrial-scavenging", "name": "Industrial scavenging", "genre": "scavenging", "biome": "industrial",
     "summary": "Recover supplies and an access card from a guarded yard, then reach the exit.",
     "params": {"biome": "industrial", "genre": "scavenging", "hostile": True}},
]


def _words(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9\- ]+", " ", text.lower()) + " "


def _edit_words(text: str) -> str:
    """Like _words, but keeps decimal points inside numbers ("1.5") so edit values are read exactly."""
    return " " + re.sub(r"[^a-z0-9\-. ]+|\.(?!\d)|(?<!\d)\.", " ", text.lower()) + " "


def _find(haystack: str, terms: list[str]) -> str | None:
    for term in terms:
        if re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(term), haystack):
            return term
    return None


def interpret(prompt: str, choices: dict | None = None) -> dict:
    """Map a prompt to blueprint parameters. Returns status ok | choice_required with full transparency."""
    choices = choices or {}
    text = _words(prompt[:2000])
    interpreted, unsupported, needed = [], [], []
    params: dict = {}
    for field, table in (("biome", BIOMES), ("genre", GENRES), ("lighting", LIGHTING)):
        hits = [(value, term) for value, terms in table.items() if (term := _find(text, terms))]
        chosen = choices.get(field)
        if chosen in table:
            params[field] = chosen
            interpreted.append({"field": field, "value": chosen, "source": "choice", "matched": None})
        elif len(hits) == 1:
            params[field] = hits[0][0]
            interpreted.append({"field": field, "value": hits[0][0], "source": "keyword", "matched": hits[0][1]})
        elif len(hits) > 1:
            needed.append({"field": field, "options": [h[0] for h in hits],
                           "reason": "The description mentions more than one %s (%s). Choose one."
                                     % (field, ", ".join(h[1] for h in hits))})
    for terms, message in UNSUPPORTED:
        term = _find(text, terms)
        if term:
            unsupported.append({"term": term, "message": message})
    if "biome" not in params and "genre" not in params and not any(c["field"] in ("biome", "genre") for c in needed):
        needed.append({"field": "template", "options": [t["id"] for t in TEMPLATES],
                       "reason": "Nothing in the description matched a supported biome or game type. Choose a template to start from."})
        template = next((t for t in TEMPLATES if t["id"] == choices.get("template")), None)
        if template:
            needed.pop()
            params.update(template["params"])
            interpreted.append({"field": "template", "value": template["id"], "source": "choice", "matched": None})
    if needed:
        return {"status": "choice_required", "provider": PROVIDER, "interpreted": interpreted,
                "unsupported": unsupported, "choices": needed, "params": params}
    if "biome" not in params:
        params["biome"] = DEFAULT_BIOME_FOR_GENRE[params["genre"]]
        interpreted.append({"field": "biome", "value": params["biome"], "source": "default", "matched": None})
    if "genre" not in params:
        params["genre"] = DEFAULT_GENRE_FOR_BIOME[params["biome"]]
        interpreted.append({"field": "genre", "value": params["genre"], "source": "default", "matched": None})
    if "lighting" not in params:
        params["lighting"] = "day"
        interpreted.append({"field": "lighting", "value": "day", "source": "default", "matched": None})
    mods = {key: _find(text, terms) for key, terms in MODIFIERS.items()}
    if mods["size_512"] and not mods["size_256"]:
        params["size_m"] = 512
        interpreted.append({"field": "size_m", "value": 512, "source": "keyword", "matched": mods["size_512"]})
    if mods["dense"] and not mods["sparse"]:
        params["vegetation_density"] = 0.85
        interpreted.append({"field": "vegetation_density", "value": 0.85, "source": "keyword", "matched": mods["dense"]})
    elif mods["sparse"] and not mods["dense"]:
        params["vegetation_density"] = 0.2
        interpreted.append({"field": "vegetation_density", "value": 0.2, "source": "keyword", "matched": mods["sparse"]})
    if mods["hilly"] and not mods["flat"]:
        params["elevation_m"] = 22
        interpreted.append({"field": "elevation_m", "value": 22, "source": "keyword", "matched": mods["hilly"]})
    elif mods["flat"] and not mods["hilly"]:
        params["elevation_m"] = 4
        interpreted.append({"field": "elevation_m", "value": 4, "source": "keyword", "matched": mods["flat"]})
    if mods["hostile"] or params.get("hostile"):
        params["hostile"] = True
        interpreted.append({"field": "hostile", "value": "sentry drone (experimental)", "source": "keyword" if mods["hostile"] else "template",
                            "matched": mods["hostile"]})
    params["seed"] = int(canonical_hash({"prompt": prompt.strip().lower(), "choices": choices})[:7], 16)
    return {"status": "ok", "provider": PROVIDER, "interpreted": interpreted, "unsupported": unsupported,
            "choices": [], "params": params}


def with_preset(prompt: str, params: dict, interpretation: dict) -> dict:
    """Read a first description next to New game choices. The choices are fixed: the description may only add what
    they leave open (terrain and vegetation), and anything in it that disagrees with a choice is listed as a
    conflict, never applied silently. `params` are the blueprint parameters compiled from the preset."""
    text = _words(prompt[:2000])
    conflicts = []

    def conflict(field: str, mentioned: str, matched: str, kept: object) -> None:
        conflicts.append({"field": field, "mentioned": mentioned, "matched": matched, "kept": kept,
                          "message": "The description mentions %s, but your choices say %s. The game uses your choices."
                                     % (matched, str(kept).replace("_", " "))})
    for field, table in (("biome", BIOMES), ("lighting", LIGHTING)):
        for value, terms in table.items():
            term = _find(text, terms)
            if term and value != params.get(field):
                conflict(field, value, term, params.get(field))
    for value, terms in GENRES.items():
        term = _find(text, terms[:2])                      # only the genre's own name, not its everyday verbs
        if term and value != params["genre"]:
            conflict("genre", value, term, params["genre"])
    size = int(params.get("size_m", 256))
    big, small = _find(text, MODIFIERS["size_512"]), _find(text, MODIFIERS["size_256"])
    if big and not small and size != 512:
        conflict("size_m", "512", big, "%d m" % size)
    elif small and not big and size != 256:
        conflict("size_m", "256", small, "%d m" % size)
    hostile = _find(text, MODIFIERS["hostile"])
    if hostile and "combat" not in (params.get("loops") or []):
        conflict("loops", "combat", hostile, "no combat")
    added = {k: v for k, v in interpretation.get("params", {}).items() if k in ("vegetation_density", "elevation_m")}
    return {"status": "ok", "provider": interpretation["provider"],
            "interpreted": [i for i in interpretation.get("interpreted", []) if i["field"] in added],
            "unsupported": interpretation.get("unsupported", []), "conflicts": conflicts, "choices": [],
            "params": added, **({"fallback": interpretation["fallback"]} if "fallback" in interpretation else {})}


# ---- blueprint construction ---------------------------------------------------------------------------

_WOOD_ASSET = {"forest": "builtin.tree_pine", "island": "builtin.palm", "industrial": "builtin.log_pile"}
_DEFAULTS = {
    "forest": {"elevation_m": 12, "vegetation_density": 0.6},
    "island": {"elevation_m": 12, "vegetation_density": 0.45},
    "industrial": {"elevation_m": 2, "vegetation_density": 0.35},
}


def _module(mid: str, config: dict | None = None) -> dict:
    return {"id": mid, "version": "1.0.0", "config": config or {}}


def _item(item_id: str, name: str, weight: float, tags: list[str], max_stack: int = 50) -> dict:
    return {"id": item_id, "name": name, "max_stack": max_stack, "weight_kg": weight, "tags": tags}


class _Placer:
    """Chooses reachable, dry, unobstructed positions at requested distances from spawn."""

    def __init__(self, world: World, seed: int):
        self.world = world
        self.rng = Rng(seed, 911)
        self.taken: list[tuple[float, float]] = []
        self.sx, self.sz = world.spawn_cm[0] / 100.0, world.spawn_cm[2] / 100.0

    def _ok(self, x: float, z: float, spacing: float) -> bool:
        w = self.world
        if not w.in_bounds(x, z, 6.0) or w.inside_structure(x, z, 2.0):
            return False
        water = w.water_m()
        if water is not None and w.height_m(x, z) < water + 0.6:
            return False
        if abs(w.height_m(x + 1, z) - w.height_m(x - 1, z)) > 1.0 or abs(w.height_m(x, z + 1) - w.height_m(x, z - 1)) > 1.0:
            return False
        if any((x - tx) ** 2 + (z - tz) ** 2 < spacing * spacing for tx, tz in self.taken):
            return False
        i, j = w.vertex(x, z)
        return bool(w.reachable()[j * w.n + i])

    def place(self, min_d: float, max_d: float, spacing: float = 5.0) -> list[float]:
        import math
        for attempt in range(600):
            widen = 1.0 + attempt / 200.0
            d = min_d + self.rng.unit() * (max_d * widen - min_d)
            turn = self.rng.unit()
            # cos/sin via a rational parameterisation keeps placement independent of libm rounding
            t = turn * 4.0
            quadrant, f = int(t) % 4, t - int(t)
            c, s = (1 - f * f) / (1 + f * f), 2 * f / (1 + f * f)
            for _ in range(quadrant):
                c, s = -s, c
            x = float(round(self.sx + d * c))
            z = float(round(self.sz + d * s))
            if self._ok(x, z, spacing):
                self.taken.append((x, z))
                return [x, 0, z]
        raise ValueError("could not find a reachable placement %s-%sm from spawn" % (min_d, max_d))


def _entity(eid: str, asset: str, kind: str, pos: list[float], item: str | None = None, qty: int | None = None,
            rot: int = 0) -> dict:
    e = {"id": eid, "asset_id": asset, "kind": kind, "position": pos, "rotation_deg": [0, rot, 0], "scale": [1, 1, 1]}
    if item is not None:
        e["item_id"], e["quantity"] = item, qty
    return e


# The one goal a game keeps when the builder leaves the quests loop out.
_GOAL = {"survival": "craft_camp", "exploration": "reach_rescue", "scavenging": "reach_exit"}


def build_blueprint(project_id: str, title: str, params: dict, description: str = "") -> dict:
    """Build a complete, valid game spec for the given parameters (deterministic for identical input).

    `params["loops"]` is set only by the New game choices (a preset). It lists the game loops the builder picked:
    gathering and crafting add their module, world content, a recipe and quest steps; combat adds the sentry;
    without quests the game keeps a single goal. Without `loops` each genre gets its standard set, exactly as before.
    """
    biome, genre = params["biome"], params["genre"]
    loops = None if params.get("loops") is None else set(params["loops"])
    size = int(params.get("size_m", 256))
    seed = int(params.get("seed", 1)) % 2147483647
    world_cfg = {
        "seed": seed, "generator_version": GENERATOR_VERSION, "catalogue_version": CATALOGUE_VERSION,
        "size_m": size, "biome": biome,
        "elevation_m": params.get("elevation_m", _DEFAULTS[biome]["elevation_m"]),
        "vegetation_density": params.get("vegetation_density", _DEFAULTS[biome]["vegetation_density"]),
        "lighting": params.get("lighting", "day"), "spawn": [0, 0, 0],
    }
    world = generate_cached(world_cfg)
    placer = _Placer(world, seed)
    far = 0.34 * size
    modules = [_module("movement", {"walk_speed": 4.5, "sprint_speed": 7.5, "jump_height": 1.1}),
               _module("interaction", {"range_m": 3}), _module("inventory", {"capacity_kg": 30}),
               _module("objectives"), _module("rules")]
    items, recipes, entities, objectives, rules = [], [], [], [], []
    hostile = bool(params.get("hostile")) if loops is None else "combat" in loops
    extra_gathering = loops is not None and "gathering" in loops and genre != "survival"   # survival always gathers
    extra_crafting = loops is not None and "crafting" in loops and genre != "survival"

    def before(objective_id: str, new: dict) -> None:
        objectives.insert(next(i for i, o in enumerate(objectives) if o["id"] == objective_id), new)

    if genre == "survival":
        modules += [_module("gathering"), _module("crafting"), _module("attributes", {"max_health": 100})]
        items = [_item("wood", "Wood", 0.5, ["resource"]), _item("stone", "Stone", 0.8, ["resource"]),
                 _item("fiber", "Plant fibre", 0.1, ["resource"]), _item("stone_axe", "Stone axe", 1.2, ["tool"], 1),
                 _item("camp_kit", "Camp kit", 4.0, ["crafted"], 1)]
        recipes = [
            {"id": "stone_axe_recipe", "inputs": [{"item_id": "wood", "quantity": 2}, {"item_id": "stone", "quantity": 2},
                                                  {"item_id": "fiber", "quantity": 1}], "output": {"item_id": "stone_axe", "quantity": 1}},
            {"id": "camp_kit_recipe", "inputs": [{"item_id": "wood", "quantity": 5}, {"item_id": "stone", "quantity": 3},
                                                 {"item_id": "fiber", "quantity": 3}], "output": {"item_id": "camp_kit", "quantity": 1}},
        ]
        for n in range(5):
            entities.append(_entity("wood_%02d" % (n + 1), _WOOD_ASSET[biome], "resource", placer.place(9 + n * 6, 22 + n * 9), "wood", 4))
        for n in range(4):
            entities.append(_entity("stone_%02d" % (n + 1), "builtin.rock", "resource", placer.place(14 + n * 8, 30 + n * 10), "stone", 3))
        for n in range(4):
            entities.append(_entity("fiber_%02d" % (n + 1), "builtin.bush", "resource", placer.place(10 + n * 7, 26 + n * 10), "fiber", 2))
        entities.append(_entity("campsite", "builtin.marker", "marker", placer.place(far * 0.55, far * 0.8, 10)))
        objectives = [
            {"id": "gather_wood", "type": "collect", "target_id": "wood", "quantity": 7, "label": "Gather wood"},
            {"id": "gather_stone", "type": "collect", "target_id": "stone", "quantity": 5, "label": "Gather stone"},
            {"id": "gather_fiber", "type": "collect", "target_id": "fiber", "quantity": 4, "label": "Gather plant fibre"},
            {"id": "craft_axe", "type": "craft", "target_id": "stone_axe", "quantity": 1, "label": "Craft a stone axe"},
            {"id": "craft_camp", "type": "craft", "target_id": "camp_kit", "quantity": 1, "label": "Craft a camp kit"},
            {"id": "reach_campsite", "type": "reach", "target_id": "campsite", "quantity": 1, "label": "Carry the kit to the clearing"},
        ]
        rules = [
            {"id": "camp_ready", "event": "crafting.completed", "condition": {"type": "item_quantity_at_least", "target_id": "camp_kit", "quantity": 1},
             "action": {"type": "notify", "message": "Camp kit ready. Follow the beacon to the clearing."}, "frequency": "once_per_session"},
        ]
    elif genre == "exploration":
        items = [_item("signal_part", "Signal component", 1.5, ["component"], 10)]
        for n in range(4):
            entities.append(_entity("part_%02d" % (n + 1), "builtin.signal_part", "loot",
                                    placer.place(16 + n * far * 0.18, 30 + n * far * 0.24, 12), "signal_part", 1))
        entities.append(_entity("signal_tower", "builtin.beacon_tower", "marker", placer.place(far * 0.45, far * 0.7, 12)))
        entities.append(_entity("rescue_point", "builtin.marker", "marker", placer.place(far * 0.7, far * 0.95, 14)))
        objectives = [
            {"id": "collect_parts", "type": "collect", "target_id": "signal_part", "quantity": 4, "label": "Recover signal components"},
            {"id": "reach_tower", "type": "reach", "target_id": "signal_tower", "quantity": 1, "label": "Bring them to the signal tower"},
            {"id": "reach_rescue", "type": "reach", "target_id": "rescue_point", "quantity": 1, "label": "Reach the rescue point"},
        ]
        rules = [
            {"id": "parts_found", "event": "item.collected", "condition": {"type": "item_quantity_at_least", "target_id": "signal_part", "quantity": 4},
             "action": {"type": "notify", "message": "All components recovered. Head for the signal tower."}, "frequency": "once_per_session"},
            {"id": "signal_sent", "event": "objective.completed", "condition": {"type": "objective_is", "target_id": "reach_tower"},
             "action": {"type": "notify", "message": "Signal sent. Rescue is inbound at the marked point."}, "frequency": "once_per_session"},
        ]
        if extra_gathering:
            modules.append(_module("gathering"))
            items.append(_item("wood", "Wood", 0.5, ["resource"]))
            for n in range(3):
                entities.append(_entity("wood_%02d" % (n + 1), _WOOD_ASSET[biome], "resource", placer.place(10 + n * 7, 24 + n * 9), "wood", 2))
            before("reach_tower", {"id": "gather_wood", "type": "collect", "target_id": "wood", "quantity": 4, "label": "Gather wood for the signal mast"})
        if extra_crafting:
            modules.append(_module("crafting"))
            items.append(_item("signal_array", "Signal array", 5.0, ["crafted"], 1))
            inputs = [{"item_id": "signal_part", "quantity": 4}] + ([{"item_id": "wood", "quantity": 2}] if extra_gathering else [])
            recipes.append({"id": "signal_array_recipe", "inputs": inputs, "output": {"item_id": "signal_array", "quantity": 1}})
            before("reach_tower", {"id": "craft_array", "type": "craft", "target_id": "signal_array", "quantity": 1, "label": "Assemble the signal array"})
            next(o for o in objectives if o["id"] == "reach_tower")["label"] = "Carry the array to the signal tower"
    else:  # scavenging
        modules += [_module("attributes", {"max_health": 100})]
        items = [_item("supplies", "Supplies", 1.0, ["resource"]), _item("access_card", "Access card", 0.1, ["key"], 1)]
        crate_assets = ["builtin.loot", "builtin.crate", "builtin.barrel"]
        for n in range(5):
            entities.append(_entity("cache_%02d" % (n + 1), crate_assets[n % 3], "loot",
                                    placer.place(12 + n * far * 0.12, 26 + n * far * 0.17, 8), "supplies", 2))
        entities.append(_entity("card_locker", "builtin.loot", "loot", placer.place(far * 0.45, far * 0.7, 10), "access_card", 1))
        entities.append(_entity("exit_gate", "builtin.marker", "marker", placer.place(far * 0.7, far * 0.95, 14)))
        objectives = [
            {"id": "recover_supplies", "type": "collect", "target_id": "supplies", "quantity": 6, "label": "Recover supplies"},
            {"id": "find_card", "type": "collect", "target_id": "access_card", "quantity": 1, "label": "Find the access card"},
            {"id": "reach_exit", "type": "reach", "target_id": "exit_gate", "quantity": 1, "label": "Reach the exit gate"},
        ]
        rules = [
            {"id": "card_found", "event": "item.collected", "condition": {"type": "item_quantity_at_least", "target_id": "access_card", "quantity": 1},
             "action": {"type": "notify", "message": "Access card acquired. The exit gate is marked."}, "frequency": "once_per_session"},
        ]
        if extra_gathering:
            modules.append(_module("gathering"))
            items.append(_item("scrap", "Scrap metal", 0.6, ["resource"]))
            for n in range(3):
                entities.append(_entity("scrap_%02d" % (n + 1), "builtin.resource", "resource", placer.place(10 + n * 7, 24 + n * 9), "scrap", 2))
            before("find_card", {"id": "gather_scrap", "type": "collect", "target_id": "scrap", "quantity": 4, "label": "Salvage scrap metal"})
        if extra_crafting:
            modules.append(_module("crafting"))
            items.append(_item("pry_bar", "Pry bar", 1.5, ["tool"], 1))
            inputs = [{"item_id": "supplies", "quantity": 2}] + ([{"item_id": "scrap", "quantity": 2}] if extra_gathering else [])
            recipes.append({"id": "pry_bar_recipe", "inputs": inputs, "output": {"item_id": "pry_bar", "quantity": 1}})
            before("find_card", {"id": "craft_pry_bar", "type": "craft", "target_id": "pry_bar", "quantity": 1, "label": "Craft a pry bar for the locker"})
    if hostile:
        if not any(m["id"] == "attributes" for m in modules):
            modules.append(_module("attributes", {"max_health": 100}))
        modules += [_module("combat", {"damage": 12}), _module("npc")]
        guard_near = next((e for e in entities if e["id"] in ("card_locker", "signal_tower", "campsite")), entities[-1])
        gx, gz = guard_near["position"][0], guard_near["position"][2]
        spot = None
        for dx, dz in ((5, 3), (-5, 3), (4, -5), (-4, -5), (7, 0), (0, 7), (-7, 0), (0, -7)):
            if placer._ok(gx + dx, gz + dz, 3.0):
                spot = [gx + dx, 0, gz + dz]
                placer.taken.append((gx + dx, gz + dz))
                break
        entities.append(_entity("sentry_01", "builtin.sentry", "npc", spot or placer.place(far * 0.4, far * 0.6, 6)))
        if loops is not None:
            objectives.insert(len(objectives) - 1, {"id": "defeat_sentry", "type": "defeat", "target_id": "sentry_01", "quantity": 1,
                                                    "label": "Disable the sentry drone"})
    if loops is not None and "quests" not in loops:
        # No quest list: the game keeps its one goal. Rules that announce other steps go with them.
        objectives = [o for o in objectives if o["id"] == _GOAL[genre]]
        rules = [r for r in rules if r["condition"]["type"] != "objective_is" or r["condition"].get("target_id") == _GOAL[genre]]
    spec = {
        "schema_version": SCHEMA_VERSION, "id": project_id, "revision": 1, "runtime_version": RUNTIME_VERSION,
        "title": title[:100], "genre": genre, "description": description[:2000],
        "world": world_cfg, "session": {"max_players": 1, "mode": "offline", "friendly_fire": False},
        "modules": modules, "items": items, "recipes": recipes, "entities": entities,
        "objectives": objectives, "rules": rules,
    }
    return spec


def relayout(spec: dict, world_cfg: dict) -> dict:
    """Re-place every authored entity on a different generated world, keeping each one's distance band from
    spawn. Items, recipes, objectives, rules and module settings are untouched. Deterministic for identical input."""
    import copy
    import math
    world = generate_cached(world_cfg)
    placer = _Placer(world, int(world_cfg["seed"]))
    scale = world_cfg["size_m"] / spec["world"]["size_m"]
    ox, oz = spec["world"]["spawn"][0], spec["world"]["spawn"][2]
    limit = 0.46 * world_cfg["size_m"]
    out = copy.deepcopy(spec)
    out["world"] = copy.deepcopy(world_cfg)
    for e in out["entities"]:
        d = math.hypot(e["position"][0] - ox, e["position"][2] - oz) * scale
        lo = min(max(6.0, d - 8.0), limit - 20.0)
        hi = min(max(lo + 10.0, d + 12.0), limit)
        e["position"] = placer.place(lo, hi, 10.0 if e["kind"] == "marker" else 5.0)
    return out


def default_title(params: dict) -> str:
    return "%s %s" % (params["biome"].capitalize(), params["genre"])


# ---- project edit proposals (Kiln Director command tools) ----------------------------------------------

_NUM = r"(-?\d+(?:\.\d+)?)(?![\w.])"           # a whole number token: "1e9" or "1.2.3" is not read as 1
SUPPORTED_EDITS = [
    "set walk speed to 5", "set sprint speed to 9", "set jump height to 1.5", "set inventory capacity to 40",
    "set health to 150", "set interaction range to 4", "set damage to 20", "make it dusk / day / overcast",
    "set vegetation density to 0.8", "more trees / fewer trees", "set elevation to 20", "new seed / set seed to 1234",
    "set world size to 512", "move <entity id> to X, Z", "add a crate / barrel / rock / tree at X, Z",
    "delete <entity id>", "rename the game to <title>", "disable <module> / enable crafting",
]


def _module_cfg(spec: dict, mid: str) -> dict | None:
    return next((m for m in spec["modules"] if m["id"] == mid), None)


def propose_edit(spec: dict, text: str) -> dict:
    """Translate one supported instruction into typed authoring commands. Never applies anything."""
    raw = text.strip()[:500]
    t = _edit_words(raw)
    commands: list[dict] = []
    changes: list[dict] = []

    def module_number(mid: str, key: str, value: float, label: str, lo: float, hi: float) -> dict | None:
        m = _module_cfg(spec, mid)
        if m is None:
            return {"status": "unsupported", "message": "The %s module is not enabled in this game." % mid}
        if not (lo <= value <= hi):
            return {"status": "unsupported", "message": "%s must be between %s and %s." % (label, lo, hi)}
        cfg = dict(m["config"])
        changes.append({"label": label, "before": cfg.get(key), "after": value})
        cfg[key] = value
        commands.append({"command": "module.configure", "parameters": {"id": mid, "version": m["version"], "config": cfg}})
        return None

    def world_change(key: str, value, label: str) -> None:
        cfg = dict(spec["world"])
        changes.append({"label": label, "before": cfg[key], "after": value})
        cfg[key] = value
        commands.append({"command": "world.configure", "parameters": cfg})

    numeric = [
        (r"walk(?:ing)? speed (?:to |= ?)?" + _NUM, "movement", "walk_speed", "Walk speed (m/s)", 0.5, 12),
        (r"(?:sprint|run(?:ning)?) speed (?:to |= ?)?" + _NUM, "movement", "sprint_speed", "Sprint speed (m/s)", 0.5, 20),
        (r"jump height (?:to |= ?)?" + _NUM, "movement", "jump_height", "Jump height (m)", 0.1, 4),
        (r"(?:inventory )?capacity (?:to |= ?)?" + _NUM, "inventory", "capacity_kg", "Inventory capacity (kg)", 1, 500),
        (r"(?:max )?health (?:to |= ?)?" + _NUM, "attributes", "max_health", "Maximum health", 1, 10000),
        (r"(?:interaction |interact )?(?:range|reach) (?:to |= ?)?" + _NUM, "interaction", "range_m", "Interaction range (m)", 0.5, 5),
        (r"damage (?:to |= ?)?" + _NUM, "combat", "damage", "Attack damage", 0, 1000),
    ]
    for pattern, mid, key, label, lo, hi in numeric:
        m = re.search(pattern, t)
        if m:
            err = module_number(mid, key, float(m.group(1)), label, lo, hi)
            if err:
                return err
            break
    if not commands:
        m = re.search(r"(?:vegetation |tree )?density (?:to |= ?)?" + _NUM, t)
        if m and 0 <= float(m.group(1)) <= 1:
            world_change("vegetation_density", float(m.group(1)), "Vegetation density")
        elif re.search(r"\b(more|denser|thicker) (trees|vegetation|plants|forest)\b", t):
            world_change("vegetation_density", round(min(1.0, spec["world"]["vegetation_density"] + 0.2), 2), "Vegetation density")
        elif re.search(r"\b(fewer|less|sparser) (trees|vegetation|plants)\b", t):
            world_change("vegetation_density", round(max(0.0, spec["world"]["vegetation_density"] - 0.2), 2), "Vegetation density")
        elif (m := re.search(r"elevation (?:to |= ?)?" + _NUM, t)) and 0 <= float(m.group(1)) <= 100:
            world_change("elevation_m", float(m.group(1)), "Elevation (m)")
        elif (m := re.search(r"seed (?:to |= ?)?(\d{1,10})", t)) and int(m.group(1)) <= 2147483647:
            world_change("seed", int(m.group(1)), "World seed")
        elif re.search(r"\b(new|different|another|reroll|randomi[sz]e) (seed|world|map|terrain)\b", t):
            world_change("seed", int(canonical_hash({"s": spec["world"]["seed"], "r": spec["revision"]})[:7], 16), "World seed")
        elif (m := re.search(r"(?:world |map )?size (?:to |= ?)?(256|512)", t)):
            world_change("size_m", int(m.group(1)), "World size (m)")
        else:
            for value, terms in LIGHTING.items():
                if re.search(r"\b(make it|lighting|light|time of day|set)\b", t) and _find(t, terms):
                    world_change("lighting", value, "Lighting")
                    break
    if not commands:
        ids = {e["id"]: e for e in spec["entities"]}
        m = re.search(r"\bmove ([a-z][a-z0-9_.-]*) to " + _NUM + r"[ ,]+" + _NUM, raw.lower())
        if m:
            e = ids.get(m.group(1))
            if e is None:
                return {"status": "unsupported", "message": "No entity named %s exists in this project." % m.group(1)}
            pos = [float(m.group(2)), e["position"][1], float(m.group(3))]
            changes.append({"label": "Position of %s (x, z)" % e["id"], "before": [e["position"][0], e["position"][2]], "after": [pos[0], pos[2]]})
            commands.append({"command": "entity.transform", "parameters": {"entity_id": e["id"], "position": pos,
                                                                           "rotation_deg": e["rotation_deg"], "scale": e["scale"]}})
        elif (m := re.search(r"\b(?:delete|remove) ([a-z][a-z0-9_.-]*)\s*$", raw.lower())):
            if m.group(1) not in ids:
                return {"status": "unsupported", "message": "No entity named %s exists in this project." % m.group(1)}
            changes.append({"label": "Entity %s" % m.group(1), "before": "present", "after": "deleted"})
            commands.append({"command": "entity.delete", "parameters": {"entity_id": m.group(1)}})
        elif (m := re.search(r"\badd (?:a |an )?([a-z ]+?) at " + _NUM + r"[ ,]+" + _NUM, raw.lower())):
            wanted = m.group(1).strip()
            match = next((a for a, meta in catalogue.assets().items()
                          if "prop" in meta["kinds"] and (wanted in meta["record"]["name"].lower() or wanted in meta["tags"]
                                                          or wanted == a.split(".")[1].replace("_", " "))), None)
            if match is None:
                return {"status": "unsupported", "message": "No placeable prop matches '%s'. Open Asset Studio to browse the catalogue." % wanted}
            n = 1
            while "%s_%02d" % (match.split(".")[1], n) in ids:
                n += 1
            new_id = "%s_%02d" % (match.split(".")[1], n)
            changes.append({"label": "New prop %s" % new_id, "before": None, "after": [float(m.group(2)), float(m.group(3))]})
            commands.append({"command": "entity.create", "parameters": {
                "id": new_id, "asset_id": match, "kind": "prop", "position": [float(m.group(2)), 0, float(m.group(3))],
                "rotation_deg": [0, 0, 0], "scale": [1, 1, 1]}})
        elif (m := re.search(r"\b(?:rename|retitle)(?: the game| it)? (?:to |as )?(.+)$", raw, re.IGNORECASE)):
            title = m.group(1).strip().strip("\"'")[:100]
            if title:
                changes.append({"label": "Title", "before": spec["title"], "after": title})
                commands.append({"command": "game.describe", "parameters": {"title": title}})
        elif (m := re.search(r"\b(enable|disable) (?:the )?([a-z]+)(?: module)?\b", t)):
            action, mid = m.group(1), m.group(2)
            reg = catalogue.module_registry()
            if mid not in reg["modules"]:
                return {"status": "unsupported", "message": "There is no module named %s." % mid}
            if action == "enable":
                if reg["support"][mid] == "planned":
                    return {"status": "unsupported", "message": "This mechanic isn't supported yet: the %s module is planned." % mid}
                if _module_cfg(spec, mid):
                    return {"status": "unsupported", "message": "The %s module is already enabled." % mid}
                defaults = MODULE_DEFAULTS
                changes.append({"label": "Module %s" % mid, "before": "disabled", "after": "enabled"})
                commands.append({"command": "module.enable", "parameters": {"id": mid, "version": "1.0.0", "config": defaults.get(mid, {})}})
            else:
                if not _module_cfg(spec, mid):
                    return {"status": "unsupported", "message": "The %s module is not enabled." % mid}
                changes.append({"label": "Module %s" % mid, "before": "enabled", "after": "disabled"})
                commands.append({"command": "module.disable", "parameters": {"id": mid}})
    if not commands:
        for terms, message in UNSUPPORTED:
            if _find(t, terms):
                return {"status": "unsupported", "message": message, "provider": PROVIDER, "supported": SUPPORTED_EDITS}
        return {"status": "unsupported", "provider": PROVIDER, "supported": SUPPORTED_EDITS,
                "message": "This request isn't supported by the deterministic Kiln Director. It understands a fixed list of edit commands."}
    destructive = any(c["command"] in ("entity.delete", "module.disable") for c in commands) or \
        any(c["command"] == "world.configure" and (c["parameters"]["seed"] != spec["world"]["seed"]
                                                   or c["parameters"]["size_m"] != spec["world"]["size_m"]
                                                   or c["parameters"]["biome"] != spec["world"]["biome"]) for c in commands)
    return {"status": "proposal", "provider": PROVIDER, "commands": commands, "changes": changes,
            "summary": "; ".join("%s: %s -> %s" % (c["label"], c["before"], c["after"]) for c in changes),
            "requires_approval": True, "destructive": destructive,
            "note": "Regenerates the whole world layout." if destructive and commands[0]["command"] == "world.configure" else ""}
