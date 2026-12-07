"""Civilian freshwater transfers between neighboring settlements on an equal-area grid."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .societies import PlanetsSettlement

from .habitat import clamp

DRINKING_WATER_TARGET = 0.40
_MIN_FLOW = 1e-12


@dataclass(frozen=True, slots=True)
class PlanetsCivilWaterTransfer:
    year: int
    first_need_year: int
    civilization_id: int
    from_region: int
    to_region: int
    from_species_id: int
    to_species_id: int
    amount: float
    source_before: float
    source_after: float
    target_before: float
    target_after: float
    active: bool


@dataclass(frozen=True, slots=True)
class _WaterLink:
    sender: PlanetsSettlement
    receiver: PlanetsSettlement
    source: int
    target: int
    first_need_year: int

    @property
    def parties(self) -> tuple[int, int, int, int]:
        return self.target, self.receiver.civilization_id, self.source, self.sender.civilization_id

    def reading(self, year: int, amount: float, source: float, target: float) -> PlanetsCivilWaterTransfer:
        return PlanetsCivilWaterTransfer(
            year,
            self.first_need_year,
            self.receiver.civilization_id,
            self.source,
            self.target,
            self.sender.species_id,
            self.receiver.species_id,
            amount,
            source,
            source - amount,
            target,
            target + amount,
            amount > _MIN_FLOW,
        )


def _eligible(web: Any, site: PlanetsSettlement) -> bool:
    return (
        site.current_level >= 3
        and site.civilization_id > 0
        and site.stock > 0
        and web.depth_at(site.region) <= 0
        and web.demography.inhabitants(web, site) > 0
    )


class _WaterAllocation:
    """Manual transfers are already settled in the starting regional access."""

    def __init__(self, supply: Callable[[int], float]) -> None:
        self._supply = supply
        self._starting: dict[int, float] = {}
        self.moved: dict[int, float] = {}
        self._edge_loads: dict[tuple[int, int], float] = {}

    def starting(self, region: int) -> float:
        if region not in self._starting:
            self._starting[region] = self._supply(region)
        return self._starting[region]

    def available(self, region: int) -> float:
        return clamp(self.starting(region) + self.moved.get(region, 0.0))

    def exportable(self, region: int) -> float:
        return min(0.25 * self.starting(region), self.available(region) - DRINKING_WATER_TARGET)

    def foreign_exportable(self, region: int, target: int, landscape: Callable[[int], float]) -> float:
        local = landscape(region)
        return min(
            0.25 * min(self.starting(region), local) - self._edge_loads.get((region, target), 0.0),
            self.available(region) - DRINKING_WATER_TARGET,
            local - DRINKING_WATER_TARGET,
        )

    def apply(
        self, link: _WaterLink, year: int, landscape: Callable[[int], float] | None = None
    ) -> PlanetsCivilWaterTransfer | None:
        source, target = self.available(link.source), self.available(link.target)
        capacity = (
            self.exportable(link.source)
            if landscape is None
            else self.foreign_exportable(link.source, link.target, landscape)
        )
        amount = min(capacity, DRINKING_WATER_TARGET - target)
        if amount <= _MIN_FLOW:
            return None
        if landscape is not None:
            pair = (link.source, link.target)
            self._edge_loads[pair] = self._edge_loads.get(pair, 0.0) + amount
        self.moved[link.source] = self.moved.get(link.source, 0.0) - amount
        self.moved[link.target] = self.moved.get(link.target, 0.0) + amount
        return link.reading(year, amount, source, target)


class CivilWater:
    def __init__(self):
        self.declined_regions: set[int] = set()
        self.last_year = -1
        self.need = {}
        self.links = []
        self.foreign_links = []
        self.foreign_year = -1
        self.domestic_deliveries = {}
        self.foreign_deliveries = {}
        self.foreign_readings = {}

    @staticmethod
    def _live(web, link):
        return (
            link.sender.region == link.source
            and link.receiver.region == link.target
            and web.societies.at(link.sender.slot) is link.sender
            and web.societies.at(link.receiver.slot) is link.receiver
            and _eligible(web, link.sender)
            and _eligible(web, link.receiver)
        )

    def reflow(self, web, year, supply):
        """Recompute existing physical flows without inventing a project or recording a delivery."""
        allocation = _WaterAllocation(supply)
        self.domestic_deliveries.clear()
        self.foreign_deliveries.clear()
        self.foreign_readings.clear()
        for link in self.links:
            if (
                link.target not in self.declined_regions
                and self._live(web, link)
            ):
                reading = allocation.apply(link, year)
                if reading is not None:
                    key = (link.target, link.receiver.civilization_id)
                    self.domestic_deliveries.setdefault(key, []).append((link.source, reading.amount))
        if year == self.foreign_year and self.foreign_links:
            foreign = _WaterAllocation(allocation.available)
            for link in self.foreign_links:
                transfer = foreign.apply(link, year, supply)
                if transfer is not None:
                    self.foreign_readings[link.parties] = transfer
                    key = (link.target, link.receiver.civilization_id, link.source)
                    self.foreign_deliveries[key] = self.foreign_deliveries.get(key, 0.0) + transfer.amount
            for region, amount in foreign.moved.items():
                allocation.moved[region] = allocation.moved.get(region, 0.0) + amount
        return allocation.moved

    def plan(self, web, year, supply):
        if self.last_year == year:
            return False
        self.last_year = year
        expired_foreign = self.foreign_links and self.foreign_year != year
        if expired_foreign:
            self.foreign_links = []
        culture = web.societies
        if not self.links and not culture.sites:
            self.need.clear()
            return False
        allocation = _WaterAllocation(supply)
        need = {}
        locations = {}
        for site in culture.sites:
            if not _eligible(web, site):
                continue
            locations.setdefault(site.region, []).append(site)
            if site.region not in self.declined_regions and DRINKING_WATER_TARGET - allocation.starting(site.region) > _MIN_FLOW:
                need[site] = self.need.get(site, (site.region, year))
                if need[site][0] != site.region:
                    need[site] = (site.region, year)
        self.need = need

        links = []
        used_edges = set()
        for target in sorted(need, key=lambda site: (site.region, site.species_id)):
            region, first = need[target]
            if first >= year or DRINKING_WATER_TARGET - allocation.available(region) <= _MIN_FLOW:
                continue
            candidates = []
            for neighbor in sorted(set(web.neighbors[region]) - {region}):
                if (neighbor, region) in used_edges:
                    continue
                if allocation.starting(neighbor) <= DRINKING_WATER_TARGET + _MIN_FLOW:
                    continue
                export = allocation.exportable(neighbor)
                if export <= _MIN_FLOW:
                    continue
                donors = [
                    s
                    for s in locations.get(neighbor, ())
                    if s.civilization_id == target.civilization_id
                ]
                if donors:
                    donor = min(donors, key=lambda site: site.species_id)
                    candidates.append((-export, neighbor, donor.species_id, donor))
            for _, source, _, donor in sorted(candidates):
                link = _WaterLink(donor, target, source, region, first)
                transfer = allocation.apply(link, year)
                if transfer is None:
                    break
                used_edges.add((source, region))
                links.append(link)
                culture.record_civil_water(transfer)
        active = set(links)
        for old in self.links:
            if old not in active:
                culture.record_civil_water(
                    old.reading(
                        year,
                        0.0,
                        allocation.available(old.source),
                        allocation.available(old.target),
                    )
                )
        changed = bool(links or self.links or expired_foreign)
        self.links = links
        return changed
