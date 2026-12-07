"""A shared, bounded drinking-water store for the residents of each settled region."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .civil_water import _MIN_FLOW, DRINKING_WATER_TARGET, _eligible


@dataclass(frozen=True, slots=True)
class PlanetsWaterReserveReading:
    """One regional balance, expressed in water-access years (0.40 meets a full year's need)."""

    year: int
    region: int
    capacity: float
    opening: float
    stored: float
    withdrawn: float
    remaining: float
    local_supply: float
    phase: str


@dataclass(slots=True)
class _Anchor:
    balance: PlanetsWaterReserveReading
    deposit_rate: float
    deficit: float
    local_supply: float
    drew_previous_year: bool = False


class WaterReserves:
    """Anchor stock when physical conditions change and project across quiet years."""

    def __init__(self, years: float) -> None:
        self.capacity = years * DRINKING_WATER_TARGET
        self.stores: dict[int, _Anchor] = {}
        self.history: list[PlanetsWaterReserveReading] = []
        self.observed: list[Callable[[PlanetsWaterReserveReading], None]] = []

    @staticmethod
    def _opening(anchor: _Anchor, year: int) -> float:
        balance = anchor.balance
        if year == balance.year:
            return balance.opening
        return max(
            0.0,
            min(
                balance.capacity,
                balance.remaining
                + (year - balance.year - 1) * (anchor.deposit_rate - anchor.deficit),
            ),
        )

    def draw(self, region: int, year: int, surface: float) -> float:
        anchor = self.stores.get(region)
        if anchor is None or surface >= DRINKING_WATER_TARGET:
            return 0.0
        return min(self._opening(anchor, year), DRINKING_WATER_TARGET - surface)

    def _balance(
        self,
        region: int,
        year: int,
        opening: float,
        local: float,
        rate: float,
        deficit: float,
        *,
        prior_draw: bool | None = None,
    ) -> PlanetsWaterReserveReading:
        stored = min(max(0.0, self.capacity - opening), rate)
        withdrawn = min(opening, deficit)
        remaining = opening + stored - withdrawn
        phase = ""
        if prior_draw is not None and withdrawn > _MIN_FLOW:
            if opening - withdrawn <= _MIN_FLOW:
                phase = "depleted"
            elif not prior_draw:
                phase = "drawing"
        return PlanetsWaterReserveReading(
            year,
            region,
            self.capacity,
            opening,
            stored,
            withdrawn,
            remaining,
            local,
            phase,
        )

    def at(self, region: int, year: int) -> PlanetsWaterReserveReading:
        anchor = self.stores.get(region)
        if anchor is None:
            return PlanetsWaterReserveReading(year, region, 0, 0, 0, 0, 0, 0, "")
        if anchor.balance.year == year:
            return anchor.balance
        return self._balance(
            region,
            year,
            self._opening(anchor, year),
            anchor.local_supply,
            anchor.deposit_rate,
            anchor.deficit,
        )

    def sync(self, world: Any, year: int, *, assess: bool = False) -> None:
        web = world.food_web
        if self.capacity <= 0 or web is None or web.societies is None:
            return
        regions = {s.region for s in web.societies.sites if _eligible(web, s)}
        for region in self.stores.keys() - regions:
            del self.stores[region]
        for region in sorted(regions):
            anchor = self.stores.get(region)
            raw = world._landscape_freshwater(region, year)
            # Imported drinking water is reserved for current household needs.
            unused = raw + min(0.0, web.civil_drinking_water.get(region, 0.0))
            deposit = 0.25 * max(0.0, unused - DRINKING_WATER_TARGET)
            deficit = max(0.0, DRINKING_WATER_TARGET - raw)
            prior_draw = False
            if anchor is not None:
                prior_draw = (
                    anchor.drew_previous_year
                    if anchor.balance.year == year
                    else self.at(region, year - 1).withdrawn > _MIN_FLOW
                )
            if anchor is None:
                balance = PlanetsWaterReserveReading(
                    year, region, self.capacity, 0, 0, 0, 0, raw, ""
                )
            elif assess:
                opening = self._opening(anchor, year)
                balance = self._balance(
                    region, year, opening, raw, deposit, deficit, prior_draw=prior_draw
                )
                if balance.phase:
                    self.history.append(balance)
                    for callback in self.observed:
                        callback(balance)
            else:
                balance = self.at(region, year)
            self.stores[region] = _Anchor(balance, deposit, deficit, raw, prior_draw)
