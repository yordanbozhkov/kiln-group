extends RefCounted
## Player preferences that belong to the person, not to a game: look sensitivity, inverted look and field of view.
## Stored in user://settings.cfg (the QuantaPreAlpha user folder; game saves live under Kiln's data folder). Values are clamped on load and on
## set, so a hand-edited or damaged file cannot produce an unusable camera. Only interactive play reads the file;
## scripted modes use the defaults so tests do not depend on a person's preferences.

const DEFAULT_PATH := "user://settings.cfg"
const SENSITIVITY_MIN := 0.25
const SENSITIVITY_MAX := 3.0
const FOV_MIN := 60.0
const FOV_MAX := 100.0
const DEFAULTS := {"look_sensitivity": 1.0, "invert_look": false, "fov": 75.0}

var path := DEFAULT_PATH
var look_sensitivity: float = DEFAULTS["look_sensitivity"]
var invert_look: bool = DEFAULTS["invert_look"]
var fov: float = DEFAULTS["fov"]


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
	if not cfg.has_section("controls") and not cfg.has_section("video"):
		return "The settings file is not in the expected format; using the defaults."
	set_look_sensitivity(_num(cfg.get_value("controls", "look_sensitivity", DEFAULTS["look_sensitivity"]), DEFAULTS["look_sensitivity"]))
	var invert: Variant = cfg.get_value("controls", "invert_look", false)
	invert_look = invert is bool and bool(invert)
	set_fov(_num(cfg.get_value("video", "fov", DEFAULTS["fov"]), DEFAULTS["fov"]))
	return ""


## Writes a temporary file first and swaps it in, so a crash cannot leave half a file. On Windows a rename does not
## replace an existing file, so the old file is moved aside and removed only after the swap succeeded.
func save_file() -> String:
	var cfg := ConfigFile.new()
	cfg.set_value("controls", "look_sensitivity", snappedf(look_sensitivity, 0.05))
	cfg.set_value("controls", "invert_look", invert_look)
	cfg.set_value("video", "fov", roundf(fov))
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


func reset() -> void:
	look_sensitivity = DEFAULTS["look_sensitivity"]
	invert_look = DEFAULTS["invert_look"]
	fov = DEFAULTS["fov"]


static func _num(v: Variant, fallback: float) -> float:
	if v is float or v is int:
		var f := float(v)
		return f if is_finite(f) else fallback
	return fallback
