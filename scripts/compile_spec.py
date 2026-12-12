"""Compile a game spec JSON file into a package directory (developer/test utility).

Usage: python scripts/compile_spec.py <spec.json> <output-root>
Prints the package path and release id as JSON. Exits 1 with diagnostics if the spec is not releasable.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from quanta_engine import compiler  # noqa: E402
from quanta_engine.canonical import parse_strict  # noqa: E402


def main() -> int:
    spec = parse_strict(Path(sys.argv[1]).read_bytes())
    try:
        out = compiler.compile_spec(spec, Path(sys.argv[2]))
    except compiler.CompileError as exc:
        print(json.dumps({"ok": False, "diagnostics": exc.diagnostics}, indent=2))
        return 1
    print(json.dumps({"ok": True, "path": str(out["path"]), "release_id": out["manifest"]["release_id"],
                      "manifest_hash": out["manifest_hash"], "world_sha256": out["world_sha256"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
