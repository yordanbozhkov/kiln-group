extends RefCounted
## Domain unit tests for the gameplay framework. They run inside the real runtime (`--mode=unit`) against
## the same GameSession code that play mode uses; no scene nodes are needed. Each test builds a fresh
## session from an in-memory spec. Results are written as JSON for the Python test runner.

const Session = preload("res://gameplay/session.gd")
const SaveStore = preload("res://save/save_store.gd")
const Schema = preload("res://core/schema.gd")
const PlayerSettings = preload("res://core/player_settings.gd")
const SimpleModules = preload("res://gameplay/simple_modules.gd")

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
	# The scratch folder may not exist yet; a test that writes to it must not fail (or silently stop) for that.
	if not tmp_dir.is_empty():
		DirAccess.make_dir_recursive_absolute(tmp_dir)
	var failed := 0
	for test_name: String in names:
		_current_failures = []
		_events = []
		await call(test_name)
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


# ---- runtime 0.1.2: rules v2 (timers, conditions about the entity, win and fail) -------------------------------

func _timer(id: String, seconds: int, action: Dictionary, frequency := "once_per_session") -> Dictionary:
	var r := _rule(id, "timer.completed", action, frequency)
	r["seconds"] = seconds
	return r


func test_a_once_timer_fires_once_when_its_seconds_have_passed() -> void:
	var s := _session([_timer("gift", 5, {"type": "grant_item", "target_id": "wood", "quantity": 1})])
	_advance(s, 4.8)
	eq(s.inventory.count("wood"), 0, "not before 5 s")
	_advance(s, 0.4)
	eq(s.inventory.count("wood"), 1, "given at 5 s")
	_advance(s, 12.0)
	eq(s.inventory.count("wood"), 1, "a once timer does not come back")


func test_a_repeating_timer_fires_every_period_and_each_timer_answers_only_itself() -> void:
	var s := _session([_timer("drip", 2, {"type": "grant_item", "target_id": "wood", "quantity": 1}, "every_occurrence"),
		_timer("late", 100, {"type": "grant_item", "target_id": "stone", "quantity": 1})])
	_advance(s, 6.05)
	eq(s.inventory.count("wood"), 3, "every 2 s: at 2, 4 and 6")
	eq(s.inventory.count("stone"), 0, "the 100 s timer is not set off by the 2 s one")


func test_a_fail_rule_ends_the_game_as_lost_with_its_words() -> void:
	var s := _session([_timer("storm", 3, {"type": "fail_session", "message": "The storm caught you."})])
	_advance(s, 3.2)
	check(s.failed and not s.completed, "lost")
	eq(s.fail_reason, "rule", "the reason is the rule")
	eq(s.fail_message, "The storm caught you.", "the player is told why")
	eq(_count("session.failed"), 1, "announced once")
	eq(s.op_interact("tree", Vector3.ZERO)["code"], "session.over", "no operations after a loss")


func test_a_win_rule_completes_the_game_and_the_win_survives_a_save() -> void:
	var s := _session([_rule("camp", "area.entered", {"type": "win_session"}, "once_per_session", {"type": "entity_is", "target_id": "goal"})])
	check(not s.completed, "the chain is not done")
	s.update_player_position(Vector3(20, 0, 0))
	check(s.completed and s.won_by_rule and not s.failed, "won by the rule")
	eq(_count("session.completed"), 1, "announced once")
	var snap: Dictionary = JSON.parse_string(JSON.stringify(s.snapshot({})))
	var fresh := _session([_rule("camp", "area.entered", {"type": "win_session"}, "once_per_session", {"type": "entity_is", "target_id": "goal"})])
	eq(fresh.restore(snap), "", "restore accepted")
	check(fresh.completed and fresh.won_by_rule, "still won after loading")


func test_entity_conditions_pick_out_one_entity_or_one_kind() -> void:
	var s := _session([
		_rule("by_id", "entity.destroyed", {"type": "grant_item", "target_id": "stone", "quantity": 1}, "every_occurrence", {"type": "entity_is", "target_id": "rock"}),
		_rule("by_kind", "entity.destroyed", {"type": "grant_item", "target_id": "kit", "quantity": 1}, "every_occurrence", {"type": "entity_kind_is", "target_id": "loot"})])
	s.emit("entity.destroyed", {"entity_id": "tree"})
	eq(s.inventory.count("stone") + s.inventory.count("kit"), 0, "a tree matches neither")
	s.emit("entity.destroyed", {"entity_id": "rock"})
	eq(s.inventory.count("stone"), 1, "entity_is matched the rock")
	s.emit("entity.destroyed", {"entity_id": "cache"})
	eq(s.inventory.count("kit"), 1, "entity_kind_is matched the loot cache")


func test_timers_resume_from_a_save_without_firing_twice() -> void:
	var rules := [_timer("gift", 5, {"type": "grant_item", "target_id": "wood", "quantity": 1}),
		_timer("drip", 4, {"type": "grant_item", "target_id": "stone", "quantity": 1}, "every_occurrence")]
	var s := _session(rules)
	_advance(s, 6.0)
	var snap: Dictionary = JSON.parse_string(JSON.stringify(s.snapshot({})))
	var fresh := _session(rules)
	eq(fresh.restore(snap), "", "restore accepted")
	var wood: int = fresh.inventory.count("wood")
	_advance(fresh, 1.0)
	eq(fresh.inventory.count("wood"), wood, "the once timer that already fired stays fired")
	_advance(fresh, 1.2)
	eq(fresh.inventory.count("stone"), 2, "the repeating timer comes back at 8 s, not again at 4 s")


# ---- runtime 0.1.2: patrols and the turret --------------------------------------------------------------------

func _hostile(stats: Dictionary) -> RefCounted:
	return _session_with(func(_spec: Dictionary) -> void: pass, {"builtin.any": {"parts": [], "npc": stats}})


func test_an_idle_hostile_with_a_patrol_walks_a_loop_round_its_post() -> void:
	var s := _hostile({"speed": 2.0, "aggro_range_m": 5.0, "patrol_radius_m": 4.0})
	var home: Vector3 = s.entities["drone"]["position"]
	var furthest := 0.0
	for i in 200:
		s.tick(0.1)
		furthest = maxf(furthest, (s.entities["drone"]["position"] as Vector3).distance_to(home))
	check(furthest > 3.0, "it walked out to its patrol (%.1f m)" % furthest)
	check(furthest < 4.6, "and stayed round its post (%.1f m)" % furthest)
	check(int(s.npc.brains["drone"]["leg"]) >= 2, "it went on to the next corners")


func test_a_hostile_without_a_patrol_stands_still_as_before() -> void:
	var s := _hostile({"speed": 2.0, "aggro_range_m": 5.0})
	var home: Vector3 = s.entities["drone"]["position"]
	_advance(s, 5.0)
	check((s.entities["drone"]["position"] as Vector3).is_equal_approx(home), "no patrol stat, no patrol")


func test_a_turret_fires_from_range_after_its_wind_up_and_cover_in_time_avoids_the_hit() -> void:
	var s := _hostile({"speed": 0.0, "aggro_range_m": 16.0, "attack_range_m": 14.0, "attack_damage": 8.0,
		"attack_cooldown_s": 1.6, "attack_windup_s": 0.9})
	var home: Vector3 = s.entities["drone"]["position"]
	s.update_player_position(Vector3(30, 0, 0))          # 10 m away: far beyond melee, inside its reach
	_advance(s, 1.2)
	eq(s.attributes.health("player"), 92.0, "hit once from 10 m")
	check((s.entities["drone"]["position"] as Vector3).is_equal_approx(home), "a turret does not move")
	_advance(s, 1.7)                                       # the next wind-up has started
	check(s.npc.windup_progress("drone") > 0.0, "winding up again")
	s.update_player_position(Vector3(0, 0, 0))           # out of reach before it ends
	_advance(s, 1.0)
	eq(s.attributes.health("player"), 92.0, "the hit missed")
	check(_count("npc.missed") >= 1, "announced as a miss")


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


func test_a_save_from_an_earlier_release_of_the_same_game_carries_over() -> void:
	var snap: Dictionary = JSON.parse_string(JSON.stringify(_progressed().snapshot({"position": [1, 2, 3]})))
	eq(String(snap.get("game_id", "")), "unit", "saves name their game")
	# The next release of the same game: the kit is gone, and so is the step that crafts it; the cache holds 1.
	var change := func(spec: Dictionary) -> void:
		spec["items"] = spec["items"].filter(func(i: Dictionary) -> bool: return i["id"] != "kit")
		spec["recipes"] = []
		spec["objectives"] = spec["objectives"].filter(func(o: Dictionary) -> bool: return o["id"] != "make")
		for e: Dictionary in spec["entities"]:
			if e["id"] == "tree":
				e["quantity"] = 1
	var next := _session_with(change, {}, "r-unit-2")
	eq(next.restore(snap), "", "carried over")
	check(next.carry_over, "known as a carry-over")
	eq(next.inventory.count("kit"), 0, "the item this release no longer has is left out")
	check(next.inventory.count("stone") >= 0 and next.objectives.completed.has("get_wood"), "the rest of the progress is kept")
	check(next.entity_destroyed("cache"), "the world state is kept")
	# A save from a different game, or from before saves named their game, is still refused.
	var other := snap.duplicate(true)
	other["game_id"] = "someone-else"
	check(not String(_session([], "r-unit-2").restore(other)).is_empty(), "another game's save is refused")
	var old := snap.duplicate(true)
	old.erase("game_id")
	check(not String(_session([], "r-unit-2").restore(old)).is_empty(), "an old save from another release is refused")


func test_restore_rejects_foreign_and_malformed_saves() -> void:
	var snap: Dictionary = JSON.parse_string(JSON.stringify(_progressed().snapshot({})))
	var cases := {
		# Another release of the same game carries over (3.7); another game's save, or an old one without a game id, does not.
		"other game": func(d: Dictionary) -> void: d["game_id"] = "other-game",
		"other release, no game id": func(d: Dictionary) -> void: d.erase("game_id"); d["release_id"] = "r-other",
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


func test_save_from_another_game_is_never_applied() -> void:
	var snap: Dictionary = JSON.parse_string(JSON.stringify(_progressed().snapshot({})))
	snap["game_id"] = "another-game"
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



func test_accessibility_settings_round_trip_and_are_clamped() -> void:
	var path := tmp_dir.path_join("settings_a11y.cfg")
	var a := PlayerSettings.new(path)
	a.reduce_flash = true
	a.set_ui_scale(9.0)
	eq(a.ui_scale, PlayerSettings.UI_SCALE_MAX, "interface size is clamped high")
	a.set_ui_scale(1.2)
	eq(a.save_file(), "", "settings save")
	var b := PlayerSettings.new(path)
	eq(b.load_file(), "", "and load")
	eq(b.reduce_flash, true, "reduce flashing survives a restart")
	check(absf(b.ui_scale - 1.2) < 0.001, "and so does the interface size (got %f)" % b.ui_scale)
	b.reset()
	check(not b.reduce_flash and b.ui_scale == 1.0, "reset restores both")
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.store_string("[accessibility]
reduce_flash=\"yes\"
ui_scale=0.1
")
	f.close()
	var c := PlayerSettings.new(path)
	eq(c.load_file(), "", "a file with only the accessibility section is read")
	eq(c.reduce_flash, false, "only true turns reduce flashing on")
	eq(c.ui_scale, PlayerSettings.UI_SCALE_MIN, "a tiny interface size is clamped")


func test_gamepad_names_in_the_hud_are_the_buttons_really_bound() -> void:
	InputActions.install()
	var pad := {"X": [InputActions.INTERACT, JOY_BUTTON_X], "Y": [InputActions.INVENTORY, JOY_BUTTON_Y],
		"Start": [InputActions.PAUSE, JOY_BUTTON_START], "A": [InputActions.JUMP, JOY_BUTTON_A],
		"B": [InputActions.CROUCH, JOY_BUTTON_B], "L3": [InputActions.SPRINT, JOY_BUTTON_LEFT_STICK]}
	for key: String in Hud.PAD_NAMES.keys():
		var name: String = Hud.PAD_NAMES[key]
		check(pad.has(name), "the HUD names a known button for %s (got %s)" % [key, name])
		if pad.has(name):
			var ev := InputEventJoypadButton.new()
			ev.button_index = pad[name][1]
			ev.pressed = true
			check(InputMap.event_is_action(ev, pad[name][0]), "gamepad %s is bound to %s, as the HUD says" % [name, pad[name][0]])


func _legend_text(hud: CanvasLayer) -> String:
	var out: Array[String] = []
	var stack: Array[Node] = [hud.legend]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n.is_queued_for_deletion():
			continue
		if n is Label:
			out.append((n as Label).text)
		stack.append_array(n.get_children())
	return " ".join(out)


func test_scene_gamepad_legend_crafting_back_out_and_message_log() -> void:
	var game := _scene(_timed_scene_package(), "")
	await _frames(3)
	var hud: CanvasLayer = game.hud
	check(_legend_text(hud).contains("Tab") and not _legend_text(hud).contains("Start"), "the legend starts with keyboard keys")
	game.interactive = true          # the test scene is built for scripted play; these checks feed it real input events
	var press := InputEventJoypadButton.new()
	press.button_index = JOY_BUTTON_A
	press.pressed = true
	game._input(press)
	check(hud.gamepad and _legend_text(hud).contains("Start") and not _legend_text(hud).contains("Tab"), "a gamepad button switches the legend to buttons: " + _legend_text(hud))
	hud.set_prompt("E|Gather Wood")
	eq((hud.prompt_key.get_child(0) as Label).text, "X", "the prompt shows the gamepad button")
	var key := InputEventKey.new()
	key.physical_keycode = KEY_W
	key.pressed = true
	game._input(key)
	check(not hud.gamepad and (hud.prompt_key.get_child(0) as Label).text == "E", "a key switches back, prompt included")
	game._input(press)
	# Crafting from a gamepad: opening the inventory focuses the first recipe that can be made.
	game.session.inventory.transact([], [{"item_id": "wood", "quantity": 4}, {"item_id": "stone", "quantity": 2}])
	game._set_inventory(true)
	await _frames(2)
	var focused := hud.get_viewport().gui_get_focus_owner()
	check(focused is Button and String(focused.get_meta("recipe_id", "")) == "make_kit", "the craft button has focus")
	(focused as Button).pressed.emit()
	await _frames(2)
	eq(game.session.inventory.count("kit"), 1, "pressing it crafts")
	focused = hud.get_viewport().gui_get_focus_owner()
	check(focused is Button and String(focused.get_meta("recipe_id", "")) == "make_kit", "after crafting, focus stays on the recipe")
	var b := InputEventJoypadButton.new()
	b.button_index = JOY_BUTTON_B
	b.pressed = true
	game._unhandled_input(b)
	check(not hud.inventory_panel.visible, "B closes the inventory")
	# Messages that vanished can be read again from the pause menu; B steps back, then resumes.
	hud.toast("First message")
	hud.toast("Second message")
	eq(hud.toast_log.slice(-2), ["First message", "Second message"], "toasts are kept in a log")
	for i in Hud.TOAST_LOG_KEPT + 5:
		hud.toast("filler %d" % i)
	eq(hud.toast_log.size(), Hud.TOAST_LOG_KEPT, "the log keeps the latest %d" % Hud.TOAST_LOG_KEPT)
	game._set_paused(true)
	hud.show_messages(true)
	await _frames(1)
	check(hud.messages_box.visible and not hud.pause_menu.visible, "Recent messages opens in place of the pause menu")
	game._unhandled_input(b)
	check(not hud.messages_box.visible and hud.pause_menu.visible and game._paused, "B goes back to the pause menu")
	game._unhandled_input(b)
	check(not game._paused, "and B again resumes")
	game.interactive = false
	_drop(game)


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


# ---- review fixes (2026-12-13): defeat and saving, hostile sight and movement, input, props, versions --------------

const PackageLoader = preload("res://core/package_loader.gd")
const InputActions = preload("res://core/input_actions.gd")
const WorldBuilder = preload("res://world/world_builder.gd")


func test_runtime_version_accepts_same_minor_and_older_patch() -> void:
	for ok_pair: Array in [["0.1.0", "0.1.0"], ["0.1.0", "0.1.3"], ["0.1.2", "0.1.3"], ["1.4.9", "1.4.10"]]:
		check(PackageLoader.runtime_version_supported(ok_pair[0], ok_pair[1]), "package %s must run on runtime %s" % ok_pair)
	for bad_pair: Array in [["0.1.4", "0.1.3"], ["0.2.0", "0.1.3"], ["0.0.9", "0.1.3"], ["1.1.0", "0.1.0"],
			["0.1", "0.1.0"], ["0.1.0.0", "0.1.0"], ["0.1.0-beta", "0.1.0"], ["0.1.x", "0.1.0"], ["", "0.1.0"],
			["0.1.-1", "0.1.0"], ["0.1.+0", "0.1.0"], ["00.1.0", "0.1.0"], ["0.1.0", "garbage"]]:
		check(not PackageLoader.runtime_version_supported(bad_pair[0], bad_pair[1]), "package %s must be refused by runtime %s" % bad_pair)
	check(PackageLoader.runtime_version_supported(PackageLoader.RUNTIME_VERSION), "this runtime runs its own version")


func test_world_look_values_match_the_builder_and_the_contract() -> void:
	var biomes: Array[String] = []
	biomes.assign(WorldBuilder.PALETTES.keys())
	var lights: Array[String] = []
	lights.assign(WorldBuilder.LIGHTING.keys())
	biomes.sort()
	lights.sort()
	var want_b: Array[String] = PackageLoader.SUPPORTED_BIOMES.duplicate()
	var want_l: Array[String] = PackageLoader.SUPPORTED_LIGHTING.duplicate()
	want_b.sort()
	want_l.sort()
	eq(biomes, want_b, "the loader accepts exactly the biomes the world builder can draw")
	eq(lights, want_l, "the loader accepts exactly the lighting the world builder can draw")
	var contract: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://contracts/world.schema.json"))
	var cb: Array[String] = []
	cb.assign(contract["properties"]["biome"]["enum"])
	var cl: Array[String] = []
	cl.assign(contract["properties"]["lighting"]["enum"])
	cb.sort()
	cl.sort()
	eq(cb, want_b, "biomes match world.schema.json")
	eq(cl, want_l, "lighting matches world.schema.json")


func test_defeated_session_cannot_save_and_a_defeated_save_is_refused() -> void:
	var s := _progressed()
	check(s.can_save(), "a living player can save")
	var good: Dictionary = JSON.parse_string(JSON.stringify(s.snapshot({})))
	s.damage_player(1000.0, "test")
	check(s.failed and not s.can_save(), "no save is allowed once the player is defeated")
	var dead: Dictionary = JSON.parse_string(JSON.stringify(s.snapshot({})))
	var fresh := _session()
	check(String(fresh.restore(dead)).contains("defeated"), "a save holding a defeated player is refused")
	var again := _session()
	eq(again.restore(good), "", "the last good save still loads")
	check(not again.failed and again.can_save(), "a restored good save is playable")


func test_save_store_replaces_a_refused_primary_without_losing_the_backup() -> void:
	if tmp_dir.is_empty():
		check(false, "--tmp-dir was not provided to the unit test run")
		return
	var store: RefCounted = SaveStore.new(tmp_dir.path_join("slot_refused"))
	store.clear()
	check(store.write({"n": 1}), "good save")
	check(store.write({"n": 2}), "save that the game will refuse")
	var c: Array[Dictionary] = store.read_candidates()
	eq(store.last_sources, ["primary", "backup"] as Array[String], "candidates say where they came from")
	eq(int(c[1]["n"]), 1, "good save is the backup")
	check(store.write({"n": 3}, false), "write that replaces the refused primary")
	c = store.read_candidates()
	eq([int(c[0]["n"]), int(c[1]["n"])], [3, 1], "the refused save is replaced; the good backup survives")
	check(store.write({"n": 4}), "normal write rotates again")
	c = store.read_candidates()
	eq([int(c[0]["n"]), int(c[1]["n"])], [4, 3], "normal rotation afterwards")
	store.clear()


func test_npc_needs_line_of_sight_to_notice_and_to_attack() -> void:
	var s := _session()
	s.line_of_sight_fn = func(_a: Vector3, _b: Vector3, _id: String) -> bool: return false
	s.update_player_position(Vector3(34, 0, 0))             # inside aggro range, but out of sight
	var before: Vector3 = s.entities["drone"]["position"]
	_advance(s, 1.0)
	eq(s.entities["drone"]["position"], before, "a hostile that cannot see the player does not notice them")
	s.entities["drone"]["position"] = Vector3(35, 0, 0)    # within reach (1 m), a wall in between
	_advance(s, 3.0)
	eq(s.attributes.health("player"), 100.0, "no damage through a wall")
	s.line_of_sight_fn = func(_a: Vector3, _b: Vector3, _id: String) -> bool: return true
	_advance(s, 1.5)
	check(s.attributes.health("player") < 100.0, "with a clear view the hostile attacks")


func test_npc_does_not_walk_through_solid_objects() -> void:
	var s := _session()
	var walls := []
	s.move_blocked_fn = func(_a: Vector3, _b: Vector3, _id: String) -> bool:
		walls.append(1)
		return true
	s.update_player_position(Vector3(34, 0, 0))
	var before: Vector3 = s.entities["drone"]["position"]
	_advance(s, 1.0)
	eq(s.entities["drone"]["position"], before, "fully blocked: the hostile stays put")
	check(walls.size() > 0, "every step is tested against obstacles")
	# Blocked straight ahead only: it steers round at an angle and still closes in.
	s.move_blocked_fn = func(a: Vector3, b: Vector3, _id: String) -> bool:
		return absf((b - a).normalized().z) < 0.1
	_advance(s, 1.0)
	var after: Vector3 = s.entities["drone"]["position"]
	check(after.x < before.x and absf(after.z - before.z) > 0.1, "steers round an obstacle (moved to %s)" % str(after))


func test_input_actions_keep_keyboard_defaults_and_add_gamepad() -> void:
	InputActions.install()
	var keys := {
		InputActions.MOVE_FORWARD: [KEY_W, KEY_UP], InputActions.MOVE_BACK: [KEY_S, KEY_DOWN],
		InputActions.MOVE_LEFT: [KEY_A, KEY_LEFT], InputActions.MOVE_RIGHT: [KEY_D, KEY_RIGHT],
		InputActions.SPRINT: [KEY_SHIFT], InputActions.JUMP: [KEY_SPACE], InputActions.CROUCH: [KEY_CTRL, KEY_C],
		InputActions.INTERACT: [KEY_E], InputActions.INVENTORY: [KEY_TAB], InputActions.PAUSE: [KEY_ESCAPE],
		InputActions.SAVE: [KEY_F5]}
	for action: StringName in keys.keys():
		check(InputMap.has_action(action), "action %s exists" % action)
		for k: Key in keys[action]:
			var ev := InputEventKey.new()
			ev.physical_keycode = k
			ev.pressed = true
			check(InputMap.event_is_action(ev, action), "%s is bound to %s (as the HUD hint says)" % [OS.get_keycode_string(k), action])
	var click := InputEventMouseButton.new()
	click.button_index = MOUSE_BUTTON_LEFT
	click.pressed = true
	check(InputMap.event_is_action(click, InputActions.ATTACK), "left click attacks")
	var stray := InputEventKey.new()
	stray.physical_keycode = KEY_Q
	stray.pressed = true
	check(not InputMap.event_is_action(stray, InputActions.INTERACT), "other keys do not interact")
	var buttons := {InputActions.JUMP: JOY_BUTTON_A, InputActions.INTERACT: JOY_BUTTON_X, InputActions.INVENTORY: JOY_BUTTON_Y,
		InputActions.PAUSE: JOY_BUTTON_START, InputActions.CROUCH: JOY_BUTTON_B, InputActions.ATTACK: JOY_BUTTON_RIGHT_SHOULDER}
	for action: StringName in buttons.keys():
		var jb := InputEventJoypadButton.new()
		jb.button_index = buttons[action]
		jb.pressed = true
		check(InputMap.event_is_action(jb, action), "gamepad button %d -> %s" % [buttons[action], action])
	for pair: Array in [[InputActions.MOVE_FORWARD, JOY_AXIS_LEFT_Y, -1.0], [InputActions.MOVE_RIGHT, JOY_AXIS_LEFT_X, 1.0],
			[InputActions.LOOK_LEFT, JOY_AXIS_RIGHT_X, -1.0], [InputActions.LOOK_DOWN, JOY_AXIS_RIGHT_Y, 1.0],
			[InputActions.ATTACK, JOY_AXIS_TRIGGER_RIGHT, 1.0]]:
		var jm := InputEventJoypadMotion.new()
		jm.axis = pair[1]
		jm.axis_value = pair[2]
		check(InputMap.event_is_action(jm, pair[0]), "stick or trigger -> %s" % pair[0])
	InputActions.install()
	eq(InputMap.action_get_events(InputActions.INTERACT).size(), 2, "installing twice does not duplicate bindings")


func test_props_are_chunked_with_ranges_and_shadows_by_size() -> void:
	var wb: RefCounted = WorldBuilder.new()
	wb._prefabs = {
		"t.bush": {"parts": [{"shape": "sphere", "size": [0.5], "offset": [0, 0.5, 0], "color": "#336633"}]},
		"t.tree": {"parts": [{"shape": "cylinder", "size": [0.3, 6.0], "offset": [0, 3.0, 0], "color": "#664422", "solid": true}]}}
	wb.root = Node3D.new()
	var rows: Array = []
	for i in 40:   # bushes and trees spread over 160 m along x
		rows.append([0, i * 400, 0, 0, 0, 1000])
		rows.append([1, i * 400, 0, 500, 0, 1000])
	wb._build_props({"assets": ["t.bush", "t.tree"], "instances": rows})
	var props: Node3D = wb.root.get_node("Props")
	var total := 0
	var small_chunks := 0
	var large_chunks := 0
	var far_chunks := 0
	for child: Node in props.get_children():
		if child is MultiMeshInstance3D and String(child.name).ends_with("_far"):
			var far := child as MultiMeshInstance3D
			var near := props.get_node(String(far.name).trim_suffix("_far")) as MultiMeshInstance3D
			far_chunks += 1
			eq(far.visibility_range_begin, WorldBuilder.FAR_LOD_BEGIN_M, "the far version starts where the near one ends")
			eq(near.visibility_range_end, WorldBuilder.FAR_LOD_BEGIN_M, "and the near one ends there")
			eq(far.cast_shadow, GeometryInstance3D.SHADOW_CASTING_SETTING_OFF, "distant trees cast no shadow on balanced quality")
			eq(far.multimesh.instance_count, near.multimesh.instance_count, "the far version has the same trees")
			eq(far.multimesh.get_instance_transform(0), near.multimesh.get_instance_transform(0), "in the same places")
			check(far.multimesh.mesh.get_faces().size() < near.multimesh.mesh.get_faces().size(), "with fewer triangles (%d vs %d)" % [far.multimesh.mesh.get_faces().size() / 3, near.multimesh.mesh.get_faces().size() / 3])
		elif child is MultiMeshInstance3D:
			var mmi := child as MultiMeshInstance3D
			total += mmi.multimesh.instance_count
			if String(mmi.name).begins_with("t_bush"):
				small_chunks += 1
				eq(mmi.cast_shadow, GeometryInstance3D.SHADOW_CASTING_SETTING_OFF, "small props cast no shadow")
				eq(mmi.visibility_range_end, WorldBuilder.SMALL_VISIBILITY_END_M, "small props have a visibility range")
			else:
				large_chunks += 1
				eq(mmi.cast_shadow, GeometryInstance3D.SHADOW_CASTING_SETTING_ON, "tall props keep their shadow")
				eq(mmi.visibility_range_begin, 0.0, "tall props are drawn from up close")
			check(mmi.multimesh.get_aabb().size.x <= 64.5, "a chunk's bounds cover one chunk, not the world")
	eq(total, 80, "every instance is drawn exactly once")
	eq(small_chunks, 5, "160 m of bushes in 32 m chunks")
	eq(large_chunks, 3, "160 m of trees in 64 m chunks")
	eq(int(wb.prop_stats["chunks"]), 8, "stats count the chunks")
	eq(far_chunks, 3, "every tree chunk has a far version")
	# Solid parts become shapes of one body per 32 m cell, with no node per shape.
	var bodies := 0
	var shapes := 0
	for child: Node in props.get_children():
		if child is StaticBody3D:
			bodies += 1
			eq(child.get_child_count(), 0, "a collider body holds its shapes without child nodes")
			for owner_id: int in (child as StaticBody3D).get_shape_owners():
				shapes += (child as StaticBody3D).shape_owner_get_shape_count(owner_id)
	eq(shapes, 40, "one shape per solid tree part")
	eq(bodies, 5, "160 m of trees in 32 m collider cells")
	eq(int(wb.prop_stats["collider_shapes"]), 40, "stats count the shapes")
	wb.root.free()


# ---- the play scene, headless: targeting, sight, pause and saving with real physics -------------------------------

class FakePackage extends RefCounted:
	var game: Dictionary
	var manifest: Dictionary
	var prefabs: Dictionary
	var entity_positions: Dictionary
	var world: Dictionary
	var heights := PackedFloat32Array()
	var instances: Dictionary = {"assets": [], "instances": []}


func _scene_package(positions: Dictionary) -> RefCounted:
	var pkg := FakePackage.new()
	pkg.game = _spec()
	pkg.manifest = {"release_id": "r-scene"}
	var box := {"parts": [{"shape": "box", "size": [0.8, 1.0, 0.8], "offset": [0, 0.5, 0], "color": "#888888", "solid": true}], "footprint_m": 0.8}
	pkg.prefabs = {"builtin.any": box,
		"test.wall": {"parts": [{"shape": "box", "size": [0.4, 3.0, 6.0], "offset": [0, 1.5, 0], "color": "#777777", "solid": true}], "footprint_m": [0.4, 6.0]}}
	pkg.entity_positions = positions
	pkg.world = {"size_m": 256, "samples": 129, "cell_m": 2, "water_level_cm": null, "lighting": "day", "biome": "forest",
		"spawn_cm": [0, 0, 0], "structures": [{"id": "wall", "asset_id": "test.wall", "position_cm": [-130, 0, 0], "rot_deg": 0}]}
	pkg.heights.resize(129 * 129)
	pkg.heights.fill(0.0)
	return pkg


func _scene(pkg: RefCounted, save_dir: String) -> Node3D:
	var tree := Engine.get_main_loop() as SceneTree
	var hud: CanvasLayer = load("res://ui/hud.gd").new()
	tree.root.add_child(hud)
	var game: Node3D = load("res://modes/game.gd").new()
	tree.root.add_child(game)
	var err: String = game.setup(pkg, hud, save_dir, false, "low")
	check(err.is_empty(), "scene setup: " + err)
	return game


func _drop(game: Node3D) -> void:
	var hud: CanvasLayer = game.hud
	game.free()
	hud.free()


func _frames(n: int) -> void:
	for i in n:
		await (Engine.get_main_loop() as SceneTree).physics_frame


func _read_save(dir: String) -> Dictionary:
	var d: Variant = JSON.parse_string(FileAccess.get_file_as_string(dir.path_join("save.json")))
	return d if typeof(d) == TYPE_DICTIONARY else {}


func _dead(snapshot: Dictionary) -> bool:
	return bool(snapshot.get("modules", {}).get("attributes", {}).get("pools", {}).get("player", {}).get("dead", false))


func test_scene_targeting_and_hostile_sight_respect_walls() -> void:
	# The wall stands at x = -1.3 (0.4 m thick, 3 m tall, 6 m wide). The cache is behind it, the tree in the open.
	var positions := POSITIONS.duplicate()
	positions["cache"] = Vector3(-3, 0, 0)
	var game := _scene(_scene_package(positions), "")
	await _frames(4)
	var p: CharacterBody3D = game.player
	p.global_position = Vector3(0, 0.05, 0)
	p.aim_at(Vector3(2, 0.6, 0))
	await _frames(1)
	eq(game.find_target(), "tree", "the tree in the open is picked")
	p.aim_at(Vector3(-3, 0.6, 0))
	eq(game.find_target(), "", "the cache behind the wall is not picked")
	eq(game.interact_with_target()["code"], "interaction.no_target", "so it cannot be looted through the wall")
	check(not game.session.has_line_of_sight(Vector3(-4, 0, 0), Vector3(0, 0, 0), "drone"), "the wall blocks a hostile's view")
	check(game.session.has_line_of_sight(Vector3(0, 0, 4), Vector3(0, 0, 0), "drone"), "open ground does not")
	check(game.session.move_blocked(Vector3(-2.0, 0, 0), Vector3(-1.8, 0, 0), "drone"), "walking into the wall is blocked")
	check(not game.session.move_blocked(Vector3(-2.0, 0, 4.5), Vector3(-1.8, 0, 4.5), "drone"), "walking past its end is not")
	check(not game.session.move_blocked(Vector3(30, 0, 0), Vector3(30.2, 0, 0.1), "drone"), "the ground itself never blocks")
	_drop(game)


func test_scene_inventory_pauses_the_game() -> void:
	var game := _scene(_scene_package(POSITIONS), "")
	await _frames(3)
	var t0: float = game.session.clock
	game._set_inventory(true)
	await _frames(10)
	eq(game.session.clock, t0, "the session does not advance while the inventory is open")
	game._set_inventory(false)
	await _frames(10)
	check(game.session.clock > t0, "it advances again once the inventory closes")
	_drop(game)


func test_scene_defeat_never_overwrites_the_last_good_save() -> void:
	if tmp_dir.is_empty():
		check(false, "--tmp-dir was not provided to the unit test run")
		return
	var dir := tmp_dir.path_join("scene_defeat")
	SaveStore.new(dir).clear()
	var game := _scene(_scene_package(POSITIONS), dir)
	await _frames(3)
	game.session.op_interact("cache", game.player.global_position.lerp(Vector3(-2, 0, 0), 0.6))
	check(game.save_game(false), "a living player saves")
	game.notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)
	check(not _dead(_read_save(dir)), "closing the window saved a living state")
	game.session.damage_player(1000.0, "test")
	await _frames(2)
	check(game.session.failed, "player defeated")
	check(not game.save_game(false), "save refused after defeat")
	game.hud.quit_requested.emit()                          # "Quit to Kiln" from the defeat panel
	game.hud.quit_requested.emit()                          # and a second time
	game.notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)  # and closing the window
	var candidates: Array[Dictionary] = SaveStore.new(dir).read_candidates()
	check(not candidates.is_empty() and not _dead(candidates[0]), "save.json still holds the last good state")
	check(candidates.size() < 2 or not _dead(candidates[1]), "the backup is not a defeated state either")
	_drop(game)
	var again := _scene(_scene_package(POSITIONS), dir)     # next launch, or "Retry from last save"
	eq(again.load_message, "Save loaded", "the last good save loads")
	check(not again.session.failed, "the game does not start on the defeat screen")
	eq(again.session.inventory.count("wood"), 2, "progress is kept")
	_drop(again)


func test_scene_recovers_from_a_dead_save_already_on_disk() -> void:
	if tmp_dir.is_empty():
		check(false, "--tmp-dir was not provided to the unit test run")
		return
	var dir := tmp_dir.path_join("scene_dead_on_disk")
	var store: RefCounted = SaveStore.new(dir)
	store.clear()
	var game := _scene(_scene_package(POSITIONS), dir)
	await _frames(2)
	game.session.op_interact("cache", Vector3(-2, 0, 0))
	var good: Dictionary = JSON.parse_string(JSON.stringify(game.session.snapshot(game.player.state())))
	game.session.damage_player(1000.0, "test")
	var dead: Dictionary = JSON.parse_string(JSON.stringify(game.session.snapshot(game.player.state())))
	_drop(game)
	# What older builds left behind: the defeated state in save.json, the last good one in the backup.
	store.write(good)
	store.write(dead)
	var back := _scene(_scene_package(POSITIONS), dir)
	eq(back.load_message, "Last good save loaded", "falls back to the backup")
	check(not back.session.failed, "not on the defeat screen")
	eq(back.session.inventory.count("wood"), 2, "progress from the backup")
	check(back.save_game(false), "saves again")
	var c: Array[Dictionary] = store.read_candidates()
	check(not _dead(c[0]) and c.size() == 2 and not _dead(c[1]), "the defeated file is replaced and the good backup kept")
	_drop(back)
	# Both files defeated: start fresh, and leave both files where they are until a new save replaces them.
	store.clear()
	store.write(dead)
	store.write(dead)
	var fresh := _scene(_scene_package(POSITIONS), dir)
	check(String(fresh.load_message).contains("defeated"), "explains why the save was not loaded")
	check(not fresh.session.failed, "a fresh game, not the defeat screen")
	eq(fresh.session.inventory.count("wood"), 0, "fresh start")
	eq(store.read_candidates().size(), 2, "no file was deleted just by starting")
	_drop(fresh)
	store.clear()


func test_studio_checks_package_refs_and_words_blocked_reasons() -> void:
	var NewGame: GDScript = load("res://studio/new_game.gd")
	check(NewGame.valid_package_ref("0123456789abcdef".repeat(4)), "64 lowercase hex digits are a package reference")
	for bad: Variant in ["", "../" + "a".repeat(61), "A".repeat(64), "a".repeat(63), "a".repeat(65), "0x" + "a".repeat(62),
			"a".repeat(32) + "/" + "a".repeat(31), "a".repeat(64) + "\n", null, 7]:
		check(not NewGame.valid_package_ref(bad), "refused package reference %s" % str(bad).c_escape())
	var coming := "Remove or change the choices marked Coming or Not in this engine to build this game."
	eq(NewGame._reason_text({"reason": coming}), coming, "the server's reason is shown")
	eq(NewGame._reason_text({"reason": ""}), NewGame.BLOCKED_REASON, "an empty reason falls back")
	eq(NewGame._reason_text({"reason": null}), NewGame.BLOCKED_REASON, "a null reason falls back")
	eq(NewGame._reason_text({}), NewGame.BLOCKED_REASON, "a missing reason falls back")
	eq(NewGame._reason_text(null), NewGame.BLOCKED_REASON, "a missing check falls back")


# ---- runtime 0.1.1: tool requirements, use steps, health pickups, time limit, wind-up, sound, credits -------------

const Credits = preload("res://core/credits.gd")
const Sound = preload("res://audio/sound.gd")
const Hud = preload("res://ui/hud.gd")
const FAIL_STATE_BANNED_WORDS: Array[String] = ["fire", "burn", "flame", "ignite", "kiln", "blaze", "scorch"]


## A session built from `_spec()` after `change` has edited it. `prefabs` supplies hostile stats where a test needs them.
func _session_with(change: Callable, prefabs: Dictionary = {}, release := "r-unit") -> RefCounted:
	var spec := _spec()
	change.call(spec)
	var s: RefCounted = Session.new()
	_sessions.append(s)
	var positions := POSITIONS.duplicate()
	for e: Dictionary in spec["entities"]:
		if not positions.has(e["id"]):
			positions[e["id"]] = Vector3(0, 0, 3)
	var err: String = s.assemble(spec, release, prefabs, positions)
	check(err.is_empty(), "assemble failed: " + err)
	s.event_emitted.connect(func(event_name: String, _payload: Dictionary) -> void: _events.append(event_name))
	s.start()
	s.begin()
	return s


func _entity_in(spec: Dictionary, id: String) -> Dictionary:
	for e: Dictionary in spec["entities"]:
		if e["id"] == id:
			return e
	return {}


func test_tool_requirement_refuses_with_the_item_named_then_allows() -> void:
	var s := _session_with(func(spec: Dictionary) -> void:
		_entity_in(spec, "tree")["requires_item"] = "stone"
		_entity_in(spec, "cache")["requires_item"] = "kit"
		spec["items"].append({"id": "access_card", "name": "Access card", "weight_kg": 0.1, "max_stack": 1, "tags": ["key"]})
		spec["items"][0]["tags"] = ["resource"])
	eq(s.missing_requirement("tree"), "stone", "the tree needs stone")
	var refused: Dictionary = s.op_interact("tree", Vector3.ZERO, "req-1")
	eq(refused.get("code", ""), "interaction.requires_item", "gathering without the tool is refused")
	eq(refused.get("item_id", ""), "stone", "the refusal names the item")
	eq(s.inventory.count("wood"), 0, "nothing was gathered")
	eq(int(s.entities["tree"]["remaining"]), 3, "the tree is untouched")
	eq(s.op_interact("cache", Vector3.ZERO).get("code", ""), "interaction.requires_item", "loot can need a tool too")
	eq(s.op_interact("tree", Vector3(50, 0, 0)).get("code", ""), "interaction.out_of_range", "range is still checked first")
	check(s.op_interact("rock", Vector3.ZERO)["ok"], "the rock needs nothing")
	eq(s.missing_requirement("tree"), "", "with stone carried nothing is missing")
	_advance(s, 0.5)
	check(s.op_interact("tree", Vector3.ZERO, "req-1")["ok"], "the same request succeeds once the tool is carried (a refusal is not remembered)")
	eq(s.inventory.count("wood"), 1, "wood gathered with the tool")
	eq(s.item_phrase("access_card"), "an access card", "an item that starts with a vowel takes 'an'")
	eq(s.item_phrase("kit"), "a kit", "a countable item takes 'a'")
	eq(s.item_phrase("wood"), "wood", "a resource takes no article")


func test_bonus_tool_gives_more_per_harvest_and_never_more_than_is_left() -> void:
	var s := _session_with(func(spec: Dictionary) -> void: _entity_in(spec, "tree")["bonus_item"] = "stone")
	eq(int(s.op_interact("tree", Vector3.ZERO).get("quantity", 0)), 1, "one per harvest without the bonus tool")
	_advance(s, 0.5)
	check(s.op_interact("rock", Vector3.ZERO)["ok"], "pick up the bonus tool")
	_advance(s, 0.5)
	eq(int(s.op_interact("tree", Vector3.ZERO).get("quantity", 0)), 2, "two per harvest with it")
	eq(int(s.entities["tree"]["remaining"]), 0, "the tree gave exactly what it held")
	check(s.entity_destroyed("tree"), "and is used up")


func test_use_step_needs_its_item_is_done_once_and_completes_its_objective() -> void:
	var change := func(spec: Dictionary) -> void:
		var goal := _entity_in(spec, "goal")
		goal["use"] = {"label": "Light the campfire", "effect": "light"}
		goal["requires_item"] = "kit"
		spec["objectives"] = [{"id": "light", "type": "use", "target_id": "goal", "quantity": 1, "label": "Light the campfire"}]
	var s := _session_with(change)
	var at: Vector3 = POSITIONS["goal"]
	eq(s.op_interact("goal", at).get("code", ""), "interaction.requires_item", "the use step needs its item")
	check(not s.entity_used("goal"), "nothing is used yet")
	s.inventory.transact([], [{"item_id": "kit", "quantity": 1}])
	eq(s.op_interact("goal", Vector3.ZERO).get("code", ""), "interaction.out_of_range", "and the player has to be there")
	var done: Dictionary = s.op_interact("goal", at)
	check(done["ok"] and done.get("effect", "") == "light", "the use step is done with the item carried")
	eq(_count("entity.used"), 1, "one use event")
	check(s.completed, "the use objective is complete, and with it the game")
	eq(s.op_interact("goal", at).get("code", ""), "use.already_done", "a use step is done once")
	eq(_count("entity.used"), 1, "no second event")
	# The used state is saved; a save written before use steps existed has no such key and loads as not used.
	var snap: Dictionary = JSON.parse_string(JSON.stringify(s.snapshot({})))
	check(bool(snap["world"]["goal"].get("used", false)), "the snapshot records the use")
	var again := _session_with(change)
	eq(again.restore(snap), "", "restore accepted")
	check(again.entity_used("goal") and again.completed, "used state and completion survive a reload")
	var old: Dictionary = snap.duplicate(true)
	old["world"]["goal"].erase("used")
	old["modules"]["objectives"]["completed"] = []
	var from_old := _session_with(change)
	eq(from_old.restore(old), "", "a save without the key loads")
	check(not from_old.entity_used("goal") and not from_old.completed, "and nothing counts as used")
	# A marker without a use step is not something to interact with.
	var plain := _session()
	eq(plain.op_interact("goal", at).get("code", ""), "interaction.not_interactable", "a plain marker cannot be used")


func test_health_pickup_restores_health_once_and_is_refused_at_full_health() -> void:
	var s := _session_with(func(spec: Dictionary) -> void: spec["entities"].append(_entity("medkit", "loot", {"heal": 40})))
	var at := Vector3(0, 0, 3)
	eq(s.op_interact("medkit", at).get("code", ""), "heal.full_health", "refused at full health, so it is not wasted")
	check(bool(s.entities["medkit"]["alive"]), "and it stays in the world")
	s.damage_player(50.0, "test")
	var res: Dictionary = s.op_interact("medkit", at, "heal-1")
	check(res["ok"], "used when hurt")
	eq(s.attributes.health("player"), 90.0, "40 health restored")
	eq(_count("player.healed"), 1, "one heal event")
	check(s.op_interact("medkit", at, "heal-1").get("replayed", false), "repeating the request does not heal twice")
	eq(s.attributes.health("player"), 90.0, "health unchanged by the repeat")
	eq(s.op_interact("medkit", at).get("code", ""), "loot.empty", "a used kit is gone")
	eq(s.inventory.counts.size(), 0, "a health pickup gives no item")


func _timed(spec: Dictionary) -> void:
	spec["session"] = {"max_players": 1, "mode": "offline", "friendly_fire": false,
		"time_limit": {"seconds": 60, "label": "Dark in", "message": "Night fell before the camp was ready."}}


func test_time_limit_counts_down_warns_once_and_fails_the_session() -> void:
	var s := _session_with(_timed)
	eq(s.time_left(), 60.0, "the clock starts at the limit")
	_advance(s, 40.0)
	check(not s.failed and _count("timer.warning") == 0, "no warning with 20 seconds left (the warning comes at 15)")
	_advance(s, 6.0)
	eq(_count("timer.warning"), 1, "one warning near the end")
	_advance(s, 5.0)
	eq(_count("timer.warning"), 1, "the warning is given once")
	check(s.can_save(), "saving is allowed while time remains")
	_advance(s, 12.0)
	check(s.failed and s.fail_reason == "time", "the session fails when time runs out")
	eq(_count("session.timed_out"), 1, "one time-out event")
	eq(s.time_left(), 0.0, "no time left")
	check(not s.can_save(), "nothing is saved after time ran out")
	eq(s.op_interact("cache", Vector3.ZERO).get("code", ""), "session.over", "nothing can be done after the end")
	_advance(s, 5.0)
	eq(_count("session.timed_out"), 1, "the failure is reported once")
	for word: String in FAIL_STATE_BANNED_WORDS:
		check(not s.time_limit_message.to_lower().contains(word), "the fail text avoids the word %s" % word)


func test_time_limit_does_not_fail_a_finished_game_and_old_games_have_none() -> void:
	var s := _session_with(func(spec: Dictionary) -> void:
		_timed(spec)
		spec["objectives"] = [{"id": "get_wood", "type": "collect", "target_id": "wood", "quantity": 2, "label": "Collect wood"}])
	check(s.op_interact("cache", Vector3.ZERO)["ok"] and s.completed, "the game is finished in time")
	_advance(s, 90.0)
	check(not s.failed, "running past the limit after finishing is not a failure")
	var plain := _session()
	eq(plain.time_left(), -1.0, "a game without the field has no clock")
	_advance(plain, 120.0)
	check(not plain.failed and _count("timer.warning") == 0, "and never times out")


func test_time_limit_survives_a_reload_and_a_timed_out_save_is_refused() -> void:
	var s := _session_with(_timed)
	_advance(s, 30.0)
	var snap: Dictionary = JSON.parse_string(JSON.stringify(s.snapshot({})))
	var again := _session_with(_timed)
	eq(again.restore(snap), "", "restore accepted")
	check(absf(again.time_left() - 30.0) < 0.2, "the time left carries over (got %.2f)" % again.time_left())
	var late: Dictionary = snap.duplicate(true)
	late["clock"] = 75.0
	var refused := _session_with(_timed)
	check(not String(refused.restore(late)).is_empty(), "a save from after the time ran out is refused")
	# The same old save in a game without a limit is fine: the clock is only a clock there.
	var untimed := _session()
	eq(untimed.restore(late), "", "without a limit any clock value loads")


func test_saves_and_specs_from_before_0_1_1_load_unchanged() -> void:
	# A spec with none of the new fields and no "session" time limit behaves as before.
	var s := _progressed()
	var snap: Dictionary = JSON.parse_string(JSON.stringify(s.snapshot({"position": [1, 2, 3]})))
	for id: String in snap["world"].keys():
		check(not snap["world"][id].has("used"), "no new key is written for %s when nothing was used" % id)
	check(not snap.has("fail_reason"), "the save layout has no new top-level key")
	# The same save loads in a game whose spec now uses the new fields on other entities.
	var newer := _session_with(func(spec: Dictionary) -> void:
		_entity_in(spec, "tree")["requires_item"] = "stone"
		_entity_in(spec, "goal")["use"] = {"label": "Open the gate", "effect": "none"})
	eq(newer.restore(snap), "", "an older save loads into the newer game")
	eq(newer.inventory.count("kit"), 1, "with its inventory")
	check(not newer.entity_used("goal"), "and nothing marked as used")
	var stats: Dictionary = newer.run_stats()
	eq(int(stats["items_found"]), 3, "items found are counted from the saved world state (2 wood from the cache, 1 stone)")
	eq(int(stats["optional_total"]), 0, "a game without optional caches reports none")


func test_run_stats_count_optional_caches() -> void:
	var s := _session_with(func(spec: Dictionary) -> void:
		_entity_in(spec, "cache")["optional"] = true
		spec["entities"].append(_entity("stash", "loot", {"item_id": "stone", "quantity": 1, "optional": true})))
	eq(int(s.run_stats()["optional_total"]), 2, "two optional caches")
	eq(int(s.run_stats()["optional_found"]), 0, "none found yet")
	check(s.op_interact("cache", Vector3.ZERO)["ok"], "take one")
	var stats: Dictionary = s.run_stats()
	eq(int(stats["optional_found"]), 1, "one found")
	eq(int(stats["items_found"]), 2, "two items taken from the world")


func test_npc_winds_up_and_stepping_back_avoids_the_hit() -> void:
	var prefabs := {"builtin.any": {"npc": {"max_health": 30, "speed": 2.5, "aggro_range_m": 10, "attack_range_m": 1.8,
		"attack_damage": 10, "attack_cooldown_s": 1.0, "attack_windup_s": 0.5}}}
	var s := _session_with(func(_spec_unused: Dictionary) -> void: pass, prefabs)
	var drone: Vector3 = POSITIONS["drone"]
	s.update_player_position(drone + Vector3(1.2, 0, 0))
	s.tick(0.1)
	eq(_count("npc.windup"), 1, "the hit is announced")
	eq(_count("player.damaged"), 0, "and does not land at once")
	check(s.npc.windup_progress("drone") > 0.0, "the wind-up can be shown")
	var held: Vector3 = s.entities["drone"]["position"]
	s.update_player_position(drone + Vector3(6.0, 0, 0))      # step back out of reach
	_advance(s, 0.6)
	eq(_count("player.damaged"), 0, "stepping back avoids the hit")
	eq(_count("npc.missed"), 1, "the miss is reported")
	eq(s.attributes.health("player"), 100.0, "no health lost")
	eq(s.npc.windup_progress("drone"), 0.0, "the wind-up is over")
	check(held.distance_to(s.entities["drone"]["position"]) < 2.0, "the hostile stood still while winding up")
	# Standing still takes the hit after the wind-up.
	s.update_player_position(s.entities["drone"]["position"] + Vector3(1.0, 0, 0))
	_advance(s, 3.0)
	check(_count("player.damaged") >= 1 and s.attributes.health("player") < 100.0, "staying in reach is hit after the wind-up")
	# Without the stat (packages built before it existed) the hit is immediate, as before.
	_events.clear()
	var old := _session()
	old.update_player_position(drone + Vector3(1.2, 0, 0))
	old.tick(0.1)
	eq(_count("npc.windup"), 0, "no wind-up without the stat")
	eq(_count("player.damaged"), 1, "the hit lands at once")


func _loader_for(game: Dictionary) -> RefCounted:
	var loader: RefCounted = PackageLoader.new()
	loader.game = game
	loader.prefabs = {"builtin.any": {"parts": [{"shape": "box", "size": [1, 1, 1], "offset": [0, 0.5, 0], "color": "#888888"}]}}
	return loader


func _loadable(version: String = PackageLoader.RUNTIME_VERSION) -> Dictionary:
	var game := _spec()
	game["runtime_version"] = version
	game["session"] = {"max_players": 1, "mode": "offline", "friendly_fire": false}
	return game


func test_loader_accepts_the_new_fields_and_refuses_bad_values() -> void:
	eq(_loader_for(_loadable("0.1.0"))._check_game_semantics(), "", "a 0.1.0 game without new fields still loads")
	var good := _loadable()
	_entity_in(good, "tree")["requires_item"] = "stone"
	_entity_in(good, "tree")["bonus_item"] = "stone"
	_entity_in(good, "cache")["optional"] = true
	_entity_in(good, "goal")["use"] = {"label": "Light the campfire", "effect": "light"}
	_entity_in(good, "goal")["requires_item"] = "kit"
	good["entities"].append(_entity("medkit", "loot", {"heal": 40}))
	good["objectives"].append({"id": "light", "type": "use", "target_id": "goal", "quantity": 1, "label": "Light the campfire"})
	good["session"]["time_limit"] = {"seconds": 600, "label": "Dark in", "message": "Night fell."}
	eq(_loader_for(good)._check_game_semantics(), "", "a game that uses every new field loads")
	var cases := {
		"a requirement on an unknown item": func(g: Dictionary) -> void: _entity_in(g, "tree")["requires_item"] = "diamond",
		"a requirement on the item the entity gives": func(g: Dictionary) -> void: _entity_in(g, "tree")["requires_item"] = "wood",
		"a requirement on a prop": func(g: Dictionary) -> void: _entity_in(g, "barrel")["requires_item"] = "stone",
		"a requirement on a marker without a use step": func(g: Dictionary) -> void:
			_entity_in(g, "goal").erase("use")
			g["objectives"].pop_back(),
		"a requirement nothing can satisfy": func(g: Dictionary) -> void:
			_entity_in(g, "tree")["requires_item"] = "kit"       # the kit needs wood, wood needs the kit
			_entity_in(g, "cache")["requires_item"] = "kit",
		"a bonus tool on loot": func(g: Dictionary) -> void: _entity_in(g, "cache")["bonus_item"] = "stone",
		"an unknown bonus tool": func(g: Dictionary) -> void: _entity_in(g, "tree")["bonus_item"] = "diamond",
		"optional on a marker": func(g: Dictionary) -> void: _entity_in(g, "goal")["optional"] = true,
		"heal together with an item": func(g: Dictionary) -> void: _entity_in(g, "medkit")["item_id"] = "wood",
		"heal on a resource": func(g: Dictionary) -> void: _entity_in(g, "rock")["heal"] = 10,
		"a use step on loot": func(g: Dictionary) -> void: _entity_in(g, "cache")["use"] = {"label": "Open", "effect": "none"},
		"a use objective on a marker without a use step": func(g: Dictionary) -> void: _entity_in(g, "goal").erase("use"),
		"a use objective with quantity 2": func(g: Dictionary) -> void: g["objectives"][-1]["quantity"] = 2,
		"an objective type the runtime does not know": func(g: Dictionary) -> void: g["objectives"][-1]["type"] = "dance",
		"new fields under an older runtime version": func(g: Dictionary) -> void: g["runtime_version"] = "0.1.0",
	}
	for label: String in cases.keys():
		var bad: Dictionary = good.duplicate(true)
		(cases[label] as Callable).call(bad)
		check(not String(_loader_for(bad)._check_game_semantics()).is_empty(), "%s must be refused" % label)
	# A health pickup needs the attributes module.
	var no_health := _loadable()
	no_health["modules"] = no_health["modules"].filter(func(m: Dictionary) -> bool: return m["id"] not in ["attributes", "combat", "npc"])
	no_health["entities"] = no_health["entities"].filter(func(e: Dictionary) -> bool: return e["kind"] != "npc")
	eq(_loader_for(no_health)._check_game_semantics(), "", "the trimmed game loads")
	no_health["entities"].append(_entity("medkit", "loot", {"heal": 40}))
	check(not String(_loader_for(no_health)._check_game_semantics()).is_empty(), "a health pickup without attributes must be refused")
	# Hostile stats in a prefab: plain numbers inside limits, known names only.
	var stats_ok: RefCounted = _loader_for(_loadable())
	stats_ok.prefabs["builtin.any"]["npc"] = {"max_health": 48, "attack_windup_s": 0.6}
	eq(stats_ok._check_prefabs(), "", "known stats inside their limits load")
	for bad_stats: Dictionary in [{"attack_windup_s": 60}, {"attack_windup_s": "long"}, {"run_script": 1}, {"max_health": -5}]:
		var stats_bad: RefCounted = _loader_for(_loadable())
		stats_bad.prefabs["builtin.any"]["npc"] = bad_stats
		check(not String(stats_bad._check_prefabs()).is_empty(), "npc stats %s must be refused" % str(bad_stats))


func test_schema_refuses_malformed_new_fields() -> void:
	# The shapes come from game.schema.json; the schema interpreter is the one the loader uses.
	var schema := Schema.new()
	var doc: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://contracts/game.schema.json"))
	check(typeof(doc) == TYPE_DICTIONARY, "the game schema is readable")
	var session_schema: Dictionary = doc["properties"]["session"]
	var entity_schema: Dictionary = doc["properties"]["entities"]["items"]
	var base_session := {"max_players": 1, "mode": "offline", "friendly_fire": false}
	eq(schema._check(session_schema, base_session, "session", 0), "", "a session without a time limit is valid")
	var timed := base_session.duplicate()
	timed["time_limit"] = {"seconds": 600, "label": "Dark in", "message": "Night fell."}
	eq(schema._check(session_schema, timed, "session", 0), "", "a time limit is valid")
	for bad_limit: Variant in [{"seconds": 5, "label": "x", "message": "y"}, {"seconds": 99999, "label": "x", "message": "y"},
			{"seconds": 600.5, "label": "x", "message": "y"}, {"seconds": 600, "label": "", "message": "y"}, {"seconds": 600, "label": "x"},
			{"seconds": 600, "label": "x", "message": "y", "script": "res://evil.gd"}, "soon", 600]:
		var bad := base_session.duplicate()
		bad["time_limit"] = bad_limit
		check(not String(schema._check(session_schema, bad, "session", 0)).is_empty(), "time limit %s must be refused" % str(bad_limit))
	var base_entity := _entity("gate", "marker")
	eq(schema._check(entity_schema, base_entity, "entity", 0), "", "a plain entity is valid")
	var fields := {
		"use": [{"label": "Open", "effect": "explode"}, {"label": "Open"}, {"label": "", "effect": "none"}, "open", {"label": "Open", "effect": "none", "run": "x"}],
		"requires_item": ["Not An Id", 7, ""],
		"bonus_item": ["Not An Id", 7],
		"optional": ["yes", 1],
		"heal": [0, -5, 2.5, "lots", 100000],
	}
	for field: String in fields.keys():
		for value: Variant in fields[field]:
			var bad_entity := base_entity.duplicate()
			bad_entity[field] = value
			check(not String(schema._check(entity_schema, bad_entity, "entity", 0)).is_empty(), "%s = %s must be refused" % [field, str(value)])
	var unknown := base_entity.duplicate()
	unknown["script"] = "res://evil.gd"
	check(not String(schema._check(entity_schema, unknown, "entity", 0)).is_empty(), "an unknown entity field must be refused")


func test_settings_from_before_sound_load_and_volumes_persist() -> void:
	var path := tmp_dir.path_join("settings_old.cfg")
	var f := FileAccess.open(path, FileAccess.WRITE)
	check(f != null, "the scratch folder is writable")
	if f == null:
		return
	f.store_string("[controls]\n\nlook_sensitivity=1.5\ninvert_look=true\n\n[video]\n\nfov=80.0\n")
	f.close()
	var old := PlayerSettings.new(path)
	eq(old.load_file(), "", "a settings file written before the volumes existed loads")
	check(absf(old.look_sensitivity - 1.5) < 0.001 and old.invert_look and old.fov == 80.0, "with its values")
	eq(old.volume("master"), float(PlayerSettings.VOLUME_DEFAULTS["master"]), "and the default volumes")
	old.set_volume("music", 0.25)
	old.set_volume("sfx", 7.0)
	old.set_volume("nonsense", 0.1)
	eq(old.volume("sfx"), 1.0, "a volume is clamped to 1")
	eq(old.save_file(), "", "settings save")
	var again := PlayerSettings.new(path)
	eq(again.load_file(), "", "settings load")
	check(absf(again.volume("music") - 0.25) < 0.001, "a volume survives a round trip")
	check(absf(again.look_sensitivity - 1.5) < 0.001, "the older values are kept beside it")
	again.reset()
	eq(again.volume("music"), float(PlayerSettings.VOLUME_DEFAULTS["music"]), "reset restores the default volume")
	var g := FileAccess.open(path, FileAccess.WRITE)
	g.store_string("[audio]\n\nmaster=\"loud\"\nmusic=-3\nui=0.4\n")
	g.close()
	var odd := PlayerSettings.new(path)
	eq(odd.load_file(), "", "a file with only the audio section loads")
	eq(odd.volume("master"), float(PlayerSettings.VOLUME_DEFAULTS["master"]), "a non-number volume falls back to the default")
	eq(odd.volume("music"), 0.0, "a negative volume is clamped to silent")
	check(absf(odd.volume("ui") - 0.4) < 0.001, "a good value is read")


func test_sounds_are_generated_small_and_the_same_every_time() -> void:
	var names: Array[String] = Sound.SOUNDS.duplicate()
	for biome: String in Sound.AMBIENCE.keys():
		names.append(String(Sound.AMBIENCE[biome]))
	for biome: String in PackageLoader.SUPPORTED_BIOMES:
		check(Sound.AMBIENCE.has(biome), "biome %s has an ambience" % biome)
	var total := 0
	for sound_name: String in names:
		var data: PackedByteArray = Sound.pcm(sound_name)
		total += data.size()
		check(data.size() > 200 and data.size() % 2 == 0, "%s has samples" % sound_name)
		var loudest := 0
		for i in range(0, data.size(), 2):
			loudest = maxi(loudest, absi(data.decode_s16(i)))
		check(loudest > 1000, "%s is not silent (peak %d)" % [sound_name, loudest])
		check(loudest < 32767, "%s does not clip (peak %d)" % [sound_name, loudest])
	check(total < 1024 * 1024, "all sounds together stay under 1 MiB of samples (%d bytes)" % total)
	eq(Sound.pcm("pickup"), Sound.pcm("pickup"), "the same sound is the same bytes every time")
	eq(Sound.pcm("ambience_forest"), Sound.pcm("ambience_forest"), "ambience too")
	eq(Sound.pcm("no_such_sound").size(), 0, "an unknown name gives nothing")
	check(Sound.make_stream("no_such_sound") == null, "and no stream")
	var loop: AudioStreamWAV = Sound.make_stream("ambience_island")
	check(loop != null and loop.loop_mode == AudioStreamWAV.LOOP_FORWARD, "ambience loops")
	var one_shot: AudioStreamWAV = Sound.make_stream("hit")
	check(one_shot != null and one_shot.loop_mode == AudioStreamWAV.LOOP_DISABLED, "effects do not loop")
	# Buses exist (from the layout file or added in code) and take a volume. This needs no audio device.
	Sound.ensure_buses()
	for bus: StringName in [&"Master", &"Music", &"SFX", &"UI"]:
		check(AudioServer.get_bus_index(bus) >= 0, "bus %s exists" % bus)
	Sound.apply_volumes(0.5, 0.0, 1.0, 2.0)
	check(AudioServer.is_bus_mute(AudioServer.get_bus_index(&"Music")), "volume 0 mutes the bus")
	check(absf(AudioServer.get_bus_volume_db(AudioServer.get_bus_index(&"UI"))) < 0.01, "a volume above 1 is clamped to full")
	check(absf(AudioServer.get_bus_volume_db(AudioServer.get_bus_index(&"Master")) - linear_to_db(0.5)) < 0.01, "half volume is about -6 dB")
	Sound.apply_volumes(1.0, 1.0, 1.0, 1.0)
	check(Sound.CREDIT.contains("generated"), "the credit line says the sounds are generated")


func test_licence_text_is_the_engines_own_and_the_mode_is_known() -> void:
	var text: String = Credits.licence_text()
	check(text.begins_with("Godot Engine " + String(Engine.get_version_info()["string"])), "the first line names the engine and its version")
	var first_licence_line := Engine.get_license_text().strip_edges().split("\n")[0].strip_edges()
	check(not first_licence_line.is_empty() and text.contains(first_licence_line), "the engine licence heading is there")
	check(text.contains(Credits.HEADING_COMPONENTS), "the third-party section is there")
	var components: Array = Engine.get_copyright_info()
	check(components.size() > 1, "the engine lists third-party components")
	if components.size() > 1:
		check(text.contains(String(components[1]["name"])), "a third-party component is named")
	for id: Variant in Engine.get_license_info().keys():
		check(text.contains("\n" + String(id) + "\n"), "licence %s has its text" % String(id))
		break
	check(not text.contains("\r"), "LF line ends only")
	check(Hud.credits_content().begins_with(Sound.CREDIT), "the Credits screen starts with the line about the sounds")
	check(Hud.credits_content().ends_with(text), "and shows the same licence text")
	var main_script := load("res://main.gd") as GDScript
	var modes: Array = main_script.get_script_constant_map().get("MODES", [])
	check(modes.has("licences"), "main.gd lists the licences mode")
	for known: String in ["play", "playtest", "test", "validate", "capture", "unit", "inputtest", "edit", "newgame"]:
		check(modes.has(known), "main.gd lists the %s mode" % known)
	# Where the file may be written.
	check(not Credits.out_path_problem("").is_empty(), "an empty path is refused")
	check(not Credits.out_path_problem("licences.txt").is_empty(), "a relative path is refused")
	check(not Credits.out_path_problem("res://licences.txt").is_empty(), "a project path is refused")
	if tmp_dir.is_empty():
		return
	check(not Credits.out_path_problem(tmp_dir).is_empty(), "a folder is refused")
	check(not Credits.out_path_problem(tmp_dir.path_join("no-such-folder/licences.txt")).is_empty(), "a missing parent folder is refused")
	var out := tmp_dir.path_join("licences.txt")
	eq(Credits.write_licence_file(out), "", "the file is written")
	eq(FileAccess.get_file_as_string(out), text, "with exactly the licence text")
	check(DirAccess.dir_exists_absolute(tmp_dir), "the folder is still a folder")


func _timed_scene_package() -> RefCounted:
	var pkg := _scene_package(POSITIONS)
	_timed(pkg.game)
	_entity_in(pkg.game, "tree")["requires_item"] = "stone"
	_entity_in(pkg.game, "cache")["optional"] = true
	_entity_in(pkg.game, "goal")["use"] = {"label": "Light the campfire", "effect": "light"}
	pkg.game["items"][1]["name"] = "Stone axe"
	return pkg


func test_scene_prompt_names_the_requirement_and_the_hud_shows_the_clock() -> void:
	var game := _scene(_timed_scene_package(), "")
	await _frames(4)
	var hud: CanvasLayer = game.hud
	check(hud.timer_label != null and hud.timer_text().begins_with("Dark in"), "the HUD shows the countdown with the game's label")
	check(hud.timer_text().contains("1:00") or hud.timer_text().contains("0:59"), "as minutes and seconds (got %s)" % hud.timer_text())
	check(String(game._prompt_for("tree")).contains("needs a stone axe"), "the prompt names the missing tool (got %s)" % game._prompt_for("tree"))
	eq(game.refusal_text({"ok": false, "code": "interaction.requires_item", "item_id": "stone"}), "You need a stone axe", "the hint names the tool")
	game.session.inventory.transact([], [{"item_id": "stone", "quantity": 1}])
	check(not String(game._prompt_for("tree")).contains("needs"), "with the tool carried the prompt is the plain one")
	eq(String(game._prompt_for("goal")), "E|Light the campfire", "a use step shows its label")
	# The use step is picked by the same aim as anything else, and done with the interact action.
	var p: CharacterBody3D = game.player
	p.global_position = POSITIONS["goal"] + Vector3(-1.5, 0.05, 0)
	p.aim_at(POSITIONS["goal"] + Vector3(0, 0.6, 0))
	await _frames(1)
	eq(game.find_target(), "goal", "a marker with a use step can be aimed at")
	check(game.interact_with_target()["ok"], "and used")
	await _frames(2)
	eq(game.find_target(), "", "once used it is no longer a target")
	check(game.world.entity_nodes["goal"].get_node_or_null("UseLight") != null, "the light effect is shown at the marker")
	# End panel words: what the session recorded, and nothing invented.
	var done: Dictionary = hud.end_texts("completed")
	check(String(done["stats"]).contains("Time taken") and String(done["stats"]).contains("Items found"), "the end panel shows time taken and items found")
	check(String(done["stats"]).contains("Optional caches found  0 of 1"), "and optional caches out of how many (got %s)" % String(done["stats"]))
	check(String(done["body"]).contains("build again"), "it says a different layout needs a rebuild in Kiln")
	eq(String(done["restart"]), "Play again", "with a clear Play again")
	check(not String(done["stats"]).to_lower().contains("score"), "there is no score")
	game.session.failed = true
	game.session.fail_reason = "time"
	var lost: Dictionary = hud.end_texts("failed")
	eq(String(lost["title"]), "Out of time", "the fail panel says what happened")
	check(String(lost["body"]).contains("Night fell"), "with the game's own message")
	for word: String in FAIL_STATE_BANNED_WORDS:
		check(not (String(lost["title"]) + " " + String(lost["body"])).to_lower().contains(word), "the fail panel avoids the word %s" % word)
	check(hud.credits_button != null and hud.credits_box != null, "the pause menu has a Credits entry")
	hud._show_credits(true)
	check(hud.credits_text.text.contains("Godot Engine") and hud.credits_text.text.contains(Sound.CREDIT), "Credits shows the engine licence and the line about the sounds")
	hud._show_credits(false)
	_drop(game)


func test_scene_health_bar_is_hidden_when_nothing_can_harm_the_player() -> void:
	var with_hostile := _scene(_scene_package(POSITIONS), "")
	await _frames(2)
	check(with_hostile.hud.health_bar != null, "a game with a hostile shows health")
	_drop(with_hostile)
	var pkg := _scene_package(POSITIONS)
	pkg.game["entities"] = pkg.game["entities"].filter(func(e: Dictionary) -> bool: return e["kind"] != "npc")
	var peaceful := _scene(pkg, "")
	await _frames(2)
	check(peaceful.session.attributes != null, "the attributes module is still on")
	check(peaceful.hud.health_bar == null, "but a bar nothing can lower is not shown")
	check(peaceful.hud.timer_label == null, "and a game without a time limit shows no clock")
	_drop(peaceful)


func test_scene_shows_food_and_warmth_and_a_fire_burns() -> void:
	var pkg := _scene_package(POSITIONS)
	pkg.game["entities"] = pkg.game["entities"].filter(func(e: Dictionary) -> bool: return e["kind"] != "npc")
	pkg.game["modules"].append(_module("survival", {"hunger_enabled": true, "thirst_enabled": false, "warmth_enabled": true}))
	pkg.game["entities"].append(_entity("fire", "prop", {"warmth_radius_m": 6.0}))
	pkg.game["entities"].append(_entity("berries", "loot", {"food": 40}))
	var positions := POSITIONS.duplicate()
	positions["fire"] = Vector3(10, 0, 10)
	positions["berries"] = Vector3(-10, 0, 10)
	pkg.entity_positions = positions
	var game := _scene(pkg, "")
	await _frames(3)
	check(game.hud.health_bar != null, "hunger and cold can harm, so health is shown")
	eq(game.hud.needs_bars.keys(), ["hunger", "warmth"], "a bar for each need")
	check(String(game.hud.needs_bars["hunger"][0].text).begins_with("Food "), "labelled Food: " + String(game.hud.needs_bars["hunger"][0].text))
	check(game.world.entity_nodes["fire"].get_node_or_null("UseFlame") != null, "the warming fire burns from the start")
	_drop(game)


func _static_box(size: Vector3, at: Vector3) -> StaticBody3D:
	var body := StaticBody3D.new()
	var cs := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = size
	cs.shape = box
	body.add_child(cs)
	body.position = at
	return body


func test_crouching_lowers_the_body_and_it_stays_low_under_a_ceiling() -> void:
	var root := Node3D.new()
	(Engine.get_main_loop() as SceneTree).root.add_child(root)
	root.add_child(_static_box(Vector3(40, 1, 40), Vector3(0, -0.5, 0)))          # floor
	root.add_child(_static_box(Vector3(4, 0.4, 4), Vector3(0, 1.6, 0)))           # a ceiling 1.4 m up
	var player: CharacterBody3D = load("res://player/player.gd").new()
	player.movement = SimpleModules.Movement.new()
	player.movement.setup(null, {"walk_speed": 4.0, "sprint_speed": 7.0, "jump_height": 1.0})
	player.scripted = true
	root.add_child(player)
	player.global_position = Vector3(10, 0.05, 0)
	await _frames(3)
	check(not player.crouched and player.can_stand(), "standing in the open")
	player.intent_crouch = true
	await _frames(2)
	check(player.crouched, "crouch lowers the body")
	player.global_position = Vector3(0, 0.05, 0)                                   # under the ceiling: only fits crouched
	await _frames(2)
	player.intent_crouch = false
	await _frames(4)
	check(player.crouched and not player.can_stand(), "letting go under the ceiling keeps the player crouched")
	check(player.global_position.y < 0.3, "and does not push them up through it: %f" % player.global_position.y)
	player.global_position = Vector3(10, 0.05, 0)
	await _frames(3)
	check(not player.crouched, "out in the open the player stands up again")
	root.free()


func test_scene_autosaves_during_play() -> void:
	if tmp_dir.is_empty():
		return
	var dir := tmp_dir.path_join("autosave")
	var game := _scene(_timed_scene_package(), dir)
	await _frames(2)
	check(not FileAccess.file_exists(dir.path_join("save.json")), "no save yet")
	eq(game.autosave_seconds, 60.0, "a minute by default")
	game.autosave_seconds = 0.1
	await _frames(12)
	check(FileAccess.file_exists(dir.path_join("save.json")), "saved without the player asking")
	_drop(game)


func test_scene_time_out_shows_the_fail_state_and_never_overwrites_the_save() -> void:
	if tmp_dir.is_empty():
		return
	var dir := tmp_dir.path_join("timeout")
	var game := _scene(_timed_scene_package(), dir)
	await _frames(3)
	check(game.save_game(false), "a save while time remains")
	var saved_clock := float(_read_save(dir).get("clock", -1.0))
	game.session.clock = 59.9
	await _frames(12)
	check(game.session.failed and game.session.fail_reason == "time", "time ran out")
	check(not game.save_game(false), "saving is refused after the time ran out")
	eq(float(_read_save(dir).get("clock", -1.0)), saved_clock, "the last good save is untouched")
	_drop(game)
	# The next start loads that save and plays on with the time it had.
	var again := _scene(_timed_scene_package(), dir)
	await _frames(2)
	check(not again.session.failed and again.session.time_left() > 50.0, "retry from the save has the time the save had")
	_drop(again)
	# "Start again" does not load the save at all.
	var tree := Engine.get_main_loop() as SceneTree
	var hud: CanvasLayer = load("res://ui/hud.gd").new()
	tree.root.add_child(hud)
	var fresh: Node3D = load("res://modes/game.gd").new()
	fresh.skip_load = true
	tree.root.add_child(fresh)
	eq(fresh.setup(_timed_scene_package(), hud, dir, false, "low"), "", "a new run starts")
	check(fresh.load_message.is_empty() and fresh.session.clock < 1.0, "from the beginning, without loading the save")
	check(FileAccess.file_exists(dir.path_join("save.json")), "and the save file is still there until the next save replaces it")
	_drop(fresh)


# ---- 2026-12-14 review: end panel, retry, saves (improvement plan 1.18 and 1.22) ----------------------------------

func test_keep_exploring_keeps_the_world_running() -> void:
	var game := _scene(_scene_package(POSITIONS), "")
	await _frames(2)
	game.interactive = true
	game._show_end("completed")
	var clock: float = game.session.clock
	await _frames(4)
	eq(game.session.clock, clock, "the world waits while the end panel is up")
	game._resume()                                   # "Keep exploring"
	await _frames(4)
	check(game.session.clock > clock, "after Keep exploring the session runs on (hostiles, prompts, markers)")
	game.interactive = false
	_drop(game)


func test_a_rule_ended_game_is_not_called_complete() -> void:
	var game := _scene(_scene_package(POSITIONS), "")
	await _frames(2)
	game.session.ended = true
	var texts: Dictionary = game.hud.end_texts("ended")
	check(String(texts["title"]) != "Quest complete", "a rule ending the game is not a completed quest")
	check(String(texts["stats"]).contains("Objectives done  0 of %d" % game.session.spec["objectives"].size()),
		"the end panel says how many objectives were done: " + String(texts["stats"]))
	eq(String(game.hud.end_texts("completed")["title"]), "Quest complete", "a real completion still says so")
	_drop(game)


func test_retry_is_offered_by_what_is_saved_when_the_panel_opens() -> void:
	if tmp_dir.is_empty():
		return
	var dir := tmp_dir.path_join("retry-now")
	var game := _scene(_scene_package(POSITIONS), dir)
	await _frames(2)
	check(not game.hud.can_retry, "no save yet when the game starts")
	check(game.save_game(false), "an autosave")
	game.interactive = true
	game._show_end("failed")
	check(game.hud.can_retry, "the fail panel offers Retry because a save exists now")
	game.interactive = false
	_drop(game)


func test_save_rotation_keeps_the_last_good_backup_and_leaves_nothing_behind() -> void:
	if tmp_dir.is_empty():
		return
	var store: RefCounted = SaveStore.new(tmp_dir.path_join("rotate"))
	for n in [1, 2, 3]:
		check(store.write({"n": n}), "write %d: %s" % [n, store.last_error])
	eq(int(store.read_candidates()[0]["n"]), 3, "newest first")
	eq(int(store.read_candidates()[1]["n"]), 2, "the one before is the backup")
	check(not FileAccess.file_exists(tmp_dir.path_join("rotate/save.json.bak.old")), "no old backup left behind")
	check(not FileAccess.file_exists(tmp_dir.path_join("rotate/save.json.tmp")), "no temporary file left behind")


# ---- survival needs (improvement plan 3.9, runtime 0.1.2) ------------------------------------------------------

func _needs_session(config: Dictionary, extra_entities: Array = []) -> RefCounted:
	return _session_with(func(spec: Dictionary) -> void:
		spec["modules"].append(_module("survival", config))
		spec["entities"].append_array(extra_entities))


func test_hunger_runs_down_food_refills_it_and_an_empty_stomach_hurts_until_you_eat() -> void:
	var s := _needs_session({"hunger_enabled": true, "thirst_enabled": false, "hunger_minutes": 1},
		[_entity("berries", "loot", {"food": 60}), _entity("more_berries", "loot", {"food": 60})])
	var at := Vector3(0, 0, 3)
	check(s.can_be_harmed(), "hunger can harm, so health is shown")
	eq(s.op_interact("berries", at).get("code", ""), "food.not_hungry", "food is refused when full, so it is not wasted")
	_advance(s, 30.0)
	check(absf(s.survival.hunger - 50.0) < 1.0, "half gone after half the minutes: %f" % s.survival.hunger)
	_advance(s, 15.0)
	eq(_count("needs.low"), 1, "one warning when it gets low")
	_advance(s, 25.0)
	eq(s.survival.hunger, 0.0, "empty after the full minute")
	check(s.attributes.health("player") < 100.0, "an empty stomach costs health")
	var res: Dictionary = s.op_interact("berries", at, "eat-1")
	check(res["ok"], "eaten when hungry")
	eq(s.survival.hunger, 60.0, "60 food restored")
	eq(_count("player.ate"), 1, "one eat event")
	check(s.op_interact("berries", at, "eat-1").get("replayed", false), "repeating the request does not eat twice")
	eq(s.op_interact("berries", at).get("code", ""), "loot.empty", "eaten food is gone")
	var health: float = s.attributes.health("player")
	_advance(s, 8.0)
	eq(s.attributes.health("player"), health, "no more harm once fed")


func test_starving_to_death_says_so_on_the_end_screen() -> void:
	var s := _needs_session({"hunger_enabled": true, "thirst_enabled": false, "hunger_minutes": 1})
	s.damage_player(95.0, "test")
	_advance(s, 70.0)
	check(s.failed and s.fail_reason == "defeated", "the player was defeated")
	eq(s.fail_message, "You starved.", "and is told why")


func test_warmth_drops_away_from_fire_and_comes_back_beside_one() -> void:
	var fire := _entity("fire", "prop", {"warmth_radius_m": 5.0})
	var s := _needs_session({"hunger_enabled": false, "thirst_enabled": false, "warmth_enabled": true, "warmth_minutes": 1}, [fire])
	s.entities["fire"]["position"] = Vector3(30, 0, 0)
	s.update_player_position(Vector3(0, 0, 0))
	_advance(s, 60.5)
	eq(s.survival.warmth, 0.0, "cold after a minute away from fire")
	_advance(s, 8.5)
	check(s.attributes.health("player") < 100.0, "the cold costs health")
	s.update_player_position(Vector3(28, 0, 0))
	_advance(s, 3.0)
	check(s.survival.near_fire and s.survival.warmth > 25.0, "warming up beside the fire: %f" % s.survival.warmth)
	var health: float = s.attributes.health("player")
	_advance(s, 8.0)
	eq(s.attributes.health("player"), health, "no harm while warm")


func test_a_campfire_the_player_lit_warms_too() -> void:
	var s := _needs_session({"hunger_enabled": false, "thirst_enabled": false, "warmth_enabled": true, "warmth_minutes": 1})
	s.entities["goal"]["def"] = s.entities["goal"]["def"].duplicate()
	s.entities["goal"]["def"]["use"] = {"label": "Light the campfire", "effect": "light"}
	check(not s.survival.is_near_fire(Vector3(20, 0, 0)), "an unlit campfire gives no warmth")
	s.entities["goal"]["used"] = true
	check(s.survival.is_near_fire(Vector3(22, 0, 0)), "a lit one does")
	check(not s.survival.is_near_fire(Vector3(30, 0, 0)), "but only close by")


func test_survival_needs_are_saved_and_restored() -> void:
	var config := {"hunger_enabled": true, "thirst_enabled": false, "warmth_enabled": true, "hunger_minutes": 2, "warmth_minutes": 2}
	var s := _needs_session(config)
	s.update_player_position(Vector3(0, 0, 0))
	_advance(s, 30.0)
	var saved: Dictionary = s.snapshot({})
	var r := _needs_session(config)
	eq(r.restore(saved), "", "restores")
	check(absf(r.survival.hunger - s.survival.hunger) < 0.01 and absf(r.survival.warmth - s.survival.warmth) < 0.01, "both needs come back")
	saved["modules"]["survival"]["hunger"] = 500
	eq(_needs_session(config).restore(saved), "Save has an out-of-range hunger", "an edited value is refused")


func test_loader_checks_survival_needs() -> void:
	var good := _loadable()
	good["modules"].append(_module("survival", {"hunger_enabled": true, "thirst_enabled": false, "warmth_enabled": true}))
	good["entities"].append(_entity("berries", "loot", {"food": 40}))
	good["entities"].append(_entity("fire", "prop", {"warmth_radius_m": 6.0}))
	eq(_loader_for(good)._check_game_semantics(), "", "a game with hunger, warmth, food and a fire loads")
	var older := good.duplicate(true)
	older["runtime_version"] = "0.1.1"
	check(_loader_for(older)._check_game_semantics().contains("survival needs added in runtime 0.1.2"), "an older declared runtime is refused")
	var cases := {
		"thirst": func(g: Dictionary) -> void: g["modules"][-1]["config"]["thirst_enabled"] = true,
		"food without hunger": func(g: Dictionary) -> void: g["modules"][-1]["config"]["hunger_enabled"] = false,
		"a fire without warmth": func(g: Dictionary) -> void: g["modules"][-1]["config"]["warmth_enabled"] = false,
		"food on a prop": func(g: Dictionary) -> void: _entity_in(g, "barrel")["food"] = 10,
		"food out of range": func(g: Dictionary) -> void: _entity_in(g, "berries")["food"] = 500,
		"a fire on loot": func(g: Dictionary) -> void: _entity_in(g, "cache")["warmth_radius_m"] = 4.0,
	}
	for name: String in cases.keys():
		var g := good.duplicate(true)
		cases[name].call(g)
		check(not _loader_for(g)._check_game_semantics().is_empty(), "refused: " + name)
