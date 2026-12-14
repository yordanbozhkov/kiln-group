"""Improvement plan 3.2: themes from one closed, catalogue-backed list, read by both readers and said back on Review."""
import json
import shutil

import pytest

from conftest import ROOT
from quanta_engine import blueprints, director, presets


def test_the_theme_list_is_closed_and_every_asset_exists():
    themes = blueprints.themes()
    assert set(themes) == {"collect", "guard"}
    assert {"shells", "flowers", "offcuts"} <= set(themes["collect"]) and {"drones", "turrets"} <= set(themes["guard"])


def test_a_guard_theme_that_is_not_a_hostile_is_refused(monkeypatch, tmp_path):
    shutil.copytree(blueprints.BLUEPRINT_DIR, tmp_path / "b")
    path = tmp_path / "b" / "themes.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["guard"]["crates"] = {"label": "crates", "words": ["crates"], "assets": ["builtin.loot"]}
    path.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(blueprints, "BLUEPRINT_DIR", tmp_path / "b")
    blueprints.themes.cache_clear()
    try:
        with pytest.raises(blueprints.BlueprintError, match="not a hostile"):
            blueprints.themes()
    finally:
        blueprints.themes.cache_clear()


def theme_lines(result):
    return {i["field"]: (i["value"], i["matched"]) for i in result["interpreted"] if i["field"].startswith("theme_")}


def test_shells_in_a_forest_walk_are_read_said_back_and_built():
    result = director.interpret("a calm walk collecting shells in a pine forest")
    assert result["params"]["theme"] == {"collect": "shells"} and result["params"]["biome"] == "forest"
    assert theme_lines(result) == {"theme_collect": ("sea shells", "shells")}
    spec = director.build_blueprint("p-theme", "Theme", result["params"])
    assert any(e["asset_id"] == "builtin.shells" for e in spec["entities"])
    assert spec["objectives"][0]["label"] == "Collect sea shells"


def test_turrets_choose_the_guards_and_no_turrets_rules_enemies_out():
    asked = director.interpret("scavenge an industrial yard guarded by turrets")
    assert asked["params"]["theme"] == {"guard": "turrets"} and asked["params"]["hostile"]
    spec = director.build_blueprint("p-theme", "Theme", asked["params"])
    assert {e["asset_id"] for e in spec["entities"] if e["kind"] == "npc"} == {"builtin.sentry_turret"}
    refused = director.interpret("scavenge an industrial yard with no turrets")
    assert "theme" not in refused["params"] and not refused["params"].get("hostile")


def test_a_theme_the_game_would_not_use_is_not_said_back_and_changes_nothing():
    result = director.interpret("survival in a forest, collecting shells on the way")
    assert theme_lines(result) == {}
    plain = director.interpret("survival in a forest")
    assert director.build_blueprint("p-t", "T", result["params"]) == director.build_blueprint("p-t", "T", dict(plain["params"], seed=result["params"]["seed"]))


def _compiled(preset_id):
    return presets.compile_params(presets.gallery_preset(preset_id))["params"]


def test_next_to_new_game_choices_a_theme_counts_only_where_the_choices_use_it():
    prompt = "collecting shells, guarded by turrets"
    interpretation = director.interpret(prompt)
    walk = director.with_preset(prompt, _compiled("coastal-beacon"), interpretation)          # the gentle walk
    combat = director.with_preset(prompt, _compiled("foundry-escape"), interpretation)        # combat, no walk
    assert walk["params"]["theme"] == {"collect": "shells"}
    assert ("theme_collect", "sea shells", "shells") in [(u["field"], u["value"], u["matched"]) for u in walk["understood"]]
    assert combat["params"]["theme"] == {"guard": "turrets"}
    assert [u["field"] for u in combat["understood"] if u["field"].startswith("theme_")] == ["theme_guard"]


def test_the_hosted_reader_fills_themes_from_the_same_closed_list(tmp_path):
    from test_hosted_ai import ON, FakeClient, answer, reply
    from quanta_api.hosted_ai import SCHEMA, HostedInterpreter
    assert SCHEMA["properties"]["guard_theme"]["enum"][:-1] == list(blueprints.themes()["guard"])
    fake = FakeClient(reply(answer(biome="island", genre="exploration", lighting="day", collect_theme="flowers")))
    result = HostedInterpreter(tmp_path, env=ON, client=fake).interpret("pick flowers on an island")
    assert result["params"]["theme"] == {"collect": "flowers"} and result["params"]["gentle"]
    assert theme_lines(result) == {"theme_collect": ("wildflowers", None)}
    spec = director.build_blueprint("p-theme", "Theme", result["params"])
    assert any(e["asset_id"] == "builtin.flowers" for e in spec["entities"])
    # A guard theme without enemies changes nothing and is not said back.
    fake = FakeClient(reply(answer(guard_theme="turrets", hostiles=False)))
    quiet = HostedInterpreter(tmp_path, env=ON, client=fake).interpret("forest at dusk")
    assert theme_lines(quiet) == {}
    no_theme = {k: v for k, v in quiet["params"].items() if k != "theme"}
    assert director.build_blueprint("p-t", "T", quiet["params"]) == director.build_blueprint("p-t", "T", no_theme)
