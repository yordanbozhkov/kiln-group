extends RefCounted
## Verifies and loads a data-only release package. Nothing from a package is ever executed or loaded as a
## Godot resource: files are read as bytes, hashed, parsed as JSON and validated before use.

const Schema = preload("res://core/schema.gd")

const RUNTIME_VERSION := "0.1.2"
## Game data added in 0.1.1 (session.time_limit, entity requires_item / bonus_item / optional / heal / use, the
## "use" objective). A game that uses any of it must declare at least this version.
const FEATURE_VERSION := "0.1.1"
## Rules added in 0.1.2: timer.completed with seconds, entity_is / entity_kind_is conditions, win_session and
## fail_session actions. A game that uses any of them must declare at least this version.
const RULES_VERSION := "0.1.2"
const ENTITY_KINDS: Array[String] = ["resource", "loot", "marker", "npc", "prop"]
## Hostile stats added in 0.1.2: a patrol, and a reach beyond melee (the turret). Older runtimes refuse them.
const MELEE_REACH_LIMIT := 4.0
const NEW_ENTITY_FIELDS: Array[String] = ["requires_item", "bonus_item", "optional", "heal", "use"]
const NPC_STAT_LIMITS := {"max_health": [1.0, 10000.0], "speed": [0.0, 8.0], "aggro_range_m": [0.0, 40.0],
	"attack_range_m": [0.5, 20.0], "patrol_radius_m": [0.0, 30.0], "attack_damage": [0.0, 100.0], "attack_cooldown_s": [0.3, 10.0], "attack_windup_s": [0.0, 5.0]}
## World look values this runtime can draw (world/world_builder.gd PALETTES and LIGHTING; the same values the
## world contract allows). Anything else is refused rather than silently drawn as something different.
const SUPPORTED_BIOMES: Array[String] = ["forest", "island", "industrial"]
const SUPPORTED_LIGHTING: Array[String] = ["day", "overcast", "dusk"]
const MANIFEST_MAX_BYTES := 256 * 1024
const ALLOWED_FILES := {
	"game.json": 2 * 1024 * 1024,
	"assets.json": 1024 * 1024,
	"prefabs.json": 1024 * 1024,
	"diagnostics.json": 1024 * 1024,
	"world/world.json": 2 * 1024 * 1024,
	"world/terrain.bin": 2 * 1024 * 1024,
	"world/instances.json": 16 * 1024 * 1024,
	"world/entities.json": 4 * 1024 * 1024,
}
const PREFAB_SHAPES := {"box": 3, "cylinder": 2, "cone": 2, "sphere": 1}
const MODULE_DEPENDENCIES := {
	"movement": [], "interaction": ["movement"], "attributes": [], "inventory": ["interaction"],
	"gathering": ["inventory"], "crafting": ["inventory"], "combat": ["attributes", "interaction"],
	"objectives": ["interaction"], "rules": ["objectives"], "npc": ["movement", "attributes"],
	"survival": ["attributes"],
}
## Survival needs (runtime 0.1.2, experimental): food pickups and warming fires.
const FOOD_LIMITS := [1, 100]
const WARMTH_RADIUS_LIMITS := [1.0, 20.0]

var error_code := ""
var error_message := ""
var root := ""
var manifest: Dictionary = {}
var game: Dictionary = {}
var world: Dictionary = {}
var prefabs: Dictionary = {}
var instances: Dictionary = {}
var entity_positions: Dictionary = {}   # entity id -> Vector3 (metres, resolved by the compiler)
var heights := PackedFloat32Array()     # metres, row-major (z * samples + x)


## A package built for runtime MAJOR.MINOR.PATCH runs here when MAJOR and MINOR match this runtime and its PATCH
## is the same or lower: patch releases of the runtime only fix things, so every published game keeps working.
static func runtime_version_supported(package_version: String, runtime_version: String = RUNTIME_VERSION) -> bool:
	var want := _semver(package_version)
	var have := _semver(runtime_version)
	if want.is_empty() or have.is_empty():
		return false
	return want[0] == have[0] and want[1] == have[1] and want[2] <= have[2]


## "1.2.3" -> [1, 2, 3]; anything else (missing parts, signs, suffixes, leading zeros beyond "0") -> [].
static func _semver(text: String) -> Array[int]:
	var out: Array[int] = []
	var parts := text.split(".")
	if parts.size() != 3:
		return out
	for part: String in parts:
		if part.is_empty() or part.length() > 6 or not part.is_valid_int() or part.begins_with("+") or part.begins_with("-") \
				or (part.length() > 1 and part.begins_with("0")):
			return [] as Array[int]
		out.append(part.to_int())
	return out


func _fail(code: String, message: String) -> bool:
	error_code = code
	error_message = message
	return false


func _read_json(rel: String) -> Variant:
	var text := FileAccess.get_file_as_string(root.path_join(rel))
	var json := JSON.new()
	if json.parse(text) != OK:
		return null
	return json.data


func load_package(dir_path: String) -> bool:
	root = dir_path.replace("\\", "/").simplify_path()
	if not DirAccess.dir_exists_absolute(root):
		return _fail("package.missing", "Package directory not found")
	var manifest_path := root.path_join("manifest.json")
	if not FileAccess.file_exists(manifest_path):
		return _fail("package.manifest_missing", "manifest.json not found")
	var mf := FileAccess.open(manifest_path, FileAccess.READ)
	if mf == null or mf.get_length() > MANIFEST_MAX_BYTES:
		return _fail("package.manifest_size", "manifest.json unreadable or too large")
	mf.close()
	var parsed: Variant = _read_json("manifest.json")
	if typeof(parsed) != TYPE_DICTIONARY:
		return _fail("package.manifest_malformed", "manifest.json is not valid JSON")
	var schema := Schema.new()
	var err := schema.validate("release-manifest.schema.json", parsed)
	if not err.is_empty():
		return _fail("package.manifest_schema", "manifest " + err)
	manifest = parsed
	if not runtime_version_supported(String(manifest["runtime_version"])):
		return _fail("package.runtime_version", "Package targets runtime %s; this runtime is %s"
				% [manifest["runtime_version"], RUNTIME_VERSION])

	# Exactly the allowlisted file set, each inside the package root, right size and hash.
	var listed: Dictionary = {}
	for entry: Dictionary in manifest["files"]:
		var rel: String = entry["path"]
		if listed.has(rel):
			return _fail("package.duplicate_path", "Manifest lists %s twice" % rel)
		if not ALLOWED_FILES.has(rel):
			return _fail("package.path", "Path %s is not on the package allowlist" % rel)
		listed[rel] = entry
	if listed.size() != ALLOWED_FILES.size():
		return _fail("package.file_set", "Manifest must list exactly the allowlisted package files")
	var unlisted := _find_unlisted(root, "", listed)
	if not unlisted.is_empty():
		return _fail("package.unlisted_file", "Unlisted file in package: " + unlisted)
	for rel: String in listed.keys():
		var full := root.path_join(rel)
		var dir := DirAccess.open(full.get_base_dir())
		if dir == null or dir.is_link(full) or dir.is_link(full.get_base_dir()):
			return _fail("package.symlink", "Symlinks are not allowed in packages")
		if not FileAccess.file_exists(full):
			return _fail("package.file_missing", "Missing file " + rel)
		var f := FileAccess.open(full, FileAccess.READ)
		if f == null:
			return _fail("package.file_missing", "Cannot open " + rel)
		var size := f.get_length()
		f.close()
		if size != int(listed[rel]["bytes"]) or size > int(ALLOWED_FILES[rel]):
			return _fail("package.size", "Size mismatch or limit exceeded for " + rel)
		if FileAccess.get_sha256(full) != listed[rel]["sha256"]:
			return _fail("package.hash", "Hash mismatch for " + rel)
	if FileAccess.get_sha256(root.path_join("game.json")) != manifest["game_sha256"]:
		return _fail("package.game_hash", "game_sha256 does not match game.json")

	# Game spec: schema then semantic checks.
	var game_parsed: Variant = _read_json("game.json")
	if typeof(game_parsed) != TYPE_DICTIONARY:
		return _fail("package.game_malformed", "game.json is not valid JSON")
	err = schema.validate("game.schema.json", game_parsed)
	if not err.is_empty():
		return _fail("package.game_schema", "game.json " + err)
	game = game_parsed
	if game["id"] != manifest["project_id"] or int(game["revision"]) != int(manifest["revision"]):
		return _fail("package.identity", "Manifest identity does not match game.json")
	if not runtime_version_supported(String(game["runtime_version"])):
		return _fail("package.runtime_version", "Game targets an unsupported runtime version")

	var prefabs_doc: Variant = _read_json("prefabs.json")
	if typeof(prefabs_doc) != TYPE_DICTIONARY or typeof(prefabs_doc.get("prefabs")) != TYPE_DICTIONARY:
		return _fail("package.prefabs", "prefabs.json malformed")
	prefabs = prefabs_doc["prefabs"]
	err = _check_prefabs()
	if not err.is_empty():
		return _fail("package.prefabs", err)

	err = _check_game_semantics()
	if not err.is_empty():
		return _fail("package.game_invalid", err)

	var world_doc: Variant = _read_json("world/world.json")
	if typeof(world_doc) != TYPE_DICTIONARY:
		return _fail("package.world", "world.json malformed")
	world = world_doc
	err = _load_world()
	if not err.is_empty():
		return _fail("package.world", err)
	return true


func _find_unlisted(base: String, rel: String, listed: Dictionary) -> String:
	var dir := DirAccess.open(base.path_join(rel) if not rel.is_empty() else base)
	if dir == null:
		return ""
	dir.include_hidden = true
	for file_name in dir.get_files():
		var p := file_name if rel.is_empty() else rel + "/" + file_name
		if p != "manifest.json" and not listed.has(p):
			return p
	for sub in dir.get_directories():
		var found := _find_unlisted(base, sub if rel.is_empty() else rel + "/" + sub, listed)
		if not found.is_empty():
			return found
	return ""


func _num_array(v: Variant, count: int, lo: float, hi: float) -> bool:
	if typeof(v) != TYPE_ARRAY or v.size() != count:
		return false
	for n: Variant in v:
		if not (typeof(n) == TYPE_FLOAT or typeof(n) == TYPE_INT) or not is_finite(n) or n < lo or n > hi:
			return false
	return true


func _check_prefabs() -> String:
	if prefabs.size() > 256:
		return "too many prefabs"
	var hex := RegEx.create_from_string("^#[0-9a-fA-F]{6}$")
	for asset_id: Variant in prefabs.keys():
		var p: Variant = prefabs[asset_id]
		if typeof(asset_id) != TYPE_STRING or typeof(p) != TYPE_DICTIONARY or typeof(p.get("parts")) != TYPE_ARRAY:
			return "prefab %s malformed" % str(asset_id)
		if p["parts"].is_empty() or p["parts"].size() > 24:
			return "prefab %s has an invalid part count" % asset_id
		for part: Variant in p["parts"]:
			if typeof(part) != TYPE_DICTIONARY or not PREFAB_SHAPES.has(part.get("shape", "")):
				return "prefab %s has an unsupported shape" % asset_id
			if not _num_array(part.get("size"), PREFAB_SHAPES[part["shape"]], 0.005, 60.0):
				return "prefab %s has an invalid size" % asset_id
			if not _num_array(part.get("offset"), 3, -60.0, 60.0):
				return "prefab %s has an invalid offset" % asset_id
			if part.has("rot") and not _num_array(part["rot"], 3, -360.0, 360.0):
				return "prefab %s has an invalid rotation" % asset_id
			if typeof(part.get("color")) != TYPE_STRING or hex.search(part["color"]) == null:
				return "prefab %s has an invalid color" % asset_id
		# Hostile stats are plain numbers inside known limits; an unknown stat name is refused.
		if p.has("npc"):
			if typeof(p["npc"]) != TYPE_DICTIONARY:
				return "prefab %s has malformed npc stats" % asset_id
			if p["npc"].has("patrol_radius_m") or float(p["npc"].get("attack_range_m", 0.0)) > MELEE_REACH_LIMIT:
				var declared := _semver(String(game["runtime_version"]))
				if declared.is_empty() or declared[2] < _semver(RULES_VERSION)[2]:
					return "prefab %s uses hostile stats added in runtime %s but the game declares %s" % [asset_id, RULES_VERSION, game["runtime_version"]]
			for stat: Variant in p["npc"].keys():
				var value: Variant = p["npc"][stat]
				if not NPC_STAT_LIMITS.has(stat) or not (typeof(value) == TYPE_FLOAT or typeof(value) == TYPE_INT) or not is_finite(value) \
						or value < NPC_STAT_LIMITS[stat][0] or value > NPC_STAT_LIMITS[stat][1]:
					return "prefab %s has an invalid npc stat %s" % [asset_id, str(stat)]
	return ""


## Items the player can end up holding: found without a tool, found with a tool that can itself be had, crafted from
## such items, or granted by a rule. The same rule as the compiler's (semantic.obtainable_items).
func _obtainable_items() -> Dictionary:
	var have: Dictionary = {}
	for r: Dictionary in game["rules"]:
		if r["action"]["type"] == "grant_item" and r["action"].has("target_id"):
			have[r["action"]["target_id"]] = true
	var changed := true
	while changed:
		changed = false
		for e: Dictionary in game["entities"]:
			if not e.has("item_id") or have.has(e["item_id"]) or not (e["kind"] == "resource" or e["kind"] == "loot"):
				continue
			if not e.has("requires_item") or have.has(e["requires_item"]):
				have[e["item_id"]] = true
				changed = true
		for r: Dictionary in game["recipes"]:
			if have.has(r["output"]["item_id"]):
				continue
			var all_inputs := true
			for inp: Dictionary in r["inputs"]:
				all_inputs = all_inputs and have.has(inp["item_id"])
			if all_inputs:
				have[r["output"]["item_id"]] = true
				changed = true
	return have


func _check_game_semantics() -> String:
	var modules: Dictionary = {}
	for m: Dictionary in game["modules"]:
		if modules.has(m["id"]):
			return "duplicate module " + m["id"]
		if not MODULE_DEPENDENCIES.has(m["id"]):
			return "module %s is not supported by runtime %s" % [m["id"], RUNTIME_VERSION]
		if not String(m["version"]).begins_with("1."):
			return "module %s version %s is incompatible" % [m["id"], m["version"]]
		modules[m["id"]] = m
	for id: String in modules.keys():
		for dep: String in MODULE_DEPENDENCIES[id]:
			if not modules.has(dep):
				return "module %s requires %s" % [id, dep]
	if not modules.has("movement") or not modules.has("objectives"):
		return "movement and objectives modules are required"
	if game["session"]["mode"] != "offline" or int(game["session"]["max_players"]) != 1:
		return "only offline single-player sessions are supported"
	var items: Dictionary = {}
	for it: Dictionary in game["items"]:
		if items.has(it["id"]):
			return "duplicate item " + it["id"]
		items[it["id"]] = it
	var recipe_ids: Dictionary = {}
	var craftable: Dictionary = {}
	for r: Dictionary in game["recipes"]:
		if recipe_ids.has(r["id"]):
			return "duplicate recipe " + r["id"]
		recipe_ids[r["id"]] = true
		for inp: Dictionary in r["inputs"]:
			if not items.has(inp["item_id"]):
				return "recipe %s references unknown item" % r["id"]
		if not items.has(r["output"]["item_id"]):
			return "recipe %s references unknown item" % r["id"]
		craftable[r["output"]["item_id"]] = true
	var uses_new: bool = game["session"].has("time_limit")
	var uses_needs: bool = modules.has("survival")
	if uses_needs and bool(modules["survival"]["config"].get("thirst_enabled", false)):
		return "thirst is not supported by runtime %s" % RUNTIME_VERSION
	var obtainable := _obtainable_items()
	var entities: Dictionary = {}
	for e: Dictionary in game["entities"]:
		if entities.has(e["id"]):
			return "duplicate entity " + e["id"]
		entities[e["id"]] = e
		if not prefabs.has(e["asset_id"]):
			return "entity %s references an asset that is not in the package" % e["id"]
		for field: String in NEW_ENTITY_FIELDS:
			uses_new = uses_new or e.has(field)
		if e.has("use") and e["kind"] != "marker":
			return "entity %s: only a marker can have a use step" % e["id"]
		if e.has("optional") and not (e["kind"] == "resource" or e["kind"] == "loot"):
			return "entity %s: only resource and loot entities can be optional" % e["id"]
		if e.has("bonus_item") and (e["kind"] != "resource" or not items.has(e["bonus_item"])):
			return "entity %s has an invalid bonus_item" % e["id"]
		if e.has("requires_item"):
			if not (e["kind"] == "resource" or e["kind"] == "loot" or (e["kind"] == "marker" and e.has("use"))):
				return "entity %s cannot require an item" % e["id"]
			if not items.has(e["requires_item"]) or e["requires_item"] == e.get("item_id", ""):
				return "entity %s requires an unknown item or the item it gives" % e["id"]
			if not obtainable.has(e["requires_item"]):
				return "entity %s requires an item nothing in the game provides" % e["id"]
		if e.has("food") or e.has("warmth_radius_m"):
			uses_needs = true
		if e.has("warmth_radius_m"):
			var r := float(e["warmth_radius_m"])
			if not (e["kind"] == "prop" or e["kind"] == "marker") or not (r >= WARMTH_RADIUS_LIMITS[0] and r <= WARMTH_RADIUS_LIMITS[1]) \
					or not modules.has("survival") or not bool(modules["survival"]["config"].get("warmth_enabled", false)):
				return "entity %s has an invalid warmth_radius_m" % e["id"]
		if e.has("food"):
			if e["kind"] != "loot" or e.has("item_id") or e.has("quantity") or e.has("heal") \
					or int(e["food"]) < FOOD_LIMITS[0] or int(e["food"]) > FOOD_LIMITS[1] \
					or not modules.has("survival") or not bool(modules["survival"]["config"].get("hunger_enabled", false)):
				return "entity %s has an invalid food" % e["id"]
		elif e.has("heal"):
			if e["kind"] != "loot" or e.has("item_id") or e.has("quantity") or not modules.has("attributes"):
				return "entity %s has an invalid heal" % e["id"]
		elif e["kind"] == "resource" or e["kind"] == "loot":
			if not e.has("item_id") or not e.has("quantity") or not items.has(e["item_id"]):
				return "entity %s needs a known item_id and quantity" % e["id"]
			if not modules.has("inventory") or (e["kind"] == "resource" and not modules.has("gathering")):
				return "entity %s needs a module that is not enabled" % e["id"]
		elif e.has("item_id") or e.has("quantity"):
			return "entity %s must not define item_id or quantity" % e["id"]
		if e["kind"] == "npc" and not (modules.has("npc") and modules.has("attributes")):
			return "entity %s needs the npc and attributes modules" % e["id"]
	var objective_ids: Dictionary = {}
	for o: Dictionary in game["objectives"]:
		if objective_ids.has(o["id"]):
			return "duplicate objective " + o["id"]
		objective_ids[o["id"]] = true
		match o["type"]:
			"collect":
				if not items.has(o["target_id"]) or not modules.has("inventory"):
					return "objective %s is invalid" % o["id"]
			"craft":
				if not craftable.has(o["target_id"]) or not modules.has("crafting"):
					return "objective %s is invalid" % o["id"]
			"reach":
				if not entities.has(o["target_id"]) or entities[o["target_id"]]["kind"] != "marker":
					return "objective %s is invalid" % o["id"]
			"defeat":
				if not entities.has(o["target_id"]) or entities[o["target_id"]]["kind"] != "npc" or not modules.has("combat"):
					return "objective %s is invalid" % o["id"]
			"use":
				uses_new = true
				if not entities.has(o["target_id"]) or entities[o["target_id"]]["kind"] != "marker" \
						or not entities[o["target_id"]].has("use") or int(o["quantity"]) != 1:
					return "objective %s is invalid" % o["id"]
			_:
				return "objective %s has a type this runtime does not know" % o["id"]
	if uses_new:
		var declared := _semver(String(game["runtime_version"]))
		var needed := _semver(FEATURE_VERSION)
		if declared.is_empty() or declared[2] < needed[2]:
			return "the game uses data added in runtime %s but declares runtime %s" % [FEATURE_VERSION, game["runtime_version"]]
	var rule_ids: Dictionary = {}
	var uses_rules_v2 := false
	for r: Dictionary in game["rules"]:
		if rule_ids.has(r["id"]):
			return "duplicate rule " + r["id"]
		rule_ids[r["id"]] = true
		if not modules.has("rules"):
			return "rules require the rules module"
		var c: Dictionary = r["condition"]
		var a: Dictionary = r["action"]
		if (r["event"] == "timer.completed") != r.has("seconds"):
			return "rule %s: a timer rule needs seconds, and only a timer rule has them" % r["id"]
		if r["event"] == "timer.completed" or c["type"] in ["entity_is", "entity_kind_is"] or a["type"] in ["win_session", "fail_session"]:
			uses_rules_v2 = true
		if c["type"] == "entity_is" and not entities.has(c.get("target_id", "")):
			return "rule %s has an invalid condition" % r["id"]
		if c["type"] == "entity_kind_is" and not ENTITY_KINDS.has(c.get("target_id", "")):
			return "rule %s has an invalid condition" % r["id"]
		if a["type"] == "fail_session" and not a.has("message"):
			return "rule %s has an invalid action" % r["id"]
		if c["type"] == "item_quantity_at_least" and (not items.has(c.get("target_id", "")) or not c.has("quantity")):
			return "rule %s has an invalid condition" % r["id"]
		if c["type"] == "objective_is" and not objective_ids.has(c.get("target_id", "")):
			return "rule %s has an invalid condition" % r["id"]
		if a["type"] in ["grant_item", "remove_item"] and (not items.has(a.get("target_id", "")) or not a.has("quantity")):
			return "rule %s has an invalid action" % r["id"]
		if a["type"] == "complete_objective" and not objective_ids.has(a.get("target_id", "")):
			return "rule %s has an invalid action" % r["id"]
		if a["type"] == "notify" and not a.has("message"):
			return "rule %s has an invalid action" % r["id"]
	if uses_needs:
		var declared := _semver(String(game["runtime_version"]))
		if declared.is_empty() or declared[2] < _semver(RULES_VERSION)[2]:
			return "the game uses survival needs added in runtime %s but declares runtime %s" % [RULES_VERSION, game["runtime_version"]]
	if uses_rules_v2:
		var declared := _semver(String(game["runtime_version"]))
		if declared.is_empty() or declared[2] < _semver(RULES_VERSION)[2]:
			return "the game uses rules added in runtime %s but declares runtime %s" % [RULES_VERSION, game["runtime_version"]]
	return ""


func _load_world() -> String:
	for key in ["size_m", "samples", "cell_m", "height_base_cm", "spawn_cm", "structures", "biome", "lighting"]:
		if not world.has(key):
			return "world.json missing " + key
	var size := int(world["size_m"])
	var samples := int(world["samples"])
	var cell := int(world["cell_m"])
	if not (size == 256 or size == 512) or cell != 2 or samples != size / cell + 1:
		return "unsupported world dimensions"
	if size != int(game["world"]["size_m"]) or world["biome"] != game["world"]["biome"]:
		return "world.json does not match game.json"
	if typeof(world["biome"]) != TYPE_STRING or not SUPPORTED_BIOMES.has(world["biome"]):
		return "biome %s is not supported by runtime %s" % [str(world["biome"]), RUNTIME_VERSION]
	if typeof(world["lighting"]) != TYPE_STRING or not SUPPORTED_LIGHTING.has(world["lighting"]):
		return "lighting %s is not supported by runtime %s" % [str(world["lighting"]), RUNTIME_VERSION]
	if not _num_array(world["spawn_cm"], 3, -1000000.0, 1000000.0):
		return "invalid spawn"
	var terrain := FileAccess.get_file_as_bytes(root.path_join("world/terrain.bin"))
	if terrain.size() != samples * samples * 2:
		return "terrain.bin has the wrong size"
	heights.resize(samples * samples)
	var base := float(world["height_base_cm"])
	for i in samples * samples:
		heights[i] = (float(terrain.decode_u16(i * 2)) + base) / 100.0
	if typeof(world["structures"]) != TYPE_ARRAY or world["structures"].size() > 512:
		return "invalid structures"
	var limit := size * 50.0 + 100.0
	for s: Variant in world["structures"]:
		if typeof(s) != TYPE_DICTIONARY or not prefabs.has(s.get("asset_id", "")) or not _num_array(s.get("position_cm"), 3, -limit * 2, limit * 2):
			return "invalid structure entry"
	var inst: Variant = _read_json("world/instances.json")
	if typeof(inst) != TYPE_DICTIONARY or typeof(inst.get("assets")) != TYPE_ARRAY or typeof(inst.get("instances")) != TYPE_ARRAY:
		return "instances.json malformed"
	if inst["instances"].size() > 20000:
		return "too many prop instances"
	for a: Variant in inst["assets"]:
		if not prefabs.has(a):
			return "instances reference an asset that is not in the package"
	for row: Variant in inst["instances"]:
		if not _num_array(row, 6, -limit * 2, limit * 2) or int(row[0]) < 0 or int(row[0]) >= inst["assets"].size():
			return "invalid prop instance"
	instances = inst
	var ents: Variant = _read_json("world/entities.json")
	if typeof(ents) != TYPE_DICTIONARY or typeof(ents.get("entities")) != TYPE_ARRAY:
		return "entities.json malformed"
	for e: Variant in ents["entities"]:
		if typeof(e) != TYPE_DICTIONARY or typeof(e.get("id")) != TYPE_STRING or not _num_array(e.get("position_cm"), 3, -limit * 2, limit * 2):
			return "invalid entity position"
		entity_positions[e["id"]] = Vector3(e["position_cm"][0], e["position_cm"][1], e["position_cm"][2]) / 100.0
	for e: Dictionary in game["entities"]:
		if not entity_positions.has(e["id"]):
			return "entity %s has no resolved position" % e["id"]
	return ""
