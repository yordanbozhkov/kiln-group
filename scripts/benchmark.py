"""Measure generation time, launch time, frame rate and memory on THIS machine and write
artifacts/evidence/benchmarks.json.

Workloads: the three showcase specs as shipped, plus a 512 m forest at full vegetation density (the largest world
the contract allows) built from the Afterlight spec. Each goes through the real job pipeline (validation, world
generation, compile, scripted Game Check) in a throwaway data directory, then the real runtime renders it in a
1280x720 window with vsync off while the camera pans for --seconds.

These are measurements of one machine, not a pass or fail against recommended-hardware targets.

Usage: python scripts/benchmark.py [--seconds 20] [--soak-minutes 0]
"""
from __future__ import annotations

import argparse
import copy
import ctypes
import json
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "services" / "platform-api")]

from quanta_api.bridge import RuntimeBridge  # noqa: E402
from quanta_api.config import DEV_OWNER, Settings  # noqa: E402
from quanta_api.jobs import JobRunner  # noqa: E402
from quanta_api.store import Store  # noqa: E402
from quanta_engine import catalogue  # noqa: E402

EVIDENCE = ROOT / "artifacts" / "evidence"


class _MemCounters(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


def peak_memory_mb(proc: subprocess.Popen) -> dict:
    """Peak working set and peak commit of the runtime process, read from Windows after it exits."""
    counters = _MemCounters()
    counters.cb = ctypes.sizeof(counters)
    psapi = ctypes.WinDLL("psapi")
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MemCounters), wintypes.DWORD]
    if not psapi.GetProcessMemoryInfo(int(proc._handle), ctypes.byref(counters), counters.cb):
        return {}
    return {"peak_working_set_mb": round(counters.PeakWorkingSetSize / 1048576, 1),
            "peak_commit_mb": round(counters.PeakPagefileUsage / 1048576, 1)}


def other_gpu_load() -> dict:
    """GPU 3D-engine use by every other process right now (Windows performance counters, 3 one-second samples).

    Frame-rate numbers mean little if another program is rendering at the same time, so this is recorded with
    every workload and the report is flagged when it is not negligible.
    """
    script = ("$s = (Get-Counter '\\GPU Engine(*engtype_3D)\\Utilization Percentage' -SampleInterval 1 -MaxSamples 3 -ErrorAction Stop).CounterSamples;"
              "$s | Group-Object InstanceName | ForEach-Object { '{0}|{1:N1}' -f $_.Name, (($_.Group | Measure-Object CookedValue -Average).Average) }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], shell=False, capture_output=True,
                             text=True, timeout=60, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {"measured": False}
    total, busiest = 0.0, 0.0
    for line in out.splitlines():
        name, _, value = line.partition("|")
        try:
            pct = float(value.replace(",", "."))
        except ValueError:
            continue
        total += pct
        busiest = max(busiest, pct)
    return {"measured": True, "total_pct": round(total, 1), "busiest_process_pct": round(busiest, 1)}


def run_job(runner: JobRunner, store: Store, spec: dict) -> dict:
    project = store.create_project(DEV_OWNER, spec["id"], spec["title"], spec, {"kind": "benchmark"})
    job, _ = store.create_job(DEV_OWNER, spec["id"], project["current_revision"], "bench-" + secrets.token_hex(6))
    started = time.perf_counter()
    runner._run(job["id"], DEV_OWNER)                      # the same pipeline code the API worker runs
    seconds = time.perf_counter() - started
    job = store.get_job(DEV_OWNER, job["id"])
    out = {"state": job["state"], "generation_seconds": round(seconds, 2),
           "stages": [{"name": s["name"], "state": s["state"], "ms": s.get("duration_ms"), "detail": s.get("detail")} for s in job["stages"]]}
    if job["state"] == "succeeded":
        release = store.get_release(DEV_OWNER, job["release_id"])
        out.update(release_id=release["id"], manifest_hash=release["manifest_hash"])
    else:
        out["error"] = job["error"]
    return out


def run_runtime(settings: Settings, package: Path, seconds: float, quality: str, tmp: Path, sample_s: float = 0.0) -> dict:
    """Start the windowed runtime, time process start -> 'ready', then render for `seconds`."""
    result_path = tmp / ("bench-%s.json" % secrets.token_hex(4))
    # The windowed executable itself (not the console wrapper), so the memory counters are the runtime's own.
    argv = [str(settings.godot_exe), "--resolution", "1280x720", "--position", "40,40", "--disable-vsync",
            "--path", str(settings.runtime_project), "--", "--mode=capture", "--package=" + package.as_posix(),
            "--result=" + result_path.as_posix(), "--quality=" + quality, "--bench-seconds=%g" % seconds]
    if sample_s > 0:
        argv.append("--bench-sample-seconds=%g" % sample_s)
    started = time.perf_counter()
    proc = subprocess.Popen(argv, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", cwd=str(tmp))
    ready_s = None
    tail: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        tail = (tail + [line.rstrip()])[-15:]
        if ready_s is None and line.startswith("{") and '"state":"ready"' in line.replace(" ", ""):
            ready_s = round(time.perf_counter() - started, 2)
    code = proc.wait(timeout=seconds + 300)
    out: dict = {"exit_code": code, "quality": quality, "process_start_to_ready_seconds": ready_s, **peak_memory_mb(proc)}
    if result_path.is_file():
        report = json.loads(result_path.read_text(encoding="utf-8"))
        out["benchmark"] = report.get("benchmark")
        result_path.unlink()
    if code != 0:
        out["output_tail"] = tail
    return out


def environment() -> dict:
    path = EVIDENCE / "environment.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8-sig"))
    return {"os": platform.platform(), "cpu": platform.processor(), "note": "run scripts/test.ps1 for the full environment record"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seconds", type=float, default=20.0)
    parser.add_argument("--soak-minutes", type=float, default=0.0, help="also run one long render soak on the 512 m workload")
    args = parser.parse_args()

    toolchain = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
    godot = ROOT / ".tools" / "godot"
    tmp = Path(tempfile.mkdtemp(prefix="bench-", dir=str(ROOT / ".quanta" / "tmp")))
    settings = Settings(data_dir=tmp / "data", tokens={secrets.token_hex(32): DEV_OWNER}, godot_exe=godot / toolchain["godot"]["exe"],
                        godot_console_exe=godot / toolchain["godot"]["console_exe"], capture_enabled=False)
    store = Store(settings.db_path)
    bridge = RuntimeBridge(settings, store)
    runner = JobRunner(settings, store, bridge)
    store.sync_assets([a["record"] for a in catalogue.assets().values()])

    specs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "content" / "showcases").glob("*.json"))]
    big = copy.deepcopy(next(s for s in specs if s["world"]["biome"] == "forest"))
    big["id"] = "bench_forest_512"
    big["title"] = "Benchmark forest 512 m"
    big["world"]["size_m"] = 512
    big["world"]["vegetation_density"] = 1.0
    workloads = [(s, ["balanced"]) for s in specs] + [(big, ["low", "balanced", "high"])]

    report: dict = {"recorded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "environment": environment(),
                    "method": {"window": "1280x720 windowed", "vsync": "off", "render_seconds": args.seconds,
                               "camera": "stationary at the start position, slow continuous pan",
                               "generation": "full job: validation, asset resolution, world generation, compile, scripted Game Check",
                               "launch": "runtime process start until it reports ready (window open, package verified, world built); "
                                         "first = first start of that package, cached = second start"},
                    "workloads": []}
    failed = False
    try:
        for spec, qualities in workloads:
            print("== %s (%d m %s)" % (spec["id"], spec["world"]["size_m"], spec["world"]["biome"]), flush=True)
            entry: dict = {"id": spec["id"], "world_size_m": spec["world"]["size_m"], "biome": spec["world"]["biome"],
                           "vegetation_density": spec["world"]["vegetation_density"], "other_gpu_load_before": other_gpu_load(),
                           "job": run_job(runner, store, spec), "runs": []}
            report["workloads"].append(entry)
            print("   generation %.1fs -> %s" % (entry["job"]["generation_seconds"], entry["job"]["state"]), flush=True)
            if entry["job"]["state"] != "succeeded":
                failed = True
                continue
            package = settings.data_dir / "releases" / entry["job"]["manifest_hash"]
            first = run_runtime(settings, package, 1.0, "balanced", tmp)
            entry["launch_first_seconds"] = first["process_start_to_ready_seconds"]
            for quality in qualities:
                run = run_runtime(settings, package, args.seconds, quality, tmp)
                entry["runs"].append(run)
                bench = run.get("benchmark") or {}
                failed = failed or run["exit_code"] != 0
                print("   %-8s ready %ss  avg %s fps  1%% low %s fps  peak RAM %s MB  video %s MB" % (
                    quality, run["process_start_to_ready_seconds"], bench.get("avg_fps"), bench.get("one_percent_low_fps"),
                    run.get("peak_working_set_mb"), bench.get("video_memory_mb")), flush=True)
            entry["launch_cached_seconds"] = entry["runs"][0]["process_start_to_ready_seconds"]
        if args.soak_minutes > 0 and not failed:
            package = settings.data_dir / "releases" / report["workloads"][-1]["job"]["manifest_hash"]
            print("== soak %.0f minutes on %s" % (args.soak_minutes, big["id"]), flush=True)
            soak = run_runtime(settings, package, args.soak_minutes * 60.0, "balanced", tmp, sample_s=60.0)
            soak["minutes_requested"] = args.soak_minutes
            soak["scope"] = "continuous rendering with a panning camera; gameplay input is not exercised"
            (EVIDENCE / "soak.json").write_text(json.dumps({"recorded_at": report["recorded_at"], "environment": report["environment"],
                                                            "workload": big["id"], **soak}, indent=2), encoding="utf-8")
            failed = failed or soak["exit_code"] != 0
            print("   soak exit %s" % soak["exit_code"], flush=True)
    finally:
        bridge.shutdown()
        store.close()
        shutil.rmtree(tmp, ignore_errors=True)
    loads = [w["other_gpu_load_before"].get("total_pct", 0.0) for w in report["workloads"]]
    report["gpu_contention"] = {
        "other_processes_gpu_pct_max": max(loads) if loads else None,
        "contended": bool(loads) and max(loads) > 10.0,
        "note": "When contended is true another program was using the GPU during the run; frame rates are then a lower "
                "bound for this machine and must not be compared with uncontended runs."}
    if report["gpu_contention"]["contended"]:
        print("WARNING: another program was using the GPU (%.0f%%). Frame rates are a lower bound." % max(loads))
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "benchmarks.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("wrote artifacts/evidence/benchmarks.json")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
