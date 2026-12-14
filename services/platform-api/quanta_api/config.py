"""Runtime configuration. Everything is local: loopback bind, per-run token, repo-local data directory."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from quanta_engine import REPO_ROOT

from .accounts import OidcConfig

DEV_OWNER = "local-dev"


def default_data_dir(env, root: Path = REPO_ROOT) -> Path:
    """The same rule as scripts/_common.ps1: QUANTA_DATA_DIR wins; a .quanta folder that already holds a database
    stays in use; otherwise data lives outside the program folder (%LOCALAPPDATA%\\Kiln), so replacing the
    program folder with a newer version cannot delete anyone's work."""
    if env.get("QUANTA_DATA_DIR"):
        return Path(env["QUANTA_DATA_DIR"])
    in_program_folder = root / ".quanta"
    if (in_program_folder / "quanta.db").is_file() or not env.get("LOCALAPPDATA"):
        return in_program_folder
    return Path(env["LOCALAPPDATA"]) / "Kiln"


@dataclass
class Settings:
    data_dir: Path
    tokens: dict[str, str]                      # bearer token -> owner id (development identity only)
    port: int = 8765
    web_port: int = 3000
    godot_exe: Path | None = None               # windowed executable (play, edit, capture)
    godot_console_exe: Path | None = None       # console executable (headless validation/tests)
    runtime_project: Path = REPO_ROOT / "apps" / "game-runtime"
    player_dir: Path = REPO_ROOT / "build" / "windows"     # the exported Windows player (scripts/export.ps1)
    play_exe: Path | None = None                # when set, released games are played with this exported player
    notices_file: Path | None = REPO_ROOT / "THIRD_PARTY_NOTICES.md"
    licences_dir: Path | None = REPO_ROOT / "LICENSES"      # texts copied into exported games (exporter.SHIPPED_LICENCES)
    export_check: bool = True                   # start the copied player on the copied package before reporting success
    capture_enabled: bool = True
    game_check_enabled: bool = True
    job_stage_delay_s: float = 0.0              # test hook: slows stages so cancellation can be exercised
    extra_origins: tuple[str, ...] = ()
    extra_hosts: tuple[str, ...] = ()           # tests add "testserver"; a normal run accepts only its own loopback address
    environment: str = "development"
    # "token": the per-run bearer token of the local build (one owner). "oidc": accounts with OpenID Connect sign-in
    # (accounts.py); the bearer token is then not accepted at all.
    auth: str = "token"
    oidc: OidcConfig | None = None
    allowed_origins: tuple[str, ...] = field(init=False)
    allowed_hosts: tuple[str, ...] = field(init=False)

    def __post_init__(self) -> None:
        if self.environment != "development":
            # The token->owner development identity must never be used for a hosted deployment.
            raise RuntimeError("Only the local development environment is implemented in this pre-alpha")
        if self.auth not in ("token", "oidc"):
            raise RuntimeError("auth must be 'token' or 'oidc', not %r" % self.auth)
        if self.auth == "oidc" and self.oidc is None:
            raise RuntimeError("auth 'oidc' needs the provider settings (QUANTA_OIDC_*)")
        self.data_dir = Path(self.data_dir).resolve()
        self.allowed_origins = tuple("http://%s:%d" % (h, self.web_port) for h in ("127.0.0.1", "localhost")) + tuple(self.extra_origins)
        self.allowed_hosts = tuple("%s:%d" % (h, self.port) for h in ("127.0.0.1", "localhost")) + tuple(self.extra_hosts)
        for name in ("releases", "drafts", "saves", "captures", "logs", "tmp"):
            (self.data_dir / name).mkdir(parents=True, exist_ok=True)

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "quanta.db"

    def claim_data_dir(self):
        """Hold the data folder for this process. A second API started on the same folder would re-queue and run
        the same builds, so it is refused with a clear message. Returns the open lock file: keep it for the life of
        the process (the operating system lets go of it when the process ends, however it ends)."""
        (self.data_dir / "run").mkdir(parents=True, exist_ok=True)
        handle = open(self.data_dir / "run" / "api.lock", "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            raise RuntimeError("Kiln is already running on this data folder (%s). Stop it first, or start this copy "
                               "with a different data folder." % self.data_dir) from None
        return handle

    def runtime_available(self) -> bool:
        return bool(self.godot_exe and self.godot_exe.is_file() and self.godot_console_exe and self.godot_console_exe.is_file()
                    and (self.runtime_project / "project.godot").is_file())

    @classmethod
    def from_env(cls) -> "Settings":
        auth = os.environ.get("QUANTA_AUTH", "token")
        oidc = None
        if auth == "oidc":
            oidc = OidcConfig(issuer=os.environ.get("QUANTA_OIDC_ISSUER", ""), client_id=os.environ.get("QUANTA_OIDC_CLIENT_ID", ""),
                              client_secret=os.environ.get("QUANTA_OIDC_CLIENT_SECRET", ""),
                              redirect_uri=os.environ.get("QUANTA_OIDC_REDIRECT_URI", ""),
                              after_login_url=os.environ.get("QUANTA_OIDC_AFTER_LOGIN_URL", ""))
        token = os.environ.get("QUANTA_TOKEN", "")
        if len(token) < 32:
            raise RuntimeError("QUANTA_TOKEN must be set by the launcher (scripts/dev.ps1) to a random value of at least 32 characters")
        toolchain = json.loads((REPO_ROOT / "toolchain.json").read_text(encoding="utf-8"))
        godot_dir = Path(os.environ.get("QUANTA_GODOT_DIR", REPO_ROOT / ".tools" / "godot"))
        exe, console = godot_dir / toolchain["godot"]["exe"], godot_dir / toolchain["godot"]["console_exe"]
        return cls(
            data_dir=default_data_dir(os.environ),
            tokens={token: DEV_OWNER},
            port=int(os.environ.get("QUANTA_API_PORT", "8765")),
            web_port=int(os.environ.get("QUANTA_WEB_PORT", "3000")),
            godot_exe=exe if exe.is_file() else None,
            godot_console_exe=console if console.is_file() else None,
            capture_enabled=os.environ.get("QUANTA_CAPTURE", "1") != "0",
            play_exe=(REPO_ROOT / "build" / "windows" / "Kiln.exe") if os.environ.get("QUANTA_PLAYER") == "export" else None,
            auth=auth, oidc=oidc,
        )
