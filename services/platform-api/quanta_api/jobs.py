"""Durable generation jobs: one bounded worker thread, stages persisted as they complete.

Stages: blueprint_validation -> asset_resolution -> world_generation -> compile -> runtime_validation -> delivery.
Progress is the list of completed stages with real timestamps; there are no synthetic percentages.
"""
from __future__ import annotations

import queue
import threading
import time
import traceback
from typing import Callable

from quanta_engine import compiler, semantic
from quanta_engine.worldgen import generate_cached

from .bridge import BridgeError, RuntimeBridge
from .config import Settings
from .store import Store, now

STAGES = ("blueprint_validation", "asset_resolution", "world_generation", "compile", "runtime_validation", "delivery")
MAX_ATTEMPTS = 3            # first try + two bounded retries for transient failures
MAX_UNFINISHED_PER_OWNER = 3
OPEN_STATES = ("queued", "running", "cancel_requested")


class StageFailed(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None, transient: bool = False):
        super().__init__(message)
        self.code, self.message, self.details, self.transient = code, message, details or {}, transient


class Cancelled(Exception):
    pass


class Interrupted(Exception):
    """The API is shutting down. The job goes back to 'queued' and resumes on the next start."""


def release_summary(spec: dict, world_sha256: str, diagnostics: list[dict], game_check: dict | None) -> dict:
    return {
        "title": spec["title"], "genre": spec["genre"], "description": spec["description"],
        "biome": spec["world"]["biome"], "size_m": spec["world"]["size_m"], "lighting": spec["world"]["lighting"],
        "modules": [m["id"] for m in spec["modules"]],
        "objectives": [{"id": o["id"], "type": o["type"], "label": o["label"]} for o in spec["objectives"]],
        "counts": {"entities": len(spec["entities"]), "items": len(spec["items"]), "recipes": len(spec["recipes"]), "rules": len(spec["rules"])},
        "world_sha256": world_sha256,
        "diagnostics": {"errors": sum(1 for d in diagnostics if d["severity"] == "error"),
                        "warnings": sum(1 for d in diagnostics if d["severity"] == "warning")},
        "game_check": game_check,
    }


class JobRunner:
    def __init__(self, settings: Settings, store: Store, bridge: RuntimeBridge, log: Callable[..., None] | None = None):
        self.settings, self.store, self.bridge = settings, store, bridge
        self.log = log or (lambda **_fields: None)
        self._queue: queue.Queue[tuple[str, str] | None] = queue.Queue()
        self._thread = threading.Thread(target=self._loop, name="quanta-jobs", daemon=True)
        self._stopping = False

    def start(self) -> None:
        for job in self.store.unfinished_jobs():     # resume idempotently after a restart
            self._queue.put((job["id"], job["owner"]))
        self._thread.start()

    def stop(self) -> None:
        """Stop between stages and wait for the worker, so nothing touches the database after it closes."""
        self._stopping = True
        self._queue.put(None)
        if self._thread.is_alive():
            self._thread.join(timeout=300)

    def enqueue(self, job_id: str, owner: str) -> None:
        self._queue.put((job_id, owner))

    def _loop(self) -> None:
        while True:
            item = self._queue.get()
            if item is None or self._stopping:
                return
            job_id, owner = item
            try:
                self._run(job_id, owner)
            except Interrupted:
                # Shutting down: the build is picked up again at the next start, unless it was cancelled meanwhile.
                if not self.store.update_job(job_id, when=("running",), state="queued", stage=None):
                    self.store.update_job(job_id, when=("cancel_requested",), state="cancelled", stage=None)
                return
            except Exception:  # never let one job kill the worker
                trace = traceback.format_exc()
                # The trace stays in the local log. The browser gets a short reason without paths (API-15).
                self.log(event="job.crashed", job_id=job_id, trace=trace[-4000:])
                self.store.update_job(job_id, when=OPEN_STATES, state="failed",
                                      error={"code": "job.internal", "message": "Kiln hit an unexpected problem while building. "
                                             "The details are in the local log (Diagnostics).", "details": {}})

    # ---- one job -----------------------------------------------------------------------------------------
    def _run(self, job_id: str, owner: str) -> None:
        job = self.store.get_job(owner, job_id)
        if job["state"] == "cancel_requested":
            self.store.update_job(job_id, when=("cancel_requested",), state="cancelled")
            return
        if job["state"] not in ("queued", "running"):
            return
        attempt = job["attempt"]
        while True:
            attempt += 1
            stages: list[dict] = []
            # Compare-and-set: a cancel that arrived since the job was read is honoured, never overwritten.
            if not self.store.update_job(job_id, when=("queued", "running"), state="running", attempt=attempt, stages=stages,
                                         error=None, stage=None):
                self.store.update_job(job_id, when=("cancel_requested",), state="cancelled")
                return
            self.log(event="job.started", job_id=job_id, project_id=job["project_id"], revision=job["base_revision"], attempt=attempt)
            try:
                release = self._execute(job_id, owner, job, stages)
                # Delivery refuses a cancel, so a finished build is the truth even if one was asked for just before.
                self.store.update_job(job_id, when=("running", "cancel_requested"), state="succeeded", stage=None, stages=stages,
                                      release_id=release["id"])
                self._record_outcome(owner, job, release)
                self.log(event="job.succeeded", job_id=job_id, release_id=release["id"])
                return
            except Cancelled:
                # Completed stages stay recorded as succeeded; the interrupted stage is never marked complete.
                self.store.update_job(job_id, when=OPEN_STATES, state="cancelled", stages=stages)
                self.log(event="job.cancelled", job_id=job_id, stage=stages[-1]["name"] if stages else None)
                return
            except StageFailed as exc:
                self.log(event="job.failed", job_id=job_id, code=exc.code, message=exc.message, attempt=attempt,
                         retrying=exc.transient and attempt < MAX_ATTEMPTS)
                if exc.transient and attempt < MAX_ATTEMPTS:
                    continue
                self.store.update_job(job_id, when=OPEN_STATES, state="failed", stages=stages,
                                      error={"code": exc.code, "message": exc.message, "details": exc.details})
                if exc.code == "game_check.failed":
                    self.store.record_event(owner, "check.failed", job["project_id"], data={"revision": job["base_revision"]})
                return

    def _record_outcome(self, owner: str, job: dict, release: dict) -> None:
        """The local event log entries builder progress is counted from. Only things that really happened."""
        summary = release["summary"]
        check = summary.get("game_check")
        self.store.record_event(owner, "world.fired", job["project_id"], release["id"],
                                {"revision": release["revision"], "biome": summary["biome"], "genre": summary["genre"],
                                 "checked": bool(release["runtime_validated"])})
        if check and check.get("ok"):
            self.store.record_event(owner, "check.passed", job["project_id"], release["id"],
                                    {"revision": release["revision"], "objectives": len(check.get("objectives", []))})

    def _stage(self, job_id: str, stages: list[dict], name: str, fn):
        if self._stopping:
            raise Interrupted()
        # The stage is recorded first and the cancel is looked for second. A cancel that arrived before this point is
        # seen here; one that arrives after it sees the stage, and the last stage (delivery) refuses it. So a cancel
        # is never accepted and then ignored.
        self.store.update_job(job_id, stage=name)
        if self.store.job_state(job_id) == "cancel_requested":
            raise Cancelled()
        entry = {"name": name, "state": "running", "started_at": now(), "ended_at": None, "detail": ""}
        stages.append(entry)
        self.store.update_job(job_id, stage=name, stages=stages)
        if self.settings.job_stage_delay_s:
            time.sleep(self.settings.job_stage_delay_s)
        started = time.perf_counter()
        try:
            detail = fn(entry)
        except StageFailed as exc:
            entry.update(state="failed", ended_at=now(), detail=exc.message, duration_ms=int((time.perf_counter() - started) * 1000))
            self.store.update_job(job_id, stages=stages)
            raise
        except (Cancelled, Interrupted):
            stages.remove(entry)                 # a stage that was stopped part-way is never shown as done
            raise
        if entry["state"] == "running":
            entry["state"] = "succeeded"
        entry.update(ended_at=now(), detail=detail or entry["detail"], duration_ms=int((time.perf_counter() - started) * 1000))
        self.store.update_job(job_id, stages=stages)
        self.log(event="job.stage", job_id=job_id, stage=name, state=entry["state"], ms=entry["duration_ms"])

    def _execute(self, job_id: str, owner: str, job: dict, stages: list[dict]) -> dict:
        revision = self.store.get_revision(owner, job["project_id"], job["base_revision"])
        spec = revision["spec"]
        ctx: dict = {}

        def blueprint_validation(_entry):
            diags = semantic.validate_spec(spec)
            if semantic.has_errors(diags):
                raise StageFailed("validation.failed", "The blueprint has blocking problems", {"diagnostics": diags})
            ctx["diags"] = diags
            return "%d warnings" % len(diags)

        def asset_resolution(_entry):
            try:
                records, _ = compiler.resolve_assets(spec)
            except compiler.CompileError as exc:
                raise StageFailed("assets.unresolved", "An asset reference could not be resolved", {"diagnostics": exc.diagnostics})
            return "%d catalogue assets with provenance" % len(records)

        def world_generation(_entry):
            world = generate_cached(spec["world"])
            diags = semantic.validate_world(spec, world)
            ctx["world"], ctx["diags"] = world, ctx["diags"] + diags
            if semantic.has_errors(diags):
                raise StageFailed("validation.world", "The generated world blocks this game", {"diagnostics": diags})
            return "%dm %s world, %d props, %d structures, hash %s" % (world.size, spec["world"]["biome"], len(world.props),
                                                                      len(world.structures), world.world_sha256[:12])

        def compile_stage(_entry):
            try:
                files = compiler.build_files(spec, ctx["world"], ctx["diags"])
                manifest = compiler.build_manifest(spec, compiler.release_id_for(spec, ctx["world"]), files)
                path, manifest_hash = compiler.write_package(self.settings.data_dir / "releases", manifest, files)
            except compiler.CompileError as exc:
                raise StageFailed("compile.failed", "The package could not be compiled", {"diagnostics": exc.diagnostics})
            except (compiler.PackageError, OSError) as exc:
                raise StageFailed("compile.io", "The package could not be written: %s" % exc, transient=isinstance(exc, OSError))
            ctx.update(manifest=manifest, manifest_hash=manifest_hash, path=path)
            return "%d files, %d bytes, manifest %s" % (len(manifest["files"]), sum(f["bytes"] for f in manifest["files"]), manifest_hash[:12])

        def runtime_validation(entry):
            if not self.bridge.available():
                entry["state"] = "skipped"
                return "Godot runtime not installed; package was verified by the compiler only"
            if not self.settings.game_check_enabled:
                entry["state"] = "skipped"
                return "Kiln Check disabled by configuration"
            def stop() -> bool:        # looked at four times a second while the runtime works, so a cancel does not wait for it
                return self._stopping or self.store.job_state(job_id) == "cancel_requested"

            def stopped(run: dict) -> None:
                if run.get("cancelled"):
                    raise Interrupted() if self._stopping else Cancelled()
            try:
                loaded = self.bridge.run_headless("validate", ctx["path"], 60, cancel=stop)
            except BridgeError as exc:
                raise StageFailed(exc.code, exc.message)
            stopped(loaded)
            if loaded["timed_out"]:
                raise StageFailed("runtime.timeout", "The runtime did not finish loading the package in time",
                                  {"output": loaded["output"][-10:]}, transient=True)
            if loaded["returncode"] != 0 or not (loaded["result"] or {}).get("ok"):
                raise StageFailed("runtime.rejected", "The runtime rejected the package",
                                  {"result": loaded["result"], "output": loaded["output"][-10:]})
            check = self.bridge.run_headless("test", ctx["path"], 240, cancel=stop)
            stopped(check)
            if check["timed_out"]:
                raise StageFailed("game_check.timeout", "Kiln Check did not finish in time", {"output": check["output"][-10:]},
                                  transient=True)
            result = check["result"] or {}
            ctx["game_check"] = {"ok": bool(result.get("ok")), "objectives": result.get("objectives", []),
                                 "sim_seconds": result.get("sim_seconds"), "errors": result.get("errors", [])}
            stats = result.get("stats")
            if isinstance(stats, dict):          # what the scripted player measured: lowest health, distance, actions
                ctx["game_check"]["stats"] = {k: stats[k] for k in ("min_health", "distance_m", "attacks", "interactions")
                                              if isinstance(stats.get(k), (int, float)) and not isinstance(stats.get(k), bool)}
            if not result.get("ok"):
                raise StageFailed("game_check.failed", "Kiln Check: the scripted player could not complete every objective",
                                  {"game_check": ctx["game_check"], "output": check["output"][-10:]})
            return "Runtime loaded the package; scripted player completed %d objectives in %.0fs of game time" % (
                len(result.get("objectives", [])), float(result.get("sim_seconds") or 0))

        def delivery(_entry):
            manifest = ctx["manifest"]
            summary = release_summary(spec, ctx["world"].world_sha256, ctx["diags"], ctx.get("game_check"))
            release = self.store.upsert_release(owner, manifest["release_id"], spec["id"], spec["revision"], ctx["manifest_hash"],
                                                manifest["runtime_version"], summary, runtime_validated="game_check" in ctx)
            ctx["release"] = release
            captured = ""
            if self.settings.capture_enabled and self.bridge.available() and not release["capture"]:
                out = self.settings.data_dir / "captures" / (ctx["manifest_hash"] + ".png")
                try:
                    if self.bridge.capture(ctx["path"], out)["ok"]:
                        ctx["release"] = self.store.set_release_flags(owner, release["id"], capture=True)
                        captured = "; runtime screenshot captured"
                    else:
                        captured = "; no screenshot (capture unavailable)"
                except BridgeError:
                    captured = "; no screenshot (runtime unavailable)"
            return "Release %s ready%s" % (release["id"], captured)

        for name, fn in zip(STAGES, (blueprint_validation, asset_resolution, world_generation, compile_stage, runtime_validation, delivery)):
            self._stage(job_id, stages, name, fn)
        return ctx["release"]
