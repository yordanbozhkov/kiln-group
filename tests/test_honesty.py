"""Phase 2 of the improvement plan: checks that say what the game really needs, and options that really work."""
import copy

import pytest

from quanta_engine import director, semantic


@pytest.fixture()
def survival():
    return director.build_blueprint("p-hon", "Honest", {"biome": "forest", "genre": "survival", "seed": 11})


def codes(spec):
    return {d["code"] for d in semantic.validate_spec(spec)}


def _supply(spec, item):
    return sum(e["quantity"] for e in spec["entities"] if e["kind"] in ("resource", "loot") and e.get("item_id") == item)


def test_the_generated_game_is_still_clean(survival):
    assert not semantic.has_errors(semantic.validate_spec(survival))


def test_holding_items_after_crafting_needs_more_than_holding_them_before(survival):
    """ENG-9: "hold N" after a craft that used the same item needs N on top of what the craft used."""
    spec = copy.deepcopy(survival)
    stone = _supply(spec, "stone")
    # Hold all the stone first, then craft (which uses some of it): the same stones count twice, which is fine.
    spec["objectives"] = [o for o in spec["objectives"] if o["type"] != "collect" or o["target_id"] != "stone"]
    spec["objectives"].insert(0, {"id": "hold_stone", "type": "collect", "target_id": "stone", "quantity": stone, "label": "Hold the stone"})
    assert "supply.insufficient" not in codes(spec)
    # Craft first, then ask to hold all of it: the stone the axe used is gone.
    moved = spec["objectives"].pop(0)
    spec["objectives"].insert(len(spec["objectives"]) - 2, moved)
    assert "supply.insufficient" in codes(spec)


def test_carrying_is_judged_at_one_moment_not_as_the_sum_of_every_need(survival):
    spec = copy.deepcopy(survival)
    inventory = next(m for m in spec["modules"] if m["id"] == "inventory")
    weights = {i["id"]: i["weight_kg"] for i in spec["items"]}
    biggest = max([weights[o["target_id"]] * o["quantity"] for o in spec["objectives"] if o["type"] == "collect"]
                  + [sum(weights[i["item_id"]] * i["quantity"] for i in r["inputs"]) for r in spec["recipes"]])
    inventory["config"]["capacity_kg"] = biggest
    assert "supply.capacity" not in codes(spec)
    inventory["config"]["capacity_kg"] = biggest * 0.99
    assert "supply.capacity" in codes(spec)


def test_a_defeat_objective_with_harmless_attacks_is_refused():
    spec = director.build_blueprint("p-hon2", "Sentries", {"biome": "forest", "genre": "survival", "size_m": 512, "seed": 1,
                                                          "loops": ["gathering", "crafting", "combat", "quests"]})
    assert any(o["type"] == "defeat" for o in spec["objectives"])
    assert "combat.no_damage" not in codes(spec)
    next(m for m in spec["modules"] if m["id"] == "combat")["config"]["damage"] = 0
    assert "combat.no_damage" in codes(spec)


def test_the_rule_editor_offers_only_events_the_runtime_raises(api):
    """Timers were hidden while the runtime had none (2.9); runtime 0.1.2 runs them (3.4), so they are offered."""
    from quanta_engine import semantic
    options = api.get("/capabilities").json()["rule_options"]
    assert not semantic.UNSUPPORTED_EVENTS
    assert "timer.completed" in options["event"] and "entity.destroyed" in options["event"]
    assert {"entity_is", "entity_kind_is"} <= set(options["condition"])
    assert {"win_session", "fail_session"} <= set(options["action"])


# ---- 1.8: a Director proposal is one change ---------------------------------------------------------------------

def _project(api):
    return api.post("/projects", {"template_id": "forest-survival", "name": "Batch"}).json()


def test_a_compound_director_request_is_one_revision_and_one_undo(api):
    project = _project(api)
    pid = project["id"]
    proposal = api.post(f"/projects/{pid}/director", {"text": "make it dusk and set walk speed to 6"}, idem=False).json()
    assert proposal["status"] == "proposal" and len(proposal["commands"]) >= 2 and proposal["blocked"] == []
    body = {"commands": [{"command": c["command"], "parameters": c["parameters"]} for c in proposal["commands"]],
            "expected_revision": 1, "idempotency_key": "director-batch-0001"}
    applied = api.post(f"/projects/{pid}/director/apply", body, idem=False)
    assert applied.status_code == 200, applied.text
    assert applied.json()["revision"] == 2                      # one revision for the whole request
    again = api.post(f"/projects/{pid}/director/apply", body, idem=False)
    assert again.json().get("replayed") and again.json()["revision"] == 2
    spec = applied.json()["spec"]
    assert spec["world"]["lighting"] == "dusk"
    undone = api.post(f"/projects/{pid}/undo", {"expected_revision": 2})
    assert undone.status_code == 200, undone.text
    after = api.get(f"/projects/{pid}").json()["spec"]
    assert after["world"]["lighting"] == project["spec"]["world"]["lighting"]
    assert after["modules"] == project["spec"]["modules"]       # the walk speed went back too


def test_a_director_batch_that_fails_part_way_changes_nothing(api):
    project = _project(api)
    pid = project["id"]
    proposal = api.post(f"/projects/{pid}/director", {"text": "make it dusk"}, idem=False).json()
    good = {"command": proposal["commands"][0]["command"], "parameters": proposal["commands"][0]["parameters"]}
    bad = {"command": "entity.delete", "parameters": {"entity_id": "no_such_entity"}}
    r = api.post(f"/projects/{pid}/director/apply", {"commands": [good, bad], "expected_revision": 1,
                                                     "idempotency_key": "director-batch-0002"}, idem=False)
    assert r.status_code in (400, 422), r.text
    assert api.get(f"/projects/{pid}").json()["current_revision"] == 1
