"""Improvement plan 3.6: sentry drones that patrol, and a second archetype (the sentry turret)."""
import copy

from quanta_engine import RULES_RUNTIME_VERSION, catalogue, director, semantic


def build(**params):
    return director.build_blueprint("p-hos", "Hostiles", dict({"seed": 3}, **params))


def test_new_games_get_the_patrolling_drone_and_declare_runtime_0_1_2():
    spec = build(biome="forest", genre="survival", hostile=True)
    assert [e["asset_id"] for e in spec["entities"] if e["kind"] == "npc"] == ["builtin.sentry_patrol"]
    assert catalogue.assets()["builtin.sentry_patrol"]["prefab"]["npc"]["patrol_radius_m"] > 0
    assert spec["runtime_version"] == RULES_RUNTIME_VERSION
    assert not semantic.has_errors(semantic.validate_spec(spec))


def test_games_saved_with_the_old_sentry_still_validate_on_the_runtime_they_declare():
    spec = build(biome="forest", genre="survival", hostile=True)
    old = copy.deepcopy(spec)
    for e in old["entities"]:
        if e["kind"] == "npc":
            e["asset_id"] = "builtin.sentry"
    old["runtime_version"] = "0.1.1"
    assert "patrol_radius_m" not in catalogue.assets()["builtin.sentry"]["prefab"]["npc"]
    assert semantic.required_runtime(old) == "0.1.1"
    assert not semantic.has_errors(semantic.validate_spec(old))


def test_a_big_scavenging_map_has_a_turret_as_its_second_guard_and_says_so():
    big = build(biome="industrial", genre="scavenging", size_m=512, loops=["gathering", "crafting", "combat", "quests"])
    guards = {e["id"]: e["asset_id"] for e in big["entities"] if e["kind"] == "npc"}
    assert sorted(guards.values()) == ["builtin.sentry_patrol", "builtin.sentry_turret"]
    labels = {o["target_id"]: o["label"] for o in big["objectives"] if o["type"] == "defeat"}
    assert sorted(labels.values()) == ["Disable the sentry drone", "Disable the sentry turret"]
    assert labels[next(i for i, a in guards.items() if a == "builtin.sentry_turret")] == "Disable the sentry turret"
    small = build(biome="industrial", genre="scavenging", loops=["gathering", "crafting", "combat", "quests"])
    assert [e["asset_id"] for e in small["entities"] if e["kind"] == "npc"] == ["builtin.sentry_patrol"]


def test_two_drones_on_a_big_map_are_the_first_and_the_second():
    big = build(biome="island", genre="exploration", size_m=512, loops=["gathering", "crafting", "combat", "quests"])
    assert [o["label"] for o in big["objectives"] if o["type"] == "defeat"] == ["Disable the sentry drone", "Disable the second sentry drone"]
