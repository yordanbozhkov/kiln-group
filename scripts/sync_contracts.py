"""Copies the runtime-relevant contracts and the New game data into the Godot project.

The runtime validates packages with the same schema files the compiler uses, and Kiln Studio's New game screen reads
the same capability registry and gallery presets as the web app (res://contracts, res://content).
tests/test_contracts.py asserts the copies are byte-identical so the sides cannot drift.

    .venv\\Scripts\\python.exe scripts\\sync_contracts.py           copy
    .venv\\Scripts\\python.exe scripts\\sync_contracts.py --check   exit 1 and list what is out of date
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "apps" / "game-runtime"
RUNTIME_CONTRACTS = ("game.schema.json", "world.schema.json", "release-manifest.schema.json",
                     "preset.schema.json", "capability-registry.schema.json")


def plan() -> dict[Path, Path]:
    """target -> source for every synced file."""
    out = {RUNTIME / "contracts" / name: ROOT / "contracts" / name for name in RUNTIME_CONTRACTS}
    out[RUNTIME / "content" / "capabilities.json"] = ROOT / "content" / "capabilities.json"
    for preset in sorted((ROOT / "content" / "presets").glob("*.json")):
        out[RUNTIME / "content" / "presets" / preset.name] = preset
    return out


def stale() -> list[str]:
    expected = plan()
    out = [str(t.relative_to(ROOT)) for t, s in expected.items() if not t.is_file() or t.read_bytes() != s.read_bytes()]
    folder = RUNTIME / "content" / "presets"
    out += ["%s (no longer a preset)" % p.relative_to(ROOT) for p in (folder.glob("*.json") if folder.is_dir() else []) if p not in expected]
    return out


def main() -> int:
    if "--check" in sys.argv:
        problems = stale()
        for p in problems:
            print("out of date:", p)
        return 1 if problems else 0
    for target, source in plan().items():
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_file() or target.read_bytes() != source.read_bytes():
            target.write_bytes(source.read_bytes())
            print("synced", target.relative_to(RUNTIME))
    for extra in stale():
        print("remove by hand:", extra)
    return 0


if __name__ == "__main__":
    sys.exit(main())
