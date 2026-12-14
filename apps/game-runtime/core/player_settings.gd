extends RefCounted
## Player preferences that belong to the person, not to a game: look sensitivity, inverted look, field of view and
## sound volumes (a file saved before the volumes existed loads with the default volumes).
## Stored in user://settings.cfg (the QuantaPreAlpha user folder; game saves live under Kiln's data folder). Values are clamped on load and on
## set, so a hand-edited or damaged file cannot produce an unusable camera. Only interactive play reads the file;
## scripted modes use the defaults so tests do not depend on a person's preferences.

const DEFAULT_PATH := "user://settings.cfg"
const SENSITIVITY_MIN := 0.25
const SENSITIVITY_MAX := 3.0
const FOV_MIN := 60.0
const FOV_MAX := 100.0
const DEFAULTS := {"look_sensitivity": 1.0, "invert_look": false, "fov": 75.0, "reduce_flash": false, "ui_scale": 1.0}
const UI_SCALE_MIN := 0.8
const UI_SCALE_MAX := 1.5
## Volumes from 0 (silent) to 1 (full), one per audio bus: Master, Music (ambience), SFX and UI.
const VOLUME_DEFAULTS := {"master": 0.8, "music": 0.5, "sfx": 0.8, "ui": 0.6}

var path := DEFAULT_PATH
var look_sensitivity: float = DEFAULTS["look_sensitivity"]
var invert_look: bool = DEFAULTS["invert_look"]
var fov: float = DEFAULTS["fov"]
var reduce_flash: bool = DEFAULTS["reduce_flash"]   # softer hit and damage flashes (review RT-7)
var ui_scale: float = DEFAULTS["ui_scale"]          # the size of menus and the HUD, not of the world
var volume_master: float = VOLUME_DEFAULTS["master"]
var volume_music: float = VOLUME_DEFAULTS["music"]
var volume_sfx: float = VOLUME_DEFAULTS["sfx"]
var volume_ui: float = VOLUME_DEFAULTS["ui"]


func _init(p_path: String = DEFAULT_PATH) -> void:
	path = p_path


## Reads the file if it exists. Returns "" or a literal reason; on any problem the defaults stay in place.
func load_file() -> String:
	if not FileAccess.file_exists(path):
		return ""
	var cfg := ConfigFile.new()
	var text := FileAccess.get_file_as_string(path)
	if text.is_empty() and FileAccess.get_open_error() != OK:
		return "Could not read the settings file (%s); using the defaults." % error_string(FileAccess.get_open_error())
	var err := cfg.parse(text)
	if err != OK:
		return "Could not read the settings file (%s); using the defaults." % error_string(err)
	# Release builds of the engine parse some malformed text without an error, so check for our own sections too.
	if not cfg.has_section("controls") and not cfg.has_section("video") and not cfg.has_section("audio") \
			and not cfg.has_section("accessibility"):
		return "The settings file is not in the expected format; using the defaults."
	set_look_sensitivity(_num(cfg.get_value("controls", "look_sensitivity", DEFAULTS["look_sensitivity"]), DEFAULTS["look_sensitivity"]))
	var invert: Variant = cfg.get_value("controls", "invert_look", false)
	invert_look = invert is bool and bool(invert)
	set_fov(_num(cfg.get_value("video", "fov", DEFAULTS["fov"]), DEFAULTS["fov"]))
	var calm: Variant = cfg.get_value("accessibility", "reduce_flash", false)
	reduce_flash = calm is bool and bool(calm)
	set_ui_scale(_num(cfg.get_value("accessibility", "ui_scale", DEFAULTS["ui_scale"]), DEFAULTS["ui_scale"]))
	for bus: String in VOLUME_DEFAULTS.keys():
		set_volume(bus, _num(cfg.get_value("audio", bus, VOLUME_DEFAULTS[bus]), VOLUME_DEFAULTS[bus]))
	return ""


## Writes a temporary file first and swaps it in, so a crash cannot leave half a file. On Windows a rename does not
## replace an existing file, so the old file is moved aside and removed only after the swap succeeded.
func save_file() -> String:
	var cfg := ConfigFile.new()
	cfg.set_value("controls", "look_sensitivity", snappedf(look_sensitivity, 0.05))
	cfg.set_value("controls", "invert_look", invert_look)
	cfg.set_value("video", "fov", roundf(fov))
	cfg.set_value("accessibility", "reduce_flash", reduce_flash)
	cfg.set_value("accessibility", "ui_scale", snappedf(ui_scale, 0.05))
	for bus: String in VOLUME_DEFAULTS.keys():
		cfg.set_value("audio", bus, snappedf(volume(bus), 0.01))
	var target := ProjectSettings.globalize_path(path)
	var dir := target.get_base_dir()
	if DirAccess.make_dir_recursive_absolute(dir) != OK and not DirAccess.dir_exists_absolute(dir):
		return "Could not save settings: the folder %s cannot be created." % dir
	var tmp := target + ".tmp"
	var err := cfg.save(tmp)
	if err != OK:
		return "Could not save settings (%s)." % error_string(err)
	var old := target + ".old"
	if FileAccess.file_exists(target):
		DirAccess.remove_absolute(old)
		DirAccess.rename_absolute(target, old)
	err = DirAccess.rename_absolute(tmp, target)
	if err != OK:
		if FileAccess.file_exists(old):
			DirAccess.rename_absolute(old, target)
		DirAccess.remove_absolute(tmp)
		return "Could not save settings (%s)." % error_string(err)
	DirAccess.remove_absolute(old)
	return ""


func set_look_sensitivity(value: float) -> void:
	look_sensitivity = clampf(value, SENSITIVITY_MIN, SENSITIVITY_MAX)


func set_fov(value: float) -> void:
	fov = clampf(value, FOV_MIN, FOV_MAX)


func set_ui_scale(value: float) -> void:
	ui_scale = clampf(value, UI_SCALE_MIN, UI_SCALE_MAX)


## `bus` is "master", "music", "sfx" or "ui"; anything else is ignored. The value is clamped to 0..1.
func set_volume(bus: String, value: float) -> void:
	if VOLUME_DEFAULTS.has(bus):
		set("volume_" + bus, clampf(value, 0.0, 1.0))


func volume(bus: String) -> float:
	return float(get("volume_" + bus)) if VOLUME_DEFAULTS.has(bus) else 0.0


func reset() -> void:
	look_sensitivity = DEFAULTS["look_sensitivity"]
	invert_look = DEFAULTS["invert_look"]
	fov = DEFAULTS["fov"]
	reduce_flash = DEFAULTS["reduce_flash"]
	ui_scale = DEFAULTS["ui_scale"]
	for bus: String in VOLUME_DEFAULTS.keys():
		set_volume(bus, VOLUME_DEFAULTS[bus])


static func _num(v: Variant, fallback: float) -> float:
	if v is float or v is int:
		var f := float(v)
		return f if is_finite(f) else fallback
	return fallback
