"""Export a published game to a folder that runs without Kiln: the Windows player, the game's data package, a
start file and the notices.

The player is the build made by scripts/export.ps1 (build/windows). Nothing is downloaded and nothing leaves the
computer: the folder is written under the data folder and the person copies it wherever they like. Before the
folder is handed over, the copied package is verified again and the copied player is started headless on it, so
an export is never reported as working when the player on this computer is missing or older than the game.
"""
from __future__ import annotations

import json
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Callable

from quanta_engine import compiler

MARKER = "kiln-export.json"
PLAYER_FILES = ("Kiln.exe", "Kiln.pck")
ENGINE_LICENCE_FILE = "ENGINE-LICENCES.txt"
# Licence texts (file name patterns in the repository's LICENSES folder) for what an exported game contains besides
# the engine: the fonts built into the player. Node.js, Python and the web packages are not in an exported game.
SHIPPED_LICENCES = ("font-*.txt", "content-*.txt", "audio-*.txt")
CHECK_TIMEOUT_S = 120.0
_RESERVED = {"con", "prn", "aux", "nul", *("com%d" % n for n in range(1, 10)), *("lpt%d" % n for n in range(1, 10))}


class ExportError(Exception):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def safe_name(title: str, fallback: str = "game") -> str:
    """A folder and file name from a title: ASCII letters, digits, spaces, hyphens. Never a reserved device name."""
    name = re.sub(r"[^A-Za-z0-9 _-]+", " ", title)
    name = re.sub(r"\s+", " ", name).strip(" .-_")[:40].strip()
    if not name or name.lower() in _RESERVED:
        return fallback
    return name


def start_file(name: str, project_id: str) -> str:
    """The .cmd a person double-clicks. It holds no title text beyond the already-safe name, and uses no shell
    features beyond starting the player next to it. Saves go to the player's own user folder, one folder per
    game, so the export folder can sit on read-only media and a newer export of the same game carries progress over."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", project_id):
        raise ExportError("package.reference", "Invalid package reference")
    return "\r\n".join([
        "@echo off",
        "rem Starts %s with the Kiln player in this folder. Saves go to your own user folder, not into this one." % name,
        "set \"KILN_SAVES=%APPDATA%\\QuantaPreAlpha\\exported-saves\\games\\" + project_id + "\"",
        "if not exist \"%~dp0Kiln.exe\" (",
        "  echo Kiln.exe is missing from this folder. Copy the whole folder, not only this file.",
        "  pause",
        "  exit /b 1",
        ")",
        "start \"\" \"%~dp0Kiln.exe\" -- --mode=play \"--package=%~dp0game\" \"--save-dir=%KILN_SAVES%\"",
        "",
    ])


def readme(title: str, release: dict, checked: bool) -> str:
    return "\r\n".join([
        title,
        "=" * max(4, len(title)),
        "",
        "A game made with Kiln (pre-alpha). This folder runs on its own: Kiln does not need to be installed.",
        "",
        "To play: double-click \"Play %s.cmd\". Keep every file in this folder together." % safe_name(title),
        "",
        "What you need",
        "- Windows 10 or 11, 64-bit.",
        "- A graphics card and driver that support Vulkan.",
        "",
        "What to know",
        "- The player was started on this game on the computer that made this folder%s."
        % ("" if checked else " (check not run)"),
        "  It has not been tested on other computers.",
        "- Windows may warn about an unknown publisher: the player is not signed.",
        "- Progress is saved in your own Windows user folder (%APPDATA%\\QuantaPreAlpha\\exported-saves).",
        "  Deleting this folder does not delete saves.",
        "- The folder \"game\" holds the game as data files only (JSON and world height data). It contains no programs.",
        "- Nothing in this folder connects to the internet.",
        "",
        "Release %s, runtime %s." % (release["id"], release["runtime_version"]),
        "Third-party software and licences: see NOTICES.txt and the licences folder. ENGINE-LICENCES.txt in that",
        "folder is the Godot engine's own licence text and third-party notices, written by the player in this folder.",
        "",
    ])


def _folder_bytes(path: Path) -> tuple[int, int]:
    files = [p for p in path.rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def export_game(*, exports_dir: Path, player_dir: Path, package_dir: Path, release: dict, title: str, owner: str,
                notices: Path | None, check: Callable[[Path, Path], dict] | None, licences: Path | None = None,
                engine_licence: Callable[[Path, Path], bool] | None = None) -> dict:
    """Write the export folder and return what was written. `check(player_exe, package)` starts the copied player
    on the copied package and returns the runtime's result document ({"ok": bool, ...}).

    `licences` is the repository's LICENSES folder: the texts for what an exported game contains (SHIPPED_LICENCES)
    are copied into the export's `licences` folder. `engine_licence(player_exe, out_file)` asks the copied player to
    write the engine's own licence text; an export whose player cannot do that is refused, because the folder would
    go out without the licence of the engine it contains."""
    missing = [name for name in PLAYER_FILES if not (player_dir / name).is_file()]
    if missing:
        raise ExportError("export.player_missing",
                          "The Windows player has not been built on this computer yet, so there is nothing to put in the folder. "
                          "Run scripts\\export.ps1 once, then export again.")
    try:
        compiler.verify_package(package_dir)
    except compiler.PackageError as exc:
        raise ExportError(exc.code, "The installed package failed verification, so it was not exported: %s" % exc) from exc
    name = safe_name(title)
    exports_dir.mkdir(parents=True, exist_ok=True)
    target = exports_dir / ("%s %s" % (name, release["id"][-8:]))
    if target.exists() and not (target / MARKER).is_file():
        # Something that is not one of our exports already has this name: never overwrite it.
        target = exports_dir / ("%s %s %s" % (name, release["id"][-8:], uuid.uuid4().hex[:6]))
    staging = exports_dir / (".staging-" + uuid.uuid4().hex[:12])
    try:
        staging.mkdir()
        for file in PLAYER_FILES:
            shutil.copy2(player_dir / file, staging / file)
        shutil.copytree(package_dir, staging / "game")
        compiler.verify_package(staging / "game")                     # the copy is checked, not only the original
        checked = False
        if check is not None:
            result = check(staging / "Kiln.exe", staging / "game")
            if not result.get("ok"):
                code = str(result.get("error_code") or "")
                if code.startswith("package.runtime") or "version" in code:
                    raise ExportError("export.player_outdated",
                                      "The Windows player on this computer is older than this game, so the export would not start. "
                                      "Run scripts\\export.ps1 again, then export again.")
                raise ExportError("export.check_failed",
                                  "The exported player did not start this game, so no folder was written. %s Run scripts\\export.ps1 again, then export again."
                                  % (result.get("error_message") or ""))
            checked = True
        licence_files: list[str] = []
        if licences is not None and licences.is_dir():
            (staging / "licences").mkdir()
            for pattern in SHIPPED_LICENCES:
                for file in sorted(licences.glob(pattern)):
                    if file.is_file() and not file.is_symlink():
                        shutil.copy2(file, staging / "licences" / file.name)
                        licence_files.append(file.name)
        if engine_licence is not None:
            (staging / "licences").mkdir(exist_ok=True)
            out = staging / "licences" / ENGINE_LICENCE_FILE
            if not engine_licence(staging / "Kiln.exe", out) or not out.is_file() or out.stat().st_size < 1000:
                raise ExportError("export.player_outdated",
                                  "The Windows player on this computer cannot write its engine licence text, so the folder would go "
                                  "out without it. Run scripts\\export.ps1 again, then export again.")
            licence_files.append(ENGINE_LICENCE_FILE)
        (staging / ("Play %s.cmd" % name)).write_bytes(start_file(name, json.loads((staging / "game" / "manifest.json").read_text(encoding="utf-8"))["project_id"]).encode("ascii"))
        (staging / "README.txt").write_bytes(readme(title, release, checked).encode("utf-8"))
        if notices is not None and notices.is_file():
            shutil.copy2(notices, staging / "NOTICES.txt")
        files, size = _folder_bytes(staging)
        marker = {"release_id": release["id"], "manifest_hash": release["manifest_hash"], "runtime_version": release["runtime_version"],
                  "title": title, "owner": owner, "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  "player_checked": checked, "licences": sorted(licence_files), "files": files + 1, "bytes": size}
        (staging / MARKER).write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")
        _swap_in(staging, target)
    except ExportError:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    except compiler.PackageError as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise ExportError(exc.code, "The copied package failed verification, so no folder was written: %s" % exc) from exc
    except OSError as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise ExportError("export.write_failed", "The folder could not be written (%s). Check free disk space and try again."
                          % type(exc).__name__, status=507) from exc
    return dict(marker, path=str(target), folder=target.name, start_file="Play %s.cmd" % name)


def _swap_in(staging: Path, target: Path) -> None:
    """Put the new folder in place of an earlier export of the same release (it carries our marker) by renaming,
    never by deleting first: if the earlier folder is in use (its game is running), nothing is touched and the
    builder is told so. The earlier folder is removed only after the new one is in place."""
    if not target.exists():
        staging.rename(target)
        return
    old = target.with_name(".old-" + uuid.uuid4().hex[:12])
    try:
        target.rename(old)
    except PermissionError as exc:
        raise ExportError("export.in_use", "The earlier export of this game is in use (is it running?). Close it, then export "
                          "again. Nothing was changed.", status=409) from exc
    try:
        staging.rename(target)
    except OSError:
        old.rename(target)                                            # put the earlier export back as it was
        raise
    shutil.rmtree(old, ignore_errors=True)


def list_exports(exports_dir: Path, owner: str) -> list[dict]:
    out = []
    if not exports_dir.is_dir():
        return out
    for folder in sorted(exports_dir.iterdir()):
        marker = folder / MARKER
        if not folder.is_dir() or folder.name.startswith(".") or not marker.is_file():
            continue
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("owner") == owner:
            out.append(dict(data, path=str(folder), folder=folder.name))
    return sorted(out, key=lambda e: str(e.get("exported_at")), reverse=True)
