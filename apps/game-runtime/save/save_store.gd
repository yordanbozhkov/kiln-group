extends RefCounted
## Release-scoped save files with atomic replace and a last-good backup.
## Layout: <save_dir>/save.json (+ save.json.bak). A save never crosses releases: the session rejects a
## snapshot whose release_id or schema_version does not match.

const MAX_SAVE_BYTES := 1024 * 1024

var dir_path := ""
var last_error := ""
var last_sources: Array[String] = []   # for each read_candidates() entry: "primary" or "backup"


func _init(p_dir: String) -> void:
	dir_path = p_dir.replace("\\", "/")


func _path() -> String:
	return dir_path.path_join("save.json")


func primary_exists() -> bool:
	return FileAccess.file_exists(_path())


func exists() -> bool:
	return FileAccess.file_exists(_path()) or FileAccess.file_exists(_path() + ".bak")


## Writes atomically. The current save.json becomes save.json.bak, unless `rotate_backup` is false: the caller
## passes false when save.json holds a save it refused (damaged, or taken after a defeat), so that file is
## replaced and the last good save in the backup survives.
func write(snapshot: Dictionary, rotate_backup: bool = true) -> bool:
	last_error = ""
	if DirAccess.make_dir_recursive_absolute(dir_path) != OK and not DirAccess.dir_exists_absolute(dir_path):
		last_error = "Cannot create save directory"
		return false
	var text := JSON.stringify(snapshot)
	if text.length() > MAX_SAVE_BYTES:
		last_error = "Save is too large"
		return false
	var tmp := _path() + ".tmp"
	var f := FileAccess.open(tmp, FileAccess.WRITE)
	if f == null:
		last_error = "Cannot open save file for writing"
		return false
	f.store_string(text)
	f.flush()
	f.close()
	# Verify the temporary file before it replaces anything.
	var check := JSON.new()
	if check.parse(FileAccess.get_file_as_string(tmp)) != OK or typeof(check.data) != TYPE_DICTIONARY:
		DirAccess.remove_absolute(tmp)
		last_error = "Save verification failed"
		return false
	# Every rename is checked, and the last good backup is only let go once a newer one has taken its place.
	var bak := _path() + ".bak"
	var old_bak := bak + ".old"
	if FileAccess.file_exists(_path()):
		if rotate_backup:
			if FileAccess.file_exists(bak):
				DirAccess.remove_absolute(old_bak)
				if DirAccess.rename_absolute(bak, old_bak) != OK:
					DirAccess.remove_absolute(tmp)
					last_error = "Cannot keep the backup save"
					return false
			if DirAccess.rename_absolute(_path(), bak) != OK:
				if FileAccess.file_exists(old_bak):
					DirAccess.rename_absolute(old_bak, bak)
				DirAccess.remove_absolute(tmp)
				last_error = "Cannot move the save to the backup"
				return false
		elif DirAccess.remove_absolute(_path()) != OK:
			DirAccess.remove_absolute(tmp)
			last_error = "Cannot replace the refused save"
			return false
	if DirAccess.rename_absolute(tmp, _path()) != OK:
		last_error = "Cannot commit save file"
		return false
	DirAccess.remove_absolute(old_bak)
	return true


## Returns the newest readable snapshot candidates: primary first, then the backup.
func read_candidates() -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	last_sources.clear()
	for p: String in [_path(), _path() + ".bak"]:
		if not FileAccess.file_exists(p):
			continue
		var f := FileAccess.open(p, FileAccess.READ)
		if f == null or f.get_length() > MAX_SAVE_BYTES:
			continue
		var json := JSON.new()
		var parsed_ok := json.parse(f.get_as_text()) == OK
		f.close()
		if parsed_ok and typeof(json.data) == TYPE_DICTIONARY:
			out.append(json.data)
			last_sources.append("primary" if p == _path() else "backup")
	return out


func clear() -> void:
	for p: String in [_path(), _path() + ".bak", _path() + ".tmp"]:
		if FileAccess.file_exists(p):
			DirAccess.remove_absolute(p)
