extends RefCounted
## Builds the 3D scene (terrain, water, lighting, props, structures, entities) from a verified package.

const PrefabBuilder = preload("res://world/prefab_builder.gd")

const PALETTES := {
	"forest": {"low": Color("#4b6338"), "high": Color("#647a45"), "steep": Color("#6b6a62"), "shore": Color("#7a7456")},
	"island": {"low": Color("#6f8a4a"), "high": Color("#5a7a42"), "steep": Color("#8a8578"), "shore": Color("#cdbd8c")},
	"industrial": {"low": Color("#6a665b"), "high": Color("#77736a"), "steep": Color("#5a5750"), "shore": Color("#6a665b")},
}
## Props are drawn in square chunks so the renderer can drop chunks outside the view (frustum culling) and,
## for small props, beyond a distance. Small props (bushes, rocks) are short and cheap to lose in the fog, so
## they use smaller chunks, a visibility range and no shadow; tall props (trees) keep their shadows and stay
## visible to the horizon so the skyline does not change.
const SMALL_PROP_MAX_HEIGHT_M := 2.0
const SMALL_CHUNK_M := 32.0
const LARGE_CHUNK_M := 64.0
const SMALL_VISIBILITY_END_M := 130.0     # measured to the chunk centre; a chunk is at most 23 m across from it
const SMALL_VISIBILITY_MARGIN_M := 10.0
## Tall props (trees) switch to a version with fewer sides past this distance (to the chunk centre). Shadows are not
## drawn that far on balanced quality (90 m), so the distant version casts none.
const FAR_LOD_BEGIN_M := 96.0
const FAR_LOD_MARGIN_M := 8.0
const LIGHTING := {
	"day": {"sun": Color("#fff3d9"), "energy": 1.35, "pitch": -52.0, "yaw": 35.0, "top": Color("#3c6db0"),
		"horizon": Color("#a8c3de"), "ambient": 0.9, "fog": Color("#b4c8dc"), "fog_density": 0.0022},
	"overcast": {"sun": Color("#dfe4ea"), "energy": 0.55, "pitch": -60.0, "yaw": 20.0, "top": Color("#6f7a86"),
		"horizon": Color("#a9afb5"), "ambient": 1.15, "fog": Color("#9aa3ab"), "fog_density": 0.006},
	"dusk": {"sun": Color("#ffb27a"), "energy": 1.0, "pitch": -11.0, "yaw": 62.0, "top": Color("#272c52"),
		"horizon": Color("#e59460"), "ambient": 0.7, "fog": Color("#b98a72"), "fog_density": 0.004},
}

var size := 256
var samples := 129
var cell := 2.0
var heights := PackedFloat32Array()
var water_level := -INF
var has_water := false
var root: Node3D
var entity_nodes: Dictionary = {}     # entity id -> Node3D
var entity_bodies: Dictionary = {}    # entity id -> StaticBody3D (an AnimatableBody3D for NPCs)
var terrain_body: StaticBody3D
var _high_quality := false             # high quality draws shadows to 160 m, so distant trees keep theirs
var prop_stats: Dictionary = {}       # chunk counts for the prop MultiMeshes (reported by Kiln Check)
var structure_rects: Array = []       # [{center: Vector2, half: Vector2}] for path planning
var sun: DirectionalLight3D
var environment: Environment
var _prefabs: Dictionary = {}
var _mesh_cache: Dictionary = {}
var _flash_until: Dictionary = {}     # entity id -> session clock at which its hit flash ends
var _overlays: Dictionary = {}        # "hit" / "windup" -> material drawn over a hostile's mesh

const HIT_FLASH_S := 0.12
const HEALTH_BAR_WIDTH_M := 0.9


func height(x: float, z: float) -> float:
	var half := size / 2.0
	var gx := clampf((x + half) / cell, 0.0, samples - 1.000001)
	var gz := clampf((z + half) / cell, 0.0, samples - 1.000001)
	var i := int(gx)
	var j := int(gz)
	var fx := gx - i
	var fz := gz - j
	var a := heights[j * samples + i]
	var b := heights[j * samples + i + 1]
	var c := heights[(j + 1) * samples + i]
	var d := heights[(j + 1) * samples + i + 1]
	return lerpf(lerpf(a, b, fx), lerpf(c, d, fx), fz)


func mesh_for(asset_id: String) -> ArrayMesh:
	if not _mesh_cache.has(asset_id):
		_mesh_cache[asset_id] = PrefabBuilder.build_mesh(_prefabs[asset_id])
	return _mesh_cache[asset_id]


func far_mesh_for(asset_id: String) -> ArrayMesh:
	var key := asset_id + "#far"
	if not _mesh_cache.has(key):
		_mesh_cache[key] = PrefabBuilder.build_mesh(_prefabs[asset_id], true)
	return _mesh_cache[key]


func build(parent: Node, pkg: RefCounted, quality: String = "balanced") -> Node3D:
	size = int(pkg.world["size_m"])
	samples = int(pkg.world["samples"])
	cell = float(pkg.world["cell_m"])
	heights = pkg.heights
	_prefabs = pkg.prefabs
	has_water = pkg.world.get("water_level_cm") != null
	if has_water:
		water_level = float(pkg.world["water_level_cm"]) / 100.0
	root = Node3D.new()
	root.name = "World"
	parent.add_child(root)
	_build_lighting(String(pkg.world["lighting"]), quality)
	_build_terrain(String(pkg.world["biome"]))
	if has_water:
		_build_water()
	_build_bounds()
	_build_structures(pkg.world["structures"])
	_high_quality = quality == "high"
	_build_props(pkg.instances)
	for e: Dictionary in pkg.game["entities"]:
		_build_entity(e, pkg.entity_positions[e["id"]])
	return root


func _build_lighting(preset_name: String, quality: String) -> void:
	# The package loader refuses lighting and biome values outside LIGHTING and PALETTES, so the fallback below
	# is never expected; it only keeps a malformed call from crashing.
	if not LIGHTING.has(preset_name):
		push_warning("Unknown lighting %s; using day" % preset_name)
	var p: Dictionary = LIGHTING.get(preset_name, LIGHTING["day"])
	sun = DirectionalLight3D.new()
	sun.name = "Sun"
	sun.light_color = p["sun"]
	sun.light_energy = p["energy"]
	sun.rotation_degrees = Vector3(p["pitch"], p["yaw"], 0.0)
	sun.shadow_enabled = quality != "low"
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS if quality == "high" else DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	sun.directional_shadow_max_distance = 160.0 if quality == "high" else 90.0
	root.add_child(sun)
	var sky_mat := ProceduralSkyMaterial.new()
	sky_mat.sky_top_color = p["top"]
	sky_mat.sky_horizon_color = p["horizon"]
	sky_mat.ground_bottom_color = (p["horizon"] as Color).darkened(0.55)
	sky_mat.ground_horizon_color = p["horizon"]
	sky_mat.sun_angle_max = 12.0
	var sky := Sky.new()
	sky.sky_material = sky_mat
	environment = Environment.new()
	environment.background_mode = Environment.BG_SKY
	environment.sky = sky
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	environment.ambient_light_energy = p["ambient"]
	environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	environment.ssao_enabled = quality == "high"
	environment.fog_enabled = true
	environment.fog_light_color = p["fog"]
	environment.fog_density = p["fog_density"]
	environment.fog_sky_affect = 0.25
	var we := WorldEnvironment.new()
	we.name = "Environment"
	we.environment = environment
	root.add_child(we)


func _vary(i: int, j: int) -> float:
	# Cheap deterministic per-vertex variation for a less uniform ground colour.
	var h := (i * 73856093) ^ (j * 19349663)
	return float(h & 255) / 255.0


func _build_terrain(biome: String) -> void:
	if not PALETTES.has(biome):
		push_warning("Unknown biome %s; using forest" % biome)
	var pal: Dictionary = PALETTES.get(biome, PALETTES["forest"])
	var half := size / 2.0
	var verts := PackedVector3Array()
	var normals := PackedVector3Array()
	var colors := PackedColorArray()
	var indices := PackedInt32Array()
	verts.resize(samples * samples)
	normals.resize(samples * samples)
	colors.resize(samples * samples)
	var h_min := INF
	var h_max := -INF
	for v in heights:
		h_min = minf(h_min, v)
		h_max = maxf(h_max, v)
	var span := maxf(h_max - maxf(h_min, water_level if has_water else h_min), 0.5)
	for j in samples:
		for i in samples:
			var k := j * samples + i
			var y := heights[k]
			verts[k] = Vector3(i * cell - half, y, j * cell - half)
			var hl := heights[k - 1] if i > 0 else y
			var hr := heights[k + 1] if i < samples - 1 else y
			var hd := heights[k - samples] if j > 0 else y
			var hu := heights[k + samples] if j < samples - 1 else y
			var n := Vector3(hl - hr, 2.0 * cell, hd - hu).normalized()
			normals[k] = n
			var base_y := water_level if has_water else h_min
			var col: Color = (pal["low"] as Color).lerp(pal["high"], clampf((y - base_y) / span, 0.0, 1.0))
			if n.y < 0.86:
				col = col.lerp(pal["steep"], clampf((0.86 - n.y) * 6.0, 0.0, 1.0))
			if has_water and y < water_level + 1.3:
				col = col.lerp(pal["shore"], clampf((water_level + 1.3 - y) / 1.0, 0.0, 1.0))
			colors[k] = col.darkened(_vary(i, j) * 0.1)
	indices.resize((samples - 1) * (samples - 1) * 6)
	var w := 0
	for j in samples - 1:
		for i in samples - 1:
			var a := j * samples + i
			indices[w] = a
			indices[w + 1] = a + 1
			indices[w + 2] = a + samples
			indices[w + 3] = a + 1
			indices[w + 4] = a + samples + 1
			indices[w + 5] = a + samples
			w += 6
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = normals
	arr[Mesh.ARRAY_COLOR] = colors
	arr[Mesh.ARRAY_INDEX] = indices
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var mat := StandardMaterial3D.new()
	mat.vertex_color_use_as_albedo = true
	mat.vertex_color_is_srgb = true
	mat.roughness = 1.0
	mat.metallic_specular = 0.1
	mesh.surface_set_material(0, mat)
	var mi := MeshInstance3D.new()
	mi.name = "Terrain"
	mi.mesh = mesh
	root.add_child(mi)
	var shape := HeightMapShape3D.new()
	shape.map_width = samples
	shape.map_depth = samples
	shape.map_data = heights
	var body := StaticBody3D.new()
	body.name = "TerrainBody"
	var cs := CollisionShape3D.new()
	cs.shape = shape
	cs.scale = Vector3(cell, 1.0, cell)
	body.add_child(cs)
	root.add_child(body)
	terrain_body = body


func _build_water() -> void:
	var plane := PlaneMesh.new()
	plane.size = Vector2(size * 4.0, size * 4.0)
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.16, 0.36, 0.46, 0.82)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.roughness = 0.12
	mat.metallic = 0.2
	var mi := MeshInstance3D.new()
	mi.name = "Water"
	mi.mesh = plane
	mi.material_override = mat
	mi.position = Vector3(0.0, water_level, 0.0)
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(mi)


func _build_bounds() -> void:
	# Invisible walls at the world edge keep the player on the generated terrain.
	var body := StaticBody3D.new()
	body.name = "Bounds"
	var half := size / 2.0 - 1.0
	for side in 4:
		var box := BoxShape3D.new()
		box.size = Vector3(size, 400.0, 1.0) if side < 2 else Vector3(1.0, 400.0, size)
		var cs := CollisionShape3D.new()
		cs.shape = box
		cs.position = [Vector3(0, 100, -half), Vector3(0, 100, half), Vector3(-half, 100, 0), Vector3(half, 100, 0)][side]
		body.add_child(cs)
	root.add_child(body)


func _build_structures(list: Array) -> void:
	var holder := Node3D.new()
	holder.name = "Structures"
	root.add_child(holder)
	for s: Dictionary in list:
		var prefab: Dictionary = _prefabs[s["asset_id"]]
		var body := StaticBody3D.new()
		body.name = String(s.get("id", "structure"))
		var p: Array = s["position_cm"]
		body.position = Vector3(float(p[0]), float(p[1]), float(p[2])) / 100.0
		body.rotation_degrees = Vector3(0.0, float(s.get("rot_deg", 0)), 0.0)
		var mi := MeshInstance3D.new()
		mi.mesh = mesh_for(s["asset_id"])
		body.add_child(mi)
		PrefabBuilder.add_colliders(body, prefab, Transform3D.IDENTITY)
		holder.add_child(body)
		var fp: Variant = prefab.get("footprint_m", 1.0)
		var half := Vector2(float(fp[0]), float(fp[1])) / 2.0 if typeof(fp) == TYPE_ARRAY else Vector2(float(fp), float(fp))
		if int(s.get("rot_deg", 0)) == 90:
			half = Vector2(half.y, half.x)
		structure_rects.append({"center": Vector2(body.position.x, body.position.z), "half": half,
			"enterable": bool(prefab.get("enterable", false))})


## True for props short enough to hide in the distance and to draw without a shadow.
func is_small_prop(asset_id: String) -> bool:
	var aabb := mesh_for(asset_id).get_aabb()
	return aabb.end.y <= SMALL_PROP_MAX_HEIGHT_M


## Groups prop rows by asset and chunk: "asset_index:cx:cz" -> rows. Pure, so the unit tests can check it.
static func chunk_rows(rows: Array, small_assets: Dictionary) -> Dictionary:
	var chunks: Dictionary = {}
	for row: Array in rows:
		var a := int(row[0])
		var size := SMALL_CHUNK_M if small_assets.get(a, false) else LARGE_CHUNK_M
		var key := "%d:%d:%d" % [a, int(floorf(float(row[1]) / 100.0 / size)), int(floorf(float(row[3]) / 100.0 / size))]
		if not chunks.has(key):
			chunks[key] = []
		chunks[key].append(row)
	return chunks


static func row_transform(row: Array) -> Transform3D:
	var scale := float(row[5]) / 1000.0
	var basis := Basis(Vector3.UP, deg_to_rad(float(row[4]))).scaled(Vector3(scale, scale, scale))
	return Transform3D(basis, Vector3(float(row[1]), float(row[2]), float(row[3])) / 100.0)


func _build_props(instances: Dictionary) -> void:
	var holder := Node3D.new()
	holder.name = "Props"
	root.add_child(holder)
	var assets: Array = instances["assets"]
	var small: Dictionary = {}
	var solid: Dictionary = {}
	for a in assets.size():
		small[a] = is_small_prop(assets[a])
		var is_solid := false
		for part: Dictionary in _prefabs[assets[a]]["parts"]:
			is_solid = is_solid or bool(part.get("solid", false))
		solid[a] = is_solid
	# Colliders are grouped into one static body per 32 m cell and attached only when complete. A single body
	# holding every shape makes the physics engine rebuild one huge compound shape again and again.
	var collider_cells: Dictionary = {}
	var collider_shapes := 0
	for row: Array in instances["instances"]:
		var a := int(row[0])
		if not solid[a]:
			continue
		var xf := row_transform(row)
		var cell_key := Vector2i(int(floorf(xf.origin.x / 32.0)), int(floorf(xf.origin.z / 32.0)))
		var body: StaticBody3D = collider_cells.get(cell_key)
		if body == null:
			body = StaticBody3D.new()
			body.name = "PropColliders_%d_%d" % [cell_key.x, cell_key.y]
			collider_cells[cell_key] = body
		collider_shapes += PrefabBuilder.add_shapes(body, _prefabs[assets[a]], xf)
	# One MultiMesh per asset per chunk. Its bounds then cover only that chunk, so culling works.
	var chunks := chunk_rows(instances["instances"], small)
	var keys: Array = chunks.keys()
	keys.sort()
	var largest := 0
	var shadowed := 0
	var far_chunks := 0
	for key: String in keys:
		var rows: Array = chunks[key]
		var a := int(key.get_slice(":", 0))
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = mesh_for(assets[a])
		mm.instance_count = rows.size()
		for k in rows.size():
			mm.set_instance_transform(k, row_transform(rows[k]))
		var mmi := MultiMeshInstance3D.new()
		mmi.name = "%s_%s_%s" % [String(assets[a]).replace(".", "_"), key.get_slice(":", 1), key.get_slice(":", 2)]
		mmi.multimesh = mm
		if small[a]:
			mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			mmi.visibility_range_end = SMALL_VISIBILITY_END_M
			mmi.visibility_range_end_margin = SMALL_VISIBILITY_MARGIN_M
		else:
			shadowed += 1
			# Near: the full mesh up to the switch distance. Far: the same transforms with the simpler mesh.
			mmi.visibility_range_end = FAR_LOD_BEGIN_M
			mmi.visibility_range_end_margin = FAR_LOD_MARGIN_M
			var far_mm := MultiMesh.new()
			far_mm.transform_format = MultiMesh.TRANSFORM_3D
			far_mm.mesh = far_mesh_for(assets[a])
			far_mm.instance_count = rows.size()
			for k in rows.size():
				far_mm.set_instance_transform(k, mm.get_instance_transform(k))
			var far := MultiMeshInstance3D.new()
			far.name = mmi.name + "_far"
			far.multimesh = far_mm
			if not _high_quality:
				far.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			far.visibility_range_begin = FAR_LOD_BEGIN_M
			far.visibility_range_begin_margin = FAR_LOD_MARGIN_M
			holder.add_child(far)
			far_chunks += 1
		largest = maxi(largest, rows.size())
		holder.add_child(mmi)
	for body: StaticBody3D in collider_cells.values():
		holder.add_child(body)
	var small_count := 0
	for row: Array in instances["instances"]:
		small_count += 1 if small[int(row[0])] else 0
	prop_stats = {"instances": instances["instances"].size(), "small_instances": small_count, "chunks": keys.size(),
		"shadow_casting_chunks": shadowed, "max_instances_per_chunk": largest, "far_lod_chunks": far_chunks,
		"far_lod_begin_m": FAR_LOD_BEGIN_M, "collider_shapes": collider_shapes, "collider_bodies": collider_cells.size(),
		"small_chunk_m": SMALL_CHUNK_M, "large_chunk_m": LARGE_CHUNK_M, "small_visibility_end_m": SMALL_VISIBILITY_END_M}


func _build_entity(e: Dictionary, pos: Vector3) -> void:
	var node := Node3D.new()
	node.name = String(e["id"])
	node.position = pos
	var r: Array = e["rotation_deg"]
	var s: Array = e["scale"]
	node.rotation_degrees = Vector3(float(r[0]), float(r[1]), float(r[2]))
	node.scale = Vector3(float(s[0]), float(s[1]), float(s[2]))
	node.set_meta("entity_id", e["id"])
	node.set_meta("kind", e["kind"])
	var mi := MeshInstance3D.new()
	mi.name = "Mesh"
	mi.mesh = mesh_for(e["asset_id"])
	node.add_child(mi)
	# NPCs move every tick, so their body is animatable: it pushes the player instead of being teleported into them.
	var body: StaticBody3D
	if e["kind"] == "npc":
		var moving := AnimatableBody3D.new()
		moving.sync_to_physics = false   # its parent node is placed from the session every physics tick
		body = moving
	else:
		body = StaticBody3D.new()
	body.name = "Body"
	body.set_meta("entity_id", e["id"])
	PrefabBuilder.add_colliders(body, _prefabs[e["asset_id"]], Transform3D.IDENTITY)
	node.add_child(body)
	entity_bodies[e["id"]] = body
	if e["kind"] == "marker":
		var beam := CylinderMesh.new()
		beam.top_radius = 0.35
		beam.bottom_radius = 0.35
		beam.height = 60.0
		beam.radial_segments = 8
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mat.albedo_color = Color(0.957, 0.831, 0.318, 0.28)
		mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		var bi := MeshInstance3D.new()
		bi.name = "Beam"
		bi.mesh = beam
		bi.material_override = mat
		bi.position = Vector3(0, 30.0, 0)
		bi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		node.add_child(bi)
	if e.has("warmth_radius_m"):
		_show_used(node, "light")      # a warming fire (survival needs) burns from the start
	root.add_child(node)
	entity_nodes[e["id"]] = node


## A hostile that was just hit flashes white for a moment (called by the play scene on combat.hit).
func flash_entity(id: String, clock: float) -> void:
	_flash_until[id] = clock + HIT_FLASH_S


## The player setting "Reduce flashing": hit flashes are much fainter.
var reduce_flash := false


func _overlay(kind: String) -> StandardMaterial3D:
	var key := kind + (":calm" if reduce_flash else "")
	if not _overlays.has(key):
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		var strong := Color(1, 1, 1, 0.75) if kind == "hit" else Color(1.0, 0.25, 0.2, 0.55)
		mat.albedo_color = Color(strong, strong.a * 0.35) if reduce_flash else strong
		_overlays[key] = mat
	return _overlays[key]


func _flat_material(color: Color) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.albedo_color = color
	mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	mat.billboard_keep_scale = true
	mat.no_depth_test = true
	return mat


## A small bar over a hostile that has been damaged: dark backing, light fill as wide as the health that is left.
func _sync_health_bar(node: Node3D, fraction: float) -> void:
	var bar := node.get_node_or_null("HealthBar") as Node3D
	if fraction >= 0.999 or fraction <= 0.0:
		if bar != null:
			bar.visible = false
		return
	if bar == null:
		bar = Node3D.new()
		bar.name = "HealthBar"
		bar.position = Vector3(0, 1.95, 0)
		for layer: Array in [["Back", Color(0.05, 0.06, 0.08), 0.11, 0], ["Fill", Color(0.94, 0.38, 0.42), 0.07, 1]]:
			var quad := QuadMesh.new()
			quad.size = Vector2(HEALTH_BAR_WIDTH_M, float(layer[2]))
			var mi := MeshInstance3D.new()
			mi.name = String(layer[0])
			mi.mesh = quad
			var mat := _flat_material(layer[1])
			mat.render_priority = int(layer[3])
			mi.material_override = mat
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			bar.add_child(mi)
		node.add_child(bar)
	bar.visible = true
	(bar.get_node("Fill") as MeshInstance3D).scale = Vector3(clampf(fraction, 0.02, 1.0), 1, 1)


## Shows that a use step is done (data: use.effect). "light" adds a warm light and a small flame shape at the
## marker; any effect dims the marker's beam, since there is nothing left to do there.
func _show_used(node: Node3D, effect: String) -> void:
	var beam := node.get_node_or_null("Beam") as MeshInstance3D
	if beam != null and beam.material_override is StandardMaterial3D:
		var dimmed := (beam.material_override as StandardMaterial3D).duplicate() as StandardMaterial3D
		dimmed.albedo_color.a = 0.1
		beam.material_override = dimmed
	if effect != "light":
		return
	var lamp := OmniLight3D.new()
	lamp.name = "UseLight"
	lamp.position = Vector3(0, 1.4, 0)
	lamp.light_color = Color("#ffb86b")
	lamp.light_energy = 2.6
	lamp.omni_range = 16.0
	lamp.shadow_enabled = false
	node.add_child(lamp)
	var flame := CylinderMesh.new()
	flame.top_radius = 0.0
	flame.bottom_radius = 0.26
	flame.height = 0.8
	flame.radial_segments = 8
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.albedo_color = Color("#ffb347")
	var fi := MeshInstance3D.new()
	fi.name = "UseFlame"
	fi.mesh = flame
	fi.material_override = mat
	fi.position = Vector3(0, 0.7, 0)
	fi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	node.add_child(fi)


## Hides consumed entities, moves NPCs to their authoritative positions and shows their state: a hit flash, the
## wind-up before a hit (a red wash and a swell), a health bar once damaged, and the light of a finished use step.
func sync_entities(session: RefCounted) -> void:
	for id: String in entity_nodes.keys():
		var node: Node3D = entity_nodes[id]
		var ent: Dictionary = session.entities[id]
		var kind: String = ent["def"]["kind"]
		var visible := bool(ent["alive"]) or kind == "marker" or kind == "prop" or kind == "building"
		if node.visible != visible:
			node.visible = visible
			var body := node.get_node_or_null("Body") as StaticBody3D
			if body != null:
				body.process_mode = Node.PROCESS_MODE_INHERIT if visible else Node.PROCESS_MODE_DISABLED
		if kind == "marker" and bool(ent.get("used", false)) and not node.has_meta("used_shown"):
			node.set_meta("used_shown", true)
			_show_used(node, String(ent["def"].get("use", {}).get("effect", "none")))
		if kind == "npc" and visible:
			node.position = ent["position"]
			var mesh := node.get_node_or_null("Mesh") as MeshInstance3D
			var windup: float = session.npc.windup_progress(id) if session.npc != null else 0.0
			var overlay: Material = null
			if float(_flash_until.get(id, -1.0)) > session.clock:
				overlay = _overlay("hit")
			elif windup > 0.0:
				overlay = _overlay("windup")
			if mesh != null:
				if mesh.material_overlay != overlay:
					mesh.material_overlay = overlay
				mesh.scale = Vector3.ONE * (1.0 + 0.22 * windup)
			if session.attributes != null and session.attributes.pools.has(id):
				_sync_health_bar(node, session.attributes.health(id) / session.attributes.max_health(id))
