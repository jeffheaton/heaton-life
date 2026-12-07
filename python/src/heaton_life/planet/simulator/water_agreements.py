"""Lasting agreements earned by actual deliveries in separate local droughts."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from .civil_water import _MIN_FLOW, DRINKING_WATER_TARGET, _eligible
from .exchanges import local_freshwater

if TYPE_CHECKING:
    from .civil_water import _WaterAllocation
    from .societies import PlanetsSettlement

_Pair = tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class PlanetsWaterAgreement:
    formed_year: int
    requester_region: int
    requester_civilization_id: int
    neighbor_region: int
    neighbor_civilization_id: int
    status: str
    last_delivery_year: int
    last_delivered: float


@dataclass(frozen=True, slots=True)
class PlanetsWaterAgreementEvent:
    year: int
    formed_year: int
    phase: str
    reason: str
    requester_region: int
    requester_civilization_id: int
    neighbor_region: int
    neighbor_civilization_id: int
    requester_before: float
    neighbor_before: float
    requested: float
    delivered: float
    requester_after: float
    neighbor_after: float


class WaterAgreements:
    def __init__(self) -> None:
        self.active: dict[_Pair, PlanetsWaterAgreement] = {}
        self.history: list[PlanetsWaterAgreementEvent] = []
        self.observed: list[Callable[[PlanetsWaterAgreementEvent], None]] = []
        self._endpoints: dict[_Pair, tuple[PlanetsSettlement, PlanetsSettlement]] = {}
        self._epochs: dict[int, tuple[int, int]] = {}
        self._first_delivery_epoch: dict[_Pair, int] = {}
        self._decisions: dict[_Pair, tuple[str, str, float, float]] = {}

    def assess(
        self,
        world: Any,
        year: int,
        footprint: set[int],
        residents: dict[int, list[PlanetsSettlement]],
        allocation: _WaterAllocation,
        landscape: Callable[[int], float],
        canals: set[frozenset[int]],
    ) -> None:
        self._decisions.clear()
        for region in footprint:
            first, last = self._epochs.get(region, (year, year))
            self._epochs[region] = (first if last == year - 1 else year, year)
        for pair, agreement in self.active.items():
            target, civ, source, supplier = pair
            if source not in footprint and target not in footprint:
                continue
            recipient = any(s.civilization_id == civ for s in residents.get(target, ()))
            donor = any(s.civilization_id == supplier for s in residents.get(source, ()))
            before = world._available_freshwater(target, year)
            supply = world._available_freshwater(source, year)
            if not recipient or not donor:
                phase, reason = "ended", "settlement_lost"
            elif frozenset((source, target)) in canals:
                phase, reason = "ended", "direct_canal"
            else:
                spare = allocation.foreign_exportable(source, target, landscape)
                if spare <= _MIN_FLOW and agreement.status == "available":
                    phase, reason = "suspended", "supplier_shortage"
                elif spare > _MIN_FLOW and agreement.status == "suspended":
                    phase, reason = "resumed", "surplus_returned"
                else:
                    continue
            self._decisions[pair] = phase, reason, before, supply

    def validate(self, world: Any, year: int) -> None:
        """Review existing agreements at ordinary physical changes, including loss of a party."""
        web = world.food_web

        def find(site: PlanetsSettlement, region: int, civ: int) -> PlanetsSettlement | None:
            registered: PlanetsSettlement | None = web.societies.at(site.slot)
            if (
                site.region == region
                and site.civilization_id == civ
                and registered is site
                and _eligible(web, site)
            ):
                return site
            sites: list[PlanetsSettlement] = web.societies.sites
            return next(
                (
                    s
                    for s in sites
                    if s.region == region and s.civilization_id == civ and _eligible(web, s)
                ),
                None,
            )

        for pair, a in tuple(self.active.items()):
            target, civ, source, supplier = pair
            prior_target, prior_source = self._endpoints[pair]
            target_site = find(prior_target, target, civ)
            source_site = find(prior_source, source, supplier)
            reason = None
            if target_site is None or source_site is None:
                reason = "settlement_lost"
            else:
                self._endpoints[pair] = target_site, source_site
                if any(
                    {p.watch.action.region, p.watch.action.target_region} == {source, target}
                    for p in world.exchanges.diversions
                ):
                    reason = "direct_canal"
            if reason:
                self._drop(pair)
                self._record(
                    year,
                    a,
                    "ended",
                    reason,
                    world._available_freshwater(target, year),
                    world._available_freshwater(source, year),
                    0.0,
                )
            elif a.status == "suspended" and not any(
                e.report.kind == "megadrought" and (source in e.footprint or target in e.footprint)
                for e in world.disasters.active
            ):
                supply = world._available_freshwater(source, year)
                local = local_freshwater(world, source, year) + web.diverted_water.get(source, 0.0)
                if min(local, supply) > DRINKING_WATER_TARGET + _MIN_FLOW:
                    self.active[pair] = replace(a, status="available")
                    self._record(
                        year,
                        a,
                        "resumed",
                        "surplus_returned",
                        world._available_freshwater(target, year),
                        supply,
                        0.0,
                    )

    def _drop(self, pair: _Pair) -> None:
        del self.active[pair]
        del self._endpoints[pair]

    def partner(self, target: PlanetsSettlement, source: PlanetsSettlement) -> bool:
        pair = (
            target.region,
            target.civilization_id,
            source.region,
            source.civilization_id,
        )
        return pair in self.active and self._decisions.get(pair, ("",))[0] != "ended"

    def _record(
        self,
        year: int,
        a: PlanetsWaterAgreement,
        phase: str,
        reason: str,
        before: float,
        supply: float,
        delivered: float,
    ) -> None:
        event = PlanetsWaterAgreementEvent(
            year,
            a.formed_year,
            phase,
            reason,
            a.requester_region,
            a.requester_civilization_id,
            a.neighbor_region,
            a.neighbor_civilization_id,
            before,
            supply,
            max(0.0, DRINKING_WATER_TARGET - before),
            delivered,
            before + delivered,
            supply - delivered,
        )
        self.history.append(event)
        for observer in self.observed:
            observer(event)

    def settle(self, world: Any, year: int) -> None:
        """Only final flows under the year's adopted canal settings earn credit."""
        civil = world.exchanges.civil_water
        # Request planning and hypothetical canal control changes use this same ledger.
        world.exchanges.refresh_water(world, year)
        readings = civil.foreign_readings
        for pair, a in tuple(self.active.items()):
            decision = self._decisions.get(pair)
            flow = readings.get(pair)
            if decision:
                phase, reason, before, supply = decision
                if phase == "ended":
                    self._record(year, a, phase, reason, before, supply, 0.0)
                    self._drop(pair)
                    continue
                a = replace(a, status="available" if phase == "resumed" else "suspended")
            if flow is not None:
                if not decision and a.last_delivery_year < year - 1:
                    decision = (
                        "supplying",
                        "standing_request",
                        flow.target_before,
                        flow.source_before,
                    )
                a = replace(a, last_delivery_year=year, last_delivered=flow.amount)
            self.active[pair] = a
            if decision:
                phase, reason, before, supply = decision
                self._record(
                    year,
                    a,
                    phase,
                    reason,
                    flow.target_before if flow else before,
                    flow.source_before if flow else supply,
                    flow.amount if flow else 0.0,
                )
        for link in civil.foreign_links:
            pair = link.parties
            flow = readings.get(pair)
            if pair in self.active or flow is None:
                continue
            target, civ, source, supplier = pair
            epoch = self._epochs[target][0]
            if self._first_delivery_epoch.setdefault(pair, epoch) == epoch:
                continue
            a = PlanetsWaterAgreement(
                year, target, civ, source, supplier, "available", year, flow.amount
            )
            self.active[pair] = a
            del self._first_delivery_epoch[pair]
            self._endpoints[pair] = link.receiver, link.sender
            world.livelihood.review_water_agreements = lambda when: self.validate(world, when)
            self._record(
                year,
                a,
                "formed",
                "repeated_deliveries",
                flow.target_before,
                flow.source_before,
                flow.amount,
            )
            need = world._water_requests.needs.get(link.receiver)
            if need is not None:
                need.phase = "standing"
