extends Node3D
## Play scene: assembles world + session + player + HUD from a verified package and wires input to
## validated session operations. Used by play, playtest, scripted test and capture modes.

const WorldBuilder = preload("res://world/world_builder.gd")
const Session = preload("res://gameplay/session.gd")
const Player = preload("res://player/player.gd")
const Hud = preload("res://ui/hud.gd")
const SaveStore = preload("res://save/save_store.gd")

signal quit_requested(code: int)

var pkg: RefCounted
var session: RefCounted
var world: RefCounted
var player: CharacterBody3D
var hud: CanvasLayer
var saves: RefCounted            # null when persistence is disabled (playtest, capture, tests without --save-dir)
var interactive := true          # false for scripted/capture runs: no mouse capture, no menus
var target_id := ""
var load_message := ""
var _request_counter := 0
var _paused := false
var _end_shown := ""
var _attack_flash := 0.0
var settings: RefCounted = null     # player preferences; set by main.gd for play and playtest only


func setup(p_pkg: RefCounted, p_hud: CanvasLayer, save_dir: String, p_interactive: bool, quality: String) -> String:
	pkg = p_pkg
	hud = p_hud
	interactive = p_interactive
	# Graphics quality: low = no shadows or MSAA; balanced = shadows + 2x MSAA; high = longer shadows, 4x MSAA, SSAO.
	get_viewport().msaa_3d = Viewport.MSAA_DISABLED if quality == "low" else (Viewport.MSAA_4X if quality == "high" else Viewport.MSAA_2X)
	world = WorldBuilder.new()
	world.build(self, pkg, quality)
	session = Session.new()
	var err: String = session.assemble(pkg.game, pkg.manifest["release_id"], pkg.prefabs, pkg.entity_positions)
	if not err.is_empty():
		return err
	session.terrain_height_fn = world.height
	session.start()

	player = Player.new()
	player.name = "Player"
	player.movement = session.movement
	var spawn: Array = pkg.world["spawn_cm"]
	add_child(player)
	player.global_position = Vector3(float(spawn[0]), float(spawn[1]), float(spawn[2])) / 100.0 + Vector3(0, 0.2, 0)
	player.last_safe_position = player.global_position
	player.fall_floor = (world.water_level - 1.5) if world.has_water else -90.0
	player.scripted = not interactive
	if settings != null:
		player.apply_settings(settings)

	if not save_dir.is_empty():
		saves = SaveStore.new(save_dir)
		_try_load()
	session.begin()
	session.event_emitted.connect(_on_event)
	hud.bind(session)
	hud.resume_requested.connect(_resume)
	hud.save_requested.connect(func() -> void: save_game(true))
	hud.quit_requested.connect(func() -> void:
		save_game(false)
		quit_requested.emit(0))
	hud.retry_requested.connect(_retry)
	hud.craft_requested.connect(func(recipe_id: String) -> void: craft(recipe_id))
	if settings != null:
		hud.bind_settings(settings)
		hud.settings_changed.connect(func() -> void: player.apply_settings(settings))
		hud.settings_closed.connect(func() -> void:
			var save_err: String = settings.save_file()
			if not save_err.is_empty():
				hud.toast(save_err, hud.T.ERROR))
	if not load_message.is_empty():
		hud.toast(load_message, hud.T.INFORMATION)
	if interactive:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	world.sync_entities(session)
	return ""


func _exit_tree() -> void:
	if session != null:
		session.stop()
		session.dispose()


func _try_load() -> void:
	for candidate: Dictionary in saves.read_candidates():
		# Restore into a scratch session first so a rejected save cannot leave partial state behind.
		var probe: RefCounted = Session.new()
		if not probe.assemble(pkg.game, pkg.manifest["release_id"], pkg.prefabs, pkg.entity_positions).is_empty():
			return
		probe.start()
		var err: String = probe.restore(candidate)
		probe.dispose()
		if not err.is_empty():
			load_message = "Save not loaded: " + err
			continue
		session.restore(candidate)
		var ps: Variant = candidate.get("player", {})
		if typeof(ps) == TYPE_DICTIONARY:
			player.apply_state(ps)
		load_message = "Save loaded"
		return


func save_game(announce: bool) -> bool:
	if saves == null:
		if announce:
			hud.toast("Playtest sessions are not saved", hud.T.WARNING)
		return false
	var ok: bool = saves.write(session.snapshot(player.state()))
	if announce:
		hud.toast("Game saved" if ok else "Save failed: " + saves.last_error, hud.T.SUCCESS if ok else hud.T.ERROR)
	return ok


func next_request_id() -> String:
	_request_counter += 1
	return "req-%d-%d" % [Time.get_ticks_msec(), _request_counter]


func interact(entity_id: String, request_id: String = "") -> Dictionary:
	return session.op_interact(entity_id, player.global_position, request_id if not request_id.is_empty() else next_request_id())


func craft(recipe_id: String) -> Dictionary:
	var res: Dictionary = session.op_craft(recipe_id, next_request_id())
	if not res["ok"]:
		hud.toast(_reason(res["code"]), hud.T.WARNING)
	return res


func attack(entity_id: String) -> Dictionary:
	return session.op_attack(entity_id, player.global_position)


func _reason(code: String) -> String:
	match code:
		"inventory.over_capacity": return "Too heavy to carry"
		"inventory.stack_full": return "Stack is full"
		"inventory.insufficient": return "Missing ingredients"
		"interaction.out_of_range": return "Too far away"
		"gathering.depleted", "loot.empty": return "Nothing left here"
		"combat.out_of_range": return "Target is out of reach"
	return "Action unavailable (%s)" % code


func _find_target() -> String:
	if session.interaction == null:
		return ""
	var best := ""
	var best_score := -INF
	var eye: Vector3 = player.camera.global_position
	var fwd: Vector3 = player.forward()
	for id: String in session.entities.keys():
		var ent: Dictionary = session.entities[id]
		var kind: String = ent["def"]["kind"]
		if not bool(ent["alive"]) or not (kind == "resource" or kind == "loot" or kind == "npc"):
			continue
		var pos: Vector3 = ent["position"]
		if not session.interaction.in_range(player.global_position, pos):
			continue
		var to := (pos + Vector3(0, 0.6, 0) - eye)
		var facing := fwd.dot(to.normalized()) if to.length() > 0.01 else 1.0
		if facing < 0.35:
			continue
		var score := facing * 2.0 - to.length() * 0.15
		if score > best_score:
			best_score = score
			best = id
	return best


func _prompt_for(id: String) -> String:
	if id.is_empty():
		return ""
	var ent: Dictionary = session.entities[id]
	match ent["def"]["kind"]:
		"resource":
			return "E|Gather %s  (%d left)" % [session.items[ent["def"]["item_id"]]["name"], int(ent["remaining"])]
		"loot":
			return "E|Take %d %s" % [int(ent["remaining"]), session.items[ent["def"]["item_id"]]["name"]]
		"npc":
			if session.combat != null:
				return "Left click|Attack  (%d health)" % int(session.attributes.health(id))
	return ""


func _physics_process(delta: float) -> void:
	if _paused:
		return
	session.tick(delta)
	session.update_player_position(player.global_position)
	world.sync_entities(session)
	if interactive:
		target_id = _find_target()
		hud.set_prompt(_prompt_for(target_id))
	if session.failed and _end_shown != "failed":
		_show_end("failed")
	elif (session.completed or session.ended) and _end_shown.is_empty():
		save_game(false)
		_show_end("ended" if session.ended else "completed")


func _show_end(kind: String) -> void:
	_end_shown = kind
	if not interactive:
		return
	hud.show_end(kind)
	player.input_enabled = false
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _unhandled_input(event: InputEvent) -> void:
	if not interactive:
		return
	if event is InputEventKey and event.pressed and not event.echo:
		var key := (event as InputEventKey).physical_keycode
		if key == KEY_ESCAPE:
			if hud.inventory_panel != null and hud.inventory_panel.visible:
				_set_inventory(false)
			elif hud.end_panel.visible and not session.failed and not session.ended:
				_resume()
			elif not hud.end_panel.visible:
				_set_paused(not _paused)
		elif key == KEY_TAB and not _paused and not hud.end_panel.visible:
			_set_inventory(not hud.inventory_panel.visible if hud.inventory_panel != null else false)
		elif key == KEY_E and not _paused and player.input_enabled and not target_id.is_empty():
			var kind: String = session.entities[target_id]["def"]["kind"]
			if kind == "resource" or kind == "loot":
				var res := interact(target_id)
				if not res["ok"] and res["code"] != "gathering.cooldown":
					hud.toast(_reason(res["code"]), hud.T.WARNING)
		elif key == KEY_F5 and not _paused:
			save_game(true)
	elif event is InputEventMouseButton and event.pressed and (event as InputEventMouseButton).button_index == MOUSE_BUTTON_LEFT:
		if Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
			return
		if session.combat != null and not target_id.is_empty() and session.entities[target_id]["def"]["kind"] == "npc":
			var res := attack(target_id)
			if not res["ok"] and res["code"] == "combat.out_of_range":
				hud.toast("Target is out of reach", hud.T.WARNING)


func _set_inventory(open: bool) -> void:
	if hud.inventory_panel == null:
		return
	if hud.inventory_panel.visible != open:
		hud.toggle_inventory()
	player.input_enabled = not open
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if open else Input.MOUSE_MODE_CAPTURED


func _set_paused(value: bool) -> void:
	_paused = value
	player.set_physics_process(not value)
	player.input_enabled = not value
	if value:
		hud.show_pause()
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	else:
		hud.hide_overlays()
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _resume() -> void:
	_set_paused(false)
	player.input_enabled = true


func _retry() -> void:
	quit_requested.emit(-2)   # the entry point reloads the scene from the last save


func _on_event(event_name: String, _payload: Dictionary) -> void:
	if event_name == "objective.completed":
		save_game(false)
