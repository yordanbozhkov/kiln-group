"""Improvement plan 3.4: rules v2 (runtime 0.1.2): timers, conditions about the entity, win and fail actions."""
import copy

import pytest

from quanta_engine import RULES_RUNTIME_VERSION, commands, director, semantic


@pytest.fixture()
def game():
    return director.build_blueprint("p-rul", "Rules", {"biome": "forest", "genre": "survival", "seed": 11})


def codes(spec):
    return {d["code"] for d in semantic.validate_spec(spec)}


def _rule(rid, event, condition, action, frequency="once_per_session", **extra):
    return dict({"id": rid, "event": event, "condition": condition, "action": action, "frequency": frequency}, **extra)


def test_generated_games_still_declare_the_older_runtime(game):
    assert game["runtime_version"] == "0.1.1"               # nothing in them needs 0.1.2


def test_a_timer_that_ends_the_game_as_lost_is_valid_and_needs_runtime_0_1_2(game):
    spec = copy.deepcopy(game)
    spec["rules"].append(_rule("storm", "timer.completed", {"type": "always"},
                               {"type": "fail_session", "message": "The storm caught you."}, seconds=300))
    assert "version.feature" in codes(spec)                 # still declares 0.1.1
    spec["runtime_version"] = RULES_RUNTIME_VERSION
    assert codes(spec) == set()
    assert semantic.required_runtime(spec) == RULES_RUNTIME_VERSION


def test_adding_a_v2_rule_by_command_raises_the_declared_runtime(game):
    rule = _rule("win_at_camp", "area.entered", {"type": "entity_is", "target_id": "campsite"}, {"type": "win_session"})
    out = commands.apply(game, {"command": "rule.create", "command_version": 1, "project_id": game["id"],
                                "expected_revision": 1, "idempotency_key": "k" * 16, "parameters": rule})
    assert out["runtime_version"] == RULES_RUNTIME_VERSION
    assert not semantic.has_errors(semantic.validate_spec(out))


@pytest.mark.parametrize("rule, code", [
    (_rule("t1", "timer.completed", {"type": "always"}, {"type": "win_session"}), "rule.timer"),            # no seconds
    (_rule("t2", "player.joined", {"type": "always"}, {"type": "win_session"}, seconds=5), "rule.timer"),   # seconds on a non-timer
    (_rule("f1", "player.joined", {"type": "always"}, {"type": "fail_session"}), "rule.action"),            # a loss needs words
    (_rule("e1", "entity.destroyed", {"type": "entity_is", "target_id": "nothing_here"}, {"type": "win_session"}), "rule.condition"),
    (_rule("e2", "entity.destroyed", {"type": "entity_kind_is", "target_id": "dragon"}, {"type": "win_session"}), "rule.condition"),
    (_rule("e3", "player.joined", {"type": "entity_kind_is", "target_id": "npc"}, {"type": "win_session"}), "rule.condition"),
])
def test_malformed_v2_rules_are_refused_with_a_reason(game, rule, code):
    spec = copy.deepcopy(game)
    spec["runtime_version"] = RULES_RUNTIME_VERSION
    spec["rules"].append(rule)
    assert code in codes(spec)
