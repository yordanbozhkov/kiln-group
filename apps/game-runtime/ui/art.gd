extends RefCounted
## Platform art for Kiln Studio, by manifest id (docs/kiln/specs/04-art-and-assets.md). A placeholder picture always
## carries a "Concept art" tag. The textures come from the generated index (ui/art_index.gd); nothing here reads a
## game package, and no game package can name platform art.

const ArtIndex := preload("res://ui/art_index.gd")
const QuantaTheme := preload("res://ui/quanta_theme.gd")

const TAG_TEXT := "Concept art"


static func has(id: String) -> bool:
	return ArtIndex.has(id)


static func alt(id: String) -> String:
	return ArtIndex.alt(id)


static func is_placeholder(id: String) -> bool:
	return ArtIndex.is_placeholder(id)


static func texture(id: String) -> Texture2D:
	return ArtIndex.texture(id)


## A picture that fills `min_size`, cropped to cover. With `tag`, a placeholder shows "Concept art" in its corner.
## Pass tag = false only for pictures too small to carry it; the same view then shows the tag once in text.
static func view(id: String, min_size: Vector2, tag: bool = true, cover: bool = true) -> Control:
	var box := Control.new()
	box.custom_minimum_size = min_size
	box.clip_contents = true
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var tex := ArtIndex.texture(id)
	if tex == null:
		return box
	var rect := TextureRect.new()
	rect.texture = tex
	rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	rect.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED if cover else TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	rect.tooltip_text = ArtIndex.alt(id)
	box.add_child(rect)
	if tag and ArtIndex.is_placeholder(id):
		box.add_child(tag_label())
	return box


## The corner tag for a placeholder picture.
static func tag_label() -> Control:
	var panel := PanelContainer.new()
	var style := StyleBoxFlat.new()
	style.bg_color = QuantaTheme.NIGHT_SKY
	style.set_corner_radius_all(6)
	style.content_margin_left = 8
	style.content_margin_right = 8
	style.content_margin_top = 3
	style.content_margin_bottom = 3
	panel.add_theme_stylebox_override("panel", style)
	panel.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	panel.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	panel.position = Vector2(-8, 8)
	panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var label := Label.new()
	label.text = TAG_TEXT
	label.add_theme_font_size_override("font_size", 12)
	label.add_theme_color_override("font_color", QuantaTheme.SNOW)
	panel.add_child(label)
	return panel
