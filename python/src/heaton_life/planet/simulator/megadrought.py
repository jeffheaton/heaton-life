"""Delayed canopy stress and lake drawdown under an existing regional rainfall shortage."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType

import numpy as np
from numpy.typing import NDArray

from heaton_life.core import detmath


@dataclass(frozen=True, slots=True)
class PlanetsDroughtResponse:
    vegetation_stress: float = 0.0
    lake_drawdown_km: float = 0.0

    def combine(self, other: PlanetsDroughtResponse) -> PlanetsDroughtResponse:
        """Combine independent shortages, bounded by the response to losing all rainfall."""
        a, b = self.vegetation_stress, other.vegetation_stress
        x, y = self.lake_drawdown_km, other.lake_drawdown_km
        return PlanetsDroughtResponse(a + b * (1 - a), x + y * (1 - x / 0.0125))


@dataclass(frozen=True, slots=True)
class PlanetsMegadrought:
    year: int
    end_year: int
    exposure: Mapping[int, float]
    opening_plant_biomass: Mapping[int, float]
    _curve: tuple[PlanetsDroughtResponse, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "exposure", MappingProxyType(dict(self.exposure)))
        object.__setattr__(
            self, "opening_plant_biomass", MappingProxyType(dict(self.opening_plant_biomass))
        )
        duration = self.end_year - self.year
        if duration <= 0:
            raise ValueError("Drought duration must be positive.")
        curve = [PlanetsDroughtResponse()]
        for step in range(1, duration + 1):
            shortage = 0.8 * (1.0 - (step - 0.5) / duration)
            previous = curve[-1]
            curve.append(
                PlanetsDroughtResponse(
                    0.75 * previous.vegetation_stress + 0.25 * shortage,
                    0.92 * previous.lake_drawdown_km + 0.001 * shortage,
                )
            )
        object.__setattr__(self, "_curve", tuple(curve))

    def response_at(self, region: int, year: int) -> PlanetsDroughtResponse:
        """Observe a dated drought without visiting the intervening simulation years."""
        elapsed = year - self.year
        duration = self.end_year - self.year
        weight = self.exposure.get(region, 0.0)
        if elapsed <= 0 or weight <= 0:
            return PlanetsDroughtResponse()
        response = self._curve[min(elapsed, duration)]
        stress = weight * response.vegetation_stress
        drawdown = weight * response.lake_drawdown_km
        if elapsed > duration:
            recovery_years = elapsed - duration
            stress *= detmath.pow(0.75, recovery_years)
            drawdown *= detmath.pow(0.92, recovery_years)
        return PlanetsDroughtResponse(
            stress if stress >= 0.0001 else 0.0,
            drawdown if drawdown >= 0.00001 else 0.0,
        )

    def vegetation_stress_at(self, region: int, year: int) -> float:
        return self.response_at(region, year).vegetation_stress

    def lake_drawdown_km_at(self, region: int, year: int) -> float:
        return self.response_at(region, year).lake_drawdown_km

    @staticmethod
    def lake_components(
        width: int, height: int, surface_water: Sequence[bool]
    ) -> NDArray[np.int32]:
        """Label enclosed water bodies on a globe. Dry ground and the main ocean are zero."""
        water = np.asarray(surface_water, dtype=bool)
        if width <= 0 or height <= 0 or water.ndim != 1 or water.size != width * height:
            raise ValueError("The water mask must match the positive grid dimensions.")

        labels = np.zeros((height, width), dtype=np.int32)
        parents: dict[int, int] = {}
        counts: dict[int, int] = {}

        def root(key: int) -> int:
            while parents[key] != key:
                parents[key] = parents[parents[key]]
                key = parents[key]
            return key

        def join(left: int, right: int) -> None:
            first, second = sorted((root(left), root(right)))
            parents[second] = first

        # Join contiguous spans across rows; Earth-sized grids have far fewer spans than pixels.
        previous: list[tuple[int, int, int]] = []
        for y, row in enumerate(water.reshape(height, width)):
            edges = np.flatnonzero(np.diff(row, prepend=False, append=False)).tolist()
            current: list[tuple[int, int, int]] = []
            previous_index = 0
            for left, right in zip(edges[::2], edges[1::2], strict=True):
                key = 1 + y * width + left
                parents[key] = key
                counts[key] = right - left
                labels[y, left:right] = key
                current.append((left, right, key))
                while previous_index < len(previous) and previous[previous_index][1] <= left:
                    previous_index += 1
                i = previous_index
                while i < len(previous) and previous[i][0] < right:
                    join(key, previous[i][2])
                    i += 1
            if len(current) > 1 and current[0][0] == 0 and current[-1][1] == width:
                join(current[0][2], current[-1][2])
            previous = current
        if not counts:
            return labels.ravel()
        sizes: dict[int, int] = {}
        for key, count in counts.items():
            component = root(key)
            sizes[component] = sizes.get(component, 0) + count
        ocean = min(sizes, key=lambda component: (-sizes[component], component))
        if sizes[ocean] * 100 < width * height:
            ocean = 0
        remap = np.zeros(width * height + 1, dtype=np.int32)
        for key in counts:
            component = root(key)
            if component != ocean:
                remap[key] = component
        return remap[labels.ravel()]
