extends CanvasLayer
## Player HUD: objective tracker, interaction prompt, health, inventory/crafting, toasts, pause and end
## screens. Panels for a module appear only when that module is enabled in the loaded game.

signal resume_requested
signal save_requested
signal quit_requested
signal retry_requested
signal craft_requested(recipe_id: String)

const T = preload("res://ui/quanta_theme.gd")

var session: RefCounted
var root: Control
var objective_box: VBoxContainer
var prompt_panel: PanelContainer
var prompt_label: Label
var health_bar: ProgressBar
var health_label: Label
var toast_box: VBoxContainer
var inventory_panel: PanelContainer
var inventory_list: VBoxContainer
var craft_list: VBoxContainer
var weight_label: Label
var pause_panel: PanelContainer
var end_panel: PanelContainer
var end_title: Label
var end_body: Label
var end_retry: Button
var end_continue: Button
var end_quit: Button
var pause_resume: Button
var loading_panel: PanelContainer
var loading_label: Label
var status_label: Label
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
	loading_panel.add_theme_stylebox_override("panel", T.box(T.BACKGROUND, T.BACKGROUND, 0, 0, 48))
	var box := VBoxContainer.new()
	box.alignment = BoxContainer.ALIGNMENT_CENTER
	box.add_theme_constant_override("separation", 12)
	var title := T.label("Quanta", 40)
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	loading_label = T.label("Verifying package", 16, T.TEXT_SECONDARY)
	loading_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(title)
	box.add_child(loading_label)
	loading_panel.add_child(box)
	root.add_child(loading_panel)


func set_loading(text: String) -> void:
	loading_label.text = text


func show_fatal(title: String, detail: String) -> void:
	loading_panel.visible = true
	loading_label.text = title + "\n\n" + detail + "\n\nClose this window and return to Quanta."
	loading_label.add_theme_color_override("font_color", T.ERROR)


func bind(p_session: RefCounted) -> void:
	session = p_session
	session.event_emitted.connect(_on_event)
	_build_game_ui()
	loading_panel.visible = false
	refresh()


func _build_game_ui() -> void:
	# Objectives (top-left)
	var obj_panel := _panel(Control.PRESET_TOP_LEFT, Vector2(300, 0), Vector2.ZERO)
	var obj_v := VBoxContainer.new()
	obj_v.add_theme_constant_override("separation", 6)
	obj_v.add_child(T.label(String(session.spec["title"]), 18))
	obj_v.add_child(T.label("OBJECTIVES", 11, T.TEXT_MUTED))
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

	# Interaction prompt (bottom centre)
	prompt_panel = _panel(Control.PRESET_CENTER_BOTTOM, Vector2(0, 0), Vector2(0, -90))
	prompt_label = T.label("", 16)
	prompt_panel.add_child(prompt_label)
	prompt_panel.visible = false
	prompt_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH

	# Health (bottom-left) only when the attributes module is enabled
	if session.attributes != null:
		var hp := _panel(Control.PRESET_BOTTOM_LEFT, Vector2(240, 0), Vector2.ZERO)
		var hv := VBoxContainer.new()
		health_label = T.label("Health", 12, T.TEXT_SECONDARY)
		health_bar = ProgressBar.new()
		health_bar.show_percentage = false
		health_bar.custom_minimum_size = Vector2(0, 10)
		hv.add_child(health_label)
		hv.add_child(health_bar)
		hp.add_child(hv)

	# Controls hint (bottom-right)
	var hints := "WASD move   Shift sprint   Space jump   Ctrl crouch\nE interact"
	if session.inventory != null:
		hints += "   Tab inventory" + (" and crafting" if session.crafting != null else "")
	if session.combat != null:
		hints += "   Left click attack"
	hints += "   Esc pause"
	var hint_panel := _panel(Control.PRESET_BOTTOM_RIGHT, Vector2.ZERO, Vector2.ZERO)
	var hint_label := T.label(hints, 12, T.TEXT_SECONDARY)
	hint_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	hint_panel.add_child(hint_label)
	hint_panel.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	hint_panel.grow_vertical = Control.GROW_DIRECTION_BEGIN

	# Toasts (top centre)
	toast_box = VBoxContainer.new()
	toast_box.set_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP, Control.PRESET_MODE_MINSIZE, 16)
	toast_box.grow_horizontal = Control.GROW_DIRECTION_BOTH
	toast_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(toast_box)

	status_label = T.label("", 11, T.TEXT_MUTED)
	status_label.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT, Control.PRESET_MODE_MINSIZE, 16)
	status_label.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	root.add_child(status_label)

	if session.inventory != null:
		_build_inventory()
	_build_pause()
	_build_end()


func _build_inventory() -> void:
	inventory_panel = PanelContainer.new()
	inventory_panel.custom_minimum_size = Vector2(420, 360)
	inventory_panel.set_anchors_and_offsets_preset(Control.PRESET_CENTER, Control.PRESET_MODE_MINSIZE)
	inventory_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	inventory_panel.grow_vertical = Control.GROW_DIRECTION_BOTH
	inventory_panel.visible = false
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 8)
	v.add_child(T.label("Inventory", 18))
	weight_label = T.label("", 12, T.TEXT_SECONDARY)
	v.add_child(weight_label)
	inventory_list = VBoxContainer.new()
	v.add_child(inventory_list)
	if session.crafting != null:
		v.add_child(HSeparator.new())
		v.add_child(T.label("Crafting", 18))
		craft_list = VBoxContainer.new()
		craft_list.add_theme_constant_override("separation", 6)
		v.add_child(craft_list)
	v.add_child(T.label("Tab or Esc to close", 11, T.TEXT_MUTED))
	inventory_panel.add_child(v)
	root.add_child(inventory_panel)


func _menu_button(text: String, primary: bool, handler: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(260, 44 if primary else 36)
	if primary:
		T.make_primary(b)
	b.pressed.connect(handler)
	return b


func _build_pause() -> void:
	pause_panel = PanelContainer.new()
	pause_panel.custom_minimum_size = Vector2(340, 0)
	pause_panel.set_anchors_and_offsets_preset(Control.PRESET_CENTER, Control.PRESET_MODE_MINSIZE)
	pause_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	pause_panel.grow_vertical = Control.GROW_DIRECTION_BOTH
	pause_panel.add_theme_stylebox_override("panel", T.box(T.SURFACE, T.BORDER, 16, 1, 24))
	pause_panel.visible = false
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	v.add_child(T.label("Paused", 22))
	v.add_child(T.label("%s  revision %d\nRelease %s  runtime 0.1.0" % [session.spec["title"], int(session.spec["revision"]), session.release_id], 12, T.TEXT_MUTED))
	pause_resume = _menu_button("Resume", true, func() -> void: resume_requested.emit())
	v.add_child(pause_resume)
	v.add_child(_menu_button("Save game", false, func() -> void: save_requested.emit()))
	v.add_child(_menu_button("Save and quit to Quanta", false, func() -> void: quit_requested.emit()))
	pause_panel.add_child(v)
	root.add_child(pause_panel)


func _build_end() -> void:
	end_panel = PanelContainer.new()
	end_panel.custom_minimum_size = Vector2(420, 0)
	end_panel.set_anchors_and_offsets_preset(Control.PRESET_CENTER, Control.PRESET_MODE_MINSIZE)
	end_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	end_panel.grow_vertical = Control.GROW_DIRECTION_BOTH
	end_panel.add_theme_stylebox_override("panel", T.box(T.SURFACE, T.BORDER, 16, 1, 24))
	end_panel.visible = false
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	end_title = T.label("", 22)
	end_body = T.label("", 14, T.TEXT_SECONDARY)
	end_body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	v.add_child(end_title)
	v.add_child(end_body)
	end_continue = _menu_button("Keep exploring", false, func() -> void: resume_requested.emit())
	end_retry = _menu_button("Retry from last save", true, func() -> void: retry_requested.emit())
	v.add_child(end_retry)
	v.add_child(end_continue)
	end_quit = _menu_button("Quit to Quanta", false, func() -> void: quit_requested.emit())
	v.add_child(end_quit)
	end_panel.add_child(v)
	root.add_child(end_panel)


func show_end(kind: String) -> void:
	end_panel.visible = true
	pause_panel.visible = false
	if kind == "failed":
		end_title.text = "You were defeated"
		end_body.text = "Your progress up to the last save is kept."
		end_retry.visible = true
		end_continue.visible = false
		end_retry.grab_focus()
	else:
		end_title.text = "Objectives complete"
		end_body.text = "Every objective in %s is done. Your save has been updated." % session.spec["title"]
		end_retry.visible = false
		end_continue.visible = kind == "completed"
		(end_continue if end_continue.visible else end_quit).grab_focus()


func hide_overlays() -> void:
	pause_panel.visible = false
	end_panel.visible = false
	if inventory_panel != null:
		inventory_panel.visible = false


func show_pause() -> void:
	pause_panel.visible = true
	pause_resume.grab_focus()


func toggle_inventory() -> bool:
	if inventory_panel == null:
		return false
	inventory_panel.visible = not inventory_panel.visible
	_dirty = true
	return inventory_panel.visible


func set_prompt(text: String) -> void:
	prompt_panel.visible = not text.is_empty()
	prompt_label.text = text


func set_status(text: String) -> void:
	if status_label != null:
		status_label.text = text


func toast(message: String, color: Color = T.TEXT_PRIMARY) -> void:
	if toast_box == null:
		return
	var p := PanelContainer.new()
	p.add_theme_stylebox_override("panel", T.box(Color(T.SURFACE_ELEVATED, 0.96), T.BORDER, 10, 1, 10))
	p.add_child(T.label(message, 14, color))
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
		"entity.destroyed":
			if payload.get("cause", "") == "defeated":
				toast("Hostile defeated", T.SUCCESS)


func _process(_delta: float) -> void:
	if session != null and _dirty:
		_dirty = false
		refresh()


func refresh() -> void:
	if objective_box == null:
		return
	for c in objective_box.get_children():
		c.queue_free()
	var active_id: String = session.objectives.active().get("id", "") if session.objectives != null else ""
	for o: Dictionary in session.spec["objectives"]:
		var done: bool = session.objectives.completed.has(o["id"])
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 8)
		var state := "Done" if done else ("Now" if o["id"] == active_id else "Next")
		var tag := T.label(state, 11, T.SUCCESS if done else (T.ACCENT if o["id"] == active_id else T.TEXT_MUTED))
		tag.custom_minimum_size = Vector2(34, 0)
		row.add_child(tag)
		var text := String(o["label"])
		if int(o["quantity"]) > 1:
			text += "  %d/%d" % [session.objectives.progress(o), int(o["quantity"])]
		row.add_child(T.label(text, 14, T.TEXT_MUTED if done else (T.TEXT_PRIMARY if o["id"] == active_id else T.TEXT_SECONDARY)))
		objective_box.add_child(row)
	if health_bar != null:
		health_bar.max_value = session.attributes.max_health("player")
		health_bar.value = session.attributes.health("player")
		health_label.text = "Health %d / %d" % [int(health_bar.value), int(health_bar.max_value)]
	if inventory_panel != null and inventory_panel.visible:
		_refresh_inventory()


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
		b.pressed.connect(func() -> void: craft_requested.emit(rid))
		row.add_child(b)
		craft_list.add_child(row)
