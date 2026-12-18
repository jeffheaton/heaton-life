"""A planet's biological history from its first wet habitat to a branching food web."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import TYPE_CHECKING, NamedTuple

from heaton_life.core import detmath

from ..asteroid import WINTER_YEARS
from ..physics import MAX_AGE, PlanetConfig, validate
from ..random import Pcg32
from .adjustments import (
    InterventionUnavailable,
    PlanetsGiftFollowUp,
    PlanetsIntervention,
    observe_gifts,
    validate_percent,
)
from .climate import ClimateLog, PlanetsClimateEvent, PlanetsClimateSample
from .conflicts import CivilizationConflicts, PlanetsConflictEvent
from .disasters import PlanetsDisasterReport, PlanetsDisasters
from .exchanges import PlanetsExchanges, local_freshwater
from .habitat import BANDS, MILLION, PlanetsHabitat, clamp
from .impact import PlanetsBiosphereSample, PlanetsImpactReport, PlanetsImpacts, sample_biosphere
from .microbes import FOUNDER, PlanetsMicrobialWeb
from .migration import relocate_households
from .network_service import maintain_networks
from .range_expansion import RANGE_OFFSETS, expand_ranges, has_range_sources
from .settlement_livelihood import SettlementLivelihood
from .territory import PlanetsTerritory
from .water_agreements import PlanetsWaterAgreement, PlanetsWaterAgreementEvent
from .water_disputes import FreshwaterDisputes, PlanetsWaterDisputeEvent
from .water_requests import FreshwaterRequests, PlanetsWaterRequestEvent
from .water_reserves import PlanetsWaterReserveReading, WaterReserves

if TYPE_CHECKING:
    from .food_web import PlanetsFoodWeb
    from .societies import PlanetsSettlement

# Existing history entries keep their three fields. Configured disasters append their setting.
RecordedCommand = tuple[int, str, int] | tuple[int, str, int, int] | PlanetsIntervention


class PlanetsUnavailableAction(NamedTuple):
    """A command in an older replay whose target no longer qualifies."""

    year: int
    kind: str
    region: int
    original: RecordedCommand
    unavailable_reason: str


PlayerAction = RecordedCommand | PlanetsUnavailableAction

FEEDING_SHARE = 0.6
_NO_WORKSHOP = (1 << 63) - 1
_MAX_ROUNDS = 96
_QUIET_ROUNDS = 40
_SERVICE_ROUNDS = 16


class _WorkshopClock(NamedTuple):
    due: int
    rounds: int
    quiet: int
    rebuilding: bool = False


def _live(stock: float, assimilated: float, maintenance: float) -> float:
    new_stock = stock * (1 - maintenance) + assimilated
    return new_stock if new_stock >= FOUNDER * 0.01 else 0.0


def _founder(parent: float, production: float, patches: int) -> float:
    return min(0.05 * parent, max(FOUNDER, 0.05 * production / patches))


class PlanetsEcology:
    """Run the ancestral ecology by itself, or connect regional communities via a session."""

    def __init__(
        self,
        config: PlanetConfig,
        seed: int,
        *,
        food_web: PlanetsFoodWeb | None = None,
        microbes: bool = False,
        origin_median_myr: float = 6.0,
        innovation_biomass: float = 5.0,
        legacy_carbon: bool = False,
    ) -> None:
        validate(config)
        if (
            not math.isfinite(origin_median_myr)
            or origin_median_myr <= 0
            or not math.isfinite(innovation_biomass)
            or innovation_biomass <= 0
        ):
            raise ValueError("Origin and innovation intervals must be positive and finite")
        self.habitat = PlanetsHabitat(config, seed, legacy_carbon=legacy_carbon)
        self.habitat.update(0)
        self.food_web = food_web
        self._workshops: dict[int, _WorkshopClock] = {}
        self._next_range = _NO_WORKSHOP
        self._range_origin: int | None = None
        self._range_index = 0
        self.digital_network_observed: list[Callable[[int, PlanetsSettlement | None], None]] = []
        self.exchanges = PlanetsExchanges()
        self._conflicts = CivilizationConflicts(seed)
        self.conflict_observed = self._conflicts.observed
        self._water_disputes = FreshwaterDisputes()
        self.water_dispute_observed = self._water_disputes.observed
        self._water_requests = FreshwaterRequests()
        self.water_request_observed = self._water_requests.observed
        self.water_agreement_observed = self._water_requests.agreements.observed
        self.microbes = PlanetsMicrobialWeb(seed) if microbes else None
        self.origin_mean = origin_median_myr / detmath.log(2.0)
        self.innovation_biomass = innovation_biomass
        self.origin_random, self.mutation_random = Pcg32(seed, 401), Pcg32(seed, 402)
        self.origin_wait = -detmath.log(self.origin_random.uniform()) * self.origin_mean
        self.mutation_wait = -detmath.log(self.mutation_random.uniform()) * innovation_biomass
        self.previous_area = self.habitat.band_habitat.copy()
        self.previous_quality = self.habitat.band_productivity.copy()
        self.active_area, self.active_food = [0.0] * BANDS, [0.0] * BANDS
        self.microbe = self.compartment = self.feeders = self.supports = self.oxidant = 0.0
        self.compartment_founder = self.tissue_founder = 0.0
        self.occupied_bands = self.founder_band = self.tissue_parent_cohort = 0
        self.microbial_branch = self.reproducing_compartments = self.reproducing_tissue = False
        self.tissue_parent_qualified = self.qualified_complex_cells = False
        self.living_habitat_myr = self.last_tick = self.age_years = 0
        self.habitable_year = self.microbial_year = self.sustained_year = -1
        self.complex_cells_year = self.complex_multicellularity_year = self.first_origin_band = -1
        self.compartment_buds = self.tissue_buds = self.origins = 0
        self.action_history: list[PlayerAction] = []
        self.sunlight_restorations: list[PlanetsIntervention] = []
        self.gift_follow_ups: list[PlanetsGiftFollowUp] = []
        self._pending_gifts = []
        self.livelihood = SettlementLivelihood()
        self._reserves = WaterReserves(config.water_reserve_years)
        self.water_reserve_observed = self._reserves.observed
        self.livelihood.review_water_reserves = lambda year, assess: self._reserves.sync(
            self, year, assess=assess
        )
        self._temporary_census = False
        self._census_years = []
        self.permanent_sunlight = 1.0
        self.sunlight_restore_year: int | None = None
        self.impacts = PlanetsImpacts()
        self.disasters = PlanetsDisasters()
        self._biosphere_samples = [sample_biosphere(self, self.age_years)]
        self._climate_log = ClimateLog(config, self)

    @property
    def territories(self) -> tuple[PlanetsTerritory, ...]:
        """Current territorial arrangements, ordered by region."""
        return self._conflicts.territory.snapshots()

    @property
    def conflict_history(self) -> tuple[PlanetsConflictEvent, ...]:
        return tuple(self._conflicts.history)

    @property
    def water_dispute_history(self) -> tuple[PlanetsWaterDisputeEvent, ...]:
        return tuple(self._water_disputes.history)

    @property
    def water_request_history(self) -> tuple[PlanetsWaterRequestEvent, ...]:
        return tuple(self._water_requests.history)

    @property
    def water_agreements(self) -> tuple[PlanetsWaterAgreement, ...]:
        return tuple(self._water_requests.agreements.active.values())

    @property
    def water_agreement_history(self) -> tuple[PlanetsWaterAgreementEvent, ...]:
        return tuple(self._water_requests.agreements.history)

    @property
    def water_reserve_history(self) -> tuple[PlanetsWaterReserveReading, ...]:
        return tuple(self._reserves.history)

    def water_reserve_at(self, region: int) -> PlanetsWaterReserveReading:
        """Return a settled region's drinking-water balance at the displayed year."""
        if (
            self.food_web is None
            or type(region) is not int
            or not 0 <= region < self.food_web.region_count
        ):
            raise ValueError("Invalid water reserve region")
        return self._reserves.at(region, self.age_years)

    @property
    def climate_history(self) -> tuple[PlanetsClimateSample, ...]:
        """Return the opening measurement and observations at completed climate updates."""
        return tuple(self._climate_log.samples)

    @property
    def climate_events(self) -> tuple[PlanetsClimateEvent, ...]:
        """Return major changes with their observed consequences in chronological order."""
        return tuple(self._climate_log.events)

    @property
    def biosphere_history(self) -> tuple[PlanetsBiosphereSample, ...]:
        """Return the opening and dated observations of biomass, species, and intelligent life."""
        return tuple(self._biosphere_samples)

    def _finish_households(self, when: int) -> None:
        # A dated farm or service failure may occur inside a large clock step.
        if when > self.livelihood.start_year:
            self.livelihood.advance(self, when)
            self.livelihood.reset_projection(when)

    def _maintain_networks(self, through: int) -> None:
        lost = maintain_networks(self.food_web, through, self._finish_households)
        if lost is not None:
            self._observe_digital_network(lost)
        web = self.food_web
        if web is not None and web.societies is not None:
            web.societies.spaceflight.age(through)

    def _refresh_spaceflight(self, year: int) -> None:
        web = self.food_web
        if web is not None and web.societies is not None:
            web.societies.spaceflight.refresh(year, web.societies.settlements)

    def _observe_digital_network(self, year: int) -> None:
        web = self.food_web
        if (
            self.digital_network_observed
            and web is not None
            and web.societies is not None
            and web.societies.peak_level >= 9
        ):
            site = web.first_working_digital_site()
            for observer in self.digital_network_observed:
                observer(year, site)

    def _record_biosphere(
        self, year: int, *, observe_network: bool = True, transient: bool = False
    ) -> None:
        if observe_network:
            # A transient census describes the same service contract at a new date.
            if not transient:
                self._refresh_spaceflight(year)
            self._observe_digital_network(year)
        self._temporary_census = False
        previous = self._biosphere_samples[-1] if self._biosphere_samples else None
        sample = sample_biosphere(self, year, previous)
        if previous is not None and previous.year == year:
            self._biosphere_samples[-1] = sample
        else:
            self._biosphere_samples.append(sample)

    def _schedule_census(self) -> None:
        web = self.food_web
        self._census_years = []
        if web is not None and web.societies is not None and web.societies.settlements:
            self._record_biosphere(self.age_years)
            self._census_years = [
                self.age_years + t for t in (1, 10, 100, 1000) if self.age_years + t <= MAX_AGE
            ]

    def trigger_asteroid_impact(self, region: int = -1) -> PlanetsImpactReport:
        receipt = self.impacts.strike(self, region)
        self.livelihood.reset(self.age_years)
        self.action_history.append((self.age_years, "chicxulub_impact", receipt.region))
        self._schedule_census()
        return receipt

    @property
    def disaster_history(self) -> tuple[PlanetsDisasterReport, ...]:
        """Before-and-after observations for player-triggered disasters."""
        return tuple(self.disasters.history)

    def trigger_disaster(
        self, kind: str, region: int = -1, setting: int = 0
    ) -> PlanetsDisasterReport:
        receipt = self.disasters.trigger(self, kind, region, setting)
        self.livelihood.reset(self.age_years)
        action = (self.age_years, kind, receipt.region)
        self.action_history.append((*action, setting) if setting else action)
        self._schedule_census()
        return receipt

    @property
    def sunlight_multiplier(self) -> float:
        return self.habitat.sunlight_multiplier

    @property
    def surface_water_inventory(self) -> float:
        return self.habitat.surface_water_inventory

    def _adjust_surface(self, sunlight: float, water: float, *, update_sea: bool = False) -> None:
        self.habitat.adjust_surface(sunlight, water)
        if self.food_web is not None:
            web = self.food_web
            web.initial_flux = self.habitat.flux * sunlight
            web.exposed[:] = self.habitat.band_surface_share
            if update_sea:
                web.waterline = web.terrain.waterline(water)
                if web.earthworks:
                    web.refresh_crossings()
        self.livelihood.reset(self.age_years)
        self.disasters._record_climate(self, self.age_years)
        self._schedule_census()

    def adjust_sunlight(self, percent: int, duration_years: int = 0) -> PlanetsIntervention:
        validate_percent("adjust_sunlight", percent)
        if type(duration_years) is not int or not 0 <= duration_years <= MAX_AGE - self.age_years:
            raise ValueError("Sunlight duration must end within the planet's timeline")
        before = self.sunlight_multiplier
        after = max(0.01, min(8.0, before * (1 + percent / 100)))
        if after == before:
            raise InterventionUnavailable("The star is already at that brightness limit")
        self._adjust_surface(after, self.surface_water_inventory)
        self.sunlight_restore_year = self.age_years + duration_years if duration_years else None
        if not duration_years:
            self.permanent_sunlight = after
        action = PlanetsIntervention(
            self.age_years, "adjust_sunlight", -1, percent, None, before, after, duration_years
        )
        self.action_history.append(action)
        return action

    def water_target(self, percent: int) -> float:
        validate_percent("adjust_water", percent)
        before = self.surface_water_inventory
        target = before * (1 + percent / 100) if before else max(0.0, 0.1 * percent / 100)
        return min(target, max(10.0, before))

    def adjust_water(self, percent: int) -> PlanetsIntervention:
        before = self.surface_water_inventory
        after = self.water_target(percent)
        if after == before:
            raise InterventionUnavailable("This change would leave the water inventory unchanged")
        self._adjust_surface(self.sunlight_multiplier, after, update_sea=True)
        action = PlanetsIntervention(
            self.age_years, "adjust_water", -1, percent, None, before, after
        )
        self.action_history.append(action)
        return action

    def advance_to_next_war(self, age_years: int) -> PlanetsConflictEvent | None:
        """Advance up to the first new war declaration or nuclear escalation."""
        self._validate_target(age_years)
        while self.age_years < age_years:
            if self.disasters.active or self._conflicts.active:
                boundary = self.age_years + 1
            else:
                boundary = min(self._production_boundary(), self._conflicts.territory.next_review)
                if self._census_years:
                    boundary = min(boundary, self._census_years[0])
            since = len(self._conflicts.history)
            self.advance_to(min(age_years, boundary))
            for notice in self._conflicts.history[since:]:
                if notice.phase in ("war", "nuclear"):
                    return notice
        return None

    def _validate_target(self, age_years: int) -> None:
        if type(age_years) is not int or not self.age_years <= age_years <= MAX_AGE:
            raise ValueError(
                "Advance to an integer age between the current age and ten billion years"
            )

    def advance_to(self, age_years: int) -> None:
        self._validate_target(age_years)
        end = self.sunlight_restore_year
        if end is not None and end <= age_years:
            self._advance_to(end)
            before = self.sunlight_multiplier
            self._adjust_surface(self.permanent_sunlight, self.surface_water_inventory)
            self.sunlight_restorations.append(
                PlanetsIntervention(
                    end, "sunlight_restored", -1, 0, None, before, self.permanent_sunlight
                )
            )
            self.sunlight_restore_year = None
        self._advance_to(age_years)

    def _landscape_freshwater(self, region, year):
        return clamp(
            local_freshwater(self, region, year) + self.food_web.diverted_water.get(region, 0.0)
        )

    def _available_freshwater(self, region, year):
        raw = self._landscape_freshwater(region, year)
        return clamp(
            raw
            + self._reserves.draw(region, year, raw)
            + self.food_web.civil_drinking_water.get(region, 0.0)
        )

    def _assess_migration(self, year, affected=None):
        web = self.food_web
        if web is None or web.societies is None or not web.societies.sites:
            return False
        self.exchanges.refresh_water(self, year)

        return relocate_households(
            web.societies, year, affected, lambda region: self._available_freshwater(region, year)
        )

    def _dispatch_food_relief(self, year: int) -> bool:
        web = self.food_web
        return bool(web and web.societies and web.societies.dispatch_food_relief(year))

    def _production_boundary(self) -> int:
        sample = (self.last_tick + 1) * MILLION
        if self.impacts.history:
            clears = self.impacts.history[-1].year + WINTER_YEARS
            if sample < clears and self.impacts.transmission(sample) < 1:
                sample = clears
        return self.disasters.defer_tick(sample)

    @property
    def next_civilization_year(self) -> int:
        """Next scheduled workshop opportunity in planet years, or 2**63 - 1 if idle."""
        return min((clock.due for clock in self._workshops.values()), default=_NO_WORKSHOP)

    @property
    def next_civilization_review_year(self) -> int | None:
        """First farm lapse or restart while idle, or None during work or with no review pending."""
        if any(not clock.rebuilding or clock.rounds for clock in self._workshops.values()):
            return None
        web = self.food_web
        if web is None or web.societies is None or web.first_working_digital_site() is not None:
            return None
        next_year = self.next_civilization_year
        for site in web.societies.settlements:
            if (
                site._next_planting is not None
                and self.age_years < site._next_planting < self._production_boundary()
            ):
                next_year = min(next_year, site._next_planting)
            if site.current_level < 3 or site._farm_lapse is None:
                continue
            due = max(site._farm_lapse, (site.industry._last_exchange_year or 0) + 1)
            if due > self.age_years:
                next_year = min(next_year, due)
        return None if next_year == _NO_WORKSHOP else next_year

    @staticmethod
    def _workshop_progress(site: PlanetsSettlement, year: int) -> bool:
        school = site.industry.school
        port = site.industry.regional_port
        if port is not None and (
            port.first_terminal_year == year or port.first_operator_year == year
        ):
            return True
        return site.new_workshop_peak or (
            school is not None
            and (
                school.first_graduation_year == year
                or school.first_sample_year == year
                or school.first_joint_year == year
            )
        )

    def _schedule_workshops(self, year: int) -> None:
        self._workshops.clear()
        web = self.food_web
        if web is None or web.societies is None:
            return
        for site in web.societies.settlements:
            # A town still seeking science can reopen work from a fresh harvest.
            eligible = (site.current_level >= 4 and site.peak_level < 6) or site.repeat_tool_due
            if (
                eligible or self._workshop_progress(site, year)
            ) and site.civilization_id not in self._workshops:
                self._schedule_civilization(year, site.civilization_id, 0, 0)

        for site in web.societies.settlements:
            if site.civilization_id in self._workshops:
                continue
            if site.current_level == 3 and site.can_replant() and site.labor > 0:
                self._schedule_civilization(year, site.civilization_id, 1, 0, True)
            elif site.renewal_surplus > 0:
                self._schedule_replanting(year, site.civilization_id, True)

    def _schedule_civilization(
        self, year: int, civ_id: int, rounds: int, quiet: int, rebuilding: bool = False
    ) -> None:
        assert self.food_web is not None and self.food_web.societies is not None
        if rebuilding and rounds >= 8:
            active = [
                site.current_level
                for site in self.food_web.societies.settlements
                if site.civilization_id == civ_id and site.renewal_surplus > 0
            ]
            if rounds >= 24 or not 6 <= max(active, default=0) < 9:
                self._schedule_replanting(year, civ_id, True)
                return
        delay = self.food_web.workshop_delay(civ_id, planning=True)
        if (
            delay is not None
            and rounds < _MAX_ROUNDS
            and quiet < _QUIET_ROUNDS
            and (quiet < _SERVICE_ROUNDS or delay != 1)
        ):
            if year + delay < self._production_boundary():
                self._workshops[civ_id] = _WorkshopClock(year + delay, rounds, quiet, rebuilding)
            return
        self._schedule_replanting(year, civ_id, rebuilding or not rounds)

    def _schedule_replanting(self, year: int, civ_id: int, require_surplus: bool) -> None:
        assert self.food_web is not None and self.food_web.societies is not None
        last, ready = year, False
        for site in self.food_web.societies.settlements:
            if site.civilization_id == civ_id and site.current_level >= 3:
                last = max(last, site._farm_lapse or year)
                ready |= site.can_replant() and (not require_surplus or site.renewal_surplus > 0)
        if ready and last + 100 < self._production_boundary():
            self._workshops[civ_id] = _WorkshopClock(last + 100, 0, 0, True)

    def _emergency_active(self, year: int) -> bool:
        return bool(
            self.disasters.active
            or self._conflicts.active
            or self.disasters._service_recovery is not None
            or self.impacts.transmission(year) < 1
        )

    def _advance_range(self, year: int) -> None:
        assert self._range_origin is not None
        self.disasters.advance(self, year)
        self._next_range = _NO_WORKSHOP
        if not self._emergency_active(year):
            moved, households = expand_ranges(self.food_web, year)
            if not moved:
                return
            if households:
                self.livelihood.reset_projection(year)
            if self._biosphere_samples[-1].year == year:
                # A workshop on this date already reported any network change.
                self._record_biosphere(year, observe_network=False)
        self._range_index += 1
        if self._range_index < len(RANGE_OFFSETS):
            self._next_range = self._range_origin + RANGE_OFFSETS[self._range_index]

    def _advance_workshops(self, year: int) -> None:
        self.disasters.advance(self, year, workshop=True)
        # Emergencies already have their own operators and maintenance budgets.
        if self._emergency_active(year):
            self._workshops.clear()
            return

        web = self.food_web
        assert web is not None and web.societies is not None
        # Recheck the surplus after projecting household needs. All civilizations due
        # this year trade together, in the same order as at the harvest.
        due = {}
        for civ_id, clock in tuple(self._workshops.items()):
            if clock.due == year:
                del self._workshops[civ_id]
                if clock.rebuilding and not clock.rounds:
                    sites = [s for s in web.societies.settlements if s.civilization_id == civ_id]
                    if any(s.current_level >= 3 and not s._keeping_farms for s in sites) or not any(
                        (s.current_level == 2 or s._keeping_farms) and s.can_replant()
                        for s in sites
                    ):
                        continue
                if web.workshop_delay(civ_id, planning=True) is not None:
                    due[civ_id] = clock
        working = [site for site in web.societies.settlements if site.civilization_id in due]
        if not working:
            self._maintain_networks(year)
            return
        previous_count = len(web.societies._civilizations)
        web.work_between_harvests(year, self.oxidant, working)
        self.livelihood.reset_projection(year)
        self._maintain_networks(year)
        self._record_biosphere(year)
        progressed = {
            site.civilization_id for site in working if self._workshop_progress(site, year)
        }
        for civ_id, clock in due.items():
            quiet = 0 if civ_id in progressed else clock.quiet + 1
            self._schedule_civilization(year, civ_id, clock.rounds + 1, quiet, clock.rebuilding)
        # An independent outpost already worked this round, under its sponsor.
        for i in range(previous_count, len(web.societies._civilizations)):
            new_civ = web.societies._civilizations[i]
            if new_civ.parent_civilization_id is not None:
                self._schedule_civilization(year, new_civ.id, 1, 0)

    def _advance_to(self, age_years: int) -> None:
        while True:
            census = self._census_years[0] if self._census_years else MAX_AGE + 1
            due = self.exchanges.next_year
            year = min(census, due)
            if year > age_years:
                break
            self._advance_interval(year)
            if census == year:
                ordered = self.exchanges.deliver_ordered_food(self, year, production_tick=False)
                food = self._dispatch_food_relief(year)
                self.exchanges.plan_civil_water(self, year)
                moved = self._assess_migration(year)
                if ordered or food or moved:
                    self.livelihood.reset(year)
                else:
                    self._reserves.sync(self, year)
                self._census_years.pop(0)
                self._temporary_census = False
            if due == year:
                self.exchanges.advance(self, year)
            if census == year:
                self._conflicts.discover(self, year)
        self._advance_interval(age_years)

    def _advance_interval(self, age_years: int) -> None:
        if age_years <= self.age_years:
            return
        if self._temporary_census:
            self._biosphere_samples.pop()
            self._temporary_census = False
        target = age_years // MILLION
        while (
            self.last_tick < target
            or self.next_civilization_year <= age_years
            or self._next_range <= age_years
        ):
            sample = self._production_boundary()
            due = self.next_civilization_year
            if due <= self._next_range and due < sample and due <= age_years:
                self._advance_workshops(due)
                continue
            if self._next_range < sample and self._next_range <= age_years:
                self._advance_range(self._next_range)
                continue
            if sample > age_years:
                break
            self.disasters.advance(self, sample, production_year=sample)
            if self._production_boundary() > sample:
                continue
            if self.food_web is not None:
                self.food_web.plant_recovery.clear()
                self.food_web.has_plant_recovery_history = False
            self.last_tick += 1
            self._tick(self.last_tick, sample)
            self.exchanges.after_ecology(self, sample)
            self._dispatch_food_relief(sample)
            self.exchanges.plan_civil_water(self, sample)
            self._assess_migration(sample)
            self.livelihood.reset(sample)
            self._conflicts.discover(self, sample)
            self._schedule_workshops(sample)
            self._range_origin = sample if has_range_sources(self.food_web) else None
            self._range_index = 0
            self._next_range = (
                sample + RANGE_OFFSETS[0] if self._range_origin is not None else _NO_WORKSHOP
            )
        self.disasters.advance(self, age_years)
        self.age_years = age_years
        if (
            self.food_web is not None
            and (
                self._range_origin is not None
                or self.food_web.has_plant_recovery_history
                or (self.food_web.societies is not None and self.food_web.societies.settlements)
            )
            and self._biosphere_samples[-1].year < age_years
        ):
            self._record_biosphere(age_years, transient=True)
            self._temporary_census = True

    def _end_biosphere(self) -> None:
        if self.microbes is not None:
            self.microbes.retain_habitat(0.0, self.age_years)
        self.occupied_bands = 0
        self.microbe = self.compartment = self.feeders = self.supports = 0.0
        self.microbial_branch = self.reproducing_compartments = self.reproducing_tissue = False
        self.qualified_complex_cells = self.tissue_parent_qualified = False
        self.living_habitat_myr = 0
        self.mutation_wait = -detmath.log(self.mutation_random.uniform()) * self.innovation_biomass

    def _tick(self, age_myr: int, year: int) -> None:
        climate = self.habitat
        climate.update(age_myr)
        climate_change = self._climate_log.begin_update(self, age_myr, year)
        light = self.impacts.close_light_budget(self.disasters.shade_years)
        self.disasters.shade_years = 0.0
        suitable = 0
        origin_area = old_occupied = retained_occupied = 0.0
        for i in range(BANDS):
            area = min(self.previous_area[i], climate.band_habitat[i]) / BANDS
            quality = min(self.previous_quality[i], climate.band_productivity[i])
            self.active_area[i] = area
            self.active_food[i] = area * quality
            if light < 1:
                self.active_food[i] *= 1 - (1 - light) * climate.band_surface_share[i] * (
                    1 - climate.surface_mineral_share(age_myr)
                )
            bit = 1 << i
            if 0.55 * quality > 0.04 and 0.18 * self.active_food[i] >= FOUNDER:
                suitable |= bit
                origin_area += area
            if self.occupied_bands & bit:
                old_occupied += self.previous_area[i]
                if suitable & bit:
                    retained_occupied += self.previous_area[i]
            self.previous_area[i] = climate.band_habitat[i]
            self.previous_quality[i] = climate.band_productivity[i]
        if suitable and self.habitable_year < 0:
            self.habitable_year = year
        if self.occupied_bands & suitable != self.occupied_bands:
            retained = retained_occupied / old_occupied if old_occupied > 0 else 0.0
            if self.microbes is not None:
                self.microbes.retain_habitat(retained, year)
            self.microbe *= retained
            self.compartment *= retained
            self.feeders *= retained
            self.supports *= retained
            self.occupied_bands &= suitable
            if not self.occupied_bands:
                self._end_biosphere()
        if self.microbial_branch:
            self.occupied_bands |= (
                (self.occupied_bands << 1) | (self.occupied_bands >> 1)
            ) & suitable
        startup = 0.0
        if (
            not self.occupied_bands
            and origin_area > 0
            and not (self.food_web is not None and self.food_web.has_living_stock)
        ):
            self.origin_wait -= origin_area
            if self.origin_wait <= 0:
                choice = self.origin_random.uniform() * origin_area
                for i in range(BANDS):
                    bit = 1 << i
                    if not suitable & bit:
                        continue
                    choice -= self.active_area[i]
                    if choice <= 0:
                        self.occupied_bands = bit
                        self.founder_band = i
                        break
                startup = self.microbe = FOUNDER
                if self.microbes is not None:
                    self.microbes.start(year, climate.band_surface_share[self.founder_band])
                self.origins += 1
                self.origin_wait = -detmath.log(self.origin_random.uniform()) * self.origin_mean

        living_bands = self.occupied_bands.bit_count()
        local_area = local_food = surface_food = 0.0
        for i in range(BANDS):
            if self.occupied_bands & (1 << i):
                local_area += self.active_area[i]
                local_food += self.active_food[i]
                surface_food += self.active_food[i] * climate.band_surface_share[i]
        surface_food *= 1 - climate.surface_mineral_share(age_myr)
        quality = local_food / local_area if local_area > 0 else 0.0
        supply = max(0.0, 0.18 * local_food - startup)
        tissue = min(self.feeders / FEEDING_SHARE, self.supports / (1 - FEEDING_SHARE))
        chemical = max(0.0, 1 - surface_food / local_food) if local_food > 0 else 0.0
        mineral_redox = chemical * quality / (0.12 + quality)
        redox = self.oxidant + (1 - self.oxidant) * mineral_redox
        efficiency = 1 + 2.2 * redox
        basic_demand = self.microbe * 0.55 * quality
        complex_demand = self.compartment * 0.55 * quality * efficiency
        tissue_demand = tissue * 0.55 * quality * efficiency * (1 + redox * quality)
        demand = basic_demand + complex_demand + tissue_demand
        pore = (
            min(0.20 * basic_demand, 0.08 * supply)
            if self.microbes is not None and complex_demand + tissue_demand > 0
            else 0.0
        )
        shared_supply, shared_demand = supply - pore, demand - pore
        available = shared_supply / (shared_supply + shared_demand) if shared_demand > 0 else 0.0
        basic_food = pore + (basic_demand - pore) * available
        complex_food = complex_demand * available
        tissue_food = tissue_demand * available
        sunlit = (
            (basic_food + complex_food + tissue_food) * (surface_food / local_food)
            if local_food > 0
            else 0.0
        )
        self.oxidant += 0.005 * (sunlit / (0.004 + sunlit) - self.oxidant)
        if self.microbes is None:
            self.microbe = _live(self.microbe, basic_food, 0.04)
        else:
            self.microbe, self.compartment = self.microbes.feed(
                year,
                self.microbe,
                basic_food,
                complex_food,
                1 - chemical,
                self.reproducing_compartments,
                self.compartment,
                self.feeders + self.supports,
            )
        self.compartment = _live(self.compartment, complex_food, 0.075)
        self.feeders = _live(self.feeders, tissue_food * FEEDING_SHARE, 0.09)
        self.supports = _live(self.supports, tissue_food * (1 - FEEDING_SHARE), 0.105)
        if not self.feeders or not self.supports:
            self.feeders = self.supports = 0.0
        if not self.microbial_branch and self.microbe >= 2 * FOUNDER:
            self.microbial_branch = True
            if self.microbial_year < 0:
                self.microbial_year = year
                self.first_origin_band = self.founder_band
        if self.compartment > 0 and self.compartment >= 2 * self.compartment_founder:
            self.reproducing_compartments = True
        if (
            self.feeders > 0
            and self.feeders >= 2 * FEEDING_SHARE * self.tissue_founder
            and self.supports >= 2 * (1 - FEEDING_SHARE) * self.tissue_founder
        ):
            self.reproducing_tissue = True
        self.living_habitat_myr = (
            self.living_habitat_myr + 1 if self.microbial_branch and self.occupied_bands else 0
        )
        if self.living_habitat_myr > 100:
            if self.sustained_year < 0:
                self.sustained_year = year
            if self.compartment > 0 and self.reproducing_compartments:
                self.qualified_complex_cells = True
                if self.tissue_parent_cohort == self.compartment_buds:
                    self.tissue_parent_qualified = True
                if self.complex_cells_year < 0:
                    self.complex_cells_year = year
            if (
                self.tissue_parent_qualified
                and self.feeders > 0
                and self.reproducing_tissue
                and self.complex_multicellularity_year < 0
            ):
                self.complex_multicellularity_year = year

        if self.food_web is not None:
            budget = 0.18 * local_food
            remaining = max(0.0, supply - basic_food - complex_food - tissue_food)
            unused = min(1.0, remaining / budget) if budget > 0 else 0.0
            algal_parent = (
                min(complex_food, 0.25 * self.compartment)
                if self.qualified_complex_cells and self.reproducing_compartments
                else 0.0
            )
            grazer_parent = (
                min(
                    tissue_food,
                    0.25
                    * min(
                        self.feeders / FEEDING_SHARE,
                        self.supports / (1 - FEEDING_SHARE),
                    ),
                )
                if self.tissue_parent_qualified and self.reproducing_tissue
                else 0.0
            )
            algal_founder, grazer_founder = self.food_web.tick(
                age_myr,
                climate,
                self.active_food,
                self.occupied_bands,
                algal_parent,
                grazer_parent,
                unused,
                self.oxidant,
                light,
                year,
            )
            self.compartment -= algal_founder
            self.feeders -= FEEDING_SHARE * grazer_founder
            self.supports -= (1 - FEEDING_SHARE) * grazer_founder

        basic_divisions = (
            basic_food
            if self.microbial_branch and not self.compartment and self.microbe >= 4 * FOUNDER
            else 0.0
        )
        complex_divisions = (
            complex_food
            if self.reproducing_compartments
            and not self.feeders
            and self.compartment >= 4 * FOUNDER
            else 0.0
        )
        opportunities = basic_divisions + complex_divisions
        self.mutation_wait -= opportunities
        if opportunities > 0 and self.mutation_wait <= 0:
            if self.mutation_random.uniform() * opportunities < basic_divisions:
                self.compartment_founder = _founder(self.microbe, basic_divisions, living_bands)
                self.microbe -= self.compartment_founder
                self.compartment = self.compartment_founder
                self.reproducing_compartments = self.qualified_complex_cells = False
                self.compartment_buds += 1
            else:
                self.tissue_founder = _founder(self.compartment, complex_divisions, living_bands)
                self.compartment -= self.tissue_founder
                self.feeders = self.tissue_founder * FEEDING_SHARE
                self.supports = self.tissue_founder * (1 - FEEDING_SHARE)
                self.tissue_parent_cohort = self.compartment_buds
                self.tissue_parent_qualified = self.qualified_complex_cells
                self.reproducing_tissue = False
                self.tissue_buds += 1
            self.mutation_wait = (
                -detmath.log(self.mutation_random.uniform()) * self.innovation_biomass
            )
        if self.microbes is not None:
            self.microbes.partition_primary(self.microbe)
        if (
            self.occupied_bands
            and self.microbe + self.compartment + self.feeders + self.supports == 0
        ):
            self._end_biosphere()
        self._record_biosphere(year)
        if climate_change is not None:
            self._climate_log.finish_update(self, climate_change)
        if self._pending_gifts:
            observe_gifts(self, year)
