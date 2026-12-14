"""Authoring utility: regenerates content/showcases/*.json from the deterministic blueprint builder.

The committed JSON files are the showcase game specifications. They are plain data validated by the
same contracts as any creator project; the runtime contains no code specific to them.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from quanta_engine import director, semantic  # noqa: E402

SHOWCASES = [
    ("afterlight", "Afterlight",
     "The light is going and the forest is getting cold. Gather stone, fibre and wood, craft a camp kit, carry it to the clearing and light the campfire before dark.",
     {"biome": "forest", "genre": "survival", "lighting": "dusk", "seed": 408127, "vegetation_density": 0.6, "elevation_m": 12}),
    ("last_coast", "The Last Coast",
     "A survey island with a dead transmitter. Recover four signal components along the shore, send the signal from the tower and walk out to the rescue point.",
     {"biome": "island", "genre": "exploration", "lighting": "day", "seed": 408128, "size_m": 512, "vegetation_density": 0.5, "elevation_m": 14}),
    ("sector_17", "Sector 17",
     "An abandoned freight yard under grey skies. Recover supplies, take the access card from the guarded locker and open the exit gate.",
     {"biome": "industrial", "genre": "scavenging", "lighting": "overcast", "seed": 408129, "hostile": True, "vegetation_density": 0.4, "elevation_m": 2}),
]


def main() -> int:
    out_dir = ROOT / "content" / "showcases"
    out_dir.mkdir(parents=True, exist_ok=True)
    for project_id, title, description, params in SHOWCASES:
        spec = director.build_blueprint(project_id, title, params, description)
        diags, _ = semantic.validate_full(spec)
        if semantic.has_errors(diags):
            print(project_id, "INVALID", diags)
            return 1
        (out_dir / f"{project_id}.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(project_id, "ok", len(spec["entities"]), "entities", [d["code"] for d in diags])
    return 0


if __name__ == "__main__":
    sys.exit(main())
