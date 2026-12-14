"""Newcomer descriptions: how much of what a first-time builder writes does the keyword interpreter read, and does it
say what it did not use?

    .venv\\Scripts\\python.exe scripts\\eval_newcomer.py

Deterministic and offline: no model is called and no model grades anything. Each case lists what an honest reading
has to contain, and the starting preset New game would pick from that reading must agree with it (the same
calls /presets/match makes). A case is a strict hit when every expectation is met; the share of expectations met is
also kept,
so a near miss is visible. Results: artifacts/evidence/newcomer-eval.json and newcomer-eval.md.

Two sets are reported apart. "development" cases came from the review panel and were in view while the interpreter
was changed, so their rate says the reported defects are fixed and nothing more. "fresh" cases were written
afterwards and before the interpreter was run on them; that rate is the nearer one to a real first visit, and it is
still a small set written by the builder of the interpreter, not by real newcomers.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "engine")]

from quanta_engine import director, presets  # noqa: E402

CASES = ROOT / "evals" / "director" / "newcomer.json"
OUT = ROOT / "artifacts" / "evidence"


def grade(case: dict, read: dict) -> tuple[int, int, list[str]]:
    """(expectations met, expectations, what was missed)."""
    exp, met, total, missed = case["expect"], 0, 0, []

    def check(ok: bool, what: str) -> None:
        nonlocal met, total
        total += 1
        if ok:
            met += 1
        else:
            missed.append(what)
    params = read.get("params", {})
    if "status" in exp:
        check(read["status"] == exp["status"], "status %s, expected %s" % (read["status"], exp["status"]))
    sources = {i["field"]: i["source"] for i in read.get("interpreted", [])}
    for key, value in exp.get("params", {}).items():
        # A value that is right only because it is the default was not read from the words. It does not count.
        read_from_words = sources.get(key) in ("keyword", "close_match")
        check(params.get(key) == value and read_from_words,
              "%s=%r%s, expected %r read from the words" % (key, params.get(key), "" if read_from_words else " (a default)", value))
    if exp.get("peaceful"):
        check(any(n["field"] == "hostile" for n in read.get("negated", [])) and not params.get("hostile"), "enemies not ruled out")
    if exp.get("hostile"):
        check(any(i["field"] == "hostile" and i["value"] != "none" for i in read.get("interpreted", [])) or bool(params.get("hostile")),
              "enemies not read")
    told = " ".join([u["term"] for u in read.get("unsupported", [])] + read.get("unrecognised", [])).lower()
    for word in exp.get("says", []):
        check(word.lower() in told, "%r not named as unused" % word)
    if "note" in exp:
        check(any(n["code"] == exp["note"] for n in read.get("notes", [])), "no %s notice" % exp["note"])
    claimed = {i["field"] for i in read.get("interpreted", []) if i["source"] in ("keyword", "close_match")}
    for field in exp.get("not_read", []):
        check(field not in claimed, "%s claimed from the words" % field)
    return met, total, missed


def main() -> dict:
    data = json.loads(CASES.read_text(encoding="utf-8"))
    results, sets = [], {}
    for case in data["cases"]:
        read = director.interpret(case["prompt"], {})
        met, total, missed = grade(case, read)
        # The web path: New game sends the description to /presets/match, which reads it and picks a starting
        # preset from what the words asked for (defaults do not steer it). The preset must agree with the reading.
        found = presets.match(read.get("params", {}), asked=presets.asked_fields(read.get("interpreted", [])))
        wanted = {k: v for k, v in case["expect"].get("params", {}).items() if k in ("biome", "genre")}
        got = {"biome": found["preset"]["world"]["biome"], "genre": found["preset"]["genre"]}
        if read["status"] == "ok" and wanted:
            total += 1
            if all(got[k] == v for k, v in wanted.items()):
                met += 1
            else:
                missed.append("starting preset is %s %s, expected %s" % (got["biome"], got["genre"], wanted))
        if case["expect"].get("peaceful") and read["status"] == "ok":
            total += 1
            if "combat" not in found["preset"]["loops"]:
                met += 1
            else:
                missed.append("starting preset has combat although enemies were ruled out")
        results.append({"id": case["id"], "set": case["set"], "prompt": case["prompt"], "strict": met == total, "met": met,
                        "expectations": total, "missed": missed, "status": read["status"], "understanding": read["understanding"],
                        "params": {k: v for k, v in read.get("params", {}).items() if k != "seed"},
                        "unsupported": [u["term"] for u in read["unsupported"]], "unrecognised": read["unrecognised"],
                        "notes": [n["code"] for n in read["notes"]], "starting_preset": found["matched"],
                        "starting_preset_id": found["preset"].get("preset_id")})
        s = sets.setdefault(case["set"], {"cases": 0, "strict": 0, "met": 0, "expectations": 0})
        s["cases"] += 1
        s["strict"] += met == total
        s["met"] += met
        s["expectations"] += total
    for s in sets.values():
        s["strict_rate"] = round(s["strict"] / s["cases"], 3)
        s["expectation_rate"] = round(s["met"] / s["expectations"], 3)
    report = {"provider": director.PROVIDER, "cases": len(results), "sets": sets, "results": results,
              "method": "deterministic checks of interpret() output; no model called, no model grading"}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "newcomer-eval.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = ["# Newcomer descriptions: what the keyword interpreter reads", "",
             "Deterministic, offline. No model is called and none grades. A strict hit means every expectation of the case was met.",
             "The development set came from the review panel and was in view while the interpreter was changed. The fresh set was",
             "written afterwards and before it was run. Both are small and were written by the builder, not by real newcomers.", "",
             "| Set | Cases | Strict hits | Strict rate | Expectations met |", "|---|---|---|---|---|"]
    for name, s in sets.items():
        lines.append("| %s | %d | %d | %.0f%% | %d of %d (%.0f%%) |" % (name, s["cases"], s["strict"], 100 * s["strict_rate"],
                                                                      s["met"], s["expectations"], 100 * s["expectation_rate"]))
    lines += ["", "## Cases that were not strict hits", ""]
    for r in results:
        if not r["strict"]:
            lines.append("- `%s` (%s) \"%s\": %s" % (r["id"], r["set"], r["prompt"], "; ".join(r["missed"])))
    (OUT / "newcomer-eval.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    out = main()
    for name, s in out["sets"].items():
        print("%s: %d/%d strict (%.0f%%), expectations %d/%d" % (name, s["strict"], s["cases"], 100 * s["strict_rate"], s["met"], s["expectations"]))
