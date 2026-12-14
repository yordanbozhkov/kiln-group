extends "res://gameplay/module_base.gd"
## Allowlisted event-condition-action interpreter. Only the typed primitives below exist: there is no
## expression language, script evaluation, file, network or native access. Execution is bounded per tick
## and by event recursion depth (enforced by the session).

const MAX_EXECUTIONS_PER_TICK := 100

var fired: Dictionary = {}          # rule id -> true for once_per_player / once_per_session rules
var executions_this_tick := 0
var budget_exceeded := 0            # diagnostics counter
var _timer_due: Dictionary = {}     # timer rule id -> session clock when it next fires (runtime 0.1.2)


func start() -> void:
	_timer_due = {}
	for rule: Dictionary in session.spec["rules"]:
		if rule["event"] == "timer.completed" and rule.has("seconds"):
			_timer_due[rule["id"]] = float(rule["seconds"])


## Timers count game time from the start of the session: a once rule fires when its seconds have passed, an
## every_occurrence rule fires every that many seconds. Paused or saved time does not count.
func tick(_delta: float) -> void:
	executions_this_tick = 0
	if session.failed or session.completed or session.ended:
		return
	for rule: Dictionary in session.spec["rules"]:
		var id: String = rule["id"]
		if not _timer_due.has(id) or session.clock < float(_timer_due[id]):
			continue
		if rule["frequency"] == "every_occurrence":
			_timer_due[id] = float(_timer_due[id]) + float(rule["seconds"])
		else:
			_timer_due.erase(id)
		session.emit("timer.completed", {"rule_id": id})


func on_event(event_name: String, payload: Dictionary) -> void:
	for rule: Dictionary in session.spec["rules"]:
		if rule["event"] != event_name:
			continue
		# Each timer rule answers its own timer only.
		if event_name == "timer.completed" and payload.get("rule_id", "") != rule["id"]:
			continue
		var once: bool = rule["frequency"] != "every_occurrence"
		if once and fired.has(rule["id"]):
			continue
		if not _condition(rule["condition"], payload):
			continue
		if executions_this_tick >= MAX_EXECUTIONS_PER_TICK:
			budget_exceeded += 1
			session.log_line("rules.budget", "Rule budget exceeded; %s skipped" % rule["id"])
			return
		executions_this_tick += 1
		if once:
			fired[rule["id"]] = true    # mark before acting so a nested event cannot grant twice
		_action(rule, rule["action"])


func _condition(c: Dictionary, payload: Dictionary) -> bool:
	match c["type"]:
		"always":
			return true
		"item_quantity_at_least":
			return session.inventory != null and session.inventory.count(c["target_id"]) >= int(c["quantity"])
		"objective_is":
			if payload.has("objective_id"):
				return payload["objective_id"] == c["target_id"]
			return session.objectives != null and session.objectives.active().get("id", "") == c["target_id"]
		"entity_is":
			return String(payload.get("entity_id", "")) == c["target_id"]
		"entity_kind_is":
			var eid := String(payload.get("entity_id", ""))
			return session.entities.has(eid) and String(session.entities[eid]["def"]["kind"]) == c["target_id"]
	return false


func _action(rule: Dictionary, a: Dictionary) -> void:
	match a["type"]:
		"grant_item":
			if session.inventory == null:
				return
			var err: String = session.inventory.transact([], [{"item_id": a["target_id"], "quantity": int(a["quantity"])}])
			if err.is_empty():
				session.emit("item.collected", {"item_id": a["target_id"], "quantity": int(a["quantity"]), "source": "rule:" + rule["id"]})
			else:
				session.log_line("rules.grant_rejected", "%s: %s" % [rule["id"], err])
		"remove_item":
			if session.inventory == null:
				return
			var have: int = session.inventory.count(a["target_id"])
			var take := mini(have, int(a["quantity"]))
			if take > 0:
				session.inventory.transact([{"item_id": a["target_id"], "quantity": take}], [])
				session.emit("inventory.changed", {})
		"complete_objective":
			if session.objectives != null:
				session.objectives.complete(a["target_id"])
				session.objectives.evaluate()
		"notify":
			session.emit("notify", {"message": a["message"]})
		"end_session":
			if not session.ended:
				session.ended = true
				session.emit("session.ended", {"rule_id": rule["id"]})
		"win_session":
			if not session.completed and not session.failed:
				session.completed = true
				session.won_by_rule = true
				session.emit("session.completed", {"rule_id": rule["id"]})
		"fail_session":
			if not session.failed and not session.completed:
				session.failed = true
				session.fail_reason = "rule"
				session.fail_message = String(a.get("message", "You lost."))
				session.emit("session.failed", {"rule_id": rule["id"]})


func snapshot() -> Dictionary:
	return {"fired": fired.keys(), "timers": _timer_due.duplicate()}


func restore(state: Dictionary) -> String:
	var ids: Dictionary = {}
	for r: Dictionary in session.spec["rules"]:
		ids[r["id"]] = true
	fired = {}
	for id: Variant in state.get("fired", []):
		if typeof(id) == TYPE_STRING and ids.has(id):
			fired[id] = true
	# Saves from before timers keep the start-of-session schedule; a timer that already fired stays fired.
	var timers: Variant = state.get("timers", null)
	if typeof(timers) == TYPE_DICTIONARY:
		for id: Variant in _timer_due.keys():
			if not timers.has(id):
				_timer_due.erase(id)
			elif timers[id] is float or timers[id] is int:
				_timer_due[id] = maxf(0.0, float(timers[id]))
	return ""
