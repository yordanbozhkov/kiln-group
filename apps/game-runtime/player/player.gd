extends CharacterBody3D
## First-person controller driven by the movement module's data (walk/sprint speed, jump height).
## Human input and the scripted test driver feed the same movement code through `intent_*`.

const GRAVITY := 19.6
const EYE_HEIGHT := 1.62
const CROUCH_EYE_HEIGHT := 1.05
const MOUSE_SENSITIVITY := 0.0024

var movement: RefCounted            # Movement module (speeds)
var camera: Camera3D
var input_enabled := true
var scripted := false               # true when the test driver supplies intents
var intent_move := Vector2.ZERO     # x = strafe right, y = forward
var intent_sprint := false
var intent_jump := false
var intent_crouch := false
var pitch := 0.0
var look_scale := 1.0              # player setting: multiplies MOUSE_SENSITIVITY
var invert_look := false           # player setting: moving the mouse up looks down
var last_safe_position := Vector3.ZERO
var fall_floor := -INF              # below this the player is returned to the last safe position
var _safe_timer := 0.0


func _ready() -> void:
	var shape := CapsuleShape3D.new()
	shape.radius = 0.34
	shape.height = 1.8
	var cs := CollisionShape3D.new()
	cs.shape = shape
	cs.position = Vector3(0, 0.9, 0)
	add_child(cs)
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


func _read_human_intent() -> void:
	intent_move = Vector2.ZERO
	if not input_enabled:
		intent_sprint = false
		intent_jump = false
		intent_crouch = false
		return
	if Input.is_physical_key_pressed(KEY_W) or Input.is_physical_key_pressed(KEY_UP):
		intent_move.y += 1.0
	if Input.is_physical_key_pressed(KEY_S) or Input.is_physical_key_pressed(KEY_DOWN):
		intent_move.y -= 1.0
	if Input.is_physical_key_pressed(KEY_D) or Input.is_physical_key_pressed(KEY_RIGHT):
		intent_move.x += 1.0
	if Input.is_physical_key_pressed(KEY_A) or Input.is_physical_key_pressed(KEY_LEFT):
		intent_move.x -= 1.0
	intent_sprint = Input.is_physical_key_pressed(KEY_SHIFT)
	intent_jump = Input.is_physical_key_pressed(KEY_SPACE)
	intent_crouch = Input.is_physical_key_pressed(KEY_CTRL) or Input.is_physical_key_pressed(KEY_C)


func _physics_process(delta: float) -> void:
	if not scripted:
		_read_human_intent()
	var speed: float = movement.walk_speed()
	if intent_crouch:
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
		if intent_jump and not intent_crouch:
			velocity.y = movement.jump_velocity(GRAVITY)
		elif velocity.y < 0.0:
			velocity.y = 0.0
	else:
		velocity.y -= GRAVITY * delta
	move_and_slide()
	camera.position.y = lerpf(camera.position.y, CROUCH_EYE_HEIGHT if intent_crouch else EYE_HEIGHT, minf(1.0, delta * 12.0))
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
