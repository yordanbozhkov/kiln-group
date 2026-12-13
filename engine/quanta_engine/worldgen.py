"""Deterministic seeded world generation (generator 0.1.0).

Pipeline: terrain height -> water boundary -> structure sites with flattening -> vegetation/props ->
walkability. All randomness comes from integer hashes keyed by (seed, layer, chunk); stored output is
integer centimetres, so the canonical data is identical for the same config and generator version.
Only +, -, *, / and sqrt (all correctly rounded in IEEE-754) are used on floats.
"""
from __future__ import annotations

import math
import struct
import threading
from collections import deque
from dataclasses import dataclass, field

from . import CATALOGUE_VERSION, GENERATOR_VERSION
from .canonical import canonical_hash
from . import catalogue

CELL_M = 2
CHUNK_M = 64
HEIGHT_BASE_CM = -10000          # stored uint16 = height_cm - HEIGHT_BASE_CM
MAX_STEP_M = 1.5                 # max height change per 2 m step that the player controller can walk
WADE_DEPTH_M = 0.6               # water deeper than this is not traversable
_M32 = 0xFFFFFFFF
_LAYER_TERRAIN, _LAYER_STRUCT, _LAYER_PROPS = 11, 23, 37


def _mix(*vals: int) -> int:
    h = 0x9E3779B9
    for v in vals:
        h = (h ^ (v & _M32)) & _M32
        h = (h * 0x85EBCA6B) & _M32
        h ^= h >> 13
        h = (h * 0xC2B2AE35) & _M32
        h ^= h >> 16
    return h


class Rng:
    """Small deterministic xorshift32 stream keyed by integers."""

    def __init__(self, *keys: int):
        self.state = _mix(*keys) or 0x1234567

    def u32(self) -> int:
        x = self.state
        x ^= (x << 13) & _M32
        x ^= x >> 17
        x ^= (x << 5) & _M32
        self.state = x
        return x

    def unit(self) -> float:
        return self.u32() / 4294967296.0

    def below(self, n: int) -> int:
        return self.u32() % n

    def weighted(self, pairs: list) -> str:
        total = sum(w for _, w in pairs)
        r = self.below(total)
        for name, w in pairs:
            if r < w:
                return name
            r -= w
        return pairs[-1][0]


def _smooth(t: float) -> float:
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return t * t * (3.0 - 2.0 * t)


def _lattice(seed: int, ix: int, iz: int, salt: int) -> float:
    return _mix(seed, salt, ix + 0x8000, iz + 0x8000) / 4294967296.0


def _value_noise(seed: int, x: float, z: float, salt: int) -> float:
    ix, iz = math.floor(x), math.floor(z)
    fx, fz = _smooth(x - ix), _smooth(z - iz)
    a, b = _lattice(seed, ix, iz, salt), _lattice(seed, ix + 1, iz, salt)
    c, d = _lattice(seed, ix, iz + 1, salt), _lattice(seed, ix + 1, iz + 1, salt)
    top = a + (b - a) * fx
    bottom = c + (d - c) * fx
    return top + (bottom - top) * fz


def _fbm(seed: int, x: float, z: float, base_m: float, octaves: int) -> float:
    total, amp, norm, freq = 0.0, 1.0, 0.0, 1.0 / base_m
    for o in range(octaves):
        total += amp * _value_noise(seed, x * freq, z * freq, _LAYER_TERRAIN + o)
        norm += amp
        amp *= 0.5
        freq *= 2.0
    return total / norm


@dataclass
class World:
    config: dict
    size: int
    n: int                                  # samples per side
    heights_cm: list[int]                   # row-major, index = j * n + i  (i -> x, j -> z)
    water_level_cm: int | None
    spawn_cm: tuple[int, int, int]
    structures: list[dict] = field(default_factory=list)
    props: list[tuple] = field(default_factory=list)   # (asset_id, x_cm, y_cm, z_cm, rot_deg, scale_permille)
    chunk_hashes: list[dict] = field(default_factory=list)
    world_sha256: str = ""
    _reach: bytearray | None = None

    # -- sampling -----------------------------------------------------------------------------
    def vertex(self, x: float, z: float) -> tuple[int, int]:
        half = self.size / 2.0
        i = int(round((x + half) / CELL_M))
        j = int(round((z + half) / CELL_M))
        return max(0, min(self.n - 1, i)), max(0, min(self.n - 1, j))

    def in_bounds(self, x: float, z: float, margin: float = 0.0) -> bool:
        half = self.size / 2.0 - margin
        return -half <= x <= half and -half <= z <= half

    def height_m(self, x: float, z: float) -> float:
        """Bilinear terrain height in metres (matches the runtime's sampler)."""
        half = self.size / 2.0
        gx = min(max((x + half) / CELL_M, 0.0), self.n - 1.000001)
        gz = min(max((z + half) / CELL_M, 0.0), self.n - 1.000001)
        i, j = int(gx), int(gz)
        fx, fz = gx - i, gz - j
        h = self.heights_cm
        n = self.n
        a, b = h[j * n + i], h[j * n + i + 1]
        c, d = h[(j + 1) * n + i], h[(j + 1) * n + i + 1]
        top = a + (b - a) * fx
        bottom = c + (d - c) * fx
        return (top + (bottom - top) * fz) / 100.0

    def water_m(self) -> float | None:
        return None if self.water_level_cm is None else self.water_level_cm / 100.0

    def inside_structure(self, x: float, z: float, pad: float = 0.0) -> bool:
        for s in self.structures:
            if abs(x - s["x_cm"] / 100.0) <= s["half"][0] + pad and abs(z - s["z_cm"] / 100.0) <= s["half"][1] + pad:
                return True
        return False

    # -- walkability ---------------------------------------------------------------------------
    def _vertex_open(self, i: int, j: int) -> bool:
        h = self.heights_cm[j * self.n + i]
        if self.water_level_cm is not None and h < self.water_level_cm - WADE_DEPTH_M * 100:
            return False
        half = self.size / 2.0
        x, z = i * CELL_M - half, j * CELL_M - half
        for s in self.structures:
            if s["enterable"]:
                continue
            if abs(x - s["x_cm"] / 100.0) <= s["half"][0] + 0.3 and abs(z - s["z_cm"] / 100.0) <= s["half"][1] + 0.3:
                return False
        return True

    def reachable(self) -> bytearray:
        """Flood fill from spawn over the 2 m vertex grid; 1 = walkable and connected to spawn."""
        if self._reach is not None:
            return self._reach
        n = self.n
        reach = bytearray(n * n)
        si, sj = self.vertex(self.spawn_cm[0] / 100.0, self.spawn_cm[2] / 100.0)
        if not self._vertex_open(si, sj):
            self._reach = reach
            return reach
        open_cache = bytearray(n * n)  # 0 unknown, 1 open, 2 closed
        queue = deque([(si, sj)])
        reach[sj * n + si] = 1
        h = self.heights_cm
        step_cm = MAX_STEP_M * 100
        diag_cm = step_cm * 1.41421356
        while queue:
            i, j = queue.popleft()
            here = h[j * n + i]
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                a, b = i + di, j + dj
                if a < 0 or b < 0 or a >= n or b >= n:
                    continue
                k = b * n + a
                if reach[k]:
                    continue
                if abs(h[k] - here) > (diag_cm if di and dj else step_cm):
                    continue
                state = open_cache[k]
                if state == 0:
                    state = 1 if self._vertex_open(a, b) else 2
                    open_cache[k] = state
                if state == 2:
                    continue
                reach[k] = 1
                queue.append((a, b))
        self._reach = reach
        return reach

    def is_reachable(self, x: float, z: float, range_m: float) -> bool:
        reach = self.reachable()
        n = self.n
        ci, cj = self.vertex(x, z)
        span = int(range_m // CELL_M) + 1
        half = self.size / 2.0
        for j in range(max(0, cj - span), min(n, cj + span + 1)):
            for i in range(max(0, ci - span), min(n, ci + span + 1)):
                if reach[j * n + i]:
                    dx, dz = i * CELL_M - half - x, j * CELL_M - half - z
                    if dx * dx + dz * dz <= range_m * range_m:
                        return True
        return False

    # -- serialisation -------------------------------------------------------------------------
    def terrain_bytes(self) -> bytes:
        return struct.pack("<%dH" % len(self.heights_cm), *[v - HEIGHT_BASE_CM for v in self.heights_cm])

    def preview(self, max_side: int = 96) -> dict:
        step = max(1, math.ceil((self.n - 1) / max_side))
        rows = []
        for j in range(0, self.n, step):
            rows.append([self.heights_cm[j * self.n + i] for i in range(0, self.n, step)])
        return {
            "size_m": self.size, "step_m": step * CELL_M, "heights_cm": rows,
            "water_level_cm": self.water_level_cm, "spawn_cm": list(self.spawn_cm),
            "structures": [{"asset_id": s["asset_id"], "x_cm": s["x_cm"], "z_cm": s["z_cm"],
                            "half_m": s["half"], "rot_deg": s["rot_deg"]} for s in self.structures],
            "prop_count": len(self.props), "world_sha256": self.world_sha256,
        }


def _base_height(cfg: dict, x: float, z: float) -> float:
    seed, biome, elev, size = cfg["seed"], cfg["biome"], float(cfg["elevation_m"]), cfg["size_m"]
    if biome == "forest":
        return elev * (0.15 + 0.85 * _fbm(seed, x, z, 72.0, 4))
    if biome == "island":
        d = math.sqrt(x * x + z * z) / (size / 2.0)
        fall = 1.0 - _smooth((d - 0.42) / 0.5)
        return -5.0 + (elev + 9.0) * fall * (0.6 + 0.4 * _fbm(seed, x, z, 56.0, 4))
    return elev * (0.2 + 0.8 * _fbm(seed, x, z, 128.0, 3))  # industrial: broad, nearly level ground


def generate(cfg: dict) -> World:
    """Generate the world for a validated world config (world.schema.json)."""
    if cfg["generator_version"] != GENERATOR_VERSION or cfg["catalogue_version"] != CATALOGUE_VERSION:
        raise ValueError("unsupported generator or catalogue version")
    size = cfg["size_m"]
    half = size / 2.0
    n = size // CELL_M + 1
    seed = cfg["seed"]
    water = 0.0 if cfg["biome"] == "island" else None
    sx = min(max(float(cfg["spawn"][0]), -half + 4), half - 4)
    sz = min(max(float(cfg["spawn"][2]), -half + 4), half - 4)

    # 1. terrain ----------------------------------------------------------------------------------
    spawn_h = _base_height(cfg, sx, sz)
    if water is not None:
        spawn_h = max(spawn_h, water + 1.5)
    heights = [0.0] * (n * n)
    for j in range(n):
        z = j * CELL_M - half
        for i in range(n):
            x = i * CELL_M - half
            h = _base_height(cfg, x, z)
            d = math.sqrt((x - sx) * (x - sx) + (z - sz) * (z - sz))
            if d < 16.0:
                w = 1.0 - _smooth((d - 6.0) / 10.0)
                h = h + (spawn_h - h) * w
            heights[j * n + i] = h

    def sample(x: float, z: float) -> float:
        gx = min(max((x + half) / CELL_M, 0.0), n - 1.000001)
        gz = min(max((z + half) / CELL_M, 0.0), n - 1.000001)
        i, j = int(gx), int(gz)
        fx, fz = gx - i, gz - j
        a, b = heights[j * n + i], heights[j * n + i + 1]
        c, d = heights[(j + 1) * n + i], heights[(j + 1) * n + i + 1]
        top = a + (b - a) * fx
        bottom = c + (d - c) * fx
        return top + (bottom - top) * fz

    # 2. structures -------------------------------------------------------------------------------
    profile = catalogue.worldgen_profile(cfg["biome"])
    want = profile["structures_per_256"] * (size // 256) ** 2
    rng = Rng(seed, _LAYER_STRUCT)
    structures: list[dict] = []
    span = int((size - 48) // 4)
    for _ in range(want * 40):
        if len(structures) >= want:
            break
        asset_id = rng.weighted(profile["structures"])
        x = (rng.below(span + 1) - span // 2) * 4.0
        z = (rng.below(span + 1) - span // 2) * 4.0
        rot = 90 if rng.below(2) else 0
        hx, hz = catalogue.footprint_half_extents(asset_id)
        if rot == 90:
            hx, hz = hz, hx
        if (x - sx) ** 2 + (z - sz) ** 2 < 20.0 ** 2:
            continue
        if any(abs(x - s["x"]) < hx + s["half"][0] + 6 and abs(z - s["z"]) < hz + s["half"][1] + 6 for s in structures):
            continue
        corners = [sample(x + ax * hx, z + az * hz) for ax in (-1, 0, 1) for az in (-1, 0, 1)]
        if max(corners) - min(corners) > 2.5:
            continue
        if water is not None and min(corners) < water + 0.8:
            continue
        pad = sum(corners) / len(corners)
        structures.append({"asset_id": asset_id, "x": x, "z": z, "pad": pad, "rot": rot, "half": [hx, hz]})
    for s in structures:  # flatten a pad under each structure with a short blend skirt
        i0 = max(0, int((s["x"] - s["half"][0] - 6 + half) // CELL_M))
        i1 = min(n - 1, int((s["x"] + s["half"][0] + 6 + half) // CELL_M) + 1)
        j0 = max(0, int((s["z"] - s["half"][1] - 6 + half) // CELL_M))
        j1 = min(n - 1, int((s["z"] + s["half"][1] + 6 + half) // CELL_M) + 1)
        for j in range(j0, j1 + 1):
            for i in range(i0, i1 + 1):
                x, z = i * CELL_M - half, j * CELL_M - half
                dx = max(0.0, abs(x - s["x"]) - s["half"][0] - 1.0)
                dz = max(0.0, abs(z - s["z"]) - s["half"][1] - 1.0)
                w = 1.0 - _smooth(math.sqrt(dx * dx + dz * dz) / 5.0)
                k = j * n + i
                heights[k] = heights[k] + (s["pad"] - heights[k]) * w

    heights_cm = [int(round(h * 100.0)) for h in heights]
    for v in heights_cm:
        if not (0 <= v - HEIGHT_BASE_CM <= 65535):
            raise ValueError("terrain height outside storable range")

    world = World(config=dict(cfg), size=size, n=n, heights_cm=heights_cm,
                  water_level_cm=None if water is None else int(water * 100), spawn_cm=(0, 0, 0))
    world.spawn_cm = (int(round(sx * 100)), int(round(world.height_m(sx, sz) * 100)), int(round(sz * 100)))
    for idx, s in enumerate(structures):
        world.structures.append({
            "id": "structure_%03d" % idx, "asset_id": s["asset_id"],
            "x_cm": int(round(s["x"] * 100)), "y_cm": int(round(world.height_m(s["x"], s["z"]) * 100)),
            "z_cm": int(round(s["z"] * 100)), "rot_deg": s["rot"], "half": s["half"],
            "enterable": bool(catalogue.assets()[s["asset_id"]]["prefab"].get("enterable", False)),
        })

    # 3. props / vegetation (4 m jittered cells per 64 m chunk; fixed draw count per cell) ----------
    density = float(cfg["vegetation_density"]) * profile["prop_factor"]
    chunks = size // CHUNK_M
    water_cm = world.water_level_cm
    props_by_chunk: dict[tuple[int, int], list] = {}
    for cz in range(chunks):
        for cx in range(chunks):
            crng = Rng(seed, _LAYER_PROPS, cx, cz)
            bucket = []
            for cell in range(256):
                roll, jx, jz = crng.unit(), crng.unit(), crng.unit()
                asset_id = crng.weighted(profile["props"])
                rot, scale = crng.below(360), 800 + crng.below(500)
                if roll >= density:
                    continue
                x = cx * CHUNK_M - half + (cell % 16) * 4 + 0.4 + jx * 3.2
                z = cz * CHUNK_M - half + (cell // 16) * 4 + 0.4 + jz * 3.2
                if not world.in_bounds(x, z, 3.0) or (x - sx) ** 2 + (z - sz) ** 2 < 49.0:
                    continue
                y = world.height_m(x, z)
                if water_cm is not None and y < water_cm / 100.0 + 0.5:
                    continue
                if abs(world.height_m(x + 1, z) - world.height_m(x - 1, z)) > 1.4 or \
                        abs(world.height_m(x, z + 1) - world.height_m(x, z - 1)) > 1.4:
                    continue
                if world.inside_structure(x, z, 1.5):
                    continue
                bucket.append((asset_id, int(round(x * 100)), int(round(y * 100)), int(round(z * 100)), rot, scale))
            props_by_chunk[(cx, cz)] = bucket
            world.props.extend(bucket)

    # 4. canonical chunk hashes ---------------------------------------------------------------------
    per = CHUNK_M // CELL_M
    for cz in range(chunks):
        for cx in range(chunks):
            hs = [heights_cm[j * n + i] for j in range(cz * per, cz * per + per + 1)
                  for i in range(cx * per, cx * per + per + 1)]
            ss = [[s["id"], s["asset_id"], s["x_cm"], s["y_cm"], s["z_cm"], s["rot_deg"]] for s in world.structures
                  if cx == min(chunks - 1, int((s["x_cm"] / 100.0 + half) // CHUNK_M))
                  and cz == min(chunks - 1, int((s["z_cm"] / 100.0 + half) // CHUNK_M))]
            digest = canonical_hash({"h": hs, "p": [list(p) for p in props_by_chunk[(cx, cz)]], "s": ss})
            world.chunk_hashes.append({"cx": cx, "cz": cz, "sha256": digest})
    world.world_sha256 = canonical_hash({
        "config": cfg, "generator_version": GENERATOR_VERSION, "catalogue_version": CATALOGUE_VERSION,
        "chunks": world.chunk_hashes, "water_level_cm": world.water_level_cm, "spawn_cm": list(world.spawn_cm),
    })
    return world


_CACHE: dict[str, World] = {}
_CACHE_ORDER: list[str] = []
_CACHE_LIMIT = 6
_CACHE_LOCK = threading.Lock()         # the API calls this from several threads; the lock guards the bookkeeping only


def generate_cached(cfg: dict) -> World:
    """Memoised generate(): worlds are pure functions of their config, so edits that do not touch the
    world settings (moving an entity, changing a recipe) validate without regenerating terrain."""
    key = canonical_hash(cfg)
    with _CACHE_LOCK:
        world = _CACHE.get(key)
    if world is None:
        world = generate(cfg)             # outside the lock: two threads may both generate the same (identical) world
        with _CACHE_LOCK:
            if key not in _CACHE:
                _CACHE[key] = world
                _CACHE_ORDER.append(key)
                while len(_CACHE_ORDER) > _CACHE_LIMIT:
                    _CACHE.pop(_CACHE_ORDER.pop(0), None)
            world = _CACHE.get(key, world)
    return world
