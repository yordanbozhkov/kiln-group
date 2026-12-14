import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "engine", ROOT / "services" / "platform-api"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

TOKEN = "t" * 40
OTHER_TOKEN = "o" * 40
ORIGIN = "http://127.0.0.1:3000"


def godot_paths():
    toolchain = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
    base = Path(os.environ.get("QUANTA_GODOT_DIR", ROOT / ".tools" / "godot"))
    return base / toolchain["godot"]["exe"], base / toolchain["godot"]["console_exe"]


def has_godot() -> bool:
    exe, console = godot_paths()
    return exe.is_file() and console.is_file()


requires_godot = pytest.mark.skipif(not has_godot(), reason="Godot runtime not installed (.tools/godot)")


def pytest_configure(config):
    config.addinivalue_line("markers", "godot: starts the real Godot runtime. Skipped without .tools/godot; deselect "
                                       "with -m \"not godot\" (CI does) instead of matching test names.")


def pytest_collection_modifyitems(config, items):
    """Every test that starts Godot carries the godot marker: those with the requires_godot skip, and those that use a
    runtime-enabled API (which also get the skip, so they never fail on a machine without Godot)."""
    for item in items:
        uses_runtime = "api_runtime" in getattr(item, "fixturenames", ())
        skips = any(m.name == "skipif" and ("Godot" in str(m.kwargs.get("reason", "")) or "exported Windows player" in str(m.kwargs.get("reason", "")))
                    for m in item.iter_markers())
        if uses_runtime or skips:
            item.add_marker(pytest.mark.godot)
        if uses_runtime and not skips:
            item.add_marker(requires_godot)


@pytest.fixture(autouse=True)
def _no_hosted_ai(monkeypatch):
    """Tests never call a hosted model, even if the developer's shell turned the hosted interpreter on."""
    monkeypatch.delenv("QUANTA_HOSTED_AI", raising=False)


@pytest.fixture(scope="session")
def fixtures() -> dict:
    return {name: json.loads((ROOT / "fixtures" / f"{name}.json").read_text(encoding="utf-8"))
            for name in ("afterlight", "last_coast", "sector_17")}


def make_settings(tmp_path, with_runtime=False, **overrides):
    from quanta_api.config import Settings
    exe, console = godot_paths()
    kwargs = dict(data_dir=tmp_path / "data", tokens={TOKEN: "local-dev", OTHER_TOKEN: "other-dev"},
                  godot_exe=exe if with_runtime else None, godot_console_exe=console if with_runtime else None,
                  capture_enabled=False, extra_hosts=("testserver",))
    kwargs.update(overrides)
    return Settings(**kwargs)


class Api:
    """Thin authenticated client wrapper used by the API tests."""

    def __init__(self, client, token=TOKEN):
        self.client, self.token, self._n = client, token, 0

    def headers(self, idem=False, **extra):
        h = {"Authorization": "Bearer " + self.token}
        if idem:
            self._n += 1
            h["Idempotency-Key"] = "test-key-%06d-%s" % (self._n, self.token[:4])
        h.update(extra)
        return h

    def get(self, path, **kw):
        return self.client.get(path, headers=self.headers(), **kw)

    def post(self, path, body=None, idem=True, headers=None):
        return self.client.post(path, json=body if body is not None else {}, headers=headers or self.headers(idem))

    def put(self, path, body=None):
        return self.client.put(path, json=body if body is not None else {}, headers=self.headers())

    def patch(self, path, body):
        return self.client.patch(path, json=body, headers=self.headers())

    def delete(self, path):
        return self.client.delete(path, headers=self.headers())

    def command(self, project_id, name, parameters, expected_revision, key=None):
        self._n += 1
        return self.client.post(f"/projects/{project_id}/commands", headers=self.headers(), json={
            "command": name, "command_version": 1, "project_id": project_id, "expected_revision": expected_revision,
            "idempotency_key": key or "cmd-key-%06d" % self._n, "parameters": parameters})


@pytest.fixture()
def api(tmp_path):
    from fastapi.testclient import TestClient
    from quanta_api.app import create_app
    with TestClient(create_app(make_settings(tmp_path))) as client:
        yield Api(client)


@pytest.fixture()
def api_runtime(tmp_path):
    from fastapi.testclient import TestClient
    from quanta_api.app import create_app
    with TestClient(create_app(make_settings(tmp_path, with_runtime=True))) as client:
        yield Api(client)
