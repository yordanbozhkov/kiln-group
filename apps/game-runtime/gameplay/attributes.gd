extends "res://gameplay/module_base.gd"
## Health pools (player and NPCs). Effective maximum = clamp((base + additive) * multiplicative).
## Health is always clamped to [0, max]; reaching zero emits the death event exactly once.

const PLAYER := "player"

var pools: Dictionary = {}   # key -> {base, add, mul, health, dead}


func start() -> void:
	if not pools.has(PLAYER):
		add_pool(PLAYER, float(config.get("max_health", 100.0)))


func add_pool(key: String, base_max: float) -> void:
	var m := clampf(base_max, 1.0, 10000.0)
	pools[key] = {"base": m, "add": 0.0, "mul": 1.0, "health": m, "dead": false}


func max_health(key: String) -> float:
	var p: Dictionary = pools[key]
	return clampf((float(p["base"]) + float(p["add"])) * float(p["mul"]), 1.0, 10000.0)


func health(key: String) -> float:
	return float(pools[key]["health"]) if pools.has(key) else 0.0


func is_dead(key: String) -> bool:
	return pools.has(key) and bool(pools[key]["dead"])


func set_modifiers(key: String, additive: float, multiplicative: float) -> void:
	if not pools.has(key) or not is_finite(additive) or not is_finite(multiplicative):
		return
	pools[key]["add"] = additive
	pools[key]["mul"] = maxf(multiplicative, 0.0)
	pools[key]["health"] = clampf(float(pools[key]["health"]), 0.0, max_health(key))


## Applies a health change (negative = damage). Returns true when this call caused death.
func change(key: String, amount: float) -> bool:
	if not pools.has(key) or not is_finite(amount):
		return false
	var p: Dictionary = pools[key]
	if bool(p["dead"]):
		return false
	p["health"] = clampf(float(p["health"]) + amount, 0.0, max_health(key))
	if float(p["health"]) <= 0.0:
		p["dead"] = true
		return true
	return false


func snapshot() -> Dictionary:
	return {"pools": pools.duplicate(true)}


func restore(state: Dictionary) -> String:
	var saved: Variant = state.get("pools", {})
	if typeof(saved) != TYPE_DICTIONARY:
		return "attributes state malformed"
	for key: Variant in saved.keys():
		if not pools.has(key):
			continue   # pool no longer exists in this release; ignore
		var s: Variant = saved[key]
		if typeof(s) != TYPE_DICTIONARY or not is_finite(float(s.get("health", NAN))):
			return "attributes pool malformed"
		pools[key]["health"] = clampf(float(s["health"]), 0.0, max_health(key))
		pools[key]["dead"] = bool(s.get("dead", false)) or float(pools[key]["health"]) <= 0.0
	return ""
