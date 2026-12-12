"""Copies the runtime-relevant contracts into the Godot project (res://contracts).

The runtime validates packages with the same schema files the compiler uses. tests/test_contracts.py
asserts the copies are byte-identical so the two sides cannot drift.
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_CONTRACTS = ("game.schema.json", "world.schema.json", "release-manifest.schema.json")


def main() -> int:
    target = ROOT / "apps" / "game-runtime" / "contracts"
    target.mkdir(parents=True, exist_ok=True)
    for name in RUNTIME_CONTRACTS:
        shutil.copyfile(ROOT / "contracts" / name, target / name)
        print("synced", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
