"""Builder progress (starter pack spec 03, section 6): experience, levels, badges and setup quests.

The rules are pure functions over recorded facts; the API tests then check that the facts really come from what
the local database recorded, and from nothing else.
"""
import sqlite3

from conftest import OTHER_TOKEN, Api
from quanta_api import progress
from test_api import build, new_project


def facts(**rows):
    return dict({"worlds": [], "failed": [], "published": [], "launches": [], "edits": []}, **rows)


def world(project="p1", at="2026-01-01T10:00:00.000Z", checked=True, biome="forest", revision=1):
    return {"project_id": project, "revision": revision, "at": at, "checked": checked, "biome": biome}


# ---- rules ---------------------------------------------------------------------------------------------------

def test_level_thresholds_and_titles_follow_the_spec():
    assert [progress.threshold(n) for n in (1, 2, 3, 4)] == [100, 300, 600, 1000]
    assert [progress.level_for(xp) for xp in (0, 99, 100, 299, 300, 599, 600, 1000)] == [0, 0, 1, 1, 2, 2, 3, 4]
    assert [progress.title_for(n) for n in (0, 4, 5, 9, 10, 15, 20, 99)] == \
        ["Apprentice", "Apprentice", "Potter", "Potter", "Kiln keeper", "Master builder", "Legend", "Legend"]


def test_nothing_recorded_means_nothing_earned():
    out = progress.profile(facts(), ["forest", "island"])
    assert out["xp"] == 0 and out["level"] == 0 and out["next"] == {"level": 1, "title": "Apprentice", "at_xp": 100, "from_xp": 0, "remaining": 100}
    assert out["counts"] == {"worlds_fired": 0, "releases_shipped": 0, "plays_received": None} and out["plays_tracked"] is False
    assert not any(b["earned"] for b in out["badges"]) and out["quests"]["done"] == 0


def test_first_world_awards_once_and_the_daily_count_is_capped():
    day = ["2026-01-01T%02d:00:00.000Z" % h for h in range(10, 18)]                      # eight worlds in one day
    xp = {a["source"]: 0 for a in progress.experience(facts(worlds=[world(at=t) for t in day]))}
    for a in progress.experience(facts(worlds=[world(at=t) for t in day])):
        xp[a["source"]] += a["xp"]
    assert xp == {"first_world": 100, "world": 5 * 20, "check": 50, "quest": 25}            # 5 a day count; one project, one check
    two_days = [world(at=t) for t in day] + [world(at="2026-01-02T09:00:00.000Z")]
    assert sum(a["xp"] for a in progress.experience(facts(worlds=two_days)) if a["source"] == "world") == 6 * 20
    unchecked = progress.experience(facts(worlds=[world(checked=False)]))
    assert [a["source"] for a in unchecked] == ["first_world", "world", "quest"]           # no check, no check award


def test_check_is_once_per_project_and_release_once_per_revision():
    worlds = [world("p1"), world("p1", at="2026-01-02T10:00:00.000Z"), world("p2", at="2026-01-03T10:00:00.000Z")]
    published = [{"project_id": "p1", "revision": 1, "at": "2026-01-04T10:00:00.000Z"},
                 {"project_id": "p1", "revision": 1, "at": "2026-01-05T10:00:00.000Z"},      # published again: no second award
                 {"project_id": "p1", "revision": 2, "at": "2026-01-06T10:00:00.000Z"}]
    awards = progress.experience(facts(worlds=worlds, published=published))
    assert sum(1 for a in awards if a["source"] == "check") == 2
    assert sum(a["xp"] for a in awards if a["source"] == "release") == 2 * 80
    out = progress.profile(facts(worlds=worlds, published=published), ["forest"])
    assert out["counts"]["releases_shipped"] == 2 and out["xp"] == 100 + 3 * 20 + 2 * 50 + 2 * 80 + 2 * 25
    assert out["level"] == progress.level_for(out["xp"]) == 2 and out["next"]["remaining"] == 600 - out["xp"]


def test_setup_quests_are_per_project_and_award_once_each_for_the_builder():
    f = facts(worlds=[world("p1")], edits=[{"project_id": "p2", "at": "2026-01-02T00:00:00.000Z"}],
              launches=[{"kind": "playtest", "project_id": "p1", "at": "2026-01-03T00:00:00.000Z"},
                        {"kind": "play", "project_id": "p2", "at": "2026-01-04T00:00:00.000Z"},
                        {"kind": "play", "project_id": "p2", "at": "2026-01-05T00:00:00.000Z"}])
    assert [q["id"] for q in progress.quest_state(f, "p1") if q["done"]] == ["fire", "walk"]
    assert [q["id"] for q in progress.quest_state(f, "p2") if q["done"]] == ["change", "play"]
    assert [q["id"] for q in progress.quest_state(f) if q["done"]] == ["fire", "walk", "change", "play"]
    assert sum(a["xp"] for a in progress.experience(f) if a["source"] == "quest") == 4 * 25
    assert [q["title"] for q in progress.quest_state(f)] == \
        ["Fire your first world", "Walk into it", "Change one thing", "Play it", "Ship a release"]


def test_badges_need_the_real_thing():
    biomes = ["forest", "island", "industrial"]
    five = [world("p%d" % i, at="2026-01-0%dT10:00:00.000Z" % (i + 1), biome=biomes[i % 3]) for i in range(5)]
    got = {b["id"]: b for b in progress.badges(facts(worlds=five), biomes)}
    assert got["first-fire"]["earned"] and got["first-fire"]["earned_at"] == five[0]["at"]
    assert got["five-worlds"]["earned"] and got["five-worlds"]["earned_at"] == five[4]["at"]
    assert got["every-biome"]["earned"] and got["every-biome"]["need"] == 3 and got["every-biome"]["earned_at"] == five[2]["at"]
    assert not got["first-release"]["earned"] and got["first-release"]["have"] == 0
    same_project = {b["id"]: b for b in progress.badges(facts(worlds=[world("p1", at=w["at"]) for w in five]), biomes)}
    assert not same_project["five-worlds"]["earned"] and same_project["five-worlds"]["have"] == 1     # five builds of one project
    assert not {b["id"]: b for b in progress.badges(facts(worlds=five), [])}["every-biome"]["earned"]   # no ready biomes, no badge
    published = [{"project_id": "p1", "revision": n, "at": "2026-02-%02dT10:00:00.000Z" % n} for n in range(1, 12)]
    clean = {b["id"]: b for b in progress.badges(facts(published=published), biomes)}
    assert clean["check-perfect"]["earned"] and clean["check-perfect"]["earned_at"] == published[9]["at"]
    spoiled = facts(published=published, failed=[{"project_id": "p1", "revision": 3, "at": "x"}, {"project_id": "p1", "revision": 4, "at": "x"}])
    assert {b["id"]: b for b in progress.badges(spoiled, biomes)}["check-perfect"]["have"] == 9


# ---- API -----------------------------------------------------------------------------------------------------

def test_profile_starts_empty_and_counts_what_the_builder_really_did(api):
    start = api.get("/profile").json()
    assert start["xp"] == 0 and start["level"] == 0 and start["name"] == "Local builder" and start["named"] is False
    assert start["counts"]["plays_received"] is None and "local Kiln database" in start["counted_from"]

    project = new_project(api)
    assert api.get("/profile").json()["xp"] == 0                               # making a project earns nothing by itself
    build(api, project)
    after = api.get("/profile").json()
    # No runtime in this fixture, so Kiln Check did not run: first world 100, world 20, the "fire" quest 25.
    assert after["xp"] == 145 and after["level"] == 1 and after["counts"]["worlds_fired"] == 1
    assert {s["id"]: s["xp"] for s in after["sources"]} == {"first_world": 100, "world": 20, "check": 0, "release": 0, "quest": 25}
    assert [b["id"] for b in after["badges"] if b["earned"]] == ["first-fire"]
    every = next(b for b in after["badges"] if b["id"] == "every-biome")
    assert every["need"] == 3 and every["have"] == 1

    rev = api.command(project["id"], "game.describe", {"title": "Changed"}, 1).json()
    assert rev["revision"] == 2
    assert api.get("/profile").json()["xp"] == 170                             # "Change one thing"
    assert api.post(f"/projects/{project['id']}/releases", {"revision": 1, "confirm": True}).status_code == 200
    shipped = api.get("/profile").json()
    assert shipped["xp"] == 170 + 80 + 25 and shipped["counts"]["releases_shipped"] == 1
    assert "first-release" in [b["id"] for b in shipped["badges"] if b["earned"]]
    # Publishing the same revision again, or taking it down and putting it back, earns nothing more.
    release = api.get(f"/projects/{project['id']}/builds").json()["builds"][0]
    api.delete("/releases/" + release["id"])
    assert api.post(f"/projects/{project['id']}/releases", {"revision": 1, "confirm": True}).status_code == 200
    assert api.get("/profile").json()["xp"] == shipped["xp"]
    # Clearing New game notes never touches progress, and another account sees none of it.
    api.delete("/events")
    assert api.get("/profile").json()["xp"] == shipped["xp"]
    assert Api(api.client, OTHER_TOKEN).get("/profile").json()["xp"] == 0


def test_showcase_games_installed_by_kiln_do_not_count(api):
    project = new_project(api)
    build(api, project)
    assert api.get("/profile").json()["counts"]["worlds_fired"] == 1
    db = sqlite3.connect(api.client.app.state.settings.data_dir / "quanta.db")
    db.execute("UPDATE projects SET origin = '{\"kind\": \"showcase\", \"source\": \"content/showcases/afterlight.json\"}'")
    db.commit()
    db.close()
    out = api.get("/profile").json()
    assert out["xp"] == 0 and out["counts"]["worlds_fired"] == 0
    # A showcase has no setup quests of its own either: Kiln built and published it, not the builder.
    q = api.get(f"/projects/{project['id']}/quests").json()
    assert q["showcase"] is True and q["quests"] == [] and q["total"] == 0
    assert api.get("/projects").json()["projects"][0]["quests"] == {"done": 0, "total": 0, "dismissed": False}


def test_project_quests_list_dismiss_and_ownership(api):
    project = new_project(api)
    pid = project["id"]
    q = api.get(f"/projects/{pid}/quests").json()
    assert q["done"] == 0 and q["total"] == 5 and q["dismissed"] is False and q["check"]["state"] == "none"
    assert q["quests"][0]["action"] == {"label": "Open Game Studio", "href": f"/projects/{pid}/game"}
    listed = api.get("/projects").json()["projects"][0]
    assert listed["quests"] == {"done": 0, "total": 5, "dismissed": False} and listed["builds"] == 0
    assert listed["latest_build"] is None and listed["last_played"] is None

    build(api, project)
    q = api.get(f"/projects/{pid}/quests").json()
    assert [i["id"] for i in q["quests"] if i["done"]] == ["fire"] and q["check"]["state"] == "not_run"   # no runtime here
    play = next(i for i in q["quests"] if i["id"] == "play")
    assert play["action"]["href"].startswith("/games/r-")
    listed = api.get("/projects").json()["projects"][0]
    assert listed["quests"]["done"] == 1 and listed["builds"] == 1 and listed["latest_build"]["current"] is True

    assert api.put(f"/projects/{pid}/quests", {"dismissed": True}).json()["dismissed"] is True
    assert api.get("/projects").json()["projects"][0]["quests"]["dismissed"] is True
    assert api.put(f"/projects/{pid}/quests", {"dismissed": False}).json()["dismissed"] is False
    assert api.put(f"/projects/{pid}/quests", {"dismissed": "yes"}).status_code == 400
    other = Api(api.client, OTHER_TOKEN)
    assert other.get(f"/projects/{pid}/quests").status_code == 404
    assert other.put(f"/projects/{pid}/quests", {"dismissed": True}).status_code == 404


def test_kiln_check_results_become_objectives(api_runtime):
    project = new_project(api_runtime)
    build(api_runtime, project)
    q = api_runtime.get(f"/projects/{project['id']}/quests").json()
    assert q["check"]["state"] == "passed" and len(q["check"]["objectives"]) >= 1
    assert all(o["ok"] and o["label"] and o["label"] != o["id"] for o in q["check"]["objectives"])
    out = api_runtime.get("/profile").json()
    assert {s["id"]: s["xp"] for s in out["sources"]}["check"] == 50 and out["xp"] == 195


def test_options_settings_are_typed_and_validated(api):
    got = api.get("/settings").json()
    assert got["settings"]["ui_volume"] == 40 and got["settings"]["ui_sounds"] == "on" and got["settings"]["density"] == "comfortable"
    assert got["settings"]["display_name"] == "" and got["settings"]["shortcuts"] == {}
    assert got["shortcut_defaults"]["new_game"] == "n" and "1" in got["shortcut_reserved"]
    ok = api.put("/settings", {"ui_volume": 65, "ui_sounds": "off", "density": "compact", "display_name": "Ada", "shortcuts": {"play": "g"}})
    assert ok.status_code == 200 and ok.json()["settings"]["shortcuts"] == {"play": "g"}
    assert api.get("/profile").json()["name"] == "Ada"
    for bad in ({"ui_volume": 101}, {"ui_volume": "loud"}, {"ui_volume": True}, {"display_name": "x" * 41}, {"display_name": " pad "},
                {"shortcuts": {"play": "n"}},            # clashes with New game
                {"shortcuts": {"play": "1"}},            # reserved for studios and cards
                {"shortcuts": {"play": "ctrl+p"}}, {"shortcuts": {"teleport": "t"}}, {"shortcuts": "p"}, {"density": "tiny"}):
        assert api.put("/settings", bad).status_code == 422, bad
    assert api.get("/settings").json()["settings"]["ui_volume"] == 65           # a rejected change stores nothing
    assert api.delete("/settings").json()["settings"]["ui_volume"] == 40
