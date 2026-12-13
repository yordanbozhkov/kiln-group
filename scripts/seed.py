"""Seed the local data directory with the three showcase projects and their releases.

Each showcase is an ordinary project built from a data file in content/showcases/. Its release is produced
by the same job pipeline as any creator project (validation, world generation, compile, runtime Game Check)
and then listed locally. Nothing here is specific to a showcase beyond reading its spec file.

Usage: python scripts/seed.py [--data-dir .quanta] [--no-capture]
Idempotent: existing projects and releases are left alone.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "services" / "platform-api")]

from quanta_api.bridge import RuntimeBridge  # noqa: E402
from quanta_api.config import DEV_OWNER, Settings  # noqa: E402
from quanta_api.jobs import JobRunner  # noqa: E402
from quanta_api.store import NotFound, Store  # noqa: E402
from quanta_engine import catalogue  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    from quanta_api.config import default_data_dir
    parser.add_argument("--data-dir", default=str(default_data_dir(os.environ)))
    parser.add_argument("--no-capture", action="store_true", help="skip runtime screenshots for game cards")
    args = parser.parse_args()

    toolchain = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
    godot = ROOT / ".tools" / "godot"
    exe, console = godot / toolchain["godot"]["exe"], godot / toolchain["godot"]["console_exe"]
    settings = Settings(data_dir=Path(args.data_dir), tokens={secrets.token_hex(32): DEV_OWNER},
                        godot_exe=exe if exe.is_file() else None, godot_console_exe=console if console.is_file() else None,
                        capture_enabled=not args.no_capture)
    store = Store(settings.db_path)
    bridge = RuntimeBridge(settings, store)
    runner = JobRunner(settings, store, bridge)
    store.sync_assets([a["record"] for a in catalogue.assets().values()])
    failures = 0
    try:
        for path in sorted((ROOT / "content" / "showcases").glob("*.json")):
            spec = json.loads(path.read_text(encoding="utf-8"))
            pid = spec["id"]
            try:
                project = store.get_project(DEV_OWNER, pid)
            except NotFound:
                project = store.create_project(DEV_OWNER, pid, spec["title"], spec,
                                               {"kind": "showcase", "source": "content/showcases/" + path.name})
                print("created project %s" % pid)
            revision = project["current_revision"]
            builds = [r for r in store.list_releases(DEV_OWNER, listed_only=False, project_id=pid) if r["revision"] == revision]
            if builds and builds[0]["listed"] and (settings.data_dir / "releases" / builds[0]["manifest_hash"]).is_dir():
                print("release %s for %s already listed" % (builds[0]["id"], pid))
                continue
            job, _created = store.create_job(DEV_OWNER, pid, revision, "seed-%s-r%d-%s" % (pid, revision, secrets.token_hex(4)))
            runner._run(job["id"], DEV_OWNER)            # synchronous: same pipeline code as the API worker
            job = store.get_job(DEV_OWNER, job["id"])
            for stage in job["stages"]:
                print("  %-22s %-9s %s" % (stage["name"], stage["state"], stage["detail"]))
            if job["state"] != "succeeded":
                failures += 1
                print("FAILED %s: %s" % (pid, json.dumps(job["error"])[:600]))
                continue
            store.set_release_flags(DEV_OWNER, job["release_id"], listed=True)
            print("listed release %s for %s" % (job["release_id"], pid))
    finally:
        bridge.shutdown()
        store.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
