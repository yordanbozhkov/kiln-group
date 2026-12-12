"""Typed authoring commands are pure: they return a new spec or raise, never mutate (AC04)."""
import copy

import pytest

from quanta_engine import commands, director, semantic


@pytest.fixture(scope="module")
def base():
    return director.build_blueprint("p-cmd", "Commands", {"biome": "forest", "genre": "survival", "seed": 21})


def cmd(name, parameters, project="p-cmd", rev=1):
    return {"command": name, "command_version": 1, "project_id": project, "expected_revision": rev,
            "idempotency_key": "unit-test-key", "parameters": parameters}


def test_transform_changes_only_the_target(base):
    before = copy.deepcopy(base)
    target = base["entities"][0]
    c = cmd("entity.transform", {"entity_id": target["id"], "position": [target["position"][0] + 1, 0, target["position"][2]],
                                 "rotation_deg": [0, 90, 0], "scale": [1, 1, 1]})
    commands.validate_command(c)
    out = commands.apply(base, c)
    assert base == before                                  # input untouched
    assert out["entities"][0]["rotation_deg"] == [0, 90, 0]
    assert out["entities"][1:] == base["entities"][1:]
    assert {k: v for k, v in out.items() if k != "entities"} == {k: v for k, v in base.items() if k != "entities"}


def test_unknown_entity_and_duplicates_rejected(base):
    with pytest.raises(commands.CommandError) as exc:
        commands.apply(base, cmd("entity.transform", {"entity_id": "ghost", "position": [0, 0, 0], "rotation_deg": [0, 0, 0], "scale": [1, 1, 1]}))
    assert exc.value.code == "entity.unknown"
    with pytest.raises(commands.CommandError) as exc:
        commands.apply(base, cmd("entity.create", copy.deepcopy(base["entities"][0])))
    assert exc.value.code == "entity.exists"


def test_create_and_delete_entity(base):
    new = {"id": "crate_99", "asset_id": "builtin.crate", "kind": "prop", "position": [6, 0, 6], "rotation_deg": [0, 0, 0], "scale": [1, 1, 1]}
    created = commands.apply(base, cmd("entity.create", new))
    assert created["entities"][-1] == new and len(created["entities"]) == len(base["entities"]) + 1
    deleted = commands.apply(created, cmd("entity.delete", {"entity_id": "crate_99"}))
    assert deleted["entities"] == base["entities"]


def test_delete_objective_target_is_blocked(base):
    marker = next(o["target_id"] for o in base["objectives"] if o["type"] == "reach")
    with pytest.raises(commands.CommandError) as exc:
        commands.apply(base, cmd("entity.delete", {"entity_id": marker}))
    assert exc.value.code == "entity.referenced"


def test_module_lifecycle(base):
    with pytest.raises(commands.CommandError) as exc:
        commands.apply(base, cmd("module.enable", {"id": "movement", "version": "1.0.0", "config": {}}))
    assert exc.value.code == "module.already_enabled"
    with pytest.raises(commands.CommandError) as exc:
        commands.apply(base, cmd("module.configure", {"id": "combat", "version": "1.0.0", "config": {"damage": 5}}))
    assert exc.value.code == "module.not_enabled"
    faster = commands.apply(base, cmd("module.configure", {"id": "movement", "version": "1.0.0",
                                                           "config": {"walk_speed": 6, "sprint_speed": 9, "jump_height": 1.2}}))
    assert next(m for m in faster["modules"] if m["id"] == "movement")["config"]["walk_speed"] == 6
    # Disabling a module other modules depend on applies cleanly but fails validation, so the API rejects it.
    broken = commands.apply(base, cmd("module.disable", {"id": "inventory"}))
    assert any(d["code"] == "module.dependency" for d in semantic.validate_spec(broken))


def test_rule_create_delete(base):
    rule = {"id": "welcome", "event": "player.joined", "condition": {"type": "always"},
            "action": {"type": "notify", "message": "Welcome"}, "frequency": "once_per_player"}
    c = cmd("rule.create", rule)
    commands.validate_command(c)
    out = commands.apply(base, c)
    assert out["rules"][-1] == rule
    with pytest.raises(commands.CommandError):
        commands.apply(out, c)
    assert commands.apply(out, cmd("rule.delete", {"id": "welcome"}))["rules"] == base["rules"]


def test_world_configure_and_describe(base):
    world = dict(base["world"], lighting="dusk")
    out = commands.apply(base, cmd("world.configure", world))
    assert out["world"]["lighting"] == "dusk" and base["world"]["lighting"] != "dusk"
    out = commands.apply(base, cmd("game.describe", {"title": "Renamed"}))
    assert out["title"] == "Renamed" and out["description"] == base["description"]


def test_schema_gate_rejects_non_whitelisted_fields(base):
    bad = cmd("game.describe", {"title": "x", "id": "other-project"})
    with pytest.raises(commands.CommandError) as exc:
        commands.validate_command(bad)
    assert exc.value.code == "command.schema"
    with pytest.raises(commands.CommandError):
        commands.validate_command(cmd("content.replace", {"modules": []}))


def test_restore_is_not_applied_by_pure_layer(base):
    with pytest.raises(commands.CommandError) as exc:
        commands.apply(base, cmd("revision.restore", {"revision": 1}))
    assert exc.value.code == "command.unsupported"


def test_summaries_are_human_readable(base):
    assert commands.summarise(cmd("entity.delete", {"entity_id": "tree_01"})) == "Deleted tree_01"
    assert "world" in commands.summarise(cmd("world.configure", base["world"])).lower()
