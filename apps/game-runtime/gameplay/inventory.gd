extends "res://gameplay/module_base.gd"
## Stacked, weight-limited inventory. Every change goes through transact(), which is all-or-nothing.

var counts: Dictionary = {}   # item_id -> int (one stack per item, never negative, never above max_stack)


func capacity_kg() -> float:
	return float(config.get("capacity_kg", 0.0))


func count(item_id: String) -> int:
	return int(counts.get(item_id, 0))


func weight_kg() -> float:
	var total := 0.0
	for item_id: String in counts.keys():
		total += float(session.items[item_id]["weight_kg"]) * int(counts[item_id])
	return total


func _aggregate(lines: Array, into: Dictionary, sign: int) -> String:
	for line: Variant in lines:
		if typeof(line) != TYPE_DICTIONARY:
			return "inventory.malformed"
		var item_id: Variant = line.get("item_id")
		var qty: Variant = line.get("quantity")
		if typeof(item_id) != TYPE_STRING or not session.items.has(item_id):
			return "inventory.unknown_item"
		if not (typeof(qty) == TYPE_INT or (typeof(qty) == TYPE_FLOAT and qty == floor(qty))) or int(qty) <= 0 or int(qty) > 10000:
			return "inventory.invalid_quantity"
		into[item_id] = int(into.get(item_id, 0)) + sign * int(qty)
	return ""


## Atomically removes then adds. Returns "" on success or an error code; on error nothing changes.
func transact(removes: Array, adds: Array) -> String:
	var delta: Dictionary = {}
	var err := _aggregate(removes, delta, -1)
	if err.is_empty():
		err = _aggregate(adds, delta, 1)
	if not err.is_empty():
		return err
	var next: Dictionary = counts.duplicate()
	for item_id: String in delta.keys():
		var value := int(next.get(item_id, 0)) + int(delta[item_id])
		if value < 0:
			return "inventory.insufficient"
		if value > int(session.items[item_id]["max_stack"]):
			return "inventory.stack_full"
		if value == 0:
			next.erase(item_id)
		else:
			next[item_id] = value
	var weight := 0.0
	for item_id: String in next.keys():
		weight += float(session.items[item_id]["weight_kg"]) * int(next[item_id])
	if weight > capacity_kg() + 0.0001 and weight > weight_kg() + 0.0001:
		return "inventory.over_capacity"
	counts = next
	return ""


func snapshot() -> Dictionary:
	return {"counts": counts.duplicate()}


func restore(state: Dictionary) -> String:
	var next: Dictionary = {}
	var saved: Variant = state.get("counts", {})
	if typeof(saved) != TYPE_DICTIONARY:
		return "inventory state malformed"
	for item_id: Variant in saved.keys():
		var qty: Variant = saved[item_id]
		if session.carry_over and typeof(item_id) == TYPE_STRING and not session.items.has(item_id):
			continue   # an earlier release of this game had this item; this one does not
		if typeof(item_id) != TYPE_STRING or not session.items.has(item_id):
			return "inventory references unknown item"
		if session.carry_over and (typeof(qty) == TYPE_INT or typeof(qty) == TYPE_FLOAT) and int(qty) == qty and int(qty) >= 1:
			qty = mini(int(qty), int(session.items[item_id]["max_stack"]))
		if not (typeof(qty) == TYPE_INT or typeof(qty) == TYPE_FLOAT) or int(qty) != qty or int(qty) < 1 \
				or int(qty) > int(session.items[item_id]["max_stack"]):
			return "inventory quantity out of range"
		next[item_id] = int(qty)
	counts = next
	return ""
