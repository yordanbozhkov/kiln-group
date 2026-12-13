"""Platform art plumbing (starter pack step 1 and spec 04): the copies in the web app and the Godot project match
assets/, the brand files the handover names exist under their old names, and nothing references the Quanta logo."""
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
WEB = ROOT / "apps" / "platform-web"
RUNTIME = ROOT / "apps" / "game-runtime"


def test_generated_copies_match_assets():
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "sync_assets.py"), "--check"], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout[-3000:]


def test_brand_files_keep_their_old_names_as_copies():
    brand = ASSETS / "brand"
    pairs = {"logo-horizontal.svg": "logo/kiln-lockup-snow.svg", "symbol-solar.svg": "logo/kiln-mark-color.svg",
             "symbol-color.svg": "logo/kiln-mark-color.svg", "symbol-white.svg": "logo/kiln-mark-snow.svg",
             "symbol-black.svg": "logo/kiln-mark-night.svg", "app-icon.svg": "app-icons/kiln-app-icon.svg"}
    for old, new in pairs.items():
        assert (brand / old).read_bytes() == (brand / new).read_bytes(), old
    for svg in (brand / "logo").glob("*.svg"):
        assert "<text" not in svg.read_text(encoding="utf-8"), "%s must be outlined (no font needed)" % svg.name


def test_no_reference_to_the_quanta_logo_files():
    hits = []
    for base, pattern in ((WEB / "app", "*.ts*"), (WEB / "components", "*.tsx"), (RUNTIME, "*.gd"), (RUNTIME, "*.cfg"), (RUNTIME, "*.godot")):
        for p in base.rglob(pattern):
            if "node_modules" in p.parts or ".godot" in p.parts:
                continue
            if "archive-quanta" in p.read_text(encoding="utf-8"):
                hits.append(str(p.relative_to(ROOT)))
    assert hits == []


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    return struct.unpack(">II", data[16:24])


def test_web_icons_are_the_kiln_mark_at_the_stated_sizes():
    public = WEB / "public"
    assert png_size(public / "icon-192.png") == (192, 192)
    assert png_size(public / "icon-512.png") == (512, 512)
    assert png_size(public / "apple-touch-icon.png") == (180, 180)
    assert png_size(public / "og-image.png") == (1200, 630)
    assert "#FF8A4C" in (public / "favicon.svg").read_text(encoding="utf-8")       # fire arch
    ico = (public / "favicon.ico").read_bytes()
    assert ico[:4] == b"\x00\x00\x01\x00" and struct.unpack("<H", ico[4:6])[0] >= 3   # a real multi-size icon
    layout = (WEB / "app" / "layout.tsx").read_text(encoding="utf-8")
    for needle in ("/favicon.svg", "/favicon.ico", "/apple-touch-icon.png", "/og-image.png", "/manifest.webmanifest"):
        assert needle in layout, needle
    assert (WEB / "app" / "manifest.ts").is_file()


def test_native_icons_come_from_the_pack():
    assert (RUNTIME / "icon.ico").read_bytes() == (ASSETS / "brand" / "app-icons" / "kiln-app-icon.ico").read_bytes()
    assert png_size(RUNTIME / "icon.png") == (512, 512)
    preset = (RUNTIME / "export_presets.cfg").read_text(encoding="utf-8")
    assert 'application/icon="res://icon.ico"' in preset
    project = (RUNTIME / "project.godot").read_text(encoding="utf-8")
    assert 'config/icon="res://icon.png"' in project


def test_kiln_icons_are_generated_for_the_web_and_used_by_the_hotbar():
    meta = json.loads((ASSETS / "icons" / "icons.json").read_text(encoding="utf-8"))
    module = (WEB / "lib" / "kiln-icons.ts").read_text(encoding="utf-8")
    for icon in meta["icons"]:
        assert '"%s":' % icon["name"] in module, icon["name"]
    ui = (WEB / "components" / "ui.tsx").read_text(encoding="utf-8")
    for studio in ("game", "world", "gameplay", "assets", "characters", "sound"):
        assert '%s: "studio-%s"' % (studio, studio) in ui, studio


# ---- the art manifest (spec 04 section 3) ---------------------------------------------------------------------------
ART = ASSETS / "art"
MANIFEST = json.loads((ART / "manifest.json").read_text(encoding="utf-8"))
ART_KINDS = {"preset_cover", "option_illustration", "scene", "firing_frame", "badge", "director_avatar"}


def _image_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if path.suffix == ".png":
        assert data[:8] == b"\x89PNG\r\n\x1a\n", path
        return struct.unpack(">II", data[16:24])
    head = re.search(r"<svg\b[^>]*>", data.decode("utf-8")).group(0)
    width, height = re.search(r'\bwidth="([\d.]+)', head), re.search(r'\bheight="([\d.]+)', head)
    if width and height:
        return round(float(width.group(1))), round(float(height.group(1)))
    box = [float(v) for v in re.search(r'viewBox="([^"]+)"', head).group(1).split()]
    return round(box[2]), round(box[3])


def test_every_art_item_has_a_file_of_the_stated_size_and_alt_text():
    ids = [item["id"] for item in MANIFEST["items"]]
    assert len(ids) == len(set(ids)), "art ids must be unique"
    for item in MANIFEST["items"]:
        path = ART / item["file"]
        assert path.is_file(), "%s: %s is missing" % (item["id"], item["file"])
        assert item["kind"] in ART_KINDS, item["id"]
        assert item["status"] in ("placeholder", "final"), item["id"]
        assert isinstance(item.get("alt"), str), "%s needs alt text (empty only for decorative art)" % item["id"]
        assert list(_image_size(path)) == item["size"], "%s: the file is %s, the manifest says %s" % (item["id"], _image_size(path), item["size"])
        if item["status"] == "placeholder":
            assert item["file"].startswith("placeholder/"), item["id"]


def test_final_art_needs_a_complete_source():
    def complete(source: dict) -> bool:
        return all(isinstance(source.get(key), str) and source[key].strip() for key in ("type", "by", "date", "licence"))
    for item in MANIFEST["items"]:
        if item["status"] == "final":
            assert complete(item.get("source") or {}), "%s is final but its source is incomplete" % item["id"]
            assert not item["file"].startswith("placeholder/"), item["id"]
    # The rule itself, on a made-up item: a final picture with no licence is refused.
    assert not complete({"type": "artist_contract", "by": "A. Artist", "date": "2027-01-10"})
    assert complete({"type": "artist_contract", "by": "A. Artist", "date": "2027-01-10", "licence": "Kiln-owned"})


def test_no_art_file_outside_the_manifest():
    listed = {item["file"] for item in MANIFEST["items"]}
    found = {p.relative_to(ART).as_posix() for p in ART.rglob("*") if p.is_file() and p.suffix in (".png", ".svg", ".webp", ".jpg")}
    # A cover keeps its vector source beside the PNG (spec 04 section 4).
    sources = {f[:-4] + ".svg" for f in listed if f.endswith(".png")}
    assert found - listed - sources == set(), "art files the manifest does not list: %s" % sorted(found - listed - sources)


def test_code_names_art_by_id_never_by_path():
    ids = {item["id"] for item in MANIFEST["items"]}
    web_sources = [p for folder in ("app", "components", "lib") for p in (WEB / folder).rglob("*.ts*") if p.name != "art-manifest.json"]
    for path in web_sources:
        text = path.read_text(encoding="utf-8")
        if path.name != "art.ts":
            assert not re.search(r"""["'`]/art/""", text), "%s names an art file by path; use art(id)" % path.name
        for used in re.findall(r"""\bart\(\s*["']([^"']+)["']""", text) + re.findall(r"""<Art\b[^>]*?\bid=["']([^"']+)["']""", text):
            assert used in ids, "%s uses art id %s, which the manifest does not list" % (path.name, used)
    for path in RUNTIME.rglob("*.gd"):
        text = path.read_text(encoding="utf-8")
        if path.name != "art_index.gd":
            assert "res://assets/art/" not in text, "%s names an art file by path; use ui/art.gd" % path.name
        for used in re.findall(r"""\bArt\.(?:view|texture|alt|has|is_placeholder)\(\s*"([^"]+)\"""", text):
            assert used in ids, "%s uses art id %s, which the manifest does not list" % (path.name, used)


def test_a_placeholder_always_carries_the_concept_art_tag():
    component = (WEB / "components" / "Art.tsx").read_text(encoding="utf-8")
    assert "item.placeholder && tag ? <ConceptTag />" in component and "Concept art" in component
    # A view that switches the corner tag off (pictures too small to carry it) shows the tag once in text instead.
    for folder in ("app", "components"):
        for path in (WEB / folder).rglob("*.tsx"):
            text = path.read_text(encoding="utf-8")
            if path.name != "Art.tsx" and re.search(r"<Art\b[^>]*\btag=\{false\}", text):
                assert "<ConceptTag" in text or "conceptNote" in text, "%s hides the tag without showing it elsewhere" % path.name
    native = (RUNTIME / "ui" / "art.gd").read_text(encoding="utf-8")
    assert 'TAG_TEXT := "Concept art"' in native and "ArtIndex.is_placeholder(id)" in native
    index = (RUNTIME / "ui" / "art_index.gd").read_text(encoding="utf-8")
    # The studio carries the kinds it shows (no badges); each one is in the generated index.
    for item in json.loads((RUNTIME / "assets" / "art" / "manifest.json").read_text(encoding="utf-8"))["items"]:
        assert '"%s"' % item["id"] in index, item["id"]
