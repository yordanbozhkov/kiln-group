extends CharacterBody3D
## First-person controller driven by the movement module's data (walk/sprint speed, jump height).
## Human input and the scripted test driver feed the same movement code through `intent_*`.

const GRAVITY := 19.6
const EYE_HEIGHT := 1.62
const CROUCH_EYE_HEIGHT := 1.05
const STAND_HEIGHT := 1.8           # the capsule standing
const CROUCH_HEIGHT := 1.15         # and crouched (review RT-5): low gaps can be crawled under
const MOUSE_SENSITIVITY := 0.0024
const STICK_TURN_RATE := 3.0        # radians per second at full right-stick deflection
const InputActions = preload("res://core/input_actions.gd")
const STEP_LENGTH_M := 2.1          # distance walked on the ground between two footstep signals

## One footstep on the ground (the play scene plays a sound for it when sound is on).
signal stepped

var movement: RefCounted            # Movement module (speeds)
var camera: Camera3D
var input_enabled := true
var scripted := false               # true when the test driver supplies intents
var intent_move := Vector2.ZERO     # x = strafe right, y = forward
var intent_sprint := false
var intent_jump := false
var intent_crouch := false
var crouched := false               # the capsule is low; stays low under a ceiling even after crouch is let go
var pitch := 0.0
var look_scale := 1.0              # player setting: multiplies MOUSE_SENSITIVITY
var invert_look := false           # player setting: moving the mouse up looks down
var last_safe_position := Vector3.ZERO
var fall_floor := -INF              # below this the player is returned to the last safe position
var _safe_timer := 0.0
var _step_distance := 0.0
var _shape: CapsuleShape3D
var _shape_node: CollisionShape3D


func _ready() -> void:
	_shape = CapsuleShape3D.new()
	_shape.radius = 0.34
	_shape.height = STAND_HEIGHT
	_shape_node = CollisionShape3D.new()
	_shape_node.shape = _shape
	_shape_node.position = Vector3(0, STAND_HEIGHT / 2.0, 0)
	add_child(_shape_node)
	camera = Camera3D.new()
	camera.position = Vector3(0, EYE_HEIGHT, 0)
	camera.fov = 75.0
	camera.near = 0.08
	camera.far = 900.0
	add_child(camera)
	camera.make_current()
	floor_max_angle = deg_to_rad(46.0)
	floor_snap_length = 0.35
	max_slides = 6
	last_safe_position = global_position


func _unhandled_input(event: InputEvent) -> void:
	if scripted or not input_enabled:
		return
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		var motion := event as InputEventMouseMotion
		rotation.y -= motion.relative.x * MOUSE_SENSITIVITY * look_scale
		var dy := -motion.relative.y if invert_look else motion.relative.y
		pitch = clampf(pitch - dy * MOUSE_SENSITIVITY * look_scale, -1.45, 1.45)
		camera.rotation.x = pitch


## Crouching lowers the capsule, so the player fits under low gaps. Standing up again waits until there is room
## overhead: letting go of crouch under a low ceiling keeps the player crouched instead of pushing them through it.
func _update_crouch() -> void:
	if intent_crouch and not crouched:
		_set_height(CROUCH_HEIGHT)
		crouched = true
	elif not intent_crouch and crouched and can_stand():
		_set_height(STAND_HEIGHT)
		crouched = false


## True when the standing capsule would fit where the player is.
func can_stand() -> bool:
	return not test_move(global_transform, Vector3(0, STAND_HEIGHT - CROUCH_HEIGHT, 0))


func _set_height(height: float) -> void:
	_shape.height = height
	_shape_node.position = Vector3(0, height / 2.0, 0)


func _read_human_intent() -> void:
	intent_move = Vector2.ZERO
	if not input_enabled:
		intent_sprint = false
		intent_jump = false
		intent_crouch = false
		return
	# Named actions (core/input_actions.gd): keyboard keys give full strength, a stick gives analogue strength.
	intent_move = Input.get_vector(InputActions.MOVE_LEFT, InputActions.MOVE_RIGHT, InputActions.MOVE_BACK, InputActions.MOVE_FORWARD)
	intent_sprint = Input.is_action_pressed(InputActions.SPRINT)
	intent_jump = Input.is_action_pressed(InputActions.JUMP)
	intent_crouch = Input.is_action_pressed(InputActions.CROUCH)


## Right-stick look for gamepads (the mouse is handled per event in _unhandled_input).
func _apply_stick_look(delta: float) -> void:
	var look := Input.get_vector(InputActions.LOOK_LEFT, InputActions.LOOK_RIGHT, InputActions.LOOK_UP, InputActions.LOOK_DOWN)
	if look.length_squared() < 0.0001:
		return
	rotation.y -= look.x * STICK_TURN_RATE * look_scale * delta
	var dy := -look.y if invert_look else look.y
	pitch = clampf(pitch - dy * STICK_TURN_RATE * 0.75 * look_scale * delta, -1.45, 1.45)
	camera.rotation.x = pitch


func _physics_process(delta: float) -> void:
	if not scripted:
		_read_human_intent()
		if input_enabled:
			_apply_stick_look(delta)
	_update_crouch()
	var speed: float = movement.walk_speed()
	if crouched:
		speed = movement.crouch_speed()
	elif intent_sprint and intent_move.y > 0.0:
		speed = movement.sprint_speed()
	var wish := Vector3.ZERO
	if intent_move.length_squared() > 0.0001:
		var dir := intent_move.limit_length(1.0)
		wish = (global_transform.basis * Vector3(dir.x, 0.0, -dir.y))
		wish.y = 0.0
		wish = wish.normalized() * speed * dir.length()
	var accel := 14.0 if is_on_floor() else 4.0
	velocity.x = move_toward(velocity.x, wish.x, accel * speed * delta)
	velocity.z = move_toward(velocity.z, wish.z, accel * speed * delta)
	if is_on_floor():
		if intent_jump and not crouched:
			velocity.y = movement.jump_velocity(GRAVITY)
		elif velocity.y < 0.0:
			velocity.y = 0.0
	else:
		velocity.y -= GRAVITY * delta
	var before_move := global_position
	move_and_slide()
	if is_on_floor():
		_step_distance += Vector2(global_position.x - before_move.x, global_position.z - before_move.z).length()
		if _step_distance >= STEP_LENGTH_M:
			_step_distance = 0.0
			stepped.emit()
	camera.position.y = lerpf(camera.position.y, CROUCH_EYE_HEIGHT if crouched else EYE_HEIGHT, minf(1.0, delta * 12.0))
	if is_on_floor() and global_position.y > fall_floor + 0.9:
		_safe_timer += delta
		if _safe_timer > 0.5:
			_safe_timer = 0.0
			last_safe_position = global_position
	if global_position.y < fall_floor:
		global_position = last_safe_position + Vector3(0, 0.3, 0)
		velocity = Vector3.ZERO


func look_towards(target: Vector3) -> void:
	var flat := Vector3(target.x - global_position.x, 0.0, target.z - global_position.z)
	if flat.length_squared() > 0.0001:
		rotation.y = atan2(-flat.x, -flat.z)


## Turns the body and tilts the camera so the view centre points at `target` (used by the scripted player,
## which then acts through the same aimed-target pick as a person).
func aim_at(target: Vector3) -> void:
	look_towards(target)
	var eye := camera.global_position
	var flat := Vector2(target.x - eye.x, target.z - eye.z).length()
	pitch = clampf(atan2(target.y - eye.y, maxf(flat, 0.01)), -1.45, 1.45)
	camera.rotation.x = pitch


func forward() -> Vector3:
	return -camera.global_transform.basis.z


func state() -> Dictionary:
	return {"position": [global_position.x, global_position.y, global_position.z], "yaw": rotation.y, "pitch": pitch}


func apply_state(s: Dictionary) -> bool:
	var p: Variant = s.get("position")
	if typeof(p) != TYPE_ARRAY or p.size() != 3:
		return false
	var v := Vector3(float(p[0]), float(p[1]), float(p[2]))
	if not is_finite(v.x + v.y + v.z) or absf(v.x) > 400.0 or absf(v.z) > 400.0:
		return false
	global_position = v
	rotation.y = float(s.get("yaw", 0.0))
	pitch = clampf(float(s.get("pitch", 0.0)), -1.45, 1.45)
	camera.rotation.x = pitch
	last_safe_position = v
	velocity = Vector3.ZERO
	return true


## Applies the person's preferences (core/player_settings.gd). Only interactive play passes them in.
func apply_settings(settings: RefCounted) -> void:
	look_scale = float(settings.look_sensitivity)
	invert_look = bool(settings.invert_look)
	if camera != null:
		camera.fov = float(settings.fov)
