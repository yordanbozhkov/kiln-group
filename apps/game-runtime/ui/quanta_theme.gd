extends RefCounted
## Quanta design tokens for native UI (mirrors design/tokens/quanta.json).

const BACKGROUND := Color("#10121A")
const BACKGROUND_DEEP := Color("#0B0D11")
const SURFACE := Color("#171A24")
const SURFACE_ELEVATED := Color("#222631")
const BORDER := Color("#2D323E")
const TEXT_MUTED := Color("#9198A8")
const TEXT_SECONDARY := Color("#C9CDD6")
const TEXT_PRIMARY := Color("#F3F4F7")
const ACCENT := Color("#F4D451")
const ACCENT_HOVER := Color("#FFE477")
const SUCCESS := Color("#57C78B")
const WARNING := Color("#F2A65A")
const ERROR := Color("#EF626B")
const INFORMATION := Color("#80A7FF")


static func box(bg: Color, border: Color = BORDER, radius: int = 10, border_width: int = 1, pad: int = 12) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = bg
	sb.border_color = border
	sb.set_border_width_all(border_width)
	sb.set_corner_radius_all(radius)
	sb.set_content_margin_all(pad)
	return sb


static func build() -> Theme:
	var t := Theme.new()
	t.default_font_size = 14
	t.set_color("font_color", "Label", TEXT_PRIMARY)
	t.set_stylebox("panel", "PanelContainer", box(Color(SURFACE, 0.94)))
	t.set_stylebox("panel", "Panel", box(Color(SURFACE, 0.94)))
	# Regular (outlined) button
	t.set_stylebox("normal", "Button", box(SURFACE_ELEVATED, BORDER, 6, 1, 8))
	t.set_stylebox("hover", "Button", box(SURFACE_ELEVATED.lightened(0.06), TEXT_MUTED, 6, 1, 8))
	t.set_stylebox("pressed", "Button", box(SURFACE, TEXT_MUTED, 6, 1, 8))
	t.set_stylebox("disabled", "Button", box(Color(SURFACE, 0.6), BORDER, 6, 1, 8))
	var focus := box(Color(0, 0, 0, 0), ACCENT, 6, 2, 8)
	focus.expand_margin_left = 2
	focus.expand_margin_right = 2
	focus.expand_margin_top = 2
	focus.expand_margin_bottom = 2
	t.set_stylebox("focus", "Button", focus)
	t.set_color("font_color", "Button", TEXT_PRIMARY)
	t.set_color("font_hover_color", "Button", TEXT_PRIMARY)
	t.set_color("font_pressed_color", "Button", TEXT_SECONDARY)
	t.set_color("font_disabled_color", "Button", TEXT_MUTED)
	t.set_color("font_focus_color", "Button", TEXT_PRIMARY)
	for kind in ["LineEdit", "SpinBox"]:
		t.set_stylebox("normal", kind, box(BACKGROUND_DEEP, BORDER, 6, 1, 6))
		t.set_stylebox("focus", kind, box(BACKGROUND_DEEP, ACCENT, 6, 2, 6))
		t.set_stylebox("read_only", kind, box(SURFACE, BORDER, 6, 1, 6))
	t.set_color("font_color", "LineEdit", TEXT_PRIMARY)
	t.set_color("font_placeholder_color", "LineEdit", TEXT_MUTED)
	t.set_stylebox("panel", "Tree", box(BACKGROUND_DEEP, BORDER, 6, 1, 4))
	t.set_stylebox("focus", "Tree", box(Color(0, 0, 0, 0), ACCENT, 6, 2, 4))
	t.set_stylebox("selected", "Tree", box(Color(ACCENT, 0.16), Color(ACCENT, 0.5), 4, 1, 2))
	t.set_stylebox("selected_focus", "Tree", box(Color(ACCENT, 0.22), ACCENT, 4, 1, 2))
	t.set_color("font_color", "Tree", TEXT_SECONDARY)
	t.set_color("font_selected_color", "Tree", TEXT_PRIMARY)
	t.set_stylebox("background", "ProgressBar", box(BACKGROUND_DEEP, BORDER, 4, 1, 0))
	t.set_stylebox("fill", "ProgressBar", box(SUCCESS, SUCCESS, 4, 0, 0))
	t.set_stylebox("panel", "TabContainer", box(SURFACE, BORDER, 6, 1, 8))
	t.set_stylebox("tab_selected", "TabContainer", box(SURFACE, ACCENT, 4, 1, 8))
	t.set_stylebox("tab_unselected", "TabContainer", box(BACKGROUND_DEEP, BORDER, 4, 1, 8))
	t.set_stylebox("tab_hovered", "TabContainer", box(SURFACE_ELEVATED, BORDER, 4, 1, 8))
	t.set_color("font_selected_color", "TabContainer", TEXT_PRIMARY)
	t.set_color("font_unselected_color", "TabContainer", TEXT_MUTED)
	return t


## Primary (solar) button: dark text on the accent colour, 2px focus ring, no glow.
static func make_primary(button: Button) -> void:
	button.add_theme_stylebox_override("normal", box(ACCENT, ACCENT, 6, 1, 8))
	button.add_theme_stylebox_override("hover", box(ACCENT_HOVER, ACCENT_HOVER, 6, 1, 8))
	button.add_theme_stylebox_override("pressed", box(ACCENT.darkened(0.12), ACCENT, 6, 1, 8))
	var focus := box(ACCENT, TEXT_PRIMARY, 6, 2, 8)
	button.add_theme_stylebox_override("focus", focus)
	for c in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
		button.add_theme_color_override(c, BACKGROUND_DEEP)


static func label(text: String, size: int = 14, color: Color = TEXT_PRIMARY) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	return l
