extends Node
## Scripted player used by automated runtime tests. It drives the real CharacterBody3D through the same
## movement code as a human and calls the same validated session operations, so an objective only
## completes if the player can physically reach the target in the generated world.

signal finished(result: Dictionary)

const STEP_LIMIT_M := 1.3
const OBJECTIVE_TIMEOUT_S := 300.0
# A scripted player is faster and steadier than a person. Kiln Check passes only if it finished with room to spare,
# so a game it barely survives is not called playable (RT-12).
const MIN_TIME_LEFT_SHARE := 0.25    # at least a quarter of the time limit left
const MIN_HEALTH_SHARE := 0.2        # never below a fifth of full health
const MAX_OBTAIN_DEPTH := 6        # a tool that needs a tool that needs a tool ... stops here

var game: Node3D
var shots_dir := ""
var result: Dictionary = {"ok": false, "objectives": [], "errors": [], "replans": 0}
var _field := PackedInt32Array()
var _field_target := Vector2i(-1, -1)
var _blocked := PackedByteArray()
var _blocked_props := PackedByteArray()
var _stuck_time := 0.0
var _last_pos := Vector3.ZERO
var _unstick_time := 0.0
var _unstick_dir := 1.0
# Play measurements, reported under result["stats"].
var _min_health := INF
var _distance := 0.0
var _attacks := 0
var _interactions := 0
var _prev_pos := Vector3.INF


func _ready() -> void:
	_build_blocked()
	_run.call_deferred()


func _physics_process(_delta: float) -> void:
	var s: RefCounted = game.session
	if s.attributes != null:
		_min_health = minf(_min_health, s.attributes.health("player"))
	var pos: Vector3 = game.player.global_position
	if _prev_pos != Vector3.INF:
		var step := Vector2(pos.x - _prev_pos.x, pos.z - _prev_pos.z).length()
		if step < 2.0:   # ignore the return to safe ground after a fall
			_distance += step
	_prev_pos = pos


## Aims at an entity and reports whether the shared target pick (range, facing, clear view) selects it, or an
## entity that gives the same item.
func _aim(id: String) -> bool:
	var s: RefCounted = game.session
	var ent: Dictionary = s.entities[id]
	game.player.aim_at(ent["position"] + Vector3(0, 0.6, 0))
	var picked: String = game.find_target()
	if picked == id:
		return true
	if picked.is_empty() or not ent["def"].has("item_id"):
		return false
	# Another source of the same item will do, as long as it is not behind a tool the player does not carry.
	return s.entities[picked]["def"].get("item_id", "") == ent["def"]["item_id"] and s.missing_requirement(picked).is_empty()


## Walks round a target to find a spot with a clear view of it: tries closer, then to each side.
func _find_view(id: String, reach: float) -> bool:
	var s: RefCounted = game.session
	var pos: Vector3 = s.entities[id]["position"]
	var p: CharacterBody3D = game.player
	var away := Vector3(p.global_position.x - pos.x, 0.0, p.global_position.z - pos.z)
	if away.length() < 0.1:
		away = Vector3(1, 0, 0)
	away = away.normalized()
	var errors_before: int = result["errors"].size()
	for angle: float in [0.0, 1.2, -1.2, 2.4, -2.4, PI]:
		var spot := pos + away.rotated(Vector3.UP, angle) * maxf(1.0, reach * 0.6)
		await _travel(spot, 0.4, 20.0)
		if _aim(id):
			result["errors"].resize(errors_before)   # a spot that could not be reached does not matter now
			result["view_searches"] = int(result.get("view_searches", 0)) + 1
			return true
	return false


func _vertex(pos: Vector3) -> Vector2i:
	var w: RefCounted = game.world
	var half: float = w.size / 2.0
	return Vector2i(clampi(roundi((pos.x + half) / w.cell), 0, w.samples - 1), clampi(roundi((pos.z + half) / w.cell), 0, w.samples - 1))


func _vertex_pos(v: Vector2i) -> Vector3:
	var w: RefCounted = game.world
	var half: float = w.size / 2.0
	var x: float = v.x * w.cell - half
	var z: float = v.y * w.cell - half
	return Vector3(x, w.height(x, z), z)


func _build_blocked() -> void:
	var w: RefCounted = game.world
	var n: int = w.samples
	_blocked.resize(n * n)
	_blocked_props.resize(n * n)
	var half: float = w.size / 2.0
	for j in n:
		for i in n:
			var k := j * n + i
			var x: float = i * w.cell - half
			var z: float = j * w.cell - half
			var closed := false
			if w.has_water and w.heights[k] < w.water_level - 0.6:
				closed = true
			# A building the player can enter still has solid walls. The preferred plan walks around it; the
			# fallback plan (used when the goal or the player is inside one) may cross it through the doorway.
			var walled := false
			for rect: Dictionary in w.structure_rects:
				if absf(x - rect["center"].x) <= rect["half"].x + 0.8 and absf(z - rect["center"].y) <= rect["half"].y + 0.8:
					if rect["enterable"]:
						walled = true
					else:
						closed = true
			_blocked[k] = 1 if closed else 0
			_blocked_props[k] = 1 if closed or walled else 0
	# Solid props (trunks, boulders, crates) block the nearest vertex in the preferred plan.
	var instances: Dictionary = game.pkg.instances
	for row: Array in instances["instances"]:
		var prefab: Dictionary = game.pkg.prefabs[instances["assets"][int(row[0])]]
		var solid := false
		for part: Dictionary in prefab["parts"]:
			solid = solid or bool(part.get("solid", false))
		if solid:
			var v := _vertex(Vector3(float(row[1]) / 100.0, 0, float(row[3]) / 100.0))
			_blocked_props[v.y * n + v.x] = 1


## Breadth-first distance field from the goal over the 2 m vertex grid (same walkability rules as the
## compiler's reachability check). Returns false if the start is not connected.
func _plan(goal: Vector3, avoid_props: bool) -> bool:
	var w: RefCounted = game.world
	var n: int = w.samples
	var blocked := _blocked_props if avoid_props else _blocked
	_field.resize(n * n)
	_field.fill(-1)
	var g := _vertex(goal)
	_field_target = g
	var queue := PackedInt32Array()
	queue.append(g.y * n + g.x)
	_field[g.y * n + g.x] = 0
	var head := 0
	var step_cm := STEP_LIMIT_M
	while head < queue.size():
		var k := queue[head]
		head += 1
		var i := k % n
		var j := k / n
		var here: float = w.heights[k]
		var d := _field[k]
		for dj in range(-1, 2):
			for di in range(-1, 2):
				if di == 0 and dj == 0:
					continue
				var a := i + di
				var b := j + dj
				if a < 0 or b < 0 or a >= n or b >= n:
					continue
				var nk := b * n + a
				if _field[nk] >= 0 or (blocked[nk] == 1 and nk != g.y * n + g.x):
					continue
				var limit := step_cm * (1.414 if di != 0 and dj != 0 else 1.0)
				if absf(w.heights[nk] - here) > limit:
					continue
				_field[nk] = d + (14 if di != 0 and dj != 0 else 10)
				queue.append(nk)
	var s := _vertex(game.player.global_position)
	return _field[s.y * n + s.x] >= 0


func _next_waypoint() -> Vector3:
	var w: RefCounted = game.world
	var n: int = w.samples
	var s := _vertex(game.player.global_position)
	var best := s
	var best_d := _field[s.y * n + s.x]
	if best_d < 0:
		best_d = 1 << 30
	for dj in range(-1, 2):
		for di in range(-1, 2):
			var a := s.x + di
			var b := s.y + dj
			if a < 0 or b < 0 or a >= n or b >= n:
				continue
			var d := _field[b * n + a]
			if d >= 0 and d < best_d:
				best_d = d
				best = Vector2i(a, b)
	return _vertex_pos(best)


## Walks to within `stop_distance` (horizontal) of `goal`. Returns true on arrival.
func _travel(goal: Vector3, stop_distance: float, timeout_s: float) -> bool:
	var p: CharacterBody3D = game.player
	if not _plan(goal, true) and not _plan(goal, false):
		result["errors"].append("no path to %s" % str(goal))
		return false
	var deadline: float = game.session.clock + timeout_s
	_stuck_time = 0.0
	_last_pos = p.global_position
	while game.session.clock < deadline and not game.session.failed:
		var flat := Vector2(goal.x - p.global_position.x, goal.z - p.global_position.z)
		if flat.length() <= stop_distance:
			p.intent_move = Vector2.ZERO
			p.intent_jump = false
			return true
		var aim := goal if flat.length() < 3.5 else _next_waypoint()
		p.look_towards(aim)
		p.intent_sprint = true
		p.intent_jump = false
		if _unstick_time > 0.0:
			_unstick_time -= 1.0 / 60.0
			p.intent_move = Vector2(_unstick_dir, 0.2)
			p.intent_jump = true
		else:
			p.intent_move = Vector2(0, 1)
		await get_tree().physics_frame
		var moved := Vector2(p.global_position.x - _last_pos.x, p.global_position.z - _last_pos.z).length()
		_last_pos = p.global_position
		if moved < 0.01:
			_stuck_time += 1.0 / 60.0
			if _stuck_time > 0.6:
				_stuck_time = 0.0
				_unstick_time = 0.7
				_unstick_dir = -_unstick_dir
				result["replans"] = int(result["replans"]) + 1
				_plan(goal, false)
		else:
			_stuck_time = maxf(0.0, _stuck_time - 0.5 / 60.0)
	p.intent_move = Vector2.ZERO
	if not game.session.failed:      # a failed session is reported once, by _run
		result["errors"].append("timed out travelling to %s" % str(goal))
	return false


func _wait(seconds: float) -> void:
	var until: float = game.session.clock + seconds
	while game.session.clock < until:
		await get_tree().physics_frame


func _sources(item_id: String) -> Array[String]:
	var ids: Array[String] = []
	for id: String in game.session.entities.keys():
		var ent: Dictionary = game.session.entities[id]
		if bool(ent["alive"]) and int(ent["remaining"]) > 0 and ent["def"].get("item_id", "") == item_id:
			ids.append(id)
	var origin: Vector3 = game.player.global_position
	ids.sort_custom(func(a: String, b: String) -> bool:
		return origin.distance_squared_to(game.session.entities[a]["position"]) < origin.distance_squared_to(game.session.entities[b]["position"]))
	return ids


func _recipe_for(item_id: String) -> Dictionary:
	for r: Dictionary in game.session.spec["recipes"]:
		if r["output"]["item_id"] == item_id:
			return r
	return {}


## Crafts one batch of a recipe, first obtaining whatever inputs are missing. Getting one input can use up another
## (a tool crafted on the way), so the inputs are checked again until all are held.
func _craft(recipe: Dictionary, depth: int) -> bool:
	var s: RefCounted = game.session
	for attempt in 4:
		var complete := true
		for inp: Dictionary in recipe["inputs"]:
			if s.inventory.count(inp["item_id"]) < int(inp["quantity"]):
				complete = false
				if not await _obtain(inp["item_id"], int(inp["quantity"]), depth + 1):
					return false
		if complete:
			break
	var res: Dictionary = game.craft(recipe["id"])
	if not res["ok"]:
		result["errors"].append("craft failed: %s" % res["code"])
	return res["ok"]


## Gets the inventory to hold `quantity` of the item, the way a person has to: from a source that needs no tool or
## whose tool is already carried; otherwise by first getting the tool a source needs; otherwise by crafting the
## item. Returns false if the game cannot supply it.
func _obtain(item_id: String, quantity: int, depth: int = 0) -> bool:
	var s: RefCounted = game.session
	if depth > MAX_OBTAIN_DEPTH:
		result["errors"].append("%s needs a chain of tools that is too long" % item_id)
		return false
	var reach: float = maxf(1.2, s.interaction.range_m() - 0.4)
	var guard := 0
	while s.inventory.count(item_id) < quantity and guard < 60 and not s.failed:
		guard += 1
		var open: Array[String] = []
		var gated: Array[String] = []
		for source: String in _sources(item_id):
			if s.missing_requirement(source).is_empty():
				open.append(source)
			else:
				gated.append(source)
		if open.is_empty():
			if not gated.is_empty():
				# Every remaining source needs a tool: get the tool, then look again.
				if not await _obtain(s.missing_requirement(gated[0]), 1, depth + 1):
					return false
				continue
			var recipe := _recipe_for(item_id)
			if recipe.is_empty():
				result["errors"].append("no remaining source for %s" % item_id)
				return false
			if not await _craft(recipe, depth):
				return false
			continue
		var id: String = open[0]
		if not await _travel(s.entities[id]["position"], reach, 240.0):
			return false
		var tries := 0
		while s.inventory.count(item_id) < quantity and bool(s.entities[id]["alive"]) and tries < 400:
			tries += 1
			# Same rules as a person: the target must be in range, in front and in clear view.
			if not _aim(id) and not await _find_view(id, reach):
				result["errors"].append("no clear view of %s" % id)
				return false
			var res: Dictionary = game.interact_with_target()
			if res["ok"]:
				_interactions += 1
			elif res["code"] != "gathering.cooldown":
				result["errors"].append("interact %s failed: %s" % [id, res["code"]])
				return false
			await _wait(0.12)
	return s.inventory.count(item_id) >= quantity


## Walks to a marker with a use step, gets the item it needs if that is missing, and uses it with the interact key.
func _use(entity_id: String) -> bool:
	var s: RefCounted = game.session
	var need: String = s.missing_requirement(entity_id)
	if not need.is_empty() and not await _obtain(need, 1):
		return false
	var reach: float = maxf(1.2, s.interaction.range_m() - 0.4)
	if not await _travel(s.entities[entity_id]["position"], reach, OBJECTIVE_TIMEOUT_S):
		return false
	if not _aim(entity_id) and not await _find_view(entity_id, reach):
		result["errors"].append("no clear view of %s" % entity_id)
		return false
	var res: Dictionary = game.interact_with_target()
	if not res["ok"]:
		result["errors"].append("use %s failed: %s" % [entity_id, res["code"]])
		return false
	_interactions += 1
	return true


func _shot(label: String) -> void:
	if shots_dir.is_empty() or DisplayServer.get_name() == "headless":
		return
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	img.save_png(shots_dir.path_join(label + ".png"))


func _run() -> void:
	var s: RefCounted = game.session
	await _wait(0.5)   # let the player settle on the terrain
	await _shot("00_start")
	var index := 0
	for o: Dictionary in s.spec["objectives"]:
		index += 1
		var started: float = s.clock
		var ok := true
		if not s.objectives.completed.has(o["id"]):
			match o["type"]:
				"collect":
					ok = await _obtain(o["target_id"], int(o["quantity"]))
				"craft":
					var recipe := _recipe_for(o["target_id"])
					var batches := ceili(float(o["quantity"]) / float(recipe["output"]["quantity"]))
					for b in batches:
						if ok:
							ok = await _craft(recipe, 0)
				"use":
					ok = await _use(o["target_id"])
					await _wait(0.2)
				"reach":
					ok = await _travel(s.entities[o["target_id"]]["position"], 1.5, OBJECTIVE_TIMEOUT_S)
					await _wait(0.2)
				"defeat":
					var deadline: float = s.clock + OBJECTIVE_TIMEOUT_S
					while ok and bool(s.entities[o["target_id"]]["alive"]) and s.clock < deadline and not s.failed:
						ok = await _travel(s.entities[o["target_id"]]["position"], 1.8, 120.0)
						# Attack only what the shared target pick selects, and only when the weapon is ready.
						if ok and s.combat.ready() and _aim(o["target_id"]):
							_attacks += 1
							game.attack_target()
						await _wait(0.1)
		await _wait(0.1)
		var done: bool = s.objectives.completed.has(o["id"])
		result["objectives"].append({"id": o["id"], "type": o["type"], "completed": done,
			"sim_seconds": snappedf(s.clock - started, 0.01)})
		await _shot("%02d_%s" % [index, o["id"]])
		if not done or not ok:
			result["errors"].append("objective %s not completed" % o["id"])
			break
	if s.failed:
		result["errors"].append("the session failed: %s" % ("the time limit ran out" if s.fail_reason == "time" else ("a rule ended it as lost: " + s.fail_message) if s.fail_reason == "rule" else "the player was defeated"))
	elif s.objectives.all_complete() and result["errors"].is_empty():
		if s.time_limit_s > 0.0 and s.time_left() < s.time_limit_s * MIN_TIME_LEFT_SHARE:
			result["errors"].append("too little time to spare: %d of %d seconds left; a person would likely run out" % [int(s.time_left()), int(s.time_limit_s)])
		if s.attributes != null and _min_health != INF and _min_health < s.attributes.max_health("player") * MIN_HEALTH_SHARE:
			result["errors"].append("too little health to spare: down to %d of %d; a person would likely be defeated" % [int(_min_health), int(s.attributes.max_health("player"))])
	result["ok"] = s.objectives.all_complete() and result["errors"].is_empty()
	result["sim_seconds"] = snappedf(s.clock, 0.01)
	result["completed"] = s.completed
	result["ended"] = s.ended
	# Fail state and time limit (new in runtime 0.1.1): a run that is defeated or runs out of time is not ok.
	result["failed"] = s.failed
	result["fail_reason"] = s.fail_reason
	result["time_limit_s"] = s.time_limit_s if s.time_limit_s > 0.0 else null
	result["time_left_s"] = snappedf(s.time_left(), 0.01) if s.time_limit_s > 0.0 else null
	var run: Dictionary = s.run_stats()
	result["items_found"] = int(run["items_found"])
	result["optional_found"] = int(run["optional_found"])
	result["optional_total"] = int(run["optional_total"])
	result["inventory"] = s.inventory.counts.duplicate() if s.inventory != null else {}
	result["player_position"] = [game.player.global_position.x, game.player.global_position.y, game.player.global_position.z]
	result["event_count"] = s.event_log.size()
	result["events"] = s.event_log.filter(func(e: Dictionary) -> bool: return e["event"] in ["objective.completed", "session.completed", "session.ended", "crafting.completed", "notify"])
	result["stats"] = {"min_health": snappedf(_min_health, 0.1) if _min_health != INF else null,
		"distance_m": snappedf(_distance, 0.1), "attacks": _attacks, "interactions": _interactions}
	result["prop_chunks"] = game.world.prop_stats
	result["rule_guards"] = {"depth_hits": s.depth_guard_hits, "budget_exceeded": s.rules.budget_exceeded if s.rules != null else 0}
	finished.emit(result)
