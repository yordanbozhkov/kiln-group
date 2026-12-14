"""Deterministic Kiln Director: transparent interpretation, explicit unsupported output, valid blueprints (AC02/AC12/AC15)."""
import pytest

from quanta_engine import commands, compiler, director, semantic
from quanta_engine.contracts import schema_errors


def test_provider_is_labelled_as_not_ai():
    assert director.PROVIDER["ai"] is False and director.PROVIDER["cost_per_job"] == 0
    assert "deterministic" in director.PROVIDER["label"].lower()


@pytest.mark.parametrize("prompt,biome,genre", [
    ("A forest survival game where I gather wood and craft a camp", "forest", "survival"),
    ("Explore a tropical island and find the rescue signal", "island", "exploration"),
    ("Scavenge supplies from an abandoned industrial facility", "industrial", "scavenging"),
    ("survival", "forest", "survival"),
    ("an island", "island", "exploration"),
])
def test_supported_prompts(prompt, biome, genre):
    out = director.interpret(prompt)
    assert out["status"] == "ok" and out["params"]["biome"] == biome and out["params"]["genre"] == genre
    assert all(i["source"] in ("keyword", "default", "choice", "template") for i in out["interpreted"])
    assert director.interpret(prompt)["params"] == out["params"]            # same prompt, same seed


def test_modifiers_are_reported():
    out = director.interpret("a large hilly forest survival game at dusk with dense trees and hostile drones")
    p = out["params"]
    assert (p["size_m"], p["elevation_m"], p["vegetation_density"], p["lighting"], p["hostile"]) == (512, 22, 0.85, "dusk", True)
    assert {i["field"] for i in out["interpreted"]} >= {"biome", "genre", "lighting", "size_m", "elevation_m", "vegetation_density", "hostile"}


@pytest.mark.parametrize("prompt,needle", [
    ("a multiplayer forest survival game", "Multiplayer"),
    ("forest survival with guns", "Ranged weapons"),
    ("island exploration with boats", "Vehicles"),
    ("forest survival at night with zombies", "Night lighting"),
    ("forest survival with base building", "Construction"),
    ("forest survival with hunger and thirst", "Thirst and stamina"),
])
def test_unsupported_mechanics_are_called_out(prompt, needle):
    out = director.interpret(prompt)
    assert any(needle in u["message"] for u in out["unsupported"])


def test_unfamiliar_prompt_requires_a_choice_instead_of_guessing():
    out = director.interpret("a racing game with dragons in space")
    assert out["status"] == "choice_required"
    assert out["choices"][0]["field"] == "template" and len(out["choices"][0]["options"]) == 3
    assert len(out["unsupported"]) >= 2
    chosen = director.interpret("a racing game with dragons in space", {"template": "forest-survival"})
    assert chosen["status"] == "ok" and chosen["params"]["biome"] == "forest"


def test_conflicting_prompt_requires_a_choice():
    out = director.interpret("a forest island survival game")
    assert out["status"] == "choice_required" and out["choices"][0]["field"] == "biome"
    assert set(out["choices"][0]["options"]) == {"forest", "island"}
    assert director.interpret("a forest island survival game", {"biome": "island"})["status"] == "ok"


@pytest.mark.parametrize("params", [
    {"biome": "forest", "genre": "survival", "seed": 1},
    {"biome": "island", "genre": "exploration", "seed": 2},
    {"biome": "industrial", "genre": "scavenging", "seed": 3, "hostile": True},
    {"biome": "island", "genre": "survival", "seed": 4, "lighting": "dusk"},
    {"biome": "industrial", "genre": "exploration", "seed": 5},
    {"biome": "forest", "genre": "scavenging", "seed": 6, "hostile": True, "vegetation_density": 0.2},
])
def test_every_biome_genre_combination_builds_a_valid_blueprint(params):
    spec = director.build_blueprint("p-dir", "Director", params, "test")
    assert schema_errors("game", spec) == []
    diags, world = semantic.validate_full(spec)
    assert not semantic.has_errors(diags), diags
    assert len(spec["objectives"]) >= 2
    for e in spec["entities"]:
        assert world.is_reachable(e["position"][0], e["position"][2], 3.0), e["id"]


def test_blueprint_is_deterministic():
    params = {"biome": "forest", "genre": "survival", "seed": 77}
    assert director.build_blueprint("p-a", "A", params) == director.build_blueprint("p-a", "A", dict(params))


@pytest.fixture(scope="module")
def spec():
    return director.build_blueprint("p-edit", "Edit", {"biome": "forest", "genre": "survival", "seed": 31})


@pytest.mark.parametrize("text,command", [
    ("set walk speed to 6", "module.configure"),
    ("set inventory capacity to 45", "module.configure"),
    ("make it dusk", "world.configure"),
    ("more trees", "world.configure"),
    ("set seed to 999", "world.configure"),
    ("add a crate at 8, 8", "entity.create"),
    ("rename the game to Emberwood", "game.describe"),
])
def test_edit_proposals_are_typed_valid_commands(spec, text, command):
    out = director.propose_edit(spec, text)
    assert out["status"] == "proposal" and out["requires_approval"] is True
    assert [c["command"] for c in out["commands"]] == [command]
    for c in out["commands"]:
        full = dict(c, command_version=1, project_id="p-edit", expected_revision=1, idempotency_key="proposal-test")
        commands.validate_command(full)
        commands.apply(spec, full)
    assert out["changes"] and out["summary"]


def test_destructive_proposals_are_flagged(spec):
    assert director.propose_edit(spec, "set seed to 5")["destructive"] is True
    assert director.propose_edit(spec, "make it overcast")["destructive"] is False
    prop = next(e["id"] for e in spec["entities"])
    assert director.propose_edit(spec, "delete %s" % prop)["destructive"] is True


@pytest.mark.parametrize("text", ["add vehicles", "enable construction", "make it multiplayer", "write me a poem",
                                  "set walk speed to 900", "move ghost_99 to 1, 1", "enable teleport"])
def test_unsupported_edits_never_produce_commands(spec, text):
    out = director.propose_edit(spec, text)
    assert out["status"] == "unsupported" and "commands" not in out and out["message"]


def test_showcases_are_regenerable_and_distinct():
    import json
    from quanta_engine import REPO_ROOT
    specs = [json.loads((REPO_ROOT / "content" / "showcases" / f"{n}.json").read_text(encoding="utf-8"))
             for n in ("afterlight", "last_coast", "sector_17")]
    assert {s["world"]["biome"] for s in specs} == {"forest", "island", "industrial"}
    assert len({s["genre"] for s in specs}) == 3
    for s in specs:
        diags, _ = semantic.validate_full(s)
        assert not semantic.has_errors(diags)
