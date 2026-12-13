extends RefCounted
## Minimal JSON Schema (draft 2020-12 subset) interpreter for the Kiln contracts.
## Supports exactly the keywords the contracts use: type, enum, const, properties, required,
## additionalProperties:false, items, minItems/maxItems, minLength/maxLength, pattern, minimum/maximum,
## exclusiveMinimum, oneOf and $ref to sibling schema files. Unknown keywords fail closed.

const SUPPORTED := ["$schema", "$id", "title", "description", "type", "enum", "const", "properties", "required",
	"additionalProperties", "items", "minItems", "maxItems", "minLength", "maxLength", "pattern", "minimum",
	"maximum", "exclusiveMinimum", "oneOf", "$ref"]

var _schemas: Dictionary = {}
var _regex_cache: Dictionary = {}


func load_contract(file_name: String) -> bool:
	var text := FileAccess.get_file_as_string("res://contracts/" + file_name)
	if text.is_empty():
		return false
	var parsed: Variant = JSON.parse_string(text)
	if typeof(parsed) != TYPE_DICTIONARY:
		return false
	_schemas[file_name] = parsed
	return true


## Returns "" when valid, otherwise "<path>: <reason>" for the first violation.
func validate(file_name: String, value: Variant) -> String:
	if not _schemas.has(file_name) and not load_contract(file_name):
		return "schema %s unavailable" % file_name
	return _check(_schemas[file_name], value, "", 0)


func _is_int(v: Variant) -> bool:
	return typeof(v) == TYPE_INT or (typeof(v) == TYPE_FLOAT and is_finite(v) and v == floor(v))


func _is_num(v: Variant) -> bool:
	return typeof(v) == TYPE_INT or (typeof(v) == TYPE_FLOAT and is_finite(v))


func _check(schema: Dictionary, v: Variant, path: String, depth: int) -> String:
	if depth > 24:
		return path + ": nesting too deep"
	for key: String in schema.keys():
		if not SUPPORTED.has(key):
			return path + ": unsupported schema keyword " + key
	if schema.has("$ref"):
		var ref: String = schema["$ref"]
		if ref.contains("#") or ref.contains("/") or not ref.ends_with(".schema.json"):
			return path + ": unsupported $ref"
		if not _schemas.has(ref) and not load_contract(ref):
			return path + ": unresolved $ref " + ref
		return _check(_schemas[ref], v, path, depth + 1)
	if schema.has("oneOf"):
		var matches := 0
		var first_err := ""
		for sub: Dictionary in schema["oneOf"]:
			var e := _check(sub, v, path, depth + 1)
			if e.is_empty():
				matches += 1
			elif first_err.is_empty() or e.length() > first_err.length():
				first_err = e
		if matches != 1:
			return first_err if matches == 0 else path + ": matches more than one alternative"
	if schema.has("enum"):
		var found := false
		for option: Variant in schema["enum"]:
			if typeof(option) == TYPE_STRING and typeof(v) == TYPE_STRING and option == v:
				found = true
			elif _is_num(option) and _is_num(v) and float(option) == float(v):
				found = true
		if not found:
			return path + ": value not allowed"
	if schema.has("const") and str(schema["const"]) != str(v):
		return path + ": value not allowed"
	match schema.get("type", ""):
		"object":
			if typeof(v) != TYPE_DICTIONARY:
				return path + ": expected object"
			var props: Dictionary = schema.get("properties", {})
			for req: String in schema.get("required", []):
				if not v.has(req):
					return path + "/" + req + ": required"
			for key: Variant in v.keys():
				if typeof(key) != TYPE_STRING:
					return path + ": non-string key"
				if props.has(key):
					var e := _check(props[key], v[key], path + "/" + key, depth + 1)
					if not e.is_empty():
						return e
				elif schema.get("additionalProperties", true) == false:
					return path + "/" + key + ": unexpected property"
		"array":
			if typeof(v) != TYPE_ARRAY:
				return path + ": expected array"
			if v.size() < int(schema.get("minItems", 0)) or v.size() > int(schema.get("maxItems", 1000000)):
				return path + ": array length out of range"
			if schema.has("items"):
				for i in v.size():
					var e := _check(schema["items"], v[i], path + "/" + str(i), depth + 1)
					if not e.is_empty():
						return e
		"string":
			if typeof(v) != TYPE_STRING:
				return path + ": expected string"
			if v.length() < int(schema.get("minLength", 0)) or v.length() > int(schema.get("maxLength", 1000000)):
				return path + ": string length out of range"
			if schema.has("pattern"):
				var pattern: String = schema["pattern"]
				if not _regex_cache.has(pattern):
					var rx := RegEx.new()
					if rx.compile(pattern) != OK:
						return path + ": invalid pattern in schema"
					_regex_cache[pattern] = rx
				if (_regex_cache[pattern] as RegEx).search(v) == null:
					return path + ": string does not match pattern"
		"integer", "number":
			if schema["type"] == "integer" and not _is_int(v):
				return path + ": expected integer"
			if not _is_num(v):
				return path + ": expected finite number"
			if schema.has("minimum") and float(v) < float(schema["minimum"]):
				return path + ": below minimum"
			if schema.has("maximum") and float(v) > float(schema["maximum"]):
				return path + ": above maximum"
			if schema.has("exclusiveMinimum") and float(v) <= float(schema["exclusiveMinimum"]):
				return path + ": must be greater than minimum"
		"boolean":
			if typeof(v) != TYPE_BOOL:
				return path + ": expected boolean"
		"":
			pass
		_:
			return path + ": unsupported schema type"
	return ""
