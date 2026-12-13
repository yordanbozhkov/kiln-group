"""Kiln brand acceptance checks (handover section 9): contrast of the colour pairs the UI uses, no old Quanta colours
or visible names in user-facing source, no trademark symbols, the Godot theme mirrors the tokens, fonts are bundled
with their licences."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOKENS = json.loads((ROOT / "design" / "tokens" / "kiln.json").read_text(encoding="utf-8"))["color"]
WEB = ROOT / "apps" / "platform-web"
RUNTIME = ROOT / "apps" / "game-runtime"


def luminance(hex_colour: str) -> float:
    def channel(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_colour.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# (foreground, background, minimum): 4.5 for text, 3.0 for large text, focus rings and control borders (WCAG 1.4.11).
PAIRS = [
    ("snow", "night-sky", 4.5), ("snow", "panel", 4.5), ("snow", "panel-raised", 4.5), ("snow", "night-well", 4.5),
    ("mist", "night-sky", 4.5), ("mist", "panel", 4.5), ("mist", "panel-raised", 4.5),
    ("haze", "night-sky", 4.5), ("haze", "panel", 4.5), ("haze", "deepwater", 4.5),
    ("night-sky", "fire", 4.5), ("night-sky", "fire-hover", 4.5), ("night-sky", "snow", 4.5), ("night-sky", "meadow", 4.5),
    ("night-sky", "rose", 4.5), ("night-sky", "lantern", 4.5),
    ("fire", "night-sky", 4.5), ("meadow", "night-sky", 4.5), ("rose", "night-sky", 4.5), ("sea", "night-sky", 4.5),
    ("lantern", "night-sky", 3.0), ("lantern", "panel", 3.0), ("line-control", "night-sky", 3.0), ("line-control", "panel", 3.0),
]


@pytest.mark.parametrize("fg,bg,minimum", PAIRS)
def test_colour_pairs_meet_wcag_contrast(fg, bg, minimum):
    ratio = contrast(TOKENS[fg], TOKENS[bg])
    assert ratio >= minimum, "%s on %s is %.2f:1, needs %.1f:1" % (fg, bg, ratio, minimum)


def user_facing_files():
    globs = [(WEB / "app", "*.tsx"), (WEB / "app", "*.ts"), (WEB / "components", "*.tsx"), (WEB / "lib", "*.ts"),
             (RUNTIME, "*.gd"), (ROOT / "services" / "platform-api" / "quanta_api", "*.py")]
    for base, pattern in globs:
        for path in base.rglob(pattern):
            if "node_modules" not in path.parts and ".godot" not in path.parts:
                yield path


OLD_HEX = ["#10121A", "#F4D451", "#FFE477", "#EF626B", "#57C78B"]


def test_no_old_quanta_colours_in_user_facing_source():
    hits = []
    for path in list(user_facing_files()) + [WEB / "app" / "globals.css"]:
        text = path.read_text(encoding="utf-8").upper()
        hits += ["%s: %s" % (path.relative_to(ROOT), h) for h in OLD_HEX if h in text]
    assert hits == []


# Visible strings only: identifiers the handover keeps (quanta_engine, QUANTA_*, X-Quanta-Client, quanta.* keys,
# quanta:motion, QuantaPreAlpha) are excluded by these patterns.
VISIBLE_OLD = re.compile(r"""["'>`]([^"'<`]*\b(Quanta(?! ?Pre)|Game Director|Game Check|Quanta Studio|Quanta Play)\b[^"'<`]*)["'<`]""")
ALLOWED = re.compile(r"X-Quanta|quanta[._:]|QUANTA_|QuantaPreAlpha|quanta_api|quanta_engine|Use-QuantaPath|pre-rebrand|formerly")


def test_no_old_names_in_visible_strings():
    hits = []
    for path in user_facing_files():
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith(("#", "//", "*", "\"\"\"", "##")) or ALLOWED.search(line):
                continue
            if VISIBLE_OLD.search(line):
                hits.append("%s:%d: %s" % (path.relative_to(ROOT), n, stripped[:120]))
    assert hits == []


def test_no_trademark_symbols_anywhere_user_facing():
    hits = [str(p.relative_to(ROOT)) for p in list(user_facing_files()) + list((ROOT / "assets" / "brand").glob("*.svg"))
            if "®" in p.read_text(encoding="utf-8") or "™" in p.read_text(encoding="utf-8")]
    assert hits == []


def test_godot_theme_mirrors_the_dusk_tokens():
    theme = (RUNTIME / "ui" / "quanta_theme.gd").read_text(encoding="utf-8")
    for name, value in TOKENS.items():
        const = name.upper().replace("-", "_")
        assert re.search(r'const %s := Color\("%s"\)' % (const, value), theme, re.IGNORECASE), "%s missing or different in the native theme" % name


def test_fonts_are_bundled_with_licences():
    fonts = RUNTIME / "assets" / "fonts"
    for f in ("Unbounded-Variable.ttf", "Rubik-Variable.ttf", "Unbounded-OFL.txt", "Rubik-OFL.txt"):
        assert (fonts / f).is_file(), f
    for lic in ("Unbounded-OFL.txt", "Rubik-OFL.txt"):
        assert "SIL Open Font License" in (fonts / lic).read_text(encoding="utf-8")
    preset = (RUNTIME / "export_presets.cfg").read_text(encoding="utf-8")
    assert "assets/fonts/*" in preset
    # The web serves the fonts itself: every @font-face file exists under public/fonts, and no font package is fetched.
    css = (WEB / "app" / "globals.css").read_text(encoding="utf-8")
    served = re.findall(r'url\("/fonts/([^"]+)"\)', css)
    assert len(served) == 7 and all((WEB / "public" / "fonts" / f).is_file() for f in served), served
    assert "http" not in "".join(re.findall(r"@font-face \{[^}]*\}", css))
    for family in ("unbounded", "rubik"):
        assert "SIL Open Font License" in (ROOT / "assets" / "fonts" / family / "OFL.txt").read_text(encoding="utf-8")


def test_page_title_template_and_wordmark():
    layout = (WEB / "app" / "layout.tsx").read_text(encoding="utf-8")
    assert '"%s · Kiln"' in layout
    assert "KILN" in (WEB / "components" / "ui.tsx").read_text(encoding="utf-8")
