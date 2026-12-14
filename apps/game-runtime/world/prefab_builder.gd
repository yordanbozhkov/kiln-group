extends RefCounted
## Builds meshes and colliders from validated primitive prefab definitions (data only).

static var _opaque: StandardMaterial3D
static var _bright: StandardMaterial3D


static func opaque_material() -> StandardMaterial3D:
	if _opaque == null:
		_opaque = StandardMaterial3D.new()
		_opaque.vertex_color_use_as_albedo = true
		_opaque.vertex_color_is_srgb = true
		_opaque.roughness = 0.92
		_opaque.metallic_specular = 0.25
	return _opaque


static func bright_material() -> StandardMaterial3D:
	if _bright == null:
		_bright = StandardMaterial3D.new()
		_bright.vertex_color_use_as_albedo = true
		_bright.vertex_color_is_srgb = true
		_bright.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	return _bright


static func part_transform(part: Dictionary) -> Transform3D:
	var rot: Array = part.get("rot", [0, 0, 0])
	var basis := Basis.from_euler(Vector3(deg_to_rad(float(rot[0])), deg_to_rad(float(rot[1])), deg_to_rad(float(rot[2]))))
	var o: Array = part["offset"]
	return Transform3D(basis, Vector3(float(o[0]), float(o[1]), float(o[2])))


## `far` builds the distant version (review RT-16): the same shapes and colours with fewer sides, for props seen
## from far away where the extra sides cannot be told apart.
static func _primitive(part: Dictionary, far: bool = false) -> PrimitiveMesh:
	var s: Array = part["size"]
	match part["shape"]:
		"box":
			var b := BoxMesh.new()
			b.size = Vector3(float(s[0]), float(s[1]), float(s[2]))
			return b
		"cylinder", "cone":
			var c := CylinderMesh.new()
			c.bottom_radius = float(s[0])
			c.top_radius = 0.0 if part["shape"] == "cone" else float(s[0])
			c.height = float(s[1])
			c.radial_segments = 6 if far else 10
			c.rings = 1
			return c
		_:
			var sp := SphereMesh.new()
			sp.radius = float(s[0])
			sp.height = float(s[0]) * 2.0
			sp.radial_segments = 6 if far else 12
			sp.rings = 3 if far else 6
			return sp


static func build_mesh(prefab: Dictionary, far: bool = false) -> ArrayMesh:
	var sets := [
		{"v": PackedVector3Array(), "n": PackedVector3Array(), "c": PackedColorArray(), "i": PackedInt32Array()},
		{"v": PackedVector3Array(), "n": PackedVector3Array(), "c": PackedColorArray(), "i": PackedInt32Array()},
	]
	for part: Dictionary in prefab["parts"]:
		var target: Dictionary = sets[1] if part.has("emissive") else sets[0]
		var arrays := _primitive(part, far).get_mesh_arrays()
		var xf := part_transform(part)
		var color := Color.html(part["color"])
		var base: int = target["v"].size()
		var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var normals: PackedVector3Array = arrays[Mesh.ARRAY_NORMAL]
		for k in verts.size():
			target["v"].append(xf * verts[k])
			target["n"].append((xf.basis * normals[k]).normalized())
			target["c"].append(color)
		for idx: int in arrays[Mesh.ARRAY_INDEX]:
			target["i"].append(base + idx)
	var mesh := ArrayMesh.new()
	for k in 2:
		if sets[k]["v"].is_empty():
			continue
		var arr := []
		arr.resize(Mesh.ARRAY_MAX)
		arr[Mesh.ARRAY_VERTEX] = sets[k]["v"]
		arr[Mesh.ARRAY_NORMAL] = sets[k]["n"]
		arr[Mesh.ARRAY_COLOR] = sets[k]["c"]
		arr[Mesh.ARRAY_INDEX] = sets[k]["i"]
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
		mesh.surface_set_material(mesh.get_surface_count() - 1, opaque_material() if k == 0 else bright_material())
	return mesh


## Adds one collision shape per solid part, transformed by `xform` (instance transform).
static var _shape_cache: Dictionary = {}


## One shared Shape3D per (shape, size): thousands of identical props reuse a handful of resources.
static func _shape_for(part: Dictionary) -> Shape3D:
	var s: Array = part["size"]
	var key := "%s:%s" % [part["shape"], str(s)]
	if _shape_cache.has(key):
		return _shape_cache[key]
	var shape: Shape3D
	match part["shape"]:
		"box":
			var b := BoxShape3D.new()
			b.size = Vector3(float(s[0]), float(s[1]), float(s[2]))
			shape = b
		"cylinder", "cone":
			var c := CylinderShape3D.new()
			c.radius = float(s[0])
			c.height = float(s[1])
			shape = c
		_:
			var sp := SphereShape3D.new()
			sp.radius = float(s[0])
			shape = sp
	_shape_cache[key] = shape
	return shape


## Adds the solid parts as shapes of `body` itself, with no node per shape (review RT-16). For the thousands of props
## in a world this removes thousands of CollisionShape3D nodes; the physics engine gets the same shapes.
static func add_shapes(body: CollisionObject3D, prefab: Dictionary, xform: Transform3D) -> int:
	var added := 0
	for part: Dictionary in prefab["parts"]:
		if not part.get("solid", false):
			continue
		var owner_id := body.create_shape_owner(body)
		body.shape_owner_set_transform(owner_id, xform * part_transform(part))
		body.shape_owner_add_shape(owner_id, _shape_for(part))
		added += 1
	return added


static func add_colliders(body: CollisionObject3D, prefab: Dictionary, xform: Transform3D) -> void:
	for part: Dictionary in prefab["parts"]:
		if not part.get("solid", false):
			continue
		var node := CollisionShape3D.new()
		node.shape = _shape_for(part)
		node.transform = xform * part_transform(part)
		body.add_child(node)
