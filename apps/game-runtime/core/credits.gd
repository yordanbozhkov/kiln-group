extends RefCounted
## The engine's own licence text, exactly as the engine reports it. The same text is written by
## `--mode=licences --out=<file>` (for exported game folders) and shown by the Credits screen in the pause menu.
## Nothing below is typed by hand except the section headings and the labels "Files", "Copyright" and "Licence".

const HEADING_COMPONENTS := "Third-party components"
const HEADING_TEXTS := "Licence texts"


## Plain text with LF line ends: "Godot Engine <version>", the engine licence, every third-party component the
## engine lists (its files, copyright lines and licence id), then the full text of each licence.
static func licence_text() -> String:
	var lines := PackedStringArray()
	lines.append("Godot Engine %s" % String(Engine.get_version_info().get("string", "")))
	lines.append("")
	lines.append(Engine.get_license_text().strip_edges())
	lines.append("")
	lines.append(HEADING_COMPONENTS)
	lines.append("")
	for component: Dictionary in Engine.get_copyright_info():
		lines.append(String(component.get("name", "")))
		for part: Dictionary in component.get("parts", []):
			var files := PackedStringArray()
			for file_name: Variant in part.get("files", []):
				files.append(String(file_name))
			if not files.is_empty():
				lines.append("  Files: " + ", ".join(files))
			for holder: Variant in part.get("copyright", []):
				lines.append("  Copyright: " + String(holder))
			lines.append("  Licence: " + String(part.get("license", "")))
		lines.append("")
	lines.append(HEADING_TEXTS)
	var licences: Dictionary = Engine.get_license_info()
	var ids: Array = licences.keys()
	ids.sort()
	for id: Variant in ids:
		lines.append("")
		lines.append(String(id))
		lines.append("")
		lines.append(String(licences[id]).strip_edges())
	return "\n".join(lines).replace("\r\n", "\n").replace("\r", "\n") + "\n"


## Why `path` cannot be written as the licence file ("" when it can): it must be absolute, its folder must exist and
## it must not be a folder itself.
static func out_path_problem(path: String) -> String:
	var clean := path.replace("\\", "/")
	if clean.is_empty():
		return "licences: give the file to write with --out=<absolute file path>"
	if not clean.is_absolute_path() or clean.begins_with("res://") or clean.begins_with("user://"):
		return "licences: --out must be an absolute file path"
	if DirAccess.dir_exists_absolute(clean):
		return "licences: --out names a folder, not a file"
	if not DirAccess.dir_exists_absolute(clean.get_base_dir()):
		return "licences: the folder for --out does not exist"
	return ""


## Writes the licence text to `path`. Returns "" or one line saying why it was not written.
static func write_licence_file(path: String) -> String:
	var problem := out_path_problem(path)
	if not problem.is_empty():
		return problem
	var f := FileAccess.open(path.replace("\\", "/"), FileAccess.WRITE)
	if f == null:
		return "licences: the file could not be opened for writing (%s)" % error_string(FileAccess.get_open_error())
	f.store_string(licence_text())
	f.flush()
	var failed := f.get_error() != OK
	f.close()
	return "licences: the file could not be written" if failed else ""
