"""Remove this computer's folder names from evidence files, so a Windows user name is never committed.

    .venv\\Scripts\\python.exe scripts\\scrub_evidence.py

The checkout folder becomes <repo> and the user's home folder becomes <home>, in every text file under
artifacts/evidence (and any extra paths given). Line endings and everything else are left as they are.
scripts/test.ps1 and scripts/export.ps1 run this last.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = {".txt", ".json", ".md", ".xml", ".log", ".csv"}


def variants(path: Path) -> list[str]:
    """The ways one folder is written: backslashes, forward slashes, doubled backslashes (JSON), /c/ style."""
    plain = str(path)
    forward = plain.replace("\\", "/")
    out = [plain.replace("\\", "\\\\"), plain, forward]
    if len(forward) > 2 and forward[1] == ":":
        out.append("/" + forward[0].lower() + forward[2:])
    return out


def scrub_text(text: str, repo: Path = ROOT, home: Path | None = None) -> str:
    home = home or Path.home()
    for folder, label in ((repo, "<repo>"), (home, "<home>")):          # the longer path first: the checkout is inside home
        for written in variants(folder):
            text = re.sub(re.escape(written), lambda _m: label, text, flags=re.IGNORECASE)
    return text


def scrub_file(path: Path) -> bool:
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    cleaned = scrub_text(text)
    if cleaned == text:
        return False
    path.write_bytes(cleaned.encode("utf-8"))
    return True


def main(extra: list[str]) -> int:
    targets = [ROOT / "artifacts" / "evidence", *(Path(p) for p in extra)]
    changed = 0
    for target in targets:
        files = [target] if target.is_file() else [p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in TEXT]
        changed += sum(scrub_file(p) for p in files)
    print("scrubbed %d file(s)" % changed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
