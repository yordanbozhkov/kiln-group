"""World generation: determinism (AC09), structure and reachability invariants."""
import pytest

from quanta_engine import worldgen

BASE = {"seed": 408127, "generator_version": "0.1.0", "catalogue_version": "0.1.0", "size_m": 256, "biome": "forest",
        "elevation_m": 12, "vegetation_density": 0.6, "lighting": "day", "spawn": [0, 0, 0]}


@pytest.mark.parametrize("biome", ["forest", "island", "industrial"])
def test_same_config_same_canonical_world(biome):
    cfg = dict(BASE, biome=biome)
    a, b = worldgen.generate(cfg), worldgen.generate(dict(cfg))      # two independent, uncached generations
    assert a.world_sha256 == b.world_sha256
    assert a.terrain_bytes() == b.terrain_bytes()
    assert a.props == b.props and a.chunk_hashes == b.chunk_hashes


def test_known_world_hash_is_stable_across_runs():
    # Golden value recorded on 2026-12-12 (Windows x64, CPython 3.13). A change here means the generator
    # changed behaviour and GENERATOR_VERSION must be bumped.
    assert worldgen.generate(BASE).world_sha256 == "6230fc000a9bbb39e50df3dd8c2c04dc6c81f92489e55478d38aab8aa149bd21"


def test_different_seed_or_setting_changes_world():
    base = worldgen.generate(BASE).world_sha256
    assert worldgen.generate(dict(BASE, seed=408128)).world_sha256 != base
    assert worldgen.generate(dict(BASE, vegetation_density=0.3)).world_sha256 != base
    assert worldgen.generate(dict(BASE, elevation_m=20)).world_sha256 != base


def test_lighting_changes_hash_but_not_terrain():
    a, b = worldgen.generate(BASE), worldgen.generate(dict(BASE, lighting="dusk"))
    assert a.terrain_bytes() == b.terrain_bytes() and a.props == b.props
    assert [c["sha256"] for c in a.chunk_hashes] == [c["sha256"] for c in b.chunk_hashes]


def test_density_change_preserves_terrain_chunks_heights():
    a, b = worldgen.generate(BASE), worldgen.generate(dict(BASE, vegetation_density=0.1))
    assert a.heights_cm == b.heights_cm and len(b.props) < len(a.props)


@pytest.mark.parametrize("size", [256, 512])
def test_dimensions_and_storage(size):
    w = worldgen.generate(dict(BASE, size_m=size, vegetation_density=0.2))
    assert w.n == size // 2 + 1 and len(w.heights_cm) == w.n * w.n
    assert len(w.terrain_bytes()) == w.n * w.n * 2
    assert len(w.chunk_hashes) == (size // 64) ** 2
    assert all(abs(p[1]) <= size * 50 and abs(p[3]) <= size * 50 for p in w.props)


def test_island_spawn_is_dry_and_connected():
    w = worldgen.generate(dict(BASE, biome="island"))
    assert w.water_level_cm == 0 and w.spawn_cm[1] > 100
    assert sum(w.reachable()) > 500
    assert not w.is_reachable(126, 126, 3)          # corner is open sea


def test_props_avoid_spawn_structures_and_water():
    for biome in ("forest", "island", "industrial"):
        w = worldgen.generate(dict(BASE, biome=biome))
        for asset_id, x, y, z, rot, scale in w.props:
            assert (x / 100) ** 2 + (z / 100) ** 2 >= 49
            assert not w.inside_structure(x / 100, z / 100, 1.4)
            if w.water_level_cm is not None:
                assert y >= w.water_level_cm + 50
            assert 0 <= rot < 360 and 800 <= scale < 1300


def test_unsupported_versions_refused():
    with pytest.raises(ValueError):
        worldgen.generate(dict(BASE, generator_version="9.9.9"))
