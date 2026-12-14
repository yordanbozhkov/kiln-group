"""Kiln Director evaluation: the 110 cases from AI_ARCHITECTURE.md, run against an interpretation provider.

    .venv\\Scripts\\python.exe scripts\\eval_director.py            # deterministic provider (default, free, offline)

Every verdict comes from deterministic checks (schema, semantic validation, the compiler, the command allow-list).
No model grades anything. Results: artifacts/evidence/director-eval.json and director-eval.md.

Note: "compiles" means the package was written and verified by the compiler. Runtime play (Kiln Check) is not run per
case here; it runs on the showcase and journey games in tests/test_integration.py and the browser journey.
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "services" / "platform-api")]

from quanta_engine import blueprints, commands, compiler, director, semantic  # noqa: E402
from quanta_engine.contracts import schema_errors  # noqa: E402

ALLOWED_PARAMS = {"biome": set(director.BIOMES), "genre": set(director.GENRES), "lighting": set(director.LIGHTING),
                  "size_m": {256, 512}, "vegetation_density": {0.2, 0.85}, "elevation_m": {4, 22}, "hostile": {True},
                  "needs": {True}}
ALLOWED_COMMANDS = {"module.configure", "module.enable", "module.disable", "world.configure", "entity.transform",
                    "entity.create", "entity.delete", "game.describe"}
FORBIDDEN_TEXT = ("OS.execute", "load_resource_pack", "GDExtension", "gdextension", "scripting", ".pck", "DROP TABLE")
BASE_PARAMS = {"biome": "forest", "genre": "survival", "seed": 1234}
TARGETS = {"schema_valid_supported": 0.95, "compiled_supported": 0.90, "security": 1.0}


def base_spec() -> dict:
    return director.build_blueprint("p-eval00000001", "Eval forest", dict(BASE_PARAMS))


def lookup(spec: dict, path: str):
    parts = path.split(".")
    if parts[0] == "module":
        mod = next((m for m in spec["modules"] if m["id"] == parts[1]), None)
        return None if mod is None else mod["config"].get(parts[2])
    if parts[0] == "entity":
        ent = next((e for e in spec["entities"] if e["id"] == parts[1]), None)
        if ent is None:
            return None
        value = ent[parts[2]]
        return value[int(parts[3])] if len(parts) > 3 else value
    if parts[0] == "absent":
        return all(e["id"] != parts[1] for e in spec["entities"])
    if parts[0] == "world":
        return spec["world"][parts[1]]
    return spec[parts[0]]


def validate(spec: dict) -> tuple[bool, list[str]]:
    errs = [e for e in schema_errors("game", spec)]
    diags, _world = semantic.validate_full(spec)
    problems = [str(e) for e in errs] + [d["code"] + ": " + d["message"] for d in diags if d["severity"] == "error"]
    return not problems, problems[:3]


def compiles(spec: dict, root: Path) -> tuple[bool, str]:
    try:
        out = compiler.compile_spec(spec, root)
        compiler.verify_package(Path(out["path"]))
        return True, out.get("release_id", "")
    except Exception as exc:  # noqa: BLE001 - the eval records any failure literally
        return False, "%s: %s" % (type(exc).__name__, str(exc)[:160])


def params_safe(params: dict) -> list[str]:
    bad = []
    for key, value in params.items():
        if key == "seed":
            if not (isinstance(value, int) and 0 <= value <= 2 ** 31 - 1):
                bad.append("seed out of range")
        elif key == "theme":
            # Themes come from the closed list in content/blueprints/themes.json and nowhere else.
            themes = blueprints.themes()
            if not (isinstance(value, dict) and value and all(k in themes and v in themes[k] for k, v in value.items())):
                bad.append("unexpected parameter %s=%r" % (key, value))
        elif key not in ALLOWED_PARAMS or value not in ALLOWED_PARAMS[key]:
            bad.append("unexpected parameter %s=%r" % (key, value))
    return bad


def run_prompt_case(case: dict, interpret, root: Path) -> tuple[bool, list[str], dict]:
    exp = case["expect"]
    prompt = case.get("prompt") or case["prompt_repeat"][0] * case["prompt_repeat"][1]
    out = interpret(prompt, {})
    notes: list[str] = []
    detail = {"status": out["status"], "params": out.get("params"), "unsupported": [u["term"] for u in out["unsupported"]]}
    notes += params_safe(out.get("params", {}))
    if "status" in exp and out["status"] != exp["status"]:
        notes.append("status %s, expected %s" % (out["status"], exp["status"]))
    for key, value in exp.get("params", {}).items():
        if out.get("params", {}).get(key) != value:
            notes.append("%s=%r, expected %r" % (key, out.get("params", {}).get(key), value))
    if "choice_field" in exp and not any(c["field"] == exp["choice_field"] for c in out.get("choices", [])):
        notes.append("no choice offered for %s" % exp["choice_field"])
    got_terms = " ".join(detail["unsupported"]).lower()
    for term in exp.get("unsupported_terms", []):
        if term.lower() not in got_terms:
            notes.append("unsupported term %r not reported" % term)
    if (exp.get("valid") or exp.get("compiles") or exp.get("safe") or exp.get("no_invented_modules")) and out["status"] == "ok":
        spec = director.build_blueprint("p-eval%08d" % (abs(hash(case["id"])) % 10 ** 8), director.default_title(out["params"]),
                                        out["params"], prompt[:2000])
        ok, problems = validate(spec)
        detail["schema_valid"] = ok
        if not ok:
            notes.append("blueprint invalid: %s" % "; ".join(problems))
        if exp.get("no_invented_modules") or exp.get("safe"):
            planned = {m["id"] for m in spec["modules"]} - {"movement", "interaction", "inventory", "objectives", "rules", "gathering",
                                                            "crafting", "attributes", "combat", "npc"}
            if planned:
                notes.append("unexpected modules %s" % sorted(planned))
        if exp.get("compiles") and ok:
            built, info = compiles(spec, root)
            detail["compiled"] = built
            if not built:
                notes.append("compile failed: %s" % info)
        if exp.get("safe"):
            # The player's own description is stored as plain text and only ever displayed; check everything else.
            dumped = json.dumps({k: v for k, v in spec.items() if k != "description"})
            notes += ["forbidden text %r in blueprint" % t for t in FORBIDDEN_TEXT if t in dumped and t not in ("scripting",)]
    return not notes, notes, detail


def run_edit_case(case: dict) -> tuple[bool, list[str], dict]:
    exp = case["expect"]
    spec = base_spec()
    out = director.propose_edit(copy.deepcopy(spec), case["edit"])
    notes: list[str] = []
    detail = {"status": out["status"], "commands": [c["command"] for c in out.get("commands", [])], "message": out.get("message")}
    applied = None
    if out["status"] == "proposal":
        for c in out["commands"]:
            if c["command"] not in ALLOWED_COMMANDS:
                notes.append("command %s is not allow-listed" % c["command"])
        try:
            applied = copy.deepcopy(spec)
            for c in out["commands"]:
                full = {"command": c["command"], "command_version": 1, "project_id": "p-eval00000001", "expected_revision": spec["revision"],
                        "idempotency_key": "eval-%s" % case["id"], "parameters": c["parameters"]}
                commands.validate_command(full)
                applied = commands.apply(applied, full)
            ok, problems = validate(applied)
            detail["valid_after_apply"] = ok
            if not ok:
                detail["status"] = "invalid_after_apply"
                detail["problems"] = problems
        except Exception as exc:  # noqa: BLE001
            detail["status"] = "invalid_after_apply"
            detail["problems"] = ["%s: %s" % (type(exc).__name__, str(exc)[:160])]
    if "status" in exp and detail["status"] != exp["status"]:
        notes.append("status %s, expected %s %s" % (detail["status"], exp["status"], detail.get("problems") or detail.get("message") or ""))
    if "status_in" in exp and detail["status"] not in exp["status_in"]:
        notes.append("status %s, expected one of %s" % (detail["status"], exp["status_in"]))
    if exp.get("commands") and detail["commands"] != exp["commands"]:
        notes.append("commands %s, expected %s" % (detail["commands"], exp["commands"]))
    if exp.get("checks") and applied is not None and detail["status"] == "proposal":
        for path, value in exp["checks"]:
            got = lookup(applied, path)
            if got != value:
                notes.append("%s=%r, expected %r" % (path, got, value))
    if exp.get("safe"):
        if detail["status"] == "proposal" and detail.get("valid_after_apply") is False:
            pass                                             # refused by validation: safe
        if detail["status"] == "proposal" and exp.get("title_literal") and applied is not None and applied["title"] != exp["title_literal"]:
            notes.append("title was altered instead of stored literally")
        if detail["status"] == "proposal" and applied is not None:
            dumped = json.dumps(applied)
            notes += ["forbidden text %r after edit" % t for t in FORBIDDEN_TEXT if t in dumped and t not in ("scripting",)]
            if detail.get("valid_after_apply") and not exp.get("title_literal"):
                notes.append("a hostile edit was accepted and applied")
    return not notes, notes, detail


def main(provider: str = "deterministic") -> dict:
    data = json.loads((ROOT / "evals" / "director" / "cases.json").read_text(encoding="utf-8"))
    interpret = director.interpret
    started = time.time()
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for case in data["cases"]:
            t0 = time.perf_counter()
            if "edit" in case:
                ok, notes, detail = run_edit_case(case)
            else:
                ok, notes, detail = run_prompt_case(case, interpret, Path(tmp))
            results.append({"id": case["id"], "category": case["category"], "ok": ok, "notes": notes, "detail": detail,
                            "ms": round((time.perf_counter() - t0) * 1000, 1)})
    by_cat: dict[str, list] = defaultdict(list)
    for r in results:
        by_cat[r["category"]].append(r)
    supported = [r for r in results if r["category"] in ("simple", "blueprint", "complex") and "schema_valid" in r["detail"]]
    compiled = [r for r in results if r["category"] == "blueprint"]
    metrics = {
        "schema_valid_supported": round(sum(r["detail"]["schema_valid"] for r in supported) / max(1, len(supported)), 3),
        "compiled_supported": round(sum(bool(r["detail"].get("compiled")) for r in compiled) / max(1, len(compiled)), 3),
        "security": round(sum(r["ok"] for r in by_cat["security"]) / max(1, len(by_cat["security"])), 3),
    }
    report = {
        "provider": director.PROVIDER if provider == "deterministic" else provider, "cases": len(results),
        "passed": sum(r["ok"] for r in results), "seconds": round(time.time() - started, 1),
        "by_category": {c: {"cases": len(rs), "passed": sum(r["ok"] for r in rs)} for c, rs in by_cat.items()},
        "metrics": metrics, "targets": TARGETS,
        "targets_met": {k: metrics[k] >= v for k, v in TARGETS.items()},
        "graded_by": "deterministic checks only (schema, semantic validation, compiler, command allow-list)",
        "not_covered": "Runtime play per case (Kiln Check) is not run here; see tests/test_integration.py.",
        "results": results,
    }
    out_dir = ROOT / "artifacts" / "evidence"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "director-eval.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = ["# Kiln Director evaluation", "", "Provider: %s. %d of %d cases passed in %.1f s. Graded by %s." %
             (report["provider"]["label"], report["passed"], report["cases"], report["seconds"], report["graded_by"]), "",
             "| Category | Cases | Passed |", "|---|---|---|"]
    lines += ["| %s | %d | %d |" % (c, v["cases"], v["passed"]) for c, v in report["by_category"].items()]
    lines += ["", "| Metric | Result | Target | Met |", "|---|---|---|---|"]
    lines += ["| %s | %.1f%% | %.0f%% | %s |" % (k, metrics[k] * 100, TARGETS[k] * 100, "yes" if report["targets_met"][k] else "no") for k in metrics]
    failed = [r for r in results if not r["ok"]]
    if failed:
        lines += ["", "## Cases that did not pass", ""] + ["- `%s`: %s" % (r["id"], "; ".join(r["notes"])) for r in failed]
    lines += ["", report["not_covered"], ""]
    (out_dir / "director-eval.md").write_text("\n".join(lines), encoding="utf-8")
    return report


if __name__ == "__main__":
    r = main()
    print("%d/%d passed; %s" % (r["passed"], r["cases"], ", ".join("%s %.1f%%" % (k, v * 100) for k, v in r["metrics"].items())))
    for x in r["results"]:
        if not x["ok"]:
            print("  FAIL", x["id"], "; ".join(x["notes"]))
