"""Improvement plan 3.3: one rule for world changes, whether they come from World Studio or Kiln Director (ENG-10)."""
import math

from quanta_engine import commands, director, semantic


def _spec(**params):
    return director.build_blueprint("p-wld", "World", dict({"biome": "forest", "genre": "survival", "seed": 5}, **params))


def _far(spec):
    return max(math.hypot(e["position"][0], e["position"][2]) for e in spec["entities"])


def _director(spec, text):
    proposal = director.propose_edit(spec, text)
    assert proposal["status"] == "proposal", proposal
    for cmd in proposal["commands"]:
        spec = commands.apply(spec, cmd)
    return spec


def test_a_bigger_map_from_the_director_spreads_the_content_out():
    small = _spec()
    big = _director(small, "make the world bigger")
    assert big["world"]["size_m"] == 512
    assert _far(big) > _far(small) * 1.5                 # not left in the centre of the bigger map
    assert not semantic.has_errors(semantic.validate_full(big)[0])


def test_making_it_day_removes_the_dusk_clock_and_dusk_brings_it_back():
    dusk = _spec(lighting="dusk")
    assert "time_limit" in dusk["session"]
    day = _director(dusk, "make it day")
    assert day["world"]["lighting"] == "day" and "time_limit" not in day["session"]
    again = _director(day, "make it dusk")
    assert again["session"]["time_limit"]["label"] == "Dark in"
    assert again["session"]["time_limit"]["seconds"] == dusk["session"]["time_limit"]["seconds"]


def test_a_gentle_walk_never_gets_a_clock():
    walk = director.build_blueprint("p-wlk", "Walk", {"biome": "island", "genre": "exploration", "seed": 2, "gentle": True})
    dusk, _ = director.change_world(walk, dict(walk["world"], lighting="dusk"))
    assert "time_limit" not in dusk["session"]


def test_world_studio_and_the_director_give_the_same_result(api):
    project = api.post("/projects", {"template_id": "forest-survival"}).json()
    pid, spec = project["id"], project["spec"]
    by_studio = api.post(f"/projects/{pid}/world", {"world": dict(spec["world"], size_m=512), "expected_revision": 1})
    assert by_studio.status_code == 200, by_studio.text
    assert by_studio.json()["relayout"] is True
    by_director = _director(spec, "make the world bigger")
    assert by_studio.json()["spec"]["entities"] == by_director["entities"]
