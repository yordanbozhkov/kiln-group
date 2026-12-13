extends RefCounted
## GameSession: the authoritative domain state for one play session. It contains no scene nodes, so the same
## operations run in headless tests, the windowed player and (later) a dedicated server. Games differ only
## by the data in `spec`; nothing here branches on a game id or title.

signal event_emitted(event_name: String, payload: Dictionary)

const SimpleModules = preload("res://gameplay/simple_modules.gd")
const Inventory = preload("res://gameplay/inventory.gd")
const Attributes = preload("res://gameplay/attributes.gd")
const Objectives = preload("res://gameplay/objectives.gd")
const Rules = preload("res://gameplay/rules.gd")

const SAVE_SCHEMA_VERSION := 1
const MAX_EVENT_DEPTH := 8
const MARKER_RADIUS_M := 3.0
const MAX_REQUEST_MEMORY := 2048

## Runtime capability registry (authoritative): module id -> [script, dependencies].
var _capabilities: Dictionary = {
	"movement": [SimpleModules.Movement, []],
	"interaction": [SimpleModules.Interaction, ["movement"]],
	"attributes": [Attributes, []],
	"inventory": [Inventory, ["interaction"]],
	"gathering": [SimpleModules.Gathering, ["inventory"]],
	"crafting": [SimpleModules.Crafting, ["inventory"]],
	"combat": [SimpleModules.Combat, ["attributes", "interaction"]],
	"objectives": [Objectives, ["interaction"]],
	"rules": [Rules, ["objectives"]],
	"npc": [SimpleModules.Npc, ["movement", "attributes"]],
}

var spec: Dictionary = {}
var release_id := ""
var prefabs: Dictionary = {}
var items: Dictionary = {}          # item id -> definition (immutable)
var entities: Dictionary = {}       # entity id -> {def, position: Vector3, remaining: int, alive: bool}
var modules: Dictionary = {}        # module id -> instance, in start order
var module_order: Array[String] = []

var movement: RefCounted
var interaction: RefCounted
var attributes: RefCounted
var inventory: RefCounted
var gathering: RefCounted
var crafting: RefCounted
var combat: RefCounted
var objectives: RefCounted
var rules: RefCounted
var npc: RefCounted

var clock := 0.0
var player_position := Vector3.ZERO
var completed := false      # every objective done
var ended := false          # a rule ended the session
var failed := false         # player died
var terrain_height_fn: Callable
## Optional world queries supplied by the play scene (none in unit tests, where the world is open):
## line_of_sight_fn(from: Vector3, to: Vector3, entity_id: String) -> bool   true when nothing solid is between
## move_blocked_fn(from: Vector3, to: Vector3, entity_id: String) -> bool    true when a solid object is in the way
var line_of_sight_fn: Callable
var move_blocked_fn: Callable
var event_log: Array[Dictionary] = []
var log_lines: Array[String] = []
var depth_guard_hits := 0
var _depth := 0
var _requests: Dictionary = {}
var _request_order: Array[String] = []


## Builds the session from validated package data. Returns "" or an error message.
func assemble(p_spec: Dictionary, p_release_id: String, p_prefabs: Dictionary, positions: Dictionary) -> String:
	spec = p_spec
	release_id = p_release_id
	prefabs = p_prefabs
	for it: Dictionary in spec["items"]:
		items[it["id"]] = it
	var configs: Dictionary = {}
	for m: Dictionary in spec["modules"]:
		if not _capabilities.has(m["id"]):
			return "Module %s is not available in this runtime" % m["id"]
		if configs.has(m["id"]):
			return "Module %s is listed twice" % m["id"]
		configs[m["id"]] = m["config"]
	# Dependency resolution (topological order; rejects missing dependencies and cycles).
	var visiting: Dictionary = {}
	for id: String in configs.keys():
		var err := _resolve(id, configs, visiting)
		if not err.is_empty():
			return err
	for e: Dictionary in spec["entities"]:
		entities[e["id"]] = {"def": e, "position": positions[e["id"]], "remaining": int(e.get("quantity", 0)), "alive": true}
	for id: String in module_order:
		var instance: RefCounted = (_capabilities[id][0] as GDScript).new()
		instance.setup(self, configs[id])
		modules[id] = instance
		set(id, instance)
	for id: String in module_order:
		var verr: String = modules[id].validate()
		if not verr.is_empty():
			return verr
	return ""


func _resolve(id: String, configs: Dictionary, visiting: Dictionary) -> String:
	if module_order.has(id):
		return ""
	if visiting.has(id):
		return "Module dependency cycle at " + id
	visiting[id] = true
	for dep: String in _capabilities[id][1]:
		if not configs.has(dep):
			return "Module %s requires %s" % [id, dep]
		var err := _resolve(dep, configs, visiting)
		if not err.is_empty():
			return err
	visiting.erase(id)
	module_order.append(id)
	return ""


## Lifecycle: assemble -> start (modules) -> optional restore -> begin (player joins).
func start() -> void:
	for id: String in module_order:
		modules[id].start()


func begin() -> void:
	emit("player.joined", {})
	if objectives != null:
		objectives.evaluate()


func tick(delta: float) -> void:
	clock += delta
	for id: String in module_order:
		modules[id].tick(delta)


func stop() -> void:
	for id: String in module_order:
		modules[id].stop()


## Breaks the session <-> module reference cycles so the whole graph is freed. Call once, when finished.
func dispose() -> void:
	for id: String in modules.keys():
		modules[id].session = null
		set(id, null)
	modules.clear()
	module_order.clear()
	terrain_height_fn = Callable()
	line_of_sight_fn = Callable()
	move_blocked_fn = Callable()


func log_line(code: String, message: String) -> void:
	if log_lines.size() < 500:
		log_lines.append("%s %s" % [code, message])


func terrain_height(x: float, z: float) -> float:
	return terrain_height_fn.call(x, z) if terrain_height_fn.is_valid() else 0.0


func has_line_of_sight(from: Vector3, to: Vector3, entity_id: String) -> bool:
	return bool(line_of_sight_fn.call(from, to, entity_id)) if line_of_sight_fn.is_valid() else true


func move_blocked(from: Vector3, to: Vector3, entity_id: String) -> bool:
	return bool(move_blocked_fn.call(from, to, entity_id)) if move_blocked_fn.is_valid() else false


## Event bus. Presentation listens to the signal; objectives and rules react synchronously.
func emit(event_name: String, payload: Dictionary) -> void:
	if _depth >= MAX_EVENT_DEPTH:
		depth_guard_hits += 1
		log_line("events.depth", "Event %s dropped at recursion depth %d" % [event_name, _depth])
		return
	_depth += 1
	if event_log.size() < 2000:
		event_log.append({"t": snappedf(clock, 0.01), "event": event_name, "payload": payload})
	event_emitted.emit(event_name, payload)
	if objectives != null:
		objectives.on_event(event_name, payload)
	if rules != null:
		rules.on_event(event_name, payload)
	_depth -= 1


func entity_destroyed(entity_id: String) -> bool:
	return entities.has(entity_id) and not bool(entities[entity_id]["alive"])


# ---- operations (validated commands; the same code path serves local play and tests) ----------------

func _remember(request_id: String, result: Dictionary) -> Dictionary:
	if request_id.is_empty():
		return result
	_requests[request_id] = result
	_request_order.append(request_id)
	if _request_order.size() > MAX_REQUEST_MEMORY:
		_requests.erase(_request_order.pop_front())
	return result


## Interact with an entity. `request_id` makes the operation idempotent: repeating a request returns the
## original result and never grants a reward twice.
func op_interact(entity_id: String, actor: Vector3, request_id: String = "") -> Dictionary:
	if not request_id.is_empty() and _requests.has(request_id):
		var replay: Dictionary = _requests[request_id].duplicate()
		replay["replayed"] = true
		return replay
	if ended or failed:
		return {"ok": false, "code": "session.over"}
	if interaction == null or not entities.has(entity_id):
		return {"ok": false, "code": "interaction.invalid_target"}
	var ent: Dictionary = entities[entity_id]
	if not interaction.in_range(actor, ent["position"]):
		return {"ok": false, "code": "interaction.out_of_range"}   # not remembered: the player may walk closer and retry
	match ent["def"]["kind"]:
		"resource":
			if gathering == null:
				return {"ok": false, "code": "module.disabled"}
			var res: Dictionary = gathering.harvest(entity_id, actor)
			return _remember(request_id, res) if res["ok"] else res
		"loot":
			if inventory == null:
				return {"ok": false, "code": "module.disabled"}
			if int(ent["remaining"]) <= 0:
				return {"ok": false, "code": "loot.empty"}
			var qty := int(ent["remaining"])
			var item_id: String = ent["def"]["item_id"]
			var err: String = inventory.transact([], [{"item_id": item_id, "quantity": qty}])
			if not err.is_empty():
				return {"ok": false, "code": err}
			ent["remaining"] = 0
			ent["alive"] = false
			var result := _remember(request_id, {"ok": true, "item_id": item_id, "quantity": qty})
			emit("item.collected", {"item_id": item_id, "quantity": qty, "source": entity_id})
			emit("entity.destroyed", {"entity_id": entity_id, "cause": "looted"})
			return result
	return {"ok": false, "code": "interaction.not_interactable"}


func op_craft(recipe_id: String, request_id: String = "") -> Dictionary:
	if not request_id.is_empty() and _requests.has(request_id):
		var replay: Dictionary = _requests[request_id].duplicate()
		replay["replayed"] = true
		return replay
	if ended or failed:
		return {"ok": false, "code": "session.over"}
	if crafting == null:
		return {"ok": false, "code": "module.disabled"}
	var res: Dictionary = crafting.craft(recipe_id)
	return _remember(request_id, res) if res["ok"] else res


func op_attack(target_id: String, actor: Vector3) -> Dictionary:
	if ended or failed or combat == null:
		return {"ok": false, "code": "module.disabled"}
	return combat.attack(target_id, actor)


## Called every physics tick with the authoritative player position; raises area.entered / area.exited.
func update_player_position(pos: Vector3) -> void:
	player_position = pos
	if objectives == null:
		return
	for id: String in entities.keys():
		var ent: Dictionary = entities[id]
		if ent["def"]["kind"] != "marker":
			continue
		var p: Vector3 = ent["position"]
		var inside := Vector2(pos.x - p.x, pos.z - p.z).length() <= MARKER_RADIUS_M and absf(pos.y - p.y) <= 6.0
		var was: bool = objectives.inside_markers.has(id)
		if inside and not was:
			emit("area.entered", {"entity_id": id})
		elif was and not inside:
			emit("area.exited", {"entity_id": id})


func damage_player(amount: float, source: String) -> void:
	if attributes == null or failed:
		return
	var died: bool = attributes.change("player", -absf(amount))
	emit("player.damaged", {"amount": absf(amount), "source": source, "health": attributes.health("player")})
	if died:
		failed = true
		emit("player.died", {"source": source})


# ---- persistence -----------------------------------------------------------------------------------

func snapshot(player_state: Dictionary) -> Dictionary:
	var world_state: Dictionary = {}
	for id: String in entities.keys():
		var ent: Dictionary = entities[id]
		world_state[id] = {"remaining": int(ent["remaining"]), "alive": bool(ent["alive"]),
			"position": [ent["position"].x, ent["position"].y, ent["position"].z]}
	var module_state: Dictionary = {}
	for id: String in module_order:
		var s: Dictionary = modules[id].snapshot()
		if not s.is_empty():
			module_state[id] = s
	return {"schema_version": SAVE_SCHEMA_VERSION, "release_id": release_id, "clock": clock, "player": player_state,
		"world": world_state, "modules": module_state, "ended": ended}


## Restores a snapshot. Returns "" or the reason it was rejected; a rejected save changes nothing durable
## because callers restore into a freshly assembled session.
func restore(state: Dictionary) -> String:
	if typeof(state.get("schema_version")) not in [TYPE_INT, TYPE_FLOAT] or int(state["schema_version"]) != SAVE_SCHEMA_VERSION:
		return "Save uses an unsupported schema version"
	if state.get("release_id", "") != release_id:
		return "Save belongs to a different release"
	var world_state: Variant = state.get("world", {})
	var module_state: Variant = state.get("modules", {})
	if typeof(world_state) != TYPE_DICTIONARY or typeof(module_state) != TYPE_DICTIONARY:
		return "Save is malformed"
	for id: Variant in world_state.keys():
		if not entities.has(id):
			continue
		var s: Variant = world_state[id]
		if typeof(s) != TYPE_DICTIONARY:
			return "Save is malformed"
		var ent: Dictionary = entities[id]
		var remaining := int(s.get("remaining", 0))
		if remaining < 0 or remaining > int(ent["def"].get("quantity", 0)):
			return "Save has an out-of-range entity quantity"
		ent["remaining"] = remaining
		ent["alive"] = bool(s.get("alive", true))
		var p: Variant = s.get("position")
		if ent["def"]["kind"] == "npc" and typeof(p) == TYPE_ARRAY and p.size() == 3 and is_finite(float(p[0]) + float(p[1]) + float(p[2])):
			ent["position"] = Vector3(float(p[0]), float(p[1]), float(p[2]))
	for id: String in module_order:
		if module_state.has(id):
			if typeof(module_state[id]) != TYPE_DICTIONARY:
				return "Save is malformed"
			var err: String = modules[id].restore(module_state[id])
			if not err.is_empty():
				return err
	# A save taken after the player was defeated is never resumed: the caller falls back to the backup or a
	# fresh start. (Saves are no longer written while the session is failed; this also recovers older files.)
	if attributes != null and attributes.is_dead("player"):
		return "Save was made after the player was defeated"
	clock = maxf(0.0, float(state.get("clock", 0.0)))
	ended = bool(state.get("ended", false))
	failed = false
	return ""


## True when a snapshot must not be written: the player has been defeated in this session.
func can_save() -> bool:
	return not failed and not (attributes != null and attributes.is_dead("player"))
