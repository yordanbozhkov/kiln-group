extends CanvasLayer
## Player HUD: objective tracker, interaction prompt, health, inventory/crafting, toasts, pause and end
## screens. Panels for a module appear only when that module is enabled in the loaded game.

signal resume_requested
signal save_requested
signal quit_requested
signal retry_requested
signal craft_requested(recipe_id: String)
signal settings_changed
signal settings_closed
signal restart_requested          # "Play again" / "Start again": a new run, without loading the save
signal ui_clicked                 # a menu button was pressed (the play scene plays the menu sound)
signal volume_changed             # a volume slider moved (the play scene applies it to the audio buses)

const T = preload("res://ui/quanta_theme.gd")
const Firing = preload("res://ui/firing.gd")
const PackageLoader = preload("res://core/package_loader.gd")
const Credits = preload("res://core/credits.gd")
const Sound = preload("res://audio/sound.gd")
const VOLUME_ROWS := [["master", "Overall volume"], ["music", "Ambience volume"], ["sfx", "Effects volume"], ["ui", "Menu volume"]]

var session: RefCounted
var root: Control
var objective_box: VBoxContainer
var prompt_panel: PanelContainer
var prompt_label: Label
var prompt_key: PanelContainer
var health_bar: ProgressBar
var health_label: Label
var gamepad := false                # the last input came from a gamepad: legends and prompts show its buttons
var legend: VBoxContainer
var inventory_close_row: HBoxContainer
var toast_log: Array[String] = []  # every message shown this session, newest last (pause > Recent messages)
const TOAST_LOG_KEPT := 40
var messages_box: VBoxContainer
var messages_list: VBoxContainer
var reduce_flash_check: CheckBox
var scale_slider: HSlider
var scale_value: Label
var needs_bars: Dictionary = {}     # "hunger" / "warmth" -> [Label, ProgressBar], only when the game has them
var toast_box: VBoxContainer
var inventory_panel: PanelContainer
var inventory_list: VBoxContainer
var craft_list: VBoxContainer
var weight_label: Label
var pause_panel: PanelContainer
var dim: ColorRect
var end_panel: PanelContainer
var end_title: Label
var end_body: Label
var end_retry: Button
var end_continue: Button
var end_quit: Button
var pause_resume: Button
var pause_menu: VBoxContainer
var settings_box: VBoxContainer
var settings_button: Button
var settings: RefCounted
var sens_slider: HSlider
var sens_value: Label
var invert_check: CheckBox
var fov_slider: HSlider
var fov_value: Label
var loading_panel: PanelContainer
var loading_label: Label
var loading_title: Label
var loading_firing: Control
var status_label: Label
var status_chip: PanelContainer
var timer_label: Label            # countdown, only when the game has a time limit
var end_stats: Label
var end_restart: Button
var can_retry := true             # false when there is no save to retry from (playtest)
var credits_box: VBoxContainer
var credits_text: TextEdit
var credits_button: Button
var volume_sliders: Dictionary = {}   # bus name -> HSlider
var volume_values: Dictionary = {}    # bus name -> Label
var damage_flash: ColorRect
var _timer_shown := -1
var _dirty := true


func _ready() -> void:
	layer = 10
	process_mode = Node.PROCESS_MODE_ALWAYS
	root = Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.theme = T.build()
	add_child(root)
	_build_loading()


func _panel(anchor: int, min_size: Vector2, offset: Vector2) -> PanelContainer:
	var p := PanelContainer.new()
	p.custom_minimum_size = min_size
	p.set_anchors_and_offsets_preset(anchor, Control.PRESET_MODE_MINSIZE, 16)
	p.position += offset
	root.add_child(p)
	return p


func _build_loading() -> void:
	loading_panel = PanelContainer.new()
	loading_panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	loading_panel.add_theme_stylebox_override("panel", T.box(T.NIGHT_SKY, T.NIGHT_SKY, 0, 0, 48))
	var box := VBoxContainer.new()
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	box.add_theme_constant_override("separation", 16)
	loading_firing = Firing.new()
	loading_firing.ground = T.NIGHT_SKY
	loading_firing.custom_minimum_size = Vector2(120, 120)
	loading_firing.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	loading_firing.stage = "describe"
	loading_title = T.heading("Fire up a world.", 40, T.SNOW, 800)
	loading_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	loading_label = T.label("Verifying the package", 17, T.MIST)
	loading_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	loading_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	loading_label.custom_minimum_size = Vector2(560, 0)
	loading_label.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	box.add_child(loading_firing)
	box.add_child(loading_title)
	box.add_child(loading_label)
	loading_panel.add_child(box)
	root.add_child(loading_panel)


## Loading text and firing stage come from the real start-up steps in main.gd.
func set_loading(text: String, stage: String = "firing", title: String = "") -> void:
	loading_label.text = text
	loading_firing.stage = stage
	if not title.is_empty():
		loading_title.text = title


func show_fatal(title: String, detail: String) -> void:
	loading_panel.visible = true
	loading_firing.stage = "failed"
	loading_title.text = title
	loading_title.add_theme_color_override("font_color", T.ROSE)
	loading_title.add_theme_font_size_override("font_size", 28)
	loading_label.text = detail + "\n\nClose this window and return to Kiln."


func bind(p_session: RefCounted) -> void:
	session = p_session
	session.event_emitted.connect(_on_event)
	_build_game_ui()
	loading_panel.visible = false
	refresh()


func _build_game_ui() -> void:
	# Objectives (top-left)
	var obj_panel := _panel(Control.PRESET_TOP_LEFT, Vector2(320, 0), Vector2.ZERO)
	obj_panel.add_theme_stylebox_override("panel", T.box(Color(T.PANEL, 0.94), T.LINE, 16, 2, 16))
	var obj_v := VBoxContainer.new()
	obj_v.add_theme_constant_override("separation", 8)
	obj_v.add_child(T.heading(String(session.spec["title"]), 16))
	if session.time_limit_s > 0.0:
		# The game's time limit (data: session.time_limit), counted down where the quest list is.
		timer_label = T.label("", 17, T.SNOW, 700)
		obj_v.add_child(timer_label)
		_refresh_timer()
	obj_v.add_child(T.label("Quest", 12, T.HAZE, 600))
	objective_box = VBoxContainer.new()
	objective_box.add_theme_constant_override("separation", 4)
	obj_v.add_child(objective_box)
	obj_panel.add_child(obj_v)

	# Crosshair
	var cross := ColorRect.new()
	cross.color = Color(T.TEXT_PRIMARY, 0.85)
	cross.custom_minimum_size = Vector2(4, 4)
	cross.set_anchors_and_offsets_preset(Control.PRESET_CENTER, Control.PRESET_MODE_MINSIZE)
	cross.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(cross)

	# Interaction prompt (bottom centre): keycap + action, e.g. [E] Gather wood
	prompt_panel = _panel(Control.PRESET_CENTER_BOTTOM, Vector2(0, 0), Vector2(0, -96))
	prompt_panel.add_theme_stylebox_override("panel", T.box(Color(T.NIGHT_WELL, 0.94), T.LINE_CONTROL, 12, 2, 10))
	var prompt_row := HBoxContainer.new()
	prompt_row.add_theme_constant_override("separation", 10)
	prompt_key = T.keycap("E", 14)
	prompt_row.add_child(prompt_key)
	prompt_label = T.label("", 16, T.SNOW, 500)
	prompt_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	prompt_row.add_child(prompt_label)
	prompt_panel.add_child(prompt_row)
	prompt_panel.visible = false
	prompt_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	prompt_panel.grow_vertical = Control.GROW_DIRECTION_BEGIN

	# Health (bottom-left) only when something in this game can lower it: a bar nothing can move is not shown.
	if session.attributes != null and session.can_be_harmed():
		var hp := _panel(Control.PRESET_BOTTOM_LEFT, Vector2(240, 0), Vector2.ZERO)
		hp.grow_vertical = Control.GROW_DIRECTION_BEGIN
		var hv := VBoxContainer.new()
		health_label = T.label("Health", 13, T.MIST, 600)
		health_bar = ProgressBar.new()
		health_bar.show_percentage = false
		health_bar.custom_minimum_size = Vector2(0, 10)
		hv.add_child(health_label)
		hv.add_child(health_bar)
		# Survival needs (runtime 0.1.2): a bar for each need the game turns on, under health.
		if session.survival != null:
			for need: String in ["hunger", "warmth"]:
				if session.survival.call(need + "_on"):
					var nl := T.label("", 13, T.MIST, 600)
					var nb := ProgressBar.new()
					nb.show_percentage = false
					nb.max_value = 100.0
					nb.custom_minimum_size = Vector2(0, 8)
					hv.add_child(nl)
					hv.add_child(nb)
					needs_bars[need] = [nl, nb]
		hp.add_child(hv)

	# Controls hint (bottom-right): keycaps for the controls this game really has
	var hint_panel := _panel(Control.PRESET_BOTTOM_RIGHT, Vector2.ZERO, Vector2.ZERO)
	hint_panel.add_theme_stylebox_override("panel", T.box(Color(T.NIGHT_WELL, 0.86), T.LINE, 12, 2, 10))
	legend = VBoxContainer.new()
	legend.add_theme_constant_override("separation", 6)
	_fill_legend()
	hint_panel.add_child(legend)
	hint_panel.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	hint_panel.grow_vertical = Control.GROW_DIRECTION_BEGIN

	# Toasts (top centre)
	toast_box = VBoxContainer.new()
	toast_box.set_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP, Control.PRESET_MODE_MINSIZE, 16)
	toast_box.grow_horizontal = Control.GROW_DIRECTION_BOTH
	toast_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(toast_box)

	status_chip = PanelContainer.new()
	status_chip.add_theme_stylebox_override("panel", T.box(Color(T.NIGHT_WELL, 0.94), T.LINE_CONTROL, 6, 2, 6))
	status_chip.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT, Control.PRESET_MODE_MINSIZE, 16)
	status_chip.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	status_chip.mouse_filter = Control.MOUSE_FILTER_IGNORE
	status_label = T.label("", 13, T.SNOW, 500)
	status_chip.add_child(status_label)
	status_chip.visible = false
	root.add_child(status_chip)

	# A short red wash over the view when the player is hit.
	damage_flash = ColorRect.new()
	damage_flash.color = Color(T.ROSE, 0.0)
	damage_flash.set_anchors_preset(Control.PRESET_FULL_RECT)
	damage_flash.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(damage_flash)

	dim = ColorRect.new()
	dim.color = Color(T.NIGHT_WELL, 0.55)
	dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	dim.visible = false
	root.add_child(dim)
	if session.inventory != null:
		_build_inventory()
	_build_pause()
	_build_end()


func _build_inventory() -> void:
	inventory_panel = PanelContainer.new()
	inventory_panel.custom_minimum_size = Vector2(440, 360)
	inventory_panel.add_theme_stylebox_override("panel", T.box(T.PANEL, T.LINE_CONTROL, 16, 2, 20))
	inventory_panel.set_anchors_and_offsets_preset(Control.PRESET_CENTER, Control.PRESET_MODE_MINSIZE)
	inventory_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	inventory_panel.grow_vertical = Control.GROW_DIRECTION_BOTH
	inventory_panel.visible = false
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 8)
	v.add_child(T.heading("Inventory", 19))
	weight_label = T.label("", 13, T.MIST)
	v.add_child(weight_label)
	inventory_list = VBoxContainer.new()
	v.add_child(inventory_list)
	if session.crafting != null:
		v.add_child(HSeparator.new())
		v.add_child(T.heading("Crafting", 16))
		craft_list = VBoxContainer.new()
		craft_list.add_theme_constant_override("separation", 6)
		v.add_child(craft_list)
	var close_row := HBoxContainer.new()
	close_row.add_theme_constant_override("separation", 14)
	inventory_close_row = close_row
	_fill_close_row()
	v.add_child(close_row)
	inventory_panel.add_child(v)
	root.add_child(inventory_panel)


func _menu_button(text: String, primary: bool, handler: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(280, 48 if primary else 42)
	if primary:
		T.make_primary(b)
	b.pressed.connect(handler)
	b.pressed.connect(func() -> void: ui_clicked.emit())
	return b


func _build_pause() -> void:
	pause_panel = PanelContainer.new()
	pause_panel.custom_minimum_size = Vector2(340, 0)
	pause_panel.set_anchors_and_offsets_preset(Control.PRESET_CENTER, Control.PRESET_MODE_MINSIZE)
	pause_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	pause_panel.grow_vertical = Control.GROW_DIRECTION_BOTH
	pause_panel.add_theme_stylebox_override("panel", T.box(T.PANEL, T.LINE_CONTROL, 16, 2, 24))
	pause_panel.visible = false
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	v.add_child(T.heading("Paused", 30, T.SNOW, 800))
	v.add_child(T.label("%s · revision %d\nRelease %s · Kiln runtime %s" % [session.spec["title"], int(session.spec["revision"]), session.release_id, PackageLoader.RUNTIME_VERSION], 13, T.HAZE))
	pause_resume = _menu_button("Resume", true, func() -> void: resume_requested.emit())
	v.add_child(pause_resume)
	v.add_child(_menu_button("Save game", false, func() -> void: save_requested.emit()))
	settings_button = _menu_button("Settings", false, func() -> void: _show_settings(true))
	settings_button.visible = false
	v.add_child(settings_button)
	credits_button = _menu_button("Credits", false, func() -> void: _show_credits(true))
	v.add_child(credits_button)
	v.add_child(_menu_button("Recent messages", false, func() -> void: show_messages(true)))
	v.add_child(_menu_button("Save and quit to Kiln", false, func() -> void: quit_requested.emit()))
	v.add_child(T.key_hint(["Esc"], "Resume", T.HAZE))
	pause_menu = v
	var outer := VBoxContainer.new()
	outer.add_child(v)
	settings_box = _build_settings()
	settings_box.visible = false
	outer.add_child(settings_box)
	credits_box = _build_credits()
	credits_box.visible = false
	outer.add_child(credits_box)
	messages_box = VBoxContainer.new()
	messages_box.add_theme_constant_override("separation", 10)
	messages_box.add_child(T.heading("Recent messages", 30, T.SNOW, 800))
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(360, 260)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	messages_list = VBoxContainer.new()
	messages_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.add_child(messages_list)
	messages_box.add_child(scroll)
	messages_box.add_child(_menu_button("Back", true, func() -> void: show_messages(false)))
	messages_box.visible = false
	outer.add_child(messages_box)
	pause_panel.add_child(outer)
	root.add_child(pause_panel)


func _build_end() -> void:
	end_panel = PanelContainer.new()
	end_panel.custom_minimum_size = Vector2(420, 0)
	end_panel.set_anchors_and_offsets_preset(Control.PRESET_CENTER, Control.PRESET_MODE_MINSIZE)
	end_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	end_panel.grow_vertical = Control.GROW_DIRECTION_BOTH
	end_panel.add_theme_stylebox_override("panel", T.box(T.PANEL, T.LINE_CONTROL, 16, 2, 24))
	end_panel.visible = false
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	end_title = T.heading("", 30, T.SNOW, 800)
	end_body = T.label("", 15, T.MIST)
	end_body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	end_body.custom_minimum_size = Vector2(380, 0)
	end_stats = T.label("", 15, T.SNOW, 600)
	v.add_child(end_title)
	v.add_child(end_body)
	v.add_child(end_stats)
	end_continue = _menu_button("Keep exploring", false, func() -> void: resume_requested.emit())
	end_retry = _menu_button("Retry from last save", true, func() -> void: retry_requested.emit())
	end_restart = _menu_button("Play again", false, func() -> void: restart_requested.emit())
	v.add_child(end_retry)
	v.add_child(end_restart)
	v.add_child(end_continue)
	end_quit = _menu_button("Quit to Kiln", false, func() -> void: quit_requested.emit())
	v.add_child(end_quit)
	end_panel.add_child(v)
	root.add_child(end_panel)


func show_end(kind: String) -> void:
	end_panel.visible = true
	dim.visible = true
	pause_panel.visible = false
	var texts := end_texts(kind)
	end_title.text = texts["title"]
	end_body.text = texts["body"]
	end_stats.text = texts["stats"]
	end_stats.visible = not String(texts["stats"]).is_empty()
	end_restart.text = texts["restart"]
	end_restart.visible = true
	if kind == "failed":
		end_retry.visible = can_retry
		end_continue.visible = false
		(end_retry if can_retry else end_restart).grab_focus()
	else:
		end_retry.visible = false
		end_continue.visible = kind == "completed"
		end_restart.grab_focus()


static func clock_text(seconds: float) -> String:
	var whole := maxi(0, int(ceil(seconds)))
	return "%d:%02d" % [whole / 60, whole % 60]


## The words on the end panel. Only what the session recorded is shown: time taken, items taken from the world and
## optional caches found. There is no score. A fail state says what happened and what is kept.
func end_texts(kind: String) -> Dictionary:
	var stats: Dictionary = session.run_stats()
	if kind == "failed":
		var timed_out: bool = session.fail_reason == "time"
		var by_rule: bool = session.fail_reason == "rule"
		var kept := "Your progress up to the last save is kept." if can_retry else "Nothing was saved in this session."
		var by_need: bool = session.fail_reason == "defeated" and not session.fail_message.is_empty()
		var why: String = (session.time_limit_message + "\n") if timed_out else (session.fail_message + "\n") if by_rule or by_need else ""
		return {"title": "Out of time" if timed_out else "Game over" if by_rule else "You were defeated",
			"body": why + kept, "stats": "", "restart": "Start again"}
	var lines := PackedStringArray()
	if kind == "ended":
		# A rule ended the game. It is not called complete unless every objective really is.
		var done := 0
		var total: int = session.spec["objectives"].size()
		if session.objectives != null:
			for o: Dictionary in session.spec["objectives"]:
				if session.objectives.completed.has(o["id"]):
					done += 1
		lines.append("Time taken  %s" % clock_text(float(stats["seconds"])))
		lines.append("Objectives done  %d of %d" % [done, total])
		return {"title": "The game has ended",
			"body": "A rule in %s ended the game. Your save has been updated." % session.spec["title"],
			"stats": "\n".join(lines), "restart": "Play again"}
	lines.append("Time taken  %s" % clock_text(float(stats["seconds"])))
	lines.append("Items found  %d" % int(stats["items_found"]))
	if int(stats["optional_total"]) > 0:
		lines.append("Optional caches found  %d of %d" % [int(stats["optional_found"]), int(stats["optional_total"])])
	return {"title": "Quest complete",
		"body": "Every objective in %s is done. Your save has been updated.\nThe layout is the same every run. For a different layout, change the world seed in Kiln and build again." % session.spec["title"],
		"stats": "\n".join(lines), "restart": "Play again"}


func hide_overlays() -> void:
	_show_settings(false)
	_show_credits(false)
	show_messages(false)
	pause_panel.visible = false
	dim.visible = false
	end_panel.visible = false
	if inventory_panel != null:
		inventory_panel.visible = false


## The messages shown as toasts this session, newest first, so one that vanished too fast can be read again.
func show_messages(open: bool) -> void:
	if messages_box == null:
		return
	var was_open := messages_box.visible
	messages_box.visible = open
	if open:
		settings_box.visible = false
		credits_box.visible = false
		pause_menu.visible = false
		for c in messages_list.get_children():
			c.queue_free()
		if toast_log.is_empty():
			messages_list.add_child(T.label("No messages yet.", 14, T.TEXT_MUTED))
		for i in range(toast_log.size() - 1, -1, -1):
			var l := T.label(toast_log[i], 14, T.SNOW, 500)
			l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			l.custom_minimum_size = Vector2(340, 0)
			messages_list.add_child(l)
		(messages_box.get_child(messages_box.get_child_count() - 1) as Button).grab_focus()
	elif was_open:
		pause_menu.visible = true
		pause_resume.grab_focus()


## A step back in whatever menu is open (gamepad B): a sub-panel goes back to the pause menu. Returns false when the
## pause menu itself is showing, so the caller can resume.
func back() -> bool:
	if messages_box != null and messages_box.visible:
		show_messages(false)
		return true
	if settings_box != null and settings_box.visible:
		_show_settings(false)
		return true
	if credits_box != null and credits_box.visible:
		_show_credits(false)
		return true
	return false


func show_pause() -> void:
	_show_settings(false)
	_show_credits(false)
	show_messages(false)
	pause_panel.visible = true
	dim.visible = true
	pause_resume.grab_focus()


func toggle_inventory() -> bool:
	if inventory_panel == null:
		return false
	inventory_panel.visible = not inventory_panel.visible
	_dirty = true
	if inventory_panel.visible:
		_refresh_inventory()
		_focus_craft("")             # a gamepad can craft at once: D-pad to choose, A to craft, B to close
	return inventory_panel.visible


## Puts focus on a craft button: the one for `recipe_id` if it can still be pressed, else the first that can.
func _focus_craft(recipe_id: String) -> void:
	if craft_list == null or not inventory_panel.visible:
		return
	var first: Button = null
	for row in craft_list.get_children():
		if row.is_queued_for_deletion():
			continue
		for b in row.get_children():
			if b is Button and not (b as Button).disabled:
				if first == null:
					first = b
				if String(b.get_meta("recipe_id", "")) == recipe_id:
					(b as Button).grab_focus()
					return
	if first != null:
		first.grab_focus()


## Keyboard keys used in prompts and the gamepad buttons bound to the same actions (core/input_actions.gd).
const PAD_NAMES := {"E": "X", "Tab": "Y", "Esc": "Start", "Space": "A", "Ctrl": "B", "Shift": "L3"}


## Switches legends and prompts between keyboard keys and gamepad buttons. Called by the game when the device changes.
func set_gamepad(on: bool) -> void:
	if on == gamepad:
		return
	gamepad = on
	_fill_legend()
	_fill_close_row()
	var shown := (prompt_key.get_child(0) as Label).text if prompt_key != null else ""
	if prompt_panel != null and prompt_panel.visible and not shown.is_empty():
		(prompt_key.get_child(0) as Label).text = PAD_NAMES.get(shown, shown) if on else _key_for(shown)


func _key_for(pad: String) -> String:
	for k: String in PAD_NAMES.keys():
		if PAD_NAMES[k] == pad:
			return k
	return pad


## The controls this game really has, for the device in use.
func _fill_legend() -> void:
	if legend == null:
		return
	for c in legend.get_children():
		legend.remove_child(c)
		c.queue_free()
	var pad := gamepad
	legend.add_child(T.key_hint(["Left stick"] if pad else ["W", "A", "S", "D"], "Move"))
	var row2 := HBoxContainer.new()
	row2.add_theme_constant_override("separation", 14)
	row2.add_child(T.key_hint(["L3" if pad else "Shift"], "Sprint"))
	row2.add_child(T.key_hint(["A" if pad else "Space"], "Jump"))
	row2.add_child(T.key_hint(["B" if pad else "Ctrl"], "Crouch"))
	legend.add_child(row2)
	var row3 := HBoxContainer.new()
	row3.add_theme_constant_override("separation", 14)
	row3.add_child(T.key_hint(["X" if pad else "E"], "Interact"))
	if session.inventory != null:
		row3.add_child(T.key_hint(["Y" if pad else "Tab"], "Inventory" + (" and crafting" if session.crafting != null else "")))
	legend.add_child(row3)
	var row4 := HBoxContainer.new()
	row4.add_theme_constant_override("separation", 14)
	if session.combat != null:
		row4.add_child(T.key_hint(["RT" if pad else "Left click"], "Attack"))
	if not pad:
		row4.add_child(T.key_hint(["F5"], "Save"))     # a gamepad saves from the pause menu
	row4.add_child(T.key_hint(["Start" if pad else "Esc"], "Pause"))
	legend.add_child(row4)


func _fill_close_row() -> void:
	if inventory_close_row == null:
		return
	for c in inventory_close_row.get_children():
		inventory_close_row.remove_child(c)
		c.queue_free()
	if gamepad:
		inventory_close_row.add_child(T.key_hint(["A"], "Craft"))
		inventory_close_row.add_child(T.key_hint(["B"], "Close"))
	else:
		inventory_close_row.add_child(T.key_hint(["Tab"], "Close"))
		inventory_close_row.add_child(T.key_hint(["Esc"], "Close"))


## `text` is "KEY|action", e.g. "E|Gather Wood  (3 left)". The key is shown as a keycap.
func set_prompt(text: String) -> void:
	prompt_panel.visible = not text.is_empty()
	if text.is_empty():
		return
	var parts := text.split("|", true, 1)
	var key := parts[0] if parts.size() == 2 else "E"
	if gamepad:
		key = PAD_NAMES.get(key, key)
	var action := parts[1] if parts.size() == 2 else text
	(prompt_key.get_child(0) as Label).text = key
	prompt_label.text = action


func set_status(text: String) -> void:
	if status_label != null:
		status_label.text = text
		status_chip.visible = not text.is_empty()


## Toasts: success (meadow) and danger (rose) are solid with night-sky text; everything else is a panel.
func toast(message: String, color: Color = T.TEXT_PRIMARY) -> void:
	toast_log.append(message)
	if toast_log.size() > TOAST_LOG_KEPT:
		toast_log = toast_log.slice(toast_log.size() - TOAST_LOG_KEPT)
	if toast_box == null:
		return
	var p := PanelContainer.new()
	var solid := color == T.MEADOW or color == T.ROSE
	if solid:
		p.add_theme_stylebox_override("panel", T.box(color, color, 10, 2, 10))
		p.add_child(T.label(message, 15, T.NIGHT_SKY, 600))
	else:
		p.add_theme_stylebox_override("panel", T.box(Color(T.PANEL_RAISED, 0.97), T.LINE_CONTROL, 10, 2, 10))
		p.add_child(T.label(message, 15, color if color != T.TEXT_PRIMARY else T.SNOW, 600))
	p.mouse_filter = Control.MOUSE_FILTER_IGNORE
	toast_box.add_child(p)
	while toast_box.get_child_count() > 4:
		toast_box.get_child(0).free()
	# Connecting to the panel's own method lets the engine drop the connection if the panel is freed first.
	get_tree().create_timer(3.5, true, false, true).timeout.connect(p.queue_free)


func _on_event(event_name: String, payload: Dictionary) -> void:
	_dirty = true
	match event_name:
		"item.collected":
			toast("+%d %s" % [int(payload["quantity"]), session.items[payload["item_id"]]["name"]])
		"objective.completed":
			for o: Dictionary in session.spec["objectives"]:
				if o["id"] == payload["objective_id"]:
					toast("Objective complete: " + String(o["label"]), T.SUCCESS)
		"notify":
			toast(String(payload["message"]), T.INFORMATION)
		"player.damaged":
			toast("-%d health" % int(payload["amount"]), T.ERROR)
		"player.healed":
			toast("+%d health" % int(round(float(payload["amount"]))), T.SUCCESS)
		"player.ate":
			toast("+%d food" % int(round(float(payload["amount"]))), T.SUCCESS)
		"needs.low":
			toast("You are getting hungry. Find something to eat." if payload.get("need", "") == "hunger"
				else "You are getting cold. Stand by a fire to warm up.", T.WARNING)
		"timer.warning":
			toast("%s left" % clock_text(float(payload["seconds_left"])), T.WARNING)
		"entity.destroyed":
			if payload.get("cause", "") == "defeated":
				toast("Hostile defeated", T.SUCCESS)


func _process(delta: float) -> void:
	if damage_flash != null and damage_flash.color.a > 0.0:
		damage_flash.color.a = maxf(0.0, damage_flash.color.a - delta * 0.9)
	if session != null and timer_label != null:
		_refresh_timer()
	if session != null and not needs_bars.is_empty():
		_refresh_needs()
	if session != null and _dirty:
		_dirty = false
		refresh()


## Called by the play scene when the player is hit.
func flash_damage() -> void:
	if damage_flash != null:
		damage_flash.color.a = 0.1 if reduces_flash() else 0.32


## The player asked for softer flashes (pause > Settings).
func reduces_flash() -> bool:
	return settings != null and bool(settings.reduce_flash)


func timer_text() -> String:
	return "%s  %s" % [session.time_limit_label, clock_text(session.time_left())]


func _refresh_timer() -> void:
	var left := int(ceil(session.time_left()))
	if left == _timer_shown:
		return
	_timer_shown = left
	timer_label.text = timer_text()
	timer_label.add_theme_color_override("font_color", T.WARNING if left <= int(session.time_warning_at()) else T.SNOW)


func refresh() -> void:
	if objective_box == null:
		return
	for c in objective_box.get_children():
		c.queue_free()
	var active_id: String = session.objectives.active().get("id", "") if session.objectives != null else ""
	for o: Dictionary in session.spec["objectives"]:
		var done: bool = session.objectives.completed.has(o["id"])
		var active: bool = o["id"] == active_id
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 10)
		# Quest box: meadow and ticked when done, fire outline on the active step.
		var tick := PanelContainer.new()
		tick.custom_minimum_size = Vector2(18, 18)
		tick.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		tick.add_theme_stylebox_override("panel", T.box(T.MEADOW if done else Color(0, 0, 0, 0), T.MEADOW if done else (T.FIRE if active else T.HAZE), 4, 2, 0))
		if done:
			var mark := T.label("✓", 12, T.NIGHT_SKY, 700)
			mark.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			mark.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
			tick.add_child(mark)
		row.add_child(tick)
		var text := String(o["label"])
		if int(o["quantity"]) > 1:
			text += "  %d/%d" % [session.objectives.progress(o), int(o["quantity"])]
		var l := T.label(text, 14, T.HAZE if done else (T.SNOW if active else T.MIST), 600 if active else 400)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.custom_minimum_size = Vector2(260, 0)
		row.add_child(l)
		objective_box.add_child(row)
	if health_bar != null:
		health_bar.max_value = session.attributes.max_health("player")
		health_bar.value = session.attributes.health("player")
		health_label.text = "Health %d / %d" % [int(health_bar.value), int(health_bar.max_value)]
	_refresh_needs()
	if inventory_panel != null and inventory_panel.visible:
		_refresh_inventory()


## The food and warmth bars move every frame, so they are kept up to date outside refresh().
func _refresh_needs() -> void:
	for need: String in needs_bars.keys():
		var value: float = session.survival.get(need)
		var near: bool = need == "warmth" and session.survival.near_fire and value < 100.0
		needs_bars[need][0].text = "%s %d%s" % ["Food" if need == "hunger" else "Warmth", int(ceil(value)), "  (warming up)" if near else ""]
		needs_bars[need][1].value = value


func _refresh_inventory() -> void:
	for c in inventory_list.get_children():
		c.queue_free()
	weight_label.text = "Carrying %.1f of %.0f kg" % [session.inventory.weight_kg(), session.inventory.capacity_kg()]
	if session.inventory.counts.is_empty():
		inventory_list.add_child(T.label("Nothing carried yet.", 14, T.TEXT_MUTED))
	for item_id: String in session.inventory.counts.keys():
		var def: Dictionary = session.items[item_id]
		inventory_list.add_child(T.label("%s  x%d" % [def["name"], session.inventory.count(item_id)], 14))
	if craft_list == null:
		return
	var focused := get_viewport().gui_get_focus_owner() if is_inside_tree() else null
	var keep := String(focused.get_meta("recipe_id", "")) if focused != null and craft_list.is_ancestor_of(focused) else ""
	for c in craft_list.get_children():
		c.queue_free()
	if session.spec["recipes"].is_empty():
		craft_list.add_child(T.label("This game defines no recipes.", 14, T.TEXT_MUTED))
	for r: Dictionary in session.spec["recipes"]:
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 8)
		var needs: Array[String] = []
		for inp: Dictionary in r["inputs"]:
			needs.append("%d %s (have %d)" % [int(inp["quantity"]), session.items[inp["item_id"]]["name"], session.inventory.count(inp["item_id"])])
		var l := T.label("%s x%d\n%s" % [session.items[r["output"]["item_id"]]["name"], int(r["output"]["quantity"]), ", ".join(needs)], 13)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		row.add_child(l)
		var b := Button.new()
		b.text = "Craft"
		b.custom_minimum_size = Vector2(84, 36)
		var can: bool = session.crafting.can_craft(r["id"])
		b.disabled = not can
		b.tooltip_text = "" if can else "Missing ingredients"
		if can:
			T.make_primary(b)
		var rid: String = r["id"]
		b.set_meta("recipe_id", rid)
		b.pressed.connect(func() -> void: craft_requested.emit(rid))
		row.add_child(b)
		craft_list.add_child(row)
	if not keep.is_empty():
		_focus_craft.call_deferred(keep)     # crafting rebuilt the list: focus stays on the same recipe


# ---------------------------------------------------------------- player settings (pause > Settings)

## Called by the game for interactive play only; until then the Settings button stays hidden.
func bind_settings(p_settings: RefCounted) -> void:
	settings = p_settings
	settings_button.visible = true
	_sync_settings()


func _build_settings() -> VBoxContainer:
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	v.add_child(T.heading("Settings", 30, T.SNOW, 800))
	v.add_child(T.label("Saved on this computer for every Kiln game.", 13, T.HAZE))

	var sens_row := HBoxContainer.new()
	var sens_name := T.label("Look sensitivity", 15, T.SNOW, 500)
	sens_name.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sens_value = T.label("", 15, T.MIST, 500)
	sens_row.add_child(sens_name)
	sens_row.add_child(sens_value)
	v.add_child(sens_row)
	sens_slider = HSlider.new()
	sens_slider.min_value = 0.25
	sens_slider.max_value = 3.0
	sens_slider.step = 0.05
	sens_slider.custom_minimum_size = Vector2(280, 24)
	sens_slider.accessibility_name = "Look sensitivity"
	sens_slider.value_changed.connect(func(value: float) -> void:
		if settings == null:
			return
		settings.set_look_sensitivity(value)
		_sync_labels()
		settings_changed.emit())
	v.add_child(sens_slider)

	invert_check = CheckBox.new()
	invert_check.text = "Invert look (mouse up looks down)"
	invert_check.toggled.connect(func(on: bool) -> void:
		if settings == null:
			return
		settings.invert_look = on
		settings_changed.emit())
	v.add_child(invert_check)

	var fov_row := HBoxContainer.new()
	var fov_name := T.label("Field of view", 15, T.SNOW, 500)
	fov_name.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	fov_value = T.label("", 15, T.MIST, 500)
	fov_row.add_child(fov_name)
	fov_row.add_child(fov_value)
	v.add_child(fov_row)
	fov_slider = HSlider.new()
	fov_slider.min_value = 60
	fov_slider.max_value = 100
	fov_slider.step = 1
	fov_slider.custom_minimum_size = Vector2(280, 24)
	fov_slider.accessibility_name = "Field of view"
	fov_slider.value_changed.connect(func(value: float) -> void:
		if settings == null:
			return
		settings.set_fov(value)
		_sync_labels()
		settings_changed.emit())
	v.add_child(fov_slider)

	reduce_flash_check = CheckBox.new()
	reduce_flash_check.text = "Reduce flashing (softer hit and damage flashes)"
	reduce_flash_check.toggled.connect(func(on: bool) -> void:
		if settings == null:
			return
		settings.reduce_flash = on
		settings_changed.emit())
	v.add_child(reduce_flash_check)

	var scale_row := HBoxContainer.new()
	var scale_name := T.label("Interface size", 15, T.SNOW, 500)
	scale_name.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scale_value = T.label("", 15, T.MIST, 500)
	scale_row.add_child(scale_name)
	scale_row.add_child(scale_value)
	v.add_child(scale_row)
	scale_slider = HSlider.new()
	scale_slider.min_value = 80
	scale_slider.max_value = 150
	scale_slider.step = 10
	scale_slider.custom_minimum_size = Vector2(280, 24)
	scale_slider.accessibility_name = "Interface size"
	scale_slider.value_changed.connect(func(value: float) -> void:
		if settings == null:
			return
		settings.set_ui_scale(value / 100.0)
		_sync_labels()
		settings_changed.emit())
	v.add_child(scale_slider)

	# Sound: one slider per audio bus. The sounds are simple generated tones and noise (audio/sound.gd).
	for row: Array in VOLUME_ROWS:
		var bus: String = row[0]
		var line := HBoxContainer.new()
		line.add_theme_constant_override("separation", 8)
		var bus_name := T.label(String(row[1]), 15, T.SNOW, 500)
		bus_name.custom_minimum_size = Vector2(140, 0)
		var slider := HSlider.new()
		slider.min_value = 0
		slider.max_value = 100
		slider.step = 5
		slider.custom_minimum_size = Vector2(110, 24)
		slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		slider.accessibility_name = String(row[1])
		var shown := T.label("", 15, T.MIST, 500)
		shown.custom_minimum_size = Vector2(44, 0)
		shown.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		slider.value_changed.connect(func(value: float) -> void:
			if settings == null:
				return
			settings.set_volume(bus, value / 100.0)
			_sync_labels()
			volume_changed.emit())
		line.add_child(bus_name)
		line.add_child(slider)
		line.add_child(shown)
		v.add_child(line)
		volume_sliders[bus] = slider
		volume_values[bus] = shown

	v.add_child(_menu_button("Reset to defaults", false, func() -> void:
		if settings == null:
			return
		settings.reset()
		_sync_settings()
		settings_changed.emit()
		volume_changed.emit()))
	v.add_child(_menu_button("Back", true, func() -> void: _show_settings(false)))
	return v


func _show_settings(open: bool) -> void:
	if settings_box == null:
		return
	var was_open := settings_box.visible
	settings_box.visible = open
	pause_menu.visible = not open
	if open:
		_sync_settings()
		sens_slider.grab_focus()
	elif was_open:
		settings_closed.emit()
		if pause_panel.visible:
			settings_button.grab_focus()


func _sync_settings() -> void:
	if settings == null:
		return
	sens_slider.set_value_no_signal(settings.look_sensitivity)
	invert_check.set_pressed_no_signal(settings.invert_look)
	fov_slider.set_value_no_signal(settings.fov)
	reduce_flash_check.set_pressed_no_signal(settings.reduce_flash)
	scale_slider.set_value_no_signal(roundf(settings.ui_scale * 100.0))
	for bus: String in volume_sliders.keys():
		(volume_sliders[bus] as HSlider).set_value_no_signal(roundf(settings.volume(bus) * 100.0))
	_sync_labels()


func _sync_labels() -> void:
	sens_value.text = "%.2f×" % settings.look_sensitivity
	fov_value.text = "%d°" % int(round(settings.fov))
	scale_value.text = "%d%%" % int(round(settings.ui_scale * 100.0))
	for bus: String in volume_values.keys():
		(volume_values[bus] as Label).text = "%d%%" % int(round(settings.volume(bus) * 100.0))


# ---------------------------------------------------------------- credits (pause > Credits)

## What the Credits screen shows: one line about the sounds, then the engine's own licence text, which is the same
## text `--mode=licences` writes to a file.
static func credits_content() -> String:
	return Sound.CREDIT + "\n\n" + Credits.licence_text()


func _build_credits() -> VBoxContainer:
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	v.add_child(T.heading("Credits", 30, T.SNOW, 800))
	v.add_child(T.label("Kiln games run on the Godot Engine. Its licence and the licences of the parts it includes:", 13, T.HAZE))
	credits_text = TextEdit.new()
	credits_text.editable = false
	credits_text.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
	credits_text.custom_minimum_size = Vector2(560, 380)
	credits_text.accessibility_name = "Credits and licences"
	v.add_child(credits_text)
	v.add_child(_menu_button("Back", true, func() -> void: _show_credits(false)))
	return v


func _show_credits(open: bool) -> void:
	if credits_box == null:
		return
	var was_open := credits_box.visible
	credits_box.visible = open
	if open:
		settings_box.visible = false
		pause_menu.visible = false
		if credits_text.text.is_empty():
			credits_text.text = credits_content()    # built on first use: it is long
		credits_text.grab_focus()
	elif was_open:
		pause_menu.visible = true
		if pause_panel.visible:
			credits_button.grab_focus()

