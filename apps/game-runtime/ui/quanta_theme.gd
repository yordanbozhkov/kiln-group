extends RefCounted
## Kiln design tokens for native UI, Dusk theme (mirrors design/tokens/kiln.json). The filename is kept from the
## pre-rebrand build so references don't move; the old constant names are aliases of the Dusk values.

const NIGHT_SKY := Color("#13203A")
const NIGHT_WELL := Color("#0F1A30")
const PANEL := Color("#18294A")
const DEEPWATER := Color("#1E3157")
const PANEL_RAISED := Color("#22385F")
const LINE := Color("#2B4170")
const LINE_STRONG := Color("#3A5283")
const LINE_CONTROL := Color("#6383B8")
const SNOW := Color("#EEF2F7")
const MIST := Color("#C3CDDD")
const HAZE := Color("#A9B6CC")
const FIRE := Color("#FF8A4C")
const FIRE_HOVER := Color("#FFA36E")
const FIRE_SHADE := Color("#C2582A")
const LANTERN := Color("#FFC940")
const LANTERN_MID := Color("#E39A1C")
const LANTERN_SHADE := Color("#B8720E")
const MEADOW := Color("#8CD47E")
const ROSE := Color("#FF5C7A")
const SEA := Color("#80A7FF")
const KEY_SHADE := Color("#A9B6CC")

# Pre-rebrand names, repointed.
const BACKGROUND := NIGHT_SKY
const BACKGROUND_DEEP := NIGHT_WELL
const SURFACE := PANEL
const SURFACE_ELEVATED := DEEPWATER
const BORDER := LINE
const TEXT_MUTED := HAZE
const TEXT_SECONDARY := MIST
const TEXT_PRIMARY := SNOW
const ACCENT := FIRE
const ACCENT_HOVER := FIRE_HOVER
const SUCCESS := MEADOW
const WARNING := LANTERN
const ERROR := ROSE
const INFORMATION := SEA

const BORDER_WIDTH := 2
# Imported FontFile resources: preloading them (rather than reading the .woff2 bytes at run time) is what makes them
# part of an exported build, where the original font files are not packed.
const DISPLAY_FONT: FontFile = preload("res://assets/fonts/Unbounded-Variable.ttf")
const UI_FONT: FontFile = preload("res://assets/fonts/Rubik-Variable.ttf")

# MSDF is deliberately off: the variable fonts have overlapping contours, which Godot's MSDF generator renders with
# holes (seen on "A" and "e" at 46 px). Dynamic rasterisation draws each size on its own, so large titles are crisp.

static var _fonts: Dictionary = {}


## A weight of a bundled variable font (Unbounded for display, Rubik for interface). Falls back to the engine's
## default font if the resource is missing, so text is never lost.
static func font(display: bool = false, weight: int = 400) -> Font:
	var key := "%s:%d" % ["display" if display else "ui", weight]
	if _fonts.has(key):
		return _fonts[key]
	var file: FontFile = DISPLAY_FONT if display else UI_FONT
	if file == null:
		push_warning("Kiln font missing: %s" % ("Unbounded" if display else "Rubik"))
		_fonts[key] = ThemeDB.fallback_font
		return _fonts[key]
	var variation := FontVariation.new()
	variation.base_font = file
	variation.variation_opentype = {TextServerManager.get_primary_interface().name_to_tag("wght"): weight}
	if display:
		variation.spacing_glyph = 0
	_fonts[key] = variation
	return variation


static func box(bg: Color, border: Color = LINE, radius: int = 10, border_width: int = BORDER_WIDTH, pad: int = 12) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = bg
	sb.border_color = border
	sb.set_border_width_all(border_width)
	sb.set_corner_radius_all(radius)
	sb.set_content_margin_all(pad)
	sb.anti_aliasing = true
	return sb


## A button face with a press edge: a 4px bottom border in the shade colour. Pressed removes the edge and moves
## the label down 2px, like the web buttons.
static func pressable(bg: Color, edge: Color, outline: Color, pressed: bool = false, radius: int = 10, pad: int = 10) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = bg
	sb.set_corner_radius_all(radius)
	sb.anti_aliasing = true
	sb.content_margin_left = pad + 4
	sb.content_margin_right = pad + 4
	if outline.a > 0.0:
		sb.border_color = outline
		sb.set_border_width_all(BORDER_WIDTH)
		sb.border_width_bottom = BORDER_WIDTH if pressed else 4
	else:
		sb.border_color = edge
		sb.set_border_width_all(0)
		sb.border_width_bottom = 0 if pressed else 4
	sb.content_margin_top = pad + (2 if pressed else 0)
	sb.content_margin_bottom = pad - (2 if pressed else 0)
	return sb


static func focus_ring(radius: int = 10) -> StyleBoxFlat:
	var focus := box(Color(0, 0, 0, 0), LANTERN, radius + 2, 2, 0)
	focus.expand_margin_left = 3
	focus.expand_margin_right = 3
	focus.expand_margin_top = 3
	focus.expand_margin_bottom = 3
	return focus


static func build() -> Theme:
	var t := Theme.new()
	t.default_font = font(false, 400)
	t.default_font_size = 14
	t.set_color("font_color", "Label", SNOW)
	t.set_stylebox("panel", "PanelContainer", box(Color(PANEL, 0.96)))
	t.set_stylebox("panel", "Panel", box(Color(PANEL, 0.96)))
	# Secondary button: panel-raised face, line-control outline, chunky bottom edge.
	t.set_font("font", "Button", font(false, 600))
	t.set_stylebox("normal", "Button", pressable(PANEL_RAISED, NIGHT_WELL, LINE_CONTROL))
	t.set_stylebox("hover", "Button", pressable(PANEL_RAISED.lightened(0.06), NIGHT_WELL, LINE_CONTROL.lightened(0.12)))
	t.set_stylebox("pressed", "Button", pressable(PANEL_RAISED, NIGHT_WELL, LINE_CONTROL, true))
	t.set_stylebox("disabled", "Button", pressable(Color(PANEL_RAISED, 0.5), NIGHT_WELL, Color(LINE_CONTROL, 0.5)))
	t.set_stylebox("focus", "Button", focus_ring())
	t.set_color("font_color", "Button", SNOW)
	t.set_color("font_hover_color", "Button", SNOW)
	t.set_color("font_pressed_color", "Button", SNOW)
	t.set_color("font_disabled_color", "Button", Color(SNOW, 0.5))
	t.set_color("font_focus_color", "Button", SNOW)
	for kind in ["LineEdit", "SpinBox"]:
		t.set_stylebox("normal", kind, box(NIGHT_WELL, LINE_CONTROL, 10, 2, 8))
		t.set_stylebox("focus", kind, box(NIGHT_WELL, LANTERN, 10, 2, 8))
		t.set_stylebox("read_only", kind, box(PANEL, LINE, 10, 2, 8))
	t.set_color("font_color", "LineEdit", SNOW)
	t.set_color("font_placeholder_color", "LineEdit", HAZE)
	t.set_color("caret_color", "LineEdit", LANTERN)
	t.set_color("selection_color", "LineEdit", Color(FIRE, 0.3))
	t.set_stylebox("panel", "Tree", box(NIGHT_WELL, LINE, 10, 2, 4))
	t.set_stylebox("focus", "Tree", box(Color(0, 0, 0, 0), LANTERN, 10, 2, 4))
	t.set_stylebox("selected", "Tree", box(PANEL_RAISED, FIRE, 6, 2, 2))
	t.set_stylebox("selected_focus", "Tree", box(PANEL_RAISED, FIRE, 6, 2, 2))
	t.set_color("font_color", "Tree", MIST)
	t.set_color("font_selected_color", "Tree", SNOW)
	t.set_stylebox("background", "ProgressBar", box(NIGHT_WELL, LINE, 4, 2, 0))
	t.set_stylebox("fill", "ProgressBar", box(MEADOW, MEADOW, 4, 0, 0))
	t.set_stylebox("panel", "TabContainer", box(PANEL, LINE, 10, 2, 8))
	t.set_stylebox("tab_selected", "TabContainer", box(PANEL_RAISED, FIRE, 8, 2, 8))
	t.set_stylebox("tab_unselected", "TabContainer", box(NIGHT_WELL, LINE, 8, 2, 8))
	t.set_stylebox("tab_hovered", "TabContainer", box(PANEL, LINE_CONTROL, 8, 2, 8))
	t.set_font("font", "TabContainer", font(false, 600))
	t.set_color("font_selected_color", "TabContainer", SNOW)
	t.set_color("font_unselected_color", "TabContainer", HAZE)
	t.set_color("font_hovered_color", "TabContainer", SNOW)
	t.set_stylebox("panel", "PopupMenu", box(DEEPWATER, LINE_CONTROL, 10, 2, 6))
	t.set_stylebox("panel", "TooltipPanel", box(NIGHT_WELL, LINE_CONTROL, 6, 2, 6))
	t.set_color("font_color", "TooltipLabel", SNOW)
	t.set_stylebox("separator", "HSeparator", box(LINE, LINE, 0, 0, 0))
	t.set_constant("separation", "HSeparator", 10)
	t.set_stylebox("panel", "AcceptDialog", box(PANEL, LINE_CONTROL, 16, 2, 16))
	t.set_color("font_color", "CheckBox", SNOW)
	return t


## Primary (fire) button: night-sky text on fire, 4px fire-shade press edge, lantern focus ring. One per view.
static func make_primary(button: Button) -> void:
	button.add_theme_stylebox_override("normal", pressable(FIRE, FIRE_SHADE, Color(0, 0, 0, 0)))
	button.add_theme_stylebox_override("hover", pressable(FIRE_HOVER, FIRE_SHADE, Color(0, 0, 0, 0)))
	button.add_theme_stylebox_override("pressed", pressable(FIRE, FIRE_SHADE, Color(0, 0, 0, 0), true))
	button.add_theme_stylebox_override("disabled", pressable(Color(FIRE, 0.5), FIRE_SHADE, Color(0, 0, 0, 0)))
	button.add_theme_stylebox_override("focus", focus_ring())
	button.add_theme_font_override("font", font(false, 700))
	for c in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color", "font_disabled_color"]:
		button.add_theme_color_override(c, NIGHT_SKY)


## Danger button: rose outline and text, no fill.
static func make_danger(button: Button) -> void:
	button.add_theme_stylebox_override("normal", box(Color(0, 0, 0, 0), ROSE, 10, 2, 10))
	button.add_theme_stylebox_override("hover", box(Color(ROSE, 0.12), ROSE, 10, 2, 10))
	button.add_theme_stylebox_override("pressed", box(Color(ROSE, 0.2), ROSE, 10, 2, 10))
	for c in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
		button.add_theme_color_override(c, ROSE)


static func label(text: String, size: int = 14, color: Color = SNOW, weight: int = 400) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	if weight != 400:
		l.add_theme_font_override("font", font(false, weight))
	return l


## A heading in the display face (Unbounded). Sentence case, never all caps.
static func heading(text: String, size: int = 19, color: Color = SNOW, weight: int = 700) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	l.add_theme_font_override("font", font(true, weight))
	return l


## A keycap: snow face, night-sky text, 3px key-shade press edge. Only for shortcuts that work.
static func keycap(text: String, size: int = 12) -> PanelContainer:
	var p := PanelContainer.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = SNOW
	sb.border_color = KEY_SHADE
	sb.set_border_width_all(0)
	sb.border_width_bottom = 3
	sb.set_corner_radius_all(6)
	sb.content_margin_left = 7
	sb.content_margin_right = 7
	sb.content_margin_top = 4
	sb.content_margin_bottom = 2
	sb.anti_aliasing = true
	p.add_theme_stylebox_override("panel", sb)
	p.custom_minimum_size = Vector2(26, 26)
	p.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var l := label(text, size, NIGHT_SKY, 700)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	p.add_child(l)
	return p


## A row of keycaps followed by what they do, e.g. [W][A][S][D] Move.
static func key_hint(keys: Array, action: String, color: Color = MIST) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 4)
	row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	for k in keys:
		row.add_child(keycap(String(k)))
	var l := label(action, 13, color)
	l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	var spacer := Control.new()
	spacer.custom_minimum_size = Vector2(4, 0)
	row.add_child(spacer)
	row.add_child(l)
	return row
