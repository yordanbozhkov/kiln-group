"""Kiln platform API (local pre-alpha; the Python package keeps its pre-rebrand name quanta_api). JSON over loopback HTTP.

Security posture: loopback bind, Host and Origin allowlists, per-run bearer token on every route except
GET /health, owner checks in every query, strict JSON parsing with size limits, typed commands with
optimistic revisions and idempotency keys. No provider keys, billing or public publishing exist here.
"""
from __future__ import annotations

import copy
import hmac
import json
import logging
import math
import re
import shutil
import time
import unicodedata
import uuid
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from quanta_engine import CATALOGUE_VERSION, GENERATOR_VERSION, RUNTIME_VERSION, SCHEMA_VERSION
from quanta_engine import blueprints, catalogue, commands, compiler, director, presets, semantic
from quanta_engine.canonical import CanonicalError, canonical_hash, clean_text, parse_strict
from quanta_engine.contracts import schema as contract_schema, schema_errors
from quanta_engine.worldgen import generate_cached

from . import accounts
from .accounts import OidcClient, SignInError
from .bridge import BridgeError, RuntimeBridge
from .config import Settings
from .hosted_ai import HostedInterpreter
from . import exporter, progress
from .jobs import MAX_UNFINISHED_PER_OWNER, STAGES, JobRunner
from .store import IDEMPOTENCY_SWEEP_S, USAGE_PREFIX, Busy, Conflict, NotFound, Store

MAX_BODY_BYTES = 1024 * 1024
RATE_LIMIT_PER_MINUTE = 600
PUBLIC_AUTH_PATHS = ("/auth/login", "/auth/callback")               # accounts: reachable before signing in
AGE_EXEMPT_PATHS = ("/auth/me", "/auth/confirm-adult", "/auth/logout")  # accounts: reachable before the adult confirmation
MAX_REVISION = 2 ** 31 - 1          # revision numbers in a path are bounded, so a huge one is "not found", not a crash
SAME_KEY_WAIT_S = 30.0              # how long a repeated request waits for the first one with its key to finish
DRAFT_KEEP_DAYS = 14                # compiled drafts are rebuilt on demand; older ones are removed at start-up
SETTINGS_SCHEMA = {
    "reduced_motion": ("system", "on", "off"),
    "graphics_quality": ("low", "balanced", "high"),
    "window_mode": ("windowed", "fullscreen"),
}
SETTINGS_DEFAULTS = {"reduced_motion": "system", "graphics_quality": "balanced", "window_mode": "windowed"}
# Options menu (Spec 03, section 10). Choices are listed above; these are the settings that are not a choice from a list.
SETTINGS_SCHEMA.update({"density": ("comfortable", "compact"), "ui_sounds": ("on", "off")})
SETTINGS_DEFAULTS.update({"density": "comfortable", "ui_sounds": "on", "ui_volume": 40, "display_name": "", "shortcuts": {}})
# Shortcuts a builder can rebind, with their default keys. The studio hotbar's 1 to 6 are fixed.
SHORTCUT_DEFAULTS = {"new_game": "n", "search": "/", "play": "p", "director": "d", "notifications": "b", "shortcuts": "?"}
SHORTCUT_RESERVED = tuple("123456789")


def setting_error(key: str, value: object) -> str | None:
    """Why a value cannot be stored for a setting, or None when it can."""
    if key in SETTINGS_SCHEMA:
        return None if value in SETTINGS_SCHEMA[key] else "must be one of %s" % ", ".join(SETTINGS_SCHEMA[key])
    if key == "ui_volume":
        return None if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100 else "must be a whole number from 0 to 100"
    if key == "display_name":
        ok = isinstance(value, str) and len(value) <= 40 and value == value.strip() and all(ch.isprintable() for ch in value) \
            and (value == "" or clean_text(value, 40) == value)
        return None if ok else "must be up to 40 visible characters with no leading or trailing spaces"
    if key == "shortcuts":
        if not isinstance(value, dict) or any(k not in SHORTCUT_DEFAULTS for k in value):
            return "must map known actions to keys"
        merged = dict(SHORTCUT_DEFAULTS, **value)
        for action, combo in value.items():
            if not isinstance(combo, str) or not re.fullmatch(r"[a-z0-9/?.,;'\[\]\\=`-]", combo):
                return "%s must be a single letter, digit or punctuation key" % action
            if combo in SHORTCUT_RESERVED:
                return "%s is used to switch studios and pick cards" % combo
        if len(set(merged.values())) != len(merged):
            return "two actions cannot share a key"
        return None
    return "is not a setting"
# Usage events a client may record (the server records the outcomes itself: created, blocked, wishes, checks).
CLIENT_EVENT_KINDS = ("newgame.opened", "newgame.preset_chosen", "newgame.step_changed", "newgame.fired", "newgame.left")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, path: str | None = None, details: dict | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.path, self.details = status, code, message, path, details

    def body(self) -> dict:
        out = {"code": self.code, "message": self.message}
        if self.path:
            out["path"] = self.path
        if self.details:
            out["details"] = self.details
        return out


def _json(status: int, payload) -> JSONResponse:
    return JSONResponse(payload, status_code=status)


def build_identity(root=None) -> dict:
    """Which build this is: the VERSION file and the checked-out commit, read from files (no process is started).
    `commit` is None when the folder is neither a Git checkout nor a zip made by scripts/package.ps1."""
    from .config import REPO_ROOT
    root = root or REPO_ROOT
    version = commit = None
    try:
        version = (root / "VERSION").read_text(encoding="utf-8").strip() or None
    except OSError:
        pass
    try:
        head = (root / ".git" / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref: "):
            ref = head[5:]
            ref_file = root / ".git" / ref
            if ref_file.is_file():
                head = ref_file.read_text(encoding="utf-8").strip()
            else:
                packed = (root / ".git" / "packed-refs").read_text(encoding="utf-8").splitlines()
                head = next((line.split(" ")[0] for line in packed if line.endswith(" " + ref)), "")
        commit = head[:12] if re.fullmatch(r"[0-9a-f]{40}", head) else None
    except OSError:
        pass
    if commit is None:
        # An unpacked zip from scripts/package.ps1: Git wrote the commit into COMMIT when it made the archive. In a
        # checkout the file still holds its placeholder, which is not a commit and is ignored.
        try:
            stamped = (root / "COMMIT").read_text(encoding="utf-8").strip()
            commit = stamped[:12] if re.fullmatch(r"[0-9a-f]{40}", stamped) else None
        except OSError:
            pass
    return {"version": version, "commit": commit}


def create_app(settings: Settings, interpreter: HostedInterpreter | None = None, oidc: OidcClient | None = None) -> FastAPI:
    store = Store(settings.db_path)
    accounts_on = settings.auth == "oidc"
    if accounts_on and oidc is None:
        oidc = OidcClient(settings.oidc)
    interpreter = interpreter if interpreter is not None else HostedInterpreter(settings.data_dir)
    log = logging.getLogger("quanta.api.%s" % uuid.uuid4().hex[:6])
    log.setLevel(logging.INFO)
    log.propagate = False
    handler = RotatingFileHandler(settings.data_dir / "logs" / "api.log", maxBytes=2_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(handler)

    def utc_stamp() -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def event(**fields) -> None:
        """One line in api.log for something that is not a request: a job stage, a runtime start, a clean-up."""
        try:
            log.info(json.dumps(dict({"ts": utc_stamp()}, **fields), default=str))
        except (TypeError, ValueError):
            pass
    bridge = RuntimeBridge(settings, store, event)
    runner = JobRunner(settings, store, bridge, event)
    rate: dict[str, list[float]] = {}

    def tidy() -> dict:
        """Start-up clean-up of things that are safe to lose: finished requests' replay records, compiled drafts and
        scratch files. Releases, saves, captures and projects are never touched here."""
        removed = {"requests": store.idempotent_sweep(unfinished=True), "drafts": 0, "scratch": 0}
        cutoff = time.time() - DRAFT_KEEP_DAYS * 86400
        for folder in (settings.data_dir / "drafts").iterdir():
            try:
                if folder.is_dir() and not folder.is_symlink() and (folder.name == ".staging" or folder.stat().st_mtime < cutoff):
                    shutil.rmtree(folder, ignore_errors=True)
                    removed["drafts"] += 1
            except OSError:
                continue
        staging = settings.data_dir / "releases" / ".staging"
        if staging.is_dir() and not staging.is_symlink():
            shutil.rmtree(staging, ignore_errors=True)
            removed["scratch"] += 1
        for leftover in (settings.data_dir / "tmp").glob("*.json"):
            try:
                if leftover.stat().st_mtime < time.time() - 3600:
                    leftover.unlink()
                    removed["scratch"] += 1
            except OSError:
                continue
        return removed

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        store.sync_assets([a["record"] for a in catalogue.assets().values()])
        store.close_stale_launches()
        retitled = store.reconcile_titles()
        event(event="startup", tidied=tidy(), retitled=retitled, runtime=bridge.available())
        runner.start()
        yield
        runner.stop()
        bridge.shutdown()
        handler.close()
        store.close()

    app = FastAPI(title="Kiln platform API", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.store, app.state.bridge, app.state.runner, app.state.settings = store, bridge, runner, settings

    # ---- gatekeeping middleware --------------------------------------------------------------------------
    @app.middleware("http")
    async def gate(request: Request, call_next):
        started = time.perf_counter()
        request_id = uuid.uuid4().hex[:16]
        offered_id = request.headers.get("x-request-id", "")
        if re.fullmatch(r"[A-Za-z0-9_-]{8,64}", offered_id):       # the web relay passes its own id on, so one id follows a request
            request_id = offered_id
        origin = request.headers.get("origin")

        def finish(response: Response, owner: str | None = None) -> Response:
            # No CORS headers are ever sent: the browser never calls this API (it has no token). Only the web app's
            # relay and the native studio do, and neither is subject to CORS.
            response.headers["X-Request-Id"] = request_id
            if "cache-control" not in response.headers:      # the capability registry sets its own (ETag revalidation)
                response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
            log.info(json.dumps({"ts": utc_stamp(), "request_id": request_id, "method": request.method,
                                 "path": request.url.path, "status": response.status_code, "owner": owner,
                                 "ms": round((time.perf_counter() - started) * 1000, 1)}))
            return response

        host = (request.headers.get("host") or "").lower()
        if host not in settings.allowed_hosts:
            return finish(_json(403, {"code": "forbidden.host", "message": "Requests must be addressed to the local Kiln API"}))
        if origin is not None and origin not in settings.allowed_origins:
            return finish(_json(403, {"code": "forbidden.origin", "message": "This origin is not allowed to call the Kiln API"}))
        if request.method == "OPTIONS":
            return finish(_json(405, {"code": "method_not_allowed", "message": "This API does not answer cross-origin preflight requests"}))
        length = request.headers.get("content-length")
        if length is not None and (not length.isdigit() or int(length) > MAX_BODY_BYTES):
            return finish(_json(413, {"code": "request.too_large", "message": "Request body exceeds %d bytes" % MAX_BODY_BYTES}))
        owner = None
        public = request.method == "GET" and (request.url.path == "/health" or (accounts_on and request.url.path in PUBLIC_AUTH_PATHS))
        if not public:
            if accounts_on:
                owner, refusal = session_owner(request)
                if refusal is not None:
                    return finish(refusal, owner)
            else:
                auth = request.headers.get("authorization", "")
                token = auth[7:] if auth.startswith("Bearer ") else ""
                for known, known_owner in settings.tokens.items():
                    if token and hmac.compare_digest(token.encode(), known.encode()):
                        owner = known_owner
                if owner is None:
                    return finish(_json(401, {"code": "unauthorized", "message": "A valid local session token is required"}))
            if request.method != "GET":
                window = [t for t in rate.get(owner, []) if t > time.time() - 60]
                if len(window) >= RATE_LIMIT_PER_MINUTE:
                    return finish(_json(429, {"code": "quota.rate", "message": "Too many requests; try again in a minute"}), owner)
                window.append(time.time())
                rate[owner] = window
        request.state.owner = owner
        # The body is read here, once and bounded, so the handlers can be plain functions that FastAPI runs in its
        # thread pool: a slow build or world preview no longer holds up every other request.
        raw = b""
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            async for chunk in request.stream():
                raw += chunk
                if len(raw) > MAX_BODY_BYTES:
                    return finish(_json(413, {"code": "request.too_large", "message": "Request body exceeds %d bytes" % MAX_BODY_BYTES}), owner)
        request.state.raw_body = raw
        try:
            response = await call_next(request)
        except Exception:  # pragma: no cover - last resort so clients always get structured JSON
            log.exception("unhandled")
            response = _json(500, {"code": "internal", "message": "The API hit an unexpected error. See .quanta/logs/api.log"})
        return finish(response, owner)

    def session_owner(request: Request) -> tuple[str | None, Response | None]:
        """Accounts (settings.auth == "oidc"): the signed-in user from the session cookie. A change also needs the
        session's CSRF token in a header (a cookie alone is sent by the browser on any site's behalf), and a new account
        can do nothing but confirm its holder is an adult, read who it is, and sign out."""
        raw = request.cookies.get(accounts.SESSION_COOKIE, "")
        found = store.session(accounts.token_hash(raw), time.time()) if raw.isascii() and 16 <= len(raw) <= 128 else None
        if found is None:
            return None, _json(401, {"code": "unauthorized", "message": "Sign in to use Kiln"})
        request.state.session = found
        if request.method != "GET":
            offered = request.headers.get(accounts.CSRF_HEADER, "")
            if not offered.isascii() or not hmac.compare_digest(offered.encode(), found["csrf"].encode()):
                return found["user_id"], _json(403, {"code": "forbidden.csrf", "message": "This change is missing the session's CSRF token"})
        if found["status"] != "active" and request.url.path not in AGE_EXEMPT_PATHS:
            return found["user_id"], _json(403, {"code": "account.adult_unconfirmed",
                                                 "message": "Kiln accounts are for adults: confirm that you are 18 or older first"})
        return found["user_id"], None

    @app.exception_handler(ApiError)
    async def api_error(_request: Request, exc: ApiError):
        return _json(exc.status, exc.body())

    @app.exception_handler(NotFound)
    async def not_found(_request: Request, exc: NotFound):
        return _json(404, {"code": "not_found", "message": "No such %s" % exc})

    @app.exception_handler(Conflict)
    async def conflict(_request: Request, exc: Conflict):
        body = {"code": exc.code, "message": exc.message}
        if exc.details:
            body["details"] = exc.details
        return _json(409, body)

    @app.exception_handler(BridgeError)
    async def bridge_error(_request: Request, exc: BridgeError):
        status = {"runtime.unavailable": 503, "launch.already_running": 409, "package.missing": 404}.get(exc.code, 400)
        return _json(status, {"code": exc.code, "message": exc.message})

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, exc: RequestValidationError):
        # A path or query value of the wrong type. Same shape as every other error this API returns.
        first = (exc.errors() or [{}])[0]
        where = "/".join(str(part) for part in first.get("loc", ()) if part not in ("path", "query"))
        return _json(400, {"code": "request.invalid_field", "message": "%s is not valid: %s" % (where or "The request", first.get("msg", "wrong type")),
                           "path": "/" + where if where else None})

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException):
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return _json(exc.status_code, {"code": code, "message": str(exc.detail)})

    # ---- helpers -------------------------------------------------------------------------------------------
    def body_of(request: Request) -> dict:
        raw = getattr(request.state, "raw_body", b"")
        if len(raw) > MAX_BODY_BYTES:
            raise ApiError(413, "request.too_large", "Request body exceeds %d bytes" % MAX_BODY_BYTES)
        if not raw:
            return {}
        try:
            value = parse_strict(raw, MAX_BODY_BYTES)
        except CanonicalError as exc:
            raise ApiError(400, "request.malformed", str(exc))
        if not isinstance(value, dict):
            raise ApiError(400, "request.malformed", "Request body must be a JSON object")
        return value

    def field(body: dict, key: str, kind: type, required: bool = True, default=None):
        if key not in body or body[key] is None:
            if required:
                raise ApiError(400, "request.missing_field", "Field %s is required" % key, "/" + key)
            return default
        value = body[key]
        if kind is int and (isinstance(value, bool) or not isinstance(value, int)):
            raise ApiError(400, "request.invalid_field", "Field %s must be an integer" % key, "/" + key)
        if kind is int and not (-2 ** 63 <= value < 2 ** 63):       # past what the database stores: a 400, not a 500
            raise ApiError(400, "request.invalid_field", "Field %s is out of range" % key, "/" + key)
        if not isinstance(value, kind):
            raise ApiError(400, "request.invalid_field", "Field %s has the wrong type" % key, "/" + key)
        return value

    def only(body: dict, *allowed: str) -> None:
        extra = sorted(set(body) - set(allowed))
        if extra:
            raise ApiError(400, "request.unknown_field", "Unknown field %s" % extra[0], "/" + extra[0])

    def clean_name(value: str) -> str:
        name = clean_text(value, 100)
        if name is None:
            raise ApiError(400, "request.invalid_field", "Name must be 1 to 100 visible characters, with no control characters", "/name")
        return name

    def bounded_revision(revision: int) -> int:
        if not (1 <= revision <= MAX_REVISION):
            raise NotFound("revision")
        return revision

    def once(owner: str, scope: str, key: str, req_hash: str, work) -> JSONResponse:
        """Do `work` at most once for an idempotency key. The key is claimed before the work starts, so two requests
        with the same key (a double click, a retry) can never both do it: the second waits for the first and gets
        the same answer. `work` returns (status, body). If it fails, the key is given back."""
        deadline = time.monotonic() + SAME_KEY_WAIT_S
        while True:
            state, stored = store.idempotent_claim(owner, scope, key, req_hash)
            if state == "replay":
                return _json(stored[0], stored[1])
            if state == "claimed":
                break
            if time.monotonic() >= deadline:
                raise ApiError(409, "idempotency.in_progress", "The first request with this key is still being handled. Try again shortly.")
            time.sleep(0.05)
        try:
            status, payload = work()
        except BaseException:
            store.idempotent_release(owner, scope, key)
            raise
        store.idempotent_put(owner, scope, key, req_hash, status, payload)
        sweep_now()
        return _json(status, payload)

    last_sweep = [time.monotonic()]

    def sweep_now() -> None:
        """Forget finished requests older than a day, about once an hour while Kiln runs (not only at start-up)."""
        if time.monotonic() - last_sweep[0] >= IDEMPOTENCY_SWEEP_S:
            last_sweep[0] = time.monotonic()
            store.idempotent_sweep()
            if accounts_on:
                store.session_sweep(time.time())

    def idem_key(request: Request, body: dict | None = None) -> str:
        key = request.headers.get("idempotency-key") or (body or {}).get("idempotency_key") or ""
        if not isinstance(key, str) or not (8 <= len(key) <= 128) or not key.isprintable():
            raise ApiError(400, "idempotency.required", "An Idempotency-Key of 8-128 characters is required for this request")
        return key

    def full_diagnostics(spec: dict) -> tuple[list[dict], object]:
        return semantic.validate_full(spec)

    def require_valid(spec: dict) -> list[dict]:
        diags, _world = full_diagnostics(spec)
        if semantic.has_errors(diags):
            first = next(d for d in diags if d["severity"] == "error")
            raise ApiError(422, "validation.failed", first["message"], first.get("path"), {"diagnostics": diags})
        return diags

    def new_game_of(origin: dict, spec: dict | None = None) -> dict:
        """The New game choices a project was made from. A project from before presets existed, or one made from a
        template or a bare description, has none and counts as origin "blank"."""
        preset = origin.get("preset")
        if not isinstance(preset, dict) or presets.preset_errors(preset):
            return {"origin": "blank", "preset": None, "registry_version": None, "wishes": [], "check": None, "drift": []}
        out = {"origin": preset["origin"], "preset": preset, "registry_version": origin.get("registry_version"),
               "wishes": origin.get("wishes", []), "check": presets.check(preset), "drift": []}
        if spec is not None:
            out["drift"] = presets.drift(spec, preset)
        return out

    def carried(origin: dict) -> dict:
        """What a copy of a project keeps about the choices it started from."""
        return {k: origin[k] for k in ("preset", "registry_version", "wishes") if k in origin}

    def description_from(origin: dict, spec: dict) -> str:
        """Who wrote the game's description as it stands: "prompt" (it is still, word for word, what was typed into
        New game), "kiln" (Kiln's own summary of the starting choices) or "written" (the builder wrote or edited it).
        Publish uses this to ask for a proper description before a typed prompt becomes the public blurb."""
        text = str(spec.get("description") or "").strip()
        if text and text == str(origin.get("prompt") or "").strip():
            return "prompt"
        preset = origin.get("preset")
        if isinstance(preset, dict) and not presets.preset_errors(preset) and text in (str(preset.get("pitch") or "").strip(),
                                                                                    presets.summary(preset).strip()):
            return "kiln"
        if text and text == str(next((t["summary"] for t in director.TEMPLATES if t["id"] == origin.get("template_id")), "")).strip():
            return "kiln"
        return "written"

    def project_view(owner: str, project_id: str) -> dict:
        project = store.get_project(owner, project_id)
        rev = store.get_revision(owner, project_id)
        builds = store.list_releases(owner, listed_only=False, project_id=project_id)
        # The build of this revision, or of an earlier revision with the same content (after an undo, redo or restore).
        current_build = store.build_for(owner, project_id, rev["revision"], builds)
        return dict(project, spec=rev["spec"], revision_created_at=rev["created_at"], history=store.history_state(owner, project_id),
                    current_build=current_build, builds=len(builds), new_game=new_game_of(project["origin"], rev["spec"]),
                    description_from=description_from(project["origin"], rev["spec"]))

    def dismissed_quests(owner: str) -> set[str]:
        """Projects whose setup quests the builder has put away ("*" is everywhere). The latest choice wins."""
        state: dict[str, bool] = {}
        for e in store.events(owner, ("quest.dismissed", "quest.restored")):
            state[e["project_id"] or "*"] = e["kind"] == "quest.dismissed"
        return {k for k, v in state.items() if v}

    def ready_biomes() -> list[str]:
        return [o["value"] for o in presets.registry_view()["options"] if o["dimension"] == "biome" and o["status"] == "ready"]

    def quests_view(owner: str, project_id: str) -> dict:
        project = store.get_project(owner, project_id)
        facts = store.progress_facts(owner, project_id)
        builds = store.list_releases(owner, listed_only=False, project_id=project_id)
        latest = max(builds, key=lambda b: b["revision"]) if builds else None
        items = []
        # A showcase was built and published by Kiln's own setup, not by the builder, so it has no setup quests.
        showcase = project["origin"].get("kind") == "showcase"
        for q in ([] if showcase else progress.quest_state(facts, project_id)):
            href = "/projects/%s/%s" % (project_id, q["studio"])
            if q["id"] == "play" and latest is not None:
                href = "/games/" + latest["id"]
            items.append({"id": q["id"], "title": q["title"], "description": q["description"], "done": q["done"],
                          "done_at": q["done_at"], "action": {"label": q["action"], "href": href}})
        # Kiln Check as objectives: the last finished build of the current revision, as the worker recorded it.
        check = {"state": "none", "revision": project["current_revision"], "objectives": [], "message": None}
        job = next((j for j in store.list_jobs(owner, project_id) if j["base_revision"] == project["current_revision"]
                    and j["state"] in ("succeeded", "failed")), None)
        result = None
        build = store.build_for(owner, project_id, project["current_revision"], builds)
        if job is not None and job["state"] == "failed":
            result = ((job.get("error") or {}).get("details") or {}).get("game_check")
            check.update(state="failed", message=(job.get("error") or {}).get("message"))
        elif job is not None or build is not None:
            result = (build or {}).get("summary", {}).get("game_check")
            check.update(state="passed" if result and result.get("ok") else "not_run")
        if result:
            labels = {o["id"]: o["label"] for o in store.get_revision(owner, project_id)["spec"].get("objectives", [])}
            for o in result.get("objectives", []):
                oid = o.get("id") if isinstance(o, dict) else str(o)
                done = bool(o.get("completed", o.get("ok", True))) if isinstance(o, dict) else True
                check["objectives"].append({"id": oid, "label": labels.get(oid, oid), "ok": done})
            check["errors"] = [str(e)[:200] for e in result.get("errors", [])][:5]
        hidden = dismissed_quests(owner)
        return {"project_id": project_id, "quests": items, "done": sum(1 for i in items if i["done"]), "total": len(items),
                "dismissed": project_id in hidden or "*" in hidden, "showcase": showcase, "check": check}

    def preset_from(value: object, path: str = "/preset") -> dict:
        if not isinstance(value, dict):
            raise ApiError(400, "request.invalid_field", "A preset must be a JSON object", path)
        errors = presets.preset_errors(value)
        if errors:
            raise ApiError(422, "preset.invalid", "These choices are not a valid preset: %s" % errors[0]["message"],
                           path + errors[0]["path"].rstrip("/"), {"diagnostics": errors})
        return value

    def settled_origin(owner: str, preset: dict) -> dict:
        """A preset keeps its gallery or saved origin only while its choices are exactly that preset's. Change one
        and it is the builder's own selection."""
        def same(a: dict, b: dict) -> bool:
            return presets.preset_choices(a) == presets.preset_choices(b) and a.get("players") == b.get("players")
        source = None
        if preset["origin"] == "kiln_gallery":
            source = presets.gallery_preset(preset["preset_id"])
        elif preset["origin"] == "builder_saved":
            source = next((e["preset"] for e in store.list_presets(owner) if e["preset"]["preset_id"] == preset["preset_id"]), None)
        if source is not None and same(source, preset):
            return copy.deepcopy(source)
        out = {k: copy.deepcopy(v) for k, v in preset.items() if k not in ("cover", "showcase_id", "tags", "pitch", "title")}
        out.update(preset_id="custom", preset_version="1.0.0", origin="blank")
        return out

    def read_with_preset(prompt_text: str, compiled: dict, hosted: bool = True) -> dict:
        fixed = {k: compiled["params"][k] for k in ("biome", "genre", "lighting") if k in compiled["params"]}
        raw = interpreter.interpret(prompt_text, fixed, hosted)
        return director.with_preset(prompt_text, compiled["params"], raw)

    def release_view(owner: str, release: dict, library: dict | None = None) -> dict:
        lib = library if library is not None else {e["release_id"]: e for e in store.library(owner)}
        entry = lib.get(release["id"])
        out = dict(release)
        out.pop("manifest_hash", None)
        out["compatible"] = compiler.runtime_accepts(release["runtime_version"])
        out["in_library"] = bool(entry and entry["saved"])
        out["last_played"] = entry["last_played"] if entry else None
        origin = store.project_origin(owner, release["project_id"])
        made_from = new_game_of(origin)
        preset = made_from["preset"]
        if preset is None and origin.get("kind") == "showcase":
            # A gallery preset can name the showcase game that was built from its choices (preset.showcase_id).
            stem = str(origin.get("source", "")).rsplit("/", 1)[-1].removesuffix(".json")
            preset = next((p for p in presets.gallery() if p.get("showcase_id") and p["showcase_id"] == stem), None)
        out["new_game"] = {"origin": preset["origin"] if preset else "blank", "preset": preset}
        return out

    def draft_package(owner: str, project_id: str) -> tuple[dict, object, str]:
        rev = store.get_revision(owner, project_id)
        try:
            out = compiler.compile_spec(rev["spec"], settings.data_dir / "drafts")
        except compiler.CompileError as exc:
            first = next((d for d in exc.diagnostics if d["severity"] == "error"), exc.diagnostics[0])
            raise ApiError(422, "validation.failed", first["message"], first.get("path"), {"diagnostics": exc.diagnostics})
        except compiler.PackageError as exc:          # mapped, never a 500 (API-2)
            raise ApiError(409 if exc.code == "package.in_use" else 500, exc.code, str(exc))
        except OSError as exc:
            raise ApiError(503, "package.io", "The draft package could not be written (%s). Try again." % exc.__class__.__name__)
        return rev, out["path"], out["manifest_hash"]

    # ---- health, capabilities, diagnostics ------------------------------------------------------------------
    build = build_identity()

    # ---- accounts (settings.auth == "oidc"; accounts.py) --------------------------------------------------
    def accounts_only() -> OidcClient:
        if not accounts_on or oidc is None:
            raise ApiError(404, "not_found", "Accounts are not turned on for this Kiln")
        return oidc

    def cookie(response: Response, name: str, value: str, max_age: int) -> None:
        # __Host- cookies: Secure, Path=/, no Domain, so no other site or subdomain can set or read them.
        response.set_cookie(name, value, max_age=max_age, path="/", secure=True, httponly=True, samesite="lax")

    def me(session: dict) -> dict:
        user = store.user(session["user_id"]) or {}
        return {"user_id": session["user_id"], "status": user.get("status"), "adult_confirmed": user.get("status") == "active",
                "csrf_token": session["csrf"], "session_expires_at": session["expires_at"]}

    @app.get("/auth/login")
    def auth_login():
        client = accounts_only()
        state, nonce, verifier = accounts.new_secret(), accounts.new_secret(), accounts.new_secret()
        try:
            target = client.authorization_url(state, nonce, verifier)
        except SignInError as exc:
            raise ApiError(502, exc.code, exc.message)
        store.sign_in_begin(accounts.token_hash(state), nonce, verifier, time.time() + accounts.LOGIN_SECONDS)
        response = RedirectResponse(target, status_code=302)
        cookie(response, accounts.LOGIN_COOKIE, state, accounts.LOGIN_SECONDS)
        return response

    @app.get("/auth/callback")
    def auth_callback(request: Request):
        client = accounts_only()
        query = request.query_params
        if query.get("error"):
            raise ApiError(400, "sign_in.denied", "The sign-in provider did not sign you in (%s)." % query.get("error", "")[:60])
        state, code = query.get("state", ""), query.get("code", "")
        expected = request.cookies.get(accounts.LOGIN_COOKIE, "")
        if not state or not code or not state.isascii() or not expected.isascii() or not hmac.compare_digest(state.encode(), expected.encode()):
            raise ApiError(400, "sign_in.state", "This sign-in did not start in this browser, or it was already used. Start again.")
        pending = store.sign_in_take(accounts.token_hash(state), time.time())
        if pending is None:
            raise ApiError(400, "sign_in.state", "This sign-in took too long or was already used. Start again.")
        try:
            claims = client.exchange(code, pending["verifier"], pending["nonce"])
        except SignInError as exc:
            raise ApiError(502 if exc.code in ("sign_in.unreachable", "sign_in.provider") else 400, exc.code, exc.message)
        user = store.user_for_identity(claims["iss"], claims["sub"])
        session_id, csrf = accounts.new_secret(), accounts.new_secret()
        store.session_create(accounts.token_hash(session_id), user["id"], csrf, time.time() + accounts.SESSION_SECONDS)
        response = RedirectResponse(settings.oidc.after_login_url, status_code=303)
        cookie(response, accounts.SESSION_COOKIE, session_id, accounts.SESSION_SECONDS)
        response.delete_cookie(accounts.LOGIN_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return response

    @app.get("/auth/me")
    def auth_me(request: Request):
        accounts_only()
        return me(request.state.session)

    @app.post("/auth/confirm-adult")
    def auth_confirm_adult(request: Request):
        accounts_only()
        body = body_of(request)
        only(body, "confirm_18_or_older")
        if body.get("confirm_18_or_older") is not True:
            raise ApiError(400, "request.invalid_field", "Kiln accounts are for adults: confirm_18_or_older must be true",
                           "/confirm_18_or_older")
        store.confirm_adult(request.state.session["user_id"])
        return me(request.state.session)

    @app.post("/auth/logout")
    def auth_logout(request: Request):
        accounts_only()
        store.session_revoke(request.state.session["id_hash"])
        response = _json(200, {"signed_out": True})
        response.delete_cookie(accounts.SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return response

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "quanta-platform-api", "runtime_version": RUNTIME_VERSION,
                "schema_version": SCHEMA_VERSION, "mode": "local-development", "version": build["version"], "commit": build["commit"]}

    @app.get("/capabilities")
    def capabilities():
        reg = catalogue.module_registry()
        # Config field ranges come straight from the game contract, so editors never hard-code limits.
        config_fields = {variant["properties"]["id"]["enum"][0]: variant["properties"]["config"]["properties"]
                         for variant in contract_schema("game")["properties"]["modules"]["items"]["oneOf"]}
        world_props = contract_schema("world")["properties"]
        rule_props = contract_schema("game")["properties"]["rules"]["items"]["properties"]
        return {
            "provider": interpreter.provider(), "hosted_ai": interpreter.status(), "runtime_version": RUNTIME_VERSION, "generator_version": GENERATOR_VERSION,
            "catalogue_version": CATALOGUE_VERSION, "runtime_available": bridge.available(),
            "modules": [dict(m, support=reg["support"][m["id"]], config_fields=config_fields.get(m["id"], {}),
                             default_config=director.MODULE_DEFAULTS.get(m["id"], {})) for m in reg["modules"].values()],
            "world_fields": {k: world_props[k] for k in ("seed", "size_m", "biome", "elevation_m", "vegetation_density", "lighting")},
            # Events the runtime does not raise yet (timers) are not offered: a rule on them would never fire.
            "rule_options": {"event": [e for e in rule_props["event"]["enum"] if e not in semantic.UNSUPPORTED_EVENTS], "condition": rule_props["condition"]["properties"]["type"]["enum"],
                             "action": rule_props["action"]["properties"]["type"]["enum"], "frequency": rule_props["frequency"]["enum"]},
            "objective_types": contract_schema("game")["properties"]["objectives"]["items"]["properties"]["type"]["enum"],
            "templates": director.TEMPLATES,
            "intents": {"biome": director.BIOMES, "genre": director.GENRES, "lighting": director.LIGHTING, "modifiers": director.MODIFIERS,
                        "themes": {"%s: %s" % (kind, row["label"]): row["words"]
                                   for kind, rows in blueprints.themes().items() for row in rows.values()}},
            "unsupported": [{"terms": terms, "message": message} for terms, message in director.UNSUPPORTED],
            "edit_commands": director.SUPPORTED_EDITS, "job_stages": list(STAGES),
            "limits": {"world_sizes_m": [256, 512], "max_entities": 10000, "max_players": 1, "request_bytes": MAX_BODY_BYTES},
            "asset_import": {"available": False, "reason": "External asset import is disabled in this pre-alpha: isolated validation of untrusted files is not implemented."},
        }

    # ---- capability registry and presets (New game) -------------------------------------------------------------
    @app.get("/capabilities/registry")
    def capability_registry(request: Request, engine: str = presets.DEFAULT_ENGINE):
        """What one engine can generate today, per choice. Cached by clients and revalidated with the ETag."""
        try:
            view = presets.registry_view(engine)
        except presets.PresetError as exc:
            raise ApiError(404, exc.code, exc.message)
        etag = '"%s"' % view["etag"]
        headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
        offered = [t.strip().removeprefix("W/") for t in request.headers.get("if-none-match", "").split(",")]
        if etag in offered:
            return Response(status_code=304, headers=headers)
        return JSONResponse(view, headers=headers)

    @app.get("/presets")
    def list_presets(request: Request):
        owner = request.state.owner

        def entry(preset: dict, **extra) -> dict:
            return dict(preset=preset, check=presets.check(preset), summary=presets.summary(preset), **extra)
        return {"registry_version": presets.registry_version(), "engine": presets.DEFAULT_ENGINE,
                "gallery": [entry(p) for p in presets.gallery()],
                "saved": [entry(e["preset"], saved_at=e["saved_at"]) for e in store.list_presets(owner)]}

    @app.post("/presets/check")
    def check_preset(request: Request):
        """Body: a preset. Always answers 200 with the check; creating a project is what refuses a blocked one."""
        preset = preset_from(body_of(request), "")
        return presets.check(preset)

    @app.post("/presets")
    def save_preset(request: Request):
        """Body: a preset with a title. Stored as the builder's own (origin builder_saved) under a fresh id."""
        owner = request.state.owner
        preset = preset_from(body_of(request), "")
        title = clean_text(str(preset.get("title", "")), 48)
        if title is None:
            raise ApiError(400, "request.invalid_field", "Give the preset a name of 1 to 48 visible characters", "/title")
        preset_id = store.free_preset_id(owner, presets.slug(title) or "preset", {p["preset_id"] for p in presets.gallery()} | {"blank", "custom"})
        saved = store.save_preset(owner, preset_from(presets.as_saved(preset, title, preset_id), ""))
        store.record_event(owner, "newgame.preset_saved", subject=preset_id)
        return _json(201, dict(saved, check=presets.check(saved["preset"]), summary=presets.summary(saved["preset"])))

    @app.post("/presets/match")
    def match_preset(request: Request):
        """Where New game starts when the builder typed a description first: the closest buildable gallery preset, or
        the blank preset adjusted to what the description fixed. Nothing is created."""
        body = body_of(request)
        only(body, "prompt")
        prompt = field(body, "prompt", str)
        if not (1 <= len(prompt.strip()) <= 2000):
            raise ApiError(400, "request.invalid_field", "Describe your game in 1 to 2000 characters", "/prompt")
        # hosted=False: a cached or local reading only. The match never starts a billed model call (API-8); Review
        # makes the one hosted read when the builder opens it.
        read = interpreter.interpret(prompt, {}, False)
        # Only what the description asked for steers the match. A default the interpreter filled in is not a request.
        asked = presets.asked_fields(read.get("interpreted", []))
        found = presets.match(read.get("params", {}), asked=asked)
        return dict(found, check=presets.check(found["preset"]), summary=presets.summary(found["preset"]),
                    interpretation={"provider": read["provider"], "interpreted": read.get("interpreted", []),
                                    "unsupported": read.get("unsupported", []), "unrecognised": read.get("unrecognised", []),
                                    "notes": read.get("notes", []), "negated": read.get("negated", []),
                                    "from_description": sorted(i["field"] for i in read.get("interpreted", [])
                                                               if i.get("source") in ("keyword", "close_match", "hosted_ai")),
                                    "understanding": read.get("understanding", "none")})

    @app.delete("/presets/{preset_id}")
    def delete_preset(preset_id: str, request: Request):
        store.delete_preset(request.state.owner, preset_id)
        return {"deleted": preset_id}

    # ---- local usage log ------------------------------------------------------------------------------------
    @app.post("/events")
    def record_usage(request: Request):
        """New game usage from the web app or Kiln Studio. Kept in the local database only; nothing is sent on."""
        body = body_of(request)
        only(body, "kind", "subject", "data")
        kind = field(body, "kind", str)
        if kind not in CLIENT_EVENT_KINDS:
            raise ApiError(400, "events.unknown_kind", "This event kind is not recorded", "/kind")
        subject = field(body, "subject", str, required=False)
        if subject is not None and not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", subject):
            raise ApiError(400, "request.invalid_field", "The subject must be a short identifier", "/subject")
        data = field(body, "data", dict, required=False, default={})
        if len(data) > 8 or any(not isinstance(k, str) or len(k) > 32 or isinstance(v, (dict, list)) or
                                (isinstance(v, str) and len(v) > 64) for k, v in data.items()):
            raise ApiError(400, "request.invalid_field", "Event data must be up to 8 short values", "/data")
        for name, value in data.items():
            if isinstance(value, float) and not math.isfinite(value):
                raise ApiError(400, "request.invalid_field", "Event data numbers must be finite", "/data/" + name)
        seconds = data.get("seconds")
        if seconds is not None and (isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not (0 <= seconds <= 86400)):
            raise ApiError(400, "request.invalid_field", "seconds must be a number from 0 to 86400", "/data/seconds")
        store.record_event(request.state.owner, kind, None, subject, data)
        return _json(202, {"recorded": kind})

    @app.get("/events/summary")
    def usage_summary(request: Request):
        rows = store.events(request.state.owner)
        usage = [e for e in rows if e["kind"].startswith(USAGE_PREFIX)]
        counts: dict[str, int] = {}
        for e in rows:
            counts[e["kind"]] = counts.get(e["kind"], 0) + 1

        def tally(kind: str) -> list[dict]:
            seen: dict[str, int] = {}
            for e in usage:
                if e["kind"] == kind and e["subject"]:
                    seen[e["subject"]] = seen.get(e["subject"], 0) + 1
            return [{"subject": k, "count": v} for k, v in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))]
        seconds = sorted(float(e["data"]["seconds"]) for e in usage if e["kind"] == "newgame.fired"
                         and isinstance(e["data"].get("seconds"), (int, float)) and not isinstance(e["data"]["seconds"], bool)
                         and 0 <= e["data"]["seconds"] <= 86400)        # rows recorded before the bound was enforced
        median = None
        if seconds:
            mid = len(seconds) // 2
            median = seconds[mid] if len(seconds) % 2 else (seconds[mid - 1] + seconds[mid]) / 2
        return {"since": usage[0]["created_at"] if usage else None, "events": len(usage), "counts": counts,
                "presets": tally("newgame.created"), "wishes": tally("newgame.wish"), "steps": tally("newgame.step_changed"),
                "fired": {"count": len(seconds), "median_seconds": median},
                "checks": {"passed": counts.get("check.passed", 0), "failed": counts.get("check.failed", 0)},
                "stored": "In the local Kiln database on this computer. Nothing is sent anywhere."}

    @app.delete("/events")
    def clear_usage(request: Request):
        return {"cleared": store.clear_events(request.state.owner, USAGE_PREFIX)}

    @app.get("/diagnostics")
    def diagnostics(request: Request):
        owner = request.state.owner

        def folder(name: str) -> dict:
            files = [p for p in (settings.data_dir / name).rglob("*") if p.is_file()]
            return {"files": len(files), "bytes": sum(p.stat().st_size for p in files)}
        return {"runtime_available": bridge.available(), "runtime_version": RUNTIME_VERSION, "database_schema": store.schema_version(),
                "counts": store.counts(owner), "storage": {n: folder(n) for n in ("releases", "drafts", "saves", "captures", "logs")},
                "provider": interpreter.provider(), "hosted_ai": interpreter.status(), "active_runtime_window": bridge.active_launch() is not None,
                "network": "loopback only", "telemetry": "none",
                "native_build": {"windows_player": (settings.runtime_project.parents[1] / "build" / "windows" / "Kiln.exe").is_file(),
                                 "linux_server": (settings.runtime_project.parents[1] / "build" / "linux-server" / "kiln-server.x86_64").is_file()}}

    # ---- director (deterministic provider; optional hosted interpreter) ----------------------------------------------------------------
    @app.post("/director/interpret")
    def director_interpret(request: Request):
        body = body_of(request)
        only(body, "prompt", "choices", "preset", "typing")
        prompt = field(body, "prompt", str)
        if not (1 <= len(prompt.strip()) <= 2000):
            raise ApiError(400, "request.invalid_field", "Describe your game in 1 to 2000 characters", "/prompt")
        # typing: the person has not finished. Such a read never starts a hosted model call (see hosted_ai.interpret).
        hosted = not field(body, "typing", bool, required=False, default=False)
        if body.get("preset") is not None:
            # With New game choices the description is read next to them: what it adds, and what disagrees.
            try:
                compiled = presets.compile_params(preset_from(body["preset"]))
            except presets.PresetError as exc:
                raise ApiError(422, exc.code, exc.message, details=exc.details)
            return read_with_preset(prompt.strip(), compiled, hosted)
        choices = known_choices(field(body, "choices", dict, required=False, default={}))
        return interpreter.interpret(prompt, choices, hosted)

    @app.get("/templates")
    def templates():
        return {"templates": director.TEMPLATES, "provider": interpreter.provider()}

    # ---- projects ---------------------------------------------------------------------------------------
    @app.get("/projects")
    def list_projects(request: Request, limit: int = 500, offset: int = 0):
        owner = request.state.owner
        if not (1 <= limit <= 500) or not (0 <= offset <= MAX_REVISION):
            raise ApiError(400, "request.invalid_field", "limit must be 1 to 500 and offset 0 or more", "/limit")
        out = []
        builds: dict[str, list[dict]] = {}
        for r in store.list_releases(owner, listed_only=False):
            builds.setdefault(r["project_id"], []).append(r)
        lib = {e["release_id"]: e for e in store.library(owner)}
        hidden = dismissed_quests(owner)
        all_facts = store.progress_by_project(owner)            # one pass for every project, not one pass per project
        every = store.list_projects(owner)
        for p in every[offset:offset + limit]:
            spec = store.get_revision(owner, p["id"])["spec"]
            made_from = new_game_of(p["origin"])
            mine = sorted(builds.get(p["id"], []), key=lambda r: r["revision"], reverse=True)
            facts = all_facts.get(p["id"]) or store.progress_facts(owner, p["id"])
            quests = [] if p["origin"].get("kind") == "showcase" else progress.quest_state(facts, p["id"])
            played = [lib[r["id"]]["last_played"] for r in mine if r["id"] in lib and lib[r["id"]]["last_played"]] + \
                     [l["at"] for l in facts["launches"]]
            latest = mine[0] if mine else None
            current = store.build_for(owner, p["id"], p["current_revision"], mine)
            out.append(dict(p, title=spec["title"], genre=spec["genre"], biome=spec["world"]["biome"],
                            lighting=spec["world"]["lighting"], size_m=spec["world"]["size_m"],
                            builds=len(mine), last_played=max(played) if played else None,
                            latest_build={"id": latest["id"], "revision": latest["revision"], "capture": latest["capture"],
                                          "current": current is not None and current["id"] == latest["id"]} if latest else None,
                            quests={"done": sum(1 for q in quests if q["done"]), "total": len(quests),
                                    "dismissed": p["id"] in hidden or "*" in hidden},
                            new_game={"origin": made_from["origin"], "preset_id": (made_from["preset"] or {}).get("preset_id"),
                                      "title": (made_from["preset"] or {}).get("title"), "cover": (made_from["preset"] or {}).get("cover")}))
        return {"projects": out, "total": len(every), "offset": offset}

    @app.post("/projects")
    def create_project(request: Request):
        owner = request.state.owner
        body = body_of(request)
        only(body, "name", "template_id", "prompt", "choices", "preset", "wishes", "idempotency_key")
        key = idem_key(request, body)
        req_hash = canonical_hash({k: v for k, v in body.items() if k != "idempotency_key"})
        return once(owner, "project.create", key, req_hash, lambda: make_project(owner, body, key))

    def make_project(owner: str, body: dict, key: str) -> tuple[int, dict]:
        template_id = field(body, "template_id", str, required=False)
        prompt = field(body, "prompt", str, required=False)
        if body.get("preset") is not None:
            return create_from_preset(owner, body, key)
        if "wishes" in body:
            raise ApiError(400, "request.invalid_field", "Wishes belong to a preset", "/wishes")
        if (template_id is None) == (prompt is None):
            raise ApiError(400, "request.invalid_field", "Provide exactly one of template_id, prompt or preset")
        interpretation = None
        if template_id is not None:
            template = next((t for t in director.TEMPLATES if t["id"] == template_id), None)
            if template is None:
                raise ApiError(404, "not_found", "No such template")
            params = dict(template["params"], seed=int(canonical_hash({"t": template_id, "k": key})[:7], 16))
            description, default_name = template["summary"], template["name"]
            origin = {"kind": "template", "template_id": template_id, "provider": director.PROVIDER["id"]}
        else:
            if not (1 <= len(prompt.strip()) <= 2000):
                raise ApiError(400, "request.invalid_field", "Describe your game in 1 to 2000 characters", "/prompt")
            choices = known_choices(field(body, "choices", dict, required=False, default={}))
            interpretation = interpreter.interpret(prompt, choices)
            if interpretation["status"] != "ok":
                raise ApiError(422, "director.choice_required", "The description needs a choice before a blueprint can be made",
                               details=interpretation)
            params, description = interpretation["params"], prompt.strip()
            default_name = director.default_title(params)
            origin = {"kind": "prompt", "prompt": prompt.strip(), "provider": interpretation["provider"]["id"],
                      "interpreted": interpretation["interpreted"], "unsupported": interpretation["unsupported"]}
        name = clean_name(field(body, "name", str, required=False, default=default_name))
        project_id = store.new_project_id()
        try:
            spec = director.build_blueprint(project_id, name, params, description)
        except ValueError as exc:
            raise ApiError(422, "director.placement_failed", "A playable layout could not be generated for this world: %s" % exc)
        require_valid(spec)
        store.create_project(owner, project_id, name, spec, origin)
        return 201, dict(project_view(owner, project_id), interpretation=interpretation)

    def known_choices(choices: dict) -> dict:
        """Choices sent with a description must be ones the interpreter reads. An unknown key or value is refused,
        not quietly dropped."""
        allowed = {"biome": director.BIOMES, "genre": director.GENRES, "lighting": director.LIGHTING,
                   "template": {t["id"] for t in director.TEMPLATES}}
        for name, value in choices.items():
            if name not in allowed:
                raise ApiError(400, "request.unknown_field", "Unknown choice %s" % name, "/choices/" + str(name)[:40])
            if not isinstance(value, str) or value not in allowed[name]:
                raise ApiError(400, "request.invalid_field", "%s is not a %s Kiln can build. Choose one of: %s"
                               % (str(value)[:40], name, ", ".join(sorted(allowed[name]))), "/choices/" + name)
        return choices

    def create_from_preset(owner: str, body: dict, key: str) -> tuple[int, dict]:
        """New game: validate the choices, run the capability check, compile them into blueprint parameters, read
        the first description next to them, and build the game. A blocked check is refused with its blocking
        choices; nothing is created."""
        if body.get("template_id") is not None or body.get("choices") is not None:
            raise ApiError(400, "request.invalid_field", "Provide a preset on its own: no template and no choices")
        preset = preset_from(body["preset"])
        prompt_text = (field(body, "prompt", str, required=False, default="") or "").strip()
        if len(prompt_text) > 2000:
            raise ApiError(400, "request.invalid_field", "Describe your game in up to 2000 characters", "/prompt")
        try:
            compiled = presets.compile_params(preset)
            wishes = presets.clean_wishes(body.get("wishes", []), compiled["engine"])
        except presets.PresetError as exc:
            if exc.code == "preset.blocked":
                store.record_event(owner, "newgame.blocked", subject=preset["preset_id"],
                                   data={"overall": exc.details["check"]["overall"],
                                         "blocking": ["%s.%s" % (c["dimension"], c["value"]) for c in exc.details["blocking"]]})
            raise ApiError(422 if exc.code != "wishes.invalid" else 400, exc.code, exc.message, details=exc.details)
        stored = settled_origin(owner, preset)
        params = dict(compiled["params"])
        interpretation = None
        if prompt_text:
            interpretation = read_with_preset(prompt_text, compiled)
            params.update(interpretation["params"])
        default_name = stored.get("title") if stored["origin"] == "kiln_gallery" else None
        name = clean_name(field(body, "name", str, required=False, default=default_name or director.default_title(params)))
        description = prompt_text or stored.get("pitch") or presets.summary(stored)
        project_id = store.new_project_id()
        base_seed = int(canonical_hash({"preset": stored, "prompt": prompt_text, "k": key})[:7], 16)
        spec, last_error, attempts = None, "no layout was tried", 0
        for attempt in range(6):                  # a seed can put the goal under water or out of reach: try the next
            attempts = attempt + 1
            try:
                candidate = director.build_blueprint(project_id, name,
                                                    dict(params, seed=(base_seed + attempt * 7919) % 2147483647), description)
            except ValueError as exc:
                last_error = str(exc)
                continue
            diags, _world = full_diagnostics(candidate)
            if not semantic.has_errors(diags):
                spec = candidate
                break
            last_error = next(d["message"] for d in diags if d["severity"] == "error")
        if spec is None:
            raise ApiError(422, "director.placement_failed", "A playable layout could not be generated for these choices: %s" % last_error)
        problems = presets.unmet(spec, compiled)
        if problems:                              # the registry promised something the builder did not deliver
            # A defect in Kiln, not a mistake by the builder: it is logged as an event so that someone looking at
            # api.log (or a diagnostics zip) finds it, and the person is told what to do next.
            event(event="preset.unmet", level="error", problems=problems[:5], request_preset=stored.get("preset_id"))
            raise ApiError(500, "preset.unmet", "Kiln built a game that does not match these choices (%s). This is a fault in Kiln, "
                           "not in your choices. Change one choice and try again, and send a diagnostics report if you can." % problems[0],
                           details={"problems": problems})
        origin = {"kind": "preset", "preset": stored, "registry_version": compiled["check"]["registry_version"],
                  "engine": compiled["engine"], "wishes": wishes, "prompt": prompt_text or None,
                  "provider": interpretation["provider"]["id"] if interpretation else director.PROVIDER["id"],
                  "interpreted": interpretation["interpreted"] if interpretation else [],
                  "unsupported": interpretation["unsupported"] if interpretation else [],
                  "conflicts": interpretation["conflicts"] if interpretation else [], "seed_attempts": attempts}
        store.create_project(owner, project_id, name, spec, origin)
        store.record_event(owner, "newgame.created", project_id, stored["preset_id"],
                           {"origin": stored["origin"], "overall": compiled["check"]["overall"], "registry_version": origin["registry_version"],
                            "wishes": len(wishes), "with_prompt": bool(prompt_text)})
        for wish in wishes:
            store.record_event(owner, "newgame.wish", project_id, "%s.%s" % (wish["dimension"], wish["value"]))
        return 201, dict(project_view(owner, project_id), interpretation=interpretation)

    @app.get("/projects/deleted")
    def list_deleted_projects(request: Request):
        """Projects the builder deleted. They are kept, with every revision and build, and can be brought back."""
        return {"projects": [{"id": p["id"], "name": p["name"], "deleted_at": p["deleted_at"], "current_revision": p["current_revision"]}
                             for p in store.deleted_projects(request.state.owner)]}

    @app.post("/projects/{project_id}/restore")
    def restore_project(project_id: str, request: Request):
        store.restore_project(request.state.owner, project_id)
        return project_view(request.state.owner, project_id)

    @app.get("/projects/{project_id}")
    def get_project(project_id: str, request: Request):
        return project_view(request.state.owner, project_id)

    @app.get("/projects/{project_id}/quests")
    def get_quests(project_id: str, request: Request):
        return quests_view(request.state.owner, project_id)

    @app.put("/projects/{project_id}/quests")
    def put_quests(project_id: str, request: Request):
        """Put this project's setup quests away for good, or bring them back. They never block anything."""
        owner = request.state.owner
        body = body_of(request)
        only(body, "dismissed")
        store.get_project(owner, project_id)
        store.record_event(owner, "quest.dismissed" if field(body, "dismissed", bool) else "quest.restored", project_id)
        return quests_view(owner, project_id)

    @app.get("/profile")
    def get_profile(request: Request):
        """Builder level, badges and counts, worked out from what this computer recorded (see progress.py)."""
        owner = request.state.owner
        out = progress.profile(store.progress_facts(owner), ready_biomes())
        name = dict(SETTINGS_DEFAULTS, **store.get_settings(owner))["display_name"]
        out.update(name=name or "Local builder", named=bool(name),
                   counted_from="Build jobs, launches, revisions and published releases in the local Kiln database. "
                                "Showcase games installed with Kiln are not counted.")
        return out

    @app.patch("/projects/{project_id}")
    def patch_project(project_id: str, request: Request):
        """Rename a game. A game has one title: the project name is the title in its blueprint, so a rename is a new
        revision (it can be undone, and the next build carries the new title)."""
        owner = request.state.owner
        body = body_of(request)
        only(body, "name", "expected_revision")
        name = clean_name(field(body, "name", str))
        current = store.get_revision(owner, project_id)
        expected = field(body, "expected_revision", int, required=False, default=current["revision"])
        if expected != current["revision"]:
            raise Conflict("revision.conflict", "The project changed since revision %d (now %d)" % (expected, current["revision"]),
                           {"expected_revision": expected, "current_revision": current["revision"]})
        if current["spec"]["title"] != name:
            spec = dict(current["spec"], title=name)
            require_valid(dict(spec, id=project_id, revision=current["revision"] + 1))
            store.append_revision(owner, project_id, expected, spec, "Renamed to %s" % name, "rename")
        return project_view(owner, project_id)

    @app.delete("/projects/{project_id}")
    def delete_project(project_id: str, request: Request):
        return store.delete_project(request.state.owner, project_id)

    @app.post("/projects/{project_id}/duplicate")
    def duplicate_project(project_id: str, request: Request):
        owner = request.state.owner
        body = body_of(request)
        only(body, "name", "idempotency_key")
        key = idem_key(request, body)
        req_hash = canonical_hash({"project": project_id, "name": body.get("name")})

        def work() -> tuple[int, dict]:
            source = store.get_project(owner, project_id)
            spec = store.get_revision(owner, project_id)["spec"]
            name = clean_name(field(body, "name", str, required=False, default=(source["name"] + " copy")[:100]))
            new_id = store.new_project_id()
            store.create_project(owner, new_id, name, dict(copy.deepcopy(spec), title=name),
                                 dict(carried(source["origin"]), kind="duplicate", source_project=project_id, source_revision=spec["revision"]))
            return 201, project_view(owner, new_id)
        return once(owner, "project.duplicate", key, req_hash, work)

    @app.get("/projects/{project_id}/revisions")
    def list_revisions(project_id: str, request: Request):
        owner = request.state.owner
        return {"revisions": store.list_revisions(owner, project_id), "history": store.history_state(owner, project_id),
                "current_revision": store.get_project(owner, project_id)["current_revision"]}

    @app.get("/projects/{project_id}/revisions/{revision}")
    def get_revision(project_id: str, revision: int, request: Request):
        return store.get_revision(request.state.owner, project_id, bounded_revision(revision))

    def mutate(owner: str, project_id: str, scope: str, key: str, req_hash: str, expected: int, build):
        """Shared path for every mutation: idempotency replay -> build new spec -> validate -> append revision."""
        replay = store.idempotent_get(owner, scope + ":" + project_id, key, req_hash)
        if replay:
            return _json(replay[0], dict(replay[1], replayed=True))
        current = store.get_revision(owner, project_id)
        if expected != current["revision"]:
            raise Conflict("revision.conflict", "The project changed since revision %d (now %d)" % (expected, current["revision"]),
                           {"expected_revision": expected, "current_revision": current["revision"]})
        new_spec, summary, kind, content_from = build(current)
        diags: list[dict] = []
        if new_spec is not None:
            diags = require_valid(dict(new_spec, id=project_id, revision=current["revision"] + 1))
        def respond(rev: dict) -> dict:
            return {"revision": rev["revision"], "summary": rev["summary"], "kind": rev["kind"], "spec": rev["spec"],
                    "diagnostics": diags, "history": store.history_state(owner, project_id)}
        # The replay record is written in the revision's own transaction (API-4).
        rev = store.append_revision(owner, project_id, expected, new_spec or {}, summary, kind, content_from,
                                    remember=(scope + ":" + project_id, key, req_hash, respond))
        return respond(rev)

    @app.post("/projects/{project_id}/commands")
    def post_command(project_id: str, request: Request):
        owner = request.state.owner
        command = body_of(request)
        store.get_project(owner, project_id)        # ownership before anything else
        try:
            commands.validate_command(command)
        except commands.CommandError as exc:
            raise ApiError(400, exc.code, exc.message, exc.path, {"diagnostics": exc.diagnostics})
        if command["project_id"] != project_id:
            raise ApiError(403, "forbidden.project", "The command targets a different project")

        def build(current: dict):
            if command["command"] == "revision.restore":
                target = bounded_revision(command["parameters"]["revision"])
                store.get_revision(owner, project_id, target)
                return None, commands.summarise(command), "restore", target
            try:
                changed = commands.apply(current["spec"], command)
                return changed, commands.describe_change(current["spec"], changed, command), "edit", None
            except commands.CommandError as exc:
                raise ApiError(422, exc.code, exc.message, exc.path)

        return mutate(owner, project_id, "command", command["idempotency_key"],
                      canonical_hash({k: v for k, v in command.items() if k != "idempotency_key"}), command["expected_revision"], build)

    @app.post("/projects/{project_id}/blueprint")
    def post_blueprint(project_id: str, request: Request):
        owner = request.state.owner
        body = body_of(request)
        only(body, "expected_revision", "spec", "idempotency_key")
        key = idem_key(request, body)
        expected = field(body, "expected_revision", int)
        spec = field(body, "spec", dict)
        store.get_project(owner, project_id)
        candidate = dict(spec, id=project_id, revision=expected + 1)
        errs = schema_errors("game", candidate)
        if errs:
            raise ApiError(422, "validation.schema", errs[0]["message"], errs[0]["path"], {"diagnostics": errs})
        return mutate(owner, project_id, "blueprint", key, canonical_hash({"spec": spec, "expected": expected}), expected,
                      lambda _cur: (candidate, "Updated blueprint", "edit", None))

    @app.post("/projects/{project_id}/undo")
    def undo(project_id: str, request: Request):
        return _history(project_id, request, "undo")

    @app.post("/projects/{project_id}/redo")
    def redo(project_id: str, request: Request):
        return _history(project_id, request, "redo")

    def _history(project_id: str, request: Request, kind: str):
        owner = request.state.owner
        body = body_of(request)
        only(body, "expected_revision", "idempotency_key")
        key = idem_key(request, body)
        expected = field(body, "expected_revision", int)
        store.get_project(owner, project_id)
        return mutate(owner, project_id, kind, key, canonical_hash({"expected": expected}), expected,
                      lambda _cur: (None, kind, kind, None))

    @app.post("/projects/{project_id}/validate")
    def validate_project(project_id: str, request: Request):
        owner = request.state.owner
        rev = store.get_revision(owner, project_id)
        diags, world = full_diagnostics(rev["spec"])
        return {"revision": rev["revision"], "releasable": not semantic.has_errors(diags), "diagnostics": diags,
                "errors": sum(1 for d in diags if d["severity"] == "error"),
                "warnings": sum(1 for d in diags if d["severity"] == "warning"),
                "world_sha256": world.world_sha256 if world else None,
                "checks": ["schema", "references", "module dependencies", "rules", "resource supply", "spawn safety", "reachability"]}

    @app.get("/projects/{project_id}/world/preview")
    def world_preview(project_id: str, request: Request):
        rev = store.get_revision(request.state.owner, project_id)
        world = generate_cached(rev["spec"]["world"])
        preview = world.preview()
        preview["entities"] = [{"id": e["id"], "kind": e["kind"], "asset_id": e["asset_id"], "x": e["position"][0], "z": e["position"][2],
                                "reachable": world.is_reachable(e["position"][0], e["position"][2], 3.0)} for e in rev["spec"]["entities"]]
        preview["revision"] = rev["revision"]
        return preview

    @app.post("/world/preview")
    def world_preview_config(request: Request):
        body = body_of(request)
        only(body, "world")
        cfg = field(body, "world", dict)
        errs = schema_errors("world", cfg)
        if errs:
            raise ApiError(422, "validation.schema", errs[0]["message"], errs[0]["path"], {"diagnostics": errs})
        if cfg["generator_version"] != GENERATOR_VERSION or cfg["catalogue_version"] != CATALOGUE_VERSION:
            raise ApiError(422, "version.generator", "Unsupported generator or catalogue version")
        return generate_cached(cfg).preview()

    @app.post("/projects/{project_id}/world")
    def configure_world(project_id: str, request: Request):
        """World Studio apply. If the new terrain leaves authored objects under water, inside structures or
        unreachable, they are re-placed (same distance from spawn) and the response says so."""
        owner = request.state.owner
        body = body_of(request)
        only(body, "expected_revision", "world", "idempotency_key")
        key = idem_key(request, body)
        expected = field(body, "expected_revision", int)
        cfg = field(body, "world", dict)
        store.get_project(owner, project_id)
        errs = schema_errors("world", cfg)
        if errs:
            raise ApiError(422, "validation.schema", errs[0]["message"], errs[0]["path"], {"diagnostics": errs})
        info = {"relayout": False}

        def build(current: dict):
            # The same engine function Kiln Director's world edits use; the result is validated again by mutate().
            try:
                candidate, info["relayout"] = director.change_world(current["spec"], cfg)
            except ValueError as exc:
                raise ApiError(422, "director.placement_failed", "This world has no room for the game's objects: %s" % exc)
            return candidate, "Updated world settings" + (" and re-placed objects" if info["relayout"] else ""), "edit", None

        result = mutate(owner, project_id, "world", key, canonical_hash({"world": cfg, "expected": expected}), expected, build)
        if isinstance(result, dict):
            result["relayout"] = info["relayout"]
        return result

    @app.post("/projects/{project_id}/director/apply")
    def apply_director(project_id: str, request: Request):
        """A Director proposal is applied as one change: every command or none, one revision, one undo (ENG-4, WEB-5).
        It is checked as a whole first, exactly as the dry run checked it."""
        owner = request.state.owner
        body = body_of(request)
        only(body, "commands", "expected_revision", "idempotency_key")
        key = field(body, "idempotency_key", str)
        expected = field(body, "expected_revision", int)
        listed = body.get("commands")
        if not isinstance(listed, list) or not 1 <= len(listed) <= 20:
            raise ApiError(400, "request.invalid_field", "Send 1 to 20 commands", "/commands")
        store.get_project(owner, project_id)
        batch = []
        for i, cmd in enumerate(listed):
            if not isinstance(cmd, dict) or set(cmd) - {"command", "parameters"}:
                raise ApiError(400, "request.invalid_field", "Each command has only a command name and its parameters", "/commands/%d" % i)
            full = {"command": cmd.get("command"), "command_version": 1, "project_id": project_id, "expected_revision": expected,
                    "idempotency_key": key, "parameters": cmd.get("parameters")}
            try:
                commands.validate_command(full)
            except commands.CommandError as exc:
                raise ApiError(400, exc.code, exc.message, "/commands/%d%s" % (i, exc.path), {"diagnostics": exc.diagnostics})
            if full["command"] == "revision.restore":
                raise ApiError(400, "request.invalid_field", "A restore is not part of a Director change", "/commands/%d" % i)
            batch.append(full)

        def build(current: dict):
            spec = current["spec"]
            try:
                for full in batch:
                    spec = commands.apply(spec, full)
            except commands.CommandError as exc:
                raise ApiError(422, exc.code, exc.message, exc.path)
            return spec, commands.describe_change(current["spec"], spec, batch[-1]) if len(batch) == 1 \
                else "; ".join(commands.summarise(c) for c in batch), "edit", None

        return mutate(owner, project_id, "director", key, canonical_hash({"commands": listed, "expected_revision": expected}), expected, build)

    @app.post("/projects/{project_id}/director")
    def project_director(project_id: str, request: Request):
        owner = request.state.owner
        body = body_of(request)
        only(body, "text")
        text = field(body, "text", str)
        if not (1 <= len(text.strip()) <= 500):
            raise ApiError(400, "request.invalid_field", "Describe one change in 1 to 500 characters", "/text")
        rev = store.get_revision(owner, project_id)
        proposal = director.propose_edit(rev["spec"], text)
        proposal["revision"] = rev["revision"]
        if proposal["status"] == "proposal":
            # Dry-run so the creator sees a blocked change before approving it. Nothing is stored here.
            spec = rev["spec"]
            try:
                for cmd in proposal["commands"]:
                    spec = commands.apply(spec, cmd)
                diags, _ = full_diagnostics(spec)
                proposal["blocked"] = [d for d in diags if d["severity"] == "error"]
                # The New game choices are constraints: a change that departs from one is named, with the status of
                # what it changes to, so it is never a silent change.
                made_from = new_game_of(store.get_project(owner, project_id)["origin"])
                if made_from["preset"] is not None:
                    before = presets.drift(rev["spec"], made_from["preset"])
                    proposal["preset_changes"] = [d for d in presets.drift(spec, made_from["preset"]) if d not in before]
            except commands.CommandError as exc:
                proposal["blocked"] = [{"code": exc.code, "message": exc.message, "path": exc.path, "severity": "error"}]
        return proposal

    # ---- jobs ---------------------------------------------------------------------------------------------
    @app.post("/projects/{project_id}/jobs")
    def create_job(project_id: str, request: Request):
        owner = request.state.owner
        body = body_of(request)
        only(body, "expected_revision", "idempotency_key", "rebuild")
        key = idem_key(request, body)
        expected = field(body, "expected_revision", int)
        rebuild = field(body, "rebuild", bool, required=False, default=False)
        project = store.get_project(owner, project_id)
        if project["current_revision"] != expected:
            raise Conflict("revision.conflict", "The project changed since revision %d (now %d)" % (expected, project["current_revision"]),
                           {"expected_revision": expected, "current_revision": project["current_revision"]})
        existing = next((j for j in store.list_jobs(owner, project_id) if j["idempotency_key"] == key), None)
        if existing is None:
            # One build per revision. A build of this revision that is still going is returned as it is (store.create_job
            # decides that, with the limit below, in one transaction). A revision whose content is already built (and
            # checked, where a check can run) is not built again unless the request says rebuild: the finished job is
            # returned. Either way nothing new is queued or counted.
            build = None if rebuild else store.build_for(owner, project_id, expected)
            # A game declares the lowest runtime it needs (semantic.required_runtime), so the question is whether the
            # installed runtime accepts the build, not whether the two numbers are equal.
            if build is not None and compiler.runtime_accepts(build["runtime_version"]) and \
                    (settings.data_dir / "releases" / build["manifest_hash"]).is_dir() and \
                    (build["runtime_validated"] or not bridge.available() or not settings.game_check_enabled):
                done = store.job_for_release(owner, build["id"])
                if done is not None:
                    return _json(200, dict(done, reused="built"))
        try:
            job, created = store.create_job(owner, project_id, expected, key, MAX_UNFINISHED_PER_OWNER)
        except Busy as exc:
            raise ApiError(429, exc.code, exc.message)
        if created:
            runner.enqueue(job["id"], owner)
        return _json(202 if created else 200, job)

    @app.get("/jobs/{job_id}")
    def get_job(job_id: str, request: Request):
        return store.get_job(request.state.owner, job_id)

    @app.post("/jobs/{job_id}/cancel")
    def cancel_job(job_id: str, request: Request):
        # Cancelling is the same however many times it is asked, so no idempotency key is needed (one is accepted).
        body_of(request)
        return store.request_cancel(request.state.owner, job_id)

    @app.get("/jobs")
    def list_jobs(request: Request, project_id: str | None = None, limit: int = 100):
        if not (1 <= limit <= 500):
            raise ApiError(400, "request.invalid_field", "limit must be 1 to 500", "/limit")
        return {"jobs": store.list_jobs(request.state.owner, project_id, limit), "provider": director.PROVIDER,
                "billing": "disabled", "total_cost": 0}

    # ---- assets -------------------------------------------------------------------------------------------
    @app.get("/assets")
    def list_assets(q: str = "", category: str = ""):
        needle = q.strip().lower()[:100]
        out = []
        for asset_id, a in catalogue.assets().items():
            hay = " ".join([asset_id, a["record"]["name"], a["category"], *a["tags"]]).lower()
            if (needle and needle not in hay) or (category and a["category"] != category):
                continue
            out.append(dict(a["record"], category=a["category"], kinds=a["kinds"], tags=a["tags"], prefab=a["prefab"]))
        return {"assets": out, "total": len(catalogue.assets()), "catalogue_version": CATALOGUE_VERSION,
                "provenance": catalogue.provenance(), "categories": sorted({a["category"] for a in catalogue.assets().values()})}

    @app.post("/assets/import")
    def import_asset():
        raise ApiError(501, "import.unavailable", "External asset import is disabled in this pre-alpha: isolated validation of untrusted files is not implemented.")

    # ---- releases, discover, library ----------------------------------------------------------------------
    @app.get("/releases")
    def list_releases(request: Request, q: str = "", genre: str = "", biome: str = ""):
        owner = request.state.owner
        lib = {e["release_id"]: e for e in store.library(owner)}
        needle = q.strip().lower()[:100]
        all_listed = store.list_releases(owner, listed_only=True)
        out = []
        for r in all_listed:
            s = r["summary"]
            hay = " ".join([s["title"], s["genre"], s["biome"], s["description"], *[o["label"] for o in s["objectives"]]]).lower()
            if (needle and needle not in hay) or (genre and s["genre"] != genre) or (biome and s["biome"] != biome):
                continue
            out.append(release_view(owner, r, lib))
        return {"releases": out, "total": len(all_listed)}

    @app.get("/projects/{project_id}/builds")
    def list_builds(project_id: str, request: Request):
        owner = request.state.owner
        store.get_project(owner, project_id)
        return {"builds": [release_view(owner, r) for r in store.list_releases(owner, listed_only=False, project_id=project_id)]}

    @app.post("/projects/{project_id}/releases")
    def publish_release(project_id: str, request: Request):
        owner = request.state.owner
        body = body_of(request)
        only(body, "revision", "confirm", "idempotency_key")
        key = idem_key(request, body)
        if field(body, "confirm", bool) is not True:
            raise ApiError(400, "release.confirmation_required", "Publishing a local release needs explicit confirmation")
        project = store.get_project(owner, project_id)
        revision = bounded_revision(field(body, "revision", int, required=False, default=project["current_revision"]))
        build = store.build_for(owner, project_id, revision)
        if build is None:
            raise Conflict("release.build_required", "Revision %d has not been built yet. Fire it first." % revision,
                           {"revision": revision})

        def work() -> tuple[int, dict]:
            # One listed version per game: publishing a revision replaces whichever revision was listed before, in one
            # transaction. Older builds are immutable and stay installed; they are only removed from Discover.
            release, replaced = store.publish_release(owner, project_id, build["id"])
            return 200, dict(release_view(owner, release), replaced=replaced)
        return once(owner, "release.publish", key, canonical_hash({"project": project_id, "release": build["id"]}), work)

    @app.get("/releases/{release_id}")
    def get_release(release_id: str, request: Request):
        owner = request.state.owner
        release = store.get_release(owner, release_id)
        view = release_view(owner, release)
        try:
            path = bridge.package_dir("releases", release["manifest_hash"])
            manifest = compiler.read_package_json(path, "game.json")
            view["installed"] = True
            view["controls"] = ["WASD move", "Shift sprint", "Space jump", "Ctrl crouch", "E interact", "Esc pause"] + \
                (["Tab inventory"] if any(m["id"] == "inventory" for m in manifest["modules"]) else []) + \
                (["Left click attack"] if any(m["id"] == "combat" for m in manifest["modules"]) else [])
            view["files"] = len(compiler.ALLOWED_FILES) + 1
        except (BridgeError, compiler.PackageError, OSError):
            view["installed"] = False
        view["remix_allowed"] = True     # every asset is project-original with the 'remix' use
        return view

    @app.delete("/releases/{release_id}")
    def unlist_release(release_id: str, request: Request):
        owner = request.state.owner
        release = store.set_release_flags(owner, release_id, listed=False)
        return {"unlisted": release["id"], "package_retained": True, "saves_retained": True}

    @app.get("/releases/{release_id}/capture")
    def release_capture(release_id: str, request: Request):
        release = store.get_release(request.state.owner, release_id)
        path = settings.data_dir / "captures" / (release["manifest_hash"] + ".png")
        if not release["capture"] or not path.is_file():
            raise ApiError(404, "capture.missing", "No runtime screenshot exists for this release")
        return Response(path.read_bytes(), media_type="image/png")

    @app.post("/releases/{release_id}/remix")
    def remix_release(release_id: str, request: Request):
        owner = request.state.owner
        body = body_of(request)
        only(body, "name", "idempotency_key")
        key = idem_key(request, body)
        release = store.get_release(owner, release_id)
        req_hash = canonical_hash({"release": release_id, "name": body.get("name")})

        def work() -> tuple[int, dict]:
            path = bridge.package_dir("releases", release["manifest_hash"])
            compiler.verify_package(path)
            spec = compiler.read_package_json(path, "game.json")
            name = clean_name(field(body, "name", str, required=False, default=(spec["title"] + " remix")[:100]))
            new_id = store.new_project_id()
            store.create_project(owner, new_id, name, dict(spec, title=name),
                                 dict(carried(store.project_origin(owner, release["project_id"])), kind="remix", source_release=release_id))
            return 201, project_view(owner, new_id)
        return once(owner, "release.remix", key, req_hash, work)

    # ---- export to a folder ---------------------------------------------------------------------------------
    def player_check(player_exe, package) -> dict:
        """Start the copied player headless on the copied package (validate mode) and return its result document."""
        result_path = settings.data_dir / "tmp" / ("export-check-%s.json" % uuid.uuid4().hex[:12])
        argv = [str(player_exe), "--headless", "--", "--mode=validate", "--package=" + str(package),
                "--result=" + result_path.as_posix()]
        try:
            run = bridge._run_bounded(argv, exporter.CHECK_TIMEOUT_S)
            if run["timed_out"] or not result_path.is_file():
                return {"ok": False, "error_code": "export.check_no_result",
                        "error_message": "The player did not report a result within %d seconds." % exporter.CHECK_TIMEOUT_S}
            return json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return {"ok": False, "error_code": "export.check_failed", "error_message": "The player could not be started (%s)." % type(exc).__name__}
        finally:
            result_path.unlink(missing_ok=True)

    def player_licence(player_exe, out_file) -> bool:
        """Ask the copied player to write the engine's own licence text and third-party notices to `out_file`."""
        argv = [str(player_exe), "--headless", "--", "--mode=licences", "--out=" + str(out_file)]
        try:
            run = bridge._run_bounded(argv, 60.0)
        except OSError:
            return False
        return not run["timed_out"] and run["returncode"] == 0

    @app.post("/releases/{release_id}/export")
    def export_release(release_id: str, request: Request):
        """Write a folder with the Windows player, this release's data package, a start file and the notices."""
        owner = request.state.owner
        idem = idem_key(request, body_of(request))
        release = store.get_release(owner, release_id)
        req_hash = canonical_hash({"export": release_id})

        def work() -> tuple[int, dict]:
            try:
                package = bridge.package_dir("releases", release["manifest_hash"])
                title = compiler.read_package_json(package, "game.json")["title"]
            except (BridgeError, compiler.PackageError, OSError):
                raise ApiError(409, "release.not_installed", "This release's package is not on this computer, so it cannot be exported.")
            try:
                done = exporter.export_game(exports_dir=settings.exports_dir, player_dir=settings.player_dir, package_dir=package,
                                            release=release, title=title, owner=owner, notices=settings.notices_file,
                                            check=player_check if settings.export_check else None,
                                            licences=settings.licences_dir,
                                            engine_licence=player_licence if settings.export_check else None)
            except exporter.ExportError as exc:
                raise ApiError(exc.status, exc.code, exc.message)
            event(event="export.written", release_id=release_id, bytes=done["bytes"], files=done["files"], checked=done["player_checked"])
            return 201, {k: v for k, v in done.items() if k != "owner"}
        return once(owner, "release.export", idem, req_hash, work)

    @app.get("/exports")
    def get_exports(request: Request):
        found = exporter.list_exports(settings.exports_dir, request.state.owner)
        return {"exports": [{k: v for k, v in e.items() if k != "owner"} for e in found], "folder": str(settings.exports_dir),
                "player_built": all((settings.player_dir / name).is_file() for name in exporter.PLAYER_FILES)}

    @app.post("/releases/{release_id}/launch")
    def launch_release(release_id: str, request: Request):
        owner = request.state.owner
        idem = idem_key(request, body_of(request))
        release = store.get_release(owner, release_id)
        req_hash = canonical_hash({"release": release_id})

        def work() -> tuple[int, dict]:
            if not compiler.runtime_accepts(release["runtime_version"]):
                raise ApiError(409, "release.incompatible", "This release needs runtime %s; installed runtime is %s"
                               % (release["runtime_version"], RUNTIME_VERSION))
            path = bridge.package_dir("releases", release["manifest_hash"])
            try:
                compiler.verify_package(path)       # verify before handing anything to the runtime (it verifies again)
            except compiler.PackageError as exc:
                raise ApiError(409, exc.code, "The installed package failed verification: %s" % exc)
            prefs = dict(SETTINGS_DEFAULTS, **store.get_settings(owner))
            return 202, bridge.launch(owner, "play", path, ["--mode=play", "--save-dir=" + bridge.save_dir(release["project_id"], owner, release["manifest_hash"]).as_posix(),
                                                            "--quality=" + prefs["graphics_quality"],
                                                            "--window=" + prefs["window_mode"]], release_id=release_id)
        return once(owner, "launch", idem, req_hash, work)

    @app.get("/launches/{launch_id}")
    def get_launch(launch_id: str, request: Request):
        launch = store.get_launch(request.state.owner, launch_id)
        return dict(launch, output=bridge.output(launch_id)[-40:])

    @app.post("/launches/{launch_id}/stop")
    def stop_launch(launch_id: str, request: Request):
        launch = store.get_launch(request.state.owner, launch_id)
        return {"id": launch["id"], "stopping": bridge.stop(launch_id)}

    @app.post("/projects/{project_id}/playtest")
    def playtest(project_id: str, request: Request):
        owner = request.state.owner
        key = idem_key(request, body_of(request))

        def work() -> tuple[int, dict]:
            _rev, path, _hash = draft_package(owner, project_id)
            prefs = dict(SETTINGS_DEFAULTS, **store.get_settings(owner))
            return 202, bridge.launch(owner, "playtest", path, ["--mode=playtest", "--quality=" + prefs["graphics_quality"],
                                                                "--window=" + prefs["window_mode"]], project_id=project_id)
        return once(owner, "launch.playtest", key, canonical_hash({"project": project_id}), work)

    @app.post("/projects/{project_id}/editor")
    def open_editor(project_id: str, request: Request):
        owner = request.state.owner
        key = idem_key(request, body_of(request))

        def work() -> tuple[int, dict]:
            _rev, path, _hash = draft_package(owner, project_id)
            return 202, bridge.launch(owner, "editor", path, ["--mode=edit", "--project=" + project_id,
                                                              "--api=http://127.0.0.1:%d" % settings.port,
                                                              "--drafts=" + (settings.data_dir / "drafts").as_posix()],
                                      project_id=project_id, with_token=True)
        return once(owner, "launch.editor", key, canonical_hash({"project": project_id}), work)

    @app.post("/studio/new-game")
    def open_new_game(request: Request):
        """Opens New game in Kiln Studio: the same registry and presets as the web app, read back through this API."""
        owner = request.state.owner
        key = idem_key(request, body_of(request))

        def work() -> tuple[int, dict]:
            return 202, bridge.launch(owner, "newgame", None, ["--mode=newgame", "--api=http://127.0.0.1:%d" % settings.port,
                                                               "--drafts=" + (settings.data_dir / "drafts").as_posix()],
                                      with_token=True)
        return once(owner, "launch.newgame", key, canonical_hash({"studio": "newgame"}), work)

    @app.post("/projects/{project_id}/draft")
    def compile_draft(project_id: str, request: Request):
        """Used by the native studio after an edit: compiles the current revision and returns its package reference."""
        owner = request.state.owner
        rev, _path, manifest_hash = draft_package(owner, project_id)
        return {"revision": rev["revision"], "package_ref": manifest_hash}

    @app.get("/library")
    def get_library(request: Request):
        owner = request.state.owner
        out = []
        for entry in store.library(owner):
            try:
                release = store.get_release(owner, entry["release_id"])
            except NotFound:
                continue
            installed = (settings.data_dir / "releases" / release["manifest_hash"]).is_dir()
            out.append(dict(release_view(owner, release, {entry["release_id"]: entry}), added_at=entry["added_at"], installed=installed))
        return {"entries": out}

    @app.put("/library/{release_id}")
    def put_library(release_id: str, request: Request):
        return store.library_put(request.state.owner, release_id)

    @app.delete("/library/{release_id}")
    def delete_library(release_id: str, request: Request):
        if not store.library_remove(request.state.owner, release_id):
            raise NotFound("library entry")
        return {"removed": release_id}

    # ---- settings -------------------------------------------------------------------------------------------
    @app.get("/settings")
    def get_settings(request: Request):
        return {"settings": dict(SETTINGS_DEFAULTS, **store.get_settings(request.state.owner)),
                "options": {k: list(v) for k, v in SETTINGS_SCHEMA.items()},
                "shortcut_defaults": dict(SHORTCUT_DEFAULTS), "shortcut_reserved": list(SHORTCUT_RESERVED)}

    @app.put("/settings")
    def put_settings(request: Request):
        body = body_of(request)
        for key, value in body.items():
            if key not in SETTINGS_DEFAULTS:
                raise ApiError(400, "request.unknown_field", "Unknown setting %s" % key, "/" + key)
            problem = setting_error(key, value)
            if problem:
                raise ApiError(422, "settings.invalid", "Setting %s %s" % (key, problem), "/" + key)
        return {"settings": dict(SETTINGS_DEFAULTS, **store.put_settings(request.state.owner, body))}

    @app.delete("/settings")
    def reset_settings(request: Request):
        store.reset_settings(request.state.owner)
        return {"settings": dict(SETTINGS_DEFAULTS)}

    return app
