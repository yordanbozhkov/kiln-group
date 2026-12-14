"""Improvement plan 3.1: genre content is data (content/blueprints/*.json), checked when read."""
import json
import shutil

import pytest

from quanta_engine import blueprints, director, semantic


def test_every_table_is_valid_for_every_biome():
    assert blueprints.check_all() == list(blueprints.GENRE_TABLES)
    assert set(blueprints.biomes()) == {"forest", "island", "industrial"}


@pytest.fixture()
def tables(tmp_path, monkeypatch):
    """A private copy of the tables, so a test can break one."""
    copy = tmp_path / "blueprints"
    shutil.copytree(blueprints.BLUEPRINT_DIR, copy)
    monkeypatch.setattr(blueprints, "BLUEPRINT_DIR", copy)
    blueprints.table.cache_clear()
    blueprints.biomes.cache_clear()
    yield copy
    blueprints.table.cache_clear()
    blueprints.biomes.cache_clear()


def _edit(path, change):
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.parametrize("change, reason", [
    (lambda t: t["objectives"][0].__setitem__("target_id", "nothing"), "targets unknown nothing"),
    (lambda t: t["entities"][0].__setitem__("asset", "builtin.no_such_asset"), "unknown asset"),
    (lambda t: t["entities"][0].__setitem__("item", "nothing"), "unknown item"),
    (lambda t: t.__setitem__("goal", "no_such_step"), "goal no_such_step"),
    (lambda t: t["items"][0].__setitem__("weight_kg", -1), "is invalid"),
    (lambda t: t["entities"][0].pop("count"), "needs both a count"),
])
def test_a_broken_table_is_refused_with_the_reason(tables, change, reason):
    _edit(tables / "survival.json", change)
    with pytest.raises(blueprints.BlueprintError, match=reason):
        blueprints.table("survival")


def test_a_loop_step_must_go_before_a_real_objective(tables):
    _edit(tables / "exploration.json", lambda t: t["loops"]["gathering"]["objectives_before"][0].__setitem__("before", "nowhere"))
    with pytest.raises(blueprints.BlueprintError, match="nowhere"):
        blueprints.table("exploration")


def test_content_changes_come_from_the_table_alone(tables):
    """A label, a quantity and a placement band changed in the table show up in the game; no Python edit needed."""
    def change(t):
        t["objectives"][0]["label"] = "Collect river stones"
        t["objectives"][0]["quantity"] = 4
        t["entities"][2]["quantity"] = 5
    _edit(tables / "survival.json", change)
    spec = director.build_blueprint("p-tbl", "Table", {"biome": "forest", "genre": "survival", "seed": 7})
    first = spec["objectives"][0]
    assert (first["label"], first["quantity"]) == ("Collect river stones", 4)
    assert all(e["quantity"] == 5 for e in spec["entities"] if e["id"].startswith("stone_"))
    assert not semantic.has_errors(semantic.validate_spec(spec))


def test_the_biome_table_fills_the_gentle_walk():
    for biome, keepsake in (("island", "shell"), ("forest", "flower"), ("industrial", "offcut")):
        spec = director.build_blueprint("p-gen", "Walk", {"biome": biome, "genre": "exploration", "seed": 2, "gentle": True})
        assert spec["objectives"][0]["target_id"] == keepsake
        assert any(e["id"] == keepsake + "_01" for e in spec["entities"])


@pytest.mark.parametrize("genre, biome, loops", [
    ("exploration", "forest", ["gathering"]), ("scavenging", "industrial", ["gathering"]), ("scavenging", "island", ["combat"]),
    ("survival", "forest", ["gathering", "crafting"]), ("exploration", "island", ["gathering", "crafting", "combat"]),
])
def test_a_one_goal_game_carries_only_what_its_goal_needs(genre, biome, loops):
    """2.10 leftovers (GD-2): with no quest list, items nothing needs are left out, with the pickups that give them."""
    spec = director.build_blueprint("p-one", "One", {"biome": biome, "genre": genre, "seed": 9, "loops": loops})
    assert len(spec["objectives"]) == 1
    assert not semantic.has_errors(semantic.validate_spec(spec))
    goal = spec["objectives"][0]
    by_id = {e["id"]: e for e in spec["entities"]}
    needed = {goal["target_id"]} if goal["type"] in ("collect", "craft") else set()
    needed |= {by_id[goal["target_id"]].get("requires_item")} - {None} if goal["target_id"] in by_id else set()
    grew = True
    while grew:
        before = len(needed)
        for r in spec["recipes"]:
            if r["output"]["item_id"] in needed:
                needed |= {i["item_id"] for i in r["inputs"]}
        needed |= {e["requires_item"] for e in spec["entities"] if e.get("item_id") in needed and "requires_item" in e}
        grew = len(needed) > before
    handed_out = {e["item_id"] for e in spec["entities"] if "item_id" in e}
    assert handed_out <= needed, "pickups for items nothing needs: %s" % sorted(handed_out - needed)


def test_a_guard_that_is_not_a_hostile_is_refused(monkeypatch, tmp_path):
    shutil.copytree(blueprints.BLUEPRINT_DIR, tmp_path / "b")
    path = tmp_path / "b" / "scavenging.json"
    table = json.loads(path.read_text(encoding="utf-8"))
    table["guard_assets"] = ["builtin.loot"]
    path.write_text(json.dumps(table), encoding="utf-8")
    monkeypatch.setattr(blueprints, "BLUEPRINT_DIR", tmp_path / "b")
    blueprints.table.cache_clear()
    blueprints.biomes.cache_clear()
    try:
        with pytest.raises(blueprints.BlueprintError, match="not a hostile"):
            blueprints.table("scavenging")
    finally:
        blueprints.table.cache_clear()
        blueprints.biomes.cache_clear()
