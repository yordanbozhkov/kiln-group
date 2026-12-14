"""Improvement plan 3.5: locks and keys, use steps, caches and the time limit can be authored (entity.update and
session.configure), with the same validation as everything else."""
import copy

import pytest

from quanta_engine import commands, director, semantic


@pytest.fixture()
def game():
    return director.build_blueprint("p-aut", "Authoring", {"biome": "forest", "genre": "survival", "seed": 4})


def cmd(spec, name, parameters):
    c = {"command": name, "command_version": 1, "project_id": spec["id"], "expected_revision": spec["revision"],
         "idempotency_key": "key-%s-0001" % name, "parameters": parameters}
    commands.validate_command(c)
    return c


def test_a_lock_can_be_added_to_a_cache_and_then_taken_off(game):
    cache = next(e for e in game["entities"] if e["kind"] == "loot")
    tool = next(i["id"] for i in game["items"] if i["id"] != cache["item_id"])
    locked = dict(copy.deepcopy(cache), requires_item=tool)
    out = commands.apply(game, cmd(game, "entity.update", locked))
    assert next(e for e in out["entities"] if e["id"] == cache["id"])["requires_item"] == tool
    assert commands.describe_change(game, out, cmd(game, "entity.update", locked)) == "%s: requires item set to %s" % (cache["id"], tool)
    back = commands.apply(out, cmd(out, "entity.update", cache))
    assert "requires_item" not in next(e for e in back["entities"] if e["id"] == cache["id"])


def test_an_update_cannot_turn_one_kind_of_thing_into_another_or_invent_one(game):
    cache = next(e for e in game["entities"] if e["kind"] == "loot")
    with pytest.raises(commands.CommandError) as exc:
        commands.apply(game, cmd(game, "entity.update", dict(copy.deepcopy(cache), kind="marker")))
    assert exc.value.code == "entity.kind_change"
    with pytest.raises(commands.CommandError) as exc:
        commands.apply(game, cmd(game, "entity.update", dict(copy.deepcopy(cache), id="nobody_here")))
    assert exc.value.code == "entity.unknown"


def test_a_lock_nothing_can_open_is_reported_by_validation(game):
    cache = next(e for e in game["entities"] if e["kind"] == "loot")
    out = commands.apply(game, cmd(game, "entity.update", dict(copy.deepcopy(cache), requires_item="no_such_item")))
    assert semantic.has_errors(semantic.validate_spec(out))


def test_a_time_limit_can_be_set_changed_and_removed(game):
    assert "time_limit" not in game["session"]
    timed = dict(game["session"], time_limit={"seconds": 900, "label": "Nightfall in", "message": "Night fell."})
    out = commands.apply(game, cmd(game, "session.configure", timed))
    assert out["session"]["time_limit"]["seconds"] == 900 and out["runtime_version"] >= "0.1.1"
    assert commands.describe_change(game, out, cmd(game, "session.configure", timed)) == "Session: time limit 900 s"
    untimed = {k: v for k, v in out["session"].items() if k != "time_limit"}
    back = commands.apply(out, cmd(out, "session.configure", untimed))
    assert "time_limit" not in back["session"]
    with pytest.raises(commands.CommandError):
        cmd(game, "session.configure", dict(game["session"], time_limit={"seconds": 5, "label": "x", "message": "y"}))
