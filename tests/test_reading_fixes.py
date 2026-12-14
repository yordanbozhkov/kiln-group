"""Reading and Director fixes from the 2026-12-14 review (improvement plan 1.1 to 1.7). Pure Python, no Godot."""
from quanta_engine import director, presets


def read(text):
    return director.interpret(text, {})


def matched(text):
    r = read(text)
    assert r["status"] == "ok", (text, r["choices"])
    return presets.match(r["params"], asked=presets.asked_fields(r["interpreted"]))


def edit(spec, text):
    return director.propose_edit(spec, text)


def industrial_spec():
    return director.build_blueprint("p-test", "Test", {"biome": "industrial", "genre": "scavenging", "hostile": True, "seed": 5})


# ---- 1.1 negation ends at a preposition, "and", or the first word a table knows -------------------------------------
def test_no_enemies_in_the_forest_keeps_the_forest():
    for text, biome in (("no enemies in the forest", "forest"), ("survive without enemies on an island", "island"),
                        ("not too big forest", "forest"), ("no enemies and a beach", "island")):
        r = read(text)
        assert r["params"].get("biome") == biome, (text, r["params"])
        assert not any(n["field"] == "biome" for n in r["negated"]), text


def test_or_carries_negation_and_a_leading_preposition_does_not_stop_it():
    r = read("no enemies or drones in a forest")
    assert r["params"]["biome"] == "forest" and r["params"]["peaceful"] is True and "hostile" not in r["params"]
    assert read("survival but not in a forest")["params"]["biome"] != "forest"
    assert read("a forest at dusk, nothing to fight")["params"]["peaceful"] is True


# ---- 1.4 gentle wording chooses the walk, keepsakes are not "unsupported" -------------------------------------------
def test_calm_walk_wording_chooses_the_gentle_game():
    for text in ("a calm walk through the woods at sunset", "a peaceful walk picking flowers in the forest",
                 "collect shells on a quiet beach"):
        r = read(text)
        assert r["params"]["genre"] == "exploration" and r["params"].get("gentle") is True and "hostile" not in r["params"], text
        assert r["unsupported"] == [] and r["understanding"] == "full", text
        found = matched(text)
        assert found["preset"]["loops"] == ["gathering", "quests"], text
    assert matched("collect shells on a quiet beach")["preset"]["preset_id"] == "coastal-beacon"


def test_gentle_words_without_a_setting_choose_nothing_and_are_said_back():
    r = read("dinosaurs dating sim with lava and flowers")
    assert r["status"] == "choice_required" and "flowers" in r["unrecognised"]
    assert "genre" not in r["params"]


def test_quest_and_cabin_are_not_unsupported_words():
    assert read("an island quest")["unsupported"] == []
    assert [u["term"] for u in read("a forest cabin")["unsupported"]] == []
    assert [u["term"] for u in read("survive in the woods and build a cabin")["unsupported"]] == ["build a cabin"]


def test_gentle_game_built_without_loops_has_no_crafting_or_combat():
    spec = director.build_blueprint("p-g", "Walk", read("a calm walk through the woods")["params"])
    kinds = {o["type"] for o in spec["objectives"]}
    assert "craft" not in kinds and "defeat" not in kinds and spec["recipes"] == []


# ---- 1.5 the gallery match respects enemies ----------------------------------------------------------------------
def test_asking_for_enemies_never_lands_on_a_game_without_combat():
    found = matched("a forest camp with enemies at dusk")
    assert "combat" in found["preset"]["loops"]
    assert "combat" not in matched("no enemies in the forest")["preset"]["loops"]


# ---- 1.6 day words, glued units, ruled-out modifiers --------------------------------------------------------------
def test_bare_day_is_not_a_lighting_word():
    r = read("survive 3 days in the forest at dusk")
    assert r["status"] == "ok" and r["params"]["lighting"] == "dusk"
    assert [u["term"] for u in r["unsupported"]] == ["3 days"]
    assert read("a sunny day in the factory")["params"]["lighting"] == "day"


def test_glued_units_are_read():
    assert read("a 512m island")["params"]["size_m"] == 512
    r = read("a 2km forest")
    assert r["params"]["size_m"] == 512 and [u["term"] for u in r["unsupported"]] == ["2 km"]


def test_ruled_out_modifiers_are_applied():
    assert read("a forest with no hills")["params"]["elevation_m"] == 4
    assert read("not too big forest")["params"]["size_m"] == 256


# ---- 1.2 and 1.3 Director: rename first and cleaned, hostile edits refused -----------------------------------------
def test_rename_comes_before_every_other_edit():
    spec = industrial_spec()
    for text, title in (("rename the game to New World", "New World"), ("rename the game to Darker Days", "Darker Days"),
                        ("ok, rename the game to Fog and Fire", "Fog and Fire")):
        r = edit(spec, text)
        assert [(c["label"], c["after"]) for c in r["changes"]] == [("Title", title)], text
    both = edit(spec, "make it dusk and rename the game to Fog and Fire")
    assert [c["label"] for c in both["changes"]] == ["Lighting", "Title"]


def test_director_rename_goes_through_the_title_cleaner():
    r = edit(industrial_spec(), "rename the game to ‮evil​ name")
    assert r["changes"][0]["after"] == "evil name"


def test_faster_or_harder_about_a_hostile_never_changes_the_player():
    spec = industrial_spec()
    for text in ("make the drones move faster", "make the enemies harder", "the sentry should hit harder"):
        r = edit(spec, text)
        assert r["status"] == "unsupported" and not r.get("changes"), text
        assert "sentry drone" in str(r.get("message") or r.get("refused")), text
    assert edit(spec, "move the drone to 10, 20")["status"] == "proposal"
    assert edit(spec, "walk faster")["changes"][0]["label"].startswith("Walk speed")


def test_decimal_commas_and_long_seeds_are_refused_not_misread():
    spec = industrial_spec()
    assert "point" in str(edit(spec, "set density to 0,8").get("message"))
    assert "2147483647" in str(edit(spec, "set seed to 123456789012").get("message"))
    dusk = director.build_blueprint("p-d", "Dusk", {"biome": "forest", "genre": "survival", "lighting": "dusk", "seed": 3})
    assert [(c["label"], c["after"]) for c in edit(dusk, "make it day")["changes"]] == [("Lighting", "day")]


# ---- 1.7 sentry objectives in route order; the clock is sized from the whole route ----------------------------------
def test_sentry_objectives_are_named_in_route_order():
    for seed in range(1, 13):
        params = {"biome": "forest", "genre": "survival", "size_m": 512, "seed": seed,
                  "loops": ["gathering", "crafting", "combat", "quests"]}
        spec = director.build_blueprint("p-s", "S", params)
        defeats = [o for o in spec["objectives"] if o["type"] == "defeat"]
        assert [o["id"] for o in defeats] == ["defeat_sentry", "defeat_sentry_02"][:len(defeats)], seed
        assert [o["label"] for o in defeats][:1] == ["Disable the sentry drone"], seed


def test_time_limit_is_estimated_before_quest_steps_are_dropped():
    base = {"biome": "forest", "genre": "survival", "lighting": "dusk", "seed": 11}
    one_goal = director.build_blueprint("p-t", "T", dict(base, loops=["gathering", "crafting"]))
    full = director.build_blueprint("p-t", "T", dict(base, loops=["gathering", "crafting", "quests"]))
    assert len(one_goal["objectives"]) == 1 < len(full["objectives"])
    assert one_goal["session"]["time_limit"]["seconds"] == full["session"]["time_limit"]["seconds"]
