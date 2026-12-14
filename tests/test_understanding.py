"""What the keyword interpreter and the Kiln Director read, and what they say they did not read.

These follow the 2026-12-13 review: negation, plurals, misspellings shown as such, non-English text, counts, words
that changed nothing, compound and relative edit requests, and refusals that offer the nearest supported edit.
"""
import importlib.util
from pathlib import Path

import pytest

from quanta_engine import commands, director, presets
from quanta_engine.reading import Reading, is_plural_of

ROOT = Path(__file__).resolve().parents[1]


def read(text, choices=None):
    return director.interpret(text, choices or {})


def sources(result):
    return {i["field"]: (i["value"], i["source"], i["matched"]) for i in result["interpreted"]}


# ---- reading words ---------------------------------------------------------------------------------------------
def test_plurals_match_one_way_only():
    assert is_plural_of("factories", "factory") and is_plural_of("drones", "drone") and is_plural_of("boxes", "box")
    assert not is_plural_of("factory", "factories") and not is_plural_of("as", "a") and not is_plural_of("class", "clas")
    assert read("set among old factories")["params"]["biome"] == "industrial"


def test_a_word_after_no_is_not_a_request():
    quiet = read("a peaceful island walk with no enemies")
    assert quiet["params"]["biome"] == "island" and "hostile" not in quiet["params"] and quiet["params"]["peaceful"] is True
    assert sources(quiet)["hostile"][0] == "none"
    moved = read("survival, not a forest, set among old factories")
    assert moved["params"]["biome"] == "industrial" and {"field": "biome", "value": "forest", "matched": "forest"} in moved["negated"]
    # A default never picks what the words ruled out.
    assert read("survival but not in a forest")["params"]["biome"] != "forest"
    # "avoid the drones" asks for drones; a clause boundary ends the reach of "no".
    assert read("loot a refinery, avoid the drones")["params"]["hostile"] is True
    assert read("no fog. forest survival with drones")["params"].get("hostile") is True


def test_close_misspellings_are_read_and_shown_as_such():
    result = read("a forrest survivel game")
    assert result["params"]["biome"] == "forest" and result["params"]["genre"] == "survival"
    assert sources(result)["biome"] == ("forest", "close_match", "forrest")
    assert sources(result)["genre"] == ("survival", "close_match", "survivel")
    # Real words one letter from a term are never bent into it, and short words are never bent at all.
    for text in ("things explode on an island", "savage island", "inland forest", "a dessert island", "the cost of a forest"):
        assert all(source != "close_match" for _, source, _ in sources(read(text)).values()), text


def test_everyday_words_no_longer_set_things():
    plain = read("an open level in a power plant")
    assert plain["params"]["biome"] == "industrial"
    assert "vegetation_density" not in plain["params"] and "elevation_m" not in plain["params"]
    garden = read("a garden with plants and a pond")
    assert garden["status"] == "choice_required" and "biome" not in garden["params"]
    assert "size_m" not in read("a forest game for my little brother")["params"]


def test_words_that_changed_nothing_are_listed():
    result = read("minecraft but in a factory with unicorns")
    assert result["unrecognised"] == ["minecraft", "unicorns"] and result["understanding"] == "partial"
    assert read("forest survival")["unrecognised"] == [] and read("forest survival")["understanding"] == "full"
    assert read("survival on an island with no trees")["unrecognised"] == ["no trees"]
    nothing = read("somthing fun")
    assert nothing["status"] == "choice_required" and nothing["understanding"] == "none"
    assert [n["code"] for n in nothing["notes"]] == ["nothing_matched"]


@pytest.mark.parametrize("text", ["Un juego de supervivencia en un bosque donde recoges madera",
                                  "\u0418\u0433\u0440\u0430 \u0437\u0430 \u043e\u0446\u0435\u043b\u044f\u0432\u0430\u043d\u0435 \u0432 \u0433\u043e\u0440\u0430",
                                  "\u68ee\u3067\u30b5\u30d0\u30a4\u30d0\u30eb\u3059\u308b\u30b2\u30fc\u30e0", "Ein \u00dcberlebensspiel im Wald"])
def test_other_languages_get_a_plain_notice_not_a_guess(text):
    result = read(text)
    assert result["status"] == "choice_required" and [n["code"] for n in result["notes"]] == ["language"]
    assert "English" in result["notes"][0]["message"] and result["unrecognised"] == []


def test_counts_and_sizes_are_said_not_quietly_rounded():
    result = read("huge forest survival, 2 km map, 50 enemies, 10 recipes")
    said = {u["term"]: u["message"] for u in result["unsupported"]}
    assert "512 m" in said["2 km"] and "Counts" in said["50 enemies"] and "Counts" in said["10 recipes"]
    assert result["params"]["size_m"] == 512
    assert read("forest survival on a 512 m map")["params"]["size_m"] == 512
    assert "aren't supported" in {u["term"]: u["message"] for u in read("forest survival 300 m wide")["unsupported"]}["300 m"]


def test_every_unsupported_word_is_named():
    result = read("island survival with boats, sharks and a helicopter")
    assert {"boats", "sharks", "helicopter"} <= {u["term"] for u in result["unsupported"]} | set(result["unrecognised"])
    kinds = read("dinosaurs dating sim with lava and flowers")
    assert {"dinosaurs", "dating sim", "lava"} <= {u["term"] for u in kinds["unsupported"]}
    assert "flowers" in kinds["unrecognised"]       # a keepsake word, but with no setting it chose nothing (plan 1.4)
    assert not any(u["term"] == "enemies" for u in read("forest survival with no zombies")["unsupported"])


def test_a_choice_still_open_keeps_what_the_words_asked_for():
    result = read("a big world with mountains")
    assert result["status"] == "choice_required"
    assert result["params"]["size_m"] == 512 and result["params"]["elevation_m"] == 22


def test_reading_handles_odd_text():
    for text in ("", "   ", "!!!", "no", "not", "1 2 3", "a" * 5000, "no no no no", "don't", "\u200b\u200b"):
        Reading(text).unrecognised()
        director.read_description(text)


# ---- description next to New game choices ---------------------------------------------------------------------------
def test_conflicts_name_the_field_and_do_not_blame_the_builder():
    compiled = presets.compile_params(presets.blank_preset())           # forest, survival, dusk, small, no combat
    text = "A sunny island with drones"
    result = director.with_preset(text, compiled["params"], director.interpret(text, {"biome": "forest", "genre": "survival", "lighting": "dusk"}))
    by_field = {c["field"]: c for c in result["conflicts"]}
    assert set(by_field) == {"biome", "lighting", "loops"}
    assert by_field["biome"]["mentioned"] == "island" and by_field["biome"]["kept"] == "forest"
    assert all("your choices" not in c["message"] for c in result["conflicts"])
    agree = "A forest at dusk, nothing to fight"
    same = director.with_preset(agree, compiled["params"], director.interpret(agree, {"biome": "forest", "genre": "survival", "lighting": "dusk"}))
    assert same["conflicts"] == [] and {u["field"] for u in same["understood"]} == {"biome", "lighting", "loops"}
    assert same["understanding"] == "full"
    lost = "qwerty zxcvb"
    none = director.with_preset(lost, compiled["params"], director.interpret(lost, {"biome": "forest", "genre": "survival", "lighting": "dusk"}))
    assert none["understanding"] == "none" and none["unrecognised"] == ["qwerty", "zxcvb"]
    assert [n["code"] for n in none["notes"]] == ["nothing_matched"]


def test_a_default_never_steers_the_preset_match():
    result = read("forest survival")                                    # lighting "day" is a default here, not a request
    asked = presets.asked_fields(result["interpreted"])
    assert asked == {"biome", "genre"}
    strict = presets.match(result["params"], asked=asked)
    loose = presets.match(result["params"])
    assert strict["preset"] is not None and loose["preset"] is not None
    assert "time_of_day" not in strict["known"] and "time_of_day" in loose["known"]
    quiet = read("a peaceful island exploration with no enemies")
    found = presets.match(quiet["params"], asked={i["field"] for i in quiet["interpreted"] if i["source"] != "default"})
    assert "combat" not in found["preset"]["loops"]


# ---- Kiln Director edits --------------------------------------------------------------------------------------------
@pytest.fixture()
def yard():
    return director.build_blueprint("p-000000000001", "Yard", {"biome": "industrial", "genre": "scavenging", "hostile": True,
                                                                "lighting": "overcast", "seed": 5})


def applied(spec, proposal):
    for command in proposal["commands"]:
        spec = commands.apply(spec, command)
    return spec


def test_compound_requests_apply_every_part(yard):
    both = director.propose_edit(yard, "set walk speed to 6 and make it dusk")
    assert [c["label"] for c in both["changes"]] == ["Walk speed (m/s)", "Lighting"] and both["skipped"] == []
    after = applied(yard, both)
    assert after["world"]["lighting"] == "dusk"
    assert next(m for m in after["modules"] if m["id"] == "movement")["config"]["walk_speed"] == 6.0
    three = director.propose_edit(yard, "set walk speed to 7, jump height to 2 and add a barrel at 5, 5")
    assert len(three["changes"]) == 3 and len(three["commands"]) == 2      # two movement changes travel as one command
    movement = next(m for m in applied(yard, three)["modules"] if m["id"] == "movement")["config"]
    assert movement["walk_speed"] == 7.0 and movement["jump_height"] == 2.0


def test_a_part_that_is_not_understood_is_named_not_dropped(yard):
    result = director.propose_edit(yard, "set walk speed to 6 and give me a jetpack")
    assert result["status"] == "proposal" and len(result["commands"]) == 1
    assert [s["text"] for s in result["skipped"]] == ["give me a jetpack"]


def test_relative_wording_and_units(yard):
    assert director.propose_edit(yard, "make the player walk faster")["changes"][0]["after"] == 5.6
    assert director.propose_edit(yard, "a bit darker please")["changes"][0]["after"] == "dusk"
    assert director.propose_edit(yard, "make the world bigger")["changes"][0]["after"] == 512
    assert director.propose_edit(yard, "set jump height to 2.5m")["changes"][0]["after"] == 2.5
    assert director.propose_edit(yard, "set walk speed to 6 m/s")["changes"][0]["after"] == 6.0
    assert director.propose_edit(yard, "set vegetation density to 80%")["changes"][0]["after"] == 0.8
    dusk = dict(yard, world=dict(yard["world"], lighting="dusk"))
    darkest = director.propose_edit(dusk, "make it darker")
    assert darkest["status"] == "unsupported" and "Night" in darkest["message"]


def test_things_can_be_named_the_way_a_person_names_them(yard):
    gone = director.propose_edit(yard, "remove the drone")
    assert gone["commands"][0] == {"command": "entity.delete", "parameters": {"entity_id": "sentry_01"}} and gone["destructive"]
    unclear = director.propose_edit(yard, "remove the crate")
    assert unclear["status"] == "unsupported" and "Say which one" in unclear["message"]
    assert director.propose_edit(yard, "add a shed at 30, 40")["commands"][0]["parameters"]["kind"] == "building"
    missing = director.propose_edit(yard, "add a spaceship at 1, 2")
    assert missing["status"] == "unsupported" and "You can place:" in missing["message"]


def test_refusals_offer_the_nearest_supported_edits(yard):
    harder = director.propose_edit(yard, "make it harder")
    assert harder["status"] == "unsupported" and harder["suggestions"] and all(s.startswith("set ") for s in harder["suggestions"])
    more = director.propose_edit(yard, "add more enemies")
    assert "can't add enemies" in more["message"] and "delete sentry_01" in more["suggestions"]
    night = director.propose_edit(yard, "make it night")
    assert "Night" in night["message"] and night["suggestions"] == ["make it day", "make it dusk"]
    # Every suggestion is itself a request the Director accepts.
    for refusal in (harder, more, night):
        for suggestion in refusal["suggestions"]:
            assert director.propose_edit(yard, suggestion)["status"] == "proposal", suggestion
    assert director.propose_edit(yard, "hello there")["suggestions"] == []
    assert "not a chat assistant" in director.propose_edit(yard, "hello there")["note"]


def test_a_rename_keeps_its_whole_title(yard):
    result = director.propose_edit(yard, "rename the game to Salt, Sand and Rust")
    assert result["changes"] == [{"label": "Title", "before": "Yard", "after": "Salt, Sand and Rust"}]


def test_no_change_is_said_plainly(yard):
    same = director.propose_edit(yard, "make it overcast")
    assert same["status"] == "unsupported" and "already" in same["message"]


# ---- the newcomer set -----------------------------------------------------------------------------------------------
def test_newcomer_descriptions_meet_the_recorded_floor():
    spec = importlib.util.spec_from_file_location("eval_newcomer", ROOT / "scripts" / "eval_newcomer.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    report = mod.main()
    assert report["sets"]["development"]["strict_rate"] == 1.0
    assert report["sets"]["fresh"]["strict_rate"] >= 0.9


def test_a_vehicle_that_is_only_backstory_is_not_called_unsupported():
    wrecked = director.interpret("I wake up on an island after my boat sank and must signal a rescue ship", {})
    assert wrecked["unsupported"] == [] and wrecked["params"]["biome"] == "island"
    note = next(n for n in wrecked["notes"] if n["code"] == "story_detail")
    assert note["terms"] == ["boat", "ship"] and "part of the story" in note["message"]
    asked = director.interpret("my boat sank, I want to repair it and sail between islands", {})
    assert [u["term"] for u in asked["unsupported"]] == ["boat"] and not [n for n in asked["notes"] if n["code"] == "story_detail"]
    plain = director.interpret("sail a boat between islands", {})
    assert [u["term"] for u in plain["unsupported"]] == ["boat"]
