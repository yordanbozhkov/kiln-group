extends "res://gameplay/module_base.gd"
## Sequential objective chain with generic, data-defined handlers: collect, craft, reach, defeat, use.
## Progress is derived from session state, so it cannot be advanced by replaying an event.

var completed: Dictionary = {}     # objective id -> true
var crafted: Dictionary = {}       # item id -> cumulative crafted quantity
var inside_markers: Dictionary = {} # marker entity id -> true while the player stands in it
var _evaluating := false


func active() -> Dictionary:
	for o: Dictionary in session.spec["objectives"]:
		if not completed.has(o["id"]):
			return o
	return {}


func all_complete() -> bool:
	return completed.size() >= session.spec["objectives"].size()


func progress(o: Dictionary) -> int:
	if completed.has(o["id"]):
		return int(o["quantity"])
	var value := 0
	match o["type"]:
		"collect":
			value = session.inventory.count(o["target_id"]) if session.inventory != null else 0
		"craft":
			value = int(crafted.get(o["target_id"], 0))
		"reach":
			value = 1 if inside_markers.has(o["target_id"]) else 0
		"defeat":
			value = 1 if session.entity_destroyed(o["target_id"]) else 0
		"use":
			value = 1 if session.entity_used(o["target_id"]) else 0
	return mini(value, int(o["quantity"]))


func on_event(event_name: String, payload: Dictionary) -> void:
	match event_name:
		"crafting.completed":
			var item_id: String = payload["item_id"]
			crafted[item_id] = int(crafted.get(item_id, 0)) + int(payload["quantity"])
		"area.entered":
			inside_markers[payload["entity_id"]] = true
		"area.exited":
			inside_markers.erase(payload["entity_id"])
	evaluate()


## Completes every objective that is satisfied, in order. Re-entrancy safe.
func evaluate() -> void:
	if _evaluating:
		return
	_evaluating = true
	var guard := 0
	while guard < 200:
		guard += 1
		var o := active()
		if o.is_empty() or progress(o) < int(o["quantity"]):
			break
		complete(o["id"])
	_evaluating = false


## Marks an objective complete once. Returns false if unknown or already complete.
func complete(objective_id: String) -> bool:
	if completed.has(objective_id):
		return false
	var known := false
	for o: Dictionary in session.spec["objectives"]:
		if o["id"] == objective_id:
			known = true
	if not known:
		return false
	completed[objective_id] = true
	session.emit("objective.completed", {"objective_id": objective_id})
	if all_complete() and not session.completed:
		session.completed = true
		session.emit("session.completed", {})
	return true


func snapshot() -> Dictionary:
	return {"completed": completed.keys(), "crafted": crafted.duplicate()}


func restore(state: Dictionary) -> String:
	var ids: Dictionary = {}
	for o: Dictionary in session.spec["objectives"]:
		ids[o["id"]] = true
	completed = {}
	for id: Variant in state.get("completed", []):
		if session.carry_over and typeof(id) == TYPE_STRING and not ids.has(id):
			continue   # a step that an earlier release of this game had
		if typeof(id) != TYPE_STRING or not ids.has(id):
			return "objective state references unknown objective"
		completed[id] = true
	crafted = {}
	var saved: Variant = state.get("crafted", {})
	if typeof(saved) != TYPE_DICTIONARY:
		return "objective state malformed"
	for item_id: Variant in saved.keys():
		if session.items.has(item_id) and int(saved[item_id]) >= 0:
			crafted[item_id] = int(saved[item_id])
	session.completed = all_complete()
	return ""
