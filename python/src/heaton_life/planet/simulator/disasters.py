"""Player disasters on the running ecology and the recovery of food and public services."""

from __future__ import annotations

import math
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from heaton_life.core import detmath

from ..physics import MAX_AGE
from .adjustments import InterventionUnavailable
from .civil_water import DRINKING_WATER_TARGET
from .crafts import _covers_order
from .habitat import MILLION
from .impact import PlanetsImpactReport, _disturb_basal
from .megadrought import PlanetsMegadrought
from .orbital_trade import orbital_sources, seek_remote_contacts
from .power_outages import PlanetsPowerOutage, _RecoveryLinks
from .societies import _RELIEF_TARGET, PlanetsDroughtSurvival, PlanetsSettlement
from .solar_storm import PlanetsSolarStorm
from .tsunami import PlanetsTsunami

if TYPE_CHECKING:
    from .ecology import PlanetsEcology

_DURATION = {
    # Index zero is the standard setting for existing saves and callers.
    "tsunami": (0, 0, 0),
    "megadrought": (40, 20, 60),
    "explosive_eruption": (5, 3, 8),
    "solar_storm": (1, 1, 1),
    "nuclear_war": (8, 8, 8),
}
DISASTER_KINDS = frozenset(_DURATION)
REGIONAL_DISASTERS = frozenset(("tsunami", "megadrought", "explosive_eruption"))


@dataclass
class PlanetsDisasterReport:
    year: int
    region: int
    kind: str
    end_year: int
    affected_regions: int = 0
    released_carbon_ppm: float = 0.0
    completed: bool = False
    managed_food_before: float = 0.0
    managed_food_after: float = 0.0
    managed_food_at_end: float = 0.0
    biomass_before: float = 0.0
    biomass_after: float = 0.0
    biomass_at_end: float = 0.0
    living_species_before: int = 0
    living_species_after: int = 0
    living_species_at_end: int = 0
    intelligent_population_before: int = 0
    intelligent_population_after: int = 0
    intelligent_population_at_end: int = 0
    working_links_before: int = 0
    working_links_after: int = 0
    working_links_at_end: int = 0
    setting: int = 0
    automatic: bool = False
    tsunami: PlanetsTsunami | None = None
    drought: PlanetsMegadrought | None = None
    solar_storm: PlanetsSolarStorm | None = None
    power_outages: tuple[PlanetsPowerOutage, ...] = ()
    checking_service_recovery: bool = False
    _initial_smoke_loss: float = field(default=0.0, repr=False)

    def smoke_sunlight_loss_at(self, year: int) -> float:
        """Fraction of incoming sunlight lost to this event's smoke."""
        if not self.year <= year < self.end_year:
            return 0.0
        return self._initial_smoke_loss * ((self.end_year - year) / (self.end_year - self.year))

    def smoke_spread_at(self, year: int) -> float:
        """Illustrated atmospheric mixing over the first two years of the disruption."""
        if self.smoke_sunlight_loss_at(year) <= 0:
            return 0.0
        return min(1.0, 0.25 + 0.375 * (year - self.year))

    def measure(self, world: PlanetsEcology, when: int, phase: str) -> None:
        world._record_biosphere(when)
        living = world._biosphere_samples[-1]
        receipt = PlanetsImpactReport()
        if world.food_web is not None:
            world.food_web.census_impact(receipt, False)
        for name, value in (
            ("managed_food", receipt.managed_food_before),
            ("biomass", living.biomass),
            ("living_species", living.living_species),
            ("intelligent_population", living.intelligent_population),
            ("working_links", receipt.working_links_before),
        ):
            setattr(self, f"{name}_{phase}", value)


@dataclass
class _Episode:
    report: PlanetsDisasterReport
    footprint: dict[int, float]
    shade: float
    lighting_sites: dict[PlanetsSettlement, PlanetsPowerOutage] = field(default_factory=dict)

    # Only reciprocal, pre-disruption peers can reuse their surviving district terminals.
    district_pairs: list[tuple[PlanetsSettlement, PlanetsSettlement]] = field(default_factory=list)

    links: _RecoveryLinks | None = None

    def remaining(self, year):
        duration = self.report.end_year - self.report.year
        return max(0.0, min(1.0, (self.report.end_year - year) / duration))


class PlanetsDisasters:
    def __init__(self):
        self.history: list[PlanetsDisasterReport] = []
        self.active: list[_Episode] = []
        self.last_year = 0
        self.shade_years = 0.0
        self._service_recovery: _Episode | None = None
        self._solar_followups: list[_Episode] = []
        self._other_recovery_reports: list[_Episode] = []
        self._service_epoch = 0
        self._next_service_year = MAX_AGE + 1

    def _observed_episode(self):
        if self._service_recovery is not None:
            return self._service_recovery
        for event in self.active:
            if event.report.kind == "nuclear_war":
                return event
        return next((e for e in self.active if e.report.kind == "solar_storm"), None)

    def recovery_links(self):
        event = self._observed_episode()
        return event.links.latest if event is not None and event.links is not None else ()

    def transmission(self, year: float) -> float:
        light = 1.0
        for event in self.active:
            light *= 1 - event.shade * event.remaining(year)
        return light

    def cooling(self, year: float) -> float:
        return 12 * (1 - self.transmission(year))

    def wetness(self, region: int, year: float) -> float:
        wet = 1.0
        for event in self.active:
            if event.report.kind == "megadrought":
                wet *= 1 - 0.8 * event.footprint.get(region, 0) * event.remaining(year)
        return wet

    @staticmethod
    def _coastal_temperature(world, i, cooling):
        return world.habitat.local_temperature(world.food_web.region_band[i], i, cooling)

    def _liquid_sea(self, world, i, cooling):
        return world.food_web.depth_at(i) > 0 and (
            273.15
            <= self._coastal_temperature(world, i, cooling)
            < world.habitat.sample_boiling_point
        )

    def _footprint(self, world, kind, region, setting):
        if (
            type(kind) is not str
            or kind not in DISASTER_KINDS
            or type(region) is not int
            or region < -1
        ):
            raise ValueError("Invalid disaster kind or region")
        web = world.food_web
        if web is None:
            raise InterventionUnavailable("This intervention needs a regional food web")
        if kind not in REGIONAL_DISASTERS:
            if region != -1:
                raise ValueError("This disaster applies to the whole world")
            if kind == "nuclear_war" and (web.societies is None or web.societies.current_level < 8):
                raise InterventionUnavailable(
                    "Nuclear war requires an active Atomic or higher civilization"
                )
            return -1, {}
        if region >= web.region_count:
            raise ValueError("This disaster requires a valid region")
        h = world.habitat
        if kind == "explosive_eruption" and h.volcanic_supply <= 0:
            raise InterventionUnavailable(
                "An explosive eruption requires an active volcanic source"
            )

        cooling = self.cooling(world.age_years) + world.impacts.cooling(world.age_years)

        def eligible(i):
            if kind == "explosive_eruption":
                return True
            if (
                h.surface_water_inventory <= 0
                or web.depth_at(i) > 0
                or not 251.15
                <= self._coastal_temperature(world, i, cooling)
                < h.sample_boiling_point
            ):
                return False
            return kind == "megadrought" or any(
                self._liquid_sea(world, j, cooling) for j in web.neighbors[i]
            )

        if region < 0:
            region = next(
                (i for i in range(web.region_count) if web.depth_at(i) == 0 and eligible(i)),
                -1,
            )
            if region < 0 and kind == "explosive_eruption":
                region = 0
        if region < 0 or not eligible(region):
            raise InterventionUnavailable("No suitable land region for this disaster")
        footprint = {region: 1.0}
        if kind == "tsunami" and setting == 1:
            return region, footprint
        for i in web.neighbors[region]:
            if i != region and eligible(i):
                footprint[i] = 0.5
        if kind == "tsunami" and setting == 2:
            first_ring = [i for i in footprint if i != region]
            for coast in first_ring:
                for i in web.neighbors[coast]:
                    if i not in footprint and eligible(i):
                        footprint[i] = 0.25
        return region, footprint

    def can_escalate_nuclear(self, world: PlanetsEcology, year: int) -> bool:
        return bool(
            year <= MAX_AGE - _DURATION["nuclear_war"][0]
            and world.food_web.societies.current_level >= 8
            and not any(event.report.kind == "nuclear_war" for event in self.active)
        )

    def trigger(
        self,
        world: PlanetsEcology,
        kind: str,
        region: int,
        setting: int = 0,
        *,
        year: int | None = None,
    ) -> PlanetsDisasterReport:
        if type(setting) is not int or not 0 <= setting <= 2:
            raise ValueError("Invalid Planets disaster setting")
        region, footprint = self._footprint(world, kind, region, setting)
        if any(e.report.kind == kind and e.report.region == region for e in self.active):
            raise ValueError("This disaster is already active here")
        automatic = year is not None
        year = world.age_years if year is None else year
        web = world.food_web
        culture = web.societies if web is not None else None
        h = world.habitat
        pressure = h.pressure_at(year / MILLION)
        atmospheric = min(1.0, 1.1 * pressure / (0.1 + pressure))
        shade = {"explosive_eruption": 0.25, "nuclear_war": 0.45}.get(kind, 0) * atmospheric
        report = PlanetsDisasterReport(
            year,
            region,
            kind,
            year + _DURATION[kind][setting],
            len(footprint),
            setting=setting,
            automatic=automatic,
        )
        if kind == "megadrought":
            opening_plants = {
                i: float(web.shore.plants.population.stock[i]) if web.shore is not None else 0.0
                for i in footprint
            }
            report.drought = PlanetsMegadrought(year, report.end_year, footprint, opening_plants)
        if web is not None and (kind == "megadrought" or shade > 0):
            web.hold_plant_recovery(report.end_year, footprint if kind == "megadrought" else None)
        event = _Episode(report, footprint, shade)
        report.measure(world, year, "before")
        if kind == "tsunami":
            cooling = self.cooling(year) + world.impacts.cooling(year)
            report.tsunami = PlanetsTsunami.from_coast(
                web, footprint, lambda i: self._liquid_sea(world, i, cooling)
            )
            exposure = {
                i: weight * report.tsunami.exposed_land_fraction[i]
                for i, weight in footprint.items()
            }
            web.disturb_regions(year, exposure, kind)
        elif kind == "explosive_eruption":
            web.disturb_regions(year, footprint, kind, clear_year=report.end_year)
            report.released_carbon_ppm = h.release_stored_carbon(pressure)
            web.excavate_basin(region, "volcanic_caldera", world.surface_water_inventory)
        previous = self._observed_episode()
        if culture is not None and kind in ("solar_storm", "nuclear_war"):
            event.links = _RecoveryLinks(culture, year)
            event.lighting_sites = {
                site: PlanetsPowerOutage(
                    site.region,
                    site.species_id,
                    site.civilization_id,
                    site.industry.power_consumed,
                    _outage_year=year,
                    _original_site=site,
                )
                for site in culture.settlements
                if site.industry.power_consumed > 0
            }
            report.power_outages = tuple(event.lighting_sites.values())
            for site in event.lighting_sites:
                shop = site.industry
                if (
                    shop.packets_sent <= 0
                    or shop.packets_received <= 0
                    or shop.last_packet_peer <= site.region
                ):
                    continue
                peer = culture.site_in_region(site, shop.last_packet_peer)
                if (
                    peer in event.lighting_sites
                    and peer.industry.last_packet_peer == site.region
                    and peer.industry.packets_sent > 0
                    and peer.industry.packets_received > 0
                ):
                    event.district_pairs.append((site, peer))
        if kind == "solar_storm":
            report.solar_storm = PlanetsSolarStorm(
                year, report.end_year, atmospheric, report.power_outages, setting
            )
            if culture is not None:
                regions = set()
                for site in culture.settlements:
                    shop = site.industry
                    if (
                        shop.power_generated <= 0
                        and shop.power_consumed <= 0
                        and site.current_level < 8
                        and shop.grid_repair_work <= 0
                    ):
                        continue
                    regions.add(site.region)
                    sine = abs(
                        (2.0 * (site.region // web.sectors) + 1) / (web.region_count // web.sectors)
                        - 1
                    )
                    damage = 0.05 * max(0.0, sine - (0.80 - 0.15 * setting))
                    damage = shop.spend_grid_parts(damage)
                    shop.trip_storm_grid(site.current_level, damage, year)
                    self._solar_level(
                        culture,
                        site,
                        year,
                        "Storm damage interrupted electrical service."
                        if damage > 0
                        else "Grid protection restarted local power. Network terminals must reconnect.",
                    )
                report.affected_regions = len(regions)
                if event.lighting_sites:
                    self._solar_followups.append(event)
                    report.checking_service_recovery = True
                    if previous is None:
                        self._service_recovery = event
                    self._service_epoch = year
                    self._next_service_year = year + 1
                for storm in self._solar_followups:
                    self._observe_power(web, storm, year)
        if kind == "nuclear_war":
            if not self._solar_followups:
                self._end_service_recovery()
            report._initial_smoke_loss = shade
            for site in culture.settlements:
                site.household_food *= (0.5, 0.75, 1.0)[setting]
                site.reserve *= (0.5, 0.75, 1.0)[setting]
                site.nursery *= 0.5
                site.reduce_managed_harvest(0.5)
                site.industry.interrupt_for_impact()
                site.local_level = min(2, site.local_level)
                culture.report(
                    year,
                    site,
                    min(site.current_level, site.local_level),
                    "Wartime disruption interrupted supplies and civilian industry.",
                )
            report.affected_regions = len({s.region for s in culture.settlements})
            for storm in self._solar_followups:
                self._observe_power(web, storm, year)
        if event.links is not None:
            event.links.observe(web)
            if (
                (kind == "solar_storm" or self._solar_followups)
                and previous is not None
                and previous.links is not None
            ):
                previous.links.reset_shift(year)
                previous.links.observe(web)
        if culture is not None:
            culture.resolve_grid_losses(year)
            culture.current_level = max((s.current_level for s in culture.settlements), default=0)
        self.history.append(report)
        self.last_year = year
        if report.end_year > year:
            self.active.append(event)
        if automatic:
            world.livelihood.reset(year)
        self._record_climate(world, year, report.released_carbon_ppm)
        report.measure(world, year, "after")
        if report.end_year == year:
            self._finish(world, event, year)
        return report

    def defer_tick(self, year: int) -> int:
        # A deferred geological update can fall inside another overlapping disaster.
        for event in self.active:
            year = max(year, event.report.end_year)
        return year

    def _settlement_survival(self, world, year, regions):
        web = world.food_web
        world.exchanges.refresh_water(world, year)
        culture = web.societies
        if culture is None:
            return
        losses = False
        for index in reversed(range(len(culture.sites))):
            site = culture.sites[index]
            if site.region not in regions or site.last_drought_survival_year == year:
                continue
            before = web.demography.inhabitants(web, site)
            if before <= 0:
                continue
            pantry = site.household_food
            water = world._available_freshwater(site.region, year)
            food_sufficiency = min(1.0, pantry / _RELIEF_TARGET)
            water_sufficiency = min(1.0, water / DRINKING_WATER_TARGET)
            food_hazard = 0.12 * (1 - food_sufficiency)
            water_hazard = 0.20 * (1 - water_sufficiency)
            hazard = food_hazard + water_hazard
            if site.last_drought_survival_year != year - 1 or hazard == 0:
                site.drought_death_remainder = 0.0
            site.last_drought_survival_year = year
            expected = before * (1 - detmath.exp(-hazard)) + site.drought_death_remainder
            deaths = max(0, min(before, math.floor(expected + 0.5)))
            site.drought_death_remainder = expected - deaths
            food_deaths = math.floor(deaths * food_hazard / hazard + 0.5) if hazard else 0
            if deaths:
                losses = True
                web.demography.lose_settled_residents(web, site, before, deaths)
                if deaths == before:
                    culture.report(
                        year,
                        site,
                        0,
                        "The settlement lost its last residents to a shortage of food or drinking water.",
                    )
                    culture.remove(index)
                    pop, hunter, animal = web.settlement_residents(site)
                    if pop.stock[site.region] == 0:
                        web.commit(
                            pop,
                            {site.region: "The last local residents died during the drought."},
                            hunter is not None,
                            animal,
                            only_region=site.region,
                        )
            web.societies.record_drought_survival(
                PlanetsDroughtSurvival(
                    year,
                    site.region,
                    site.species_id,
                    site.civilization_id,
                    before,
                    food_deaths,
                    deaths - food_deaths,
                    before - deaths,
                    pantry,
                    water,
                    food_sufficiency,
                    water_sufficiency,
                )
            )

        if losses:
            culture.resolve_grid_losses(year)
            web.demography.update(web, year, shock=True)
            culture.current_level = max((s.current_level for s in culture.sites), default=0)

    @staticmethod
    def _observe_power(web, event, year):
        for outage in event.lighting_sites.values():
            outage._observe(year, bool(web.current_outage_power(outage)))

    @staticmethod
    def _solar_level(culture, site, year, evidence):
        shop = site.industry
        if shop.pre_storm_level is None or site.farm_crew_unavailable(year):
            return
        if shop.power_consumed <= 0:
            cap = 7
        elif shop.computer_operations > 0 and shop.packets_sent > 0 and shop.packets_received > 0:
            cap = 9
        else:
            cap = 8
        shop.level = min(shop.pre_storm_industry_level, cap)
        culture.report(year, site, min(shop.pre_storm_level, cap), evidence)

    @staticmethod
    def _light_sites(world, event, year, *, recover_links=False):
        web = world.food_web
        light = max(
            0.0,
            min(
                1.0,
                world.sunlight_multiplier
                * world.disasters.transmission(year)
                * world.impacts.transmission(year),
            ),
        )
        powered = set()
        if event.links is not None:
            event.links.reset_shift(year)
        for site, outage in event.lighting_sites.items():
            if web.societies.at(site.slot) is not site or site.region != outage.region:
                continue
            if recover_links:
                site.industry.clear_recovery_readings()
                site.industry._message_shift_year = year
            if site.farm_crew_unavailable(year):
                site.industry.power_consumed = site.industry.power_generated = 0.0
                continue
            if web.demography.inhabitants(web, site) <= 0:
                if recover_links:
                    site.industry.power_consumed = site.industry.power_generated = 0.0
                continue
            site.industry.repair_grid(site, year)
            site.industry.supply_emergency_lighting(site, outage.power_before, light)
            if recover_links and site.industry.power_consumed > 0:
                powered.add(site)
        if recover_links:
            PlanetsDisasters._supply_and_operate_ports(
                web,
                event,
                powered,
                light,
                event.links,
                year,
                repair_grids=bool(world.disasters._solar_followups),
            )
            if world.disasters._solar_followups:
                for site in web.societies.settlements:
                    PlanetsDisasters._solar_level(
                        web.societies,
                        site,
                        year,
                        "Crews checked local electricity and exchanged messages where both terminals worked.",
                    )
                web.societies.current_level = max(
                    (s.current_level for s in web.societies.settlements), default=0
                )
        for storm in world.disasters._solar_followups:
            PlanetsDisasters._observe_power(web, storm, year)
        if event.links is not None:
            event.links.observe(web)

    @staticmethod
    def _supply_and_operate_ports(
        web, event, powered, light, monitor=None, year=0, *, repair_grids=False
    ):
        shops = [
            site
            for site in web.societies.settlements
            if site in powered and site.industry.regional_port is not None
        ]
        demand = dict.fromkeys(shops, 0.0)
        connected = []
        for a, b in event.district_pairs:
            if (
                web.societies.at(a.slot) is a
                and web.societies.at(b.slot) is b
                and a.region == event.lighting_sites[a].region
                and b.region == event.lighting_sites[b].region
            ):
                if a in demand and a.industry.population > 0:
                    demand[a] = 0.00020 * b.industry.population / a.industry.population
                if b in demand and b.industry.population > 0:
                    demand[b] = 0.00020 * a.industry.population / b.industry.population
                if (
                    a in demand
                    and b in demand
                    and min(a.industry.population, b.industry.population) > 0
                ):
                    connected.append((a, b))
        # Losses can move the last settlement into a vacancy. Process competing
        # requests in current settlement order, as in the native workshop shift.
        connected.sort(key=lambda pair: web.societies.index[pair[0].slot])
        # Production, freight and terminal service spend the same shift's pantry and crew.
        with ExitStack() as shifts:
            for site in shops:
                shifts.enter_context(site.industry._recovery_crew(site))
            funded = []
            with ExitStack() as reservations:
                for a, b in connected:
                    budget_a = a.industry._terminal_reservation(demand[a], light)
                    budget_b = b.industry._terminal_reservation(demand[b], light)
                    if budget_a is not None and budget_b is not None:
                        funded.extend((a, b))
                        reservations.enter_context(a.industry._reserve_terminal_shift(*budget_a))
                        reservations.enter_context(b.industry._reserve_terminal_shift(*budget_b))
                for site in shops:
                    site.industry.make_replacement_contacts(demand[site], light)
                # Recheck neighbors once after distant shipments may have restocked them.
                for distance in (1, 2, 1):
                    for buyer in shops:
                        needed = demand[buyer]
                        port = buyer.industry.regional_port
                        if _covers_order(port.contacts, needed):
                            continue
                        regions = web.neighbors[buyer.region]
                        if distance == 2:
                            regions = PlanetsDisasters._outer_contact_regions(web, buyer, demand)
                        for region in regions:
                            seller = web.societies.site_in_region(buyer, region)
                            if seller in demand and seller is not buyer:
                                received = seller.industry.ship_replacement_contacts(
                                    buyer.industry,
                                    demand[seller],
                                    2 * needed,
                                    distance=distance,
                                )
                                if monitor is not None and received > 0:
                                    monitor.delivery(buyer, seller.region, received, needed)
                                if _covers_order(port.contacts, 2 * needed):
                                    break
                for site in funded:
                    seek_remote_contacts(
                        web,
                        site,
                        demand[site],
                        year,
                        emergency=demand,
                        monitor=monitor,
                    )
            if monitor is not None:
                for site, needed in demand.items():
                    if needed > 0:
                        stock = site.industry.regional_port.contacts
                        monitor.coverage[site] = (
                            1.0 if _covers_order(stock, needed) else stock / needed
                        )
            for site, peer in connected:
                site.industry.exchange_recovery_packets(site, peer, light)
            if repair_grids:
                PlanetsDisasters._dispatch_grid_crews(web, event, demand, year)

    @staticmethod
    def _dispatch_grid_crews(web, event, demand, year):
        # Dispatch after local services. Power can restart on the next annual check.
        space = web.societies.spaceflight
        for site in web.societies.settlements:
            if (
                site.industry.grid_repair_work <= 0
                or site not in event.lighting_sites
                or event.lighting_sites[site].region != site.region
                or site.farm_crew_unavailable(year)
                or web.demography.inhabitants(web, site) <= 0
                or not space.has_service(site.civilization_id)
            ):
                continue
            for source, distance in orbital_sources(web, site, 1, require_power=False):
                if source in demand and source.industry.send_grid_crew(site.industry, distance):
                    space.record_use(year, "repair", source, site)
                    break

    @staticmethod
    def _outer_contact_regions(web, buyer, shops):
        adjacent = web.neighbors[buyer.region]
        outer = set()
        for region in adjacent:
            if web.societies.site_in_region(buyer, region) in shops:
                outer.update(web.neighbors[region])
        outer.difference_update(adjacent)
        outer.discard(buyer.region)
        return sorted(outer)

    def _end_service_recovery(self):
        episodes = self._solar_followups + self._other_recovery_reports
        if self._service_recovery is not None:
            episodes.append(self._service_recovery)
        for event in episodes:
            event.report.checking_service_recovery = False
            for outage in event.lighting_sites.values():
                outage._original_site = None
        self._solar_followups.clear()
        self._other_recovery_reports.clear()
        self._service_recovery = None
        self._next_service_year = MAX_AGE + 1

    def _review_service(self, world, year, grid_suspended=False):
        event = self._service_recovery
        if event is None or year != self._next_service_year:
            return False
        elapsed = year - self._service_epoch
        self._next_service_year = year + (1 if elapsed < 100 else elapsed)
        if grid_suspended:
            return False
        self._light_sites(world, event, year, recover_links=True)
        world._refresh_spaceflight(year)
        world._observe_digital_network(year)
        return True

    def advance(
        self,
        world: PlanetsEcology,
        through: int,
        *,
        production_year: int | None = None,
        workshop: bool = False,
    ) -> None:
        titles = world._conflicts.territory
        while (
            self.active
            or world._conflicts.active
            or self._service_recovery is not None
            or titles.next_review <= through
        ):
            year = titles.next_review
            if self._service_recovery is not None:
                year = min(year, self._next_service_year)
            if self.active:
                year = min(year, self.last_year + 1)
            elif world._conflicts.active:
                year = min(year, world._conflicts.last_year + 1)
            if year > through:
                break
            world.impacts.advance_winter(world, year)
            scheduled = year == self._next_service_year or any(
                e.report.kind == "nuclear_war" for e in self.active
            )
            world._maintain_networks(year - int(scheduled or year == production_year))
            if (
                (scheduled or year == production_year)
                and world.food_web is not None
                and world.food_web.societies is not None
            ):
                world.food_web.societies.spaceflight.age(year)
            if not self.active:
                if world.food_web is not None:
                    world.food_web.regrow_plants(world.habitat, year)
                world.livelihood.advance(world, year)
                if year != production_year and self._review_service(world, year):
                    world.livelihood.reset_projection(year)
                if world._conflicts.active:
                    if world._conflicts.step(world, year):
                        world.livelihood.reset_after_conflict(year)
                    world._record_biosphere(year)
                titles.review_titles(world, year)
                if year == production_year:
                    break
                continue
            self.last_year = year
            if world.food_web is not None:
                world.food_web.regrow_plants(world.habitat, year)
            world.livelihood.advance(world, year)
            drought_regions = set()
            for event in self.active:
                report = event.report
                remaining = event.remaining(year - 0.5)
                if report.kind == "megadrought":
                    drought_regions.update(event.footprint)
                    world.food_web.disturb_regions(
                        year, event.footprint, report.kind, remaining, clear_year=report.end_year
                    )
                if event.shade > 0:
                    deficit = event.shade * remaining
                    self.shade_years += deficit
                    _disturb_basal(world, deficit, False, year)
                    if world.food_web is not None:
                        world.food_web.disturb_by_impact(
                            year,
                            -1,
                            deficit,
                            False,
                            12 * deficit,
                            "volcanic haze"
                            if report.kind == "explosive_eruption"
                            else "wartime smoke",
                            clear_year=report.end_year,
                        )
            world.exchanges.deliver_ordered_food(world, year, production_year == year)
            world._dispatch_food_relief(year)
            web = world.food_web
            wartime = next((e for e in self.active if e.report.kind == "nuclear_war"), None)
            if wartime is not None:
                self._light_sites(world, self._service_recovery or wartime, year)
            if drought_regions:
                world.exchanges.plan_civil_water(world, year)
                world._water_requests.decide(world, year, drought_regions)
                world._water_disputes.decide(world, year, drought_regions)
                agreements = world._water_requests.agreements
                if agreements.active or world.exchanges.civil_water.foreign_links:
                    agreements.settle(world, year)
                scheduled = production_year == year or (
                    world._census_years and world._census_years[0] == year
                )
                world._assess_migration(year, None if scheduled else drought_regions)
                self._settlement_survival(world, year, drought_regions)
                if world._water_disputes.claims or world._water_requests.needs:
                    continuing = {
                        region
                        for event in self.active
                        if event.report.kind == "megadrought" and event.report.end_year > year
                        for region in event.footprint
                    }
                    world._water_disputes.report(world, year, continuing)
                    world._water_requests.finish_year(world, year, continuing)
            if year != production_year:
                self._review_service(world, year, grid_suspended=wartime is not None)
            world.livelihood.reset(year, assess_reserves=bool(drought_regions))
            if world._conflicts.step(world, year):
                world.livelihood.reset_after_conflict(year)
            if drought_regions:
                world._conflicts.discover(world, year, drought_regions)
            titles.review_titles(world, year)
            if any(e.report.kind in ("solar_storm", "nuclear_war") for e in self.active):
                watched = self._observed_episode()
                if watched is not None and watched.links is not None and watched.links.year != year:
                    watched.links.reset_shift(year)
                    watched.links.observe(web)
            self._record_climate(world, year)
            world._record_biosphere(year)
            for event in list(self.active):
                for site, outage in event.lighting_sites.items():
                    outage._observe(
                        year,
                        web.societies.at(site.slot) is site
                        and site.region == outage.region
                        and site.industry.power_consumed > 0,
                    )
                if year == event.report.end_year:
                    self._finish(world, event, year)
                    self.active.remove(event)
            if year == production_year:
                break
        if production_year is not None:
            self._end_service_recovery()
        world.impacts.advance_winter(world, through)
        world._maintain_networks(through - int(production_year is not None or workshop))
        if world.food_web is not None:
            world.food_web.regrow_plants(world.habitat, through)
        world.livelihood.advance(world, through)

    def _finish(self, world, event, year):
        report = event.report
        report.measure(world, year, "at_end")
        report.completed = True
        if report.kind == "nuclear_war" and event.lighting_sites:
            if self._service_recovery is None:
                self._service_recovery = event
            elif self._service_recovery is not event:
                self._other_recovery_reports.append(event)
            report.checking_service_recovery = True
            self._service_epoch = year
            self._next_service_year = year + 1

    def _record_climate(self, world, year, released=0.0):
        log = world._climate_log
        previous = log.samples[-1]
        warming = world.habitat.last_player_volcanic_warming if released > 0 else 0.0
        if previous.year == year:
            released += previous.volcanic_release_ppm
            warming += previous.volcanic_warming_k
        sample = log._sample(world, year)
        sample = replace(
            sample,
            volcanic_release_ppm=released,
            volcanic_warming_k=warming,
            mean_temperature_k=sample.mean_temperature_k
            - self.cooling(year)
            - world.impacts.cooling(year),
        )
        if log.samples and log.samples[-1].year == year:
            log.samples[-1] = sample
        else:
            log.samples.append(sample)
