extends RefCounted
## Domain unit tests for the gameplay framework. They run inside the real runtime (`--mode=unit`) against
## the same GameSession code that play mode uses; no scene nodes are needed. Each test builds a fresh
## session from an in-memory spec. Results are written as JSON for the Python test runner.

const Session = preload("res://gameplay/session.gd")
const SaveStore = preload("res://save/save_store.gd")
const Schema = preload("res://core/schema.gd")
const PlayerSettings = preload("res://core/player_settings.gd")

var tmp_dir := ""
var _cases: Array[Dictionary] = []
var _current_failures: Array[String] = []
var _events: Array[String] = []
var _sessions: Array[RefCounted] = []


func check(condition: bool, message: String) -> void:
	if not condition:
		_current_failures.append(message)


func eq(actual: Variant, expected: Variant, message: String) -> void:
	if typeof(actual) != typeof(expected) or actual != expected:
		_current_failures.append("%s: expected %s, got %s" % [message, str(expected), str(actual)])


func run() -> Dictionary:
	var names: Array[String] = []
	for m: Dictionary in get_method_list():
		if String(m["name"]).begins_with("test_"):
			names.append(m["name"])
	names.sort()
	var failed := 0
	for test_name: String in names:
		_current_failures = []
		_events = []
		call(test_name)
		for s: RefCounted in _sessions:
			s.dispose()
		_sessions.clear()
		if not _current_failures.is_empty():
			failed += 1
		_cases.append({"name": test_name, "ok": _current_failures.is_empty(), "failures": _current_failures})
	return {"ok": failed == 0, "passed": names.size() - failed, "failed": failed, "cases": _cases}


# ---- fixtures ----------------------------------------------------------------------------------------

func _module(id: String, config: Dictionary = {}) -> Dictionary:
	return {"id": id, "version": "1.0.0", "config": config}


func _entity(id: String, kind: String, extra: Dictionary = {}) -> Dictionary:
	var e := {"id": id, "asset_id": "builtin.any", "kind": kind, "position": [0, 0, 0], "rotation_deg": [0, 0, 0], "scale": [1, 1, 1]}
	e.merge(extra)
	return e


func _spec(rules: Array = [], modules: Array = []) -> Dictionary:
	if modules.is_empty():
		modules = [_module("movement", {"walk_speed": 4.0, "sprint_speed": 7.0, "jump_height": 1.0}),
			_module("interaction", {"range_m": 3.0}), _module("attributes", {"max_health": 100.0}),
			_module("inventory", {"capacity_kg": 20.0}), _module("gathering"), _module("crafting"),
			_module("combat", {"damage": 10.0}), _module("objectives"), _module("rules"), _module("npc")]
	return {
		"id": "unit", "title": "Unit", "revision": 1,
		"items": [
			{"id": "wood", "name": "Wood", "weight_kg": 1.0, "max_stack": 10, "tags": []},
			{"id": "stone", "name": "Stone", "weight_kg": 2.0, "max_stack": 5, "tags": []},
			{"id": "kit", "name": "Kit", "weight_kg": 3.0, "max_stack": 2, "tags": []}],
		"recipes": [{"id": "make_kit", "inputs": [{"item_id": "wood", "quantity": 2}, {"item_id": "stone", "quantity": 1}],
			"output": {"item_id": "kit", "quantity": 1}}],
		"modules": modules,
		"entities": [
			_entity("tree", "resource", {"item_id": "wood", "quantity": 3}),
			_entity("rock", "resource", {"item_id": "stone", "quantity": 2}),
			_entity("cache", "loot", {"item_id": "wood", "quantity": 2}),
			_entity("goal", "marker"), _entity("drone", "npc"), _entity("barrel", "prop")],
		"objectives": [
			{"id": "get_wood", "type": "collect", "target_id": "wood", "quantity": 2, "label": "Collect wood"},
			{"id": "make", "type": "craft", "target_id": "kit", "quantity": 1, "label": "Craft a kit"},
			{"id": "go", "type": "reach", "target_id": "goal", "quantity": 1, "label": "Reach the goal"}],
		"rules": rules,
	}


const POSITIONS := {"tree": Vector3(2, 0, 0), "rock": Vector3(0, 0, 2), "cache": Vector3(-2, 0, 0), "goal": Vector3(20, 0, 0),
	"drone": Vector3(40, 0, 0), "barrel": Vector3(0, 0, -2)}


func _session(rules: Array = [], release := "r-unit") -> RefCounted:
	var s: RefCounted = Session.new()
	_sessions.append(s)
	var err: String = s.assemble(_spec(rules), release, {}, POSITIONS)
	check(err.is_empty(), "assemble failed: " + err)
	s.event_emitted.connect(func(event_name: String, _payload: Dictionary) -> void: _events.append(event_name))
	s.start()
	s.begin()
	return s


func _count(event_name: String) -> int:
	return _events.count(event_name)


func _advance(s: RefCounted, seconds: float) -> void:
	var t := 0.0
	while t < seconds:
		s.tick(0.1)
		t += 0.1


# ---- module assembly ----------------------------------------------------------------------------------

func test_assembly_orders_modules_by_dependency() -> void:
	var s := _session()
	var order: Array[String] = s.module_order
	check(order.find("interaction") > order.find("movement"), "interaction must start after movement")
	check(order.find("inventory") > order.find("interaction"), "inventory must start after interaction")
	check(order.find("rules") > order.find("objectives"), "rules must start after objectives")
	eq(order.size(), 10, "all ten modules assembled")


func test_assembly_rejects_missing_dependency() -> void:
	var s: RefCounted = Session.new()
	var err: String = s.assemble(_spec([], [_module("movement", {"walk_speed": 4.0, "sprint_speed": 7.0, "jump_height": 1.0}),
		_module("inventory", {"capacity_kg": 20.0})]), "r", {}, POSITIONS)
	check(err.contains("requires interaction"), "missing dependency must be reported, got: " + err)


func test_assembly_rejects_unknown_and_duplicate_modules() -> void:
	var s: RefCounted = Session.new()
	check(not String(s.assemble(_spec([], [_module("teleport")]), "r", {}, POSITIONS)).is_empty(), "unknown module rejected")
	var s2: RefCounted = Session.new()
	var mv := _module("movement", {"walk_speed": 4.0, "sprint_speed": 7.0, "jump_height": 1.0})
	check(String(s2.assemble(_spec([], [mv, mv]), "r", {}, POSITIONS)).contains("twice"), "duplicate module rejected")


# ---- inventory ------------------------------------------------------------------------------------------

func test_inventory_transactions_are_atomic() -> void:
	var s := _session()
	eq(s.inventory.transact([], [{"item_id": "wood", "quantity": 3}]), "", "add wood")
	eq(s.inventory.transact([{"item_id": "wood", "quantity": 5}], [{"item_id": "stone", "quantity": 1}]), "inventory.insufficient", "remove too many")
	eq(s.inventory.count("wood"), 3, "wood unchanged after failed transaction")
	eq(s.inventory.count("stone"), 0, "stone not granted by failed transaction")
	# The add half is invalid, so the valid remove half must not happen either.
	eq(s.inventory.transact([{"item_id": "wood", "quantity": 1}], [{"item_id": "ghost", "quantity": 1}]), "inventory.unknown_item", "unknown item")
	eq(s.inventory.count("wood"), 3, "wood unchanged after unknown item")


func test_inventory_rejects_invalid_quantities() -> void:
	var s := _session()
	for bad: Variant in [-1, 0, 1.5, "2", null, 100000, NAN]:
		eq(s.inventory.transact([], [{"item_id": "wood", "quantity": bad}]), "inventory.invalid_quantity", "quantity %s" % str(bad))
	eq(s.inventory.transact([], ["wood"]), "inventory.malformed", "malformed line")
	eq(s.inventory.transact([], [{"item_id": 7, "quantity": 1}]), "inventory.unknown_item", "non-string item id")
	eq(s.inventory.counts.size(), 0, "nothing was added")
	eq(s.inventory.weight_kg(), 0.0, "weight still zero")


func test_inventory_enforces_stack_and_capacity() -> void:
	var s := _session()
	eq(s.inventory.transact([], [{"item_id": "wood", "quantity": 11}]), "inventory.stack_full", "stack limit")
	eq(s.inventory.transact([], [{"item_id": "wood", "quantity": 10}]), "", "fill wood stack (10 kg)")
	eq(s.inventory.transact([], [{"item_id": "stone", "quantity": 5}]), "", "fill stone stack (10 kg)")
	eq(s.inventory.weight_kg(), 20.0, "at capacity")
	eq(s.inventory.transact([], [{"item_id": "kit", "quantity": 1}]), "inventory.over_capacity", "capacity limit")
	eq(s.inventory.count("kit"), 0, "kit not added over capacity")
	# Two lines for the same item are aggregated before limits are checked.
	var s2 := _session()
	eq(s2.inventory.transact([], [{"item_id": "wood", "quantity": 6}, {"item_id": "wood", "quantity": 6}]), "inventory.stack_full", "aggregated stack limit")
	eq(s2.inventory.count("wood"), 0, "aggregated failure leaves nothing")


# ---- crafting ---------------------------------------------------------------------------------------------

func test_crafting_is_atomic() -> void:
	var s := _session()
	s.inventory.transact([], [{"item_id": "wood", "quantity": 2}])
	eq(s.op_craft("make_kit")["code"], "inventory.insufficient", "missing stone")
	eq(s.inventory.count("wood"), 2, "wood not consumed by failed craft")
	eq(_count("crafting.completed"), 0, "no completion event on failure")
	s.inventory.transact([], [{"item_id": "stone", "quantity": 1}])
	check(s.op_craft("make_kit")["ok"], "craft succeeds with all inputs")
	eq([s.inventory.count("wood"), s.inventory.count("stone"), s.inventory.count("kit")], [0, 0, 1], "inputs consumed, output granted")
	eq(s.op_craft("nope")["code"], "crafting.unknown_recipe", "unknown recipe")


func test_crafting_does_not_consume_when_output_cannot_fit() -> void:
	var s := _session()
	s.inventory.counts = {"kit": 2, "wood": 2, "stone": 1}       # kit stack is already full
	eq(s.op_craft("make_kit")["code"], "inventory.stack_full", "output stack full")
	eq([s.inventory.count("wood"), s.inventory.count("stone"), s.inventory.count("kit")], [2, 1, 2], "nothing consumed")


func test_duplicate_craft_request_is_idempotent() -> void:
	var s := _session()
	s.inventory.counts = {"wood": 4, "stone": 2}
	var first: Dictionary = s.op_craft("make_kit", "req-craft-1")
	var again: Dictionary = s.op_craft("make_kit", "req-craft-1")
	check(first["ok"] and again["ok"] and again.get("replayed", false), "second call is a replay")
	eq(s.inventory.count("kit"), 1, "only one kit crafted")
	eq(s.inventory.count("wood"), 2, "inputs consumed once")


# ---- interaction, gathering, loot ----------------------------------------------------------------------------

func test_interaction_requires_range_and_a_valid_target() -> void:
	var s := _session()
	eq(s.op_interact("tree", Vector3(30, 0, 0))["code"], "interaction.out_of_range", "far away")
	eq(s.op_interact("tree", Vector3(2, 40, 0))["code"], "interaction.out_of_range", "far above")
	eq(s.op_interact("ghost", Vector3.ZERO)["code"], "interaction.invalid_target", "unknown entity")
	eq(s.op_interact("barrel", Vector3.ZERO)["code"], "interaction.not_interactable", "props are not interactable")
	eq(s.inventory.counts.size(), 0, "nothing granted")


func test_gathering_depletes_and_respects_cooldown() -> void:
	var s := _session()
	check(s.op_interact("tree", Vector3.ZERO)["ok"], "first harvest")
	eq(s.op_interact("tree", Vector3.ZERO)["code"], "gathering.cooldown", "cooldown blocks an immediate second harvest")
	_advance(s, 0.5)
	check(s.op_interact("tree", Vector3.ZERO)["ok"], "second harvest")
	_advance(s, 0.5)
	check(s.op_interact("tree", Vector3.ZERO)["ok"], "third harvest")
	_advance(s, 0.5)
	eq(s.op_interact("tree", Vector3.ZERO)["code"], "gathering.depleted", "node is empty")
	eq(s.inventory.count("wood"), 3, "exactly the node's quantity was granted")
	check(s.entity_destroyed("tree"), "depleted node is destroyed")
	eq(_count("entity.destroyed"), 1, "destroyed once")


func test_duplicate_interaction_request_grants_once() -> void:
	var s := _session()
	var first: Dictionary = s.op_interact("cache", Vector3.ZERO, "req-1")
	var again: Dictionary = s.op_interact("cache", Vector3.ZERO, "req-1")
	check(first["ok"] and again["ok"] and again.get("replayed", false), "replay returns the original result")
	eq(s.inventory.count("wood"), 2, "loot granted once")
	eq(_count("item.collected"), 1, "one collection event")


func test_simultaneous_pickup_has_one_winner() -> void:
	var s := _session()
	var a: Dictionary = s.op_interact("cache", Vector3.ZERO, "player-a-1")
	var b: Dictionary = s.op_interact("cache", Vector3.ZERO, "player-b-1")
	check(a["ok"], "first request wins")
	eq(b.get("code", ""), "loot.empty", "second request finds it empty")
	eq(s.inventory.count("wood"), 2, "quantity granted exactly once")


func test_full_inventory_leaves_loot_in_the_world() -> void:
	var s := _session()
	s.inventory.counts = {"wood": 9}
	eq(s.op_interact("cache", Vector3.ZERO, "req-full")["code"], "inventory.stack_full", "stack would overflow")
	eq(int(s.entities["cache"]["remaining"]), 2, "loot still there")
	s.inventory.counts = {"wood": 1}
	check(s.op_interact("cache", Vector3.ZERO, "req-full")["ok"], "a failed request is not remembered, retry succeeds")


# ---- objectives -------------------------------------------------------------------------------------------------

func test_objectives_complete_in_order_from_state() -> void:
	var s := _session()
	s.update_player_position(Vector3(20, 0, 0))          # stand in the goal before it is the active objective
	eq(s.objectives.active()["id"], "get_wood", "first objective still active")
	eq(_count("objective.completed"), 0, "reaching the goal early completes nothing")
	s.op_interact("cache", Vector3.ZERO)                  # wood x2 -> objective 1
	eq(s.objectives.active()["id"], "make", "second objective active")
	s.inventory.transact([], [{"item_id": "stone", "quantity": 1}])
	s.op_craft("make_kit")
	# The player is already inside the goal marker, so the final objective resolves immediately.
	check(s.objectives.all_complete() and s.completed, "chain complete")
	eq(_count("objective.completed"), 3, "three completions")
	eq(_count("session.completed"), 1, "session completed once")


func test_objective_completion_is_not_replayable() -> void:
	var s := _session()
	check(s.objectives.complete("get_wood"), "first completion")
	check(not s.objectives.complete("get_wood"), "second completion refused")
	check(not s.objectives.complete("unknown"), "unknown objective refused")
	eq(_count("objective.completed"), 1, "one event")


func test_reach_requires_entering_the_marker() -> void:
	var s := _session()
	s.objectives.complete("get_wood")
	s.objectives.complete("make")
	s.update_player_position(Vector3(15, 0, 0))
	check(not s.completed, "5 m away is not inside")
	s.update_player_position(Vector3(18.5, 0, 0))
	check(s.completed, "inside the 3 m radius")
	eq(_count("area.entered"), 1, "entered once")
	s.update_player_position(Vector3(18.6, 0, 0))
	eq(_count("area.entered"), 1, "no repeated enter while inside")


# ---- rules ------------------------------------------------------------------------------------------------------

func _rule(id: String, event_name: String, action: Dictionary, frequency := "every_occurrence", condition: Dictionary = {"type": "always"}) -> Dictionary:
	return {"id": id, "event": event_name, "condition": condition, "action": action, "frequency": frequency}


func test_once_rules_fire_once() -> void:
	var s := _session([_rule("starter", "player.joined", {"type": "grant_item", "target_id": "wood", "quantity": 1}, "once_per_player")])
	eq(s.inventory.count("wood"), 1, "granted on join")
	s.emit("player.joined", {})
	s.emit("player.joined", {})
	eq(s.inventory.count("wood"), 1, "not granted again")


func test_self_triggering_rule_is_bounded() -> void:
	# The compiler rejects this rule; the runtime must still terminate if it ever sees one.
	var s := _session([_rule("loop", "item.collected", {"type": "grant_item", "target_id": "wood", "quantity": 1})])
	s.inventory.transact([], [{"item_id": "wood", "quantity": 1}])
	s.emit("item.collected", {"item_id": "wood", "quantity": 1, "source": "test"})
	check(s.depth_guard_hits >= 1, "recursion depth guard engaged")
	check(s.inventory.count("wood") <= 10, "stack limit still holds")
	check(s.inventory.count("wood") <= 1 + Session.MAX_EVENT_DEPTH, "grants bounded by event depth")


func test_rule_budget_per_tick() -> void:
	var s := _session([_rule("chatty", "inventory.changed", {"type": "notify", "message": "changed"})])
	for i in 150:
		s.emit("inventory.changed", {})
	eq(s.rules.executions_this_tick, 100, "at most 100 rule executions per tick")
	eq(s.rules.budget_exceeded, 50, "the rest were skipped and counted")
	eq(_count("notify"), 100, "100 notifications")
	s.tick(0.016)
	s.emit("inventory.changed", {})
	eq(_count("notify"), 101, "budget resets on the next tick")


func test_rule_conditions_and_actions() -> void:
	var s := _session([
		_rule("reward", "objective.completed", {"type": "grant_item", "target_id": "stone", "quantity": 1}, "once_per_session",
			{"type": "objective_is", "target_id": "get_wood"}),
		_rule("skip", "item.collected", {"type": "complete_objective", "target_id": "make"}, "once_per_session",
			{"type": "item_quantity_at_least", "target_id": "stone", "quantity": 1}),
		_rule("finish", "area.entered", {"type": "end_session"}, "once_per_session")])
	s.op_interact("cache", Vector3.ZERO)
	eq(s.inventory.count("stone"), 1, "objective_is condition granted the reward")
	eq(s.objectives.active()["id"], "go", "complete_objective action advanced the chain")
	check(not s.ended, "not ended yet")
	s.update_player_position(Vector3(20, 0, 0))
	check(s.ended and s.completed, "end_session action ended the session")
	eq(s.op_interact("tree", Vector3.ZERO)["code"], "session.over", "no operations after the end")


# ---- attributes, combat, npc -----------------------------------------------------------------------------------

func test_health_is_clamped_and_death_happens_once() -> void:
	var s := _session()
	s.attributes.change("player", 5000.0)
	eq(s.attributes.health("player"), 100.0, "healing clamps to max")
	s.attributes.change("player", NAN)
	eq(s.attributes.health("player"), 100.0, "NaN is ignored")
	s.damage_player(30.0, "test")
	eq(s.attributes.health("player"), 70.0, "damage applied")
	s.damage_player(-1000.0, "test")              # sign is normalised: this is still damage
	eq(s.attributes.health("player"), 0.0, "health clamps at zero")
	check(s.failed, "session failed on death")
	s.damage_player(10.0, "test")
	s.damage_player(10.0, "test")
	eq(_count("player.died"), 1, "death event emitted once")


func test_attribute_modifiers() -> void:
	var s := _session()
	s.attributes.set_modifiers("player", 50.0, 2.0)
	eq(s.attributes.max_health("player"), 300.0, "(base + additive) * multiplicative")
	s.attributes.set_modifiers("player", 0.0, 0.5)
	eq(s.attributes.max_health("player"), 50.0, "reduced maximum")
	eq(s.attributes.health("player"), 50.0, "health clamped to the new maximum")
	s.attributes.set_modifiers("player", INF, 1.0)
	eq(s.attributes.max_health("player"), 50.0, "non-finite modifiers ignored")
	s.attributes.set_modifiers("player", 1e9, 1e9)
	eq(s.attributes.max_health("player"), 10000.0, "hard upper clamp")


func test_combat_range_cooldown_and_defeat() -> void:
	var s := _session()
	eq(s.op_attack("drone", Vector3.ZERO)["code"], "combat.out_of_range", "too far")
	eq(s.op_attack("tree", Vector3.ZERO)["code"], "combat.invalid_target", "only NPCs can be attacked")
	var near := Vector3(39, 0, 0)
	check(s.op_attack("drone", near)["ok"], "hit lands")
	eq(s.op_attack("drone", near)["code"], "combat.cooldown", "cooldown enforced")
	s.clock += 1.0
	s.op_attack("drone", near)
	s.clock += 1.0
	var last: Dictionary = s.op_attack("drone", near)
	check(last["ok"] and last["died"], "third hit defeats a 30 HP drone at 10 damage")
	check(s.entity_destroyed("drone"), "drone destroyed")
	s.clock += 1.0
	eq(s.op_attack("drone", near)["code"], "combat.invalid_target", "dead targets cannot be hit again")
	eq(_count("entity.destroyed"), 1, "destroyed once")


func test_npc_chases_and_damages_the_player() -> void:
	var s := _session()
	s.update_player_position(Vector3(34, 0, 0))            # 6 m from the drone: inside aggro range
	var before: Vector3 = s.entities["drone"]["position"]
	_advance(s, 1.0)
	var after: Vector3 = s.entities["drone"]["position"]
	check(after.x < before.x, "drone moved towards the player")
	_advance(s, 6.0)
	check(s.attributes.health("player") < 100.0, "drone attacked once in reach")
	check(_count("player.damaged") >= 1, "damage event emitted")
	s.update_player_position(Vector3(-100, 0, 0))
	var parked: Vector3 = s.entities["drone"]["position"]
	_advance(s, 1.0)
	eq(s.entities["drone"]["position"], parked, "drone idles when the player is far away")


# ---- persistence ----------------------------------------------------------------------------------------------

func _progressed() -> RefCounted:
	var s := _session()
	s.op_interact("cache", Vector3.ZERO)
	_advance(s, 0.5)
	s.op_interact("rock", Vector3.ZERO)
	s.op_craft("make_kit")
	s.damage_player(25.0, "test")
	return s


func test_save_roundtrip_restores_progress() -> void:
	var s := _progressed()
	var snap: Dictionary = JSON.parse_string(JSON.stringify(s.snapshot({"position": [1, 2, 3]})))
	var fresh := _session()
	eq(fresh.restore(snap), "", "restore accepted")
	eq(fresh.inventory.count("kit"), 1, "inventory restored")
	eq(fresh.objectives.active()["id"], "go", "objective progress restored")
	eq(fresh.attributes.health("player"), 75.0, "health restored")
	eq(int(fresh.entities["cache"]["remaining"]), 0, "looted container stays looted")
	check(fresh.entity_destroyed("cache"), "world state restored")
	eq(fresh.op_interact("cache", Vector3.ZERO)["code"], "loot.empty", "loot cannot be collected twice across a reload")


func test_restore_rejects_foreign_and_malformed_saves() -> void:
	var snap: Dictionary = JSON.parse_string(JSON.stringify(_progressed().snapshot({})))
	var cases := {
		"other release": func(d: Dictionary) -> void: d["release_id"] = "r-other",
		"newer schema": func(d: Dictionary) -> void: d["schema_version"] = 99,
		"missing schema": func(d: Dictionary) -> void: d.erase("schema_version"),
		"unknown item": func(d: Dictionary) -> void: d["modules"]["inventory"]["counts"]["diamond"] = 5,
		"negative count": func(d: Dictionary) -> void: d["modules"]["inventory"]["counts"]["kit"] = -3,
		"over stack": func(d: Dictionary) -> void: d["modules"]["inventory"]["counts"]["kit"] = 9999,
		"fractional count": func(d: Dictionary) -> void: d["modules"]["inventory"]["counts"]["kit"] = 1.5,
		"entity over quantity": func(d: Dictionary) -> void: d["world"]["tree"]["remaining"] = 500,
		"unknown objective": func(d: Dictionary) -> void: d["modules"]["objectives"]["completed"] = ["cheat"],
		"world not a dictionary": func(d: Dictionary) -> void: d["world"] = [1, 2],
		"module not a dictionary": func(d: Dictionary) -> void: d["modules"]["inventory"] = "full",
	}
	for label: String in cases.keys():
		var bad: Dictionary = snap.duplicate(true)
		(cases[label] as Callable).call(bad)
		var fresh := _session()
		check(not String(fresh.restore(bad)).is_empty(), "save with %s must be rejected" % label)


func test_save_from_another_release_is_never_applied() -> void:
	var snap: Dictionary = JSON.parse_string(JSON.stringify(_progressed().snapshot({})))
	var other := _session([], "r-second-release")
	check(not String(other.restore(snap)).is_empty(), "rejected")
	eq(other.inventory.counts.size(), 0, "inventory untouched")
	eq(other.objectives.active()["id"], "get_wood", "objectives untouched")


func test_save_store_atomic_write_and_backup() -> void:
	if tmp_dir.is_empty():
		check(false, "--tmp-dir was not provided to the unit test run")
		return
	var store: RefCounted = SaveStore.new(tmp_dir.path_join("slot"))
	check(not store.exists(), "no save yet")
	check(store.write({"n": 1}), "first write: " + store.last_error)
	check(store.write({"n": 2}), "second write: " + store.last_error)
	eq(int(store.read_candidates()[0]["n"]), 2, "newest save first")
	eq(int(store.read_candidates()[1]["n"]), 1, "previous save kept as backup")
	check(not FileAccess.file_exists(tmp_dir.path_join("slot/save.json.tmp")), "no temporary file left behind")
	# Corrupt the primary file: the backup must still be offered.
	var f := FileAccess.open(tmp_dir.path_join("slot/save.json"), FileAccess.WRITE)
	f.store_string("{\"n\": 3, truncated")
	f.close()
	var candidates: Array[Dictionary] = store.read_candidates()
	eq(candidates.size(), 1, "corrupt primary is skipped")
	eq(int(candidates[0]["n"]), 1, "last good save is used")
	store.clear()
	check(not store.exists(), "clear removes saves")


# ---- runtime schema interpreter ----------------------------------------------------------------------------------

func test_schema_interpreter_accepts_and_rejects() -> void:
	var schema: RefCounted = Schema.new()
	check(schema.load_contract("release-manifest.schema.json"), "manifest contract loads")
	var manifest := {"schema_version": "0.1.0", "release_id": "r-abc", "project_id": "p", "revision": 1, "runtime_version": "0.1.0",
		"game_sha256": "0".repeat(64), "files": [{"path": "game.json", "sha256": "a".repeat(64), "bytes": 10}]}
	eq(schema.validate("release-manifest.schema.json", manifest), "", "valid manifest")
	for bad_path: String in ["../game.json", "/etc/passwd", "C:/x.json", "world\\x.json", "a/../b.json", "a b.json"]:
		var m: Dictionary = manifest.duplicate(true)
		m["files"][0]["path"] = bad_path
		check(not String(schema.validate("release-manifest.schema.json", m)).is_empty(), "path %s must be rejected" % bad_path)
	var extra: Dictionary = manifest.duplicate(true)
	extra["script"] = "res://evil.gd"
	check(not String(schema.validate("release-manifest.schema.json", extra)).is_empty(), "unknown fields rejected")
	var wrong_type: Dictionary = manifest.duplicate(true)
	wrong_type["revision"] = "1"
	check(not String(schema.validate("release-manifest.schema.json", wrong_type)).is_empty(), "wrong type rejected")
	var short_hash: Dictionary = manifest.duplicate(true)
	short_hash["game_sha256"] = "abc"
	check(not String(schema.validate("release-manifest.schema.json", short_hash)).is_empty(), "bad hash rejected")


func test_player_settings_roundtrip_and_clamping() -> void:
	var path := tmp_dir.path_join("settings_roundtrip.cfg")
	DirAccess.remove_absolute(path)   # the scratch folder can be reused between runs
	var a := PlayerSettings.new(path)
	eq(a.load_file(), "", "a missing file is not an error")
	eq(a.look_sensitivity, 1.0, "default sensitivity")
	a.set_look_sensitivity(9.0)
	eq(a.look_sensitivity, PlayerSettings.SENSITIVITY_MAX, "sensitivity is clamped high")
	a.set_look_sensitivity(1.6)
	a.invert_look = true
	a.set_fov(10.0)
	eq(a.fov, PlayerSettings.FOV_MIN, "fov is clamped low")
	a.set_fov(90.0)
	eq(a.save_file(), "", "settings save")
	check(not FileAccess.file_exists(path + ".tmp"), "no temporary file is left behind")
	var b := PlayerSettings.new(path)
	eq(b.load_file(), "", "settings load")
	check(absf(b.look_sensitivity - 1.6) < 0.001, "sensitivity survives a round trip")
	eq(b.invert_look, true, "invert survives a round trip")
	eq(b.fov, 90.0, "fov survives a round trip")
	b.reset()
	eq(b.fov, 75.0, "reset restores the default fov")


func test_player_settings_ignore_damaged_values() -> void:
	var path := tmp_dir.path_join("settings_damaged.cfg")
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.store_string("[controls]\nlook_sensitivity=\"fast\"\ninvert_look=1\n[video]\nfov=400\n")
	f.close()
	var s := PlayerSettings.new(path)
	eq(s.load_file(), "", "readable file with bad values loads")
	eq(s.look_sensitivity, 1.0, "a non-number sensitivity falls back to the default")
	eq(s.invert_look, false, "only true turns invert on")
	eq(s.fov, PlayerSettings.FOV_MAX, "an out-of-range fov is clamped")
	var g := FileAccess.open(path, FileAccess.WRITE)
	g.store_string("this is [not a config")
	g.close()
	var t := PlayerSettings.new(path)
	var reason: String = t.load_file()
	check(not reason.is_empty(), "an unreadable file reports why (got \"%s\", file: %s)" % [reason, FileAccess.get_file_as_string(path).c_escape()])
	eq(t.fov, 75.0, "an unreadable file leaves the defaults")



func test_platform_art_is_named_by_id_and_tagged_while_a_placeholder() -> void:
	var Art: GDScript = load("res://ui/art.gd")
	var ArtIndex: GDScript = load("res://ui/art_index.gd")
	check(ArtIndex.ITEMS.size() > 0, "the art index lists items")
	for id: String in ArtIndex.ITEMS.keys():
		var tex: Texture2D = ArtIndex.texture(id)
		check(tex != null, "art %s loads" % id)
		if tex != null:
			check(tex.get_width() > 0 and tex.get_height() > 0, "art %s has a size" % id)
	var unknown := "cover." + "no-such-art"
	eq(ArtIndex.texture(unknown), null, "an unknown id gives no texture")
	eq(Art.alt(unknown), "", "an unknown id has no alt text")
	var id := "cover.forest-camp-survival"
	check(Art.is_placeholder(id), "the starter covers are placeholders")
	var tagged: Control = Art.view(id, Vector2(320, 180))
	var tag_text := ""
	for child: Node in tagged.get_children():
		if child is PanelContainer:
			tag_text = (child.get_child(0) as Label).text
	eq(tag_text, "Concept art", "a placeholder picture carries the Concept art tag")
	tagged.free()
	var bare: Control = Art.view(id, Vector2(20, 20), false)
	eq(bare.get_child_count(), 1, "the tag can be left to the caller for very small pictures")
	bare.free()
