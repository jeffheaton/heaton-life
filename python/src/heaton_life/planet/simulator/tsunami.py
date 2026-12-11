"""Event-time coastal exposure and terrain-connected inundation on a supplied height grid."""

from __future__ import annotations

import heapq
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from heaton_life.core import detmath

from ..summation import ordered_sum
from .craters import PlanetsImpactCrater

# The coastal crest loses one meter of water level per kilometer traveled over land.
_HEAD_LOSS = 0.001


@dataclass(frozen=True, slots=True)
class PlanetsTsunami:
    sea_level_km: float
    runup_km: Mapping[int, float]
    exposed_land_fraction: Mapping[int, float]
    ground_km: Mapping[int, float]
    natural_ground_km: Mapping[int, float]
    crater_mean_km: Mapping[int, float]
    liquid_sea_regions: frozenset[int]
    craters: tuple[PlanetsImpactCrater, ...]

    @classmethod
    def from_coast(cls, web, footprint: dict[int, float], liquid: Callable[[int], bool]):
        """Estimate the flooded fraction from the region's sea-facing edges and mean slope."""
        radius = web.crater_terrain.planet_radius_km
        area = 4 * math.pi * radius * radius / web.region_count
        bands = web.region_count // web.sectors
        runup = {i: 0.012 * weight for i, weight in footprint.items()}
        exposed = {}
        for i, head in runup.items():
            row = i // web.sectors
            height = max(0.0, float(web.elevation[i]) - web.waterline)
            width_ns = radius * (
                detmath.asin(2 * (row + 1) / bands - 1) - detmath.asin(2 * row / bands - 1)
            )
            width_ew = area / width_ns
            # Neighbor order is west, east, then any south and north faces.
            faces = web.neighbors[i]
            fx = min(
                1.0,
                ordered_sum(liquid(j) for j in faces[:2])
                * head
                / (_HEAD_LOSS * width_ew + 2 * height),
            )
            fy = min(
                1.0,
                ordered_sum(liquid(j) for j in faces[2:])
                * head
                / (_HEAD_LOSS * width_ns + 2 * height),
            )
            exposed[i] = fx + fy - fx * fy
        # Capture the neighboring terrain used by bilinear sampling at the event boundary.
        halo = set()
        for i in runup:
            row, col = divmod(i, web.sectors)
            for r in range(max(0, row - 1), min(bands, row + 2)):
                for c in range(col - 1, col + 2):
                    halo.add(r * web.sectors + c % web.sectors)
        ground = {i: float(web.elevation[i]) for i in halo}
        natural = {
            i: web.earthworks[i].natural_height if i in web.earthworks else ground[i] for i in halo
        }
        means = {i: web.crater_terrain.regional_means.get(i, 0.0) for i in halo}
        return cls(
            float(web.waterline),
            MappingProxyType(runup),
            MappingProxyType(exposed),
            MappingProxyType(ground),
            MappingProxyType(natural),
            MappingProxyType(means),
            frozenset(i for i in halo if liquid(i)),
            tuple(web.crater_terrain.craters),
        )

    @staticmethod
    def residue_fraction(elapsed_years: int) -> float:
        """Surface traces on previously flooded ground after the short wave has receded."""
        return 1.0 if elapsed_years == 1 else 0.5 if elapsed_years == 2 else 0.0

    @staticmethod
    def flood_depths(
        width: int,
        height: int,
        sea_level_km: float,
        ground_km: Sequence[float],
        ocean: Sequence[bool],
        runup_km: Sequence[float],
        east_west_step_km: Sequence[float],
        north_south_step_km: Sequence[float],
        wrap_longitude: bool = False,
    ) -> list[float]:
        """Peak standing water depths on dry ground reachable by a four-neighbor sea path."""
        n = width * height
        if (
            width < 1
            or height < 1
            or len(ground_km) != n
            or len(ocean) != n
            or len(runup_km) != n
            or len(east_west_step_km) != height
            or len(north_south_step_km) != height - 1
        ):
            raise ValueError("Invalid coastal raster dimensions")
        if (
            not math.isfinite(sea_level_km)
            or any(not math.isfinite(z) for z in ground_km)
            or any(not math.isfinite(z) or z < 0 for z in runup_km)
            or any(not math.isfinite(s) or s <= 0 for s in east_west_step_km)
            or any(not math.isfinite(s) or s <= 0 for s in north_south_step_km)
        ):
            raise ValueError("Invalid coastal raster elevation, runup, or spacing")

        best = [-math.inf] * n
        queue: list[tuple[float, int]] = []

        def neighbors(i: int):
            row, col = divmod(i, width)
            if col:
                yield i - 1, east_west_step_km[row]
            elif wrap_longitude and width > 1:
                yield i + width - 1, east_west_step_km[row]
            if col + 1 < width:
                yield i + 1, east_west_step_km[row]
            elif wrap_longitude and width > 1:
                yield i - width + 1, east_west_step_km[row]
            if row:
                yield i - width, north_south_step_km[row - 1]
            if row + 1 < height:
                yield i + width, north_south_step_km[row]

        def reach(i: int, head: float) -> None:
            if head > ground_km[i] and head > best[i]:
                best[i] = head
                heapq.heappush(queue, (-head, i))

        for i, is_ocean in enumerate(ocean):
            if not is_ocean and runup_km[i] > 0:
                for j, distance in neighbors(i):
                    if ocean[j]:
                        reach(i, sea_level_km + runup_km[i] - 0.5 * _HEAD_LOSS * distance)
        while queue:
            negative_head, i = heapq.heappop(queue)
            head = -negative_head
            if head != best[i]:
                continue
            for j, distance in neighbors(i):
                if not ocean[j] and runup_km[j] > 0:
                    reach(j, min(head - _HEAD_LOSS * distance, sea_level_km + runup_km[j]))
        return [max(0.0, head - ground) for head, ground in zip(best, ground_km, strict=True)]
