"""Presets and the capability registry (starter pack spec 01): the check, the compiler mapping and the API."""
import copy
import json
import sqlite3
import subprocess
import sys

import pytest

from conftest import OTHER_TOKEN, ROOT, TOKEN, Api
from quanta_engine import director, presets, semantic
from quanta_engine.contracts import schema_errors

LAUNCH = [p["preset_id"] for p in presets.gallery() if "launch" in p.get("tags", [])]


def blank(**changes):
    preset = presets.blank_preset()
    for key, value in changes.items():
        if isinstance(value, dict):
            preset[key] = dict(preset[key], **value)
        else:
            preset[key] = value
    return preset


# ---- data --------------------------------------------------------------------------------------------------

def test_registry_and_presets_meet_their_contracts():
    assert schema_errors("capability-registry", presets.registry()) == []
    assert len(presets.gallery()) == 12
    for preset in presets.gallery():
        assert schema_errors("preset", preset) == [], preset["preset_id"]
    assert schema_errors("preset", presets.blank_preset()) == []


def test_validate_presets_script_passes():
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate_presets.py")], capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-2000:]
    assert proc.stdout.strip().endswith("OK")


def test_seven_launch_presets_and_this_repo_has_no_settlement():
    assert len(LAUNCH) == 7
    settlement = next(c for c in presets.registry()["capabilities"] if (c["dimension"], c["value"]) == ("genre", "settlement"))
    assert settlement["support"]["godot"]["status"] == "coming"          # the game contract here has no settlement genre
    showcases = {p.stem for p in (ROOT / "content" / "showcases").glob("*.json")}
    for preset in presets.gallery():
        assert preset.get("showcase_id") in showcases | {None}, preset["preset_id"]


def test_every_ready_or_preview_option_is_backed_by_the_contracts():
    """A status is data, but ready must mean something: its mapping names real contract values and real modules."""
    from quanta_engine import catalogue
    from quanta_engine.contracts import schema
    world, game = schema("world")["properties"], schema("game")["properties"]
    support = catalogue.module_registry()["support"]
    for cap in presets.registry()["capabilities"]:
        godot = cap["support"]["godot"]
        if godot["status"] not in ("ready", "preview"):
            continue
        for key, value in godot.get("maps_to", {}).items():
            if key == "module":
                assert support[value] in ("supported", "experimental"), (cap["value"], value)
            elif key in ("world.biome", "world.size_m", "world.lighting"):
                assert value in world[key.split(".")[1]]["enum"], (cap["value"], key)
            elif key == "game.genre":
                assert value in game["genre"]["enum"]
        for mid in godot.get("requires_modules", []):
            assert support[mid] in ("supported", "experimental"), (cap["value"], mid)


# ---- the check ---------------------------------------------------------------------------------------------

def test_check_all_ready():
    result = presets.check(presets.blank_preset())
    assert result["overall"] == "ready" and result["can_generate"] is True
    assert result["blocking"] == [] and result["limits"] == []
    assert [c["dimension"] for c in result["choices"]][:3] == ["camera", "genre", "loop"]
    assert result["registry_version"] == presets.registry_version()


def test_check_unknown_value_is_unavailable_never_ready():
    result = presets.check(blank(world={"biome": "moon"}))
    choice = next(c for c in result["choices"] if c["dimension"] == "biome")
    assert choice["status"] == "unavailable" and choice["note"] == presets.UNKNOWN_NOTE
    assert result["overall"] == "unavailable" and result["can_generate"] is False


def test_check_preview_only_still_generates_and_lists_the_limit():
    result = presets.check(blank(platforms=["windows", "linux"]))
    assert result["overall"] == "preview" and result["can_generate"] is True
    assert [c["value"] for c in result["limits"]] == ["linux"] and result["limits"][0]["note"]
    assert result["blocking"] == []


def test_check_coming_plus_ready_blocks_and_names_only_the_coming_choice():
    result = presets.check(blank(loops=["gathering", "construction", "quests"]))
    assert result["overall"] == "coming" and result["can_generate"] is False
    assert [(c["dimension"], c["value"]) for c in result["blocking"]] == [("loop", "construction")]
    assert {c["status"] for c in result["choices"] if c["value"] != "construction"} == {"ready"}


def test_check_unavailable_outranks_coming():
    result = presets.check(blank(art_style="realistic", camera="third_person"))
    assert result["overall"] == "unavailable" and result["can_generate"] is False
    assert {c["value"]: c["status"] for c in result["blocking"]} == {"realistic": "unavailable", "third_person": "coming"}


def test_check_other_engines_are_not_ready_in_v1():
    result = presets.check(presets.blank_preset(), "unity")
    assert result["can_generate"] is False and all(c["alternatives"] == [] or c["alternatives"] == ["godot"] for c in result["choices"])
    coming_here = presets.check(blank(camera="third_person"))
    assert next(c for c in coming_here["choices"] if c["dimension"] == "camera")["alternatives"] == []


def test_wishes_must_be_coming_choices():
    assert presets.clean_wishes([{"dimension": "camera", "value": "third_person"}, {"dimension": "camera", "value": "third_person"}]) == \
        [{"dimension": "camera", "value": "third_person", "label": "Third person"}]
    for bad in ([{"dimension": "biome", "value": "forest"}], [{"dimension": "art_style", "value": "realistic"}],
                [{"dimension": "biome", "value": "moon"}], [{"dimension": "biome"}], "x"):
        with pytest.raises(presets.PresetError):
            presets.clean_wishes(bad)


# ---- preset to blueprint -------------------------------------------------------------------------------------

@pytest.mark.parametrize("preset_id", LAUNCH)
def test_launch_preset_compiles_to_a_valid_game_that_honours_the_registry(preset_id):
    preset = presets.gallery_preset(preset_id)
    compiled = presets.compile_params(preset)
    spec = director.build_blueprint("p-000000000000", preset["title"], dict(compiled["params"], seed=77))
    diags, _ = semantic.validate_full(spec)
    assert [d for d in diags if d["severity"] == "error"] == []
    assert presets.unmet(spec, compiled) == []
    enabled = {m["id"] for m in spec["modules"]}
    for loop, module in (("gathering", "gathering"), ("crafting", "crafting"), ("combat", "combat")):
        if loop in preset["loops"]:
            assert module in enabled
    assert spec["world"]["size_m"] == {"small": 256, "medium": 512}[preset["world"]["size"]]
    assert spec["world"]["lighting"] == preset["mood"]["time_of_day"] and spec["genre"] == preset["genre"]


def test_loops_change_the_game_for_real():
    def build(genre, loops, biome="island"):
        return director.build_blueprint("p-000000000000", "T", {"biome": biome, "genre": genre, "loops": loops, "seed": 5})
    bare = build("exploration", ["quests"])
    full = build("exploration", ["gathering", "crafting", "combat", "quests"])
    assert {m["id"] for m in bare["modules"]} == {"movement", "interaction", "inventory", "objectives", "rules"}
    assert {"gathering", "crafting", "combat", "npc", "attributes"} <= {m["id"] for m in full["modules"]}
    assert [o["id"] for o in full["objectives"]] == ["collect_parts", "gather_wood", "craft_array", "defeat_sentry", "reach_tower",
                                                 "send_signal", "reach_rescue"]
    assert any(e["kind"] == "resource" for e in full["entities"]) and not any(e["kind"] == "resource" for e in bare["entities"])
    assert full["recipes"][0]["inputs"] == [{"item_id": "signal_part", "quantity": 4}, {"item_id": "wood", "quantity": 2}]
    # The route does not move when loops add content: the new objects are placed after it. Optional caches are placed
    # last, around whatever the loops added, so only they may move.
    placed = {e["id"]: e["position"] for e in full["entities"]}
    assert all(placed[e["id"]] == e["position"] for e in bare["entities"] if not e.get("optional"))
    # Without quests there is one goal, and no rule left pointing at a removed step.
    solo = build("exploration", ["gathering"])
    assert [o["id"] for o in solo["objectives"]] == ["light_beacon"]
    assert semantic.has_errors(semantic.validate_full(solo)[0]) is False
    assert [o["id"] for o in build("survival", [], "forest")["objectives"]] == ["craft_camp"]
    scav = build("scavenging", ["gathering", "crafting", "quests"], "industrial")
    assert [o["id"] for o in scav["objectives"]] == ["recover_supplies", "gather_scrap", "craft_pry_bar", "find_card", "reach_exit", "open_gate"]


def test_template_and_prompt_blueprints_are_unchanged_by_loop_support():
    """Without `loops` the builder is exactly what it was: each committed showcase is still its exact output."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_showcases import SHOWCASES
    for project_id, title, description, params in SHOWCASES:
        committed = json.loads((ROOT / "content" / "showcases" / (project_id + ".json")).read_text(encoding="utf-8"))
        assert director.build_blueprint(project_id, title, params, description) == committed, project_id


def test_blocked_preset_does_not_compile():
    with pytest.raises(presets.PresetError) as exc:
        presets.compile_params(blank(camera="third_person"))
    assert exc.value.code == "preset.blocked" and exc.value.message == presets.BLOCKED_MESSAGE
    assert [c["value"] for c in exc.value.details["blocking"]] == ["third_person"]


def test_first_description_adds_only_what_the_choices_leave_open():
    compiled = presets.compile_params(presets.blank_preset())           # forest, survival, dusk, small, no combat
    text = "A dense hilly island at night with drones, huge and sunny"
    read = director.with_preset(text, compiled["params"], director.interpret(text, {"biome": "forest", "genre": "survival", "lighting": "dusk"}))
    assert read["params"] == {"vegetation_density": 0.85, "elevation_m": 22}
    assert {c["field"] for c in read["conflicts"]} == {"biome", "lighting", "size_m", "loops"}
    # The notice never blames the builder for a choice the matcher may have made: it names "the choices on this page".
    assert all("the choices on this page" in c["message"] and "your choices" not in c["message"] for c in read["conflicts"])
    assert read["understanding"] == "partial" and {u["field"] for u in read["understood"]} == {"vegetation_density", "elevation_m"}
    assert any("Night" in u["message"] for u in read["unsupported"])
    quiet = "Gather wood and craft a camp"                                  # everyday verbs are not a genre conflict
    assert director.with_preset(quiet, dict(compiled["params"], genre="exploration"), director.interpret(quiet, {}))["conflicts"] == []


def test_drift_names_what_changed_since_the_choices():
    preset = presets.blank_preset()
    compiled = presets.compile_params(preset)
    spec = director.build_blueprint("p-000000000000", "T", dict(compiled["params"], seed=3))
    assert presets.drift(spec, preset) == []
    edited = copy.deepcopy(spec)
    edited["world"]["lighting"] = "day"
    edited["modules"] = [m for m in edited["modules"] if m["id"] != "crafting"] + [{"id": "combat", "version": "1.0.0", "config": {}}]
    changes = {(d["dimension"], d["change"]): d for d in presets.drift(edited, preset)}
    assert changes[("time_of_day", "changed")]["chosen"]["label"] == "Dusk" and changes[("time_of_day", "changed")]["now"]["label"] == "Day"
    assert changes[("loop", "removed")]["chosen"]["value"] == "crafting"
    assert changes[("loop", "added")]["now"]["value"] == "combat"


# ---- API -----------------------------------------------------------------------------------------------------

def test_registry_endpoint_serves_one_engine_with_an_etag(api):
    r = api.get("/capabilities/registry?engine=godot")
    assert r.status_code == 200 and r.headers["cache-control"] == "private, no-cache"
    body = r.json()
    assert body["engine"] == "godot" and body["registry_version"] == presets.registry_version() and len(body["options"]) == 67
    assert body["status_labels"] == {"ready": "Ready", "preview": "Preview", "coming": "Coming", "unavailable": "Not in this engine"}
    assert "maps_to" not in json.dumps(body)                               # compiler detail, not for clients
    assert [d["id"] for d in body["dimensions"]][0] == "camera" and body["defaults"]["genre"] == "survival"
    again = api.client.get("/capabilities/registry", headers=api.headers(**{"If-None-Match": r.headers["etag"]}))
    assert again.status_code == 304 and again.content == b"" and again.headers["etag"] == r.headers["etag"]
    assert api.client.get("/capabilities/registry", headers=api.headers(**{"If-None-Match": '"stale"'})).status_code == 200
    assert api.get("/capabilities/registry?engine=cryengine").status_code == 404
    assert api.get("/capabilities/registry?engine=unity").json()["options"][0]["status"] == "coming"
    assert api.client.get("/capabilities/registry").status_code == 401
    assert "provider" in api.get("/capabilities").json()                   # the platform endpoint is unchanged


def test_presets_endpoint_lists_gallery_and_saved_with_checks(api):
    body = api.get("/presets").json()
    assert [e["preset"]["preset_id"] for e in body["gallery"]][:7] == sorted(LAUNCH, key=lambda i: presets.gallery_preset(i)["title"])
    assert all(e["check"]["overall"] == "ready" for e in body["gallery"][:7]) and body["saved"] == []
    assert body["gallery"][-1]["check"]["overall"] == "unavailable"
    saved = api.post("/presets", dict(presets.blank_preset(), title="  My   forest  "))
    assert saved.status_code == 201, saved.text
    assert saved.json()["preset"]["preset_id"] == "my-forest" and saved.json()["preset"]["origin"] == "builder_saved"
    assert saved.json()["preset"]["title"] == "My forest"
    second = api.post("/presets", dict(presets.gallery_preset("coastal-beacon"), title="Coastal beacon"))
    assert second.json()["preset"]["preset_id"] == "coastal-beacon-2"       # never shadows a gallery preset
    assert "cover" not in second.json()["preset"] and "tags" not in second.json()["preset"]
    listed = api.get("/presets").json()["saved"]
    assert {e["preset"]["preset_id"] for e in listed} == {"my-forest", "coastal-beacon-2"} and listed[0]["check"]["can_generate"]
    assert api.post("/presets", presets.blank_preset()).status_code == 400   # no title
    assert api.delete("/presets/my-forest").status_code == 200 and api.delete("/presets/my-forest").status_code == 404


def test_saved_presets_are_private_to_their_owner(api):
    other_api = Api(api.client, OTHER_TOKEN)
    api.post("/presets", dict(presets.blank_preset(), title="Mine"))
    assert other_api.get("/presets").json()["saved"] == []
    assert other_api.delete("/presets/mine").status_code == 404


def test_check_endpoint_answers_200_even_when_blocked(api):
    ok = api.post("/presets/check", presets.blank_preset())
    assert ok.status_code == 200 and ok.json()["can_generate"] is True
    blocked = api.post("/presets/check", presets.gallery_preset("haunted-forest-rpg"))
    assert blocked.status_code == 200 and blocked.json()["can_generate"] is False and len(blocked.json()["blocking"]) == 6
    bad = api.post("/presets/check", dict(presets.blank_preset(), camera="drone"))
    assert bad.status_code == 422 and bad.json()["code"] == "preset.invalid"
    assert api.post("/presets/check", {"hello": 1}).status_code == 422


@pytest.mark.parametrize("preset_id", LAUNCH)
def test_create_project_from_each_launch_preset_and_generate(api, preset_id):
    preset = presets.gallery_preset(preset_id)
    r = api.post("/projects", {"preset": preset})
    assert r.status_code == 201, r.text
    project = r.json()
    assert project["name"] == preset["title"] and project["origin"]["kind"] == "preset"
    assert project["new_game"]["origin"] == "kiln_gallery" and project["new_game"]["preset"]["preset_id"] == preset_id
    assert project["new_game"]["registry_version"] == presets.registry_version() and project["new_game"]["drift"] == []
    assert project["spec"]["genre"] == preset["genre"] and project["spec"]["world"]["biome"] == preset["world"]["biome"]
    assert project["spec"]["description"] == preset["pitch"]
    job = api.post(f"/projects/{project['id']}/jobs", {"expected_revision": 1})
    assert job.status_code == 202
    from test_api import wait_job
    done = wait_job(api, job.json()["id"])
    assert done["state"] == "succeeded", done                              # runtime check is skipped here; see test_integration


def test_blocked_preset_is_refused_with_its_blocking_choices(api):
    before = len(api.get("/projects").json()["projects"])
    r = api.post("/projects", {"preset": presets.gallery_preset("co-op-island-survival"), "prompt": "An island for four friends"})
    assert r.status_code == 422 and r.json()["code"] == "preset.blocked"
    assert r.json()["message"] == "Remove or change the choices marked Coming to build this game."
    blocking = r.json()["details"]["blocking"]
    assert {(c["dimension"], c["value"]) for c in blocking} == {("camera", "third_person"), ("loop", "construction"),
                                                                 ("time_of_day", "dynamic"), ("weather", "dynamic"), ("player_mode", "online_coop")}
    assert next(c for c in blocking if c["value"] == "online_coop")["note"]
    assert r.json()["details"]["check"]["overall"] == "coming"
    assert len(api.get("/projects").json()["projects"]) == before           # nothing was created
    unavailable = api.post("/projects", {"preset": presets.gallery_preset("frontier-shooter")})
    assert unavailable.status_code == 422 and unavailable.json()["details"]["check"]["overall"] == "unavailable"


def test_preset_with_prompt_wishes_and_changed_choices(api):
    preset = dict(presets.gallery_preset("forest-camp-survival"))
    preset["mood"] = {"time_of_day": "day", "weather": "clear"}              # no longer the gallery preset
    wishes = [{"dimension": "weather", "value": "storm"}, {"dimension": "loop", "value": "construction"}]
    r = api.post("/projects", {"preset": preset, "prompt": "A dense forest camp on an island", "wishes": wishes, "name": "Storm camp"})
    assert r.status_code == 201, r.text
    project = r.json()
    assert project["name"] == "Storm camp" and project["spec"]["description"] == "A dense forest camp on an island"
    assert project["new_game"]["origin"] == "blank" and project["new_game"]["preset"]["preset_id"] == "custom"
    assert [w["label"] for w in project["new_game"]["wishes"]] == ["Storm", "Building"]
    assert project["spec"]["world"]["vegetation_density"] == 0.85 and project["spec"]["world"]["biome"] == "forest"
    assert [c["field"] for c in project["interpretation"]["conflicts"]] == ["biome"]
    assert project["origin"]["conflicts"] == project["interpretation"]["conflicts"]
    # The same request again is the same project.
    same = api.client.post("/projects", json={"preset": preset, "prompt": "A dense forest camp on an island", "wishes": wishes, "name": "Storm camp"},
                           headers={"Authorization": "Bearer " + TOKEN, "Idempotency-Key": "test-key-%06d-%s" % (api._n, TOKEN[:4])})
    assert same.status_code == 201 and same.json()["id"] == project["id"]
    # A copy keeps the choices it started from.
    copy_ = api.post(f"/projects/{project['id']}/duplicate", {})
    assert copy_.json()["new_game"]["preset"] == project["new_game"]["preset"] and copy_.json()["origin"]["kind"] == "duplicate"
    listed = next(p for p in api.get("/projects").json()["projects"] if p["id"] == project["id"])
    assert listed["new_game"] == {"origin": "blank", "preset_id": "custom", "title": None, "cover": None} and listed["lighting"] == "day"


def test_preset_request_validation(api):
    preset = presets.blank_preset()
    assert api.post("/projects", {"preset": preset, "template_id": "forest-survival"}).status_code == 400
    assert api.post("/projects", {"preset": dict(preset, camera="drone")}).json()["code"] == "preset.invalid"
    assert api.post("/projects", {"preset": preset, "wishes": [{"dimension": "biome", "value": "forest"}]}).json()["code"] == "wishes.invalid"
    assert api.post("/projects", {"prompt": "forest survival", "wishes": []}).status_code == 400
    assert api.post("/projects", {"preset": preset, "prompt": "x" * 2001}).status_code == 400
    ok = api.post("/projects", {"preset": preset})
    assert ok.status_code == 201 and ok.json()["name"] == "Forest survival" and ok.json()["interpretation"] is None


def test_interpret_endpoint_reads_a_description_next_to_a_preset(api):
    r = api.post("/director/interpret", {"prompt": "sparse and flat, at sunset, with multiplayer", "preset": presets.gallery_preset("coastal-beacon")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["params"] == {"vegetation_density": 0.2, "elevation_m": 4}
    assert [c["field"] for c in body["conflicts"]] == ["lighting"] and body["unsupported"][0]["term"] == "multiplayer"
    blocked = api.post("/director/interpret", {"prompt": "x", "preset": presets.gallery_preset("pixel-cave-platformer")})
    assert blocked.status_code == 422 and blocked.json()["code"] == "preset.blocked"


def test_director_proposal_names_a_change_to_a_new_game_choice(api):
    project = api.post("/projects", {"preset": presets.gallery_preset("forest-camp-survival")}).json()
    proposal = api.post(f"/projects/{project['id']}/director", {"text": "make it day"}, idem=False).json()
    assert proposal["status"] == "proposal"
    assert [(c["dimension"], c["chosen"]["label"], c["now"]["label"], c["now"]["status"]) for c in proposal["preset_changes"]] == \
        [("time_of_day", "Dusk", "Day", "ready")]
    quiet = api.post(f"/projects/{project['id']}/director", {"text": "set walk speed to 5"}, idem=False).json()
    assert quiet["preset_changes"] == []
    for cmd in proposal["commands"]:
        assert api.command(project["id"], cmd["command"], cmd["parameters"], 1).status_code == 200
    assert [d["dimension"] for d in api.get(f"/projects/{project['id']}").json()["new_game"]["drift"]] == ["time_of_day"]


def test_project_from_before_presets_is_origin_blank(tmp_path):
    """A database written before presets existed: no presets or events tables, a project whose origin has no preset.
    Opening it migrates in place, loses nothing, and the project reads as origin blank."""
    from fastapi.testclient import TestClient
    from conftest import make_settings
    from quanta_api.app import create_app
    from quanta_api.store import MIGRATIONS, Store
    settings = make_settings(tmp_path)
    spec = director.build_blueprint("p-0ld000000000", "Old forest", {"biome": "forest", "genre": "survival", "seed": 9})
    db_path = settings.db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(db_path))
    db.executescript(MIGRATIONS[0][1])
    db.execute("CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
    db.execute("INSERT INTO schema_migrations VALUES (1, '2026-11-01T00:00:00.000Z')")
    db.commit()
    db.close()
    old = Store(db_path)                       # still at schema 1 if we stop the migration list there
    assert old.schema_version() == 4            # opening migrates (3: one open build per revision; 4: accounts)
    old.create_project("local-dev", "p-0ld000000000", "Old forest", spec, {"kind": "template", "template_id": "forest-survival", "provider": "local-deterministic"})
    old.close()
    with TestClient(create_app(settings)) as client:
        api = Api(client)
        project = api.get("/projects/p-0ld000000000").json()
        assert project["name"] == "Old forest" and project["spec"]["title"] == "Old forest"
        assert project["new_game"] == {"origin": "blank", "preset": None, "registry_version": None, "wishes": [], "check": None, "drift": []}
        listed = api.get("/projects").json()["projects"][0]
        assert listed["new_game"]["origin"] == "blank"
        assert api.post("/projects/p-0ld000000000/director", {"text": "make it dusk"}, idem=False).json().get("preset_changes") is None
        assert api.get("/diagnostics").json()["database_schema"] == 4


def test_new_game_events_are_recorded_locally(api):
    api.post("/projects", {"preset": presets.blank_preset(), "wishes": [{"dimension": "biome", "value": "desert"}]})
    api.post("/projects", {"preset": presets.gallery_preset("haunted-forest-rpg")})
    kinds = [e["kind"] for e in api.client.app.state.store.events("local-dev")]
    assert kinds == ["newgame.created", "newgame.wish", "newgame.blocked"]


def test_a_description_finds_its_starting_preset(api):
    def match(prompt):
        r = api.post("/presets/match", {"prompt": prompt})
        assert r.status_code == 200, r.text
        return r.json()
    forest = match("A forest survival game at dusk where I craft a camp")
    assert forest["matched"] == "gallery" and forest["preset"]["preset_id"] == "forest-camp-survival" and forest["check"]["can_generate"]
    big = match("a huge forest survival game with enemies")
    assert big["preset"]["preset_id"] == "deep-woods-hunt"                   # medium, with combat
    yard = match("scavenge an industrial yard under grey skies with guards")
    assert yard["preset"]["preset_id"] == "scrapyard-scavenge"
    # Nothing in the gallery is exploration in a forest: the blank preset is adjusted, never a near miss.
    odd = match("explore a forest at noon")
    assert odd["matched"] == "adjusted" and odd["preset"]["origin"] == "blank"
    assert (odd["preset"]["genre"], odd["preset"]["world"]["biome"], odd["preset"]["mood"]["time_of_day"]) == ("exploration", "forest", "day")
    assert odd["preset"]["loops"] == ["quests"] and odd["check"]["can_generate"]
    # A gallery preset that contradicts the description is not offered as the match.
    night = match("island exploration at dusk")
    assert night["preset"]["mood"]["time_of_day"] == "dusk" and night["matched"] == "adjusted"
    vague = match("something fun with a dragon")
    assert vague["matched"] == "blank" and vague["preset"] == presets.blank_preset()
    assert any("hostile" in u["message"] for u in vague["interpretation"]["unsupported"])
    assert api.post("/presets/match", {"prompt": ""}).status_code == 400


def test_usage_events_from_a_client_are_allowlisted_and_stay_local(api):
    assert api.post("/events", {"kind": "newgame.opened"}, idem=False).status_code == 202
    assert api.post("/events", {"kind": "newgame.step_changed", "subject": "camera"}, idem=False).status_code == 202
    assert api.post("/events", {"kind": "newgame.fired", "subject": "forest-camp-survival", "data": {"seconds": 41.5, "steps": 2}}, idem=False).status_code == 202
    assert api.post("/events", {"kind": "newgame.fired", "data": {"seconds": 20}}, idem=False).status_code == 202
    # Only New game usage kinds; never progress kinds, free text or nested data.
    for bad in ({"kind": "world.fired"}, {"kind": "newgame.created"}, {"kind": "newgame.opened", "subject": "Has spaces and <tags>"},
                {"kind": "newgame.opened", "data": {"nested": {"a": 1}}}, {"kind": "newgame.opened", "data": {"text": "x" * 65}},
                {"kind": "newgame.opened", "extra": 1}):
        assert api.post("/events", bad, idem=False).status_code == 400, bad
    api.post("/projects", {"preset": presets.blank_preset(), "wishes": [{"dimension": "biome", "value": "desert"}]})
    summary = api.get("/events/summary").json()
    assert summary["counts"]["newgame.opened"] == 1 and summary["counts"]["newgame.created"] == 1
    assert summary["steps"] == [{"subject": "camera", "count": 1}]
    assert summary["wishes"] == [{"subject": "biome.desert", "count": 1}]
    assert summary["fired"] == {"count": 2, "median_seconds": 30.75}
    assert "Nothing is sent anywhere" in summary["stored"]
    assert Api(api.client, OTHER_TOKEN).get("/events/summary").json()["events"] == 0     # another owner sees none of it
    assert api.delete("/events").json()["cleared"] == summary["events"]
    assert api.get("/events/summary").json()["events"] == 0


def test_a_fired_world_is_recorded_for_builder_progress(api):
    project = api.post("/projects", {"preset": presets.gallery_preset("forest-camp-survival")}).json()
    from test_api import wait_job
    done = wait_job(api, api.post(f"/projects/{project['id']}/jobs", {"expected_revision": 1}).json()["id"])
    assert done["state"] == "succeeded"
    fired = [e for e in api.client.app.state.store.events("local-dev") if e["kind"] == "world.fired"]
    assert len(fired) == 1 and fired[0]["project_id"] == project["id"] and fired[0]["subject"] == done["release_id"]
    assert fired[0]["data"] == {"revision": 1, "biome": "forest", "genre": "survival", "checked": False}
    # Clearing the usage log leaves progress events alone.
    api.delete("/events")
    assert [e["kind"] for e in api.client.app.state.store.events("local-dev")] == ["world.fired"]
    # Kiln Check did not run in this fixture (no runtime), so no check event may exist.
    assert api.get("/events/summary").json()["checks"] == {"passed": 0, "failed": 0}


def test_a_release_names_the_preset_it_can_be_remixed_from(api):
    project = api.post("/projects", {"preset": presets.gallery_preset("island-rescue")}).json()
    from test_api import wait_job
    done = wait_job(api, api.post(f"/projects/{project['id']}/jobs", {"expected_revision": 1}).json()["id"])
    release = api.get("/releases/" + done["release_id"]).json()
    assert release["new_game"]["origin"] == "kiln_gallery" and release["new_game"]["preset"]["preset_id"] == "island-rescue"
    # A showcase project has no stored choices; a gallery preset that names it (showcase_id) stands in.
    store = api.client.app.state.store
    spec = json.loads((ROOT / "content" / "showcases" / "afterlight.json").read_text(encoding="utf-8"))
    store.create_project("local-dev", spec["id"], spec["title"], spec, {"kind": "showcase", "source": "content/showcases/afterlight.json"})
    done = wait_job(api, api.post(f"/projects/{spec['id']}/jobs", {"expected_revision": 1}).json()["id"])
    assert done["state"] == "succeeded", done
    shown = api.get("/releases/" + done["release_id"]).json()["new_game"]
    assert shown["origin"] == "kiln_gallery" and shown["preset"]["preset_id"] == "forest-camp-survival"
    # A template project has no choices and nothing stands in for it.
    plain = api.post("/projects", {"template_id": "island-exploration"}).json()
    done = wait_job(api, api.post(f"/projects/{plain['id']}/jobs", {"expected_revision": 1}).json()["id"])
    assert api.get("/releases/" + done["release_id"]).json()["new_game"] == {"origin": "blank", "preset": None}
