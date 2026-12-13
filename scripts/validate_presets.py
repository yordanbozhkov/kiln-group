"""Validates the New game data (adapted from the starter pack's reference/validate_pack.py).

Checks: the capability registry and every gallery preset against their contracts; every preset value exists in the
registry; every preset tagged `launch` is fully ready on Godot; every ready option's module is a supported module;
and every launch preset compiles into a game that passes blueprint validation and honours its registry mapping.

    .venv\\Scripts\\python.exe scripts\\validate_presets.py        exit 0 when everything holds
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from quanta_engine import catalogue, director, presets, semantic  # noqa: E402


def main() -> int:
    errors: list[str] = []
    registry = presets.registry()                      # raises if the registry breaks its contract
    support = catalogue.module_registry()["support"]
    for cap in registry["capabilities"]:
        godot = cap["support"].get("godot", {})
        if godot.get("status") in ("ready", "preview"):
            modules = list(godot.get("requires_modules", [])) + [m for m in [godot.get("maps_to", {}).get("module")] if m]
            for mid in modules:
                if support.get(mid) == "planned":
                    errors.append("%s.%s is %s but needs the planned module %s" % (cap["dimension"], cap["value"], godot["status"], mid))
    for preset in presets.gallery():                   # raises if a preset breaks its contract
        name = preset["preset_id"]
        result = presets.check(preset, "godot")
        unknown = [c["value"] for c in result["choices"] if c["note"] == presets.UNKNOWN_NOTE]
        if unknown:
            errors.append("%s: values missing from the registry: %s" % (name, unknown))
        tags = preset.get("tags", [])
        if "launch" in tags and result["overall"] != "ready":
            errors.append("%s: tagged launch but is %s: %s" % (name, result["overall"], [c["value"] for c in result["choices"] if c["status"] != "ready"]))
        if "launch" not in tags and result["overall"] == "ready":
            errors.append("%s: fully ready but not tagged launch" % name)
        built = ""
        if result["can_generate"]:
            compiled = presets.compile_params(preset)
            spec = director.build_blueprint("p-000000000000", preset.get("title", name), dict(compiled["params"], seed=20261213))
            diags, _world = semantic.validate_full(spec)
            problems = [d["message"] for d in diags if d["severity"] == "error"] + presets.unmet(spec, compiled)
            if problems:
                errors.append("%s: the compiled game is not valid: %s" % (name, problems[0]))
            built = "  builds: %d modules, %d objectives" % (len(spec["modules"]), len(spec["objectives"]))
        print("%-24s %-12s can_generate=%-5s%s" % (name, result["overall"], result["can_generate"], built))
    print()
    print("registry %s: %d options, %d gallery presets" % (registry["registry_version"], len(registry["capabilities"]), len(presets.gallery())))
    print("OK" if not errors else "\n".join(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
