"""Kiln engine (package name quanta_engine kept): contracts, semantic validation, deterministic world generation and the package compiler.

Everything in this package is pure data processing. It never executes game content, never touches the
network and only writes inside directories handed to it by the caller.
"""
from pathlib import Path

SCHEMA_VERSION = "0.1.0"
RUNTIME_VERSION = "0.1.2"       # version of the Godot runtime contract this compiler targets
# 0.1.1 added optional game data: session.time_limit, entity requires_item / bonus_item / optional / heal / use and
# the "use" objective. A spec that uses any of them must declare at least this version (semantic.required_runtime).
FEATURE_RUNTIME_VERSION = "0.1.1"
# 0.1.2 added rules v2: timer.completed rules with seconds, entity_is / entity_kind_is conditions, win_session and
# fail_session actions.
RULES_RUNTIME_VERSION = "0.1.2"
BASE_RUNTIME_VERSION = "0.1.0"
GENERATOR_VERSION = "0.1.0"     # world generator algorithm version (part of every world hash)
CATALOGUE_VERSION = "0.1.0"     # built-in asset catalogue version
CANONICAL_ALGORITHM = "quanta-canonical-json-1+sha256"

REPO_ROOT = Path(__file__).resolve().parents[2]


def runtime_accepts(version: object, current: str = RUNTIME_VERSION) -> bool:
    """Whether this runtime plays a package made for `version`: the same major and minor version, and a patch that
    is the same or older. A patch release of the runtime therefore keeps every published game playable; anything
    else is refused. The Godot runtime applies the same rule when it loads a package."""
    try:
        want = [int(part) for part in str(version).split(".")]
        have = [int(part) for part in current.split(".")]
    except ValueError:
        return False
    return len(want) == 3 and len(have) == 3 and min(want) >= 0 and want[:2] == have[:2] and want[2] <= have[2]
CONTRACTS_DIR = REPO_ROOT / "contracts"
CONTENT_DIR = REPO_ROOT / "content"
