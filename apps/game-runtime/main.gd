extends Node
## Entry point. One executable, several modes selected by arguments after `--`:
##   --mode=play      interactive player for a release package (default)
##   --mode=playtest  same, but nothing is saved
##   --mode=test      scripted player completes the objective chain and writes --result
##   --mode=validate  verify + load the package only, write --result
##   --mode=capture   render --out PNG (and optional --bench-seconds benchmark to --bench-out)
##   --mode=unit      run domain unit tests, write --result
##   --mode=inputtest drive an interactive session with real key and mouse events, write --result
##   --mode=edit      native studio for a draft package (requires --api and QUANTA_TOKEN)
##   --mode=newgame   New game in the native studio (requires --api, --drafts and QUANTA_TOKEN; no package)
## Packages are data only and are verified (allowlist, sizes, SHA-256, schema, semantics) before use.

const PlayerSettings = preload("res://core/player_settings.gd")
const PackageLoader = preload("res://core/package_loader.gd")
const Hud = preload("res://ui/hud.gd")
const Game = preload("res://modes/game.gd")
const Autopilot = preload("res://modes/autopilot.gd")
const InputProbe = preload("res://modes/input_probe.gd")
const InputActions = preload("res://core/input_actions.gd")

const EXIT_OK := 0
const EXIT_BAD_ARGS := 2
const EXIT_PACKAGE_REJECTED := 3
const EXIT_TEST_FAILED := 4

var args: Dictionary = {}
var pkg: RefCounted
var hud: CanvasLayer
var game: Node3D
var _bench_frames := PackedFloat32Array()
var _benching := false


func _parse_args() -> void:
	for raw: String in OS.get_cmdline_user_args():
		if raw.begins_with("--") and raw.contains("="):
			var eq := raw.find("=")
			args[raw.substr(2, eq - 2)] = raw.substr(eq + 1)
		elif raw.begins_with("--"):
			args[raw.substr(2)] = "true"


func _emit_status(payload: Dictionary) -> void:
	# One JSON object per line on stdout; the launch bridge reads these (bounded) to track state.
	payload["quanta"] = "runtime"
	print(JSON.stringify(payload))


func _write_result(data: Dictionary) -> void:
	var path: String = args.get("result", "")
	if path.is_empty():
		return
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(data, "  "))
		f.close()


func _finish(code: int, data: Dictionary = {}) -> void:
	if not data.is_empty():
		_write_result(data)
	_emit_status({"state": "exiting", "code": code})
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	get_tree().quit(code)


func _ready() -> void:
	_parse_args()
	InputActions.install()
	var mode: String = args.get("mode", "play")
	get_window().title = "Kiln"
	if mode == "unit":
		var tests: RefCounted = load("res://tests/unit_tests.gd").new()
		tests.tmp_dir = String(args.get("tmp-dir", "")).replace("\\", "/")
		await get_tree().process_frame   # the scene-level checks add nodes to the root, which must be ready
		var report: Dictionary = await tests.run()   # some checks step real physics frames
		_finish(EXIT_OK if report["failed"] == 0 else EXIT_TEST_FAILED, report)
		return
	if mode == "edit":
		var studio_script := load("res://studio/studio.gd") as GDScript
		if studio_script == null or not studio_script.can_instantiate():
			_emit_status({"state": "error", "code": "runtime.studio"})
			_finish(EXIT_BAD_ARGS, {"ok": false, "error_code": "runtime.studio"})
			return
		var studio: Node = studio_script.new()
		studio.args = args
		add_child(studio)
		return
	if mode == "newgame":
		var new_game_script := load("res://studio/new_game.gd") as GDScript
		if new_game_script == null or not new_game_script.can_instantiate():
			_emit_status({"state": "error", "code": "runtime.studio"})
			_finish(EXIT_BAD_ARGS, {"ok": false, "error_code": "runtime.studio"})
			return
		var new_game: Node = new_game_script.new()
		new_game.args = args
		add_child(new_game)
		return
	hud = Hud.new()
	add_child(hud)
	var package_dir: String = args.get("package", "")
	if package_dir.is_empty():
		hud.show_fatal("No game package was provided", "Launch games from Kiln: Discover, Play or a project page.")
		_emit_status({"state": "error", "code": "args.package_missing"})
		if mode != "play":
			_finish(EXIT_BAD_ARGS, {"ok": false, "error_code": "args.package_missing"})
		return
	await get_tree().process_frame
	pkg = PackageLoader.new()
	var started := Time.get_ticks_msec()
	if not pkg.load_package(package_dir):
		_emit_status({"state": "rejected", "code": pkg.error_code, "message": pkg.error_message})
		hud.show_fatal("This game package was rejected", "%s (%s)" % [pkg.error_message, pkg.error_code])
		if mode != "play" and mode != "playtest":
			_finish(EXIT_PACKAGE_REJECTED, {"ok": false, "error_code": pkg.error_code, "error_message": pkg.error_message})
		return
	var verify_ms := Time.get_ticks_msec() - started
	if mode == "validate":
		_finish(EXIT_OK, {"ok": true, "release_id": pkg.manifest["release_id"], "verify_ms": verify_ms,
			"files": pkg.manifest["files"].size()})
		return
	get_window().title = "%s · Kiln" % pkg.game["title"]
	if args.get("window", "windowed") == "fullscreen" and (mode == "play" or mode == "playtest"):
		get_window().mode = Window.MODE_FULLSCREEN
	hud.set_loading("Shaping the world", "firing", String(pkg.game["title"]))
	await get_tree().process_frame
	var shots := String(args.get("shots-dir", "")).replace("\\", "/")
	if mode == "inputtest" and not shots.is_empty() and DisplayServer.get_name() != "headless":
		await RenderingServer.frame_post_draw
		var loading_img := get_viewport().get_texture().get_image()
		if loading_img != null:
			loading_img.save_png(shots.path_join("01_loading.png"))
	var err := _start_game(mode)
	if not err.is_empty():
		_emit_status({"state": "rejected", "code": "runtime.assembly", "message": err})
		hud.show_fatal("This game could not be started", err)
		if mode != "play" and mode != "playtest":
			_finish(EXIT_PACKAGE_REJECTED, {"ok": false, "error_code": "runtime.assembly", "error_message": err})
		return
	_emit_status({"state": "ready", "mode": mode, "release_id": pkg.manifest["release_id"], "verify_ms": verify_ms,
		"load_ms": Time.get_ticks_msec() - started})
	if mode == "test":
		var pilot: Node = Autopilot.new()
		pilot.game = game
		pilot.shots_dir = args.get("shots-dir", "")
		pilot.finished.connect(func(result: Dictionary) -> void:
			result["release_id"] = pkg.manifest["release_id"]
			result["game_id"] = pkg.game["id"]
			result["load_ms"] = Time.get_ticks_msec() - started
			result["load_message"] = game.load_message
			if args.has("save-dir"):
				result["saved"] = game.save_game(false)
			_finish(EXIT_OK if result["ok"] else EXIT_TEST_FAILED, result))
		add_child(pilot)
	elif mode == "capture":
		_capture()
	elif mode == "inputtest":
		var probe: Node = InputProbe.new()
		probe.game = game
		probe.shots_dir = String(args.get("shots-dir", "")).replace("\\", "/")
		probe.finished.connect(func(result: Dictionary) -> void:
			result["release_id"] = pkg.manifest["release_id"]
			result["game_id"] = pkg.game["id"]
			_finish(EXIT_OK if result["ok"] else EXIT_TEST_FAILED, result))
		add_child(probe)


func _start_game(mode: String) -> String:
	game = Game.new()
	game.name = "Game"
	add_child(game)
	var interactive := mode == "play" or mode == "playtest" or mode == "inputtest"
	var save_dir: String = args.get("save-dir", "") if mode == "play" or mode == "test" else ""
	var settings_note := ""
	if mode == "play" or mode == "playtest":
		game.settings = PlayerSettings.new()
		settings_note = game.settings.load_file()
	var err: String = game.setup(pkg, hud, save_dir, interactive, args.get("quality", "balanced"))
	if err.is_empty() and not settings_note.is_empty():
		hud.toast(settings_note, hud.T.WARNING)
	if err.is_empty():
		game.quit_requested.connect(_on_game_quit)
		if mode == "playtest":
			hud.set_status("Playtest - progress is not saved")
	return err


func _on_game_quit(code: int) -> void:
	if code == -2:   # retry from last save: rebuild the scene from the same verified package
		game.queue_free()
		hud.queue_free()
		await get_tree().process_frame
		hud = Hud.new()
		add_child(hud)
		var err := _start_game(args.get("mode", "play"))
		if not err.is_empty():
			hud.show_fatal("This game could not be restarted", err)
		return
	_finish(EXIT_OK)


func _capture() -> void:
	hud.visible = args.get("hud", "false") == "true"
	var p: CharacterBody3D = game.player
	# Face the nearest authored entity so the capture shows gameplay objects, raised slightly for a wider view.
	var nearest := Vector3.ZERO
	var best := INF
	for id: String in game.session.entities.keys():
		var pos: Vector3 = game.session.entities[id]["position"]
		var d := p.global_position.distance_to(pos)
		if d > 4.0 and d < best:
			best = d
			nearest = pos
	if best < INF:
		p.look_towards(nearest)
	if args.has("yaw"):
		p.rotation.y = deg_to_rad(float(args["yaw"]))
	p.camera.rotation.x = deg_to_rad(float(args.get("pitch", "-4")))
	for i in 60:
		await get_tree().process_frame
	var out: String = args.get("out", "")
	var report: Dictionary = {"ok": true, "release_id": pkg.manifest["release_id"], "game_id": pkg.game["id"]}
	if not out.is_empty():
		await RenderingServer.frame_post_draw
		var img := get_viewport().get_texture().get_image()
		report["ok"] = img != null and img.save_png(out) == OK
		report["image"] = out
		report["width"] = img.get_width() if img != null else 0
		report["height"] = img.get_height() if img != null else 0
	var seconds := float(args.get("bench-seconds", "0"))
	if seconds > 0.0:
		_bench_frames.clear()
		_benching = true
		var began := Time.get_ticks_msec()
		var until := began + int(seconds * 1000.0)
		# Optional periodic samples (long soak runs): frame rate over each interval and memory at its end.
		var sample_ms := int(float(args.get("bench-sample-seconds", "0")) * 1000.0)
		var samples: Array = []
		var next_sample := began + sample_ms
		var frames_at_sample := 0
		while Time.get_ticks_msec() < until:
			p.rotation.y += 0.01    # slow pan so the whole surroundings are rendered during the run
			await get_tree().process_frame
			if sample_ms > 0 and Time.get_ticks_msec() >= next_sample:
				samples.append({"minute": snappedf((Time.get_ticks_msec() - began) / 60000.0, 0.01),
					"fps": snappedf((_bench_frames.size() - frames_at_sample) * 1000.0 / sample_ms, 0.1),
					"static_memory_mb": snappedf(Performance.get_monitor(Performance.MEMORY_STATIC) / 1048576.0, 0.1),
					"video_memory_mb": snappedf(Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED) / 1048576.0, 0.1),
					"nodes": int(Performance.get_monitor(Performance.OBJECT_NODE_COUNT))})
				frames_at_sample = _bench_frames.size()
				next_sample += sample_ms
		_benching = false
		report["benchmark"] = _bench_report(seconds)
		if sample_ms > 0:
			report["benchmark"]["samples"] = samples
	_finish(EXIT_OK if report["ok"] else EXIT_TEST_FAILED, report)


func _process(delta: float) -> void:
	if _benching:
		_bench_frames.append(delta)


func _bench_report(seconds: float) -> Dictionary:
	var frames := Array(_bench_frames)
	frames.sort()
	var total := 0.0
	for f: float in frames:
		total += f
	var count := frames.size()
	var worst_count := maxi(1, int(count / 100.0))
	var worst := 0.0
	for k in worst_count:
		worst += float(frames[count - 1 - k])
	return {
		"seconds": seconds, "frames": count,
		"avg_fps": snappedf(count / total, 0.1) if total > 0.0 else 0.0,
		"one_percent_low_fps": snappedf(worst_count / worst, 0.1) if worst > 0.0 else 0.0,
		"window": [get_window().size.x, get_window().size.y],
		"vsync": DisplayServer.window_get_vsync_mode() != DisplayServer.VSYNC_DISABLED,
		"adapter": RenderingServer.get_video_adapter_name(),
		"adapter_vendor": RenderingServer.get_video_adapter_vendor(),
		"rendering_method": String(ProjectSettings.get_setting("rendering/renderer/rendering_method")),
		"static_memory_mb": snappedf(Performance.get_monitor(Performance.MEMORY_STATIC) / 1048576.0, 0.1),
		"video_memory_mb": snappedf(Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED) / 1048576.0, 0.1),
		"process_ms": snappedf(Performance.get_monitor(Performance.TIME_PROCESS) * 1000.0, 0.01),
		"physics_ms": snappedf(Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS) * 1000.0, 0.01),
		"physics_ticks_per_second": Engine.physics_ticks_per_second,
		"nodes": int(Performance.get_monitor(Performance.OBJECT_NODE_COUNT)),
		"draw_calls": int(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)),
		"primitives": int(Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)),
		"props": pkg.instances["instances"].size(), "world_size_m": int(pkg.world["size_m"]),
		"godot": Engine.get_version_info()["string"], "os": OS.get_name(), "cpu": OS.get_processor_name(),
	}
