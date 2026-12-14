extends "res://gameplay/module_base.gd"
## Survival needs (improvement plan 3.9, runtime 0.1.2, experimental): hunger and warmth. Each runs from full to
## empty over a set number of minutes of game time (config hunger_minutes, warmth_minutes; the builder makes the
## cold come sooner at dusk and at night). Food pickups (entity data: food) refill hunger; standing near a fire
## (entity data: warmth_radius_m, or a campfire the player lit) brings warmth back up. While either is empty the
## player loses a little health every few seconds, so eating or warming up is always in time to stop it.
## Thirst is not built: a game that turns it on is refused.

const FULL := 100.0
const LOW := 25.0                # below this the HUD warns once, until the need is refilled past LOW_RESET
const LOW_RESET := 40.0
const HARM_EVERY_S := 4.0
const HARM_AMOUNT := 3.0
const WARM_UP_PER_S := 10.0      # warmth regained each second next to a fire
const LIT_FIRE_RADIUS_M := 6.0   # how far a campfire the player lit warms
const DEFAULT_MINUTES := 8.0

var hunger := FULL
var warmth := FULL
var near_fire := false
var _harm_clock := 0.0
var _warned: Dictionary = {}


func validate() -> String:
	if bool(config.get("thirst_enabled", false)):
		return "Thirst is not supported by this runtime"
	for key: String in ["hunger_minutes", "warmth_minutes"]:
		if config.has(key) and not (float(config[key]) >= 1.0 and float(config[key]) <= 120.0):
			return "Survival %s is out of range" % key
	return ""


func hunger_on() -> bool:
	return bool(config.get("hunger_enabled", false))


func warmth_on() -> bool:
	return bool(config.get("warmth_enabled", false))


func _minutes(key: String) -> float:
	return clampf(float(config.get(key, DEFAULT_MINUTES)), 1.0, 120.0)


## True when the player stands within reach of something warm.
func is_near_fire(pos: Vector3) -> bool:
	for id: String in session.entities.keys():
		var ent: Dictionary = session.entities[id]
		var def: Dictionary = ent["def"]
		var radius := 0.0
		if def.has("warmth_radius_m"):
			radius = float(def["warmth_radius_m"])
		elif def.has("use") and String(def["use"].get("effect", "")) == "light" and bool(ent.get("used", false)):
			radius = LIT_FIRE_RADIUS_M
		if radius > 0.0:
			var p: Vector3 = ent["position"]
			if Vector2(pos.x - p.x, pos.z - p.z).length() <= radius and absf(pos.y - p.y) <= 4.0:
				return true
	return false


func tick(delta: float) -> void:
	if session.failed or session.completed or session.ended or delta <= 0.0:
		return
	if hunger_on():
		hunger = maxf(0.0, hunger - FULL * delta / (_minutes("hunger_minutes") * 60.0))
		_check_low("hunger", hunger)
	if warmth_on():
		near_fire = is_near_fire(session.player_position)
		if near_fire:
			warmth = minf(FULL, warmth + WARM_UP_PER_S * delta)
		else:
			warmth = maxf(0.0, warmth - FULL * delta / (_minutes("warmth_minutes") * 60.0))
		_check_low("warmth", warmth)
	var starving := hunger_on() and hunger <= 0.0
	var freezing := warmth_on() and warmth <= 0.0
	if not (starving or freezing):
		_harm_clock = 0.0
		return
	_harm_clock += delta
	if _harm_clock >= HARM_EVERY_S:
		_harm_clock -= HARM_EVERY_S
		var source := "hunger" if starving else "cold"
		session.damage_player(HARM_AMOUNT, source)
		if session.failed and session.fail_reason == "defeated":
			session.fail_message = "You starved." if starving else "You froze."


func _check_low(need: String, value: float) -> void:
	if value < LOW and not _warned.has(need):
		_warned[need] = true
		session.emit("needs.low", {"need": need, "value": value})
	elif value >= LOW_RESET and _warned.has(need):
		_warned.erase(need)


## Eats a food pickup (session.op_interact checks range, liveness and the module). Refused when not hungry, so food
## is not wasted. Returns {"ok", "ate"} or a refusal code.
func eat(amount: float) -> Dictionary:
	if not hunger_on():
		return {"ok": false, "code": "module.disabled"}
	if hunger >= FULL - 1.0:
		return {"ok": false, "code": "food.not_hungry"}
	var before := hunger
	hunger = minf(FULL, hunger + absf(amount))
	_check_low("hunger", hunger)
	return {"ok": true, "ate": hunger - before}


func snapshot() -> Dictionary:
	return {"hunger": hunger, "warmth": warmth, "harm_clock": _harm_clock}


func restore(state: Dictionary) -> String:
	for key: String in ["hunger", "warmth"]:
		var v: Variant = state.get(key, FULL)
		if typeof(v) not in [TYPE_INT, TYPE_FLOAT] or not (float(v) >= 0.0 and float(v) <= FULL):
			if session.carry_over:
				v = FULL
			else:
				return "Save has an out-of-range %s" % key
		set(key, float(v))
	var h: Variant = state.get("harm_clock", 0.0)
	_harm_clock = clampf(float(h), 0.0, HARM_EVERY_S) if typeof(h) in [TYPE_INT, TYPE_FLOAT] else 0.0
	_warned.clear()
	return ""
