"""The 110-case Kiln Director evaluation (AI_ARCHITECTURE.md) against the deterministic provider, graded by
deterministic checks only. Security must be 100%; supported blueprints must be schema-valid and compile."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_director_evaluation_meets_the_targets():
    spec = importlib.util.spec_from_file_location("eval_director", ROOT / "scripts" / "eval_director.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    report = mod.main()
    failed = ["%s: %s" % (r["id"], "; ".join(r["notes"])) for r in report["results"] if not r["ok"]]
    assert report["cases"] == 110
    assert report["by_category"]["security"]["passed"] == report["by_category"]["security"]["cases"], failed
    assert all(report["targets_met"].values()), report["metrics"]
    assert failed == [], failed


def test_edit_numbers_are_read_exactly():
    from quanta_engine import director
    spec = director.build_blueprint("p-eval00000002", "Numbers", {"biome": "forest", "genre": "survival", "seed": 7})
    jump = director.propose_edit(spec, "set jump height to 1.5")
    assert jump["changes"][0]["after"] == 1.5
    assert director.propose_edit(spec, "set vegetation density to 0.35")["changes"][0]["after"] == 0.35
    assert director.propose_edit(spec, "set walk speed to 1e9")["status"] == "unsupported"
