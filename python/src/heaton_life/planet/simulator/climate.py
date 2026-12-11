"""Observations of the global climate at completed simulation updates."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from heaton_life.core import detmath

from .habitat import BANDS

if TYPE_CHECKING:
    from ..physics import PlanetConfig
    from .ecology import PlanetsEcology


@dataclass(frozen=True, slots=True)
class PlanetsClimateSample:
    """Global climate at a completed update.

    Volcanic release is stored gas delivered before atmospheric losses, in ppm.
    Volcanic warming is the difference in greenhouse heating with that release.
    """

    year: int
    mean_temperature_k: float
    carbon_dioxide_ppm: float
    volcanic_release_ppm: float = 0.0
    volcanic_warming_k: float = 0.0


@dataclass(frozen=True, slots=True)
class PlanetsClimateEvent:
    """A major temperature change and its observed surface and ecological consequences."""

    before: PlanetsClimateSample
    after: PlanetsClimateSample
    kind: str
    cause: str
    all_basins_vapor: bool
    biosphere_lost: bool


class ClimateLog:
    def __init__(self, config: PlanetConfig, world: PlanetsEcology) -> None:
        h = world.habitat
        mean_offset = 0.0
        for row in range(config.bands):
            latitude = (2.0 * row + 1.0) / config.bands - 1.0
            band = min(BANDS - 1, int(BANDS * abs(latitude)))
            mean_offset += h.temperature_offsets[band]
        self.mean_offset = mean_offset / config.bands
        self.samples: list[PlanetsClimateSample] = []
        self.events: list[PlanetsClimateEvent] = []

        self.last_direction = 0
        if config.opening is not None and h.measured_terrain_temperature is not None:
            self.mean_offset = 0.0
        self.samples.append(self._sample(world, world.age_years))
        self.previous_temperature = h.sample_temperature
        self.previous_boiling = h.sample_boiling_point

    def _sample(self, world: PlanetsEcology, year: int) -> PlanetsClimateSample:
        h = world.habitat
        return PlanetsClimateSample(
            year,
            h.sample_temperature + self.mean_offset,
            h.atmospheric_carbon_ppm,
            h.volcanic_release_ppm,
            h.volcanic_warming_k,
        )

    def begin_update(self, world: PlanetsEcology, tick: int, year: int) -> _PendingChange | None:
        h = world.habitat
        before = self.samples[-1]
        after = self._sample(world, year)
        if before.year == year:
            self.samples[-1] = after
        else:
            self.samples.append(after)
        delta = after.mean_temperature_k - before.mean_temperature_k
        direction = 1 if delta >= 20 else -1 if delta <= -20 else 0
        new_episode = direction != 0 and direction != self.last_direction
        self.last_direction = direction
        pending = None
        if new_episode:
            cause = ""
            if direction > 0:
                if after.volcanic_warming_k >= delta * 0.5:
                    cause = "volcanic_pulse"
            else:
                loss = h.initial_heat * (
                    detmath.exp(-(tick - 1) / h.cooling_time) - detmath.exp(-tick / h.cooling_time)
                )
                if loss >= -delta * 0.5:
                    cause = "formation_cooling"
            had_liquid = direction > 0 and any(
                273.15 - 22 < t < self.previous_boiling
                for t in _basin_temperatures(world, self.previous_temperature)
            )
            pending = _PendingChange(
                before,
                after,
                direction,
                cause,
                had_liquid,
                world._biosphere_samples[-1].biomass > 0,
            )
        self.previous_temperature = h.sample_temperature
        self.previous_boiling = h.sample_boiling_point
        return pending

    def finish_update(self, world: PlanetsEcology, change: _PendingChange) -> None:
        h = world.habitat
        vapor = False
        if change.had_liquid:
            for t in _basin_temperatures(world, h.sample_temperature):
                if t < h.sample_boiling_point:
                    vapor = False
                    break
                vapor = True
        self.events.append(
            PlanetsClimateEvent(
                change.before,
                change.after,
                "major_warming" if change.direction > 0 else "major_cooling",
                change.cause,
                vapor,
                change.had_biomass and world._biosphere_samples[-1].biomass == 0,
            )
        )


@dataclass(frozen=True, slots=True)
class _PendingChange:
    before: PlanetsClimateSample
    after: PlanetsClimateSample
    direction: int
    cause: str
    had_liquid: bool
    had_biomass: bool


def _basin_temperatures(world: PlanetsEcology, reference: float) -> Iterator[float]:
    web = world.food_web
    if web is None:
        return
    h = world.habitat
    for i, band in enumerate(web.region_band):
        if web.depth_at(i) > 0:
            offset = (
                h.measured_terrain_temperature[i]
                if h.measured_terrain_temperature is not None
                else 0.0
            )
            yield reference + h.temperature_offsets[band] + offset
