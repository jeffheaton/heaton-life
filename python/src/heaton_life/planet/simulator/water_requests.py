"""Cross-border requests for drinking water made by drought-stricken settlements."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NamedTuple

from ..summation import ordered_sum
from .civil_water import DRINKING_WATER_TARGET, _eligible, _WaterAllocation, _WaterLink
from .exchanges import local_freshwater
from .habitat import clamp
from .water_agreements import WaterAgreements

if TYPE_CHECKING:
    from .societies import PlanetsSettlement

_EPS = 1e-12


@dataclass(frozen=True, slots=True)
class PlanetsWaterRequestEvent:
    year: int
    started_year: int
    phase: str
    reason: str
    requester_region: int
    neighbor_region: int
    requester_civilization_id: int
    neighbor_civilization_id: int
    requester_before: float
    neighbor_before: float
    requested: float
    delivered: float
    requester_after: float
    neighbor_after: float
    domestic_water: float
    domestic_donor_regions: tuple[int, ...]


class OutsideWater(NamedTuple):
    region: int = -1
    civilization_id: int = -1
    amount: float = 0.0


NO_OUTSIDE_WATER = OutsideWater()


@dataclass(slots=True)
class _Need:
    first: int
    requester: PlanetsSettlement
    region: int
    considered: int
    neighbor: PlanetsSettlement | None = None
    neighbor_region: int = -1
    phase: str = "pending"

    @property
    def contacted(self) -> bool:
        return self.phase in ("agreement", "declined")


class FreshwaterRequests:
    def __init__(self) -> None:
        self.agreements = WaterAgreements()
        self.needs: dict[PlanetsSettlement, _Need] = {}
        self.history: list[PlanetsWaterRequestEvent] = []
        self.observed: list[Callable[[PlanetsWaterRequestEvent], None]] = []

    def _record(
        self,
        world: Any,
        year: int,
        need: _Need,
        phase: str,
        reason: str,
        before: float,
        neighbor_before: float,
        requested: float,
        delivered: float,
    ) -> None:
        key = need.region, need.requester.civilization_id
        deliveries = world.exchanges.civil_water.domestic_deliveries.get(key, ())
        neighbor = need.neighbor
        event = PlanetsWaterRequestEvent(
            year,
            need.first,
            phase,
            reason,
            need.region,
            need.neighbor_region,
            key[1],
            neighbor.civilization_id if neighbor is not None else -1,
            before,
            neighbor_before,
            requested,
            delivered,
            world._available_freshwater(need.region, year),
            world._available_freshwater(need.neighbor_region, year) if neighbor else 0.0,
            ordered_sum(amount for _, amount in deliveries),
            tuple(sorted({r for r, _ in deliveries})),
        )
        self.history.append(event)
        for observer in self.observed:
            observer(event)

    def _close(self, world: Any, year: int, need: _Need, reason: str) -> None:
        if need.contacted:
            self._record(
                world,
                year,
                need,
                "closed",
                reason,
                world._available_freshwater(need.region, year),
                world._available_freshwater(need.neighbor_region, year),
                0.0,
                0.0,
            )
        need.phase, need.neighbor, need.neighbor_region = "pending", None, -1

    def decide(self, world: Any, year: int, footprint: set[int]) -> None:
        web = world.food_web
        if web.societies is None or not (
            web.societies.sites or self.needs or self.agreements.active
        ):
            return
        exchanges = world.exchanges
        civil = exchanges.civil_water
        civil.foreign_year, civil.foreign_links = year, []
        exchanges.refresh_water(world, year)

        def landscape(region: int) -> float:
            return float(
                clamp(local_freshwater(world, region, year) + web.diverted_water.get(region, 0.0))
            )

        area = footprint.union(*(web.neighbors[r] for r in footprint))
        residents: dict[int, list[PlanetsSettlement]] = {}
        for site in web.societies.sites:
            if site.region in area and _eligible(web, site):
                residents.setdefault(site.region, []).append(site)
        initial = {region: world._available_freshwater(region, year) for region in residents}
        allocation = _WaterAllocation(initial.__getitem__)
        canals = {
            frozenset((p.watch.action.region, p.watch.action.target_region))
            for p in exchanges.diversions
        }
        self.agreements.assess(world, year, footprint, residents, allocation, landscape, canals)
        for region in sorted(footprint):
            represented: set[int] = set()
            for site in sorted(
                residents.get(region, ()),
                key=lambda s: (s.species_id, s.civilization_id),
            ):
                if site.civilization_id in represented:
                    continue
                represented.add(site.civilization_id)
                need = self.needs.get(site)
                if need is not None and need.region != region:
                    self._close(world, year, need, "settlement_lost")
                    del self.needs[site]
                    need = None
                if need is not None:
                    need.considered = year
                raw = landscape(region)
                raw += world._reserves.draw(region, year, raw)
                if raw >= DRINKING_WATER_TARGET - _EPS:
                    if need is not None:
                        self._close(world, year, need, "supply_restored")
                        del self.needs[site]
                    continue
                candidates = [
                    foreign
                    for neighbor in set(web.neighbors[region]) - {region}
                    if frozenset((region, neighbor)) not in canals
                    for foreign in residents.get(neighbor, ())
                    if foreign.civilization_id != site.civilization_id
                ]
                if (
                    need is not None
                    and need.neighbor is not None
                    and (
                        need.neighbor not in candidates
                        or need.neighbor.region != need.neighbor_region
                    )
                ):
                    self._close(world, year, need, "settlement_lost")
                if not candidates:
                    self.needs.pop(site, None)
                    continue
                standing = [
                    c
                    for c in candidates
                    if self.agreements.partner(site, c)
                    and allocation.foreign_exportable(c.region, region, landscape) > _EPS
                ]
                if need is None:
                    need = self.needs[site] = _Need(year, site, region, year)
                    if not standing:
                        continue
                before = world._available_freshwater(region, year)
                requested = DRINKING_WATER_TARGET - before
                if requested <= _EPS:
                    if need.neighbor is not None:
                        self._close(world, year, need, "supply_restored")
                    elif (
                        need.phase != "local"
                        and initial[region] >= DRINKING_WATER_TARGET - _EPS
                        and civil.domestic_deliveries.get((region, site.civilization_id))
                    ):
                        self._record(
                            world,
                            year,
                            need,
                            "local",
                            "domestic_relief",
                            before,
                            0.0,
                            DRINKING_WATER_TARGET - raw,
                            0.0,
                        )
                    need.phase = "local"
                    continue
                best = min(
                    standing or candidates,
                    key=lambda c: (
                        -max(
                            0.0,
                            allocation.foreign_exportable(c.region, region, landscape),
                        ),
                        c.region,
                        c.species_id,
                        c.civilization_id,
                    ),
                )
                if (
                    need.neighbor is not None
                    and best is not need.neighbor
                    and (
                        standing
                        or allocation.foreign_exportable(need.neighbor_region, region, landscape)
                        <= _EPS
                    )
                    and allocation.foreign_exportable(best.region, region, landscape) > _EPS
                ):
                    self._close(world, year, need, "alternate_supplier")
                if need.neighbor is None:
                    need.neighbor = best
                    need.neighbor_region = need.neighbor.region
                    if not self.agreements.partner(site, best):
                        self._record(
                            world,
                            year,
                            need,
                            "request",
                            "unmet_need",
                            before,
                            world._available_freshwater(need.neighbor_region, year),
                            requested,
                            0.0,
                        )
                neighbor = need.neighbor
                supply = world._available_freshwater(neighbor.region, year)
                link = _WaterLink(neighbor, site, neighbor.region, region, need.first)
                transfer = allocation.apply(link, year, landscape)
                if transfer:
                    civil.foreign_links.append(link)
                    exchanges._connect_diversions(world)
                    transfers = web.civil_drinking_water
                    transfers[neighbor.region] = (
                        transfers.get(neighbor.region, 0.0) - transfer.amount
                    )
                    transfers[region] = transfers.get(region, 0.0) + transfer.amount
                    phase, reason, delivered = (
                        "agreement",
                        "spare_water",
                        transfer.amount,
                    )
                else:
                    phase, reason, delivered = "declined", "no_surplus", 0.0
                if self.agreements.partner(site, neighbor):
                    need.phase = "standing"
                    continue
                if phase != need.phase:
                    self._record(
                        world,
                        year,
                        need,
                        phase,
                        reason,
                        before,
                        supply,
                        requested,
                        delivered,
                    )
                need.phase = phase

    def outside_water(self, world: Any, year: int, region: int, civilization: int) -> OutsideWater:
        """Return this year's partner and actual delivery at current canal settings."""
        for need in self.needs.values():
            if (
                need.region == region
                and need.requester.civilization_id == civilization
                and need.considered == year
                and (need.contacted or need.phase == "standing")
                and need.neighbor is not None
            ):
                key = (region, civilization, need.neighbor_region)
                amount = world.exchanges.civil_water.foreign_deliveries.get(key, 0.0)
                return OutsideWater(need.neighbor_region, need.neighbor.civilization_id, amount)
        return NO_OUTSIDE_WATER

    def finish_year(self, world: Any, year: int, continuing: set[int]) -> None:
        web = world.food_web
        for site, need in tuple(self.needs.items()):
            present = (
                need.considered == year
                and site.region == need.region
                and _eligible(web, site)
                and web.societies.at(site.slot) is site
            )
            if not present or need.region not in continuing:
                self._close(world, year, need, "drought_ended" if present else "settlement_lost")
                del self.needs[site]
