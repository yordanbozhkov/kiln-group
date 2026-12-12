extends "res://gameplay/module_base.gd"
## Allowlisted event-condition-action interpreter. Only the typed primitives below exist: there is no
## expression language, script evaluation, file, network or native access. Execution is bounded per tick
## and by event recursion depth (enforced by the session).

const MAX_EXECUTIONS_PER_TICK := 100

var fired: Dictionary = {}          # rule id -> true for once_per_player / once_per_session rules
var executions_this_tick := 0
var budget_exceeded := 0            # diagnostics counter


func tick(_delta: float) -> void:
	executions_this_tick = 0


func on_event(event_name: String, payload: Dictionary) -> void:
	for rule: Dictionary in session.spec["rules"]:
		if rule["event"] != event_name:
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


func snapshot() -> Dictionary:
	return {"fired": fired.keys()}


func restore(state: Dictionary) -> String:
	var ids: Dictionary = {}
	for r: Dictionary in session.spec["rules"]:
		ids[r["id"]] = true
	fired = {}
	for id: Variant in state.get("fired", []):
		if typeof(id) == TYPE_STRING and ids.has(id):
			fired[id] = true
	return ""
