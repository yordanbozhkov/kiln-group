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
const Survival = preload("res://gameplay/survival.gd")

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
	"survival": [Survival, ["attributes"]],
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
var survival: RefCounted

var clock := 0.0
var player_position := Vector3.ZERO
var completed := false      # every objective done
var ended := false          # a rule ended the session
var failed := false         # the player was defeated or the time limit ran out
var fail_reason := ""       # "defeated", "time" or "rule" once failed
var fail_message := ""      # what a fail_session rule says (runtime 0.1.2)
var won_by_rule := false    # a win_session rule completed the session (runtime 0.1.2)
## True while restoring a save from an earlier release of the same game (improvement plan 3.7): progress carries
## over, and anything that release had and this one does not (an item, a step, a pickup) is left out.
var carry_over := false
## Optional time limit from the game data (session.time_limit); 0 means the game has none.
var time_limit_s := 0.0
var time_limit_label := ""
var time_limit_message := ""
var _time_warned := false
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
		entities[e["id"]] = {"def": e, "position": positions[e["id"]], "remaining": int(e.get("quantity", 0)), "alive": true,
			"used": false}
	var limit: Variant = spec["session"].get("time_limit") if spec.has("session") else null
	if typeof(limit) == TYPE_DICTIONARY:
		time_limit_s = clampf(float(limit.get("seconds", 0)), 0.0, 14400.0)
		time_limit_label = String(limit.get("label", "Time left"))
		time_limit_message = String(limit.get("message", "Time ran out."))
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
	_tick_time_limit()


## Seconds left on the game's time limit (0 when it has run out); -1 when the game has no limit.
func time_left() -> float:
	return maxf(0.0, time_limit_s - clock) if time_limit_s > 0.0 else -1.0


## When the warning is given: a minute before the end, or a quarter of the limit if that is shorter.
func time_warning_at() -> float:
	return minf(60.0, time_limit_s / 4.0)


func _tick_time_limit() -> void:
	if time_limit_s <= 0.0 or failed or completed or ended:
		return
	var left := time_limit_s - clock
	if left <= 0.0:
		failed = true
		fail_reason = "time"
		emit("session.timed_out", {"seconds": time_limit_s})
	elif not _time_warned and left <= time_warning_at():
		_time_warned = true
		emit("timer.warning", {"seconds_left": int(ceil(left))})


## True when something in this game can lower the player's health (a hostile, hunger or cold). The HUD shows
## health only then.
func can_be_harmed() -> bool:
	if attributes == null:
		return false
	if survival != null and (survival.hunger_on() or survival.warmth_on()):
		return true
	if npc == null:
		return false
	for id: String in entities.keys():
		if entities[id]["def"]["kind"] == "npc":
			return true
	return false


## "a pry bar", "an access card", "wood": how a required item is named in a hint. Items tagged `resource` are
## uncountable (wood, stone); everything else takes an article.
func item_phrase(item_id: String) -> String:
	var def: Dictionary = items.get(item_id, {})
	var item_name := String(def.get("name", item_id)).to_lower()
	if def.get("tags", []).has("resource") or item_name.is_empty():
		return item_name
	return ("an " if "aeiou".contains(item_name.substr(0, 1)) else "a ") + item_name


## The item an entity needs that the player does not hold ("" when nothing is missing).
func missing_requirement(entity_id: String) -> String:
	if not entities.has(entity_id):
		return ""
	var need := String(entities[entity_id]["def"].get("requires_item", ""))
	if need.is_empty() or (inventory != null and inventory.count(need) > 0):
		return ""
	return need


func entity_used(entity_id: String) -> bool:
	return entities.has(entity_id) and bool(entities[entity_id].get("used", false))


## Run summary for the end panel, derived from saved state so it is right after loading a save.
## items_found counts what was taken from the world (not crafted items); optional caches are entities marked optional.
func run_stats() -> Dictionary:
	var found := 0
	var optional_total := 0
	var optional_found := 0
	for id: String in entities.keys():
		var ent: Dictionary = entities[id]
		var def: Dictionary = ent["def"]
		var taken := int(def.get("quantity", 0)) - int(ent["remaining"])
		if def.has("item_id"):
			found += maxi(0, taken)
		if bool(def.get("optional", false)):
			optional_total += 1
			if taken > 0 or not bool(ent["alive"]):
				optional_found += 1
	return {"seconds": clock, "items_found": found, "optional_found": optional_found, "optional_total": optional_total}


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
	# A tool or key the entity needs (data: requires_item). Not remembered: the player may come back with it.
	var need := missing_requirement(entity_id)
	if not need.is_empty():
		return {"ok": false, "code": "interaction.requires_item", "item_id": need}
	match ent["def"]["kind"]:
		"resource":
			if gathering == null:
				return {"ok": false, "code": "module.disabled"}
			var res: Dictionary = gathering.harvest(entity_id, actor)
			return _remember(request_id, res) if res["ok"] else res
		"marker":
			# A use step (data: use): done once, then the "use" objective that targets it is complete.
			if not ent["def"].has("use"):
				return {"ok": false, "code": "interaction.not_interactable"}
			if bool(ent.get("used", false)):
				return {"ok": false, "code": "use.already_done"}
			ent["used"] = true
			var effect := String(ent["def"]["use"].get("effect", "none"))
			var used_result := _remember(request_id, {"ok": true, "used": true, "effect": effect})
			emit("entity.used", {"entity_id": entity_id, "effect": effect})
			return used_result
		"loot":
			if ent["def"].has("food"):
				# A food pickup (runtime 0.1.2): refills hunger and is gone. Refused when not hungry.
				if survival == null:
					return {"ok": false, "code": "module.disabled"}
				if not bool(ent["alive"]):
					return {"ok": false, "code": "loot.empty"}
				var ate: Dictionary = survival.eat(float(ent["def"]["food"]))
				if not ate["ok"]:
					return ate
				ent["alive"] = false
				var eat_result := _remember(request_id, ate)
				emit("player.ate", {"amount": ate["ate"], "hunger": survival.hunger, "source": entity_id})
				emit("entity.destroyed", {"entity_id": entity_id, "cause": "used"})
				return eat_result
			if ent["def"].has("heal"):
				# A health pickup: restores health and is gone. Refused at full health so it is not wasted.
				if attributes == null:
					return {"ok": false, "code": "module.disabled"}
				if not bool(ent["alive"]):
					return {"ok": false, "code": "loot.empty"}
				var health_before: float = attributes.health("player")
				if health_before >= attributes.max_health("player") - 0.001:
					return {"ok": false, "code": "heal.full_health"}
				attributes.change("player", absf(float(ent["def"]["heal"])))
				var gained: float = attributes.health("player") - health_before
				ent["alive"] = false
				var heal_result := _remember(request_id, {"ok": true, "healed": gained})
				emit("player.healed", {"amount": gained, "health": attributes.health("player"), "source": entity_id})
				emit("entity.destroyed", {"entity_id": entity_id, "cause": "used"})
				return heal_result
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
		fail_reason = "defeated"
		emit("player.died", {"source": source})


# ---- persistence -----------------------------------------------------------------------------------

func snapshot(player_state: Dictionary) -> Dictionary:
	var world_state: Dictionary = {}
	for id: String in entities.keys():
		var ent: Dictionary = entities[id]
		world_state[id] = {"remaining": int(ent["remaining"]), "alive": bool(ent["alive"]),
			"position": [ent["position"].x, ent["position"].y, ent["position"].z]}
		if bool(ent.get("used", false)):
			world_state[id]["used"] = true
	var module_state: Dictionary = {}
	for id: String in module_order:
		var s: Dictionary = modules[id].snapshot()
		if not s.is_empty():
			module_state[id] = s
	return {"schema_version": SAVE_SCHEMA_VERSION, "release_id": release_id, "game_id": String(spec["id"]), "clock": clock, "player": player_state,
		"world": world_state, "modules": module_state, "ended": ended, "won": won_by_rule}


## Restores a snapshot. Returns "" or the reason it was rejected; a rejected save changes nothing durable
## because callers restore into a freshly assembled session.
func restore(state: Dictionary) -> String:
	if typeof(state.get("schema_version")) not in [TYPE_INT, TYPE_FLOAT] or int(state["schema_version"]) != SAVE_SCHEMA_VERSION:
		return "Save uses an unsupported schema version"
	carry_over = false
	var gid: Variant = state.get("game_id", "")
	if state.has("game_id") and (typeof(gid) != TYPE_STRING or gid != String(spec["id"])):
		return "Save belongs to a different game"
	if state.get("release_id", "") != release_id:
		# A save from another release of the same game carries over; saves from before game ids were saved do not.
		if not state.has("game_id"):
			return "Save belongs to a different release"
		carry_over = true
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
		if carry_over:
			remaining = clampi(remaining, 0, int(ent["def"].get("quantity", 0)))
		if remaining < 0 or remaining > int(ent["def"].get("quantity", 0)):
			return "Save has an out-of-range entity quantity"
		ent["remaining"] = remaining
		ent["alive"] = bool(s.get("alive", true))
		# Saves written before use steps existed have no "used" key: nothing has been used yet.
		ent["used"] = ent["def"].has("use") and s.get("used", false) is bool and bool(s.get("used", false))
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
	var saved_clock := maxf(0.0, float(state.get("clock", 0.0)))
	# A save taken after the time limit ran out is never resumed either (none is written; this covers edited files).
	if time_limit_s > 0.0 and saved_clock >= time_limit_s and not completed:
		return "Save was made after time ran out"
	clock = saved_clock
	ended = bool(state.get("ended", false))
	won_by_rule = state.get("won", false) is bool and bool(state.get("won", false))
	if won_by_rule:
		completed = true
	failed = false
	fail_reason = ""
	fail_message = ""
	_time_warned = time_limit_s > 0.0 and time_limit_s - clock <= time_warning_at()
	return ""


## True when a snapshot must not be written: the player has been defeated in this session.
func can_save() -> bool:
	return not failed and not (attributes != null and attributes.is_dead("player"))
