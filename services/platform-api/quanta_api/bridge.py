"""Safe local bridge to the Godot runtime.

Only the configured Godot executable is ever started, always with an argument array (never a shell),
a fixed project path and a package directory that was resolved from the database and verified to live
inside the data directory. Output is bounded and tokens are redacted before anything is stored.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Callable

from .config import Settings
from .store import Store, now

MAX_OUTPUT_LINES = 200
MAX_LINE_CHARS = 500
_HEX64 = re.compile(r"^[a-f0-9]{64}$")
# What a runtime process may inherit from the API's environment: what Windows, the graphics driver and Godot need to
# start and find the player's own folders, and nothing else. Provider keys and anything else in the API's
# environment never reach a game window.
ENV_ALLOWED = {"SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "TEMP", "TMP", "USERPROFILE", "USERNAME",
               "USERDOMAIN", "COMPUTERNAME", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES",
               "PROGRAMFILES(X86)", "COMMONPROGRAMFILES", "PUBLIC", "OS", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
               "HOME", "USER", "LANG", "LC_ALL", "DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS"}
ENV_ALLOWED_PREFIXES = ("XDG_", "VK_", "MESA_", "LIBGL_", "__GL", "__NV", "DRI_")


def _job_object(proc: subprocess.Popen):
    """Windows: put a child in a job object that is killed as a whole, so ending a headless run also ends the real
    Godot process behind the console wrapper, and nothing outlives the API if it is killed. Returns the handle, or
    None where job objects do not exist or the call fails (the caller then kills the one process it has)."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        job = k32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = Extended()
        info.BasicLimitInformation.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) or \
                not k32.AssignProcessToJobObject(job, int(proc._handle)):       # type: ignore[attr-defined]
            k32.CloseHandle(job)
            return None
        return job
    except (OSError, AttributeError, ImportError, ValueError):
        return None


def _end_job(job, kill: bool) -> None:
    if job is None:
        return
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        if kill:
            k32.TerminateJobObject(job, 1)
        k32.CloseHandle(job)
    except (OSError, AttributeError, ImportError):
        pass


class BridgeError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


class RuntimeBridge:
    def __init__(self, settings: Settings, store: Store, log: Callable[..., None] | None = None):
        self.settings = settings
        self.store = store
        self.log = log or (lambda **_fields: None)
        self._lock = threading.Lock()
        self._launch_lock = threading.Lock()     # the "is a window open?" check and the start are one step (API-14)
        self._procs: dict[str, subprocess.Popen] = {}      # launch id -> process (only processes we started)
        self._output: dict[str, list[str]] = {}
        self._threads: list[threading.Thread] = []
        self._stopped: set[str] = set()                     # launches the user stopped from Kiln

    def available(self) -> bool:
        return self.settings.runtime_available()

    # ---- path safety ------------------------------------------------------------------------------
    def package_dir(self, root_name: str, manifest_hash: str) -> Path:
        """Resolve <data>/<releases|drafts>/<sha256> and prove it stays inside that root."""
        if root_name not in ("releases", "drafts") or not _HEX64.match(manifest_hash):
            raise BridgeError("package.reference", "Invalid package reference")
        root = (self.settings.data_dir / root_name).resolve()
        path = (root / manifest_hash).resolve()
        if path.parent != root or not path.is_dir() or path.is_symlink():
            raise BridgeError("package.missing", "Package is not available on this machine")
        return path

    def save_dir(self, project_id: str, owner: str, manifest_hash: str | None = None) -> Path:
        """One save folder per game and player (improvement plan 3.7), so a save survives publishing a new version:
        the runtime carries progress over from an earlier release of the same game. A save kept under the package
        hash by earlier builds is copied over the first time (the old folder is left as it was)."""
        if not re.match(r"^[a-z0-9][a-z0-9-]{0,63}$", project_id) or not re.match(r"^[a-z0-9-]{1,40}$", owner) \
                or (manifest_hash is not None and not _HEX64.match(manifest_hash)):
            raise BridgeError("package.reference", "Invalid save reference")
        path = self.settings.data_dir / "saves" / "games" / project_id / owner
        path.mkdir(parents=True, exist_ok=True)
        legacy = self.settings.data_dir / "saves" / manifest_hash / owner if manifest_hash else None
        if legacy is not None and legacy.is_dir() and not any((path / n).exists() for n in ("save.json", "save.json.bak")):
            for name in ("save.json", "save.json.bak"):
                if (legacy / name).is_file() and not (legacy / name).is_symlink():
                    shutil.copyfile(legacy / name, path / name)
        return path

    # ---- process helpers ----------------------------------------------------------------------------
    def _redact(self, line: str) -> str:
        for token in self.settings.tokens:
            line = line.replace(token, "[redacted]")
        return line[:MAX_LINE_CHARS]

    def _env(self, with_token: bool, owner: str | None = None) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items()
               if k.upper() in ENV_ALLOWED or k.upper().startswith(ENV_ALLOWED_PREFIXES)}
        if with_token:
            # The window acts for the owner who opened it, never for whichever token happens to be listed first (API-7).
            env["QUANTA_TOKEN"] = next((t for t, o in self.settings.tokens.items() if o == owner), None) or \
                next(iter(self.settings.tokens))
            if owner is not None and self.settings.tokens.get(env["QUANTA_TOKEN"]) != owner:
                raise BridgeError("launch.owner", "No API token belongs to this owner, so an editor window cannot act for it")
        return env

    def _run_bounded(self, argv: list[str], timeout_s: float, cancel: Callable[[], bool] | None = None) -> dict:
        """Run one non-interactive process to the end, or stop it (and everything it started) when the time is up
        or `cancel` says so. What it printed before being stopped is kept."""
        proc = subprocess.Popen(argv, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=self._env(False), cwd=str(self.settings.data_dir), text=True, encoding="utf-8", errors="replace")
        job = _job_object(proc)
        deadline = time.monotonic() + timeout_s
        timed_out = cancelled = False
        text = ""
        try:
            while True:
                try:
                    text, _ = proc.communicate(timeout=0.25)
                    break
                except subprocess.TimeoutExpired:
                    if cancel is not None and cancel():
                        cancelled = True
                    elif time.monotonic() >= deadline:
                        timed_out = True
                    else:
                        continue
                    _end_job(job, kill=True)
                    job = None
                    proc.kill()
                    try:
                        text, _ = proc.communicate(timeout=10)
                    except subprocess.TimeoutExpired:
                        text = ""
                    break
        finally:
            _end_job(job, kill=False)
        lines = [self._redact(line) for line in (text or "").splitlines()[-MAX_OUTPUT_LINES:]]
        return {"returncode": None if (timed_out or cancelled) else proc.returncode, "output": lines,
                "timed_out": timed_out, "cancelled": cancelled}

    def _argv(self, exe: Path, engine_args: list[str], user_args: list[str]) -> list[str]:
        return [str(exe), *engine_args, "--path", str(self.settings.runtime_project), "--", *user_args]

    def run_headless(self, mode: str, package: Path, timeout_s: float, extra: list[str] | None = None,
                     cancel: Callable[[], bool] | None = None) -> dict:
        """Run a non-interactive runtime mode (validate/test/unit) and return its result document."""
        if not self.available():
            raise BridgeError("runtime.unavailable", "The Godot runtime is not installed. Run scripts/setup.ps1.")
        result_path = self.settings.data_dir / "tmp" / ("result-%s.json" % uuid.uuid4().hex)
        argv = self._argv(self.settings.godot_console_exe, ["--headless", "--fixed-fps", "60"],
                          ["--mode=" + mode, "--package=" + package.as_posix(), "--result=" + result_path.as_posix(), *(extra or [])])
        started = time.perf_counter()
        try:
            run = self._run_bounded(argv, timeout_s, cancel)
            result = None
            if not (run["timed_out"] or run["cancelled"]) and result_path.is_file():
                try:
                    result = json.loads(result_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    result = None
            self.log(event="runtime.headless", mode=mode, package=package.name[:12], returncode=run["returncode"],
                     timed_out=run["timed_out"], cancelled=run["cancelled"], ms=int((time.perf_counter() - started) * 1000))
            return dict(run, result=result)
        finally:
            result_path.unlink(missing_ok=True)

    def capture(self, package: Path, out_png: Path, timeout_s: float = 60.0, extra: list[str] | None = None) -> dict:
        """Render an actual runtime screenshot of a package (needs a display and GPU)."""
        if not self.available():
            raise BridgeError("runtime.unavailable", "The Godot runtime is not installed")
        result_path = self.settings.data_dir / "tmp" / ("capture-%s.json" % uuid.uuid4().hex)
        argv = self._argv(self.settings.godot_console_exe, ["--resolution", "1280x720", "--position", "40,40"],
                          ["--mode=capture", "--package=" + package.as_posix(), "--out=" + out_png.as_posix(),
                           "--result=" + result_path.as_posix(), *(extra or [])])
        try:
            run = self._run_bounded(argv, timeout_s)
            result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else {}
            ok = run["returncode"] == 0 and out_png.is_file()
            self.log(event="runtime.capture", package=package.name[:12], ok=ok, timed_out=run["timed_out"])
            return {"ok": ok, "result": result}
        except json.JSONDecodeError:
            return {"ok": False, "result": {}}
        finally:
            result_path.unlink(missing_ok=True)

    # ---- interactive sessions -----------------------------------------------------------------------
    def active_launch(self) -> str | None:
        with self._lock:
            for launch_id, proc in self._procs.items():
                if proc.poll() is None:
                    return launch_id
        return None

    def launch_argv(self, kind: str, package: Path | None, user_args: list[str]) -> list[str]:
        """The command line for one runtime window. Playing a release uses the exported Windows player when the
        launcher asked for it (QUANTA_PLAYER=export) and it exists: the same program an exported game folder holds.
        Everything else (editing, New game, playtests) runs the project with the Godot executable."""
        args = [*(["--package=" + package.as_posix()] if package is not None else []), *user_args]
        player = self.settings.play_exe
        if kind == "play" and player is not None and player.is_file():
            return [str(player), "--", *args]
        return self._argv(self.settings.godot_exe, [], args)

    def launch(self, owner: str, kind: str, package: Path | None, user_args: list[str], release_id: str | None = None,
               project_id: str | None = None, with_token: bool = False) -> dict:
        """Starts one runtime window. `package` is None only for New game in Kiln Studio, which has no game yet."""
        if not self.available():
            raise BridgeError("runtime.unavailable", "The Godot runtime is not installed. Run scripts/setup.ps1.")
        env = self._env(with_token, owner)
        with self._launch_lock:
            if self.active_launch() is not None:
                raise BridgeError("launch.already_running", "A Kiln runtime window is already open. Close it before starting another.")
            launch = self.store.create_launch(owner, kind, release_id, project_id)
            argv = self.launch_argv(kind, package, user_args)
            try:
                proc = subprocess.Popen(argv, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        env=env, cwd=str(self.settings.data_dir), text=True, encoding="utf-8", errors="replace")
            except OSError as exc:
                self.store.update_launch(launch["id"], state="failed", message="Could not start the runtime: %s" % exc.strerror,
                                         ended_at=now())
                raise BridgeError("launch.failed", "Could not start the runtime") from exc
            with self._lock:
                self._procs[launch["id"]] = proc
                self._output[launch["id"]] = []
        thread = threading.Thread(target=self._watch, args=(launch["id"], owner, release_id, proc), daemon=True)
        with self._lock:
            self._threads = [t for t in self._threads if t.is_alive()] + [thread]
        thread.start()
        self.log(event="runtime.launch", launch_id=launch["id"], kind=kind, release_id=release_id, project_id=project_id)
        return self.store.get_launch(owner, launch["id"])

    def _watch(self, launch_id: str, owner: str, release_id: str | None, proc: subprocess.Popen) -> None:
        rejected = None
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = self._redact(raw.rstrip())
            with self._lock:
                buf = self._output[launch_id]
                buf.append(line)
                if len(buf) > MAX_OUTPUT_LINES:
                    del buf[0]
            if line.startswith("{") and '"quanta"' in line:
                try:
                    status = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if status.get("state") == "ready":
                    self.store.update_launch(launch_id, state="running", message="Runtime ready")
                    if release_id:
                        self.store.mark_played(owner, release_id)     # actual last-played time, set only on a real start
                elif status.get("state") in ("rejected", "error"):
                    rejected = "%s (%s)" % (status.get("message", "Package rejected"), status.get("code", "unknown"))
                    self.store.update_launch(launch_id, state="rejected", message=rejected[:300])
        code = proc.wait()
        with self._lock:
            stopped = launch_id in self._stopped
            self._stopped.discard(launch_id)
        if stopped:
            self.store.update_launch(launch_id, state="exited", exit_code=code, message="Stopped from Kiln", ended_at=now())
        elif rejected is None:
            self.store.update_launch(launch_id, state="exited" if code == 0 else "failed", exit_code=code,
                                     message="Runtime closed" if code == 0 else "Runtime exited with code %d" % code, ended_at=now())
        else:
            self.store.update_launch(launch_id, exit_code=code, ended_at=now())
        with self._lock:
            self._procs.pop(launch_id, None)

    def output(self, launch_id: str) -> list[str]:
        with self._lock:
            return list(self._output.get(launch_id, []))

    def stop(self, launch_id: str) -> bool:
        with self._lock:
            proc = self._procs.get(launch_id)
        if proc is None or proc.poll() is not None:
            return False
        with self._lock:
            self._stopped.add(launch_id)
        proc.terminate()
        return True

    def shutdown(self) -> None:
        with self._lock:
            procs = list(self._procs.values())
            threads = list(self._threads)
            self._stopped.update(self._procs.keys())
        for proc in procs:                # only children this bridge started
            if proc.poll() is None:
                proc.terminate()
        for thread in threads:            # let watchers record the exit before the database closes
            thread.join(timeout=10)
