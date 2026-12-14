"""Semantic validation: references, module graph, rules, supply, world placement and reachability."""
import copy

import pytest

from quanta_engine import director, semantic


def codes(spec):
    diags, _ = semantic.validate_full(spec)
    return {d["code"] for d in diags if d["severity"] == "error"}


@pytest.fixture()
def survival():
    return director.build_blueprint("p-sem", "Semantic", {"biome": "forest", "genre": "survival", "seed": 11})


def test_generated_blueprint_is_clean(survival):
    assert codes(survival) == set()


def test_fixtures_are_semantically_valid(fixtures):
    for spec in fixtures.values():
        assert codes(spec) == set()


def test_duplicate_ids(survival):
    survival["entities"].append(copy.deepcopy(survival["entities"][0]))
    survival["items"].append(copy.deepcopy(survival["items"][0]))
    assert "id.duplicate" in codes(survival)


def test_duplicate_module(survival):
    survival["modules"].append(copy.deepcopy(survival["modules"][0]))
    assert "module.duplicate" in codes(survival)


def test_missing_references(survival):
    spec = copy.deepcopy(survival)
    spec["entities"][0]["item_id"] = "unobtainium"
    assert "ref.item" in codes(spec)
    spec = copy.deepcopy(survival)
    spec["entities"][0]["asset_id"] = "builtin.does_not_exist"
    assert "ref.asset" in codes(spec)
    spec = copy.deepcopy(survival)
    next(o for o in spec["objectives"] if o["type"] == "reach")["target_id"] = "nowhere"
    assert "ref.marker" in codes(spec)
    spec = copy.deepcopy(survival)
    next(o for o in spec["objectives"] if o["type"] == "use")["target_id"] = "nowhere"
    assert "ref.usable" in codes(spec)
    spec = copy.deepcopy(survival)
    spec["recipes"][0]["inputs"][0]["item_id"] = "ghost"
    assert "ref.item" in codes(spec)


def test_module_dependency_missing(survival):
    survival["modules"] = [m for m in survival["modules"] if m["id"] != "inventory"]
    assert "module.dependency" in codes(survival)


def test_planned_modules_are_explicitly_unsupported(survival):
    survival["modules"].append({"id": "construction", "version": "1.0.0", "config": {}})
    assert "unsupported.module" in codes(survival)


def test_survival_needs_are_experimental_but_thirst_is_refused(survival):
    survival["modules"].append({"id": "survival", "version": "1.0.0", "config": {"hunger_enabled": True, "thirst_enabled": True}})
    assert "unsupported.thirst" in codes(survival) and "unsupported.module" not in codes(survival)


def test_incompatible_module_version(survival):
    survival["modules"][0]["version"] = "2.0.0"
    assert "module.version" in codes(survival)


def test_offline_requires_single_player_and_lan_is_unsupported(survival):
    spec = copy.deepcopy(survival)
    spec["session"]["max_players"] = 4
    assert "session.players" in codes(spec)
    spec["session"]["mode"] = "private_lan"
    assert "unsupported.multiplayer" in codes(spec)


def test_unsupported_runtime_and_generator_versions(survival):
    spec = copy.deepcopy(survival)
    spec["runtime_version"] = "9.0.0"
    assert "version.runtime" in codes(spec)
    spec = copy.deepcopy(survival)
    spec["world"]["generator_version"] = "0.2.0"
    assert "version.generator" in codes(spec)


def test_entity_kind_field_rules(survival):
    spec = copy.deepcopy(survival)
    del spec["entities"][0]["item_id"]
    assert "entity.fields" in codes(spec)
    spec = copy.deepcopy(survival)
    marker = next(e for e in spec["entities"] if e["kind"] == "marker")
    marker["item_id"], marker["quantity"] = "wood", 1
    assert "entity.fields" in codes(spec)


def test_entity_out_of_bounds(survival):
    survival["entities"][0]["position"] = [500, 0, 0]
    assert "entity.bounds" in codes(survival)


def test_insufficient_supply_and_capacity(survival):
    spec = copy.deepcopy(survival)
    spec["objectives"][0]["quantity"] = 500
    assert "supply.insufficient" in codes(spec)
    spec = copy.deepcopy(survival)
    next(m for m in spec["modules"] if m["id"] == "inventory")["config"]["capacity_kg"] = 1
    assert "supply.capacity" in codes(spec)


def test_craft_objective_needs_recipe(survival):
    survival["recipes"] = [r for r in survival["recipes"] if r["output"]["item_id"] != "camp_kit"]
    assert "objective.no_recipe" in codes(survival)


def test_self_triggering_rule_rejected(survival):
    survival["rules"].append({"id": "loop", "event": "item.collected", "condition": {"type": "always"},
                              "action": {"type": "grant_item", "target_id": "wood", "quantity": 1}, "frequency": "every_occurrence"})
    assert "rule.self_trigger" in codes(survival)


def test_objective_completion_cycle_rejected(survival):
    a, b = survival["objectives"][0]["id"], survival["objectives"][1]["id"]
    for rid, src, dst in (("r_ab", a, b), ("r_ba", b, a)):
        survival["rules"].append({"id": rid, "event": "objective.completed", "condition": {"type": "objective_is", "target_id": src},
                                  "action": {"type": "complete_objective", "target_id": dst}, "frequency": "every_occurrence"})
    assert "rule.cycle" in codes(survival)


def test_rule_payload_and_event_checks(survival):
    spec = copy.deepcopy(survival)
    spec["rules"].append({"id": "bad", "event": "player.joined", "condition": {"type": "item_quantity_at_least"},
                          "action": {"type": "notify"}, "frequency": "once_per_player"})
    found = codes(spec)
    assert "rule.condition" in found and "rule.action" in found
    spec = copy.deepcopy(survival)
    spec["rules"].append({"id": "timer", "event": "timer.completed", "condition": {"type": "always"},
                          "action": {"type": "end_session"}, "frequency": "once_per_session"})
    assert "rule.timer" in codes(spec)           # runtime 0.1.2 has timers; a timer rule must say when


def test_unreachable_objective_on_island():
    spec = director.build_blueprint("p-isl", "Island", {"biome": "island", "genre": "exploration", "seed": 5})
    assert codes(spec) == set()
    marker = next(e for e in spec["entities"] if e["id"] == "rescue_point")
    marker["position"] = [120, 0, 120]          # open sea at the corner of a 256 m island world
    found = codes(spec)
    assert "entity.underwater" in found or "entity.unreachable" in found


def test_overlapping_interactables(survival):
    survival["entities"][1]["position"] = list(survival["entities"][0]["position"])
    assert "entity.overlap" in codes(survival)


def test_spawn_under_water_is_reported():
    spec = director.build_blueprint("p-isl2", "Island", {"biome": "island", "genre": "exploration", "seed": 5})
    spec["world"]["spawn"] = [120, 0, 120]
    diags, _ = semantic.validate_full(spec)
    # Spawn is raised to a safe platform by the generator, but nothing else is reachable from the open sea.
    assert any(d["code"] in ("objective.unreachable", "entity.unreachable", "world.spawn_water") for d in diags)
