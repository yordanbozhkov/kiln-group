"""Verifies the capability registry against the real runtime (starter pack spec 01, section 3.1).

"A status may only become ready when Kiln Check passes on a real run." For every option the registry marks ready or
preview on Godot, this creates real projects through the API from presets that use it, runs the full generation
pipeline (validation, world generation, compile, the Godot runtime loading the package, and the scripted player
completing every objective), and records the outcome. Nothing is mocked. It uses a scratch data directory and a
random token, binds no port and leaves the builder's own data alone.

    .venv\\Scripts\\python.exe scripts\\verify_capabilities.py            every case (about 35 runs)
    .venv\\Scripts\\python.exe scripts\\verify_capabilities.py --launch   the launch presets only

Writes artifacts/evidence/capability-verification.json and .md. Exit code 1 if a ready option has no passing run or
any run failed.
"""
import itertools
import json
import secrets
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "engine", ROOT / "services" / "platform-api"):
    sys.path.insert(0, str(p))

from fastapi.testclient import TestClient  # noqa: E402

from quanta_api.app import create_app  # noqa: E402
from quanta_api.config import Settings  # noqa: E402
from quanta_engine import RUNTIME_VERSION, presets  # noqa: E402

EVIDENCE = ROOT / "artifacts" / "evidence"
GENRES, BIOMES = ("survival", "exploration", "scavenging"), ("forest", "island", "industrial")
SIZES, LIGHTS = ("small", "medium"), ("day", "overcast", "dusk")
HOME_BIOME = {"survival": "forest", "exploration": "island", "scavenging": "industrial"}
LOOP_SETS = (["quests"], [], ["gathering", "quests"], ["crafting", "quests"], ["combat", "quests"], ["gathering", "crafting"], ["combat"])


def cases(launch_only: bool) -> list[dict]:
    out = [{"name": "launch preset: " + p["preset_id"], "preset": p} for p in presets.gallery() if "launch" in p.get("tags", [])]
    if launch_only:
        return out
    spin = itertools.count()

    def make(genre: str, biome: str, loops: list[str], platforms=("windows",)) -> dict:
        n = next(spin)
        preset = presets.blank_preset()
        preset.update(genre=genre, loops=list(loops) or ["quests"], platforms=list(platforms))
        preset["world"] = {"biome": biome, "size": SIZES[n % 2], "structure": "open"}
        preset["mood"] = {"time_of_day": LIGHTS[n % 3], "weather": "clear"}
        if not loops:                                   # the schema needs one loop; "no quests" is its own case below
            preset["loops"] = ["gathering"] if genre == "survival" else ["combat"]
        return {"name": "%s / %s / %s / %s / %s" % (genre, biome, "+".join(preset["loops"]), preset["world"]["size"], preset["mood"]["time_of_day"]),
                "preset": preset}
    for genre, biome in itertools.product(GENRES, BIOMES):            # every genre on every biome, with every loop
        out.append(make(genre, biome, ["gathering", "crafting", "combat", "quests"]))
    for genre in GENRES:                                               # loop subsets, including a game with one goal
        for loops in LOOP_SETS:
            out.append(make(genre, HOME_BIOME[genre], loops))
    out.append(make("survival", "forest", ["gathering", "crafting", "quests"], ("windows", "linux")))   # the preview platform
    return out


def run_case(client: TestClient, headers: dict, case: dict, n: int) -> dict:
    started = time.time()
    record = {"name": case["name"], "preset_id": case["preset"]["preset_id"],
              "choices": ["%s.%s" % c for c in presets.preset_choices(case["preset"])], "passed": False}
    created = client.post("/projects", json={"preset": case["preset"]}, headers=dict(headers, **{"Idempotency-Key": "verify-%04d-%s" % (n, secrets.token_hex(4))}))
    if created.status_code != 201:
        record["error"] = "create %d: %s" % (created.status_code, created.json().get("message"))
        return record
    project = created.json()
    record.update(project_id=project["id"], seed=project["spec"]["world"]["seed"], seed_attempts=project["origin"]["seed_attempts"],
                  modules=[m["id"] for m in project["spec"]["modules"]], objectives=[o["id"] for o in project["spec"]["objectives"]])
    job = client.post("/projects/%s/jobs" % project["id"], json={"expected_revision": 1},
                      headers=dict(headers, **{"Idempotency-Key": "verify-job-%04d-%s" % (n, secrets.token_hex(4))})).json()
    deadline = time.time() + 600
    while time.time() < deadline:
        job = client.get("/jobs/%s" % job["id"], headers=headers).json()
        if job["state"] in ("succeeded", "failed", "cancelled"):
            break
        time.sleep(0.3)
    stages = {s["name"]: s for s in job.get("stages", [])}
    check = stages.get("runtime_validation", {})
    record.update(job_state=job["state"], runtime_validation=check.get("state"), detail=check.get("detail"),
                  seconds=round(time.time() - started, 1))
    if job["state"] == "succeeded" and job.get("release_id"):
        release = client.get("/releases/%s" % job["release_id"], headers=headers).json()
        game_check = release["summary"].get("game_check") or {}
        record.update(release_id=release["id"], runtime_validated=release["runtime_validated"], game_check_ok=game_check.get("ok"),
                      objectives_completed=sum(1 for o in game_check.get("objectives", []) if o.get("completed")),
                      sim_seconds=game_check.get("sim_seconds"))
        record["passed"] = bool(release["runtime_validated"] and game_check.get("ok") and check.get("state") == "succeeded"
                                and record["objectives_completed"] == len(record["objectives"]))
    else:
        record["error"] = json.dumps(job.get("error"))[:600]
    return record


def main() -> int:
    launch_only = "--launch" in sys.argv
    toolchain = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
    godot = ROOT / ".tools" / "godot"
    data_dir = ROOT / ".quanta" / "tmp" / ("verify-%d" % int(time.time()))
    token = secrets.token_urlsafe(32)
    settings = Settings(data_dir=data_dir, tokens={token: "verify"}, godot_exe=godot / toolchain["godot"]["exe"],
                        godot_console_exe=godot / toolchain["godot"]["console_exe"], capture_enabled=False,
                        extra_hosts=("testserver",))
    if not settings.runtime_available():
        print("The Godot runtime is not installed (.tools/godot); nothing can be verified.")
        return 2
    todo = cases(launch_only)
    results = []
    with TestClient(create_app(settings)) as client:
        headers = {"Authorization": "Bearer " + token}
        for n, case in enumerate(todo):
            record = run_case(client, headers, case, n)
            results.append(record)
            print("[%2d/%d] %-4s %-62s %s" % (n + 1, len(todo), "PASS" if record["passed"] else "FAIL", case["name"],
                                              record.get("detail") or record.get("error") or ""), flush=True)
    shutil.rmtree(data_dir, ignore_errors=True)

    options = []
    for cap in presets.registry()["capabilities"]:
        status = cap["support"].get("godot", {}).get("status")
        if status not in ("ready", "preview"):
            continue
        key = "%s.%s" % (cap["dimension"], cap["value"])
        runs = [r for r in results if key in r["choices"]]
        options.append({"option": key, "label": cap["label"], "status": status, "runs": len(runs),
                        "passed": sum(1 for r in runs if r["passed"]), "failed": [r["name"] for r in runs if not r["passed"]]})
    failed_runs = [r for r in results if not r["passed"]]
    unverified = [o for o in options if o["passed"] == 0 or o["failed"]]
    ok = not failed_runs and (launch_only or not unverified)
    report = {"recorded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "registry_version": presets.registry_version(),
              "runtime_version": RUNTIME_VERSION, "scope": "launch presets" if launch_only else "every ready and preview option",
              "runs": len(results), "passed": len(results) - len(failed_runs), "ok": ok, "options": options, "results": results}
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    stem = "capability-verification" + ("-launch" if launch_only else "")
    (EVIDENCE / (stem + ".json")).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    lines = ["# Capability registry verification", "",
             "Registry %s, runtime %s, recorded %s. Scope: %s." % (report["registry_version"], RUNTIME_VERSION, report["recorded_at"], report["scope"]),
             "Each run is a real project made from a preset through the API, generated, loaded by the Godot runtime and played to the end by the scripted player (Kiln Check).",
             "", "**%d of %d runs passed.**" % (report["passed"], report["runs"]), "",
             "| Option | Status | Runs | Passed |", "|---|---|---|---|"]
    lines += ["| %s (%s) | %s | %d | %d |" % (o["label"], o["option"], o["status"], o["runs"], o["passed"]) for o in options]
    lines += ["", "| Run | Result | Objectives | Game time | Detail |", "|---|---|---|---|---|"]
    lines += ["| %s | %s | %s of %s | %s | %s |" % (r["name"], "pass" if r["passed"] else "FAIL", r.get("objectives_completed", "-"),
                                                len(r.get("objectives", [])), ("%.0f s" % r["sim_seconds"]) if r.get("sim_seconds") else "-",
                                                (r.get("error") or "seed %s, try %s" % (r.get("seed"), r.get("seed_attempts"))).replace("|", "/"))
              for r in results]
    (EVIDENCE / (stem + ".md")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n%d of %d runs passed -> artifacts/evidence/%s.md" % (report["passed"], report["runs"], stem))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
