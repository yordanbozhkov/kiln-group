"""Static checks of the Godot runtime source. They read files only and need no Godot, so they run everywhere,
including CI: no game-specific branches, no code loaded from packages, no I/O in gameplay modules, the save folder."""
import re

from conftest import ROOT

RUNTIME = ROOT / "apps" / "game-runtime"


def runtime_sources():
    return [p for p in RUNTIME.rglob("*.gd") if ".godot" not in p.parts]


def test_no_game_specific_branches_in_runtime_or_engine():
    names = re.compile(r"afterlight|last[ _]coast|sector[ _]17", re.IGNORECASE)
    scanned = runtime_sources() + list((ROOT / "engine" / "quanta_engine").glob("*.py")) + \
        list((ROOT / "services" / "platform-api" / "quanta_api").glob("*.py"))
    assert len(scanned) > 25
    hits = [str(p.relative_to(ROOT)) for p in scanned if names.search(p.read_text(encoding="utf-8"))]
    assert hits == [], "showcase names must only appear in data: %s" % hits


def test_runtime_never_loads_code_from_packages():
    forbidden = re.compile(r"load_resource_pack|GDExtension|OS\.execute|OS\.create_process|OS\.shell_open|Expression\.new|"
                           r"JavaScriptBridge|ClassDB\.instantiate|str_to_var|bytes_to_var_with_objects")
    hits = {str(p.relative_to(ROOT)): forbidden.findall(p.read_text(encoding="utf-8")) for p in runtime_sources()}
    assert {k: v for k, v in hits.items() if v} == {}
    # Dynamic load() is only ever used with literal res:// script paths, never with package data.
    dynamic = re.compile(r"(?<![a-z_])load\(([^)]*)\)")
    for p in runtime_sources():
        for arg in dynamic.findall(p.read_text(encoding="utf-8")):
            assert arg.strip().startswith('"res://'), "%s: load(%s)" % (p.name, arg)


def test_gameplay_modules_have_no_io_or_network_access():
    forbidden = re.compile(r"FileAccess|DirAccess|HTTPRequest|HTTPClient|StreamPeer|ResourceLoader|OS\.|Engine\.get_singleton")
    for p in (RUNTIME / "gameplay").glob("*.gd"):
        assert not forbidden.search(p.read_text(encoding="utf-8")), p.name
    # Network access exists only in the native studio (loopback API client).
    net = re.compile(r"HTTPRequest|HTTPClient|StreamPeerTCP|WebSocketPeer|ENetMultiplayerPeer")
    users = sorted({p.relative_to(RUNTIME).parts[0] for p in runtime_sources() if net.search(p.read_text(encoding="utf-8"))})
    assert users in ([], ["studio"]), users


def test_project_keeps_the_pre_rebrand_save_folder():
    """Saves and settings live in user://, which custom_user_dir_name maps to %APPDATA%/QuantaPreAlpha. It must not change."""
    text = (RUNTIME / "project.godot").read_text(encoding="utf-8")
    assert 'config/custom_user_dir_name="QuantaPreAlpha"' in text and 'config/use_custom_user_dir=true' in text
    assert 'config/name="Kiln"' in text
