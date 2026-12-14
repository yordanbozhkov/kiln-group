"""Improvement plan 3.9 (scoped): survival needs. Hunger and warmth in survival games that ask for them, food and
fires to answer them, the cold coming sooner when it is overcast or dusk. Thirst is refused, not ignored."""
import copy

import pytest

from quanta_engine import RULES_RUNTIME_VERSION, blueprints, director, presets, semantic


def errors(spec):
    return [d for d in semantic.validate_spec(spec) if d["severity"] == "error"]


def needs_game(prompt="survival in a pine forest with hunger and cold"):
    result = director.interpret(prompt)
    return result, director.build_blueprint("p-needs", "Needs", result["params"])


def test_asking_for_hunger_in_a_survival_game_is_read_said_back_and_built():
    result, spec = needs_game()
    assert result["params"]["needs"] is True
    assert ("needs", "hunger and cold (experimental)", "hunger") in [(i["field"], i["value"], i["matched"]) for i in result["interpreted"]]
    survival = next(m for m in spec["modules"] if m["id"] == "survival")
    assert survival["config"] == {"hunger_enabled": True, "thirst_enabled": False, "warmth_enabled": True,
                                  "hunger_minutes": 10, "warmth_minutes": 12}
    assert len([e for e in spec["entities"] if e.get("food") == 50 and e["kind"] == "loot"]) == 4
    assert len([e for e in spec["entities"] if e.get("warmth_radius_m") == 6 and e["kind"] == "prop"]) == 2
    assert spec["runtime_version"] == RULES_RUNTIME_VERSION and errors(spec) == []


@pytest.mark.parametrize("lighting, minutes", [("day", 12), ("overcast", 9), ("dusk", 6)])
def test_the_cold_comes_sooner_when_it_is_overcast_or_dusk(lighting, minutes):
    _, spec = needs_game()
    params = dict(director.interpret("survival in a pine forest with hunger")["params"], lighting=lighting)
    spec = director.build_blueprint("p-needs", "Needs", params)
    assert next(m for m in spec["modules"] if m["id"] == "survival")["config"]["warmth_minutes"] == minutes


def test_a_big_map_has_more_food_and_fires():
    params = dict(director.interpret("survival in a pine forest with hunger")["params"], size_m=512)
    spec = director.build_blueprint("p-needs", "Needs", params)
    assert len([e for e in spec["entities"] if "food" in e]) == 6 and len([e for e in spec["entities"] if "warmth_radius_m" in e]) == 3


def test_games_that_do_not_ask_are_unchanged():
    plain = director.interpret("survival in a pine forest")
    assert "needs" not in plain["params"]
    spec = director.build_blueprint("p-needs", "Needs", plain["params"])
    assert not semantic.uses_needs(spec) and spec["runtime_version"] != RULES_RUNTIME_VERSION


def test_no_hunger_is_ruled_out_and_other_genres_are_told_plainly():
    refused = director.interpret("survival in a forest, no hunger")
    assert "needs" not in refused["params"]
    assert [n["field"] for n in refused["negated"]] == ["needs"]
    other = director.interpret("island exploration with hunger")
    assert director.NEEDS_ONLY_SURVIVAL in [u["message"] for u in other["unsupported"]]
    spec = director.build_blueprint("p-needs", "Needs", other["params"])
    assert not semantic.uses_needs(spec)


def test_thirst_and_stamina_stay_unsupported():
    result = director.interpret("survival in a forest with thirst")
    assert any("Thirst" in u["message"] for u in result["unsupported"])


def test_the_checks_refuse_thirst_and_misplaced_food_or_fires():
    _, spec = needs_game()
    cases = {
        "unsupported.thirst": lambda s: next(m for m in s["modules"] if m["id"] == "survival")["config"].update(thirst_enabled=True),
        "entity.fields": lambda s: next(e for e in s["entities"] if "warmth_radius_m" in e).update(kind="loot"),
        "module.missing": lambda s: next(m for m in s["modules"] if m["id"] == "survival")["config"].update(hunger_enabled=False),
    }
    for code, change in cases.items():
        bad = copy.deepcopy(spec)
        change(bad)
        assert code in [d["code"] for d in errors(bad)], code


def test_next_to_new_game_choices_needs_count_only_in_a_survival_game():
    prompt = "with hunger and cold"
    interpretation = director.interpret(prompt)
    camp = presets.compile_params(presets.gallery_preset("forest-camp-survival"))["params"]
    walk = presets.compile_params(presets.gallery_preset("coastal-beacon"))["params"]
    read_camp = director.with_preset(prompt, camp, interpretation)
    read_walk = director.with_preset(prompt, walk, interpretation)
    assert read_camp["params"].get("needs") is True and "needs" in [u["field"] for u in read_camp["understood"]]
    assert "needs" not in read_walk["params"]
    assert director.NEEDS_ONLY_SURVIVAL in [u["message"] for u in read_walk["unsupported"]]
    spec = director.build_blueprint("p-needs", "Needs", dict(camp, **read_camp["params"]))
    assert semantic.uses_needs(spec) and errors(spec) == []


def test_the_survival_table_declares_its_needs():
    nd = blueprints.table("survival")["needs"]
    assert set(nd["warmth_minutes"]) == {"day", "overcast", "dusk"}
    assert nd["warmth_minutes"]["dusk"] < nd["warmth_minutes"]["overcast"] < nd["warmth_minutes"]["day"]


def test_the_hosted_reader_maps_needs(tmp_path):
    from test_hosted_ai import ON, FakeClient, answer, reply
    from quanta_api.hosted_ai import HostedInterpreter
    fake = FakeClient(reply(answer(biome="forest", genre="survival", lighting="dusk", needs=True)))
    result = HostedInterpreter(tmp_path, env=ON, client=fake).interpret("a cold, hungry night in the woods")
    assert result["params"]["needs"] is True
    assert [i["source"] for i in result["interpreted"] if i["field"] == "needs"] == ["hosted_ai"]
    spec = director.build_blueprint("p-needs", "Needs", result["params"])
    assert next(m for m in spec["modules"] if m["id"] == "survival")["config"]["warmth_minutes"] == 6
