"""Kiln engine (package name quanta_engine kept): contracts, semantic validation, deterministic world generation and the package compiler.

Everything in this package is pure data processing. It never executes game content, never touches the
network and only writes inside directories handed to it by the caller.
"""
from pathlib import Path

SCHEMA_VERSION = "0.1.0"
RUNTIME_VERSION = "0.1.0"       # version of the Godot runtime contract this compiler targets
GENERATOR_VERSION = "0.1.0"     # world generator algorithm version (part of every world hash)
CATALOGUE_VERSION = "0.1.0"     # built-in asset catalogue version
CANONICAL_ALGORITHM = "quanta-canonical-json-1+sha256"

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACTS_DIR = REPO_ROOT / "contracts"
CONTENT_DIR = REPO_ROOT / "content"
