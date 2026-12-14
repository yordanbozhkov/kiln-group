"""Dependency and licence inventory, generated from data. Nothing it writes is maintained by hand.

    .venv\\Scripts\\python.exe scripts\\inventory.py                     writes DEPENDENCIES.md
    .venv\\Scripts\\python.exe scripts\\inventory.py --check             exit 1 when DEPENDENCIES.md is out of date
    .venv\\Scripts\\python.exe scripts\\inventory.py --licences          writes the LICENSES/ folder
    .venv\\Scripts\\python.exe scripts\\inventory.py --licences --check  exit 1 when LICENSES/ is out of date

Inputs: toolchain.json, uv.lock, pyproject.toml, apps/platform-web/package-lock.json, and what is installed on this
machine under .tools/, .venv/ and apps/platform-web/node_modules/. Licences are "as declared": read from each package's
own metadata or licence file, never from memory, and not legally reviewed. Licence texts are only ever copied from
files that are already on this machine; nothing is downloaded and a text that is not here is reported as missing.
The output holds no dates and no machine paths, so running it twice changes nothing. Standard library only.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import mmap
import re
import sys
import tomllib
from dataclasses import dataclass, field
from email.parser import Parser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_REL = "apps/platform-web"
WEB = ROOT / WEB_REL
TOOLS = ROOT / ".tools"
DEPENDENCIES = ROOT / "DEPENDENCIES.md"
LICENSES = ROOT / "LICENSES"
ADDED = "added"                      # LICENSES/added/: texts a person supplied; the collector keeps and lists them
NOT_INSTALLED = "to confirm (not installed here)"
LICENCE_FILE = re.compile(r"^(licen[sc]e|copying|notice|copyright|unlicen[sc]e|third[-_ ]?party|patents)", re.I)
NOT_TEXT = {".js", ".cjs", ".mjs", ".ts", ".json", ".map", ".py", ".html", ".css", ".png", ".svg"}
HOW_TO_RUN = r".venv\Scripts\python.exe scripts\inventory.py"


def is_licence_file(path: Path) -> bool:
    return path.is_file() and bool(LICENCE_FILE.match(path.name)) and path.suffix.lower() not in NOT_TEXT


def rel(path: Path) -> str:
    """Repository-relative path with forward slashes: generated files never hold this computer's folder names."""
    return path.relative_to(ROOT).as_posix()


def cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def read_text(path: Path) -> str:
    """A text file as written, with only the line endings normalised to LF."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


# --- licence detection in files that are really present ----------------------------------------------------------
SIGNATURES = [
    ("PSF-2.0", "PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2"),
    ("MIT", "Permission is hereby granted, free of charge, to any person obtaining a copy"),
    ("Apache-2.0", "Apache License Version 2.0"),
    ("Artistic-2.0", "The Artistic License 2.0"),
    ("BSD", "Redistribution and use in source and binary forms"),
]
# Whole standard texts (not excerpts): recognised by their title at the very start of a file.
STANDARD_TEXTS = {
    "LGPL-3.0": ("GNU LESSER GENERAL PUBLIC LICENSE Version 3", "GNU Lesser General Public License, version 3"),
    "GPL-3.0": ("GNU GENERAL PUBLIC LICENSE Version 3", "GNU General Public License, version 3"),
    "MPL-1.1": ("Mozilla Public License Version 1.1", "Mozilla Public License, version 1.1"),
}


def first_licence_in(path: Path) -> str:
    """Which well-known licence text comes first in a licence file ('' when none is recognised)."""
    flat = " ".join(read_text(path).split())
    found = [(flat.find(phrase), label) for label, phrase in SIGNATURES if phrase in flat]
    return min(found)[1] if found else ""


def is_standard_text(text: str, key: str) -> bool:
    # A text a person added may open with one "Source:" paragraph saying where it was copied from.
    if text.startswith("Source:") and "\n\n" in text:
        text = text.split("\n\n", 1)[1]
    return " ".join(text[:600].split()).upper().startswith(STANDARD_TEXTS[key][0].upper())


# --- toolchain ---------------------------------------------------------------------------------------------------
@dataclass
class Tool:
    key: str                 # file-name stem in LICENSES/
    name: str
    version: str             # pinned in toolchain.json (or read from the installed tool)
    version_cell: str        # what the Version column shows
    licence: str             # as declared by a file that is present, or "to confirm ..."
    declared: str            # short form for LICENSES/README.md
    use: str
    installed: bool
    role: str                # "runs" | "ships" | "setup"
    sources: list[Path] = field(default_factory=list)
    missing: str = ""        # why there is no text, when there is none


def godot_statement(exe: Path) -> str:
    """The licence the Godot executable states about itself (its --help text is stored in the file)."""
    if not exe.is_file() or exe.stat().st_size == 0:
        return ""
    with exe.open("rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        found = re.search(rb"software under the terms of the ([A-Za-z0-9][A-Za-z0-9. +-]{1,30}?) license", data)
        return found.group(1).decode("ascii") if found else ""


def version_key(version: str) -> tuple:
    return tuple(int(p) if p.isdigit() else p for p in re.split(r"[.\-+]", version))


def toolchain() -> list[Tool]:
    tc = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))
    tools: list[Tool] = []

    # Godot: the download holds only executables, so there is no licence file to copy.
    godot_dir = TOOLS / "godot"
    exe = godot_dir / tc["godot"]["exe"]
    godot_files = sorted(p for p in godot_dir.iterdir() if is_licence_file(p)) if godot_dir.is_dir() else []
    stated = godot_statement(exe)
    if godot_files:
        godot_licence = "%s (see `%s`)" % (first_licence_in(godot_files[0]) or stated or "see file", rel(godot_files[0]))
    elif stated:
        godot_licence = "%s (stated by the executable itself; no licence file in `.tools/godot`)" % stated
    else:
        godot_licence = "to confirm (no licence file in `.tools/godot`)"
    no_text = ("No licence or copyright file is in `.tools/godot`: the download holds only the executables. The engine "
               "carries its own licence and third-party notices and prints them itself (`Engine.get_license_text()`, "
               "`Engine.get_copyright_info()`, `Engine.get_license_info()`), so the runtime must show them on a credits "
               "screen, or Godot's `LICENSE.txt` and `COPYRIGHT.txt` must be added.")
    tools.append(Tool("tool-godot-" + tc["godot"]["version"], "Godot Engine", tc["godot"]["version"],
                      tc["godot"]["version"] + ("" if exe.is_file() else " (not installed here)"), godot_licence,
                      stated or "to confirm", "Runs every game: native runtime and editor. **Runs the product**",
                      exe.is_file(), "runs", godot_files, "" if godot_files else no_text))

    templates = tc.get("godot_export_templates")
    if templates:
        folder = godot_dir / "editor_data" / "export_templates" / templates["version"]
        stamp = folder / "version.txt"
        have = stamp.is_file()
        shown = templates["version"]         # the same whether or not this optional download is present
        if have and stamp.read_text(encoding="utf-8").strip() != templates["version"]:
            shown = "%s pinned; %s installed" % (templates["version"], stamp.read_text(encoding="utf-8").strip())
        template_files = sorted(p for p in folder.iterdir() if is_licence_file(p)) if have else []
        tools.append(Tool("tool-godot-export-templates-" + templates["version"], "Godot export templates (optional)",
                          templates["version"], shown,
                          "same as Godot Engine; %s" % ("see `%s`" % rel(template_files[0]) if template_files
                                                        else "no licence file in the templates"),
                          stated or "to confirm",
                          "The engine build that becomes the player of every exported game. **Ships with exported games**",
                          have, "ships", template_files,
                          "" if template_files else "The export templates hold only engine binaries. An exported game "
                          "is the Godot engine, so it must show the engine's licence and third-party notices itself."))

    node_dir = TOOLS / tc["node"]["dir"]
    node_licence = node_dir / "LICENSE"
    have = (node_dir / "node.exe").is_file()
    if node_licence.is_file():
        family = first_licence_in(node_licence)
        licence = "%s (see its `LICENSE`, which also holds the licences of bundled components)" % (family or "see file")
    else:
        family, licence = "", "to confirm (no licence file in `.tools/%s`)" % tc["node"]["dir"]
    tools.append(Tool("tool-nodejs-" + tc["node"]["version"], "Node.js", tc["node"]["version"],
                      tc["node"]["version"] + ("" if have else " (not installed here)"), licence, family or "to confirm",
                      "Runs the web app server (`scripts/dev.ps1`) and builds it. **Runs the product**", have, "runs",
                      [node_licence] if node_licence.is_file() else [],
                      "" if node_licence.is_file() else "Node.js is not installed here, so its `LICENSE` could not be copied."))

    npm_dir = node_dir / "node_modules" / "npm"
    if (npm_dir / "package.json").is_file():
        manifest = json.loads((npm_dir / "package.json").read_text(encoding="utf-8"))
        files = sorted(p for p in npm_dir.iterdir() if is_licence_file(p))
        declared = str(manifest.get("license") or "to confirm")
        tools.append(Tool("tool-npm-" + manifest["version"], "npm (bundled with Node.js)", manifest["version"],
                          manifest["version"], declared + (" (see its `LICENSE`)" if files else " (no licence file)"),
                          declared, "Installs the web packages during setup", True, "setup", files,
                          "" if files else "No licence file in the bundled npm."))

    pinned = tc["python"]["version"]
    builds = []
    if (TOOLS / "python").is_dir():
        for folder in (TOOLS / "python").iterdir():
            match = re.fullmatch(r"cpython-(\d+\.\d+\.\d+)-.+", folder.name)
            if match and folder.is_dir() and (match.group(1) + ".").startswith(pinned + "."):
                builds.append((version_key(match.group(1)), match.group(1), folder))
    if builds:
        _, exact, folder = max(builds)
        text = folder / "LICENSE.txt"
        family = first_licence_in(text) if text.is_file() else ""
        licence = ("%s (see its `LICENSE.txt`, which also holds the licences of bundled components)" % (family or "see file")
                   if text.is_file() else "to confirm (no licence file in `.tools/python`)")
        tools.append(Tool("tool-cpython-" + exact, "CPython", exact, "%s pinned; %s installed (managed by uv)" % (pinned, exact),
                          licence, family or "to confirm", "Runs the platform API, compiler and tests. **Runs the product**",
                          True, "runs", [text] if text.is_file() else [],
                          "" if text.is_file() else "No `LICENSE.txt` in the managed CPython."))
    else:
        tools.append(Tool("tool-cpython-" + pinned, "CPython", pinned, pinned + " pinned (not installed here)",
                          "to confirm (not installed here)", "to confirm",
                          "Runs the platform API, compiler and tests. **Runs the product**", False, "runs", [],
                          "CPython is not installed here, so its `LICENSE.txt` could not be copied."))

    uv_dir = TOOLS / "uv"
    have = (uv_dir / "uv.exe").is_file()
    files = sorted(p for p in uv_dir.iterdir() if is_licence_file(p)) if uv_dir.is_dir() else []
    family = first_licence_in(files[0]) if files else ""
    tools.append(Tool("tool-uv-" + tc["uv"]["version"], "uv", tc["uv"]["version"],
                      tc["uv"]["version"] + ("" if have else " (not installed here)"),
                      "%s (see `%s`)" % (family or "see file", rel(files[0])) if files else
                      "to confirm (no licence file in `.tools/uv`; the uv project states Apache-2.0 OR MIT)",
                      family or "to confirm (the uv project states Apache-2.0 OR MIT)",
                      "Installs Python and the Python packages during setup", have, "setup", files,
                      "" if files else "The uv download holds only executables: no licence file is in `.tools/uv`."))

    inno = tc.get("innosetup")
    if inno:
        inno_dir = TOOLS / "innosetup"
        have = (inno_dir / "ISCC.exe").is_file()
        files = sorted(p for p in inno_dir.iterdir() if is_licence_file(p)) if inno_dir.is_dir() else []
        tools.append(Tool("tool-innosetup-" + inno["version"], "Inno Setup (optional)", inno["version"],
                          inno["version"] + ("" if have else " (not installed here)"),
                          "Inno Setup License (see `%s`)" % rel(files[0]) if files else
                          "to confirm (Inno Setup is not installed here)",
                          "Inno Setup License",
                          "Builds the Windows installer; its setup program is part of every installer it builds. "
                          "**Ships with the installer**", have, "ships", files,
                          "" if files else "Inno Setup is not installed here, so its `license.txt` could not be copied."))
    return tools


# --- packages ----------------------------------------------------------------------------------------------------
@dataclass
class Package:
    ecosystem: str           # "python" | "npm"
    name: str
    version: str
    licence: str
    use: str
    role: str                # "runtime" | "optional" | "dev"
    installed: bool
    installed_cell: str
    group: str = ""          # Python dependency group for optional packages
    folders: list[Path] = field(default_factory=list)   # where it is installed (dist-info folder / package folder)

    @property
    def collected(self) -> bool:
        """Runs or ships with the product, and is on this machine: its licence text is copied."""
        return self.installed and self.role != "dev"


def site_packages() -> Path | None:
    windows = ROOT / ".venv" / "Lib" / "site-packages"
    if windows.is_dir():
        return windows
    return next(iter(sorted((ROOT / ".venv").glob("lib/python*/site-packages"))), None)


def installed_distributions() -> dict[str, tuple[str, str, Path]]:
    """name -> (version, declared licence, dist-info folder) for everything in the project's virtual environment."""
    out: dict[str, tuple[str, str, Path]] = {}
    site = site_packages()
    for folder in sorted(site.glob("*.dist-info")) if site else []:
        if not (folder / "METADATA").is_file():
            continue
        meta = Parser().parsestr((folder / "METADATA").read_text(encoding="utf-8", errors="replace"), headersonly=True)
        licence = meta.get("License-Expression") or ""
        if not licence:
            classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier", []) if c.startswith("License ::")]
            first_line = next(iter((meta.get("License") or "").strip().splitlines()), "")
            licence = ", ".join(classifiers) or first_line[:60] or "to confirm (none declared in its metadata)"
        out[norm(meta.get("Name", folder.name))] = (meta.get("Version", ""), licence, folder)
    return out


def marker_excludes_here(marker: str) -> bool:
    """True when a lockfile marker of the form sys_platform ==/!= '<x>' rules this platform out."""
    match = re.fullmatch(r"\s*sys_platform\s*(==|!=)\s*'([^']+)'\s*", marker or "")
    if not match:
        return False
    return (match.group(2) == sys.platform) != (match.group(1) == "==")


def python_packages() -> list[Package]:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["name"]
    by_name = {norm(p["name"]): p for p in lock["package"]}
    root = by_name[norm(project)]

    def reach(start: list[str]) -> set[str]:
        seen, todo = set(), list(start)
        while todo:
            name = todo.pop()
            if name in seen or name not in by_name:
                continue
            seen.add(name)
            todo += [norm(d["name"]) for d in by_name[name].get("dependencies", [])]
        return seen

    runtime_direct = {norm(d["name"]) for d in root.get("dependencies", [])}
    runtime = reach(sorted(runtime_direct))
    groups = {g: {norm(d["name"]) for d in deps} for g, deps in root.get("dev-dependencies", {}).items()}
    reached = {g: reach(sorted(direct)) for g, direct in groups.items()}
    optional_groups = sorted(g for g in groups if g != "dev")
    incoming: dict[str, list[str]] = {}
    for pkg in lock["package"]:
        for dep in pkg.get("dependencies", []):
            incoming.setdefault(norm(dep["name"]), []).append(dep.get("marker", ""))

    here = installed_distributions()
    rows = []
    for key in sorted(by_name):
        if key == norm(project):
            continue
        pkg = by_name[key]
        group = next((g for g in optional_groups if key in reached[g]), "")
        if key in runtime:
            role, direct, what = "runtime", key in runtime_direct, "runtime (API)"
        elif group:
            role, direct, what = "optional", key in groups[group], "optional: %s group" % group
        else:
            role, direct, what = "dev", key in groups.get("dev", set()), "development and tests only"
        version, licence, folder = here.get(key, ("", "", None))
        installed = version == pkg["version"]
        other_platform = bool(incoming.get(key)) and all(marker_excludes_here(m) for m in incoming[key])
        if installed:
            where = "yes"
        elif version:
            where, licence = "no (version %s installed)" % version, NOT_INSTALLED
        elif other_platform:
            where, licence = "no (other platform)", NOT_INSTALLED
        elif role == "optional":
            where, licence = "no (optional group not installed)", NOT_INSTALLED
        else:
            where, licence = "no", NOT_INSTALLED
        rows.append(Package("python", pkg["name"], pkg["version"], licence,
                            "%s; %s" % ("direct" if direct else "transitive", what), role, installed, where,
                            group if role == "optional" else "",
                            [folder] if installed and folder else []))
    return rows


def npm_packages() -> list[Package]:
    lock = json.loads((WEB / "package-lock.json").read_text(encoding="utf-8"))
    packages = {path: info for path, info in lock["packages"].items() if path and not info.get("link")}
    root = lock["packages"][""]

    def resolve(start: str, name: str) -> str | None:
        base = start
        while True:
            candidate = (base + "/" if base else "") + "node_modules/" + name
            if candidate in packages:
                return candidate
            if not base:
                return None
            base = base[:base.rfind("node_modules/")].rstrip("/")

    def needs(info: dict) -> list[str]:
        optional_peers = {n for n, meta in info.get("peerDependenciesMeta", {}).items() if meta.get("optional")}
        return sorted(set(info.get("dependencies", {})) | set(info.get("optionalDependencies", {}))
                      | (set(info.get("peerDependencies", {})) - optional_peers))

    # Production = reachable from the application's own "dependencies". Everything else is development only.
    production, todo = set(), [resolve("", n) for n in needs({k: root.get(k, {}) for k in ("dependencies", "optionalDependencies")})]
    while todo:
        path = todo.pop()
        if path is None or path in production:
            continue
        production.add(path)
        todo += [resolve(path, n) for n in needs(packages[path])]

    direct = set(root.get("dependencies", {})) | set(root.get("devDependencies", {})) | set(root.get("optionalDependencies", {}))
    merged: dict[tuple[str, str], Package] = {}
    for path in sorted(packages):
        info = packages[path]
        name = info.get("name") or path.rpartition("node_modules/")[2]
        folder = WEB / path
        manifest = json.loads((folder / "package.json").read_text(encoding="utf-8")) if (folder / "package.json").is_file() else None
        version = info.get("version", "")
        licence = info.get("license") or (manifest or {}).get("license") or ""
        if isinstance(licence, dict):
            licence = licence.get("type", "")
        installed = manifest is not None and manifest.get("version") == version
        if installed:
            where = "yes"
        elif manifest is not None:
            where = "no (version %s installed)" % manifest.get("version")
        else:
            where = "no (other platform)" if info.get("optional") else "no"
        if not licence:
            licence = "to confirm (none declared)" if manifest is not None else NOT_INSTALLED
        is_direct = name in direct and path == "node_modules/" + name
        prod = path in production
        use = ("direct" if is_direct else "transitive") + ("" if prod else ", development only")
        key = (name, version)
        if key in merged:                      # the same package and version installed in two places
            row = merged[key]
            if prod and row.role == "dev":
                row.role, row.use = "runtime", row.use.replace(", development only", "")
            if installed:
                row.installed, row.installed_cell = True, "yes"
                row.folders.append(folder)
            continue
        merged[key] = Package("npm", name, version, str(licence), use, "runtime" if prod else "dev", installed, where,
                              folders=[folder] if installed else [])
    return sorted(merged.values(), key=lambda p: (p.name, p.version))


# --- libraries inside sharp's prebuilt binary ---------------------------------------------------------------------
@dataclass
class Bundle:
    package: Package
    versions: dict[str, str]
    dlls: list[str]
    libraries: list[tuple[str, str, str]]      # (name, version or "", licence as the package README states it)
    lgpl_text_inside: bool

    def named(self, test) -> list[str]:
        return [name for name, _, licence in self.libraries if test(licence)]


LIBRARY_KEYS = {"libultrahdr": "uhdr"}     # README name -> versions.json key, where "lib" + key does not give it


def native_bundles(npm: list[Package]) -> list[Bundle]:
    """Installed production packages that carry prebuilt native libraries with a versions.json (sharp's binaries)."""
    out = []
    for package in npm:
        for folder in package.folders if package.collected else []:
            if not (folder / "versions.json").is_file():
                continue
            versions = json.loads((folder / "versions.json").read_text(encoding="utf-8"))
            libraries = []
            readme = folder / "README.md"
            for line in read_text(readme).splitlines() if readme.is_file() else []:
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if len(cells) != 2 or not line.lstrip().startswith("|") or set(cells[0]) <= set("-") or cells[0] == "Library":
                    continue
                licence = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", cells[1])          # keep link text, drop the address
                key = LIBRARY_KEYS.get(cells[0], cells[0])
                version = versions.get(key) or versions.get(key.removeprefix("lib")) or ""
                libraries.append((cells[0], str(version), licence))
            texts = [read_text(p) for p in folder.iterdir() if is_licence_file(p)]
            out.append(Bundle(package, versions, sorted(p.name for p in (folder / "lib").glob("*.dll")) if (folder / "lib").is_dir() else [],
                              libraries, any("GNU LESSER GENERAL PUBLIC LICENSE" in t.upper() for t in texts)))
            break
    return out


def is_lgpl(licence: str) -> bool:
    return "LGPL" in licence.upper() or "LESSER GENERAL PUBLIC" in licence.upper()


def is_mpl11(licence: str) -> bool:
    return "MOZILLA PUBLIC LICENSE 1.1" in licence.upper() or "MPL-1.1" in licence.upper() or "MPL 1.1" in licence.upper()


@dataclass
class Inventory:
    tools: list[Tool]
    python: list[Package]
    npm: list[Package]
    bundles: list[Bundle]
    npm_locked: set[str]
    python_pinned: str = ""

    def not_installed(self) -> list[str]:
        """What a check needs and this machine lacks (empty when everything setup.ps1 installs is here)."""
        out = [t.name for t in self.tools if not t.installed and t.role != "ships"]
        if site_packages() is None:
            out.append(".venv (Python packages)")
        if not (WEB / "node_modules").is_dir():
            out.append(WEB_REL + "/node_modules (web packages)")
        return out

    def optional_absent(self) -> list[Package]:
        return [p for p in self.python if p.installed_cell == "no (optional group not installed)"]


def gather() -> Inventory:
    npm = npm_packages()
    pinned = json.loads((ROOT / "toolchain.json").read_text(encoding="utf-8"))["python"]["version"]
    return Inventory(toolchain(), python_packages(), npm, native_bundles(npm), {p.name for p in npm}, pinned)


# --- DEPENDENCIES.md ---------------------------------------------------------------------------------------------
def package_table(rows: list[Package]) -> list[str]:
    out = ["| Package | Version | Licence (as declared) | Use | Installed here |", "|---|---|---|---|---|"]
    return out + ["| %s | %s | %s | %s | %s |" % (cell(r.name), cell(r.version), cell(r.licence), cell(r.use), r.installed_cell)
                  for r in rows]


def wrap(text: str, width: int = 118, indent: str = "  ") -> list[str]:
    """Wrap one bullet to the line width used in this repository's documents (deterministic, no hyphenation)."""
    lines, current = [], ""
    for word in text.split():
        if current and len(current) + 1 + len(word) > width:
            lines.append(current)
            current = indent + word
        else:
            current = (current + " " + word) if current else word
    return lines + [current]


def notes(inv: Inventory) -> list[str]:
    out: list[str] = []
    for bundle in inv.bundles:
        p = bundle.package
        lgpl = bundle.named(is_lgpl)
        vips = bundle.versions.get("vips", "version not stated")
        out += wrap("- **LGPL code in the web app.** `sharp` (used by Next.js for image optimisation) loads the prebuilt "
                    "binary `%s` %s, declared `%s`. Its `lib/` folder contains %s (libvips %s) together with the libraries "
                    "listed in its `versions.json` and README; the README places these under the LGPL: %s. %s "
                    "See [LICENSES/README.md](LICENSES/README.md) and THIRD_PARTY_NOTICES.md."
                    % (p.name, p.version, p.licence, ", ".join("`%s`" % d for d in bundle.dlls) or "no DLLs", vips,
                       ", ".join(lgpl) or "none",
                       "The LGPL text is in that package." if bundle.lgpl_text_inside else
                       "The LGPL text itself is not in that package: only its other licence file is."))
    if not inv.bundles:
        declared = sorted({(p.name, p.version, p.licence) for p in inv.npm if is_lgpl(p.licence) and p.installed})
        out += wrap("- **LGPL code in the web app.** No prebuilt sharp binary with a `versions.json` is installed here%s."
                    % ("; installed packages declaring an LGPL licence: " + ", ".join("`%s` %s (%s)" % d for d in declared)
                       if declared else ""))
    elsewhere = [p.name for p in inv.python if p.installed_cell == "no (other platform)"]
    out += wrap("- **Other platforms.** The npm lockfile lists builds for every platform; only the rows marked \"yes\" are "
                "installed on this Windows setup.%s"
                % (" Python packages the lockfile keeps for other platforms only: %s." % ", ".join("`%s`" % n for n in elsewhere)
                   if elsewhere else ""))
    for group in sorted({p.group for p in inv.python if p.group}):
        direct = [p.name for p in inv.python if p.group == group and p.use.startswith("direct")]
        out += wrap("- **Optional group `%s`.** %s and the packages marked \"optional: %s group\" are installed only with "
                    "`uv sync --group %s`%s; setup keeps them once installed."
                    % (group, ", ".join("`%s`" % n for n in direct) or "Its packages", group, group,
                       " (or `scripts\\setup.ps1 -HostedAI`)" if group == "hosted-ai" else ""))
    fonts = sorted(n for n in inv.npm_locked if n.startswith("@fontsource"))
    if fonts:
        out += wrap("- **Font packages.** The lockfile lists %s." % ", ".join("`%s`" % n for n in fonts))
    else:
        out += wrap("- **No font packages.** No `@fontsource` package is in the lockfile (`@fontsource-variable/rubik` and "
                    "`@fontsource-variable/unbounded` were removed); the web fonts are self-hosted files (see "
                    "THIRD_PARTY_NOTICES.md).")
    out += wrap("- **Licence texts.** `scripts/inventory.py --licences` copies the texts of everything that runs or ships "
                "with the product, and is installed here, into `LICENSES/`. Development-only packages are listed below but "
                "their texts are not copied.")
    return out


def render_dependencies(inv: Inventory | None = None) -> str:
    inv = inv or gather()
    lines = [
        "# Dependency inventory", "",
        "Generated by `scripts/inventory.py` from `toolchain.json`, `uv.lock`, `apps/platform-web/package-lock.json` and what",
        "is installed on this Windows setup (`.tools/`, `.venv/`, `apps/platform-web/node_modules/`). Nothing in this file is",
        "maintained by hand: change the inputs, then run `%s`." % HOW_TO_RUN,
        "`scripts\\test.ps1` runs it with `--check` and fails when this file is out of date. Licences are as declared by each",
        "package's own metadata or licence file and have not been legally reviewed; \"to confirm\" marks a licence that no file",
        "on this machine states. The licence texts are in [LICENSES/](LICENSES/README.md) and the notices in",
        "[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).", "",
        "## Toolchain (downloaded into `.tools/` by `scripts/setup.ps1`, checksums pinned in `toolchain.json`)", "",
        "| Tool | Version | Licence | Use |", "|---|---|---|---|",
    ]
    lines += ["| %s | %s | %s | %s |" % (t.name, cell(t.version_cell), cell(t.licence), t.use) for t in inv.tools]
    lines += ["", "## Notes", ""] + notes(inv)
    lines += ["", "## Python packages (%d)" % len(inv.python), ""] + package_table(inv.python)
    lines += ["", "## npm packages (%d)" % len(inv.npm), ""] + package_table(inv.npm) + [""]
    return "\n".join(lines)


def row_cells(line: str) -> list[str]:
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]


def stale_lines(on_disk: str, generated: str, inv: Inventory) -> tuple[list[str], int]:
    """Lines that differ, ignoring the two things a correct setup may legitimately have differently: rows of an
    optional Python group that is not installed here keep the licence and "installed" cells of the committed file
    (name, version and use must match), and the patch number of the uv-managed CPython (only major.minor is pinned)."""
    unverifiable = {p.name for p in inv.optional_absent()}
    patch = re.compile(re.escape(inv.python_pinned) + r"\.\d+")
    old, new = ([patch.sub(inv.python_pinned + ".x", line) if line.startswith("| CPython |") else line for line in text.split("\n")]
                for text in (on_disk, generated))
    skipped = 0
    if unverifiable and len(old) == len(new):
        for index, (a, b) in enumerate(zip(old, new)):
            ca, cb = row_cells(a), row_cells(b)
            if a != b and len(ca) == len(cb) == 5 and cb[0] in unverifiable and (ca[0], ca[1], ca[3]) == (cb[0], cb[1], cb[3]):
                new[index] = a
                skipped += 1
    diff = [d for d in difflib.unified_diff(old, new, "DEPENDENCIES.md (on disk)", "generated now", n=0, lineterm="")]
    return diff, skipped


def cannot_check(inv: Inventory) -> bool:
    absent = inv.not_installed()
    if absent:
        print("Cannot check: not installed here: %s. Run scripts\\setup.ps1 first." % ", ".join(absent))
    return bool(absent)


def check_dependencies(inv: Inventory) -> int:
    if cannot_check(inv):
        return 1
    generated = render_dependencies(inv)
    if not DEPENDENCIES.is_file():
        print("DEPENDENCIES.md is missing. Run: %s" % HOW_TO_RUN)
        return 1
    on_disk = DEPENDENCIES.read_bytes().decode("utf-8")
    if "\r" in on_disk:
        print("DEPENDENCIES.md is out of date: it has CRLF line endings, the generator writes LF. Run: %s" % HOW_TO_RUN)
        return 1
    diff, skipped = stale_lines(on_disk, generated, inv)
    note = " (%d rows of an optional group that is not installed here were not verified)" % skipped if skipped else ""
    if not diff:
        print("DEPENDENCIES.md is up to date: %d tools, %d Python packages, %d npm packages%s"
              % (len(inv.tools), len(inv.python), len(inv.npm), note))
        return 0
    changed = [d for d in diff if d[:1] in "+-" and not d.startswith(("+++", "---"))]
    print("DEPENDENCIES.md is out of date: %d line(s) differ from what the lockfiles and this machine give%s."
          % (len(changed), note))
    for line in changed[:20]:
        print("  " + (line if len(line) <= 200 else line[:197] + "..."))
    if len(changed) > 20:
        print("  ... and %d more" % (len(changed) - 20))
    print("Run: %s" % HOW_TO_RUN)
    return 1


# --- LICENSES/ ---------------------------------------------------------------------------------------------------
@dataclass
class Missing:
    what: str                # the component or text that is missing
    why: str
    add_as: str              # file name under LICENSES/added/ that settles it
    standard: str = ""       # key in STANDARD_TEXTS when the file must be that standard text
    blocks_distribution: bool = True


def safe_name(ecosystem: str, name: str, version: str, taken: set[str]) -> str:
    stem = re.sub(r"-{2,}", "-", re.sub(r"[^A-Za-z0-9._]+", "-", "%s-%s-%s" % (ecosystem, name, version))).strip("-.")
    if stem.lower() in taken:
        stem += "-" + hashlib.sha256(("%s %s" % (name, version)).encode()).hexdigest()[:8]
    taken.add(stem.lower())
    return stem + ".txt"


def licence_sources(package: Package) -> list[Path]:
    """The licence files a package itself ships, in a fixed order: its own first, then those of code it bundles."""
    found: list[Path] = []
    for folder in package.folders:
        if package.ecosystem == "python":
            record = folder / "RECORD"
            listed = [line.split(",")[0] for line in read_text(record).splitlines()] if record.is_file() else []
            inside = [folder.parent / entry for entry in listed if entry.startswith(folder.name + "/")]
            inside += [p for p in folder.rglob("*") if p.is_file()]          # also files RECORD does not list
            for path in sorted(set(inside), key=lambda p: p.as_posix().lower()):
                parts = path.relative_to(folder).parts
                if path.is_file() and (parts[0] in ("licenses", "license_files") or (len(parts) == 1 and LICENCE_FILE.match(parts[0]))):
                    found.append(path)
        else:
            own = sorted((p for p in folder.iterdir() if is_licence_file(p)), key=lambda p: p.name.lower())
            bundled = sorted((p for p in folder.rglob("*") if p.parent != folder and is_licence_file(p)
                              and "node_modules" not in p.relative_to(folder).parts), key=lambda p: p.as_posix().lower())
            found += own + bundled
            if (folder / "versions.json").is_file() and (folder / "README.md").is_file():
                found.append(folder / "README.md")        # sharp's binaries: the README is the notice for the bundled libraries
        if found:
            break
    return found


def text_file(title: str, declared: str, sources: list[Path]) -> str:
    out = [title, "Licence as declared: " + declared,
           "Copied by scripts/inventory.py from the file(s) named below, as installed. Only line endings were normalised.", ""]
    for source in sources:
        out += ["=" * 100, "From: " + rel(source), "=" * 100, "", read_text(source).strip("\n"), ""]
    return "\n".join(out)


def sbom_summary(package: Package) -> tuple[int, list[str]] | None:
    for folder in package.folders:
        for sbom in sorted(folder.glob("sboms/*.json")):
            components = json.loads(sbom.read_text(encoding="utf-8")).get("components", [])
            licences = sorted({entry.get("expression") or entry.get("license", {}).get("id") or entry.get("license", {}).get("name") or "?"
                               for c in components for entry in c.get("licenses", [])})
            return len(components), licences
    return None


def build_licences(inv: Inventory | None = None, added_dir: Path | None = None) -> dict[str, str]:
    """Every generated file of LICENSES/ as {relative name: text}. Reads only files that are on this machine."""
    inv = inv or gather()
    added_dir = added_dir if added_dir is not None else LICENSES / ADDED
    files: dict[str, str] = {}
    copied: list[str] = []               # every source text copied, to look for whole standard texts among them
    taken: set[str] = set()
    missing: list[Missing] = []
    readme: list[str] = []

    def table(header: str, rows: list[tuple]) -> list[str]:
        columns = header.count("|") - 1
        return [header, "|" + "---|" * columns] + ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]

    def collect(ecosystem: str, name: str, version: str, declared: str, sources: list[Path], label: str) -> tuple[str, str]:
        stem = safe_name(ecosystem, name, version, taken)
        if not sources:
            return stem, ""
        files[stem] = text_file("%s %s (%s)" % (name, version, label), declared, sources)
        copied.extend(read_text(s) for s in sources)
        return stem, "[`%s`](%s)" % (stem, stem.replace(" ", "%20"))

    # Toolchain
    tool_rows = []
    for tool in inv.tools:
        stem = tool.key + ".txt"
        taken.add(tool.key.lower())
        role = {"runs": "runs the product", "ships": "ships with exported games", "setup": "setup only"}[tool.role]
        if tool.sources:
            files[stem] = text_file("%s %s (toolchain, downloaded into .tools/ by scripts/setup.ps1)" % (tool.name, tool.version),
                                    tool.declared, tool.sources)
            copied.extend(read_text(s) for s in tool.sources)
            where = "[`%s`](%s)" % (stem, stem)
        else:
            where = "**missing** (see Missing texts)"
            missing.append(Missing("%s %s" % (tool.name, tool.version), tool.missing, stem,
                                   blocks_distribution=tool.role != "setup"))
        tool_rows.append((tool.name, tool.version, tool.declared, role, where))

    # npm and Python packages that run with the product and are installed here
    def package_rows(packages: list[Package], ecosystem: str, label: str) -> list[tuple]:
        rows = []
        for package in packages:
            sources = licence_sources(package)
            stem, where = collect(ecosystem, package.name, package.version, package.licence, sources, label)
            if not where:
                where = "**missing** (see Missing texts)"
                missing.append(Missing("%s %s (%s)" % (package.name, package.version, ecosystem),
                                       "The installed package holds no licence file; its metadata declares `%s`." % package.licence, stem))
            rows.append((package.name, package.version, package.licence, where, len(sources)))
        return rows

    npm_rows = package_rows([p for p in inv.npm if p.collected], "npm", "npm package, web application")
    python_rows = package_rows([p for p in inv.python if p.collected and p.role == "runtime"], "python",
                               "Python package, local platform API")
    optional_rows = {group: package_rows([p for p in inv.python if p.collected and p.group == group], "python",
                                         "Python package, optional group %s" % group)
                     for group in sorted({p.group for p in inv.python if p.role == "optional"})}

    # Fonts committed in this repository (no version is recorded for them, so the file name has none)
    font_rows = []
    fonts_dir = ROOT / "assets" / "fonts"
    for folder in sorted(p for p in fonts_dir.iterdir() if p.is_dir()) if fonts_dir.is_dir() else []:
        sources = sorted(p for p in folder.iterdir() if p.is_file() and (p.name.upper().startswith("OFL") or is_licence_file(p)))
        if not sources:
            continue
        declared = "OFL-1.1" if "SIL Open Font License, Version 1.1" in " ".join(read_text(sources[0]).split()) else "see the text"
        stem = safe_name("font", folder.name, "", taken)
        files[stem] = text_file("%s (font family, files in %s and copies of them in the web app and runtime)" % (folder.name, rel(folder)),
                                declared, sources)
        font_rows.append((folder.name, declared, "[`%s`](%s)" % (stem, stem), rel(sources[0])))

    # Libraries inside prebuilt binaries
    bundle_sections: list[str] = []
    for bundle in inv.bundles:
        p = bundle.package
        lgpl, mpl = bundle.named(is_lgpl), bundle.named(is_mpl11)
        others = bundle.named(lambda licence: not is_lgpl(licence) and not is_mpl11(licence))
        bundle_sections += ["", "### Libraries inside `%s` %s" % (p.name, p.version), ""]
        bundle_sections += wrap("The package is declared `%s`. Its `lib/` folder holds %s. Its `versions.json` and README "
                                "(both copied into this package's text file above) list these libraries; the licences are as "
                                "that README states them." % (p.licence, ", ".join("`%s`" % d for d in bundle.dlls) or "no DLLs"), indent="")
        bundle_sections += [""] + table("| Library | Version | Licence (as the package README states it) |",
                                        [(n, v or "not stated", licence) for n, v, licence in bundle.libraries])
        needed = []
        if lgpl:
            needed += [("LGPL-3.0", "these libraries are under it: " + ", ".join(lgpl)),
                       ("GPL-3.0", "the LGPL version 3 is written as additions to it and refers to it")]
        if mpl:
            needed += [("MPL-1.1", "these libraries are under it: " + ", ".join(mpl))]
        for key, reason in needed:
            if any(is_standard_text(text, key) for text in copied):
                continue
            missing.append(Missing("%s (for `%s` %s)" % (STANDARD_TEXTS[key][1], p.name, p.version),
                                   "Needed because %s. This text is not in the package and was not found in any "
                                   "licence file collected from this machine." % reason, key + ".txt", standard=key))
        if others:
            missing.append(Missing("Copyright and licence notices of the other libraries inside `%s` %s" % (p.name, p.version),
                                   "The package states their licences in its README but ships none of their notices: %s."
                                   % ", ".join(others), "sharp-libvips-third-party-notices.txt"))
        if lgpl:
            missing.append(Missing("Source offer for the LGPL libraries inside `%s` %s" % (p.name, p.version),
                                   "The LGPL asks that recipients can get the source of these libraries (%s). Nothing in "
                                   "the installed tree says where; record it (they are built by the sharp-libvips project)."
                                   % ", ".join(lgpl), "sharp-libvips-source.txt"))

    # Compiled Python packages that list bundled components
    sbom_rows = []
    for package in [p for p in inv.python if p.collected]:
        summary = sbom_summary(package)
        if summary:
            sbom_rows.append((package.name, package.version, summary[0], ", ".join(summary[1])))
            missing.append(Missing("Licence texts of the %d components listed in the bill of materials of %s %s (python)"
                                   % (summary[0], package.name, package.version),
                                   "The compiled wheel lists them in its `sboms/` file but ships only its own licence text.",
                                   "python-%s-%s-components.txt" % (package.name, package.version), blocks_distribution=False))

    # Texts a person added: kept, listed, and they settle the matching missing entry
    added = {p.name: p for p in sorted(added_dir.iterdir()) if p.is_file()} if added_dir.is_dir() else {}
    open_items, settled = [], []
    for item in missing:
        path = added.get(item.add_as)
        if path is not None:
            text = read_text(path)
            good = len(text.strip()) >= 200 and (not item.standard or is_standard_text(text, item.standard))
            note = "" if good else " A file `%s/%s` exists but is too short or is not that text." % (ADDED, item.add_as)
            (settled if good else open_items).append((item, note))
        else:
            open_items.append((item, ""))
    # A toolchain text settled by a file in added/ is linked from its row instead of being shown as missing.
    settled_files = {item.add_as for item, _ in settled}
    tool_rows = [row[:4] + ("[`%s/%s`](%s/%s)" % (ADDED, tool.key + ".txt", ADDED, tool.key + ".txt"),)
                 if row[4].startswith("**missing**") and tool.key + ".txt" in settled_files else row
                 for tool, row in zip(inv.tools, tool_rows)]
    # The same for a package whose installed copy holds no licence file.
    settled_names = {item.what: item.add_as for item, _ in settled}
    def settle(rows: list[tuple], ecosystem: str) -> list[tuple]:
        out = []
        for row in rows:
            stem = settled_names.get("%s %s (%s)" % (row[0], row[1], ecosystem))
            if row[3].startswith("**missing**") and stem:
                row = row[:3] + ("[`%s/%s`](%s/%s)" % (ADDED, stem, ADDED, stem),) + row[4:]
            out.append(row)
        return out
    npm_rows, python_rows = settle(npm_rows, "npm"), settle(python_rows, "python")
    optional_rows = {group: settle(rows, "python") for group, rows in optional_rows.items()}

    readme += ["# Licence texts", ""]
    readme += wrap("Generated by `scripts/inventory.py --licences`. It copies the licence files of everything that runs or "
                   "ships with Kiln from what is installed on this machine (`.tools/`, `.venv/`, "
                   "`apps/platform-web/node_modules/`) and the font licences from `assets/fonts/`: nothing is downloaded and "
                   "nothing is typed in. One file per package, "
                   "named `<ecosystem>-<name>-<version>.txt`; each starts with the file(s) it was copied from, and only line "
                   "endings were normalised. Licences are as declared by each package and have not been legally reviewed. "
                   "A text that is not on this machine is not here either: see [Missing texts](#missing-texts). Development-only "
                   "tools are listed in [DEPENDENCIES.md](../DEPENDENCIES.md) and their texts are not copied.", indent="")
    readme += ["", "## Missing texts", ""]
    if open_items:
        readme += wrap("These texts are **not in this folder** because no file on this machine holds them. To settle one, "
                       "put the text in `LICENSES/%s/` under the name given and run the script again; it never writes "
                       "these itself." % ADDED, indent="")
        readme += [""]
        for blocking in (True, False):
            chosen = [(item, extra) for item, extra in open_items if item.blocks_distribution == blocking]
            if not chosen:
                continue
            readme += ["Must be added before any distribution:" if blocking else "Lower priority (setup-only tools and compiled-in components):", ""]
            for item, extra in chosen:
                readme += wrap("- **%s.** %s%s Add as `%s/%s`." % (item.what, item.why, extra, ADDED, item.add_as))
            readme += [""]
    else:
        readme += ["None: every component below has its text in this folder.", ""]
    if added:
        readme += ["## Added by hand", ""]
        readme += wrap("Files in `LICENSES/%s/` were supplied by a person, not collected by the script, which only lists them." % ADDED, indent="")
        readme += [""] + table("| File | Settles |", [("[`%s/%s`](%s/%s)" % (ADDED, name, ADDED, name),
                                                       next((item.what for item, _ in settled if item.add_as == name), "nothing on the missing list"))
                                                      for name in sorted(added)]) + [""]
    readme += ["## Toolchain", ""] + table("| Component | Version | Licence (as declared) | Role | Text |", tool_rows)
    readme += ["", "## Web application: npm packages (%d)" % len(npm_rows), ""]
    readme += wrap("Production packages installed here. \"Files\" counts the licence files copied into the text file: the "
                   "package's own, then those of code it bundles (for example `next/dist/compiled/`).", indent="")
    readme += [""] + table("| Package | Version | Licence (as declared) | Text | Files |", npm_rows) + bundle_sections
    readme += ["", "## Local platform API: Python packages (%d)" % len(python_rows), ""]
    readme += table("| Package | Version | Licence (as declared) | Text | Files |", python_rows)
    for group, rows in optional_rows.items():
        absent = [p.name for p in inv.python if p.group == group and not p.installed and p.installed_cell != "no (other platform)"]
        readme += ["", "## Optional Python group `%s` (%d)" % (group, len(rows)), ""]
        if absent:
            readme += wrap("Not installed here, so not collected: %s." % ", ".join("`%s`" % n for n in absent), indent="") + [""]
        if rows:
            readme += table("| Package | Version | Licence (as declared) | Text | Files |", rows)
    if sbom_rows:
        readme += ["", "## Compiled Python packages that list bundled components", ""]
        readme += wrap("These wheels carry a software bill of materials (`sboms/` in their `dist-info`). The licences are as "
                       "that file declares them; the components' texts are not in the wheel.", indent="")
        readme += [""] + table("| Package | Version | Components | Licences declared for them |", sbom_rows)
    if font_rows:
        readme += ["", "## Fonts", ""]
        readme += wrap("Committed in this repository under `assets/fonts/`; the same text also sits next to the copies in "
                       "`apps/game-runtime/assets/fonts/`.", indent="")
        readme += [""] + table("| Family | Licence (as its text states) | Text | Copied from |", font_rows)
    skipped_dev = sum(1 for p in inv.npm + inv.python if p.role == "dev" and p.installed)
    skipped_absent = sum(1 for p in inv.npm + inv.python if not p.installed)
    readme += ["", "## Not collected", ""]
    readme += wrap("- %d installed development-only packages (tests, type checking, browsers for tests): listed in "
                   "DEPENDENCIES.md, texts not copied." % skipped_dev)
    readme += wrap("- %d lockfile entries that are not installed here (builds for other platforms, optional groups)." % skipped_absent)
    readme += wrap("- The packages bundled inside npm itself (`.tools/node-*/node_modules/npm/node_modules/`): setup-time only.")
    readme += [""]
    files["README.md"] = "\n".join(readme)

    here = [str(ROOT), ROOT.as_posix(), str(Path.home()), Path.home().as_posix()]
    for name, text in files.items():
        for folder in here:
            if folder.lower() in text.lower():
                raise SystemExit("refusing to write LICENSES/%s: it would contain this computer's folder path" % name)
    return files


def generated_on_disk() -> dict[str, bytes]:
    if not LICENSES.is_dir():
        return {}
    return {p.name: p.read_bytes() for p in sorted(LICENSES.iterdir()) if p.is_file()}


def write_licences(inv: Inventory) -> int:
    files = build_licences(inv)
    LICENSES.mkdir(exist_ok=True)
    before = generated_on_disk()
    written = 0
    for name, text in sorted(files.items()):
        data = text.encode("utf-8")
        if before.get(name) != data:
            (LICENSES / name).write_bytes(data)
            written += 1
    removed = [name for name in before if name not in files]
    for name in removed:
        (LICENSES / name).unlink()
    size = sum(len(t.encode("utf-8")) for t in files.values())
    print("LICENSES/: %d files, %d bytes (%d written, %d removed)" % (len(files), size, written, len(removed)))
    return 0


def check_licences(inv: Inventory) -> int:
    if cannot_check(inv):
        return 1
    files = {name: text.encode("utf-8") for name, text in build_licences(inv).items()}
    disk = generated_on_disk()
    # Two things a correct setup may have differently and this machine then cannot regenerate: the texts of an optional
    # Python group that is not installed here, and the text of another patch release of the uv-managed CPython.
    absent = inv.optional_absent()
    tolerated = {name for name in disk for p in absent if name.lower().startswith(("python-%s-" % p.name).lower())}
    cpython = {name for name in list(files) + list(disk) if name.startswith("tool-cpython-%s." % inv.python_pinned)}
    if len(cpython) > 1:
        tolerated |= cpython
        absent = absent or ["another CPython patch release"]
    problems = ["missing: " + n for n in sorted(files) if n not in disk and n not in tolerated]
    problems += ["not generated any more: " + n for n in sorted(disk) if n not in files and n not in tolerated]
    problems += ["differs: " + n for n in sorted(files) if n in disk and disk[n] != files[n] and not (absent and n == "README.md")]
    if problems:
        print("LICENSES/ is out of date: %d file(s)." % len(problems))
        for line in problems[:20]:
            print("  " + line)
        print("Run: %s --licences" % HOW_TO_RUN)
        return 1
    print("LICENSES/ is up to date: %d files%s" % (len(files), " (an optional group or the same CPython patch release is not installed here: "
                                                    "those texts and README.md were not verified)" if absent else ""))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write or check DEPENDENCIES.md, or the LICENSES/ folder.")
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 when the file(s) on disk are out of date")
    parser.add_argument("--licences", "--licenses", action="store_true", help="work on LICENSES/ instead of DEPENDENCIES.md")
    args = parser.parse_args(argv)
    inv = gather()
    if args.licences:
        return check_licences(inv) if args.check else write_licences(inv)
    if args.check:
        return check_dependencies(inv)
    text = render_dependencies(inv)
    DEPENDENCIES.write_bytes(text.encode("utf-8"))
    absent = sorted({p.group for p in inv.optional_absent()})
    if absent:
        print("warning: optional group(s) %s not installed here; their rows say \"no\" and carry no licence." % ", ".join(absent))
    print("DEPENDENCIES.md: %d tools, %d Python packages, %d npm packages" % (len(inv.tools), len(inv.python), len(inv.npm)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
