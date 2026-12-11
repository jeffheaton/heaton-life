"""Equal-area event marks and transport on the unit sphere."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .dynamics import ConnectedBiosphere
    from .physics import PlanetConfig

from functools import lru_cache
from math import ceil, pi, sqrt

from heaton_life.core.detmath import asin, cos, sin


def proposal_cell(word: int, bands: int, sectors: int) -> int:
    """Bin one PCG32 word on a validated mesh, preserving the historical 4×8 assignment."""
    # The top five bits select a reference tile. The remaining 27 bits
    # independently locate the point within that tile on each axis.
    latitude_rank = ((word >> 30) << 14) | ((word >> 13) & 0x3FFF)
    longitude_rank = (((word >> 27) & 7) << 13) | (word & 0x1FFF)
    # Use the midpoint of each of the 65,536 strata on sin(latitude) and longitude.
    row = ((2 * latitude_rank + 1) * bands) >> 17
    column = ((2 * longitude_rank + 1) * sectors) >> 17
    return row * sectors + column


@lru_cache(maxsize=64)
def spherical_conductances(
    bands: int, sectors: int
) -> tuple[tuple[tuple[int, int, float], ...], float]:
    """Unit-sphere finite-volume edges and maximum outgoing weight per unit diffusivity."""
    du, dl = 2.0 / bands, 2 * pi / sectors
    bonds = []
    maximum = 0.0
    previous = 0.0
    for row in range(bands):
        center = -1 + (row + 0.5) * du
        face = -1 + (row + 1) * du
        east = 1 / ((1 - center * center) * dl * dl)
        north = (1 - face * face) / (du * du) if row + 1 < bands else 0.0
        maximum = max(maximum, 2 * east + previous + north)
        for col in range(sectors):
            i = row * sectors + col
            bonds.append((i, row * sectors + (col + 1) % sectors, east))
            if north:
                bonds.append((i, i + sectors, north))
        previous = north
    return tuple(bonds), maximum


def disperse_on_sphere(
    config: PlanetConfig,
    density: list[float],
    h: float,
    mobility: float,
    habitat: list[float] | None = None,
) -> None:
    """Simultaneously exchange biomass on symmetric faces with a positive explicit step."""
    bonds, maximum = spherical_conductances(config.bands, config.sectors)
    diffusivity = (4 * pi * 0.012 / 24) * mobility
    passes = max(1, ceil(2 * maximum * diffusivity * h))
    scale = diffusivity * h / passes
    for _ in range(passes):
        before = density[:]
        for i, j, weight in bonds:
            difference = before[i] - before[j]
            if habitat is not None:
                difference = before[i] * (0.06 + 0.94 * habitat[j]) - before[j] * (
                    0.06 + 0.94 * habitat[i]
                )
            moved = (scale * weight) * difference
            density[i] -= moved
            density[j] += moved


@lru_cache(maxsize=64)
def directional_contacts(bands: int, sectors: int) -> tuple[tuple[int, int, int, float], ...]:
    """Return valid directed contacts in checkpoint ledger order, with inverse arc lengths."""
    latitude = [asin(-1 + (2 * row + 1) / bands) for row in range(bands)]
    edges = []
    for row in range(bands):
        start = row * sectors
        east = 1 / (2 * asin(cos(latitude[row]) * sin(pi / sectors)))
        for col in range(sectors):
            i = start + col
            edges.append((i, start + (col - 1) % sectors, 0, east))
            edges.append((i, start + (col + 1) % sectors, 1, east))
            if row > 0:
                edges.append((i, i - sectors, 2, 1 / (latitude[row] - latitude[row - 1])))
            if row + 1 < bands:
                edges.append((i, i + sectors, 3, 1 / (latitude[row + 1] - latitude[row])))
    return tuple(edges)


KNOWLEDGE_SPEED = 0.02 * sqrt(4 * pi / 24)


def copy_knowledge_on_sphere(
    config: PlanetConfig,
    bio: ConnectedBiosphere,
    contacts: list[float],
    h: float,
    communication: list[float] | None = None,
) -> None:
    """Copy only upward knowledge differences, with a first-order physical contact speed."""
    weights = []
    totals = [0.0] * len(contacts)
    for i, j, slot, inverse_distance in directional_contacts(config.bands, config.sectors):
        rate = KNOWLEDGE_SPEED * inverse_distance * min(contacts[i], contacts[j])
        if communication is not None:
            a, b = communication[i], communication[j]
            rate *= 1 + min(a / (0.08 + a), b / (0.08 + b))
        if rate:
            totals[i] += rate
            weights.append((i, j, slot, rate))
    passes = max(1, ceil(2 * max(totals) * h))
    dt = h / passes
    for _ in range(passes):
        before = bio.knowledge[:]
        for i, j, slot, rate in weights:
            copied = dt * rate * max(0.0, before[j] - before[i])
            bio.knowledge[i] += copied
            bio.knowledge_received[4 * i + slot] += copied
