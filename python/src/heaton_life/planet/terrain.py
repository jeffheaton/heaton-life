"""Resolution-dependent continental relief at equal-area region centers."""

from __future__ import annotations

import math
from functools import lru_cache

CONTINENTAL_PROFILE = "continental-v1"
RIFT_PROFILE = "rift-seaway-v1"
DRIFT_PROFILE = "plate-drift-v2"
DRIFT_PROFILES = ("plate-drift-v1", DRIFT_PROFILE)


def _smooth(value: float) -> float:
    return value * value * (3 - 2 * value)


@lru_cache(maxsize=8192)
def _lattice(seed: int, x: int, y: int, z: int) -> float:
    # Each unsigned 32-bit lattice hash is shared with the C# engine.
    mask = 0xFFFFFFFF
    h = (seed ^ (x * 0x8DA6B343) ^ (y * 0xD8163841) ^ (z * 0xCB1AB31F)) & mask
    h = ((h ^ (h >> 16)) * 0x7FEB352D) & mask
    h = ((h ^ (h >> 15)) * 0x846CA68B) & mask
    return (h ^ (h >> 16)) * (2 / mask) - 1


def _mix(a: float, b: float, amount: float) -> float:
    return a + (b - a) * amount


def _noise(seed: int, x: float, y: float, z: float) -> float:
    i, j, k = math.floor(x), math.floor(y), math.floor(z)
    u, v, w = _smooth(x - i), _smooth(y - j), _smooth(z - k)

    def plane(k: int) -> float:
        south = _mix(_lattice(seed, i, j, k), _lattice(seed, i + 1, j, k), u)
        north = _mix(_lattice(seed, i, j + 1, k), _lattice(seed, i + 1, j + 1, k), u)
        return _mix(south, north, v)

    return _mix(plane(k), plane(k + 1), w)


def continental_relief(
    classic: list[float], bands: int, sectors: int, seed: int, *, formation_order: bool = False
) -> list[float]:
    resolution = min(bands, sectors / 2)
    if resolution <= 8:
        return classic

    def weight(low: int, high: int) -> float:
        return _smooth(min(1.0, max(0.0, (resolution - low) / (high - low))))

    strength, middle, fine = weight(8, 16), weight(10, 20), weight(18, 32)
    heights: list[float] = []
    for row in range(bands):
        y = (2 * row + 1) / bands - 1
        ring = math.sqrt(1 - y * y)
        for col in range(sectors):
            lon = 2 * math.pi * (col + 0.5) / sectors
            x, z = ring * math.cos(lon), ring * math.sin(lon)
            # Sample a rotated sphere in 3D, including across longitude zero and the poles.
            rx = (2 * x + 2 * y - z) / 3
            ry = (-2 * x + y - 2 * z) / 3
            rz = (-x + 2 * y + 2 * z) / 3
            a = 1.75 * rx + 0.40 * _noise(seed ^ 773, 2.1 * rx, 2.1 * ry, 2.1 * rz)
            b = 1.75 * ry + 0.40 * _noise(seed ^ 113, 2.1 * rx, 2.1 * ry, 2.1 * rz)
            c = 1.75 * rz + 0.40 * _noise(seed ^ 883, 2.1 * rx, 2.1 * ry, 2.1 * rz)
            h = 3.3 * _noise(seed ^ 937, a, b, c) + 0.32 * classic[row * sectors + col]
            if middle > 0:
                h += 0.75 * middle * _noise(seed ^ 2039, 2.25 * a, 2.25 * b, 2.25 * c)
                ridge = 0.45 - abs(_noise(seed ^ 2837, 3.3 * a, 3.3 * b, 3.3 * c))
                h += 0.50 * middle * ridge
            if fine > 0:
                h += 0.40 * fine * _noise(seed ^ 3467, 3.7 * a, 3.7 * b, 3.7 * c)
            heights.append(h)

    # Keep relief on a comparable kilometer scale as individual seeds and grid sizes vary.
    if formation_order:
        # Planets accumulates in geographic order. Python 3.12+ sums floats with
        # compensation; changing the last bit can alter a later founder opportunity.
        total = 0.0
        for height in heights:
            total += height
        mean = total / len(heights)
        variance = 0.0
        for height in heights:
            variance += (height - mean) * (height - mean)
        width = math.sqrt(variance / len(heights))
    else:
        mean = sum(heights) / len(heights)
        width = math.sqrt(sum((h - mean) ** 2 for h in heights) / len(heights))
    return [
        _mix(base, 3.95 * math.tanh((h - mean) / width * 1.8 / 3.95), strength)
        for base, h in zip(classic, heights)
    ]
