"""Neighboring settlements negotiate over an existing diversion during a drought."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..summation import ordered_sum
from .civil_water import DRINKING_WATER_TARGET
from .water_requests import NO_OUTSIDE_WATER, OutsideWater

if TYPE_CHECKING:
    from .exchanges import _Project
    from .migration import PlanetsSettlementMigration
    from .societies import PlanetsDroughtSurvival, PlanetsSettlement

_TOLERANCE = 1e-12


@dataclass(frozen=True, slots=True)
class PlanetsWaterDisputeEvent:
    year: int
    started_year: int
    phase: str
    reason: str
    control: str
    source_region: int
    target_region: int
    source_civilization_id: int
    target_civilization_id: int
    source_before_decision: float
    target_before_decision: float
    source_domestic_water: float
    target_domestic_water: float
    requested_return: float
    flow: float
    source_access: float
    target_access: float
    deaths: int
    moved_out: int
    moved_in: int
    source_outside_region: int = -1
    target_outside_region: int = -1
    source_outside_civilization_id: int = -1
    target_outside_civilization_id: int = -1
    source_outside_water: float = 0.0
    target_outside_water: float = 0.0
    shared_source_access: float | None = None
    shared_target_access: float | None = None


@dataclass(slots=True)
class _Claim:
    started: int
    index: int
    source: PlanetsSettlement
    target: PlanetsSettlement
    project: _Project
    phase: str = "claim"
    pending_reason: str = "diversion_shortage"
    source_before: float = 0.0
    target_before: float = 0.0
    requested: float = 0.0
    source_domestic: float = 0.0
    target_domestic: float = 0.0
    source_outside: OutsideWater = NO_OUTSIDE_WATER
    target_outside: OutsideWater = NO_OUTSIDE_WATER
    shared_source_access: float | None = None
    shared_target_access: float | None = None
    deaths: int = 0
    moved_out: int = 0
    moved_in: int = 0

    def parties_remain(self, web: Any) -> bool:
        action = self.project.watch.action
        return all(
            site.region == region
            and web.depth_at(region) <= 0
            and web.societies.at(site.slot) is site
            and site.current_level > 0
            and web.demography.inhabitants(web, site) > 0
            for site, region in (
                (self.source, action.region),
                (self.target, action.target_region),
            )
        )

    def includes(self, region: int, civilization: int) -> bool:
        action = self.project.watch.action
        return (region == action.region and civilization == self.source.civilization_id) or (
            region == action.target_region and civilization == self.target.civilization_id
        )


def _representative(web: Any, region: int) -> PlanetsSettlement | None:
    if web.depth_at(region) > 0:
        return None
    active = (
        (web.demography.inhabitants(web, site), site)
        for site in web.societies.sites
        if site.region == region
        and site.current_level > 0
        and site.stock > 0
        and site.civilization_id > 0
    )
    representative: PlanetsSettlement | None = min(
        ((count, site) for count, site in active if count > 0),
        key=lambda pair: (-pair[0], pair[1].civilization_id, pair[1].species_id),
        default=(0, None),
    )[1]
    return representative


def _water_with_control(world: Any, claim: _Claim, year: int, control: str) -> tuple[float, float]:
    claim.project.water_control = control
    world.exchanges.refresh_water(world, year)
    a = claim.project.watch.action
    return (
        world._available_freshwater(a.region, year),
        world._available_freshwater(a.target_region, year),
    )


def _both_supplied(water: tuple[float, float]) -> bool:
    return min(water) >= DRINKING_WATER_TARGET - _TOLERANCE


def _agreement_improves_supply(before: tuple[float, float], after: tuple[float, float]) -> bool:
    gains = [
        min(DRINKING_WATER_TARGET, n) - min(DRINKING_WATER_TARGET, o)
        for o, n in zip(before, after, strict=True)
    ]
    return min(gains) >= -_TOLERANCE and max(gains) > _TOLERANCE


class FreshwaterDisputes:
    def __init__(self) -> None:
        self.history: list[PlanetsWaterDisputeEvent] = []
        self.observed: list[Callable[[PlanetsWaterDisputeEvent], None]] = []
        self.claims: dict[int, _Claim] = {}
        self._listening = False

    def _observe_losses(self, reading: PlanetsDroughtSurvival) -> None:
        for claim in self.claims.values():
            if claim.includes(reading.region, reading.civilization_id):
                claim.deaths += reading.food_deaths + reading.water_deaths

    def _observe_moves(self, reading: PlanetsSettlementMigration) -> None:
        for claim in self.claims.values():
            if claim.includes(reading.from_region, reading.from_civilization_id):
                claim.moved_out += reading.individuals
            if claim.includes(reading.to_region, reading.to_civilization_id):
                claim.moved_in += reading.individuals

    def decide(self, world: Any, year: int, footprint: set[int]) -> None:
        exchanges = world.exchanges
        web = world.food_web
        if not exchanges.diversions or web.societies is None:
            return
        exchanges.refresh_water(world, year)
        _, flows = exchanges._flows(world, year)
        for index, project in enumerate(exchanges.diversions):
            action = project.watch.action
            source, target = action.region, action.target_region
            if source not in footprint:
                continue
            claim = self.claims.get(index)
            flow = flows[index]
            access = world._available_freshwater(source, year)
            is_short = access < DRINKING_WATER_TARGET - _TOLERANCE
            target_before = world._available_freshwater(target, year)
            requested = min(flow, max(0.0, DRINKING_WATER_TARGET - access))
            if claim is None:
                if project.water_control == "shared" or flow <= _TOLERANCE or not is_short:
                    continue
                a, b = _representative(web, source), _representative(web, target)
                if a is None or b is None or a.civilization_id == b.civilization_id:
                    continue
                claim = self.claims[index] = _Claim(
                    year,
                    index,
                    a,
                    b,
                    project,
                    source_before=access,
                    target_before=target_before,
                    requested=requested,
                )
                if not self._listening:
                    web.societies.drought_survival_observed.append(self._observe_losses)
                    web.societies.residents_migrated.append(self._observe_moves)
                    self._listening = True

            claim.source_before, claim.target_before, claim.requested = (
                access,
                target_before,
                requested,
            )
            domestic = exchanges.civil_water.domestic_deliveries
            claim.source_domestic = ordered_sum(
                q for _, q in domestic.get((source, claim.source.civilization_id), ())
            )
            claim.target_domestic = ordered_sum(
                q for _, q in domestic.get((target, claim.target.civilization_id), ())
            )
            claim.source_outside = world._water_requests.outside_water(
                world, year, source, claim.source.civilization_id
            )
            claim.target_outside = world._water_requests.outside_water(
                world, year, target, claim.target.civilization_id
            )
            claim.shared_source_access = claim.shared_target_access = None
            if claim.started == year or claim.phase == "armistice":
                continue
            old_control = project.water_control
            if not claim.parties_remain(web):
                continue
            if claim.phase == "conflict":
                original = _water_with_control(world, claim, year, "existing_diversion")
                if _both_supplied(original):
                    phase, reason = "settled", "supply_restored"
                else:
                    shared = _water_with_control(world, claim, year, "shared")
                    claim.shared_source_access, claim.shared_target_access = shared
                    if _both_supplied(shared) or _agreement_improves_supply(
                        (access, target_before), shared
                    ):
                        phase, reason = "settled", "shared_access"
                    else:
                        _water_with_control(world, claim, year, "contested")
                        continue
            elif claim.phase == "claim":
                if not is_short:
                    phase, reason = "peace", "supply_restored"
                elif flow <= _TOLERANCE:
                    phase, reason = "peace", "diversion_stopped"
                else:
                    source_after, target_after = _water_with_control(world, claim, year, "shared")
                    claim.shared_source_access, claim.shared_target_access = (
                        source_after,
                        target_after,
                    )
                    if (
                        source_after >= access - _TOLERANCE
                        and target_after >= DRINKING_WATER_TARGET - _TOLERANCE
                    ):
                        phase, reason = "peace", "spare_water"
                    else:
                        project.water_control = "contested"
                        phase, reason = "conflict", "competing_need"
            elif old_control == "existing_diversion" and is_short and flow > _TOLERANCE:
                phase, reason = "claim", "diversion_shortage"
            else:
                continue
            claim.phase, claim.pending_reason = phase, reason
            if old_control != project.water_control:
                exchanges.refresh_water(world, year)
                _, flows = exchanges._flows(world, year)

    def accept_armistice(self, world: Any, year: int, claim: _Claim, withdrawing: int) -> str:
        """Implement the withdrawing party's water concession for the remainder of this drought."""
        upstream = withdrawing == claim.source.civilization_id
        control = "existing_diversion" if upstream else "shared"
        _water_with_control(world, claim, year, control)
        claim.phase = "armistice"
        claim.pending_reason = ""
        reason = "upstream_withdrew" if upstream else "downstream_withdrew"
        self._publish(world, year, claim, claim.phase, reason)
        return "original_diversion" if upstream else "upstream_drinking_first"

    def _publish(self, world: Any, year: int, claim: _Claim, phase: str, reason: str) -> None:
        _, flows = world.exchanges._flows(world, year)
        action = claim.project.watch.action
        source, target = action.region, action.target_region
        assert target is not None  # Freshwater diversions always have two endpoints.
        event = PlanetsWaterDisputeEvent(
            year,
            claim.started,
            phase,
            reason,
            claim.project.water_control,
            source,
            target,
            claim.source.civilization_id,
            claim.target.civilization_id,
            claim.source_before,
            claim.target_before,
            claim.source_domestic,
            claim.target_domestic,
            claim.requested,
            flows[claim.index],
            world._available_freshwater(source, year),
            world._available_freshwater(target, year),
            claim.deaths,
            claim.moved_out,
            claim.moved_in,
            source_outside_region=claim.source_outside.region,
            target_outside_region=claim.target_outside.region,
            source_outside_civilization_id=claim.source_outside.civilization_id,
            target_outside_civilization_id=claim.target_outside.civilization_id,
            source_outside_water=claim.source_outside.amount,
            target_outside_water=claim.target_outside.amount,
            shared_source_access=claim.shared_source_access,
            shared_target_access=claim.shared_target_access,
        )
        self.history.append(event)
        for observer in self.observed:
            observer(event)

    def report(self, world: Any, year: int, continuing: set[int]) -> None:
        for index, claim in tuple(self.claims.items()):
            if claim.pending_reason:
                self._publish(world, year, claim, claim.phase, claim.pending_reason)
                claim.pending_reason = ""
            present = claim.parties_remain(world.food_web)
            if present and claim.project.watch.action.region in continuing:
                continue
            if not present or claim.project.water_control == "contested" or claim.phase == "armistice":
                _water_with_control(world, claim, year, "existing_diversion")
            self._publish(
                world,
                year,
                claim,
                "closed",
                "drought_ended" if present else "settlement_lost",
            )
            del self.claims[index]
        if not self.claims and self._listening:
            world.food_web.societies.drought_survival_observed.remove(self._observe_losses)
            world.food_web.societies.residents_migrated.remove(self._observe_moves)
            self._listening = False
