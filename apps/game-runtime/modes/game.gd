extends Node3D
## Play scene: assembles world + session + player + HUD from a verified package and wires input to
## validated session operations. Used by play, playtest, scripted test and capture modes.

const WorldBuilder = preload("res://world/world_builder.gd")
const Session = preload("res://gameplay/session.gd")
const Player = preload("res://player/player.gd")
const Hud = preload("res://ui/hud.gd")
const SaveStore = preload("res://save/save_store.gd")
const InputActions = preload("res://core/input_actions.gd")

const NPC_RADIUS_M := 0.45         # obstacle probe reach ahead of a moving NPC
const EYE_LINE_M := 1.2            # height of the sight line between an NPC and the player
const TARGET_HEIGHTS: Array[float] = [0.6, 1.1, 0.25]   # points on a target tested for a clear view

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
var _exploring := false            # "Keep exploring" after the last objective: the world keeps running
var _attack_flash := 0.0
var _attack_down := false          # the attack action is held (a trigger reports many events while held)
var autosave_seconds := 60.0   # a var so the scene tests can shorten it
var _since_autosave := 0.0
var _write_rotates_backup := true  # false while save.json holds a save that was refused on load
var settings: RefCounted = null     # player preferences; set by main.gd for play and playtest only
var sound: Node = null              # audio/sound.gd; set by main.gd for play and playtest where there is an audio device
var skip_load := false              # true for "Play again" / "Start again": begin a new run instead of loading the save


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
	session.line_of_sight_fn = _npc_sees
	session.move_blocked_fn = _npc_blocked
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
		_apply_view_settings()

	if not save_dir.is_empty():
		saves = SaveStore.new(save_dir)
		if not skip_load:
			_try_load()
	session.begin()
	session.event_emitted.connect(_on_event)
	hud.bind(session)
	hud.resume_requested.connect(_resume)
	hud.save_requested.connect(func() -> void: save_game(true))
	hud.quit_requested.connect(func() -> void:
		save_game(false)   # refused while the session is failed: the last good save stays in place
		quit_requested.emit(0))
	hud.retry_requested.connect(_retry)
	hud.restart_requested.connect(func() -> void: quit_requested.emit(-3))   # the entry point starts a new run
	hud.can_retry = saves != null and saves.exists()
	if sound != null:
		player.stepped.connect(sound.footstep)
		hud.ui_clicked.connect(sound.play_ui)
		hud.volume_changed.connect(func() -> void: sound.apply_settings(settings))
	hud.craft_requested.connect(func(recipe_id: String) -> void: craft(recipe_id))
	if settings != null:
		hud.bind_settings(settings)
		hud.settings_changed.connect(func() -> void:
			player.apply_settings(settings)
			_apply_view_settings())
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


func _notification(what: int) -> void:
	# Closing the window keeps progress, unless the player was defeated (then the last good save is kept).
	if what == NOTIFICATION_WM_CLOSE_REQUEST and session != null and player != null:
		save_game(false)
	# Switching to another window pauses the game, so nothing attacks or runs out while the player is away.
	elif what == NOTIFICATION_APPLICATION_FOCUS_OUT and interactive and hud != null and player != null and not _paused \
			and (_end_shown.is_empty() or _exploring) and not (hud.inventory_panel != null and hud.inventory_panel.visible):
		_set_paused(true)


func _exit_tree() -> void:
	if session != null:
		session.stop()
		session.dispose()


func _try_load() -> void:
	var candidates: Array[Dictionary] = saves.read_candidates()
	var sources: Array[String] = saves.last_sources.duplicate()
	# A save.json that exists but cannot be used (unreadable, or taken after a defeat) must not push the last good
	# save out of save.json.bak on the next write: that write replaces it instead.
	_write_rotates_backup = not saves.primary_exists() or (not sources.is_empty() and sources[0] == "primary")
	for index in candidates.size():
		var candidate: Dictionary = candidates[index]
		# Restore into a scratch session first so a rejected save cannot leave partial state behind.
		var probe: RefCounted = Session.new()
		if not probe.assemble(pkg.game, pkg.manifest["release_id"], pkg.prefabs, pkg.entity_positions).is_empty():
			return
		probe.start()
		var err: String = probe.restore(candidate)
		probe.dispose()
		if not err.is_empty():
			load_message = "Save not loaded: " + err
			if sources[index] == "primary":
				_write_rotates_backup = false
			continue
		session.restore(candidate)
		var ps: Variant = candidate.get("player", {})
		# After a republish the world may have moved: the player starts at the spawn point with their progress.
		if typeof(ps) == TYPE_DICTIONARY and not session.carry_over:
			player.apply_state(ps)
		if session.carry_over:
			load_message = "Progress carried over from the previous version"
		else:
			load_message = "Save loaded" if sources[index] == "primary" else "Last good save loaded"
		return


## A quiet save every autosave_seconds of play (paused time and end panels do not count), so a crash or a power
## cut loses at most a minute.
func _autosave_tick(delta: float) -> void:
	if saves == null:
		return
	_since_autosave += delta
	if _since_autosave >= autosave_seconds:
		_since_autosave = 0.0
		save_game(false)


func save_game(announce: bool) -> bool:
	if saves == null:
		if announce:
			hud.toast("Playtest sessions are not saved", hud.T.WARNING)
		return false
	if not session.can_save():
		# Never write a defeated state: it would replace the last good save and lock the game on the defeat screen.
		if announce:
			hud.toast("Progress after a defeat is not saved", hud.T.WARNING)
		return false
	var ok: bool = saves.write(session.snapshot(player.state()), _write_rotates_backup)
	if ok:
		_write_rotates_backup = true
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
		"heal.full_health": return "You are at full health"
		"food.not_hungry": return "You are not hungry yet"
		"use.already_done": return "Already done"
		"inventory.over_capacity": return "Too heavy to carry"
		"inventory.stack_full": return "Stack is full"
		"inventory.insufficient": return "Missing ingredients"
		"interaction.out_of_range": return "Too far away"
		"gathering.depleted", "loot.empty": return "Nothing left here"
		"combat.out_of_range": return "Target is out of reach"
	return "Action unavailable (%s)" % code


## The entity the player is aiming at: in interaction range, roughly in front of the camera and not hidden behind
## anything solid. The keyboard, the gamepad and the scripted Kiln Check player all act only through this.
func find_target() -> String:
	if session.interaction == null:
		return ""
	var best := ""
	var best_score := -INF
	var eye: Vector3 = player.camera.global_position
	var fwd: Vector3 = player.forward()
	for id: String in session.entities.keys():
		var ent: Dictionary = session.entities[id]
		var kind: String = ent["def"]["kind"]
		var usable: bool = kind == "marker" and ent["def"].has("use") and not bool(ent.get("used", false))
		if not bool(ent["alive"]) or not (kind == "resource" or kind == "loot" or kind == "npc" or usable):
			continue
		var pos: Vector3 = ent["position"]
		if not session.interaction.in_range(player.global_position, pos):
			continue
		var to := (pos + Vector3(0, 0.6, 0) - eye)
		var facing := fwd.dot(to.normalized()) if to.length() > 0.01 else 1.0
		if facing < 0.35:
			continue
		var score := facing * 2.0 - to.length() * 0.15
		if score > best_score and _visible_from(eye, id, pos):
			best_score = score
			best = id
	return best


## True when at least one point on the entity can be seen from `eye` (its own body does not count).
func _visible_from(eye: Vector3, id: String, pos: Vector3) -> bool:
	var space := get_world_3d().direct_space_state
	var exclude: Array[RID] = [player.get_rid()]
	var body: StaticBody3D = world.entity_bodies.get(id)
	if body != null:
		exclude.append(body.get_rid())
	for h: float in TARGET_HEIGHTS:
		var q := PhysicsRayQueryParameters3D.create(eye, pos + Vector3(0, h, 0), 0xFFFFFFFF, exclude)
		if space.intersect_ray(q).is_empty():
			return true
	return false


## Interacts with what the player is aiming at, exactly as the interact key does.
func interact_with_target() -> Dictionary:
	var id := find_target()
	if id.is_empty():
		return {"ok": false, "code": "interaction.no_target"}
	var kind: String = session.entities[id]["def"]["kind"]
	if kind != "resource" and kind != "loot" and kind != "marker":
		return {"ok": false, "code": "interaction.not_interactable", "target_id": id}
	var res := interact(id)
	res["target_id"] = id
	return res


## What to tell the player when an interaction is refused. A missing tool is named: "You need a pry bar".
func refusal_text(res: Dictionary) -> String:
	if res.get("code", "") == "interaction.requires_item":
		return "You need " + session.item_phrase(String(res.get("item_id", "")))
	return _reason(String(res.get("code", "")))


## Attacks what the player is aiming at, exactly as the attack button does.
func attack_target() -> Dictionary:
	var id := find_target()
	if session.combat == null or id.is_empty() or session.entities[id]["def"]["kind"] != "npc":
		return {"ok": false, "code": "combat.no_target"}
	var res := attack(id)
	res["target_id"] = id
	return res


## Session query: can NPC `entity_id` at `from` see the player at `to`? Terrain and solid objects block the view.
func _npc_sees(from: Vector3, to: Vector3, entity_id: String) -> bool:
	var exclude: Array[RID] = [player.get_rid()]
	var body: StaticBody3D = world.entity_bodies.get(entity_id)
	if body != null:
		exclude.append(body.get_rid())
	var q := PhysicsRayQueryParameters3D.create(from + Vector3(0, EYE_LINE_M, 0), to + Vector3(0, EYE_LINE_M, 0), 0xFFFFFFFF, exclude)
	return get_world_3d().direct_space_state.intersect_ray(q).is_empty()


## Session query: would NPC `entity_id` walk into a solid prop, building or entity going from `from` to `to`?
## Two short rays (knee and chest height) along the step, reaching NPC_RADIUS_M further; the ground is ignored.
func _npc_blocked(from: Vector3, to: Vector3, entity_id: String) -> bool:
	var flat := Vector3(to.x - from.x, 0.0, to.z - from.z)
	if flat.length_squared() < 0.000001:
		return false
	var ahead := flat + flat.normalized() * NPC_RADIUS_M
	var end_ground := world.height(from.x + ahead.x, from.z + ahead.z) as float
	var exclude: Array[RID] = [player.get_rid()]
	if world.terrain_body != null:
		exclude.append(world.terrain_body.get_rid())
	var body: StaticBody3D = world.entity_bodies.get(entity_id)
	if body != null:
		exclude.append(body.get_rid())
	var space := get_world_3d().direct_space_state
	for h: float in [0.45, 1.1]:
		var a := Vector3(from.x, from.y + h, from.z)
		var b := Vector3(from.x + ahead.x, end_ground + h, from.z + ahead.z)
		if not space.intersect_ray(PhysicsRayQueryParameters3D.create(a, b, 0xFFFFFFFF, exclude)).is_empty():
			return true
	return false


## Interface size scales menus and the HUD (the 2D layer), never the 3D view; reduce-flash softens hit flashes.
func _apply_view_settings() -> void:
	if settings == null:
		return
	world.reduce_flash = bool(settings.reduce_flash)
	if interactive and is_inside_tree():
		get_window().content_scale_factor = float(settings.ui_scale)


func _menu_open() -> bool:
	return _paused or (hud.inventory_panel != null and hud.inventory_panel.visible)


func _prompt_for(id: String) -> String:
	if id.is_empty():
		return ""
	var ent: Dictionary = session.entities[id]
	# The requirement is part of the prompt, so the player sees what is needed before trying.
	var missing: String = session.missing_requirement(id)
	var needs := "" if missing.is_empty() else "  (needs %s)" % session.item_phrase(missing)
	match ent["def"]["kind"]:
		"resource":
			return "E|Gather %s  (%d left)%s" % [session.items[ent["def"]["item_id"]]["name"], int(ent["remaining"]), needs]
		"loot":
			if ent["def"].has("food"):
				return "E|Eat  (+%d food)" % int(ent["def"]["food"])
			if ent["def"].has("heal"):
				return "E|Use first aid kit  (+%d health)" % int(ent["def"]["heal"])
			return "E|Take %d %s%s" % [int(ent["remaining"]), session.items[ent["def"]["item_id"]]["name"], needs]
		"marker":
			if ent["def"].has("use"):
				return "E|%s%s" % [String(ent["def"]["use"]["label"]), needs]
		"npc":
			if session.combat != null:
				return "Left click|Attack  (%d health)" % int(session.attributes.health(id))
	return ""


func _physics_process(delta: float) -> void:
	# The pause menu and the inventory both stop the game: no hostile attacks while the player is crafting.
	# Once an end panel is up the session no longer advances either.
	if _menu_open() or (interactive and not _end_shown.is_empty() and not _exploring):
		return
	session.tick(delta)
	_autosave_tick(delta)
	session.update_player_position(player.global_position)
	world.sync_entities(session)
	if interactive:
		target_id = find_target()
		hud.set_prompt(_prompt_for(target_id))
	if session.failed and _end_shown != "failed":
		_show_end("failed")
	elif (session.completed or session.ended) and _end_shown.is_empty():
		save_game(false)
		_show_end("ended" if session.ended else "completed")


func _show_end(kind: String) -> void:
	_end_shown = kind
	_exploring = false
	if not interactive:
		return
	hud.can_retry = saves != null and saves.exists()   # worked out now: an autosave or "Start again" may have changed it
	hud.show_end(kind)
	player.input_enabled = false
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _input(event: InputEvent) -> void:
	# Legends follow the device last used; a slight stick drift does not count.
	if not interactive:
		return
	if event is InputEventJoypadButton or (event is InputEventJoypadMotion and absf((event as InputEventJoypadMotion).axis_value) > 0.5):
		hud.set_gamepad(true)
	elif event is InputEventKey or event is InputEventMouseButton:
		hud.set_gamepad(false)


func _unhandled_input(event: InputEvent) -> void:
	if not interactive:
		return
	# Named actions (core/input_actions.gd) serve keyboard, mouse and gamepad alike.
	if event.is_action(InputActions.ATTACK):
		var down := event.is_action_pressed(InputActions.ATTACK)
		var fresh := down and not _attack_down
		_attack_down = down
		if fresh:
			_attack_pressed(event)
		return
	if event.is_action_pressed(InputActions.PAUSE):
		if hud.inventory_panel != null and hud.inventory_panel.visible:
			_set_inventory(false)
		elif hud.end_panel.visible and not session.failed and not session.ended:
			_resume()
		elif not hud.end_panel.visible:
			if not (_paused and hud.back()):    # Esc in Settings, Credits or Recent messages goes back a step first
				_set_paused(not _paused)
	elif event is InputEventJoypadButton and (event as InputEventJoypadButton).button_index == JOY_BUTTON_B \
			and event.is_pressed() and not event.is_echo() and _menu_open():
		# Gamepad B backs out: closes the inventory, steps back in a pause sub-menu, then resumes.
		if hud.inventory_panel != null and hud.inventory_panel.visible:
			_set_inventory(false)
		elif not hud.back() and not hud.end_panel.visible:
			_resume()
	elif event.is_action_pressed(InputActions.INVENTORY) and not _paused and not hud.end_panel.visible:
		_set_inventory(not hud.inventory_panel.visible if hud.inventory_panel != null else false)
	elif event.is_action_pressed(InputActions.INTERACT) and not _paused and player.input_enabled:
		var res := interact_with_target()
		if not res["ok"] and res["code"] not in ["gathering.cooldown", "interaction.no_target", "interaction.not_interactable"]:
			hud.toast(refusal_text(res), hud.T.WARNING)
			_play("deny")
	elif event.is_action_pressed(InputActions.SAVE) and not _paused:
		save_game(true)


func _attack_pressed(event: InputEvent) -> void:
	if _menu_open() or not player.input_enabled or (not _end_shown.is_empty() and not _exploring):
		return
	if event is InputEventMouseButton and Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
		return
	var res := attack_target()
	if not res["ok"] and res["code"] == "combat.out_of_range":
		hud.toast("Target is out of reach", hud.T.WARNING)


func _set_inventory(open: bool) -> void:
	if hud.inventory_panel == null:
		return
	if hud.inventory_panel.visible != open:
		hud.toggle_inventory()
	player.input_enabled = not open
	player.set_physics_process(not open)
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
	if _end_shown == "completed":
		_exploring = true             # "Keep exploring": hostiles, prompts and markers carry on
	_set_paused(false)
	player.input_enabled = true


func _retry() -> void:
	quit_requested.emit(-2)   # the entry point reloads the scene from the last save


func _play(sound_name: String) -> void:
	if sound != null:
		sound.play(sound_name)


func _on_event(event_name: String, payload: Dictionary) -> void:
	match event_name:
		"objective.completed":
			save_game(false)
			_play("objective")
		"item.collected":
			_play("craft" if String(payload.get("source", "")).begins_with("recipe:") else "pickup")
		"combat.hit":
			world.flash_entity(String(payload["entity_id"]), session.clock)
			_play("hit")
		"player.damaged":
			hud.flash_damage()
			_play("hurt")
		"player.healed", "player.ate":
			_play("heal")
		"needs.low":
			_play("warn")
		"entity.used":
			_play("use")
		"npc.windup":
			_play("alert")
		"timer.warning":
			_play("warn")
		"session.completed":
			_play("win")
		"player.died", "session.timed_out", "session.failed":
			_play("fail")
