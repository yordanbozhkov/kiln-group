"""Platform art plumbing (starter pack step 1 and spec 04): the copies in the web app and the Godot project match
assets/, the brand files the handover names exist under their old names, and nothing references the Quanta logo."""
import json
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
