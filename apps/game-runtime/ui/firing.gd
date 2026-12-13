extends Control
## The firing: the kiln mouth fills with light in three stages. The stage is set from real loading steps
## (package verification, world assembly, ready), never from a timer. Embers flicker while firing.

const T = preload("res://ui/quanta_theme.gd")

var stage := "describe":
	set(value):
		stage = value
		queue_redraw()
var ground := T.NIGHT_WELL
var _t := 0.0


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	if custom_minimum_size == Vector2.ZERO:
		custom_minimum_size = Vector2(96, 96)


func _process(delta: float) -> void:
	if stage == "firing":
		_t += delta
		queue_redraw()


func _arch(cx: float, top: float, half_w: float, bottom: float, s: float, o: Vector2) -> PackedVector2Array:
	var pts := PackedVector2Array()
	pts.append(o + Vector2(cx - half_w, bottom) * s)
	pts.append(o + Vector2(cx - half_w, top) * s)
	for i in range(1, 24):
		var a := PI + PI * float(i) / 24.0
		pts.append(o + Vector2(cx + cos(a) * half_w, top + sin(a) * half_w) * s)
	pts.append(o + Vector2(cx + half_w, top) * s)
	pts.append(o + Vector2(cx + half_w, bottom) * s)
	return pts


func _draw() -> void:
	var side := minf(size.x, size.y)
	var s := side / 100.0
	var o := (size - Vector2(side, side)) / 2.0
	var arch := T.LINE_STRONG if stage == "failed" else T.FIRE
	draw_colored_polygon(_arch(50, 50, 34, 90, s, o), arch)
	draw_colored_polygon(_arch(50, 64, 16, 90, s, o), ground)
	if stage == "firing":
		for i in 3:
			var alpha := 0.35 + 0.65 * (0.5 + 0.5 * sin(_t * 4.0 - float(i) * 1.3))
			var x := 38.0 + float(i) * 9.0
			draw_rect(Rect2(o + Vector2(x, 84) * s, Vector2(6, 4) * s), Color(T.FIRE_SHADE, alpha))
	if stage == "ready":
		var top := PackedVector2Array([Vector2(50, 65), Vector2(57.79, 69.5), Vector2(50, 74), Vector2(42.21, 69.5)])
		var left := PackedVector2Array([Vector2(42.21, 69.5), Vector2(50, 74), Vector2(50, 83), Vector2(42.21, 78.5)])
		var right := PackedVector2Array([Vector2(50, 74), Vector2(57.79, 69.5), Vector2(57.79, 78.5), Vector2(50, 83)])
		for pair in [[top, T.LANTERN], [left, T.LANTERN_MID], [right, T.LANTERN_SHADE]]:
			var poly := PackedVector2Array()
			for p: Vector2 in pair[0]:
				poly.append(o + p * s)
			draw_colored_polygon(poly, pair[1])
