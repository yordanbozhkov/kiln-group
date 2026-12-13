extends RefCounted
## The one place where the player's named input actions are defined (InputMap). Keyboard and mouse defaults
## are exactly the keys the runtime has always used (physical keys, so they sit in the same place on every
## keyboard layout); gamepad defaults follow the usual first-person layout. The HUD key hints describe the
## keyboard defaults, so a change here must be matched there (ui/hud.gd) - the unit tests check both agree.
##
## Gamepad: left stick moves, right stick looks, A jumps, X interacts, right trigger or right bumper attacks,
## Y or Back opens the inventory, Start pauses, left stick click sprints, B crouches.

const MOVE_FORWARD := &"move_forward"
const MOVE_BACK := &"move_back"
const MOVE_LEFT := &"move_left"
const MOVE_RIGHT := &"move_right"
const LOOK_LEFT := &"look_left"
const LOOK_RIGHT := &"look_right"
const LOOK_UP := &"look_up"
const LOOK_DOWN := &"look_down"
const SPRINT := &"sprint"
const JUMP := &"jump"
const CROUCH := &"crouch"
const INTERACT := &"interact"
const ATTACK := &"attack"
const INVENTORY := &"inventory"
const PAUSE := &"pause"
const SAVE := &"quick_save"

const STICK_DEADZONE := 0.2
const TRIGGER_DEADZONE := 0.35

## action -> list of bindings. Binding kinds: ["key", Key], ["mouse", MouseButton], ["button", JoyButton],
## ["axis", JoyAxis, direction (+1 or -1)].
const DEFAULTS := {
	MOVE_FORWARD: [["key", KEY_W], ["key", KEY_UP], ["axis", JOY_AXIS_LEFT_Y, -1.0]],
	MOVE_BACK: [["key", KEY_S], ["key", KEY_DOWN], ["axis", JOY_AXIS_LEFT_Y, 1.0]],
	MOVE_LEFT: [["key", KEY_A], ["key", KEY_LEFT], ["axis", JOY_AXIS_LEFT_X, -1.0]],
	MOVE_RIGHT: [["key", KEY_D], ["key", KEY_RIGHT], ["axis", JOY_AXIS_LEFT_X, 1.0]],
	LOOK_LEFT: [["axis", JOY_AXIS_RIGHT_X, -1.0]],
	LOOK_RIGHT: [["axis", JOY_AXIS_RIGHT_X, 1.0]],
	LOOK_UP: [["axis", JOY_AXIS_RIGHT_Y, -1.0]],
	LOOK_DOWN: [["axis", JOY_AXIS_RIGHT_Y, 1.0]],
	SPRINT: [["key", KEY_SHIFT], ["button", JOY_BUTTON_LEFT_STICK]],
	JUMP: [["key", KEY_SPACE], ["button", JOY_BUTTON_A]],
	CROUCH: [["key", KEY_CTRL], ["key", KEY_C], ["button", JOY_BUTTON_B]],
	INTERACT: [["key", KEY_E], ["button", JOY_BUTTON_X]],
	ATTACK: [["mouse", MOUSE_BUTTON_LEFT], ["axis", JOY_AXIS_TRIGGER_RIGHT, 1.0], ["button", JOY_BUTTON_RIGHT_SHOULDER]],
	INVENTORY: [["key", KEY_TAB], ["button", JOY_BUTTON_Y], ["button", JOY_BUTTON_BACK]],
	PAUSE: [["key", KEY_ESCAPE], ["button", JOY_BUTTON_START]],
	SAVE: [["key", KEY_F5]],
}


## Registers every action with its default bindings. Safe to call more than once (it resets to the defaults).
static func install() -> void:
	for action: StringName in DEFAULTS.keys():
		if InputMap.has_action(action):
			InputMap.action_erase_events(action)
		else:
			var axis := false
			for b: Array in DEFAULTS[action]:
				axis = axis or b[0] == "axis"
			InputMap.add_action(action, STICK_DEADZONE if axis else 0.5)
		for b: Array in DEFAULTS[action]:
			InputMap.action_add_event(action, _event(b))
	InputMap.action_set_deadzone(ATTACK, TRIGGER_DEADZONE)


static func _event(b: Array) -> InputEvent:
	match String(b[0]):
		"key":
			var k := InputEventKey.new()
			k.physical_keycode = b[1]
			return k
		"mouse":
			var m := InputEventMouseButton.new()
			m.button_index = b[1]
			return m
		"button":
			var j := InputEventJoypadButton.new()
			j.button_index = b[1]
			return j
	var a := InputEventJoypadMotion.new()
	a.axis = b[1]
	a.axis_value = float(b[2])
	return a


## The keyboard keys bound to an action, for checks and hints (physical keycodes).
static func keys_for(action: StringName) -> Array[Key]:
	var out: Array[Key] = []
	for b: Array in DEFAULTS.get(action, []):
		if b[0] == "key":
			out.append(b[1])
	return out
