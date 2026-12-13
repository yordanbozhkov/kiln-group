extends Node
## New game in Kiln Studio (docs/kiln/specs/02-new-game-flow.md). The same steps, capability registry and presets as
## the web app's /new: all of it is read from the local Kiln API this window was started by, so both surfaces show
## the same statuses. A choice marked Coming can be picked as a wish and is never built; an option this engine can't
## build is shown and can't be picked. Fire it creates the project, starts the build and shows the real job stages.

const T = preload("res://ui/quanta_theme.gd")
const Art = preload("res://ui/art.gd")

const SEVERITY := {"ready": 0, "preview": 1, "coming": 2, "unavailable": 3}
const STEPS: Array[Dictionary] = [
	{"id": "start", "label": "Start", "heading": "Start from a preset, or build your own", "groups": []},
	{"id": "camera", "label": "Camera", "heading": "How will players see the world?", "groups": [{"dimension": "camera"}]},
	{"id": "genre", "label": "Genre", "heading": "What kind of game is it?",
		"groups": [{"dimension": "genre"}, {"dimension": "loop", "heading": "What do players spend their time doing?"}]},
	{"id": "look", "label": "Look", "heading": "How should it look and feel?",
		"groups": [{"dimension": "art_style", "heading": "Art style"}, {"dimension": "time_of_day", "heading": "Time of day"},
			{"dimension": "weather", "heading": "Weather"}]},
	{"id": "world", "label": "World", "heading": "Where does it take place?",
		"groups": [{"dimension": "biome", "heading": "Biome"}, {"dimension": "world_size", "heading": "Size"},
			{"dimension": "structure", "heading": "Structure"}]},
	{"id": "players", "label": "Players", "heading": "Who plays it?", "groups": [{"dimension": "player_mode"}]},
	{"id": "platform", "label": "Platform", "heading": "Where will people play it?", "groups": [{"dimension": "platform"}]},
	{"id": "review", "label": "Review", "heading": "Ready to fire?", "groups": []},
]
const BLOCKED_REASON := "Remove or change the choices marked Coming to build this game."
const REGISTRY_FAILED := "Couldn't load the game options. Check that the local service is running, then try again."
const COMING_HINT := "Not built yet. Pick it and we'll note you want it."
const WISH_NOTE := "Not built yet. We'll note you want it."
const UNTITLED := "Untitled world"
const LIVE := ["queued", "running", "cancel_requested"]
## The same names the web app shows for each job stage (apps/platform-web/lib/format.ts).
const STAGE_LABELS := {
	"blueprint_validation": "Blueprint validation", "asset_resolution": "Asset resolution", "world_generation": "World generation",
	"compile": "Package compile", "runtime_validation": "Runtime load and Kiln Check", "delivery": "Delivery",
}
const STAGE_ACTIVITY := {
	"blueprint_validation": "Checking the blueprint.", "asset_resolution": "Gathering the assets.",
	"world_generation": "Shaping the terrain.", "compile": "Packing the game files.",
	"runtime_validation": "Playing it through to check every objective.", "delivery": "Setting it on the shelf.",
}
const CARD_W := 236.0

var args: Dictionary = {}

# connection to the local platform API (loopback only; the token arrives in the environment, never in arguments)
var _api := ""
var _token := ""
var _drafts := ""
var _session_tag := ""
var _request_n := 0

# what the API said
var registry: Dictionary = {}
var gallery: Array = []
var saved: Array = []
var stage_names: Array = []
var load_failed := false

# the builder's choices
var preset: Dictionary = {}
var source: Dictionary = {}          # the gallery or saved preset the choices came from; empty for the builder's own
var wishes: Array = []
var title_text := ""
var prompt_text := ""
var step := "start"
var touched := false

# the build
var view := "loading"               # loading | failed | steps | firing
var project: Dictionary = {}
var job: Dictionary = {}
var fire_error := ""
var _firing := false
var _polling := false
var _saving_name := false

# interface
var ui: CanvasLayer
var root: Control
var strip: HBoxContainer
var picked: HFlowContainer
var picked_panel: PanelContainer
var body: VBoxContainer
var scroll: ScrollContainer
var footer: HBoxContainer
var status_label: Label
var back_button: Button
var next_button: Button
var next_keycap: Control
var footer_hint: Label
var fire_button: Button
var title_field: LineEdit
var prompt_field: TextEdit
var confirm: ConfirmationDialog
var _cards: Array = []               # [{button, dimension, value}] for the step on screen
var _focus_key := ""

var selftest: Dictionary = {}


# ---- lifecycle --------------------------------------------------------------------------------------
func _ready() -> void:
	get_window().title = "New game · Kiln Studio"
	_api = String(args.get("api", ""))
	_drafts = String(args.get("drafts", "")).replace("\\", "/")
	_token = OS.get_environment("QUANTA_TOKEN")
	_session_tag = "%x%x" % [Time.get_ticks_usec(), randi()]
	get_tree().auto_accept_quit = false       # this screen decides when the window closes (see _notification)
	_build_chrome()
	var problem := _check_args()
	if not problem.is_empty():
		load_failed = true
		view = "failed"
		_render()
		_set_status(problem, T.ERROR)
		_emit({"state": "error", "code": "args.newgame"})
		if args.has("selftest"):
			_finish_selftest(false, problem)
		return
	await _load()
	_emit({"state": "ready" if not load_failed else "error", "mode": "newgame"})
	if args.has("selftest"):
		await _run_selftest()


func _check_args() -> String:
	# This window only ever talks to the loopback API it was started by.
	if not (_api.begins_with("http://127.0.0.1:") and _api.substr(17).is_valid_int()):
		return "Open New game from Kiln (New game > Open in Kiln Studio)."
	if _token.length() < 32 or _drafts.is_empty():
		return "Open New game from Kiln (New game > Open in Kiln Studio)."
	return ""


func _emit(payload: Dictionary) -> void:
	payload["quanta"] = "runtime"
	print(JSON.stringify(payload))


func _notification(what: int) -> void:
	if what != NOTIFICATION_WM_CLOSE_REQUEST:
		return
	# Closing the window is how the builder leaves, so it asks first once anything has been picked.
	if view == "steps" and touched and not args.has("selftest") and is_instance_valid(confirm) and ui.visible:
		confirm.title = "Leave without starting this game?"
		confirm.dialog_text = "Your choices will be lost."
		confirm.ok_button_text = "Leave"
		confirm.cancel_button_text = "Keep choosing"
		for c: Dictionary in confirm.confirmed.get_connections():
			confirm.confirmed.disconnect(c["callable"])
		confirm.confirmed.connect(_quit, CONNECT_ONE_SHOT)
		confirm.popup_centered()
		return
	_quit()


func _quit() -> void:
	_emit({"state": "exiting", "code": 0})
	get_tree().quit(0)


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


func _call(method: int, path: String, body: Variant = null, key: String = "") -> Dictionary:
	var http := HTTPRequest.new()
	http.timeout = 90.0
	add_child(http)
	var headers := PackedStringArray(["Authorization: Bearer " + _token, "Accept: application/json"])
	var payload := ""
	if method != HTTPClient.METHOD_GET:
		_request_n += 1
		headers.append("Content-Type: application/json")
		headers.append("Idempotency-Key: " + (key if not key.is_empty() else "newgame-%s-%d" % [_session_tag, _request_n]))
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


func _record(kind: String, subject: String = "") -> void:
	# Local usage counts only; the API keeps them in the local database. A failure never interrupts the builder.
	var body := {"kind": kind}
	if not subject.is_empty():
		body["subject"] = subject
	_call(HTTPClient.METHOD_POST, "/events", body)


func _load() -> void:
	view = "loading"
	load_failed = false
	_render()
	var reg := await _call(HTTPClient.METHOD_GET, "/capabilities/registry?engine=godot")
	var list := await _call(HTTPClient.METHOD_GET, "/presets")
	if not reg["ok"] or not list["ok"] or not reg["data"].has("options"):
		load_failed = true
		view = "failed"
		_render()
		return
	registry = reg["data"]
	gallery = list["data"].get("gallery", [])
	saved = list["data"].get("saved", [])
	var caps := await _call(HTTPClient.METHOD_GET, "/capabilities")
	if caps["ok"]:
		stage_names = caps["data"].get("job_stages", [])
	if preset.is_empty():
		_reset_choices()
		_record("newgame.opened", "studio")
	view = "steps"
	_render()


func _reload_presets() -> void:
	var list := await _call(HTTPClient.METHOD_GET, "/presets")
	if list["ok"]:
		gallery = list["data"].get("gallery", [])
		saved = list["data"].get("saved", [])


# ---- the choices (the same rules as apps/platform-web/lib/newgame.ts) -----------------------------------
func _reset_choices() -> void:
	preset = (registry["defaults"] as Dictionary).duplicate(true)
	source = {}
	wishes = []
	title_text = ""
	prompt_text = ""
	step = "start"
	touched = false
	fire_error = ""


static func _values(p: Dictionary, dimension: String) -> Array:
	match dimension:
		"camera": return [p["camera"]]
		"genre": return [p["genre"]]
		"loop": return (p["loops"] as Array).duplicate()
		"art_style": return [p["art_style"]]
		"time_of_day": return [p["mood"]["time_of_day"]]
		"weather": return [p["mood"]["weather"]]
		"biome": return [p["world"]["biome"]]
		"world_size": return [p["world"]["size"]]
		"structure": return [p["world"]["structure"]]
		"player_mode": return [p["players"]["mode"]]
		"platform": return (p["platforms"] as Array).duplicate()
	return []


static func _with_values(p: Dictionary, dimension: String, values: Array) -> Dictionary:
	var next := p.duplicate(true)
	var one: Variant = values[0] if not values.is_empty() else ""
	match dimension:
		"camera": next["camera"] = one
		"genre": next["genre"] = one
		"loop": next["loops"] = values.duplicate()
		"art_style": next["art_style"] = one
		"time_of_day": next["mood"]["time_of_day"] = one
		"weather": next["mood"]["weather"] = one
		"biome": next["world"]["biome"] = one
		"world_size": next["world"]["size"] = one
		"structure": next["world"]["structure"] = one
		"player_mode":
			if one == "single":
				next["players"] = {"mode": one}
			else:
				next["players"] = {"mode": one, "max_players": clampi(int(p["players"].get("max_players", 2)), 2, 64)}
		"platform": next["platforms"] = values.duplicate()
	return next


func _dim(id: String) -> Dictionary:
	for d: Dictionary in registry["dimensions"]:
		if d["id"] == id:
			return d
	return {"id": id, "label": id, "multiple": false}


func _options(dimension: String) -> Array:
	var out: Array = []
	for o: Dictionary in registry["options"]:
		if o["dimension"] == dimension:
			out.append(o)
	return out


func _option(dimension: String, value: String) -> Dictionary:
	for o: Dictionary in registry["options"]:
		if o["dimension"] == dimension and o["value"] == value:
			return o
	return {}


func _label(dimension: String, value: String) -> String:
	var o := _option(dimension, value)
	return String(o.get("label", value))


func _status_label(status: String) -> String:
	return String(registry["status_labels"].get(status, status))


func _buildable_status(status: String) -> bool:
	return int(SEVERITY.get(status, 3)) <= 1


## Picks a card. Returns "" when the choice changed, or the reason nothing changed.
func _pick(dimension: String, value: String) -> String:
	var option := _option(dimension, value)
	if option.is_empty():
		return "That option isn't in the capability registry."
	if option["status"] == "unavailable":
		var note := String(option["note"]) if option.get("note") != null else "Not available in this engine."
		return "%s: %s" % [option["label"], note]
	var dim := _dim(dimension)
	var current := _values(preset, dimension)
	var next: Array
	if not bool(dim.get("multiple", false)):
		if current[0] == value:
			return "kept"
		next = [value]
	elif current.has(value):
		if current.size() == 1:
			return "Keep at least one of %s." % String(dim["label"]).to_lower()
		next = current.filter(func(v: Variant) -> bool: return v != value)
	else:
		if dim.has("max") and current.size() >= int(dim["max"]):
			return "You can pick up to %d %s. Remove one to add another." % [int(dim["max"]), String(dim["label"]).to_lower()]
		# Keep registry order so the same set of choices always reads the same way.
		next = []
		for o: Dictionary in _options(dimension):
			if current.has(o["value"]) or o["value"] == value:
				next.append(o["value"])
	preset = _with_values(preset, dimension, next)
	# A wish is only for something that isn't chosen; choosing it again, or changing that choice, replaces it.
	wishes = wishes.filter(func(w: Dictionary) -> bool: return w["dimension"] != dimension or not _values(preset, dimension).has(w["value"]))
	touched = true
	return ""


func _choices(p: Dictionary) -> Array:
	var out: Array = []
	for d: Dictionary in registry["dimensions"]:
		for v: Variant in _values(p, d["id"]):
			out.append([d["id"], v])
	return out


func _same_choices(a: Dictionary, b: Dictionary) -> bool:
	return JSON.stringify(_choices(a)) == JSON.stringify(_choices(b)) \
		and int(a["players"].get("max_players", 0)) == int(b["players"].get("max_players", 0))


## The check (the same rule as the server's presets.check): the worst status decides; ready or preview can be built.
func _check(p: Dictionary = {}) -> Dictionary:
	if p.is_empty():
		p = preset
	var choices: Array = []
	var worst := "ready"
	for pair: Array in _choices(p):
		var o := _option(pair[0], pair[1])
		var c := {"dimension": pair[0], "value": pair[1], "label": o.get("label", pair[1]), "status": o.get("status", "unavailable"),
			"note": o.get("note", null)}
		choices.append(c)
		if int(SEVERITY[c["status"]]) > int(SEVERITY[worst]):
			worst = c["status"]
	var blocking := choices.filter(func(c: Dictionary) -> bool: return int(SEVERITY[c["status"]]) >= 2)
	return {"overall": worst, "can_generate": _buildable_status(worst), "choices": choices, "blocking": blocking,
		"limits": choices.filter(func(c: Dictionary) -> bool: return c["status"] == "preview"),
		"reason": _blocked_wording(blocking)}


## The server's wording for a blocked set of choices (presets.blocked_reason): names the statuses that block.
func _blocked_wording(blocking: Array) -> String:
	var marks: Array[String] = []
	for s: String in ["coming", "unavailable"]:
		if blocking.any(func(c: Dictionary) -> bool: return c["status"] == s):
			marks.append(_status_label(s))
	if marks.is_empty():
		return ""
	return "Remove or change the choices marked %s to build this game." % " or ".join(PackedStringArray(marks))


## The reason a check blocks building: its `reason` when the server (or the local check) gives one, else the
## long-standing message.
static func _reason_text(check: Variant) -> String:
	if typeof(check) == TYPE_DICTIONARY:
		var r: Variant = (check as Dictionary).get("reason")
		if typeof(r) == TYPE_STRING and not String(r).strip_edges().is_empty():
			return String(r)
	return BLOCKED_REASON


## A package reference from the API names a folder under the drafts directory: exactly 64 lowercase hex digits.
static func valid_package_ref(ref: Variant) -> bool:
	return typeof(ref) == TYPE_STRING and String(ref).length() == 64 \
		and RegEx.create_from_string("^[0-9a-f]{64}$").search(String(ref)) != null


static func _status_line(check: Dictionary) -> String:
	var blocking: int = (check["blocking"] as Array).size()
	var limits: int = (check["limits"] as Array).size()
	if blocking > 0:
		return "1 choice isn't built yet." if blocking == 1 else "%d choices aren't built yet." % blocking
	if limits > 0:
		return "Ready, with %d preview feature%s." % [limits, "" if limits == 1 else "s"]
	return "Everything here is ready to build."


func _step_of(dimension: String) -> Dictionary:
	for s: Dictionary in STEPS:
		for g: Dictionary in s["groups"]:
			if g["dimension"] == dimension:
				return s
	return STEPS[0]


func _prompt_placeholder() -> String:
	var loops: Array = []
	for l: Variant in preset["loops"]:
		loops.append(_label("loop", l).to_lower())
	var list := ""
	if loops.size() == 1:
		list = loops[0]
	elif loops.size() > 1:
		list = ", ".join(PackedStringArray(loops.slice(0, -1))) + " and " + String(loops[-1])
	var biome := _label("biome", preset["world"]["biome"]).to_lower()
	var time_value := String(preset["mood"]["time_of_day"])
	var when := "under an overcast sky" if time_value == "overcast" else ("by day" if time_value == "day" else "at " + _label("time_of_day", time_value).to_lower())
	return "%s %s %s game %s%s" % ["An" if biome.left(1) in ["a", "e", "i", "o", "u"] else "A", biome,
		_label("genre", preset["genre"]).to_lower(), when, (" with " + list) if not list.is_empty() else ""]


func _summary() -> String:
	return "%s %s, %s, %s, %s" % [_label("biome", preset["world"]["biome"]), _label("genre", preset["genre"]).to_lower(),
		_label("camera", preset["camera"]).to_lower(), _label("time_of_day", preset["mood"]["time_of_day"]).to_lower(),
		_label("world_size", preset["world"]["size"]).to_lower()]


## Swaps every choice that can't be built for one that can; the Coming ones become wishes.
func _make_buildable() -> void:
	for d: Dictionary in registry["dimensions"]:
		var id: String = d["id"]
		var values := _values(preset, id)
		var ok := func(v: Variant) -> bool: return _buildable_status(String(_option(id, v).get("status", "unavailable")))
		var blocked := values.filter(func(v: Variant) -> bool: return not ok.call(v))
		if blocked.is_empty():
			continue
		for v: Variant in blocked:
			if _option(id, v).get("status", "") == "coming" and not wishes.any(func(w: Dictionary) -> bool: return w["dimension"] == id and w["value"] == v):
				wishes.append({"dimension": id, "value": v})
		var fallback := _values(registry["defaults"], id).filter(ok)
		var first_ready: Variant = null
		for o: Dictionary in _options(id):
			if _buildable_status(o["status"]):
				first_ready = o["value"]
				break
		var kept := values.filter(ok)
		var replacement: Array
		if bool(d.get("multiple", false)):
			replacement = kept if not kept.is_empty() else (fallback if not fallback.is_empty() else ([first_ready] if first_ready != null else values))
		else:
			replacement = [fallback[0] if not fallback.is_empty() else (first_ready if first_ready != null else values[0])]
		preset = _with_values(preset, id, replacement)
	touched = true


## A random selection from Ready options only.
func _randomise() -> void:
	var next: Dictionary = (registry["defaults"] as Dictionary).duplicate(true)
	for d: Dictionary in registry["dimensions"]:
		var id: String = d["id"]
		var ready: Array = []
		for o: Dictionary in _options(id):
			if o["status"] == "ready":
				ready.append(o["value"])
		if ready.is_empty() or id == "platform":
			continue
		if not bool(d.get("multiple", false)):
			next = _with_values(next, id, [ready[randi() % ready.size()]])
			continue
		var count := 1 + randi() % mini(ready.size(), int(d.get("max", ready.size())))
		var pool := ready.duplicate()
		pool.shuffle()
		var chosen := pool.slice(0, count)
		next = _with_values(next, id, ready.filter(func(v: Variant) -> bool: return chosen.has(v)))
	preset = next
	source = {}
	wishes = []
	touched = true


## What is sent to the API: the source preset while its choices are unchanged, otherwise the builder's own selection.
func _for_request() -> Dictionary:
	if not source.is_empty() and _same_choices(preset, source):
		return source.duplicate(true)
	var out := preset.duplicate(true)
	out["preset_id"] = "custom"
	out["origin"] = "blank"
	for k: String in ["title", "pitch", "cover", "showcase_id", "tags"]:
		out.erase(k)
	return out


func _default_title() -> String:
	if not source.is_empty() and _same_choices(preset, source) and source.has("title"):
		return String(source["title"])
	return UNTITLED


# ---- actions ----------------------------------------------------------------------------------------
func _choose(dimension: String, value: String) -> void:
	var reason := _pick(dimension, value)
	_focus_key = "%s:%s" % [dimension, value]
	if reason == "kept":
		return
	if not reason.is_empty():
		_set_status(reason, T.WARNING)
		return
	var option := _option(dimension, value)
	if option["status"] == "coming" and _values(preset, dimension).has(value):
		_set_status("%s: %s" % [option["label"], WISH_NOTE], T.WARNING)
	else:
		_set_status("", T.TEXT_MUTED)
	_render()


func _apply_preset(entry: Dictionary) -> void:
	# Whatever was typed for the previous choices doesn't carry over to a preset: it brings its own title.
	title_field = null
	preset = (entry["preset"] as Dictionary).duplicate(true)
	source = (entry["preset"] as Dictionary).duplicate(true)
	wishes = []
	title_text = ""
	touched = true
	_record("newgame.preset_chosen", String(preset["preset_id"]))
	_go("review")


func _start_blank() -> void:
	_reset_choices()
	touched = true
	_go("camera")


func _start_over() -> void:
	_reset_choices()
	_set_status("", T.TEXT_MUTED)
	_render()


func _go(id: String) -> void:
	_keep_fields()
	step = id
	_focus_key = ""
	_set_status("", T.TEXT_MUTED)
	_render()
	scroll.scroll_vertical = 0


func _step_index() -> int:
	for i in STEPS.size():
		if STEPS[i]["id"] == step:
			return i
	return 0


func _next() -> void:
	if step == "review":
		_fire()
	elif step != "start":
		_go(STEPS[_step_index() + 1]["id"])


func _back() -> void:
	if view != "steps" or step == "start":
		return
	_go(STEPS[_step_index() - 1]["id"])


func _keep_fields() -> void:
	if is_instance_valid(title_field) and title_field.is_inside_tree():
		var typed := title_field.text.strip_edges()
		title_text = "" if typed == _default_title() else typed
	if is_instance_valid(prompt_field) and prompt_field.is_inside_tree():
		prompt_text = prompt_field.text


func _fire() -> void:
	_keep_fields()
	var check := _check()
	if _firing or not check["can_generate"]:
		if not check["can_generate"]:
			_set_status(_reason_text(check), T.WARNING)
		return
	_firing = true
	fire_error = ""
	if is_instance_valid(fire_button):
		fire_button.disabled = true
	var sent := _for_request()
	var body := {"preset": sent, "wishes": wishes, "name": title_text if not title_text.is_empty() else _default_title()}
	var text := prompt_text.strip_edges()
	if not text.is_empty():
		body["prompt"] = text.left(2000)
	# The same choices sent again are the same request, so a retry can't make a second project.
	var key := "newgame-%s-%x" % [_session_tag, JSON.stringify(_ints(body)).hash()]
	var res := await _call(HTTPClient.METHOD_POST, "/projects", body, key)
	if not res["ok"]:
		_firing = false
		if res["data"].get("code", "") == "preset.blocked":
			var details: Variant = res["data"].get("details")
			fire_error = _reason_text((details as Dictionary).get("check") if typeof(details) == TYPE_DICTIONARY else null)
		else:
			fire_error = _message(res)
		_render()
		return
	project = res["data"]
	_record("newgame.fired", String(sent["preset_id"]))
	view = "firing"
	job = {}
	_render()
	await _start_job()
	_firing = false


func _start_job() -> void:
	fire_error = ""
	var res := await _call(HTTPClient.METHOD_POST, "/projects/%s/jobs" % project["id"], {"expected_revision": int(project["current_revision"])})
	if not res["ok"]:
		fire_error = "“%s” was created, but the build didn't start: %s" % [project.get("name", "The project"), _message(res)]
		_render()
		return
	job = res["data"]
	_render()
	_poll()


func _poll() -> void:
	if _polling:
		return
	_polling = true
	while view == "firing" and not job.is_empty() and LIVE.has(String(job.get("state", ""))):
		await get_tree().create_timer(0.7).timeout
		var res := await _call(HTTPClient.METHOD_GET, "/jobs/%s" % job["id"])
		if res["ok"]:
			job = res["data"]
			fire_error = ""
		else:
			# Keep polling through a short outage: the job itself continues on the server.
			fire_error = _message(res)
		if view == "firing":
			_render()
	_polling = false


func _cancel_job() -> void:
	if job.is_empty():
		return
	var res := await _call(HTTPClient.METHOD_POST, "/jobs/%s/cancel" % job["id"], {})
	if res["ok"]:
		job = res["data"]
		_render()
	else:
		_set_status(_message(res), T.ERROR)


## Opens the project in the editor, in this window: compiles the draft the same way the editor does after a change.
func _open_in_studio() -> Node:
	var res := await _call(HTTPClient.METHOD_POST, "/projects/%s/draft" % project["id"], {})
	if not res["ok"]:
		_set_status("Could not open the project: %s" % _message(res), T.ERROR)
		return null
	var ref: Variant = res["data"].get("package_ref") if typeof(res["data"]) == TYPE_DICTIONARY else null
	if not valid_package_ref(ref):
		_set_status("Could not open the project: the API returned an invalid package reference", T.ERROR)
		return null
	var studio_script := load("res://studio/studio.gd") as GDScript
	if studio_script == null or not studio_script.can_instantiate():
		_set_status("The editor could not be loaded.", T.ERROR)
		return null
	var studio: Node = studio_script.new()
	studio.args = {"mode": "edit", "api": _api, "project": String(project["id"]), "drafts": _drafts,
		"package": _drafts.path_join(String(ref))}
	ui.visible = false
	get_tree().auto_accept_quit = true        # the editor closes the usual way
	get_parent().add_child(studio)
	if not args.has("selftest"):
		queue_free()
	return studio


func _save_preset(preset_name: String) -> void:
	var clean := " ".join(preset_name.split(" ", false))
	if clean.is_empty() or clean.length() > 48:
		_set_status("Give the preset a name of 1 to 48 characters.", T.WARNING)
		return
	var body := _for_request()
	body["title"] = clean
	var res := await _call(HTTPClient.METHOD_POST, "/presets", body)
	if not res["ok"]:
		_set_status(_message(res), T.ERROR)
		return
	_saving_name = false
	await _reload_presets()
	_render()
	_set_status("Saved “%s” to your presets." % clean, T.SUCCESS)


func _remove_preset(entry: Dictionary) -> void:
	var res := await _call(HTTPClient.METHOD_DELETE, "/presets/%s" % entry["preset"]["preset_id"], {})
	if not res["ok"]:
		_set_status(_message(res), T.ERROR)
		return
	await _reload_presets()
	_render()
	_set_status("Removed “%s” from your presets." % entry["preset"].get("title", "preset"), T.SUCCESS)


# ---- keyboard: 1–9 pick the n-th card, Enter goes on (or fires on Review), Esc goes back ----------------------
func _input(event: InputEvent) -> void:
	var key := event as InputEventKey
	if view != "steps" or key == null or not key.pressed or key.echo:
		return
	var focus := get_viewport().gui_get_focus_owner()
	var typing := focus is LineEdit or focus is TextEdit
	if key.keycode == KEY_ESCAPE:
		if typing:
			focus.release_focus()
		else:
			_back()
		get_viewport().set_input_as_handled()
		return
	if typing or key.ctrl_pressed or key.alt_pressed or key.meta_pressed:
		return
	if key.keycode == KEY_ENTER or key.keycode == KEY_KP_ENTER:
		# Space picks the focused card and Enter goes on, so the two keys never do the same thing. Any other
		# button (a preset, a chip, Back) keeps its own Enter.
		if focus is Button and not focus.has_meta("dimension"):
			return
		get_viewport().set_input_as_handled()
		_next()
		return
	var n := int(key.keycode) - KEY_0 if key.keycode >= KEY_1 and key.keycode <= KEY_9 else (int(key.keycode) - KEY_KP_0 if key.keycode >= KEY_KP_1 and key.keycode <= KEY_KP_9 else 0)
	if n >= 1 and not key.shift_pressed:
		if _pick_nth(n):
			get_viewport().set_input_as_handled()


func _pick_nth(n: int) -> bool:
	var def: Dictionary = STEPS[_step_index()]
	if (def["groups"] as Array).is_empty():
		return false
	var dimension: String = def["groups"][0]["dimension"]
	var focus := get_viewport().gui_get_focus_owner()
	if focus != null and focus.has_meta("dimension"):
		dimension = String(focus.get_meta("dimension"))
	var options := _options(dimension)
	if n > options.size():
		return false
	_choose(dimension, String(options[n - 1]["value"]))
	return true


# ---- interface --------------------------------------------------------------------------------------
func _build_chrome() -> void:
	ui = CanvasLayer.new()
	ui.layer = 5
	add_child(ui)
	root = Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.theme = T.build()
	ui.add_child(root)
	var bg := ColorRect.new()
	bg.color = T.NIGHT_SKY
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(bg)
	var margin := MarginContainer.new()
	margin.set_anchors_preset(Control.PRESET_FULL_RECT)
	for side: String in ["margin_left", "margin_right"]:
		margin.add_theme_constant_override(side, 28)
	margin.add_theme_constant_override("margin_top", 18)
	margin.add_theme_constant_override("margin_bottom", 16)
	root.add_child(margin)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 12)
	margin.add_child(column)

	var head := HBoxContainer.new()
	head.add_theme_constant_override("separation", 12)
	column.add_child(head)
	head.add_child(T.heading("New game", 24, T.SNOW))
	var crumb := T.label("Kiln Studio", 14, T.TEXT_MUTED)
	crumb.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	head.add_child(crumb)
	status_label = T.label("", 14, T.TEXT_MUTED)
	status_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	status_label.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	status_label.set("accessibility_live", 1)     # polite: status changes are announced
	head.add_child(status_label)

	strip = HBoxContainer.new()
	strip.add_theme_constant_override("separation", 6)
	column.add_child(strip)

	picked_panel = PanelContainer.new()
	picked_panel.add_theme_stylebox_override("panel", T.box(T.NIGHT_WELL, T.LINE, 12, 2, 10))
	column.add_child(picked_panel)
	var picked_box := VBoxContainer.new()
	picked_box.add_theme_constant_override("separation", 6)
	picked_panel.add_child(picked_box)
	picked_box.add_child(T.label("Picked settings", 12, T.TEXT_MUTED, 600))
	picked = HFlowContainer.new()
	picked.add_theme_constant_override("h_separation", 6)
	picked.add_theme_constant_override("v_separation", 6)
	picked_box.add_child(picked)

	scroll = ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.follow_focus = true
	column.add_child(scroll)
	body = VBoxContainer.new()
	body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	body.add_theme_constant_override("separation", 14)
	scroll.add_child(body)

	footer = HBoxContainer.new()
	footer.add_theme_constant_override("separation", 10)
	column.add_child(footer)
	back_button = _button("Back", "Go back a step (Esc)", _back)
	footer.add_child(back_button)
	footer.add_child(_keycap("Esc"))
	footer_hint = T.label("Arrow keys move between cards. Space picks one. 1 to 9 pick a card by number.", 13, T.TEXT_MUTED)
	footer_hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	footer_hint.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	var hint_holder := Control.new()
	hint_holder.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hint_holder.custom_minimum_size.y = 26
	footer.add_child(hint_holder)
	hint_holder.add_child(footer_hint)
	footer_hint.set_anchors_preset(Control.PRESET_FULL_RECT)
	next_keycap = _keycap("Enter")
	footer.add_child(next_keycap)
	next_button = _button("Next", "Go to the next step (Enter)", _next, true)
	footer.add_child(next_button)

	confirm = ConfirmationDialog.new()
	confirm.theme = root.theme
	ui.add_child(confirm)


func _button(text: String, tip: String, handler: Callable, primary := false) -> Button:
	var b := Button.new()
	b.text = text
	b.tooltip_text = tip
	b.custom_minimum_size = Vector2(0, 38)
	b.focus_mode = Control.FOCUS_ALL
	if primary:
		T.make_primary(b)
	b.pressed.connect(handler)
	return b


## A keycap that keeps its own height inside a taller row.
func _keycap(text: String) -> Control:
	var cap := T.keycap(text)
	cap.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	return cap


func _set_status(text: String, color: Color) -> void:
	status_label.text = text
	status_label.add_theme_color_override("font_color", color)


func _wrap(l: Label, width: float) -> Label:
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.custom_minimum_size.x = width
	return l


func _clear(node: Node) -> void:
	for child in node.get_children():
		node.remove_child(child)
		child.queue_free()


func _badge(text: String, status: String) -> Control:
	var p := PanelContainer.new()
	var color := T.ROSE if status == "unavailable" else (T.LANTERN if status == "preview" else T.HAZE)
	p.add_theme_stylebox_override("panel", T.box(Color(0, 0, 0, 0), color, 6, 2, 0))
	var m := MarginContainer.new()
	m.add_theme_constant_override("margin_left", 8)
	m.add_theme_constant_override("margin_right", 8)
	m.add_theme_constant_override("margin_top", 2)
	m.add_theme_constant_override("margin_bottom", 2)
	p.add_child(m)
	m.add_child(T.label(text, 12, T.SNOW, 600))
	p.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	p.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return p


## The radio or checkbox mark of a card, drawn so it doesn't depend on a glyph being in the font.
func _indicator(chosen: bool, square: bool) -> Control:
	var mark := Control.new()
	mark.custom_minimum_size = Vector2(18, 18)
	mark.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	mark.mouse_filter = Control.MOUSE_FILTER_IGNORE
	mark.draw.connect(func() -> void:
		var centre := Vector2(9, 9)
		if square:
			mark.draw_rect(Rect2(1, 1, 16, 16), T.FIRE if chosen else T.NIGHT_WELL, true)
			mark.draw_rect(Rect2(1, 1, 16, 16), T.FIRE if chosen else T.LINE_CONTROL, false, 2.0)
			if chosen:
				mark.draw_polyline(PackedVector2Array([Vector2(4.5, 9.5), Vector2(8, 13), Vector2(13.5, 5.5)]), T.NIGHT_SKY, 2.2)
		else:
			mark.draw_circle(centre, 8.0, T.FIRE if chosen else T.NIGHT_WELL)
			mark.draw_arc(centre, 8.0, 0.0, TAU, 28, T.FIRE if chosen else T.LINE_CONTROL, 2.0, true)
			if chosen:
				mark.draw_circle(centre, 3.4, T.NIGHT_SKY))
	return mark


## A dashed outline, for cards that aren't built yet. Drawn by the overlay itself; StyleBoxFlat has no dashes.
func _dashed(color: Color) -> Control:
	var overlay := Control.new()
	overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	overlay.draw.connect(func() -> void:
		var s := overlay.size
		for seg: Array in [[Vector2(1, 1), Vector2(s.x - 1, 1)], [Vector2(s.x - 1, 1), Vector2(s.x - 1, s.y - 1)],
				[Vector2(s.x - 1, s.y - 1), Vector2(1, s.y - 1)], [Vector2(1, s.y - 1), Vector2(1, 1)]]:
			overlay.draw_dashed_line(seg[0], seg[1], color, 2.0, 7.0))
	return overlay


## The click and focus layer of a card: a see-through button over the card's own content.
func _card_button(name_for_reader: String, description: String, tip: String, handler: Callable) -> Button:
	var b := Button.new()
	b.focus_mode = Control.FOCUS_ALL
	b.tooltip_text = tip
	b.add_theme_stylebox_override("normal", StyleBoxEmpty.new())
	b.add_theme_stylebox_override("disabled", StyleBoxEmpty.new())
	b.add_theme_stylebox_override("hover", T.box(Color(1, 1, 1, 0.04), Color(0, 0, 0, 0), 14, 0, 0))
	b.add_theme_stylebox_override("pressed", T.box(Color(0, 0, 0, 0.12), Color(0, 0, 0, 0), 14, 0, 0))
	b.add_theme_stylebox_override("focus", T.focus_ring(14))
	b.set("accessibility_name", name_for_reader)
	b.set("accessibility_description", description)
	b.pressed.connect(handler)
	return b


func _option_card(option: Dictionary, dim: Dictionary, index: int, with_art: bool) -> Control:
	var status: String = option["status"]
	var chosen := _values(preset, dim["id"]).has(option["value"])
	var card := PanelContainer.new()
	card.custom_minimum_size = Vector2(CARD_W, 0)
	var style := T.pressable(T.PANEL_RAISED, T.FIRE_SHADE, T.FIRE, false, 14, 0) if chosen \
		else T.box(T.PANEL, T.LINE_CONTROL if status == "ready" or status == "preview" else Color(0, 0, 0, 0), 14, 2, 0)
	style.content_margin_left = 0
	style.content_margin_right = 0
	style.content_margin_top = 0
	card.add_theme_stylebox_override("panel", style)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 0)
	column.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.add_child(column)
	var art_id := "option.%s.%s" % [dim["id"], option["value"]]
	if with_art and Art.has(art_id):
		column.add_child(Art.view(art_id, Vector2(CARD_W, 104), false))
	var pad := MarginContainer.new()
	for side: String in ["margin_left", "margin_right"]:
		pad.add_theme_constant_override(side, 12)
	pad.add_theme_constant_override("margin_top", 10)
	pad.add_theme_constant_override("margin_bottom", 12)
	pad.mouse_filter = Control.MOUSE_FILTER_IGNORE
	column.add_child(pad)
	var text := VBoxContainer.new()
	text.add_theme_constant_override("separation", 4)
	text.mouse_filter = Control.MOUSE_FILTER_IGNORE
	pad.add_child(text)
	var head := HBoxContainer.new()
	head.mouse_filter = Control.MOUSE_FILTER_IGNORE
	text.add_child(head)
	head.add_theme_constant_override("separation", 8)
	head.add_child(_indicator(chosen, bool(dim.get("multiple", false))))
	var title := T.heading(String(option["label"]), 14, T.SNOW)
	title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	head.add_child(title)
	if index < 9:
		head.add_child(T.keycap(str(index + 1), 11))
	var note := ""
	if status == "coming" and chosen:
		note = WISH_NOTE
	elif option.get("note") != null:
		note = String(option["note"])
	var description := String(option["description"])
	if not description.ends_with("."):
		description += "."
	text.add_child(_wrap(T.label(description, 13, T.MIST), CARD_W - 24))
	if not note.is_empty():
		text.add_child(_wrap(T.label(note if note.ends_with(".") else note + ".", 12, T.HAZE), CARD_W - 24))
	if status != "ready":
		text.add_child(_badge(_status_label(status), status))
	if status == "unavailable":
		column.modulate = Color(1, 1, 1, 0.6)
	if not chosen and (status == "coming" or status == "unavailable"):
		card.add_child(_dashed(T.LINE_CONTROL))
	var reader := String(option["label"]) if status == "ready" else "%s, %s" % [option["label"], _status_label(status).to_lower()]
	var tip := COMING_HINT if status == "coming" else (note if status == "unavailable" else "")
	var b := _card_button(reader + (", selected" if chosen else ""), description + (" " + note if not note.is_empty() else ""), tip,
		_choose.bind(String(dim["id"]), String(option["value"])))
	b.set_meta("dimension", dim["id"])
	b.set_meta("value", option["value"])
	card.add_child(b)
	_cards.append({"button": b, "dimension": dim["id"], "value": option["value"], "status": status, "chosen": chosen})
	return card


func _preset_card(entry: Dictionary, removable: bool) -> Control:
	var p: Dictionary = entry["preset"]
	var check := _check(p)
	var blocked: bool = not check["can_generate"]
	var card := PanelContainer.new()
	card.custom_minimum_size = Vector2(292, 0)
	var style := T.box(T.PANEL, Color(0, 0, 0, 0) if blocked else T.LINE_CONTROL, 14, 2, 0)
	card.add_theme_stylebox_override("panel", style)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 0)
	column.mouse_filter = Control.MOUSE_FILTER_IGNORE
	card.add_child(column)
	var cover := "cover.%s" % p["preset_id"]
	if not Art.has(cover):
		cover = "option.biome.%s" % p["world"]["biome"]
	if Art.has(cover):
		column.add_child(Art.view(cover, Vector2(292, 150)))
	var pad := MarginContainer.new()
	for side: String in ["margin_left", "margin_right", "margin_top", "margin_bottom"]:
		pad.add_theme_constant_override(side, 12)
	pad.mouse_filter = Control.MOUSE_FILTER_IGNORE
	column.add_child(pad)
	var text := VBoxContainer.new()
	text.add_theme_constant_override("separation", 5)
	text.mouse_filter = Control.MOUSE_FILTER_IGNORE
	pad.add_child(text)
	var title := String(p.get("title", "Your preset"))
	text.add_child(_wrap(T.heading(title, 15, T.SNOW), 268))
	text.add_child(_wrap(T.label(String(p.get("pitch", entry.get("summary", ""))), 13, T.MIST), 268))
	text.add_child(T.label("%s · %s · %s" % [_label("biome", p["world"]["biome"]), _label("genre", p["genre"]),
		_label("time_of_day", p["mood"]["time_of_day"])], 12, T.HAZE, 600))
	if check["overall"] != "ready":
		text.add_child(_badge(_status_label(check["overall"]), check["overall"]))
	if blocked:
		var names: Array = []
		for c: Dictionary in check["blocking"]:
			if not names.has(c["label"]):
				names.append(c["label"])
		var shown := ", ".join(PackedStringArray(names.slice(0, 3))) + (" and %d more" % (names.size() - 3) if names.size() > 3 else "")
		text.add_child(_wrap(T.label("%s %s built yet." % [shown, "isn't" if names.size() == 1 else "aren't"], 12, T.HAZE), 268))
		card.add_child(_dashed(T.LINE_CONTROL))
	var reader := title if check["overall"] == "ready" else "%s, %s" % [title, _status_label(check["overall"]).to_lower()]
	var b := _card_button(reader, String(p.get("pitch", "")), "Use this preset and go to Review", _apply_preset.bind(entry))
	b.set_meta("preset", p["preset_id"])
	card.add_child(b)
	if not removable:
		return card
	var holder := VBoxContainer.new()
	holder.add_theme_constant_override("separation", 6)
	holder.add_child(card)
	var remove := _button("Remove", "Remove this preset from your presets", func() -> void:
		confirm.title = "Remove “%s”?" % title
		confirm.dialog_text = "Projects made from this preset are kept. This can't be undone."
		confirm.ok_button_text = "Remove preset"
		confirm.cancel_button_text = "Cancel"
		for c: Dictionary in confirm.confirmed.get_connections():
			confirm.confirmed.disconnect(c["callable"])
		confirm.confirmed.connect(_remove_preset.bind(entry), CONNECT_ONE_SHOT)
		confirm.popup_centered())
	remove.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	remove.set("accessibility_name", "Remove %s" % title)
	holder.add_child(remove)
	return holder


func _render() -> void:
	_cards = []
	_clear(body)
	_clear(strip)
	_clear(picked)
	title_field = null
	prompt_field = null
	fire_button = null
	var stepping := view == "steps"
	strip.visible = stepping
	footer.visible = stepping and step != "start"
	picked_panel.visible = stepping and step != "start" and step != "review"
	match view:
		"loading":
			body.add_child(T.label("Loading the game options", 15, T.MIST))
		"failed":
			_render_failed()
		"firing":
			_render_firing()
		_:
			_render_strip()
			if picked_panel.visible:
				_render_picked()
			if step == "start":
				_render_start()
			elif step == "review":
				_render_review()
			else:
				_render_choices()
			var choosing := step != "start" and step != "review"
			if choosing:
				var following: Dictionary = STEPS[_step_index() + 1]
				next_button.text = "Review" if following["id"] == "review" else "Next: %s" % following["label"]
			next_button.visible = choosing
			next_keycap.visible = choosing
			footer_hint.visible = choosing
	_restore_focus.call_deferred()


func _restore_focus() -> void:
	for c: Dictionary in _cards:
		if "%s:%s" % [c["dimension"], c["value"]] == _focus_key and is_instance_valid(c["button"]):
			(c["button"] as Button).grab_focus()
			return
	if view == "steps" and step != "start" and step != "review":
		for c: Dictionary in _cards:
			if c["chosen"] and is_instance_valid(c["button"]):
				(c["button"] as Button).grab_focus()
				return


func _render_failed() -> void:
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 10)
	body.add_child(box)
	if Art.has("scene.service-down"):
		box.add_child(Art.view("scene.service-down", Vector2(360, 200)))
	box.add_child(T.heading("Couldn't load the game options", 19, T.SNOW))
	box.add_child(T.label(REGISTRY_FAILED.replace("Couldn't load the game options. ", ""), 14, T.MIST))
	var retry := _button("Try again", "Load the game options again", func() -> void: _load(), true)
	retry.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	box.add_child(retry)
	retry.grab_focus.call_deferred()


func _render_strip() -> void:
	var check := _check()
	var current := _step_index()
	for i in STEPS.size():
		var s: Dictionary = STEPS[i]
		var blocked := false
		for c: Dictionary in check["blocking"]:
			if _step_of(c["dimension"])["id"] == s["id"]:
				blocked = true
		var b := _button("%d  %s" % [i + 1, s["label"]], "Go to %s" % s["label"], _go.bind(String(s["id"])))
		b.custom_minimum_size = Vector2(0, 34)
		if i == current:
			b.add_theme_stylebox_override("normal", T.pressable(T.PANEL_RAISED, T.FIRE_SHADE, T.FIRE))
		elif blocked:
			b.add_theme_stylebox_override("normal", T.pressable(T.PANEL_RAISED, T.NIGHT_WELL, T.ROSE))
		elif i < current:
			b.add_theme_stylebox_override("normal", T.pressable(T.PANEL_RAISED, T.NIGHT_WELL, T.MEADOW))
		b.set("accessibility_name", "%s%s%s" % [s["label"], ", current step" if i == current else (", done" if i < current else ""),
			", has a choice that isn't built yet" if blocked else ""])
		strip.add_child(b)


func _render_picked() -> void:
	for c: Dictionary in _check()["choices"]:
		var blocked: bool = int(SEVERITY[c["status"]]) >= 2
		var text := String(c["label"]) if c["status"] == "ready" else "%s · %s" % [c["label"], _status_label(c["status"])]
		var s := _step_of(c["dimension"])
		var b := _button(text, "Change in %s" % s["label"], _go.bind(String(s["id"])))
		b.custom_minimum_size = Vector2(0, 28)
		b.add_theme_font_size_override("font_size", 12)
		var outline := T.ROSE if blocked else T.LINE_CONTROL
		b.add_theme_stylebox_override("normal", T.box(T.PANEL, outline, 14, 2, 6))
		b.add_theme_stylebox_override("hover", T.box(T.PANEL_RAISED, outline, 14, 2, 6))
		b.add_theme_stylebox_override("pressed", T.box(T.PANEL_RAISED, outline, 14, 2, 6))
		b.set("accessibility_name", "%s: %s. Change in %s" % [_dim(c["dimension"])["label"], text, s["label"]])
		picked.add_child(b)


func _render_start() -> void:
	body.add_child(T.heading(STEPS[0]["heading"], 19, T.SNOW))
	var blank := PanelContainer.new()
	blank.custom_minimum_size = Vector2(292, 0)
	blank.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	blank.add_theme_stylebox_override("panel", T.box(T.PANEL, Color(0, 0, 0, 0), 14, 2, 0))
	var blank_pad := MarginContainer.new()
	for side: String in ["margin_left", "margin_right", "margin_top", "margin_bottom"]:
		blank_pad.add_theme_constant_override(side, 14)
	blank_pad.mouse_filter = Control.MOUSE_FILTER_IGNORE
	blank.add_child(blank_pad)
	var blank_text := VBoxContainer.new()
	blank_text.mouse_filter = Control.MOUSE_FILTER_IGNORE
	blank_pad.add_child(blank_text)
	blank_text.add_child(T.heading("Blank game", 15, T.SNOW))
	blank_text.add_child(T.label("Choose everything yourself", 13, T.MIST))
	blank.add_child(_dashed(T.LINE_CONTROL))
	var blank_button := _card_button("Blank game", "Choose everything yourself", "Start at Camera", _start_blank)
	blank.add_child(blank_button)
	body.add_child(blank)
	if touched:
		var resume := _button("Review your choices in progress", "Go back to Review", _go.bind("review"))
		resume.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
		body.add_child(resume)
	if not saved.is_empty():
		body.add_child(T.heading("Yours", 16, T.SNOW))
		var mine := HFlowContainer.new()
		mine.add_theme_constant_override("h_separation", 14)
		mine.add_theme_constant_override("v_separation", 14)
		body.add_child(mine)
		for entry: Dictionary in saved:
			mine.add_child(_preset_card(entry, true))
	body.add_child(T.heading("Kiln gallery", 16, T.SNOW))
	body.add_child(T.label("A preset fills in every choice and takes you to Review. You can change any of them there.", 13, T.TEXT_MUTED))
	var grid := HFlowContainer.new()
	grid.add_theme_constant_override("h_separation", 14)
	grid.add_theme_constant_override("v_separation", 14)
	body.add_child(grid)
	# Ready first, then Preview, then the ones that aren't built yet (the order the API already gives).
	for entry: Dictionary in gallery:
		grid.add_child(_preset_card(entry, false))
	blank_button.grab_focus.call_deferred()


func _render_choices() -> void:
	var def: Dictionary = STEPS[_step_index()]
	body.add_child(T.heading(def["heading"], 19, T.SNOW))
	for g: Dictionary in def["groups"]:
		var dim := _dim(g["dimension"])
		var options := _options(g["dimension"])
		var head := HBoxContainer.new()
		head.add_theme_constant_override("separation", 10)
		body.add_child(head)
		if g.has("heading"):
			head.add_child(T.heading(g["heading"], 15, T.SNOW))
		if bool(dim.get("multiple", false)):
			head.add_child(T.label("%d of %d %s" % [_values(preset, dim["id"]).size(), int(dim.get("max", options.size())), String(dim["label"]).to_lower()], 13, T.TEXT_MUTED))
		var with_art := false
		var placeholder := false
		for o: Dictionary in options:
			var id := "option.%s.%s" % [dim["id"], o["value"]]
			if Art.has(id):
				with_art = true
				placeholder = placeholder or Art.is_placeholder(id)
		if placeholder:
			# The pictures on these cards are too small to carry the tag each, so the group says it once.
			head.add_child(_badge(Art.TAG_TEXT, "coming"))
		var grid := HFlowContainer.new()
		grid.add_theme_constant_override("h_separation", 12)
		grid.add_theme_constant_override("v_separation", 12)
		grid.set("accessibility_name", String(dim["label"]))
		body.add_child(grid)
		for i in options.size():
			grid.add_child(_option_card(options[i], dim, i, with_art))
	if step == "players" and String(preset["players"]["mode"]) != "single":
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 10)
		body.add_child(row)
		row.add_child(T.label("Players at once", 14, T.SNOW, 600))
		var spin := SpinBox.new()
		spin.min_value = 2
		spin.max_value = 64
		spin.step = 1
		spin.value = int(preset["players"].get("max_players", 2))
		spin.suffix = "players"
		spin.value_changed.connect(func(v: float) -> void:
			preset["players"]["max_players"] = clampi(int(v), 2, 64)
			touched = true)
		row.add_child(spin)


func _render_review() -> void:
	var check := _check()
	var blocked: bool = not check["can_generate"]
	var columns := HBoxContainer.new()
	columns.add_theme_constant_override("separation", 22)
	body.add_child(columns)

	# left: the game card
	var card := PanelContainer.new()
	card.custom_minimum_size = Vector2(440, 0)
	card.add_theme_stylebox_override("panel", T.box(T.PANEL, T.LINE_CONTROL, 14, 2, 0))
	columns.add_child(card)
	var left := VBoxContainer.new()
	left.add_theme_constant_override("separation", 0)
	card.add_child(left)
	var unchanged := not source.is_empty() and _same_choices(preset, source)
	var cover := "cover.%s" % source["preset_id"] if unchanged else ""
	if cover.is_empty() or not Art.has(cover):
		cover = "option.biome.%s" % preset["world"]["biome"]
	if Art.has(cover):
		left.add_child(Art.view(cover, Vector2(440, 200)))
	var pad := MarginContainer.new()
	for side: String in ["margin_left", "margin_right", "margin_top", "margin_bottom"]:
		pad.add_theme_constant_override(side, 14)
	left.add_child(pad)
	var info := VBoxContainer.new()
	info.add_theme_constant_override("separation", 8)
	pad.add_child(info)
	info.add_child(T.label("Title", 13, T.SNOW, 600))
	title_field = LineEdit.new()
	title_field.max_length = 48
	title_field.text = title_text if not title_text.is_empty() else _default_title()
	title_field.set("accessibility_name", "Title")
	info.add_child(title_field)
	info.add_child(T.label("Up to 48 characters. You can rename the game later.", 12, T.TEXT_MUTED))
	var origin_line := "Your own selection: %s." % _summary()
	if unchanged:
		origin_line = ("Gallery preset: %s." if source.get("origin", "") == "kiln_gallery" else "Your preset: %s.") % source.get("title", "")
	info.add_child(_wrap(T.label(origin_line, 13, T.MIST), 400))
	for s: Dictionary in STEPS:
		if (s["groups"] as Array).is_empty():
			continue
		var row := HBoxContainer.new()
		row.add_theme_constant_override("separation", 8)
		info.add_child(row)
		var name_label := T.label(s["label"], 13, T.TEXT_MUTED)
		name_label.custom_minimum_size.x = 70
		row.add_child(name_label)
		var chips := HFlowContainer.new()
		chips.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		chips.add_theme_constant_override("h_separation", 6)
		chips.add_theme_constant_override("v_separation", 6)
		row.add_child(chips)
		for c: Dictionary in check["choices"]:
			if _step_of(c["dimension"])["id"] != s["id"]:
				continue
			var chip_blocked: bool = int(SEVERITY[c["status"]]) >= 2
			var text := String(c["label"]) if c["status"] == "ready" else "%s · %s" % [c["label"], _status_label(c["status"])]
			var chip := _button(text, "Change in %s" % s["label"], _go.bind(String(s["id"])))
			chip.custom_minimum_size = Vector2(0, 28)
			chip.add_theme_font_size_override("font_size", 12)
			var outline := T.ROSE if chip_blocked else T.LINE_CONTROL
			for state: String in ["normal", "hover", "pressed"]:
				chip.add_theme_stylebox_override(state, T.box(T.PANEL if state == "normal" else T.PANEL_RAISED, outline, 14, 2, 6))
			chip.set("accessibility_name", "%s: %s. Change in %s" % [_dim(c["dimension"])["label"], text, s["label"]])
			chips.add_child(chip)
	if not wishes.is_empty():
		var names: Array = []
		for w: Dictionary in wishes:
			names.append(_label(w["dimension"], w["value"]))
		info.add_child(_wrap(T.label("Noted as wishes, not built: %s." % ", ".join(PackedStringArray(names)), 13, T.MIST), 400))

	# right: status, limits, the first prompt and the actions
	var right := VBoxContainer.new()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	right.add_theme_constant_override("separation", 12)
	columns.add_child(right)
	right.add_child(T.heading(STEPS[-1]["heading"], 19, T.SNOW))
	right.add_child(T.heading(_status_line(check), 15, T.ROSE if blocked else (T.LANTERN if not (check["limits"] as Array).is_empty() else T.MEADOW)))
	for c: Dictionary in check["choices"]:
		if c["status"] == "ready":
			continue
		var note := String(c["note"]) if c.get("note") != null else ""
		right.add_child(_wrap(T.label("%s (%s). %s" % [c["label"], _status_label(c["status"]), note], 13, T.MIST), 420))
	if blocked:
		var swap := _button("Use what's ready instead", "Swap each choice marked Coming for one that is ready. Kiln notes that you want it.", func() -> void:
			_keep_fields()
			_make_buildable()
			_render())
		swap.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
		right.add_child(swap)
	var console := PanelContainer.new()
	console.add_theme_stylebox_override("panel", T.box(T.NIGHT_WELL, T.LINE_CONTROL, 14, 2, 14))
	right.add_child(console)
	var console_box := VBoxContainer.new()
	console_box.add_theme_constant_override("separation", 8)
	console.add_child(console_box)
	console_box.add_child(T.heading("What should we fire up?", 15, T.FIRE))
	prompt_field = TextEdit.new()
	prompt_field.custom_minimum_size = Vector2(0, 76)
	prompt_field.placeholder_text = _prompt_placeholder()
	prompt_field.text = prompt_text
	prompt_field.wrap_mode = TextEdit.LINE_WRAPPING_BOUNDARY
	prompt_field.set("accessibility_name", "What should we fire up?")
	prompt_field.add_theme_stylebox_override("normal", T.box(T.NIGHT_SKY, T.LINE_CONTROL, 10, 2, 8))
	prompt_field.add_theme_stylebox_override("focus", T.box(T.NIGHT_SKY, T.LANTERN, 10, 2, 8))
	prompt_field.add_theme_color_override("font_color", T.SNOW)
	prompt_field.add_theme_color_override("font_placeholder_color", T.HAZE)
	prompt_field.add_theme_color_override("caret_color", T.LANTERN)
	prompt_field.add_theme_font_size_override("font_size", 15)
	console_box.add_child(prompt_field)
	console_box.add_child(_wrap(T.label("Optional. Your choices decide the game; a description adds detail and can't override them.", 12, T.TEXT_MUTED), 420))
	var fire_row := HBoxContainer.new()
	fire_row.add_theme_constant_override("separation", 8)
	console_box.add_child(fire_row)
	fire_button = _button("Fire it", _reason_text(check) if blocked else "Create the game and start the build (Enter)", _fire, true)
	fire_button.disabled = blocked or _firing
	fire_button.custom_minimum_size = Vector2(140, 44)
	fire_row.add_child(fire_button)
	fire_row.add_child(_keycap("Enter"))
	if blocked:
		console_box.add_child(_wrap(T.label(_reason_text(check), 13, T.MIST), 420))
	if not fire_error.is_empty():
		var err := PanelContainer.new()
		err.add_theme_stylebox_override("panel", T.box(Color(T.ROSE, 0.1), T.ROSE, 10, 2, 10))
		right.add_child(err)
		var err_box := VBoxContainer.new()
		err.add_child(err_box)
		err_box.add_child(T.heading("The game wasn't created", 14, T.SNOW))
		err_box.add_child(_wrap(T.label("%s Your choices are still here." % fire_error, 13, T.SNOW), 420))
		var again := _button("Try again", "Send the same choices again", _fire)
		again.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
		err_box.add_child(again)
	var actions := HFlowContainer.new()
	actions.add_theme_constant_override("h_separation", 8)
	actions.add_theme_constant_override("v_separation", 8)
	right.add_child(actions)
	if _saving_name:
		var name_field := LineEdit.new()
		name_field.max_length = 48
		name_field.placeholder_text = "Preset name"
		name_field.custom_minimum_size.x = 220
		name_field.text = "" if title_field.text == UNTITLED else title_field.text
		name_field.set("accessibility_name", "Preset name")
		actions.add_child(name_field)
		actions.add_child(_button("Save preset", "Save these choices under this name", func() -> void: _save_preset(name_field.text)))
		actions.add_child(_button("Cancel", "Don't save a preset", func() -> void:
			_saving_name = false
			_keep_fields()
			_render()))
		name_field.grab_focus.call_deferred()
	else:
		actions.add_child(_button("Save these choices as a preset", "Keep these choices under Yours", func() -> void:
			_saving_name = true
			_keep_fields()
			_render()))
	actions.add_child(_button("Randomise", "Pick at random from Ready options only", func() -> void:
		_keep_fields()
		_randomise()
		_render()))
	actions.add_child(_button("Start over", "Clear every choice and go back to Start", _start_over))
	right.add_child(T.label("Randomise picks from Ready options only.", 12, T.TEXT_MUTED))


## The firing loader: one picture per real job state and the stages the worker recorded. Never a percentage.
func _render_firing() -> void:
	var state := String(job.get("state", "queued"))
	var stages: Array = job.get("stages", [])
	var stage_of := {}
	var finished := 0
	var running := ""
	var checked := false
	for s: Dictionary in stages:
		stage_of[s["name"]] = s
		if s["state"] == "succeeded" or s["state"] == "skipped":
			finished += 1
		if s["state"] == "running":
			running = s["name"]
		if s["name"] == "runtime_validation" and s["state"] == "succeeded":
			checked = true
	if running.is_empty() and job.get("stage") != null:
		running = String(job["stage"])
	var live := LIVE.has(state)
	var art_stage := "ready" if state == "succeeded" else ("failed" if state == "failed" else ("cancelled" if state == "cancelled" else ("describe" if state == "queued" or job.is_empty() else "firing")))
	var names := stage_names if not stage_names.is_empty() else stages.map(func(s: Dictionary) -> String: return s["name"])
	var title := "Waiting for the kiln"
	match state:
		"succeeded": title = "Fired and ready to play." if checked else "Compiled. Not checked in the runtime."
		"failed": title = "Firing stopped"
		"cancelled": title = "Cancelled"
		"cancel_requested": title = "Cancelling after the current stage"
		"running": title = "Firing your world."
	var centre := VBoxContainer.new()
	centre.alignment = BoxContainer.ALIGNMENT_CENTER
	centre.add_theme_constant_override("separation", 10)
	centre.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	centre.custom_minimum_size.x = 560
	body.add_child(centre)
	var art_id := "firing.%s" % art_stage
	if Art.has(art_id):
		var picture := Art.view(art_id, Vector2(160, 160), false, false)
		picture.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
		centre.add_child(picture)
		if Art.is_placeholder(art_id):
			# Too small to carry the tag in its corner, so it sits under the picture.
			var tag := _badge(Art.TAG_TEXT, "coming")
			tag.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
			centre.add_child(tag)
	var heading := T.heading(title, 20, T.SNOW)
	heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	centre.add_child(heading)
	centre.add_child(_centred(T.label("“%s”" % project.get("name", ""), 14, T.MIST)))
	if live and not running.is_empty():
		centre.add_child(_centred(T.label("%s Stage %d of %d." % [STAGE_ACTIVITY.get(running, STAGE_LABELS.get(running, running)),
			mini(finished + 1, names.size()), names.size()], 14, T.MIST)))
	if live:
		var bar := ProgressBar.new()
		bar.show_percentage = false
		bar.max_value = maxi(1, names.size())
		bar.value = finished
		bar.custom_minimum_size = Vector2(0, 10)
		bar.set("accessibility_name", "Stages finished")
		centre.add_child(bar)
	for stage_name: String in names:
		var s: Dictionary = stage_of.get(stage_name, {})
		var s_state := String(s.get("state", "pending"))
		var detail := String(s.get("detail", "")) if not s.is_empty() else ("Waiting" if live else "Not run")
		if detail.is_empty() and s_state == "running":
			detail = "In progress"
		var color := T.MEADOW if s_state == "succeeded" else (T.ROSE if s_state == "failed" else (T.SNOW if s_state == "running" else T.HAZE))
		# The state is written out as a word, so colour is never the only signal.
		centre.add_child(_wrap(T.label("%s: %s%s" % [STAGE_LABELS.get(stage_name, stage_name), s_state, (" · " + detail) if not detail.is_empty() else ""], 13, color), 540))
	if not fire_error.is_empty():
		centre.add_child(_wrap(T.label(fire_error, 13, T.ROSE), 540))
	if state == "failed" and job.get("error") != null:
		centre.add_child(_wrap(T.label("%s (%s)" % [job["error"].get("message", "The build failed"), job["error"].get("code", "")], 13, T.ROSE), 540))
	if state == "cancelled":
		centre.add_child(_centred(T.label("Stages that finished are listed above. No release was created.", 13, T.MIST)))
	var actions := HBoxContainer.new()
	actions.alignment = BoxContainer.ALIGNMENT_CENTER
	actions.add_theme_constant_override("separation", 10)
	centre.add_child(actions)
	var first: Button = null
	if live:
		first = _button("Cancelling…" if state == "cancel_requested" else "Cancel build", "Stop after the current stage", func() -> void: _cancel_job())
		first.disabled = state == "cancel_requested"
		actions.add_child(first)
	elif state == "succeeded":
		first = _button("Open in Kiln Studio", "Edit this game in the editor", func() -> void: _open_in_studio(), true)
		actions.add_child(first)
		actions.add_child(_button("New game", "Start another game", _after_build))
	else:
		first = _button("Fire it again" if not job.is_empty() else "Try again", "Start the build again", func() -> void: _start_job(), true)
		actions.add_child(first)
		actions.add_child(_button("Open in Kiln Studio", "Edit this game in the editor", func() -> void: _open_in_studio()))
		actions.add_child(_button("New game", "Start another game", _after_build))
	if first != null and not first.disabled and get_viewport().gui_get_focus_owner() == null:
		first.grab_focus.call_deferred()


func _centred(l: Label) -> Label:
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	return l


func _after_build() -> void:
	project = {}
	job = {}
	view = "steps"
	_reset_choices()
	_render()


# ---- self-test: drives this screen's own code paths against the real API (tests/test_studio.py) ----------------
func _expect(what: String, ok: bool, detail: String = "") -> void:
	selftest["checks"].append({"name": what, "ok": ok, "detail": detail})
	if not ok:
		selftest["ok"] = false


func _finish_selftest(ok: bool, error: String = "") -> void:
	if selftest.is_empty():
		selftest = {"ok": ok, "checks": []}
	selftest["ok"] = bool(selftest.get("ok", ok)) and ok
	if not error.is_empty():
		selftest["error"] = error
	var path := String(args.get("result", ""))
	if not path.is_empty():
		var f := FileAccess.open(path, FileAccess.WRITE)
		if f != null:
			f.store_string(JSON.stringify(selftest, "  "))
			f.close()
	_emit({"state": "exiting", "code": 0 if selftest["ok"] else 4})
	get_tree().quit(0 if selftest["ok"] else 4)


func _shot(shot_name: String) -> void:
	var dir := String(args.get("shots-dir", ""))
	if dir.is_empty() or DisplayServer.get_name() == "headless":
		return
	for i in 6:
		await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	if img != null and img.save_png(dir.path_join(shot_name + ".png")) == OK:
		selftest["screenshots"].append(shot_name + ".png")


func _card_for(dimension: String, value: String) -> Dictionary:
	for c: Dictionary in _cards:
		if c["dimension"] == dimension and c["value"] == value:
			return c
	return {}


func _run_selftest() -> void:
	selftest = {"ok": true, "checks": [], "screenshots": [], "headless": DisplayServer.get_name() == "headless",
		"godot": Engine.get_version_info()["string"]}
	if load_failed:
		_finish_selftest(false, "The registry or the presets could not be loaded from the API")
		return
	selftest["registry_version"] = registry.get("registry_version", "")
	_expect("registry and presets loaded from the API", (registry["options"] as Array).size() > 20 and gallery.size() > 0,
		"%d options, %d gallery presets" % [(registry["options"] as Array).size(), gallery.size()])
	# The copy of the registry packed with the runtime is the same version the service serves.
	var packed := FileAccess.open("res://content/capabilities.json", FileAccess.READ)
	if packed != null:
		var parsed: Variant = JSON.parse_string(packed.get_as_text())
		_expect("packed registry copy matches the service", typeof(parsed) == TYPE_DICTIONARY and parsed.get("registry_version", "") == registry["registry_version"],
			String(registry["registry_version"]))
	await get_tree().process_frame
	await _shot("newgame-1-start")

	# Blank game: the spec's defaults, every card from the registry.
	_start_blank()
	await get_tree().process_frame
	_expect("blank game starts at Camera with the defaults", step == "camera" and preset["camera"] == "first_person" and preset["genre"] == "survival"
		and preset["world"]["biome"] == "forest" and preset["players"]["mode"] == "single")
	_expect("one card per registry option", _cards.size() == _options("camera").size(), "%d cards" % _cards.size())
	var reader := String((_card_for("camera", "third_person")["button"] as Button).get("accessibility_name"))
	_expect("the status is part of a card's name", reader.begins_with("Third person, coming"), reader)

	# A Coming choice can be picked; it blocks the build with the reason.
	_expect("number keys pick the n-th card", _pick_nth(2) and preset["camera"] == "third_person")
	await get_tree().process_frame
	var check := _check()
	_expect("a Coming choice blocks the build", not check["can_generate"] and _status_line(check) == "1 choice isn't built yet.", _status_line(check))
	await _shot("newgame-2-camera-coming")

	# An option this engine can't build can't be picked.
	_go("platform")
	await get_tree().process_frame
	var before := JSON.stringify(preset)
	_choose("platform", "console")
	_expect("an unavailable option can't be picked", JSON.stringify(preset) == before and status_label.text.begins_with("Consoles"), status_label.text)

	# Many-of dimensions: toggle, never below one, never past the limit.
	_go("genre")
	await get_tree().process_frame
	_choose("loop", "combat")
	_expect("a loop can be added", (preset["loops"] as Array).has("combat") and (preset["loops"] as Array).size() == 4)
	_choose("loop", "combat")
	_expect("and removed again", not (preset["loops"] as Array).has("combat"))
	await _shot("newgame-3-genre")

	# Review: Fire it is disabled with the reason until the Coming choice is swapped; the swap is kept as a wish.
	_go("review")
	await get_tree().process_frame
	_expect("Fire it is disabled with the reason", fire_button != null and fire_button.disabled and fire_button.tooltip_text == BLOCKED_REASON)
	await _shot("newgame-4-review-blocked")
	_make_buildable()
	_render()
	await get_tree().process_frame
	_expect("Use what's ready keeps the Coming choice as a wish", _check()["can_generate"] and preset["camera"] == "first_person"
		and wishes.size() == 1 and wishes[0]["value"] == "third_person", JSON.stringify(wishes))
	_expect("the request is the builder's own selection", _for_request()["preset_id"] == "custom" and _for_request()["origin"] == "blank")

	# A gallery preset goes straight to Review and is sent unchanged.
	var forest: Dictionary = {}
	for entry: Dictionary in gallery:
		if entry["preset"]["preset_id"] == "forest-camp-survival":
			forest = entry
	_expect("the gallery has the forest camp preset", not forest.is_empty())
	if forest.is_empty():
		_finish_selftest(false, "gallery preset missing")
		return
	_apply_preset(forest)
	await get_tree().process_frame
	_expect("a gallery preset opens Review with its title", step == "review" and title_field.text == String(forest["preset"]["title"]), title_field.text)
	_expect("an unchanged preset keeps its gallery origin", _for_request()["origin"] == "kiln_gallery")
	_randomise()
	_expect("Randomise picks Ready options only", _check()["overall"] == "ready")

	# Build one for real: blank, with a wish, through the API's own pipeline.
	_reset_choices()
	_pick("camera", "third_person")
	_pick("time_of_day", "day")
	_make_buildable()
	_go("review")
	await get_tree().process_frame
	title_field.text = String(args.get("selftest-title", "Studio new game"))
	await _shot("newgame-5-review-ready")
	_fire()
	var deadline := Time.get_ticks_msec() + 240000
	while (view != "firing" or job.is_empty() or LIVE.has(String(job.get("state", "")))) and fire_error.is_empty() and Time.get_ticks_msec() < deadline:
		if view == "firing" and not job.is_empty() and not selftest.has("shot_firing") and String(job.get("state", "")) == "running":
			selftest["shot_firing"] = true
			await _shot("newgame-6-firing")
		await get_tree().create_timer(0.25).timeout
	selftest["project"] = project.get("id", "")
	selftest["job"] = job.get("id", "")
	selftest["job_state"] = job.get("state", "")
	_expect("Fire it created the project", not String(project.get("id", "")).is_empty(), fire_error)
	_expect("the build ran to the end", String(job.get("state", "")) == "succeeded", "%s %s" % [job.get("state", ""), JSON.stringify(job.get("error", null))])
	_expect("the loader shows the stages the worker recorded", (job.get("stages", []) as Array).size() >= 3)
	await get_tree().process_frame
	await _shot("newgame-7-ready")

	# Open it in the editor, in this window.
	if String(job.get("state", "")) == "succeeded":
		var studio := await _open_in_studio()
		var waited := 0
		while studio != null and waited < 200 and (studio.get("world") == null or (studio.get("spec") as Dictionary).is_empty()):
			await get_tree().create_timer(0.1).timeout
			waited += 1
		_expect("the new project opens in the editor", studio != null and studio.get("world") != null and not (studio.get("spec") as Dictionary).is_empty())
		await _shot("newgame-8-editor")
	_finish_selftest(true)
