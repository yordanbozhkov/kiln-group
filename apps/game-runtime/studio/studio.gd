extends Node
## Kiln Studio, the native editor (--mode=edit).
##
## Edits one project through the local platform API. The editor never writes project files itself: every
## committed change is a typed authoring command sent with the revision it was based on, validated by the
## server and stored as a new immutable revision. Undo and redo are server-side history operations.
## The scene is always built from a verified draft package by the same WorldBuilder the player uses.

const T = preload("res://ui/quanta_theme.gd")
const PackageLoader = preload("res://core/package_loader.gd")
const WorldBuilder = preload("res://world/world_builder.gd")
const Game = preload("res://modes/game.gd")
const Hud = preload("res://ui/hud.gd")

const TOP_H := 52.0
const LEFT_W := 240.0
const RIGHT_W := 300.0
const BOTTOM_H := 148.0
const TOOLS := ["select", "move", "rotate", "scale"]
const TOOL_KEYS := {KEY_Q: "select", KEY_W: "move", KEY_E: "rotate", KEY_R: "scale"}
const TOOL_HINTS := {
	"select": "Select (Q): click an object",
	"move": "Move (W): drag the object along the ground, or drag the X or Z handle to move along one axis",
	"rotate": "Rotate (E): drag left or right to turn the selected object",
	"scale": "Scale (R): drag up or down to resize the selected object",
}

var args: Dictionary = {}

# connection
var _api := ""
var _token := ""
var _project_id := ""
var _drafts := ""
var _session_tag := ""
var _request_n := 0
var _busy := false

# project state (server truth)
var spec: Dictionary = {}
var revision := 0
var history: Dictionary = {}
var project_name := ""
var catalogue: Array = []

# scene
var pkg: RefCounted
var world: RefCounted
var world_holder: Node3D
var cam: Camera3D
var selection_ring: MeshInstance3D
var selected := ""
var tool := "select"
var _cam_yaw := 0.0
var _cam_pitch := -0.5
var _cam_speed := 14.0
var _looking := false
var _dragging := false
var _drag_start := Vector2.ZERO
var _drag_origin: Dictionary = {}
var _drag_axis := ""              # "x" or "z" while dragging an axis handle; "" for a free ground drag
var _drag_ground0 := Vector3.ZERO
var axis_handles: Node3D
var _placing := false             # the next click in the view places the chosen catalogue asset
var place_click_button: Button
var _pending := false            # inspector or drag preview differs from the saved revision

# play-in-editor
var _game: Node3D
var _hud: CanvasLayer

# ui
var ui: CanvasLayer
var ui_root: Control
var status_label: Label
var crumb_label: Label
var undo_button: Button
var redo_button: Button
var tool_buttons: Dictionary = {}
var scene_tree: Tree
var asset_list: ItemList
var place_kind: OptionButton
var place_item: OptionButton
var place_quantity: SpinBox
var place_button: Button
var insp_title: Label
var insp_meta: Label
var insp_fields: Dictionary = {}
var insp_apply: Button
var insp_revert: Button
var insp_delete: Button
var insp_empty: Label
var insp_form: VBoxContainer
var diag_list: ItemList
var hint_label: Label
var director_panel: PanelContainer
var director_input: LineEdit
var director_body: VBoxContainer
var conflict_dialog: ConfirmationDialog
var _director_proposal: Dictionary = {}
var _syncing_fields := false

var selftest: Dictionary = {}


# ---- lifecycle --------------------------------------------------------------------------------------
func _ready() -> void:
	get_window().title = "Kiln Studio"
	_api = String(args.get("api", ""))
	_project_id = String(args.get("project", ""))
	_drafts = String(args.get("drafts", "")).replace("\\", "/")
	_token = OS.get_environment("QUANTA_TOKEN")
	_session_tag = "%x%x" % [Time.get_ticks_usec(), randi()]
	_build_camera()
	_build_ui()
	var problem := _check_args()
	if not problem.is_empty():
		_fatal(problem)
		_status_line({"state": "error", "code": "args.editor"})
		if args.has("selftest"):
			_finish_selftest(false, problem)
		return
	_set_status("Loading project", T.INFORMATION)
	await get_tree().process_frame
	if not _load_package(String(args.get("package", ""))):
		_fatal("The draft package was rejected: %s (%s)" % [pkg.error_message, pkg.error_code])
		_status_line({"state": "rejected", "code": pkg.error_code, "message": pkg.error_message})
		if args.has("selftest"):
			_finish_selftest(false, pkg.error_message)
		return
	var res := await _call(HTTPClient.METHOD_GET, "/projects/" + _project_id)
	if not res["ok"]:
		_fatal("Could not load the project from the local Kiln API: %s" % _message(res))
		_status_line({"state": "error", "code": "api.unreachable"})
		if args.has("selftest"):
			_finish_selftest(false, _message(res))
		return
	_adopt_project(res["data"])
	var assets := await _call(HTTPClient.METHOD_GET, "/assets")
	if assets["ok"]:
		catalogue = assets["data"].get("assets", [])
	_fill_assets()
	_fill_scene_tree()
	_focus_spawn()
	_show_inspector()
	_set_saved()
	_status_line({"state": "ready", "mode": "edit", "project": _project_id, "revision": revision})
	if args.has("selftest"):
		await _run_selftest()


func _check_args() -> String:
	# The editor only ever talks to the loopback API it was started by.
	if not (_api.begins_with("http://127.0.0.1:") and _api.substr(17).is_valid_int()):
		return "Open the editor from Kiln (project > Playtest > Open Kiln Studio)."
	if _token.length() < 32 or _project_id.is_empty() or _drafts.is_empty():
		return "Open the editor from Kiln (project > Playtest > Open Kiln Studio)."
	return ""


func _status_line(payload: Dictionary) -> void:
	payload["quanta"] = "runtime"
	print(JSON.stringify(payload))


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST:
		_status_line({"state": "exiting", "code": 0})


# ---- API --------------------------------------------------------------------------------------------
## JSON numbers arrive as floats. Whole values go back as integers so integer fields stay integers.
static func _ints(v: Variant) -> Variant:
	match typeof(v):
		TYPE_FLOAT:
			return int(v) if v == floorf(v) and absf(v) < 9.0e15 else v
		TYPE_ARRAY:
			var out: Array = []
			for x: Variant in v:
				out.append(_ints(x))
			return out
		TYPE_DICTIONARY:
			var d: Dictionary = {}
			for k: Variant in v:
				d[k] = _ints(v[k])
			return d
	return v


func _call(method: int, path: String, body: Variant = null) -> Dictionary:
	var http := HTTPRequest.new()
	http.timeout = 90.0
	add_child(http)
	var headers := PackedStringArray(["Authorization: Bearer " + _token, "Accept: application/json"])
	var payload := ""
	if method != HTTPClient.METHOD_GET:
		_request_n += 1
		headers.append("Content-Type: application/json")
		headers.append("Idempotency-Key: studio-%s-%d" % [_session_tag, _request_n])
		payload = JSON.stringify(_ints(body if body != null else {}))
	if http.request(_api + path, headers, method, payload) != OK:
		http.queue_free()
		return {"ok": false, "status": 0, "data": {"code": "network.offline", "message": "The local Kiln API is not reachable"}}
	var res: Array = await http.request_completed
	http.queue_free()
	var parser := JSON.new()
	var data: Variant = {}
	if parser.parse((res[3] as PackedByteArray).get_string_from_utf8()) == OK and typeof(parser.data) == TYPE_DICTIONARY:
		data = parser.data
	if res[0] != HTTPRequest.RESULT_SUCCESS:
		data = {"code": "network.offline", "message": "The local Kiln API is not reachable"}
	return {"ok": res[0] == HTTPRequest.RESULT_SUCCESS and int(res[1]) >= 200 and int(res[1]) < 300, "status": int(res[1]), "data": data}


func _message(res: Dictionary) -> String:
	return String(res["data"].get("message", "Request failed (%d)" % res["status"]))


func _adopt_project(data: Dictionary) -> void:
	spec = data["spec"]
	revision = int(data["current_revision"])
	history = data.get("history", {})
	project_name = String(data.get("name", spec.get("title", "")))
	crumb_label.text = "Projects  /  %s" % project_name
	_refresh_history_buttons()


## Sends one revision-creating request. On success adopts the returned revision and syncs the scene.
func _mutate(path: String, body: Dictionary, what: String) -> bool:
	if _busy:
		return false
	_busy = true
	_set_status("Saving", T.INFORMATION)
	body["expected_revision"] = revision
	body["idempotency_key"] = "studio-%s-%d" % [_session_tag, _request_n + 1]
	var res := await _call(HTTPClient.METHOD_POST, path, body)
	_busy = false
	if res["ok"]:
		var before := spec
		spec = res["data"]["spec"]
		revision = int(res["data"]["revision"])
		history = res["data"].get("history", {})
		_refresh_history_buttons()
		_pending = false
		await _sync_scene(before)
		_set_saved()
		_log("Revision %d saved: %s" % [revision, what], T.SUCCESS)
		return true
	if String(res["data"].get("code", "")) == "revision.conflict":
		conflict_dialog.popup_centered()
	_revert_preview()
	_set_status("Not saved", T.ERROR)
	_log("Not saved: %s" % _message(res), T.ERROR)
	for d: Variant in res["data"].get("details", {}).get("diagnostics", []):
		if typeof(d) == TYPE_DICTIONARY and d.get("severity", "") == "error" and String(d.get("message", "")) != _message(res):
			_log("  %s" % d["message"], T.ERROR)
	return false


func _command(command: String, parameters: Dictionary, what: String) -> bool:
	return await _mutate("/projects/%s/commands" % _project_id,
		{"command": command, "command_version": 1, "project_id": _project_id, "parameters": parameters}, what)


func _reload_latest() -> void:
	var res := await _call(HTTPClient.METHOD_GET, "/projects/" + _project_id)
	if not res["ok"]:
		_log("Could not reload: %s" % _message(res), T.ERROR)
		return
	_adopt_project(res["data"])
	await _rebuild_from_draft()
	_set_saved()
	_log("Reloaded the latest revision (%d)" % revision, T.INFORMATION)


# ---- scene ------------------------------------------------------------------------------------------
func _load_package(dir_path: String) -> bool:
	pkg = PackageLoader.new()
	if not pkg.load_package(dir_path):
		return false
	if world_holder != null:
		world_holder.queue_free()
	world_holder = Node3D.new()
	world_holder.name = "EditorWorld"
	add_child(world_holder)
	world = WorldBuilder.new()
	world.build(world_holder, pkg, "balanced")
	selection_ring = null
	axis_handles = null
	return true


func _rebuild_from_draft() -> bool:
	var res := await _call(HTTPClient.METHOD_POST, "/projects/%s/draft" % _project_id, {})
	if not res["ok"]:
		_log("Could not compile the draft: %s" % _message(res), T.ERROR)
		return false
	var ref := String(res["data"].get("package_ref", ""))
	if ref.length() != 64 or RegEx.create_from_string("^[0-9a-f]{64}$").search(ref) == null:   # a folder name under the drafts directory
		_log("The API returned an invalid package reference", T.ERROR)
		return false
	if not _load_package(_drafts.path_join(ref)):
		_log("The recompiled package was rejected: %s" % pkg.error_message, T.ERROR)
		return false
	_fill_scene_tree()
	if not _entity(selected).is_empty():
		_select(selected)
	else:
		_select("")
	return true


func _entity(id: String) -> Dictionary:
	for e: Dictionary in spec.get("entities", []):
		if e["id"] == id:
			return e
	return {}


func _world_position(e: Dictionary) -> Vector3:
	var p: Array = e["position"]
	return Vector3(float(p[0]), world.height(float(p[0]), float(p[2])) + float(p[1]), float(p[2]))


func _apply_entity_to_node(e: Dictionary) -> void:
	var node: Node3D = world.entity_nodes.get(e["id"])
	if node == null:
		return
	node.position = _world_position(e)
	var r: Array = e["rotation_deg"]
	var s: Array = e["scale"]
	node.rotation_degrees = Vector3(float(r[0]), float(r[1]), float(r[2]))
	node.scale = Vector3(float(s[0]), float(s[1]), float(s[2]))


## After a new revision: update transforms in place when only they changed, otherwise rebuild from a fresh draft.
func _sync_scene(before: Dictionary) -> void:
	var structural := JSON.stringify(before.get("world", {})) != JSON.stringify(spec["world"])
	var old_shape: Dictionary = {}
	for e: Dictionary in before.get("entities", []):
		old_shape[e["id"]] = "%s|%s" % [e["asset_id"], e["kind"]]
	if old_shape.size() != spec["entities"].size():
		structural = true
	for e: Dictionary in spec["entities"]:
		if old_shape.get(e["id"], "") != "%s|%s" % [e["asset_id"], e["kind"]]:
			structural = true
	if structural:
		await _rebuild_from_draft()
		return
	for e: Dictionary in spec["entities"]:
		_apply_entity_to_node(e)
	_fill_scene_tree()
	_show_inspector()
	_update_ring()


func _revert_preview() -> void:
	_pending = false
	_dragging = false
	if not selected.is_empty() and not _entity(selected).is_empty():
		_apply_entity_to_node(_entity(selected))
	_show_inspector()
	_update_ring()


func _select(id: String) -> void:
	if _pending:
		_revert_preview()
	selected = id if not _entity(id).is_empty() else ""
	_show_inspector()
	_update_ring()
	var item := scene_tree.get_root().get_first_child() if scene_tree.get_root() != null else null
	while item != null:
		var child := item.get_first_child()
		while child != null:
			if child.get_metadata(0) == selected and not selected.is_empty():
				scene_tree.set_block_signals(true)
				child.select(0)
				scene_tree.scroll_to_item(child)
				scene_tree.set_block_signals(false)
			elif child.is_selected(0):
				child.deselect(0)
			child = child.get_next()
		item = item.get_next()


func _footprint(e: Dictionary) -> float:
	var fp: Variant = pkg.prefabs.get(e["asset_id"], {}).get("footprint_m", 1.0)
	var r := maxf(float(fp[0]), float(fp[1])) / 2.0 if typeof(fp) == TYPE_ARRAY else float(fp)
	return maxf(r, 0.4)


func _update_ring() -> void:
	var node: Node3D = world.entity_nodes.get(selected) if world != null and not selected.is_empty() else null
	_update_handles(node)
	if node == null:
		if selection_ring != null:
			selection_ring.visible = false
		return
	if selection_ring == null:
		selection_ring = MeshInstance3D.new()
		selection_ring.name = "Selection"
		var torus := TorusMesh.new()
		torus.inner_radius = 0.92
		torus.outer_radius = 1.0
		torus.rings = 48
		torus.ring_segments = 6
		selection_ring.mesh = torus
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mat.albedo_color = T.ACCENT
		mat.no_depth_test = true
		selection_ring.material_override = mat
		selection_ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		world_holder.add_child(selection_ring)
	var radius := _footprint(_entity(selected)) * maxf(node.scale.x, node.scale.z) + 0.35
	selection_ring.visible = true
	selection_ring.position = node.position + Vector3(0, 0.08, 0)
	selection_ring.scale = Vector3(radius, radius * 0.5, radius)


## X and Z move handles on the selection (Move tool only). They keep a constant size on screen.
func _make_handles() -> void:
	axis_handles = Node3D.new()
	axis_handles.name = "AxisHandles"
	for axis: String in ["x", "z"]:
		var color: Color = T.FIRE if axis == "x" else T.SEA
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mat.albedo_color = color
		mat.no_depth_test = true
		mat.render_priority = 2
		var holder := Node3D.new()
		holder.name = axis
		var arm := MeshInstance3D.new()
		var cyl := CylinderMesh.new()
		cyl.top_radius = 0.04
		cyl.bottom_radius = 0.04
		cyl.height = 1.0
		arm.mesh = cyl
		arm.position = Vector3(0, 0.5, 0)
		var tip := MeshInstance3D.new()
		var cone := CylinderMesh.new()
		cone.top_radius = 0.0
		cone.bottom_radius = 0.12
		cone.height = 0.3
		tip.mesh = cone
		tip.position = Vector3(0, 1.15, 0)
		for mi: MeshInstance3D in [arm, tip]:
			mi.material_override = mat
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			holder.add_child(mi)
		var lab := Label3D.new()
		lab.text = axis.to_upper()
		lab.position = Vector3(0, 1.5, 0)
		lab.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		lab.no_depth_test = true
		lab.modulate = color
		lab.outline_modulate = T.NIGHT_WELL
		lab.outline_size = 10
		lab.font_size = 56
		lab.pixel_size = 0.006
		lab.font = T.font(false, 700)
		holder.add_child(lab)
		# The meshes point up (+Y); turn the holder so they point along +X or +Z.
		holder.rotation_degrees = Vector3(0, 0, -90) if axis == "x" else Vector3(90, 0, 0)
		axis_handles.add_child(holder)
	world_holder.add_child(axis_handles)


func _update_handles(node: Node3D) -> void:
	if node == null or tool != "move" or _game != null:
		if axis_handles != null:
			axis_handles.visible = false
		return
	if axis_handles == null:
		_make_handles()
	axis_handles.visible = true
	axis_handles.position = node.position + Vector3(0, 0.15, 0)
	var s := clampf(cam.global_position.distance_to(node.position) * 0.16, 0.8, 20.0)
	axis_handles.scale = Vector3(s, s, s)


## The axis handle under the cursor ("x", "z" or ""), within 12 px of its drawn length.
func _axis_under(screen: Vector2) -> String:
	if axis_handles == null or not axis_handles.visible:
		return ""
	var best := ""
	var best_d := 12.0
	for axis: String in ["x", "z"]:
		var a := axis_handles.position
		var b := a + (Vector3.RIGHT if axis == "x" else Vector3.BACK) * 1.6 * axis_handles.scale.x
		if cam.is_position_behind(a) or cam.is_position_behind(b):
			continue
		var d := Geometry2D.get_closest_point_to_segment(screen, cam.unproject_position(a), cam.unproject_position(b)).distance_to(screen)
		if d < best_d:
			best_d = d
			best = axis
	return best


## Ground position for an axis drag: the original position moved by the ground delta along one axis only.
func _axis_constrained(origin: Dictionary, g0: Vector3, g: Vector3, axis: String) -> Vector3:
	var p := Vector3(float(origin["position"][0]), 0.0, float(origin["position"][2]))
	if axis == "x":
		p.x += g.x - g0.x
	else:
		p.z += g.z - g0.z
	return p


# ---- camera and picking -----------------------------------------------------------------------------
func _build_camera() -> void:
	cam = Camera3D.new()
	cam.name = "EditorCamera"
	cam.fov = 65.0
	cam.near = 0.1
	cam.far = 900.0
	add_child(cam)
	cam.make_current()


func _apply_camera() -> void:
	cam.rotation = Vector3(_cam_pitch, _cam_yaw, 0.0)


func _focus_on(point: Vector3, distance: float) -> void:
	_cam_pitch = -0.55
	_apply_camera()
	cam.position = point - cam.global_transform.basis.z * -distance
	cam.position.y = maxf(cam.position.y, world.height(cam.position.x, cam.position.z) + 1.5)


func _focus_spawn() -> void:
	var s: Array = pkg.world["spawn_cm"]
	_cam_yaw = 0.6
	_focus_on(Vector3(float(s[0]), float(s[1]), float(s[2])) / 100.0, 26.0)


func _focus_selected() -> void:
	var node: Node3D = world.entity_nodes.get(selected) if not selected.is_empty() else null
	if node != null:
		_focus_on(node.position, 7.0 + _footprint(_entity(selected)) * 3.0)


func _over_viewport(pos: Vector2) -> bool:
	var size := get_viewport().get_visible_rect().size
	return pos.x > LEFT_W and pos.x < size.x - RIGHT_W and pos.y > TOP_H and pos.y < size.y - BOTTOM_H \
		and not (director_panel.visible and director_panel.get_global_rect().has_point(pos))


## Nearest entity whose bounding sphere the view ray passes through.
func _pick(screen: Vector2) -> String:
	var origin := cam.project_ray_origin(screen)
	var dir := cam.project_ray_normal(screen)
	var best := ""
	var best_t := INF
	for id: String in world.entity_nodes.keys():
		var node: Node3D = world.entity_nodes[id]
		var mi := node.get_node_or_null("Mesh") as MeshInstance3D
		var box: AABB = mi.mesh.get_aabb() if mi != null and mi.mesh != null else AABB(Vector3(-0.5, 0, -0.5), Vector3.ONE)
		var centre := node.position + node.basis * box.get_center()
		var radius := maxf(box.size.length() * 0.5 * node.scale.x * 0.75, 0.5)
		var t := (centre - origin).dot(dir)
		if t <= 0.0:
			continue
		if (origin + dir * t).distance_to(centre) <= radius and t < best_t:
			best_t = t
			best = id
	return best


## Where the view ray meets the terrain heightfield (march, then bisect). Returns null when it never does.
func _ground_under(screen: Vector2) -> Variant:
	var origin := cam.project_ray_origin(screen)
	var dir := cam.project_ray_normal(screen)
	var half: float = world.size / 2.0
	var prev := 0.0
	var t := 0.5
	while t < 600.0:
		var p := origin + dir * t
		if absf(p.x) <= half and absf(p.z) <= half and p.y <= world.height(p.x, p.z):
			var lo := prev
			var hi := t
			for i in 18:
				var mid := (lo + hi) * 0.5
				var q := origin + dir * mid
				if q.y <= world.height(q.x, q.z):
					hi = mid
				else:
					lo = mid
			return origin + dir * hi
		prev = t
		t += 0.5
	return null


func _process(delta: float) -> void:
	if _game != null or world == null:
		return
	if _looking:
		var move := Vector3.ZERO
		if Input.is_physical_key_pressed(KEY_W): move.z -= 1.0
		if Input.is_physical_key_pressed(KEY_S): move.z += 1.0
		if Input.is_physical_key_pressed(KEY_A): move.x -= 1.0
		if Input.is_physical_key_pressed(KEY_D): move.x += 1.0
		if Input.is_physical_key_pressed(KEY_E): move.y += 1.0
		if Input.is_physical_key_pressed(KEY_Q): move.y -= 1.0
		if move != Vector3.ZERO:
			var boost := 2.5 if Input.is_physical_key_pressed(KEY_SHIFT) else 1.0
			cam.position += (cam.global_transform.basis * move.normalized()) * _cam_speed * boost * delta
			var half: float = world.size / 2.0 + 40.0
			cam.position.x = clampf(cam.position.x, -half, half)
			cam.position.z = clampf(cam.position.z, -half, half)
			cam.position.y = clampf(cam.position.y, world.height(cam.position.x, cam.position.z) + 0.6, 260.0)


func _unhandled_input(event: InputEvent) -> void:
	if _game != null or world == null or spec.is_empty():
		return
	if event is InputEventMouseButton:
		var mb := event as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_RIGHT:
			_looking = mb.pressed and _over_viewport(mb.position)
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED if _looking else Input.MOUSE_MODE_VISIBLE
		elif mb.button_index == MOUSE_BUTTON_WHEEL_UP and _over_viewport(mb.position):
			if _looking:
				_cam_speed = minf(_cam_speed * 1.2, 80.0)
			else:
				cam.position -= cam.global_transform.basis.z * 2.5
		elif mb.button_index == MOUSE_BUTTON_WHEEL_DOWN and _over_viewport(mb.position):
			if _looking:
				_cam_speed = maxf(_cam_speed / 1.2, 2.0)
			else:
				cam.position += cam.global_transform.basis.z * 2.5
		elif mb.button_index == MOUSE_BUTTON_LEFT and not _looking:
			if mb.pressed and _over_viewport(mb.position):
				get_viewport().gui_release_focus()
				if _placing:
					_set_placing(false)
					_place_asset(mb.position)
					get_viewport().set_input_as_handled()
					return
				var axis := _axis_under(mb.position) if tool == "move" and not selected.is_empty() and not _busy else ""
				if not axis.is_empty():
					var g: Variant = _ground_under(mb.position)
					if g != null:
						_dragging = true
						_drag_axis = axis
						_drag_ground0 = g
						_drag_start = mb.position
						_drag_origin = _entity(selected).duplicate(true)
						return
				var hit := _pick(mb.position)
				if hit != selected:
					_select(hit)
				if tool != "select" and not selected.is_empty() and hit == selected and not _busy:
					_dragging = true
					_drag_axis = ""
					_drag_start = mb.position
					_drag_origin = _entity(selected).duplicate(true)
			elif not mb.pressed and _dragging:
				_dragging = false
				if _pending:
					_commit_selected("%s %s" % [{"move": "Moved", "rotate": "Rotated", "scale": "Scaled"}[tool], selected])
	elif event is InputEventMouseMotion:
		var mm := event as InputEventMouseMotion
		if _looking:
			_cam_yaw -= mm.relative.x * 0.0032
			_cam_pitch = clampf(_cam_pitch - mm.relative.y * 0.0032, -1.5, 1.5)
			_apply_camera()
		elif _dragging:
			_drag_preview(mm.position)


func _drag_preview(pos: Vector2) -> void:
	var node: Node3D = world.entity_nodes.get(selected)
	if node == null:
		return
	if tool == "move":
		var ground: Variant = _ground_under(pos)
		if ground == null:
			return
		var p: Vector3 = ground
		if not _drag_axis.is_empty():
			p = _axis_constrained(_drag_origin, _drag_ground0, ground, _drag_axis)
		var lim: float = world.size / 2.0 - 2.5
		p.x = snappedf(clampf(p.x, -lim, lim), 0.1)
		p.z = snappedf(clampf(p.z, -lim, lim), 0.1)
		node.position = Vector3(p.x, world.height(p.x, p.z) + float(_drag_origin["position"][1]), p.z)
	elif tool == "rotate":
		node.rotation_degrees.y = snappedf(float(_drag_origin["rotation_deg"][1]) + (pos.x - _drag_start.x) * 0.5, 1.0)
	elif tool == "scale":
		var s := clampf(float(_drag_origin["scale"][0]) * (1.0 - (pos.y - _drag_start.y) * 0.006), 0.2, 8.0)
		s = snappedf(s, 0.05)
		node.scale = Vector3(s, s, s)
	_pending = true
	_set_status("Unsaved changes", T.WARNING)
	_fields_from_node(node)
	_update_ring()


func _unhandled_key_input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if key == null or not key.pressed or key.echo or _game != null or spec.is_empty():
		return
	if key.ctrl_pressed and key.keycode == KEY_Z:
		if key.shift_pressed:
			_redo()
		else:
			_undo()
	elif key.ctrl_pressed and key.keycode == KEY_Y:
		_redo()
	elif key.ctrl_pressed and key.keycode == KEY_S:
		_save_pending()
	elif key.keycode == KEY_ESCAPE:
		if _placing:
			_set_placing(false)
		elif _dragging or _pending:
			_revert_preview()
			_set_saved()
		elif director_panel.visible:
			director_panel.visible = false
	elif _looking:
		return
	elif key.keycode == KEY_F:
		_focus_selected()
	elif key.keycode == KEY_DELETE:
		_delete_selected()
	elif TOOL_KEYS.has(key.keycode) and not key.ctrl_pressed:
		_set_tool(TOOL_KEYS[key.keycode])
	else:
		return
	get_viewport().set_input_as_handled()


# ---- edit actions -----------------------------------------------------------------------------------
func _set_tool(name: String) -> void:
	tool = name
	for t: String in tool_buttons:
		(tool_buttons[t] as Button).button_pressed = t == name
	hint_label.text = TOOL_HINTS[name]
	_update_ring()


func _node_transform(id: String) -> Dictionary:
	var e := _entity(id)
	var node: Node3D = world.entity_nodes.get(id)
	var x := snappedf(node.position.x, 0.01)
	var z := snappedf(node.position.z, 0.01)
	return {"entity_id": id,
		"position": [x, snappedf(node.position.y - world.height(x, z), 0.01), z],
		"rotation_deg": [float(e["rotation_deg"][0]), snappedf(node.rotation_degrees.y, 0.01), float(e["rotation_deg"][2])],
		"scale": [snappedf(node.scale.x, 0.001), snappedf(node.scale.y, 0.001), snappedf(node.scale.z, 0.001)]}


func _commit_selected(what: String) -> bool:
	if selected.is_empty() or world.entity_nodes.get(selected) == null:
		return false
	return await _command("entity.transform", _node_transform(selected), what)


func _save_pending() -> void:
	if _pending and not selected.is_empty():
		await _commit_selected("Updated %s" % selected)
	else:
		_set_saved()
		_log("Nothing to save: revision %d is up to date" % revision, T.TEXT_MUTED)


func _undo() -> void:
	if _pending:
		_revert_preview()
		_set_saved()
		return
	if bool(history.get("can_undo", false)):
		await _mutate("/projects/%s/undo" % _project_id, {}, "undo")


func _redo() -> void:
	if not _pending and bool(history.get("can_redo", false)):
		await _mutate("/projects/%s/redo" % _project_id, {}, "redo")


func _delete_selected() -> void:
	if selected.is_empty() or _busy:
		return
	var id := selected
	if await _command("entity.delete", {"entity_id": id}, "Deleted %s" % id):
		_select("")


func _set_placing(on: bool) -> void:
	_placing = on
	if place_click_button != null:
		place_click_button.button_pressed = on
	hint_label.text = "Click on the ground in the view to place it. Esc cancels." if on else TOOL_HINTS[tool]


## A point in the view near `centre` whose ground is at least 3 m from every object and 10 m from every generated
## structure (used by the self-test, so a placement check never depends on where the world happened to put things).
func _clear_ground_point(centre: Vector2) -> Vector2:
	var best := centre
	var best_gap := -1.0
	for dy: float in [40.0, 80.0, 0.0, 120.0, -40.0]:
		for dx: float in [60.0, -60.0, 0.0, 140.0, -140.0, 220.0, -220.0]:
			var screen := centre + Vector2(dx, dy)
			var g: Variant = _ground_under(screen)
			if g == null:
				continue
			var p := Vector2((g as Vector3).x, (g as Vector3).z)
			var gap := INF
			for e: Dictionary in spec["entities"]:
				gap = minf(gap, p.distance_to(Vector2(float(e["position"][0]), float(e["position"][2]))))
			for s: Dictionary in pkg.world["structures"]:
				var c: Array = s["position_cm"]
				gap = minf(gap, p.distance_to(Vector2(float(c[0]), float(c[2])) / 100.0) - 7.0)
			if gap >= 3.0:
				return screen
			if gap > best_gap:
				best_gap = gap
				best = screen
	return best


## Places the chosen asset where `screen` meets the ground (the view centre when no point is given).
func _place_asset(screen: Vector2 = Vector2(-1, -1)) -> bool:
	var picked := asset_list.get_selected_items()
	if picked.is_empty() or _busy:
		return false
	var asset: Dictionary = asset_list.get_item_metadata(picked[0])
	var kind := place_kind.get_item_text(place_kind.selected) if place_kind.item_count > 0 else ""
	var size := get_viewport().get_visible_rect().size
	var point := screen if screen.x >= 0.0 else Vector2((LEFT_W + size.x - RIGHT_W) / 2.0, (TOP_H + size.y - BOTTOM_H) / 2.0)
	var ground: Variant = _ground_under(point)
	if ground == null:
		_log("Point at the ground to place an object", T.WARNING)
		return false
	var p: Vector3 = ground
	var short := String(asset["id"]).replace("builtin.", "")
	var n: int = spec["entities"].size() + 1
	while not _entity("%s_%d" % [short, n]).is_empty():
		n += 1
	var id := "%s_%d" % [short, n]
	var params := {"id": id, "asset_id": asset["id"], "kind": kind, "position": [snappedf(p.x, 0.1), 0, snappedf(p.z, 0.1)],
		"rotation_deg": [0, 0, 0], "scale": [1, 1, 1]}
	if kind == "resource" or kind == "loot":
		if place_item.item_count == 0:
			_log("This game has no items, so resources and loot cannot be placed", T.WARNING)
			return false
		params["item_id"] = place_item.get_item_metadata(place_item.selected)
		params["quantity"] = int(place_quantity.value)
	if await _command("entity.create", params, "Placed %s" % id):
		_select(id)
		return true
	return false


func _validate() -> Dictionary:
	_set_status("Validating", T.INFORMATION)
	var res := await _call(HTTPClient.METHOD_POST, "/projects/%s/validate" % _project_id, {})
	_set_saved()
	if not res["ok"]:
		_log("Validation failed to run: %s" % _message(res), T.ERROR)
		return {}
	var data: Dictionary = res["data"]
	_log("Validated revision %d: %d errors, %d warnings" % [int(data["revision"]), int(data["errors"]), int(data["warnings"])],
		T.SUCCESS if bool(data["releasable"]) else T.ERROR)
	for d: Dictionary in data["diagnostics"]:
		_log("  %s: %s" % [String(d["severity"]).capitalize(), d["message"]], T.ERROR if d["severity"] == "error" else T.WARNING)
	return data


# ---- play in editor -----------------------------------------------------------------------------------
func _play() -> void:
	if _game != null or _busy:
		return
	if _pending:
		if not await _commit_selected("Updated %s" % selected):
			return
	if not await _rebuild_from_draft():
		return
	ui.visible = false
	world_holder.queue_free()
	world_holder = null
	world = null
	selection_ring = null
	axis_handles = null
	_looking = false
	_hud = Hud.new()
	add_child(_hud)
	_game = Game.new()
	_game.name = "Game"
	add_child(_game)
	var err: String = _game.setup(pkg, _hud, "", true, "balanced")
	if not err.is_empty():
		await _stop_play()
		_log("The game could not start: %s" % err, T.ERROR)
		return
	_hud.set_status("Playtest from the editor. Progress is not saved. Esc, then Quit, returns to editing.")
	_game.quit_requested.connect(func(_code: int) -> void: _stop_play())


func _stop_play() -> void:
	if _game != null:
		_game.queue_free()
		_game = null
	if _hud != null:
		_hud.queue_free()
		_hud = null
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	get_tree().paused = false
	await get_tree().process_frame
	_load_package(pkg.root)
	cam.make_current()
	ui.visible = true
	_fill_scene_tree()
	_select(selected)
	_set_saved()


# ---- Kiln Director ------------------------------------------------------------------------------------
func _director_ask() -> void:
	var text := director_input.text.strip_edges()
	if text.is_empty() or _busy:
		return
	_director_clear()
	director_body.add_child(T.label("Working out a proposal", 13, T.TEXT_MUTED))
	var res := await _call(HTTPClient.METHOD_POST, "/projects/%s/director" % _project_id, {"text": text})
	_director_clear()
	if not res["ok"]:
		director_body.add_child(_wrap(T.label("The request failed: %s" % _message(res), 13, T.ERROR)))
		return
	var data: Dictionary = res["data"]
	if data.get("status", "") != "proposal":
		director_body.add_child(_wrap(T.label(String(data.get("message", "This request isn't supported yet.")), 13, T.WARNING)))
		director_body.add_child(_wrap(T.label("Try: make it dusk, more trees, set walk speed to 6, add a crate at 8, 8", 12, T.TEXT_MUTED)))
		return
	_director_proposal = data
	director_body.add_child(T.label("Proposed change", 14))
	for c: Dictionary in data.get("changes", []):
		director_body.add_child(_wrap(T.label("%s: %s  ->  %s" % [c["label"], str(_ints(c["before"])), str(_ints(c["after"]))], 13, T.TEXT_SECONDARY)))
	var blocked: Array = data.get("blocked", [])
	for d: Dictionary in blocked:
		director_body.add_child(_wrap(T.label("Blocked: %s" % d["message"], 13, T.ERROR)))
	var row := HBoxContainer.new()
	var apply := Button.new()
	apply.text = "Apply change"
	apply.disabled = not blocked.is_empty()
	T.make_primary(apply)
	apply.pressed.connect(_director_apply)
	var decline := Button.new()
	decline.text = "Decline"
	decline.pressed.connect(_director_clear)
	row.add_child(apply)
	row.add_child(decline)
	director_body.add_child(row)


func _director_apply() -> void:
	var proposal := _director_proposal
	_director_clear()
	if int(proposal.get("revision", -1)) != revision:
		director_body.add_child(_wrap(T.label("The project changed since this proposal. Ask again.", 13, T.WARNING)))
		return
	for c: Dictionary in proposal.get("commands", []):
		if not await _command(String(c["command"]), c["parameters"], "Kiln Director: %s" % proposal.get("summary", c["command"])):
			director_body.add_child(_wrap(T.label("The change was not applied. See the output panel.", 13, T.ERROR)))
			return
	director_body.add_child(_wrap(T.label("Applied as revision %d. Ctrl+Z undoes it." % revision, 13, T.SUCCESS)))
	director_input.text = ""


func _director_clear() -> void:
	_director_proposal = {}
	for c in director_body.get_children():
		c.queue_free()


# ---- UI -----------------------------------------------------------------------------------------------
func _wrap(l: Label) -> Label:
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.custom_minimum_size.x = 200
	return l


func _button(text: String, tip: String, handler: Callable, primary := false) -> Button:
	var b := Button.new()
	b.text = text
	b.tooltip_text = tip
	b.custom_minimum_size = Vector2(0, 36)
	b.focus_mode = Control.FOCUS_ALL
	if primary:
		T.make_primary(b)
	b.pressed.connect(handler)
	return b


## A docked panel: anchors from the preset, then every offset set explicitly so it hugs the window edges.
func _panel(preset: int, left: float, top: float, right: float, bottom: float) -> PanelContainer:
	var p := PanelContainer.new()
	p.add_theme_stylebox_override("panel", T.box(T.SURFACE, T.BORDER, 0, 1, 10))
	ui_root.add_child(p)
	p.set_anchors_preset(preset)
	p.offset_left = left
	p.offset_top = top
	p.offset_right = right
	p.offset_bottom = bottom
	p.clip_contents = true
	return p


func _build_ui() -> void:
	ui = CanvasLayer.new()
	ui.layer = 5
	add_child(ui)
	ui_root = Control.new()
	ui_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	ui_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui_root.theme = T.build()
	ui.add_child(ui_root)

	# top bar: breadcrumb, save state, undo/redo, tools, validate, play, director
	var top := _panel(Control.PRESET_TOP_WIDE, 0.0, 0.0, 0.0, TOP_H)
	var bar := HBoxContainer.new()
	bar.add_theme_constant_override("separation", 8)
	top.add_child(bar)
	bar.add_child(T.heading("Kiln Studio", 15, T.SNOW))
	crumb_label = T.label("Projects  /  ...", 14, T.TEXT_SECONDARY)
	bar.add_child(crumb_label)
	status_label = T.label("", 13, T.TEXT_MUTED)
	bar.add_child(status_label)
	var spacer := Control.new()
	spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bar.add_child(spacer)
	for t: String in TOOLS:
		var b := _button(t.capitalize(), TOOL_HINTS[t], _set_tool.bind(t))
		b.toggle_mode = true
		b.button_pressed = t == tool
		tool_buttons[t] = b
		bar.add_child(b)
	bar.add_child(VSeparator.new())
	undo_button = _button("Undo", "Undo the last saved change (Ctrl+Z)", _undo)
	redo_button = _button("Redo", "Redo (Ctrl+Shift+Z)", _redo)
	bar.add_child(undo_button)
	bar.add_child(redo_button)
	bar.add_child(_button("Validate", "Check the current revision for problems", func() -> void: _validate()))
	bar.add_child(_button("Kiln Director", "Describe a change and review the proposal", func() -> void:
		director_panel.visible = not director_panel.visible
		if director_panel.visible:
			director_input.grab_focus()))
	bar.add_child(_button("Play", "Playtest this revision inside the editor", func() -> void: _play(), true))

	# left: scene hierarchy and assets
	var left := _panel(Control.PRESET_LEFT_WIDE, 0.0, TOP_H, LEFT_W, -BOTTOM_H)
	var tabs := TabContainer.new()
	left.add_child(tabs)
	scene_tree = Tree.new()
	scene_tree.name = "Scene"
	scene_tree.hide_root = true
	scene_tree.item_selected.connect(func() -> void:
		var item := scene_tree.get_selected()
		if item != null and typeof(item.get_metadata(0)) == TYPE_STRING:
			_select(String(item.get_metadata(0))))
	scene_tree.item_activated.connect(_focus_selected)
	tabs.add_child(scene_tree)
	var assets_box := VBoxContainer.new()
	assets_box.name = "Assets"
	assets_box.add_theme_constant_override("separation", 6)
	tabs.add_child(assets_box)
	asset_list = ItemList.new()
	asset_list.size_flags_vertical = Control.SIZE_EXPAND_FILL
	asset_list.item_selected.connect(func(_i: int) -> void: _asset_chosen())
	assets_box.add_child(asset_list)
	assets_box.add_child(T.label("Use as", 12, T.TEXT_MUTED))
	place_kind = OptionButton.new()
	place_kind.item_selected.connect(func(_i: int) -> void: _asset_kind_changed())
	assets_box.add_child(place_kind)
	place_item = OptionButton.new()
	place_item.tooltip_text = "Item this object gives"
	assets_box.add_child(place_item)
	place_quantity = SpinBox.new()
	place_quantity.min_value = 1
	place_quantity.max_value = 10000
	place_quantity.value = 1
	place_quantity.prefix = "Quantity"
	assets_box.add_child(place_quantity)
	place_button = _button("Place at view centre", "Adds the object where the middle of the view meets the ground", func() -> void: _place_asset())
	place_button.disabled = true
	assets_box.add_child(place_button)
	place_click_button = _button("Place by clicking", "Then click on the ground in the view to place the object there (Esc cancels)",
		func() -> void: _set_placing(not _placing))
	place_click_button.toggle_mode = true
	place_click_button.disabled = true
	assets_box.add_child(place_click_button)

	# right: inspector
	var right := _panel(Control.PRESET_RIGHT_WIDE, -RIGHT_W, TOP_H, 0.0, -BOTTOM_H)
	var insp := VBoxContainer.new()
	insp.add_theme_constant_override("separation", 8)
	right.add_child(insp)
	insp.add_child(T.label("Inspector", 12, T.TEXT_MUTED))
	insp_empty = _wrap(T.label("Nothing selected. Click an object in the view or the Scene list.", 13, T.TEXT_MUTED))
	insp.add_child(insp_empty)
	insp_form = VBoxContainer.new()
	insp_form.add_theme_constant_override("separation", 6)
	insp.add_child(insp_form)
	insp_title = T.label("", 16)
	insp_form.add_child(insp_title)
	insp_meta = _wrap(T.label("", 12, T.TEXT_MUTED))
	insp_form.add_child(insp_meta)
	for f: Array in [["x", "X (east)", -256.0, 256.0, 0.1, " m"], ["z", "Z (south)", -256.0, 256.0, 0.1, " m"],
			["y", "Height offset", -50.0, 50.0, 0.05, " m"], ["yaw", "Facing", -360.0, 360.0, 1.0, " deg"], ["scale", "Scale", 0.2, 8.0, 0.05, " x"]]:
		var row := HBoxContainer.new()
		var l := T.label(f[1], 13, T.TEXT_SECONDARY)
		l.custom_minimum_size.x = 110
		row.add_child(l)
		var sb := SpinBox.new()
		sb.min_value = f[2]
		sb.max_value = f[3]
		sb.step = f[4]
		sb.suffix = f[5]
		sb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		sb.tooltip_text = f[1]
		sb.value_changed.connect(func(_v: float) -> void: _fields_changed())
		row.add_child(sb)
		insp_form.add_child(row)
		insp_fields[f[0]] = sb
	var actions := HBoxContainer.new()
	insp_apply = _button("Save changes", "Save as a new revision (Ctrl+S)", func() -> void: _save_pending(), true)
	insp_revert = _button("Revert", "Discard unsaved changes (Esc)", func() -> void:
		_revert_preview()
		_set_saved())
	actions.add_child(insp_apply)
	actions.add_child(insp_revert)
	insp_form.add_child(actions)
	insp_form.add_child(_button("Focus (F)", "Move the camera to this object", _focus_selected))
	insp_delete = _button("Delete object", "Remove this object (Delete). Refused if an objective targets it.", func() -> void: _delete_selected())
	insp_form.add_child(insp_delete)

	# bottom: output and diagnostics
	var bottom := _panel(Control.PRESET_BOTTOM_WIDE, 0.0, -BOTTOM_H, 0.0, 0.0)
	var bottom_box := VBoxContainer.new()
	bottom.add_child(bottom_box)
	var bottom_head := HBoxContainer.new()
	bottom_head.add_child(T.label("Output", 12, T.TEXT_MUTED))
	hint_label = T.label(TOOL_HINTS[tool], 12, T.TEXT_MUTED)
	hint_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hint_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	bottom_head.add_child(hint_label)
	bottom_head.add_child(T.label("   Hold right mouse + WASD to fly", 12, T.TEXT_MUTED))
	bottom_box.add_child(bottom_head)
	diag_list = ItemList.new()
	diag_list.size_flags_vertical = Control.SIZE_EXPAND_FILL
	diag_list.add_theme_stylebox_override("panel", T.box(T.BACKGROUND_DEEP, T.BORDER, 6, 1, 4))
	bottom_box.add_child(diag_list)

	# Kiln Director drawer (over the right edge of the viewport)
	director_panel = PanelContainer.new()
	director_panel.add_theme_stylebox_override("panel", T.box(T.SURFACE_ELEVATED, T.BORDER, 10, 1, 14))
	director_panel.visible = false
	ui_root.add_child(director_panel)
	director_panel.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	director_panel.offset_left = -RIGHT_W - 372.0
	director_panel.offset_right = -RIGHT_W - 12.0
	director_panel.offset_top = TOP_H + 12.0
	director_panel.offset_bottom = TOP_H + 12.0
	var dbox := VBoxContainer.new()
	dbox.add_theme_constant_override("separation", 8)
	director_panel.add_child(dbox)
	dbox.add_child(T.heading("Kiln Director", 14))
	dbox.add_child(_wrap(T.label("Deterministic development provider, not AI. It proposes typed changes; nothing is applied until you approve.", 12, T.TEXT_MUTED)))
	director_input = LineEdit.new()
	director_input.placeholder_text = "For example: make it dusk"
	director_input.max_length = 500
	director_input.text_submitted.connect(func(_t: String) -> void: _director_ask())
	dbox.add_child(director_input)
	dbox.add_child(_button("Propose change", "Ask for a proposal", func() -> void: _director_ask(), true))
	director_body = VBoxContainer.new()
	director_body.add_theme_constant_override("separation", 6)
	dbox.add_child(director_body)

	conflict_dialog = ConfirmationDialog.new()
	conflict_dialog.title = "This project changed somewhere else"
	conflict_dialog.dialog_text = "A newer revision exists, probably from the web app.\nYour change was not applied and nothing was overwritten."
	conflict_dialog.ok_button_text = "Reload latest"
	conflict_dialog.confirmed.connect(func() -> void: _reload_latest())
	ui_root.add_child(conflict_dialog)


func _fatal(message: String) -> void:
	_set_status("Not connected", T.ERROR)
	_log(message, T.ERROR)
	insp_empty.text = message


func _set_status(text: String, color: Color) -> void:
	status_label.text = "   %s" % text
	status_label.add_theme_color_override("font_color", color)


func _set_saved() -> void:
	if _pending:
		_set_status("Unsaved changes", T.WARNING)
	else:
		_set_status("Saved - revision %d" % revision, T.SUCCESS)
	insp_apply.disabled = not _pending
	insp_revert.disabled = not _pending


func _refresh_history_buttons() -> void:
	undo_button.disabled = not bool(history.get("can_undo", false))
	redo_button.disabled = not bool(history.get("can_redo", false))


func _log(text: String, color: Color) -> void:
	diag_list.add_item(text, null, false)
	diag_list.set_item_custom_fg_color(diag_list.item_count - 1, color)
	while diag_list.item_count > 200:
		diag_list.remove_item(0)
	diag_list.ensure_current_is_visible()
	if diag_list.item_count > 0:
		diag_list.get_v_scroll_bar().set_deferred("value", diag_list.get_v_scroll_bar().max_value)


func _fill_scene_tree() -> void:
	scene_tree.clear()
	var root := scene_tree.create_item()
	var ents := scene_tree.create_item(root)
	ents.set_text(0, "Objects (%d)" % spec.get("entities", []).size())
	ents.set_selectable(0, false)
	for e: Dictionary in spec.get("entities", []):
		var item := scene_tree.create_item(ents)
		item.set_text(0, "%s  (%s)" % [e["id"], e["kind"]])
		item.set_metadata(0, e["id"])
		if e["id"] == selected:
			item.select(0)
	var gen := scene_tree.create_item(root)
	gen.set_text(0, "Generated (from the world seed)")
	gen.set_selectable(0, false)
	for line: String in ["%d structures" % pkg.world["structures"].size(), "%d scattered props" % pkg.instances["instances"].size(),
			"Terrain %d m, %s" % [int(pkg.world["size_m"]), pkg.world["biome"]]]:
		var info := scene_tree.create_item(gen)
		info.set_text(0, line)
		info.set_selectable(0, false)
		info.set_custom_color(0, T.TEXT_MUTED)


func _fill_assets() -> void:
	asset_list.clear()
	for a: Dictionary in catalogue:
		asset_list.add_item(String(a.get("name", a["id"])))
		asset_list.set_item_metadata(asset_list.item_count - 1, a)
		asset_list.set_item_tooltip(asset_list.item_count - 1, "%s - %s" % [a["id"], ", ".join(PackedStringArray(a.get("kinds", [])))])
	place_item.clear()
	for it: Dictionary in spec.get("items", []):
		place_item.add_item(String(it["name"]))
		place_item.set_item_metadata(place_item.item_count - 1, it["id"])
	_asset_kind_changed()


func _asset_chosen() -> void:
	var picked := asset_list.get_selected_items()
	place_kind.clear()
	if not picked.is_empty():
		for k: Variant in asset_list.get_item_metadata(picked[0]).get("kinds", []):
			place_kind.add_item(String(k))
	place_button.disabled = picked.is_empty() or place_kind.item_count == 0
	place_click_button.disabled = place_button.disabled
	if place_click_button.disabled and _placing:
		_set_placing(false)
	_asset_kind_changed()


func _asset_kind_changed() -> void:
	var kind := place_kind.get_item_text(place_kind.selected) if place_kind.item_count > 0 and place_kind.selected >= 0 else ""
	var yields := kind == "resource" or kind == "loot"
	place_item.visible = yields
	place_quantity.visible = yields


func _show_inspector() -> void:
	var e := _entity(selected)
	insp_empty.visible = e.is_empty()
	insp_form.visible = not e.is_empty()
	if e.is_empty():
		return
	insp_title.text = String(e["id"])
	var meta := "%s  -  %s" % [String(e["kind"]).capitalize(), String(e["asset_id"]).replace("builtin.", "")]
	if e.has("item_id"):
		meta += "\nGives %d x %s" % [int(e["quantity"]), e["item_id"]]
	insp_meta.text = meta
	var lim := float(spec["world"]["size_m"]) / 2.0 - 2.0
	for k: String in ["x", "z"]:
		(insp_fields[k] as SpinBox).min_value = -lim
		(insp_fields[k] as SpinBox).max_value = lim
	_syncing_fields = true
	(insp_fields["x"] as SpinBox).value = float(e["position"][0])
	(insp_fields["y"] as SpinBox).value = float(e["position"][1])
	(insp_fields["z"] as SpinBox).value = float(e["position"][2])
	(insp_fields["yaw"] as SpinBox).value = float(e["rotation_deg"][1])
	(insp_fields["scale"] as SpinBox).value = float(e["scale"][0])
	_syncing_fields = false
	insp_apply.disabled = not _pending
	insp_revert.disabled = not _pending


func _fields_from_node(node: Node3D) -> void:
	_syncing_fields = true
	(insp_fields["x"] as SpinBox).value = node.position.x
	(insp_fields["z"] as SpinBox).value = node.position.z
	(insp_fields["y"] as SpinBox).value = node.position.y - world.height(node.position.x, node.position.z)
	(insp_fields["yaw"] as SpinBox).value = node.rotation_degrees.y
	(insp_fields["scale"] as SpinBox).value = node.scale.x
	_syncing_fields = false
	insp_apply.disabled = false
	insp_revert.disabled = false


## Inspector edits preview immediately and are saved with "Save changes" or Ctrl+S.
func _fields_changed() -> void:
	if _syncing_fields or selected.is_empty() or world == null:
		return
	var node: Node3D = world.entity_nodes.get(selected)
	if node == null:
		return
	var x := float((insp_fields["x"] as SpinBox).value)
	var z := float((insp_fields["z"] as SpinBox).value)
	node.position = Vector3(x, world.height(x, z) + float((insp_fields["y"] as SpinBox).value), z)
	node.rotation_degrees.y = float((insp_fields["yaw"] as SpinBox).value)
	var s := float((insp_fields["scale"] as SpinBox).value)
	node.scale = Vector3(s, s, s)
	_pending = true
	_update_ring()
	_set_saved()


# ---- scripted self-test (--selftest): drives the same code paths as the UI and reports real results ----
func _check(name: String, ok: bool, detail: String = "") -> void:
	selftest["checks"].append({"name": name, "ok": ok, "detail": detail})
	if not ok:
		selftest["ok"] = false


func _finish_selftest(ok: bool, error: String = "") -> void:
	if selftest.is_empty():
		selftest = {"ok": ok, "checks": []}
	selftest["ok"] = bool(selftest.get("ok", ok)) and ok
	if not error.is_empty():
		selftest["error"] = error
	selftest["revision"] = revision
	var path := String(args.get("result", ""))
	if not path.is_empty():
		var f := FileAccess.open(path, FileAccess.WRITE)
		if f != null:
			f.store_string(JSON.stringify(selftest, "  "))
			f.close()
	_status_line({"state": "exiting", "code": 0 if selftest["ok"] else 4})
	get_tree().quit(0 if selftest["ok"] else 4)


func _shot(name: String) -> void:
	var dir := String(args.get("shots-dir", ""))
	if dir.is_empty() or DisplayServer.get_name() == "headless":
		return
	for i in 6:
		await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	if img != null and img.save_png(dir.path_join(name + ".png")) == OK:
		selftest["screenshots"].append(name + ".png")


func _run_selftest() -> void:
	selftest = {"ok": true, "checks": [], "screenshots": [], "project": _project_id, "start_revision": revision,
		"headless": DisplayServer.get_name() == "headless", "godot": Engine.get_version_info()["string"]}
	var start := revision
	_check("project and verified draft package loaded", not spec.is_empty() and world != null and world.entity_nodes.size() == spec["entities"].size(),
		"%d objects" % spec["entities"].size())
	_check("scene hierarchy lists every object", scene_tree.get_root().get_first_child().get_child_count() == spec["entities"].size())
	_check("asset catalogue loaded from the API", catalogue.size() > 0, "%d assets" % catalogue.size())

	# select through the viewport pick ray, then move with the same preview/commit path a drag uses
	var target: Dictionary = {}
	for e: Dictionary in spec["entities"]:
		if e["kind"] == "prop" or e["kind"] == "loot":
			target = e
			break
	if target.is_empty():
		target = spec["entities"][0]
	var id := String(target["id"])
	_select(id)
	_focus_selected()
	await get_tree().process_frame
	var node: Node3D = world.entity_nodes[id]
	_check("viewport picking finds the object under the cursor", _pick(cam.unproject_position(node.position + Vector3(0, 0.3, 0))) == id)
	_check("inspector shows the selection", insp_form.visible and insp_title.text == id)
	await _shot("native-editor-01-selected")

	var original := target.duplicate(true)
	_set_tool("move")
	_drag_origin = original.duplicate(true)
	_dragging = true
	var goal := Vector3(float(original["position"][0]) + 1.5, 0, float(original["position"][2]) + 1.0)
	goal.y = world.height(goal.x, goal.z)
	_drag_preview(cam.unproject_position(goal))
	_dragging = false
	_check("drag previews before saving", _pending and status_label.text.contains("Unsaved"))
	var moved := await _commit_selected("Moved %s" % id)
	var after := _entity(id)
	_update_ring()
	var hx := axis_handles.position + Vector3.RIGHT * axis_handles.scale.x * 0.8 if axis_handles != null else Vector3.ZERO
	_check("move tool shows X and Z handles that the cursor can grab",
		axis_handles != null and axis_handles.visible and _axis_under(cam.unproject_position(hx)) == "x")
	var along_x := _axis_constrained(_entity(id), Vector3.ZERO, Vector3(2.0, 0.0, 3.0), "x")
	_check("dragging the X handle moves along X only",
		is_equal_approx(along_x.x, float(_entity(id)["position"][0]) + 2.0) and is_equal_approx(along_x.z, float(_entity(id)["position"][2])))
	_check("move saved as a new revision", moved and revision == start + 1 and absf(float(after["position"][0]) - float(original["position"][0])) > 0.5,
		"revision %d, x %.2f -> %.2f" % [revision, float(original["position"][0]), float(after["position"][0])])

	# rotate and scale through the inspector, saved with the Ctrl+S path
	(insp_fields["yaw"] as SpinBox).value = 90.0
	(insp_fields["scale"] as SpinBox).value = 1.5
	_check("inspector edits preview as unsaved", _pending and is_equal_approx(node.scale.x, 1.5))
	await _save_pending()
	_check("rotate and scale saved", revision == start + 2 and is_equal_approx(float(_entity(id)["rotation_deg"][1]), 90.0)
		and is_equal_approx(float(_entity(id)["scale"][0]), 1.5), "revision %d" % revision)
	await _shot("native-editor-02-transformed")

	await _undo()
	_check("undo restores the previous transform as a new revision", revision == start + 3 and is_equal_approx(float(_entity(id)["scale"][0]), float(original["scale"][0]))
		and is_equal_approx(world.entity_nodes[id].scale.x, float(original["scale"][0])), "revision %d" % revision)
	await _redo()
	_check("redo reapplies it", revision == start + 4 and is_equal_approx(float(_entity(id)["scale"][0]), 1.5), "revision %d" % revision)

	# an invalid edit is refused by the server, the preview reverts and no revision is created
	var before_bad := revision
	world.entity_nodes[id].position.x = float(spec["world"]["size_m"])
	_pending = true
	var bad := await _commit_selected("Moved %s out of bounds" % id)
	_check("out-of-bounds move is refused and reverted", not bad and revision == before_bad
		and absf(world.entity_nodes[id].position.x - float(_entity(id)["position"][0])) < 0.01 and status_label.text.contains("Not saved"))

	# stale revision: the conflict is detected instead of overwriting
	revision -= 1
	var stale := await _command("entity.transform", _node_transform(id), "stale edit")
	_check("stale revision is rejected as a conflict", not stale and conflict_dialog.visible)
	conflict_dialog.hide()
	await _reload_latest()
	_check("reload adopts the latest revision", revision == before_bad)

	# place a new object from the catalogue, then delete it
	var crate := -1
	for i in asset_list.item_count:
		if asset_list.get_item_metadata(i)["id"] == "builtin.crate":
			crate = i
	if crate >= 0:
		asset_list.select(crate)
		_asset_chosen()
		for i in place_kind.item_count:
			if place_kind.get_item_text(i) == "prop":
				place_kind.select(i)
		_asset_kind_changed()
		var s: Array = pkg.world["spawn_cm"]
		_cam_yaw = 0.0
		_focus_on(Vector3(float(s[0]) / 100.0 + 5.0, float(s[1]) / 100.0, float(s[2]) / 100.0 + 5.0), 12.0)
		await get_tree().process_frame
		var idle := 0
		while _busy and idle < 900:
			await get_tree().process_frame
			idle += 1
		var count: int = spec["entities"].size()
		# Click-to-place through real mouse events: toggle "Place by clicking", then click on the ground. The click
		# point is chosen clear of every object and generated structure, so the world's own layout cannot refuse it.
		var vs := get_viewport().get_visible_rect().size
		var click := _clear_ground_point(Vector2((LEFT_W + vs.x - RIGHT_W) / 2.0, (TOP_H + vs.y - BOTTOM_H) / 2.0))
		var aim: Variant = _ground_under(click)
		var known := {}
		for e: Dictionary in spec["entities"]:
			known[e["id"]] = true
		_set_placing(true)
		for pressed: bool in [true, false]:
			var ev := InputEventMouseButton.new()
			ev.button_index = MOUSE_BUTTON_LEFT
			ev.pressed = pressed
			ev.position = click
			ev.global_position = click
			Input.parse_input_event(ev)
			await get_tree().process_frame
		var waited := 0
		while (spec["entities"].size() == count or _busy or known.has(selected)) and waited < 900:
			await get_tree().process_frame
			waited += 1
		var placed: bool = spec["entities"].size() == count + 1 and not known.has(selected) and world.entity_nodes.has(selected)
		var at: Array = _entity(selected).get("position", [0, 0, 0])
		var last := diag_list.get_item_text(diag_list.item_count - 1) if diag_list.item_count > 0 else ""
		_check("clicking on the ground places the catalogue asset there", placed and not _placing and aim != null
			and Vector2(float(at[0]), float(at[2])).distance_to(Vector2((aim as Vector3).x, (aim as Vector3).z)) < 0.3,
			"%s at revision %d; last message: %s" % [selected, revision, last])
		await _shot("native-editor-03-placed")
		if placed:
			var new_id := selected
			await _delete_selected()
			_check("deleting it removes the object", _entity(new_id).is_empty() and not world.entity_nodes.has(new_id), "revision %d" % revision)

	var report := await _validate()
	_check("validation runs and the project is still valid", not report.is_empty() and bool(report.get("releasable", false)),
		"%d errors, %d warnings" % [int(report.get("errors", -1)), int(report.get("warnings", -1))])

	# Kiln Director proposal, approved
	director_panel.visible = true
	director_input.text = "set walk speed to 6"
	await _director_ask()
	_check("Kiln Director returns a proposal before anything changes", not _director_proposal.is_empty())
	await _shot("native-editor-04-director")
	var before_director := revision
	await _director_apply()
	var walk := 0.0
	for m: Dictionary in spec["modules"]:
		if m["id"] == "movement":
			walk = float(m["config"]["walk_speed"])
	_check("approved proposal is applied as a revision", revision == before_director + 1 and is_equal_approx(walk, 6.0), "walk speed %.1f" % walk)
	director_panel.visible = false

	# play inside the editor, then return to editing
	await _play()
	_check("play-in-editor starts the real game session", _game != null and _game.session != null and not ui.visible)
	if _game != null:
		for i in 30:
			await get_tree().process_frame
		await _shot("native-editor-05-playing")
		await _stop_play()
	_check("returning from play restores the editor", _game == null and ui.visible and world != null and world.entity_nodes.size() == spec["entities"].size())
	_select(id)
	_focus_selected()
	await _shot("native-editor-06-after-play")
	selftest["end_revision"] = revision
	_finish_selftest(true)
