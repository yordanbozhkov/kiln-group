extends Node
## Input probe (--mode=inputtest): drives an interactive session with real input events.
##
## The scripted player used by Kiln Check sets movement intents directly, so it does not prove that the keyboard
## and mouse handling a person uses works. This probe sends key and mouse events through Godot's input system
## (Input.parse_input_event), exactly where OS events arrive, and checks what the player sees happen.

signal finished(result: Dictionary)

var game: Node3D
var result: Dictionary = {"ok": true, "checks": []}
var shots_dir := ""                                     # optional: real screenshots of the HUD and menus


func _shot(label: String) -> void:
	if shots_dir.is_empty() or DisplayServer.get_name() == "headless":
		return
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	if img != null:
		img.save_png(shots_dir.path_join(label + ".png"))


func _ready() -> void:
	_run.call_deferred()


func _check(name: String, passed: bool, detail: String = "") -> void:
	result["checks"].append({"name": name, "ok": passed, "detail": detail})
	if not passed:
		result["ok"] = false


func _key(code: Key, pressed: bool) -> void:
	var ev := InputEventKey.new()
	ev.keycode = code
	ev.physical_keycode = code
	ev.pressed = pressed
	Input.parse_input_event(ev)


func _tap(code: Key) -> void:
	_key(code, true)
	await _frames(3)
	_key(code, false)
	await _frames(6)


func _mouse(relative: Vector2) -> void:
	var ev := InputEventMouseMotion.new()
	ev.relative = relative
	ev.position = Vector2(get_window().size) / 2.0
	Input.parse_input_event(ev)


func _frames(n: int) -> void:
	for i in n:
		await get_tree().physics_frame


func _flat(v: Vector3) -> Vector3:
	return Vector3(v.x, 0.0, v.z)


func _run() -> void:
	var p: CharacterBody3D = game.player
	var session: RefCounted = game.session
	await _frames(45)                                   # land and settle
	result["mouse_captured_at_start"] = Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
	await _shot("02_hud")
	_check("session starts with the mouse captured and input enabled", Input.mouse_mode == Input.MOUSE_MODE_CAPTURED and p.input_enabled)

	# W walks forward
	var start := p.global_position
	var fwd := _flat(-p.global_transform.basis.z).normalized()
	_key(KEY_W, true)
	await _frames(60)
	_key(KEY_W, false)
	await _frames(20)
	var walked := _flat(p.global_position - start).dot(fwd)
	_check("W moves the player forward", walked > 1.5, "%.2f m in one second" % walked)
	_check("releasing W stops the player", _flat(p.velocity).length() < 0.2, "speed %.2f m/s" % _flat(p.velocity).length())

	# mouse turns the view; a half turn points back along the path just walked
	var yaw_before := p.rotation.y
	var pitch_before: float = p.pitch
	_mouse(Vector2(PI / (p.MOUSE_SENSITIVITY * p.look_scale), 60.0))
	await _frames(4)
	var turned := absf(angle_difference(yaw_before, p.rotation.y))
	_check("mouse movement turns the view", absf(turned - PI) < 0.05 and p.pitch < pitch_before - 0.05,
		"yaw changed %.2f rad, pitch %.2f -> %.2f" % [turned, pitch_before, p.pitch])
	_mouse(Vector2(0.0, -60.0))
	await _frames(2)

	# player settings reach the camera: inverted look reverses pitch, sensitivity scales the turn
	var settings: RefCounted = load("res://core/player_settings.gd").new("user://inputtest-settings.cfg")
	settings.invert_look = true
	settings.set_look_sensitivity(2.0)
	p.apply_settings(settings)
	pitch_before = p.pitch
	yaw_before = p.rotation.y
	_mouse(Vector2(100.0, 40.0))
	await _frames(2)
	var yaw_scaled := absf(angle_difference(yaw_before, p.rotation.y))
	_check("look settings apply (invert, sensitivity)", p.pitch > pitch_before + 0.05 and absf(yaw_scaled - 100.0 * p.MOUSE_SENSITIVITY * 2.0) < 0.01,
		"pitch %.2f -> %.2f, yaw %.3f rad" % [pitch_before, p.pitch, yaw_scaled])
	_mouse(Vector2(0.0, -40.0))
	await _frames(2)
	settings.reset()
	p.apply_settings(settings)

	# Shift+W sprints: further than walking in the same time
	start = p.global_position
	_key(KEY_SHIFT, true)
	_key(KEY_W, true)
	await _frames(60)
	_key(KEY_W, false)
	_key(KEY_SHIFT, false)
	await _frames(20)
	var sprinted := _flat(p.global_position - start).length()
	_check("Shift+W sprints", sprinted > walked * 1.15, "%.2f m sprinting against %.2f m walking" % [sprinted, walked])

	# A and D strafe in opposite directions
	var right := _flat(p.global_transform.basis.x).normalized()
	start = p.global_position
	_key(KEY_D, true)
	await _frames(30)
	_key(KEY_D, false)
	await _frames(15)
	var strafe_right := _flat(p.global_position - start).dot(right)
	start = p.global_position
	_key(KEY_A, true)
	await _frames(30)
	_key(KEY_A, false)
	await _frames(15)
	var strafe_left := _flat(p.global_position - start).dot(right)
	_check("D and A strafe right and left", strafe_right > 0.5 and strafe_left < -0.5, "%.2f m and %.2f m" % [strafe_right, strafe_left])

	# Space jumps
	var ground_y := p.global_position.y
	var peak := ground_y
	_key(KEY_SPACE, true)
	for i in 45:
		await get_tree().physics_frame
		if i == 3:
			_key(KEY_SPACE, false)
		peak = maxf(peak, p.global_position.y)
	await _frames(30)
	_check("Space jumps and the player lands again", peak - ground_y > 0.3 and p.is_on_floor(), "peak %.2f m above the ground" % (peak - ground_y))

	# Ctrl crouches (lower eye height) and stands up again
	_key(KEY_CTRL, true)
	await _frames(30)
	var crouched_eye: float = p.camera.position.y
	_key(KEY_CTRL, false)
	await _frames(30)
	_check("Ctrl crouches and releasing stands up", crouched_eye < 1.3 and p.camera.position.y > 1.5,
		"eye height %.2f m crouched, %.2f m standing" % [crouched_eye, p.camera.position.y])

	# Tab opens and closes the inventory
	if session.inventory != null:
		await _tap(KEY_TAB)
		var opened: bool = game.hud.inventory_panel != null and game.hud.inventory_panel.visible and Input.mouse_mode == Input.MOUSE_MODE_VISIBLE
		var frozen: bool = not p.input_enabled
		await _shot("03_inventory")
		await _tap(KEY_TAB)
		_check("Tab opens the inventory, frees the mouse and pauses movement input; Tab closes it",
			opened and frozen and not game.hud.inventory_panel.visible and p.input_enabled and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED)

	# Esc pauses and resumes
	await _tap(KEY_ESCAPE)
	var paused: bool = game._paused and Input.mouse_mode == Input.MOUSE_MODE_VISIBLE
	await _shot("04_pause")
	if not shots_dir.is_empty():   # screenshot of pause > Settings with throwaway values; nothing is saved
		game.hud.bind_settings(load("res://core/player_settings.gd").new("user://inputtest-settings.cfg"))
		game.hud._show_settings(true)
		await _shot("04b_settings")
		game.hud.settings_box.visible = false
		game.hud.pause_menu.visible = true
	var held := p.global_position
	_key(KEY_W, true)
	await _frames(20)
	_key(KEY_W, false)
	var moved_while_paused := _flat(p.global_position - held).length()
	await _tap(KEY_ESCAPE)
	_check("Esc pauses (no movement while paused) and Esc resumes", paused and moved_while_paused < 0.05 and not game._paused and p.input_enabled,
		"moved %.2f m while paused" % moved_while_paused)

	# E gathers from the object the player is looking at
	var target := ""
	var best := INF
	for id: String in session.entities.keys():
		var ent: Dictionary = session.entities[id]
		var kind: String = ent["def"]["kind"]
		# Something that gives an item straight away: not behind a tool requirement, not a health pickup.
		if bool(ent["alive"]) and (kind == "resource" or kind == "loot") and ent["def"].has("item_id") \
				and session.missing_requirement(id).is_empty():
			var d := p.global_position.distance_to(ent["position"])
			if d < best:
				best = d
				target = id
	if not target.is_empty() and session.inventory != null:
		var pos: Vector3 = session.entities[target]["position"]
		var away := _flat(p.global_position - pos).normalized()
		if away.length() < 0.5:
			away = Vector3(1, 0, 0)
		var stand := pos + away * 1.7
		p.global_position = Vector3(stand.x, game.world.height(stand.x, stand.z) + 0.2, stand.z)
		p.velocity = Vector3.ZERO
		p.look_towards(pos)
		await _frames(20)
		var item: String = session.entities[target]["def"]["item_id"]
		var before: int = session.inventory.count(item)
		var aimed: bool = game.target_id == target
		await _shot("05_interaction_prompt")
		await _tap(KEY_E)
		await _frames(10)
		await _shot("06_after_gather")
		var after: int = session.inventory.count(item)
		_check("E gathers from the object in front of the player", aimed and after > before, "%s: %d -> %d" % [item, before, after])
	else:
		_check("a gatherable object exists to test E", false)

	result["checks_total"] = result["checks"].size()
	finished.emit(result)
