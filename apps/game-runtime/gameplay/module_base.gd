extends RefCounted
## Base for gameplay modules. Lifecycle: setup -> validate -> start -> tick* -> snapshot/restore -> stop.
## Modules hold mutable runtime state only; immutable definitions stay in the session's spec.

var session: RefCounted   # GameSession (untyped here to avoid cyclic preloads)
var config: Dictionary = {}


func setup(p_session: RefCounted, p_config: Dictionary) -> void:
	session = p_session
	config = p_config


func validate() -> String:
	return ""


func start() -> void:
	pass


func tick(_delta: float) -> void:
	pass


func snapshot() -> Dictionary:
	return {}


func restore(_state: Dictionary) -> String:
	return ""


func stop() -> void:
	pass
