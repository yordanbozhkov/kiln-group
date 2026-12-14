"""Semantic validation beyond JSON Schema: IDs, references, module graph, rules, supply and world checks.

Every diagnostic is {code, message, path, severity} where severity is "error" or "warning".
A spec is releasable only when no error diagnostics remain.
"""
from __future__ import annotations

from . import BASE_RUNTIME_VERSION, CATALOGUE_VERSION, FEATURE_RUNTIME_VERSION, GENERATOR_VERSION, RULES_RUNTIME_VERSION, RUNTIME_VERSION, runtime_accepts
from . import catalogue
from .contracts import schema_errors
from .worldgen import World, generate_cached as generate

INTERACTABLE_KINDS = ("resource", "loot", "marker", "npc")
UNSUPPORTED_EVENTS: dict[str, str] = {}        # every rule event is raised by runtime 0.1.2 (timers came last)
ENTITY_KINDS = ("resource", "loot", "marker", "npc", "prop")
MAX_Y_OFFSET_M = 50.0
MIN_INTERACTABLE_SPACING_M = 0.75


def _d(code: str, message: str, path: str = "", severity: str = "error") -> dict:
    return {"code": code, "message": message, "path": path, "severity": severity}


def _major(version: str) -> int:
    return int(version.split(".")[0])


def _version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in version.split("."))


def enabled_modules(spec: dict) -> dict[str, dict]:
    return {m["id"]: m for m in spec.get("modules", [])}


# Game data added in runtime 0.1.1. Everything here is optional; a spec without any of it plays as it did on 0.1.0.
NEW_ENTITY_FIELDS = ("requires_item", "bonus_item", "optional", "heal", "use")


def uses_rules_v2(spec: dict) -> bool:
    return any(r["event"] == "timer.completed" or "seconds" in r
               or r["condition"]["type"] in ("entity_is", "entity_kind_is")
               or r["action"]["type"] in ("win_session", "fail_session") for r in spec.get("rules", []))


# Hostile stats added in runtime 0.1.2 (in the asset catalogue): a patrol, and a reach beyond melee (the turret).
MELEE_REACH_LIMIT_M = 4.0


def uses_hostiles_v2(spec: dict) -> bool:
    assets = catalogue.assets()
    for e in spec.get("entities", []):
        stats = assets.get(e.get("asset_id"), {}).get("prefab", {}).get("npc") if e.get("kind") == "npc" else None
        if stats and ("patrol_radius_m" in stats or float(stats.get("attack_range_m", 0.0)) > MELEE_REACH_LIMIT_M):
            return True
    return False


def uses_needs(spec: dict) -> bool:
    """Survival needs (runtime 0.1.2): the survival module, food pickups or warming fires."""
    return any(m.get("id") == "survival" for m in spec.get("modules", [])) \
        or any("food" in e or "warmth_radius_m" in e for e in spec.get("entities", []))


def required_runtime(spec: dict) -> str:
    """The lowest runtime version that understands everything this spec uses."""
    if uses_rules_v2(spec) or uses_hostiles_v2(spec) or uses_needs(spec):
        return RULES_RUNTIME_VERSION
    uses_new = "time_limit" in spec.get("session", {}) \
        or any(k in e for e in spec.get("entities", []) for k in NEW_ENTITY_FIELDS) \
        or any(o.get("type") == "use" for o in spec.get("objectives", []))
    return FEATURE_RUNTIME_VERSION if uses_new else BASE_RUNTIME_VERSION


def obtainable_items(spec: dict) -> set[str]:
    """Items the player can end up holding: found without a tool, found with a tool that is itself obtainable,
    crafted from obtainable inputs, or granted by a rule. Used to refuse a requirement nothing can satisfy."""
    have: set[str] = {r["action"]["target_id"] for r in spec.get("rules", [])
                      if r["action"]["type"] == "grant_item" and "target_id" in r["action"]}
    changed = True
    while changed:
        changed = False
        for e in spec.get("entities", []):
            item = e.get("item_id")
            if item is not None and item not in have and e["kind"] in ("resource", "loot") \
                    and ("requires_item" not in e or e["requires_item"] in have):
                have.add(item)
                changed = True
        for r in spec.get("recipes", []):
            out_item = r["output"]["item_id"]
            if out_item not in have and all(i["item_id"] in have for i in r["inputs"]):
                have.add(out_item)
                changed = True
    return have


def validate_spec(spec: dict) -> list[dict]:
    """Schema + semantic checks that do not need generated terrain."""
    out = schema_errors("game", spec)
    if out:
        return out  # semantic rules assume the schema shape
    reg = catalogue.module_registry()
    assets = catalogue.assets()

    # versions ------------------------------------------------------------------------------------
    if not runtime_accepts(spec["runtime_version"]):
        out.append(_d("version.runtime", "runtime_version %s is not supported; this build targets %s"
                      % (spec["runtime_version"], RUNTIME_VERSION), "/runtime_version"))
    elif _version_tuple(spec["runtime_version"]) < _version_tuple(required_runtime(spec)):
        out.append(_d("version.feature", "This game uses data added in runtime %s (a time limit, a tool requirement, a "
                      "use step, a health pickup, an optional cache, a timer, an entity condition or a win or fail rule) "
                      "but declares runtime %s"
                      % (required_runtime(spec), spec["runtime_version"]), "/runtime_version"))
    w = spec["world"]
    if w["generator_version"] != GENERATOR_VERSION:
        out.append(_d("version.generator", "generator_version must be %s" % GENERATOR_VERSION, "/world/generator_version"))
    if w["catalogue_version"] != CATALOGUE_VERSION:
        out.append(_d("version.catalogue", "catalogue_version must be %s" % CATALOGUE_VERSION, "/world/catalogue_version"))

    # session -------------------------------------------------------------------------------------
    s = spec["session"]
    if s["mode"] == "offline" and s["max_players"] != 1:
        out.append(_d("session.players", "Offline sessions support exactly one player", "/session/max_players"))
    if s["mode"] == "private_lan":
        out.append(_d("unsupported.multiplayer", "Private LAN multiplayer isn't supported yet in runtime %s"
                      % RUNTIME_VERSION, "/session/mode"))

    # modules -------------------------------------------------------------------------------------
    mods: dict[str, dict] = {}
    for i, m in enumerate(spec["modules"]):
        if m["id"] in mods:
            out.append(_d("module.duplicate", "Module %s is listed more than once" % m["id"], "/modules/%d" % i))
            continue
        mods[m["id"]] = m
        support = reg["support"].get(m["id"])
        manifest = reg["modules"].get(m["id"])
        if support is None or manifest is None:
            out.append(_d("module.unknown", "Unknown module %s" % m["id"], "/modules/%d/id" % i))
            continue
        if support == "planned":
            out.append(_d("unsupported.module", "The %s module isn't supported yet (planned, runtime %s)"
                          % (m["id"], RUNTIME_VERSION), "/modules/%d" % i))
        if _major(m["version"]) != _major(manifest["version"]) or _version_tuple(m["version"]) > _version_tuple(manifest["version"]):
            out.append(_d("module.version", "Module %s version %s is incompatible with available %s"
                          % (m["id"], m["version"], manifest["version"]), "/modules/%d/version" % i))
    for i, m in enumerate(spec["modules"]):
        manifest = reg["modules"].get(m["id"])
        for dep in (manifest or {}).get("dependencies", []):
            have = mods.get(dep["id"])
            if have is None:
                out.append(_d("module.dependency", "Module %s requires %s, which is not enabled"
                              % (m["id"], dep["id"]), "/modules/%d" % i))
            elif _major(have["version"]) != _major(dep["min_version"]) or \
                    _version_tuple(have["version"]) < _version_tuple(dep["min_version"]):
                out.append(_d("module.dependency_version", "Module %s requires %s >= %s"
                              % (m["id"], dep["id"], dep["min_version"]), "/modules/%d" % i))
    if "survival" in mods and mods["survival"]["config"].get("thirst_enabled"):
        out.append(_d("unsupported.thirst", "Thirst isn't supported yet. Survival games can have hunger and cold (experimental)",
                      "/modules/%d/config/thirst_enabled" % next(i for i, m in enumerate(spec["modules"]) if m["id"] == "survival")))
    if "movement" in mods:
        mv = mods["movement"]["config"]
        if mv["sprint_speed"] < mv["walk_speed"]:
            out.append(_d("movement.speeds", "sprint_speed must be at least walk_speed", "/modules"))
    else:
        out.append(_d("module.required", "The movement module is required for a playable game", "/modules"))

    # unique ids ----------------------------------------------------------------------------------
    def unique(section: str) -> dict[str, dict]:
        seen: dict[str, dict] = {}
        for i, obj in enumerate(spec[section]):
            if obj["id"] in seen:
                out.append(_d("id.duplicate", "Duplicate %s id %s" % (section, obj["id"]), "/%s/%d/id" % (section, i)))
            else:
                seen[obj["id"]] = obj
        return seen

    items, recipes = unique("items"), unique("recipes")
    entities, objectives, rules = unique("entities"), unique("objectives"), unique("rules")

    # recipes -------------------------------------------------------------------------------------
    if recipes and "crafting" not in mods:
        out.append(_d("module.missing", "Recipes are defined but the crafting module is not enabled", "/recipes", "warning"))
    produced_by: dict[str, dict] = {}
    for i, r in enumerate(spec["recipes"]):
        inputs = [x["item_id"] for x in r["inputs"]]
        for item_id in inputs + [r["output"]["item_id"]]:
            if item_id not in items:
                out.append(_d("ref.item", "Recipe %s references unknown item %s" % (r["id"], item_id), "/recipes/%d" % i))
        if len(set(inputs)) != len(inputs):
            out.append(_d("recipe.duplicate_input", "Recipe %s lists the same input twice" % r["id"], "/recipes/%d/inputs" % i))
        if r["output"]["item_id"] in inputs:
            out.append(_d("recipe.cycle", "Recipe %s consumes its own output" % r["id"], "/recipes/%d" % i))
        produced_by.setdefault(r["output"]["item_id"], r)

    # entities ------------------------------------------------------------------------------------
    half = w["size_m"] / 2.0
    obtainable = obtainable_items(spec)
    for i, e in enumerate(spec["entities"]):
        path = "/entities/%d" % i
        asset = assets.get(e["asset_id"])
        if asset is None:
            out.append(_d("ref.asset", "Entity %s references unknown asset %s" % (e["id"], e["asset_id"]), path + "/asset_id"))
        elif e["kind"] not in asset["kinds"]:
            out.append(_d("entity.kind", "Asset %s cannot be used as a %s" % (e["asset_id"], e["kind"]), path + "/kind"))
        x, y, z = e["position"]
        if abs(x) > half - 2 or abs(z) > half - 2:
            out.append(_d("entity.bounds", "Entity %s is outside the %dm world" % (e["id"], w["size_m"]), path + "/position"))
        if abs(y) > MAX_Y_OFFSET_M:
            out.append(_d("entity.offset", "Entity %s height offset exceeds %dm" % (e["id"], MAX_Y_OFFSET_M), path + "/position"))
        needs_cfg = mods["survival"]["config"] if "survival" in mods else {}
        if "warmth_radius_m" in e:
            # A warming fire (survival needs): a prop or marker that brings warmth back nearby.
            if e["kind"] not in ("prop", "marker"):
                out.append(_d("entity.fields", "Entity %s: warmth_radius_m belongs on a prop or marker" % e["id"], path + "/warmth_radius_m"))
            if not needs_cfg.get("warmth_enabled"):
                out.append(_d("module.missing", "Warming fire %s needs the survival module with warmth on" % e["id"], path))
        if "food" in e:
            # A food pickup (survival needs): loot that refills hunger instead of giving an item.
            if e["kind"] != "loot" or "item_id" in e or "quantity" in e or "heal" in e:
                out.append(_d("entity.fields", "Entity %s: food belongs on a loot entity without item_id, quantity or heal" % e["id"], path + "/food"))
            if not needs_cfg.get("hunger_enabled"):
                out.append(_d("module.missing", "Food %s needs the survival module with hunger on" % e["id"], path))
        elif "heal" in e:
            # A health pickup: loot that restores health instead of giving an item.
            if e["kind"] != "loot" or "item_id" in e or "quantity" in e:
                out.append(_d("entity.fields", "Entity %s: heal belongs on a loot entity without item_id or quantity" % e["id"], path + "/heal"))
            if "attributes" not in mods:
                out.append(_d("module.missing", "Health pickup %s needs the attributes module" % e["id"], path))
        elif e["kind"] in ("resource", "loot"):
            if "item_id" not in e or "quantity" not in e:
                out.append(_d("entity.fields", "%s entity %s needs item_id and quantity" % (e["kind"], e["id"]), path))
            elif e["item_id"] not in items:
                out.append(_d("ref.item", "Entity %s yields unknown item %s" % (e["id"], e["item_id"]), path + "/item_id"))
            if "inventory" not in mods:
                out.append(_d("module.missing", "Entity %s needs the inventory module" % e["id"], path))
            if e["kind"] == "resource" and "gathering" not in mods:
                out.append(_d("module.missing", "Resource entity %s needs the gathering module" % e["id"], path))
        elif "item_id" in e or "quantity" in e:
            out.append(_d("entity.fields", "%s entity %s must not define item_id or quantity" % (e["kind"], e["id"]), path))
        if e["kind"] == "npc":
            for needed in ("npc", "attributes"):
                if needed not in mods:
                    out.append(_d("module.missing", "NPC entity %s needs the %s module" % (e["id"], needed), path))
        if "use" in e and e["kind"] != "marker":
            out.append(_d("entity.fields", "Entity %s: only a marker can have a use step" % e["id"], path + "/use"))
        if "optional" in e and e["kind"] not in ("resource", "loot"):
            out.append(_d("entity.fields", "Entity %s: only resource and loot entities can be optional" % e["id"], path + "/optional"))
        if "bonus_item" in e:
            if e["kind"] != "resource":
                out.append(_d("entity.fields", "Entity %s: only a resource can have a bonus tool" % e["id"], path + "/bonus_item"))
            elif e["bonus_item"] not in items:
                out.append(_d("ref.item", "Entity %s names unknown bonus tool %s" % (e["id"], e["bonus_item"]), path + "/bonus_item"))
        if "requires_item" in e:
            need = e["requires_item"]
            if not (e["kind"] in ("resource", "loot") or (e["kind"] == "marker" and "use" in e)):
                out.append(_d("entity.fields", "Entity %s: only resources, loot and markers with a use step can require an item"
                              % e["id"], path + "/requires_item"))
            elif need not in items:
                out.append(_d("ref.item", "Entity %s requires unknown item %s" % (e["id"], need), path + "/requires_item"))
            elif need == e.get("item_id"):
                out.append(_d("requires.self", "Entity %s requires the item it gives" % e["id"], path + "/requires_item"))
            elif need not in obtainable:
                out.append(_d("requires.unobtainable", "Entity %s requires %s, which nothing in the game provides without it"
                              % (e["id"], need), path + "/requires_item"))
    if abs(w["spawn"][0]) > half - 4 or abs(w["spawn"][2]) > half - 4:
        out.append(_d("world.spawn_bounds", "Spawn must be at least 4m inside the world edge", "/world/spawn"))

    # supply (authored world yields per item) -------------------------------------------------------
    supply: dict[str, int] = {}
    for e in spec["entities"]:
        if e["kind"] in ("resource", "loot") and "item_id" in e and "quantity" in e:
            supply[e["item_id"]] = supply.get(e["item_id"], 0) + e["quantity"]

    # objectives ----------------------------------------------------------------------------------
    if "objectives" not in mods:
        out.append(_d("module.missing", "The objectives module is required", "/modules"))
    # Objectives run in order, so needs are counted in order (ENG-9): crafting uses its inputs up, and a later
    # "hold N" needs N more on top of what was used before it. `need` is the most of each item the game asks for in
    # total; `load` is the most the player must carry at one moment (a collect step's items, or one craft batch).
    need_total: dict[str, int] = {}
    consumed: dict[str, int] = {}
    load: list[tuple[float, str]] = []
    capacity = mods.get("inventory", {}).get("config", {}).get("capacity_kg")
    for i, o in enumerate(spec["objectives"]):
        path = "/objectives/%d" % i
        t, target = o["type"], o["target_id"]
        if t == "collect":
            if target not in items:
                out.append(_d("ref.item", "Objective %s collects unknown item %s" % (o["id"], target), path + "/target_id"))
            else:
                need_total[target] = max(need_total.get(target, 0), consumed.get(target, 0) + o["quantity"])
                load.append((items[target]["weight_kg"] * o["quantity"], "%d %s for objective %s" % (o["quantity"], target, o["id"])))
            if "inventory" not in mods:
                out.append(_d("module.missing", "Collect objective %s needs the inventory module" % o["id"], path))
        elif t == "craft":
            if "crafting" not in mods:
                out.append(_d("module.missing", "Craft objective %s needs the crafting module" % o["id"], path))
            recipe = produced_by.get(target)
            if target not in items:
                out.append(_d("ref.item", "Objective %s crafts unknown item %s" % (o["id"], target), path + "/target_id"))
            elif recipe is None:
                out.append(_d("objective.no_recipe", "No recipe produces %s for objective %s" % (target, o["id"]), path))
            else:
                batches = -(-o["quantity"] // recipe["output"]["quantity"])
                for inp in recipe["inputs"]:
                    consumed[inp["item_id"]] = consumed.get(inp["item_id"], 0) + inp["quantity"] * batches
                    need_total[inp["item_id"]] = max(need_total.get(inp["item_id"], 0), consumed[inp["item_id"]])
                load.append((sum(items[inp["item_id"]]["weight_kg"] * inp["quantity"] for inp in recipe["inputs"] if inp["item_id"] in items),
                             "the inputs for one %s" % target))
        elif t == "reach":
            ent = entities.get(target)
            if ent is None or ent["kind"] != "marker":
                out.append(_d("ref.marker", "Objective %s must target a marker entity" % o["id"], path + "/target_id"))
            if o["quantity"] != 1:
                out.append(_d("objective.quantity", "Reach objectives use quantity 1", path + "/quantity"))
        elif t == "use":
            ent = entities.get(target)
            if ent is None or ent["kind"] != "marker" or "use" not in ent:
                out.append(_d("ref.usable", "Objective %s must target a marker entity that has a use step" % o["id"], path + "/target_id"))
            if o["quantity"] != 1:
                out.append(_d("objective.quantity", "Use objectives use quantity 1", path + "/quantity"))
        elif t == "defeat":
            ent = entities.get(target)
            if ent is None or ent["kind"] != "npc":
                out.append(_d("ref.npc", "Objective %s must target an npc entity" % o["id"], path + "/target_id"))
            if "combat" not in mods:
                out.append(_d("module.missing", "Defeat objective %s needs the combat module" % o["id"], path))
            elif mods["combat"].get("config", {}).get("damage", 1) <= 0:
                out.append(_d("combat.no_damage", "Defeat objective %s cannot be met: attacks do no damage" % o["id"], "/modules"))
            if o["quantity"] != 1:
                out.append(_d("objective.quantity", "Defeat objectives use quantity 1", path + "/quantity"))
    granted = {r["action"]["target_id"] for r in spec.get("rules", []) if r["action"]["type"] == "grant_item" and "target_id" in r["action"]}
    for item_id in sorted(need_total):
        # Crafted intermediates are produced, not found, and rules can grant items; raw needs must exist in the world.
        need = need_total[item_id]
        if (item_id in produced_by or item_id in granted) and supply.get(item_id, 0) == 0:
            continue
        if supply.get(item_id, 0) < need:
            out.append(_d("supply.insufficient", "The world provides %d %s but objectives need %d"
                          % (supply.get(item_id, 0), item_id, need), "/entities"))
    if capacity is not None:
        for kg, what in load:
            if kg > capacity:
                out.append(_d("supply.capacity", "Carrying %s (%gkg) exceeds the %skg inventory capacity" % (what, kg, capacity), "/modules"))

    # Every item the world hands out should matter: held for an objective, used in a recipe, needed to gather or open
    # something, or checked by a rule. Otherwise it is clutter the player is invited to pick up for nothing (GD-2).
    used = set(need_total) | {o["target_id"] for o in spec["objectives"] if o["type"] in ("collect", "craft")}
    used |= {inp["item_id"] for r in spec.get("recipes", []) for inp in r["inputs"]}
    used |= {e[k] for e in spec["entities"] for k in ("requires_item", "bonus_item") if k in e}
    used |= {r["condition"].get("target_id") for r in spec.get("rules", []) if r["condition"]["type"] == "item_quantity_at_least"}
    for item_id in sorted(set(supply) - used):
        out.append(_d("item.unused", "Players can pick up %s, but nothing in the game needs it" % item_id, "/items", "warning"))

    # rules ---------------------------------------------------------------------------------------
    if rules and "rules" not in mods:
        out.append(_d("module.missing", "Rules are defined but the rules module is not enabled", "/rules"))
    completes: dict[str, set[str]] = {}
    for i, r in enumerate(spec["rules"]):
        path = "/rules/%d" % i
        if r["event"] in UNSUPPORTED_EVENTS:
            out.append(_d("unsupported.event", UNSUPPORTED_EVENTS[r["event"]], path + "/event"))
        c, a = r["condition"], r["action"]
        if c["type"] == "item_quantity_at_least":
            if c.get("target_id") not in items or "quantity" not in c:
                out.append(_d("rule.condition", "Rule %s: item_quantity_at_least needs a known item and quantity" % r["id"], path + "/condition"))
        elif c["type"] == "objective_is":
            if c.get("target_id") not in objectives or "quantity" in c:
                out.append(_d("rule.condition", "Rule %s: objective_is needs a known objective id only" % r["id"], path + "/condition"))
        elif c["type"] == "entity_is":
            if c.get("target_id") not in entities or "quantity" in c:
                out.append(_d("rule.condition", "Rule %s: entity_is needs a known entity id only" % r["id"], path + "/condition"))
            elif r["event"] not in ("entity.destroyed", "area.entered"):
                out.append(_d("rule.condition", "Rule %s: entity_is only means something for entity.destroyed and area.entered" % r["id"], path + "/condition"))
        elif c["type"] == "entity_kind_is":
            if c.get("target_id") not in ENTITY_KINDS or "quantity" in c:
                out.append(_d("rule.condition", "Rule %s: entity_kind_is needs one of %s" % (r["id"], ", ".join(ENTITY_KINDS)), path + "/condition"))
            elif r["event"] not in ("entity.destroyed", "area.entered"):
                out.append(_d("rule.condition", "Rule %s: entity_kind_is only means something for entity.destroyed and area.entered" % r["id"], path + "/condition"))
        elif len(c) != 1:
            out.append(_d("rule.condition", "Rule %s: always takes no parameters" % r["id"], path + "/condition"))
        if a["type"] in ("grant_item", "remove_item"):
            if a.get("target_id") not in items or "quantity" not in a or "message" in a:
                out.append(_d("rule.action", "Rule %s: %s needs a known item and quantity" % (r["id"], a["type"]), path + "/action"))
            if a["type"] == "grant_item" and r["event"] == "item.collected" and r["frequency"] == "every_occurrence":
                out.append(_d("rule.self_trigger", "Rule %s grants items on every item.collected and would re-trigger itself" % r["id"], path))
        elif a["type"] == "complete_objective":
            if a.get("target_id") not in objectives or "quantity" in a or "message" in a:
                out.append(_d("rule.action", "Rule %s: complete_objective needs a known objective id" % r["id"], path + "/action"))
            elif r["event"] == "objective.completed":
                src = c.get("target_id") if c["type"] == "objective_is" else "*"
                completes.setdefault(src, set()).add(a["target_id"])
        elif a["type"] == "notify":
            if "message" not in a or "target_id" in a or "quantity" in a:
                out.append(_d("rule.action", "Rule %s: notify needs only a message" % r["id"], path + "/action"))
        elif a["type"] == "fail_session":
            if "message" not in a or "target_id" in a or "quantity" in a:
                out.append(_d("rule.action", "Rule %s: fail_session needs only a message, which the player sees" % r["id"], path + "/action"))
        elif a["type"] == "win_session":
            if "target_id" in a or "quantity" in a:
                out.append(_d("rule.action", "Rule %s: win_session takes at most a message" % r["id"], path + "/action"))
        elif len(a) != 1:
            out.append(_d("rule.action", "Rule %s: end_session takes no parameters" % r["id"], path + "/action"))
        if (r["event"] == "timer.completed") != ("seconds" in r):
            out.append(_d("rule.timer", "Rule %s: a timer rule needs seconds, and only a timer rule has them" % r["id"], path))
    # objective.completed -> complete_objective chains must not loop back
    for start in list(completes):
        seen, stack = set(), list(completes.get(start, ()))
        while stack:
            cur = stack.pop()
            if cur == start or (start == "*" and cur in seen):
                out.append(_d("rule.cycle", "Rules form an objective completion cycle through %s" % cur, "/rules"))
                break
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(completes.get(cur, ()))
            stack.extend(completes.get("*", ()) if start != "*" else ())
    return out


def validate_world(spec: dict, world: World) -> list[dict]:
    """Checks that need generated terrain: spawn safety, placement, spacing and reachability."""
    out: list[dict] = []
    water = world.water_m()
    sx, sy, sz = (v / 100.0 for v in world.spawn_cm)
    if water is not None and sy < water + 0.3:
        out.append(_d("world.spawn_water", "Spawn is under water; move it or raise elevation", "/world/spawn"))
    if world.inside_structure(sx, sz, 0.5):
        out.append(_d("world.spawn_blocked", "Spawn is inside a generated structure", "/world/spawn"))
    mods = enabled_modules(spec)
    reach_range = float(mods.get("interaction", {}).get("config", {}).get("range_m", 2.0))
    needed = {o["target_id"] for o in spec["objectives"] if o["type"] in ("reach", "defeat", "use")}
    needed_items = {o["target_id"] for o in spec["objectives"] if o["type"] == "collect"}
    for r in spec["recipes"]:
        if any(o["type"] == "craft" and o["target_id"] == r["output"]["item_id"] for o in spec["objectives"]):
            needed_items.update(i["item_id"] for i in r["inputs"])
    placed: list[tuple[float, float, str]] = []
    reachable_supply: dict[str, int] = {}
    for i, e in enumerate(spec["entities"]):
        path = "/entities/%d/position" % i
        x, z = e["position"][0], e["position"][2]
        if not world.in_bounds(x, z, 2.0):
            continue  # already reported by validate_spec
        ground = world.height_m(x, z)
        if water is not None and ground + e["position"][1] < water - 0.2 and e["kind"] != "prop":
            out.append(_d("entity.underwater", "Entity %s would be placed under water" % e["id"], path))
        structure_ok = e["kind"] in ("building",) or not any(
            (not s["enterable"]) and abs(x - s["x_cm"] / 100.0) <= s["half"][0] and abs(z - s["z_cm"] / 100.0) <= s["half"][1]
            for s in world.structures)
        if not structure_ok:
            out.append(_d("entity.blocked", "Entity %s overlaps a solid generated structure" % e["id"], path))
        if e["kind"] in INTERACTABLE_KINDS:
            for px, pz, pid in placed:
                if (px - x) ** 2 + (pz - z) ** 2 < MIN_INTERACTABLE_SPACING_M ** 2:
                    out.append(_d("entity.overlap", "Entities %s and %s overlap" % (pid, e["id"]), path))
            placed.append((x, z, e["id"]))
            ok = world.is_reachable(x, z, max(reach_range, 2.0))
            required = e["id"] in needed or e.get("item_id") in needed_items
            if ok and "item_id" in e:
                reachable_supply[e["item_id"]] = reachable_supply.get(e["item_id"], 0) + e.get("quantity", 0)
            if not ok:
                out.append(_d("entity.unreachable", "Entity %s cannot be reached from spawn" % e["id"], path,
                              "error" if e["id"] in needed else "warning"))
    for o in spec["objectives"]:
        if o["type"] == "collect" and reachable_supply.get(o["target_id"], 0) < o["quantity"]:
            # only an error when the item is a raw world resource (not crafted)
            if not any(r["output"]["item_id"] == o["target_id"] for r in spec["recipes"]):
                out.append(_d("objective.unreachable", "Objective %s needs %d reachable %s but only %d can be reached"
                              % (o["id"], o["quantity"], o["target_id"], reachable_supply.get(o["target_id"], 0)), "/objectives"))
    for r in spec["recipes"]:
        if any(o["type"] == "craft" and o["target_id"] == r["output"]["item_id"] for o in spec["objectives"]):
            for inp in r["inputs"]:
                if not any(x["output"]["item_id"] == inp["item_id"] for x in spec["recipes"]) and \
                        reachable_supply.get(inp["item_id"], 0) < inp["quantity"]:
                    out.append(_d("objective.unreachable", "Recipe %s needs %d reachable %s"
                                  % (r["id"], inp["quantity"], inp["item_id"]), "/recipes"))
    return out


def validate_full(spec: dict) -> tuple[list[dict], World | None]:
    """Run every check. Returns (diagnostics, world or None when the spec is too broken to generate)."""
    diags = validate_spec(spec)
    if any(d["code"].startswith("schema.") or d["code"].startswith("version.") for d in diags):
        return diags, None
    world = generate(spec["world"])
    return diags + validate_world(spec, world), world


def has_errors(diags: list[dict]) -> bool:
    return any(d["severity"] == "error" for d in diags)
