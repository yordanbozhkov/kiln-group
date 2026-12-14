extends RefCounted
## Small stateless/low-state modules grouped in one file. Each inner class follows the module lifecycle.

const ModuleBase = preload("res://gameplay/module_base.gd")


class Movement extends ModuleBase:
	func walk_speed() -> float:
		return float(config["walk_speed"])

	func sprint_speed() -> float:
		return maxf(float(config["sprint_speed"]), walk_speed())

	func jump_velocity(gravity: float) -> float:
		return sqrt(2.0 * gravity * float(config["jump_height"]))

	func crouch_speed() -> float:
		return walk_speed() * 0.5


class Interaction extends ModuleBase:
	const FOOTPRINT_TOLERANCE_M := 0.9

	func range_m() -> float:
		return float(config["range_m"])

	## Authoritative distance check used by every interaction operation.
	func in_range(actor: Vector3, target: Vector3) -> bool:
		var flat := Vector2(actor.x - target.x, actor.z - target.z).length()
		return flat <= range_m() + FOOTPRINT_TOLERANCE_M and absf(actor.y - target.y) <= range_m() + 2.5


class Gathering extends ModuleBase:
	const YIELD_PER_HARVEST := 1
	const BONUS_YIELD := 2          # per harvest while the node's bonus tool (data: bonus_item) is carried
	const COOLDOWN_S := 0.3
	var _last_time := -10.0

	func harvest(entity_id: String, actor: Vector3) -> Dictionary:
		var ent: Dictionary = session.entities.get(entity_id, {})
		if ent.is_empty() or ent["def"]["kind"] != "resource":
			return {"ok": false, "code": "gathering.invalid_target"}
		if int(ent["remaining"]) <= 0:
			return {"ok": false, "code": "gathering.depleted"}
		if not session.interaction.in_range(actor, ent["position"]):
			return {"ok": false, "code": "interaction.out_of_range"}
		if session.clock - _last_time < COOLDOWN_S:
			return {"ok": false, "code": "gathering.cooldown"}
		var bonus := String(ent["def"].get("bonus_item", ""))
		var per := BONUS_YIELD if not bonus.is_empty() and session.inventory.count(bonus) > 0 else YIELD_PER_HARVEST
		var qty := mini(per, int(ent["remaining"]))
		var item_id: String = ent["def"]["item_id"]
		var err: String = session.inventory.transact([], [{"item_id": item_id, "quantity": qty}])
		if not err.is_empty() and qty > YIELD_PER_HARVEST:
			# The bonus does not fit (weight or stack): take the plain amount instead of refusing.
			qty = YIELD_PER_HARVEST
			err = session.inventory.transact([], [{"item_id": item_id, "quantity": qty}])
		if not err.is_empty():
			return {"ok": false, "code": err}
		_last_time = session.clock
		ent["remaining"] = int(ent["remaining"]) - qty
		session.emit("item.collected", {"item_id": item_id, "quantity": qty, "source": entity_id})
		if int(ent["remaining"]) <= 0:
			ent["alive"] = false
			session.emit("entity.destroyed", {"entity_id": entity_id, "cause": "depleted"})
		return {"ok": true, "item_id": item_id, "quantity": qty, "remaining": int(ent["remaining"])}


class Crafting extends ModuleBase:
	func recipe(recipe_id: String) -> Dictionary:
		for r: Dictionary in session.spec["recipes"]:
			if r["id"] == recipe_id:
				return r
		return {}

	func can_craft(recipe_id: String) -> bool:
		var r := recipe(recipe_id)
		if r.is_empty():
			return false
		for inp: Dictionary in r["inputs"]:
			if session.inventory.count(inp["item_id"]) < int(inp["quantity"]):
				return false
		return true

	func craft(recipe_id: String) -> Dictionary:
		var r := recipe(recipe_id)
		if r.is_empty():
			return {"ok": false, "code": "crafting.unknown_recipe"}
		# One transaction: ingredients are consumed and the output granted together, or nothing happens.
		var err: String = session.inventory.transact(r["inputs"], [r["output"]])
		if not err.is_empty():
			return {"ok": false, "code": err}
		session.emit("crafting.completed", {"recipe_id": recipe_id, "item_id": r["output"]["item_id"],
				"quantity": int(r["output"]["quantity"])})
		session.emit("item.collected", {"item_id": r["output"]["item_id"], "quantity": int(r["output"]["quantity"]),
				"source": "recipe:" + recipe_id})
		return {"ok": true, "item_id": r["output"]["item_id"], "quantity": int(r["output"]["quantity"])}


class Combat extends ModuleBase:
	const COOLDOWN_S := 0.6
	const MELEE_RANGE_M := 2.6
	var _last_attack := -10.0

	func damage() -> float:
		return float(config["damage"])

	func ready() -> bool:
		return session.clock - _last_attack >= COOLDOWN_S

	func attack(target_id: String, actor: Vector3) -> Dictionary:
		if not ready():
			return {"ok": false, "code": "combat.cooldown"}
		var ent: Dictionary = session.entities.get(target_id, {})
		if ent.is_empty() or ent["def"]["kind"] != "npc" or not bool(ent["alive"]):
			return {"ok": false, "code": "combat.invalid_target"}
		var flat := Vector2(actor.x - ent["position"].x, actor.z - ent["position"].z).length()
		if flat > MELEE_RANGE_M:
			return {"ok": false, "code": "combat.out_of_range"}
		_last_attack = session.clock
		var died: bool = session.attributes.change(target_id, -damage())
		session.emit("combat.hit", {"entity_id": target_id, "damage": damage(), "health": session.attributes.health(target_id)})
		if died:
			ent["alive"] = false
			session.emit("entity.destroyed", {"entity_id": target_id, "cause": "defeated"})
		return {"ok": true, "died": died}


class Npc extends ModuleBase:
	## Simple hostile state machine: idle -> chase -> attack. Direct steering over terrain (no navmesh), with a
	## line-of-sight test before noticing or hitting the player and a solid-obstacle test for every step.
	## A hit is announced: with `attack_windup_s` in the prefab's stats the hostile stops and winds up for that long
	## (event npc.windup), and the hit only lands if the player is still in reach when it ends (else npc.missed).
	## Without the stat (packages built before it existed) the hit is immediate, as it always was.
	const REACH_TOLERANCE_M := 0.25
	const STEER_ANGLES: Array[float] = [0.0, 0.785, -0.785, 1.571, -1.571]   # radians: ahead, then 45 and 90 degrees
	const MAX_SLOPE := 1.0          # rise over run (45 degrees): a drone never climbs anything steeper
	const PATROL_SPEED_SHARE := 0.5 # a patrol walks; a chase runs
	const PATROL_POINTS := 4
	var brains: Dictionary = {}   # entity id -> {state, cooldown, home, patrol}

	func start() -> void:
		for id: String in session.entities.keys():
			var ent: Dictionary = session.entities[id]
			if ent["def"]["kind"] != "npc":
				continue
			var stats: Dictionary = session.prefabs.get(ent["def"]["asset_id"], {}).get("npc", {})
			brains[id] = {"state": "idle", "cooldown": 0.0, "home": ent["position"], "winding": -1.0,
				"windup": clampf(float(stats.get("attack_windup_s", 0.0)), 0.0, 5.0),
				"speed": clampf(float(stats.get("speed", 2.5)), 0.0, 8.0),
				"aggro": clampf(float(stats.get("aggro_range_m", 10.0)), 0.0, 40.0),
				"reach": clampf(float(stats.get("attack_range_m", 1.8)), 0.5, 20.0),   # beyond 4 m: the turret (0.1.2)
				"damage": clampf(float(stats.get("attack_damage", 5.0)), 0.0, 100.0),
				"interval": clampf(float(stats.get("attack_cooldown_s", 1.2)), 0.3, 10.0),
				# Runtime 0.1.2: an idle hostile with a patrol radius walks a loop round its post, and goes back to it.
				"patrol": clampf(float(stats.get("patrol_radius_m", 0.0)), 0.0, 30.0), "leg": 0, "stuck": 0.0}
			session.attributes.add_pool(id, float(stats.get("max_health", 30.0)))

	func tick(delta: float) -> void:
		if session.attributes.is_dead("player"):
			return
		for id: String in brains.keys():
			var ent: Dictionary = session.entities[id]
			var b: Dictionary = brains[id]
			if not bool(ent["alive"]):
				b["state"] = "dead"
				continue
			b["cooldown"] = maxf(0.0, float(b["cooldown"]) - delta)
			var pos: Vector3 = ent["position"]
			var to_player := Vector2(session.player_position.x - pos.x, session.player_position.z - pos.z)
			var dist := to_player.length()
			if float(b["winding"]) >= 0.0:
				# Winding up: stands still. Stepping out of reach (or behind cover) before it ends avoids the hit.
				b["winding"] = float(b["winding"]) - delta
				if float(b["winding"]) <= 0.0:
					b["winding"] = -1.0
					b["cooldown"] = float(b["interval"])
					if dist <= float(b["reach"]) + REACH_TOLERANCE_M and session.has_line_of_sight(pos, session.player_position, id):
						session.damage_player(float(b["damage"]), id)
					else:
						session.emit("npc.missed", {"entity_id": id})
				continue
			# Sight is only tested when it matters: noticing the player from idle, and before each attack.
			if dist > float(b["aggro"]) * 1.5:
				b["state"] = "idle"
			elif dist <= float(b["reach"]):
				b["state"] = "attack"
			elif b["state"] != "idle" or (dist <= float(b["aggro"]) and session.has_line_of_sight(pos, session.player_position, id)):
				b["state"] = "chase"
			if b["state"] == "idle" and float(b["patrol"]) > 0.0:
				_patrol(id, ent, b, delta)
			elif b["state"] == "chase" and dist > 0.01:
				_step(id, ent, to_player / dist, float(b["speed"]) * delta)
			elif b["state"] == "attack" and float(b["cooldown"]) <= 0.0:
				if session.has_line_of_sight(pos, session.player_position, id):
					if float(b["windup"]) > 0.0:
						b["winding"] = float(b["windup"])
						session.emit("npc.windup", {"entity_id": id, "seconds": float(b["windup"])})
					else:
						b["cooldown"] = float(b["interval"])
						session.damage_player(float(b["damage"]), id)
				elif dist > 0.3:
					_step(id, ent, to_player / dist, float(b["speed"]) * delta)   # a wall is between: work round it

	## The next corner of the patrol square round the post. A blocked corner is skipped after a second of trying.
	func patrol_point(b: Dictionary) -> Vector3:
		var home: Vector3 = b["home"]
		var angle := PI / 4.0 + TAU * float(int(b["leg"]) % PATROL_POINTS) / float(PATROL_POINTS)
		return home + Vector3(cos(angle), 0.0, sin(angle)) * float(b["patrol"])

	func _patrol(id: String, ent: Dictionary, b: Dictionary, delta: float) -> void:
		var pos: Vector3 = ent["position"]
		var target := patrol_point(b)
		var to := Vector2(target.x - pos.x, target.z - pos.z)
		if to.length() < 0.5:
			b["leg"] = int(b["leg"]) + 1
			b["stuck"] = 0.0
			return
		_step(id, ent, to.normalized(), float(b["speed"]) * PATROL_SPEED_SHARE * delta)
		if (ent["position"] as Vector3).is_equal_approx(pos):
			b["stuck"] = float(b["stuck"]) + delta
			if float(b["stuck"]) > 1.0:
				b["leg"] = int(b["leg"]) + 1
				b["stuck"] = 0.0

	## How far through its wind-up a hostile is: 0 when not winding up, rising to 1 just before the hit.
	func windup_progress(id: String) -> float:
		var b: Dictionary = brains.get(id, {})
		if b.is_empty() or float(b["winding"]) < 0.0 or float(b["windup"]) <= 0.0:
			return 0.0
		return clampf(1.0 - float(b["winding"]) / float(b["windup"]), 0.02, 1.0)

	## Moves one step towards `dir`, trying straight ahead first and then turning up to 90 degrees either way
	## around a solid obstacle. Never climbs walls or cliffs, never passes through a solid prop or building.
	func _step(id: String, ent: Dictionary, dir: Vector2, length: float) -> void:
		var pos: Vector3 = ent["position"]
		for angle: float in STEER_ANGLES:
			var d := dir.rotated(angle) * length
			var next := Vector3(pos.x + d.x, pos.y, pos.z + d.y)
			next.y = session.terrain_height(next.x, next.z)
			# The slope of this step, not its height: short steps would otherwise walk up any cliff (RT-11).
			if absf(next.y - session.terrain_height(pos.x, pos.z)) > maxf(length, 0.05) * MAX_SLOPE:
				continue
			if session.move_blocked(pos, next, id):
				continue
			ent["position"] = next
			return
