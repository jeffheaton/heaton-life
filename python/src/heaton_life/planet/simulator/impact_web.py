"""Immediate and winter effects of asteroid impacts on the regional food web."""

import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from heaton_life.core import detmath

from .habitat import clamp

if TYPE_CHECKING:
    from .societies import PlanetsSettlement, PlanetsSocieties


@dataclass
class ImpactPopulation:
    population: object
    group: str
    size: float
    plant_diet: float
    upkeep: float
    producer: bool
    aquatic: bool
    hunter: object = None
    animal: object = None


@dataclass(slots=True)
class _RecoveringPlants:
    ceiling: float
    stock: float
    start: int
    observed: int
    last_stock: float
    rate: float | None = None


class ImpactRules:
    societies: "PlanetsSocieties | None"

    def _remember_plant_loss(self, region, before, after, clear_year):
        if after >= before:
            return
        if after < self.viable_stock:
            self.plant_recovery.pop(region, None)
            return
        self.has_plant_recovery_history = True
        earlier = self.plant_recovery.get(region)
        ceiling = max(before, earlier.ceiling) if earlier else before
        start = max(clear_year, earlier.start) if earlier else clear_year
        self.plant_recovery[region] = _RecoveringPlants(ceiling, after, start, start, after)

    def hold_plant_recovery(self, until, footprint=None):
        for region, patch in self.plant_recovery.items():
            if footprint is None or footprint.get(region, 0) > 0:
                patch.start = patch.observed = max(patch.start, until)
                patch.stock = patch.last_stock = float(self.shore.plants.population.stock[region])
                patch.rate = None

    def local_plant_recovery_rate(self, region, climate):
        if self.depth_at(region) > 0:
            return 0.0
        flux = self.initial_flux * (1 + self.brightening * climate.sampled_tick)
        water = clamp(climate.surface_water_inventory / 0.15)
        light = clamp(self.light[region] * flux)
        temperature = climate.local_temperature(self.region_band[region], region)
        warmth = (
            clamp((temperature - 271) / 13)
            * clamp((360 - temperature) / 35)
            * clamp((climate.sample_boiling_point - temperature) / 5)
        )
        return 0.30 * light * water * warmth

    def regrow_plants(self, climate, year):
        if not self.plant_recovery:
            return
        plants = self.shore.plants.population
        stock = plants.stock
        finished = []
        for region, patch in self.plant_recovery.items():
            if not plants.present[region] or not 0 < stock[region] < patch.ceiling:
                finished.append(region)
                continue
            if year <= patch.start:
                continue
            rate = self.local_plant_recovery_rate(region, climate)
            if (patch.rate is not None and patch.rate != rate) or stock[region] != patch.last_stock:
                patch.start = patch.observed
                patch.stock = float(stock[region])
            patch.observed, patch.rate = year, rate
            if rate <= 0:
                continue
            # Integrate survivor growth from its last injury or habitat change. Reading an
            # intermediate date cannot compound the result or shift the eventual recovery year.
            elapsed = year - patch.start
            quarter = patch.ceiling / 4
            if patch.stock < quarter:
                transition = detmath.log(quarter / patch.stock) / rate
                if elapsed < transition:
                    grown = patch.stock * detmath.exp(rate * elapsed)
                else:
                    grown = quarter * (1 + rate * (elapsed - transition))
            else:
                grown = patch.stock + quarter * rate * elapsed
            patch.last_stock = stock[region] = min(patch.ceiling, grown)
            if stock[region] >= patch.ceiling:
                finished.append(region)
        for region in finished:
            del self.plant_recovery[region]

    def impact_populations(self):
        yield ImpactPopulation(self.algae, "Algae", 0, 0, self.algal_upkeep, True, True)
        yield ImpactPopulation(
            self.grazers, "Invertebrates", 0.12, 1, self.grazer_upkeep, False, True
        )
        for h in self.hunters:
            yield ImpactPopulation(h.population, h.group, h.body_size, 0, h.upkeep, False, True, h)
        if self.shore is not None:
            yield ImpactPopulation(
                self.shore.plants.population,
                "Plants",
                0,
                0,
                self.algal_upkeep,
                True,
                False,
            )
            yield ImpactPopulation(
                self.shore.grazers.population,
                "Invertebrates",
                0.12,
                1,
                self.grazer_upkeep,
                False,
                False,
            )
        if self.diversity is not None:
            for a in self.diversity.animals:
                yield ImpactPopulation(
                    a.population,
                    a.group,
                    a.body_size,
                    a.plant_diet,
                    a.upkeep,
                    False,
                    False,
                    animal=a,
                )
        if self.inheritance is not None:
            for a in self.inheritance.animals:
                yield ImpactPopulation(
                    a.population,
                    a.group,
                    a.body_size,
                    a.plant_diet,
                    a.upkeep,
                    False,
                    a.parent_slot < 0,
                    animal=a,
                )

    def impact_footprint(self, region, anchor):
        if region == anchor:
            return 1
        bands = self.region_count // self.sectors
        y = (2.0 * (region // self.sectors) + 1) / bands - 1
        other = (2.0 * (anchor // self.sectors) + 1) / bands - 1
        angle = 2 * math.pi * (region % self.sectors - anchor % self.sectors) / self.sectors
        dot = y * other + math.sqrt((1 - y * y) * (1 - other * other)) * detmath.cos(angle)
        # A localized physical shock, with a small distal heat/ejecta contribution.
        return 0.015 + 0.985 * detmath.exp(-max(0, 1 - dot) / 0.009)

    def census_populations(self, receipt, after):
        for body in self.impact_populations():
            # Preserve the census's region-by-region addition order in native array code.
            stock = body.population.stock.cumsum()[-1]
            receipt.observe(body.group, stock, after)

    def _is_working_digital_link(self, site: "PlanetsSettlement") -> bool:
        port = site.industry
        if (
            self.societies is None
            or port.packets_sent == 0
            or port.packets_received == 0
            or port.last_packet_peer <= site.region
        ):
            return False
        peer = self.societies.site_in_region(site, port.last_packet_peer)
        return (
            peer is not None
            and peer.industry.packets_received > 0
            and peer.industry.last_packet_peer == site.region
        )

    def working_digital_pairs(self) -> Iterator[tuple[int, int]]:
        """Yield each live two-way connection once in settlement order, lower region first."""
        if self.societies is None:
            return
        for site in self.societies.settlements:
            if self._is_working_digital_link(site):
                yield site.region, site.industry.last_packet_peer

    def first_working_digital_site(self) -> "PlanetsSettlement | None":
        """One endpoint of an operating link, using the same reciprocal exchanges as the world census."""
        if self.societies is not None:
            for site in self.societies.settlements:
                if self._is_working_digital_link(site):
                    return site
        return None

    def census_impact(self, receipt, after):
        self.census_populations(receipt, after)
        if self.societies is None:
            return
        sites = len(self.societies.settlements)
        links = 0
        managed = 0
        for site in self.societies.settlements:
            managed += site.reserve + site.nursery
            if self._is_working_digital_link(site):
                links += 1
        if after:
            receipt.settlements_after = sites
            receipt.working_links_after = links
            receipt.managed_food_after = managed
        else:
            receipt.settlements_before = sites
            receipt.working_links_before = links
            receipt.managed_food_before = managed

    def disturb_by_impact(
        self, when, anchor, exposure, blast, cooling_kelvin=0, event_name="", *, clear_year=None
    ):
        self.year = when
        local_shock = [0.0] * self.region_count if blast else []
        if blast:
            for i in range(self.region_count):
                local_shock[i] = self.impact_footprint(i, anchor)
        paid = {}
        interrupted = set()
        if self.societies is not None:
            for site in self.societies.settlements:
                i = site.region
                pop = self.settlement_population(site)
                if blast:
                    site.household_food *= 1 - 0.82 * local_shock[i]
                    site.reserve *= 1 - 0.82 * local_shock[i]
                    site.nursery *= 1 - local_shock[i] * (1 if site.managed_crop else 0.85)
                    site.reduce_managed_harvest(1 - local_shock[i])
                    if local_shock[i] > 0.5:
                        interrupted.add(site)
                else:
                    loss = 1 - detmath.exp(-exposure * (0.68 if site.managed_crop else 0.34))
                    site.nursery *= 1 - loss
                    site.reduce_managed_harvest(1 - loss)
                    need = pop.stock[i] * 0.08 * exposure
                    pantry = site.household_food
                    meal = min(site.reserve, need)
                    site.reserve -= meal
                    # In a shortage, standing crops or breeding stock can be eaten once.
                    # Liquidating the nursery to cover today's rations reduces next year's harvest.
                    harvested = min(site.nursery, max(0, need - meal) / self.grazing_yield)
                    site.nursery -= harvested
                    meal += self.grazing_yield * harvested
                    if site.stock > 0:
                        extra = min(max(0, need - meal), pantry * site.stock)
                        site.household_food = pantry - extra / site.stock
                        meal += extra
                    if need > 0:
                        paid[pop, i] = min(1, meal / need)
                    if meal < need * (1 - 1e-12):
                        interrupted.add(site)
            # Either endpoint losing its paid crew interrupts the same physical link.
            for site in self.societies.settlements:
                if site.industry.packets_received > 0:
                    peer = self.societies.site_in_region(site, site.industry.last_packet_peer)
                    if peer is not None and peer in interrupted:
                        interrupted.add(site)
        causes = [
            "The impact destroyed this population's local habitat."
            if blast
            else "During the impact winter local food and reserves failed to sustain this population."
        ] * self.region_count
        if event_name:
            causes = [
                f"During {event_name} local food and reserves failed to sustain this population."
            ] * self.region_count
        for body in self.impact_populations():
            pop = body.population
            if pop.raw_occupied == 0:
                continue
            for i in range(self.region_count):
                stock = pop.stock[i]
                if stock <= 0:
                    continue
                refuge = 0.35 * (1 - detmath.exp(-self.depth_at(i) / 0.2)) if body.aquatic else 0
                # Only grazers already occupying a crevice receive the extra shelter.
                protected_mass = (
                    min(stock, self.crevices[i].sheltered)
                    if pop == self.grazers and self.crevices is not None
                    else 0
                )
                if blast:
                    survival = 1 - local_shock[i] * (1 - refuge)
                    sheltered = 1 - local_shock[i] * (1 - refuge) * 0.35
                else:
                    fed = paid.get((pop, i), 0)
                    metabolism = (
                        (0.72 if body.aquatic else 0.53)
                        if body.producer
                        else 0.22
                        + 0.3 * (1 - body.plant_diet)
                        + 0.32 * body.size / (1 + body.size)
                        + 2 * body.upkeep
                    )
                    # Mixed diets can switch between the remaining food sources.
                    breadth = 2 * min(body.plant_diet, 1 - body.plant_diet)
                    dose = exposure * metabolism * (1 - 0.3 * breadth) * (1 - refuge) * (1 - fed)
                    # Water buffers the short cold pulse. On land the existing cold
                    # tolerance of the body plan matters during each cold year.
                    cold_exposure = (
                        0.12
                        if body.aquatic
                        else 1 - (body.animal.cold_tolerance if body.animal is not None else 0.4)
                    )
                    dose += 0.07 * cooling_kelvin / 15 * cold_exposure
                    survival = detmath.exp(-dose)
                    sheltered = detmath.exp(-0.65 * dose)
                pop.stock[i] = (stock - protected_mass) * survival + protected_mass * sheltered
                if body.group == "Plants":
                    self._remember_plant_loss(
                        i, stock, pop.stock[i], when if clear_year is None else clear_year
                    )
                pop.local_growth[i] = 0
                if pop == self.grazers and self.crevices is not None:
                    surviving = protected_mass * sheltered
                    reserve = self.crevices[i]
                    reserve.new_sheltered = min(reserve.new_sheltered, surviving)
                    reserve.mature_sheltered = surviving - reserve.new_sheltered
            self.commit(pop, causes, body.hunter is not None, body.animal)
        self.demography.update(self, when, shock=True)
        if self.societies is None:
            return
        self.societies.current_level = 0
        for k in range(len(self.societies.settlements) - 1, 0 - 1, -1):
            site = self.societies.settlements[k]
            pop = self.settlement_population(site)
            surviving = pop.stock[site.region]
            share = min(1, surviving / site.stock) if site.stock > 0 else 0
            site.stock = surviving
            site.trained_helpers *= share
            site.apprentices *= share
            if not pop.is_established(site.region):
                self.societies.report(
                    when,
                    site,
                    0,
                    f"Food shortages during {event_name} left no established residents at this settlement."
                    if event_name
                    else "The impact left no established residents at this settlement.",
                )
                self.societies.remove(k)
                continue
            if site in interrupted:
                site.industry.interrupt_for_impact()
                site.local_level = min(2, site.local_level)
                self.societies.report(
                    when,
                    site,
                    min(site.current_level, site.local_level),
                    f"The settlement or its trading partner could no longer feed its working crew during {event_name}."
                    if event_name
                    else "Impact damage interrupted work at this settlement or its trading partner."
                    if blast
                    else "The settlement or its trading partner could no longer feed its working crew during the impact winter.",
                )
            self.societies.current_level = max(self.societies.current_level, site.current_level)

        self.societies.resolve_grid_losses(when)

    def occupied_drought_sites(self, footprint):
        if self.societies is None:
            return []
        return [
            site
            for site in self.societies.settlements
            if site.region in footprint and self.demography.inhabitants(self, site) > 0
        ]

    def disturb_regions(self, when, footprint, kind, strength=1.0, *, clear_year=None):
        """Apply a local disturbance to regional residents and their food stores."""
        self.year = when
        drought, wave = kind == "megadrought", kind == "tsunami"
        cause = (
            "Water shortages reduced food on land."
            if drought
            else "Coastal flooding swept away local habitat and food."
            if wave
            else "Volcanic deposits covered local habitat."
        )
        refuges = {}
        for site in self.occupied_drought_sites(footprint) if drought else ():
            regions = refuges.setdefault(self.settlement_population(site), {})
            regions.setdefault(site.region, set()).add(site.species_id)
        causes = [cause] * self.region_count
        for body in self.impact_populations():
            pop = body.population
            if pop.raw_occupied == 0:
                continue
            affected = False
            for region, weight in footprint.items():
                if pop.stock[region] <= 0:
                    continue
                affected = True
                retained = (
                    detmath.exp(-(0.12 if body.producer else 0.035) * weight * strength)
                    if drought
                    else 1 - (0.55 if wave else 0.4) * weight
                )
                before = pop.stock[region]
                if region in refuges.get(pop, {}):
                    self.demography.drought_exposure(pop, region, refuges[pop][region], retained)
                else:
                    pop.stock[region] *= retained
                if body.group == "Plants":
                    self._remember_plant_loss(
                        region,
                        before,
                        pop.stock[region],
                        when if clear_year is None else clear_year,
                    )
                pop.local_growth[region] = 0
                if pop == self.grazers and self.crevices is not None:
                    self.crevices[region].mature_sheltered *= retained
                    self.crevices[region].new_sheltered *= retained
            if affected:
                self.commit(pop, causes, body.hunter is not None, body.animal, refuges.get(pop, ()))
        self.demography.update(self, when, shock=True)
        if self.societies is None:
            return
        culture = self.societies
        for k in reversed(range(len(culture.settlements))):
            site = culture.settlements[k]
            if site.region not in footprint:
                continue
            weight = footprint[site.region]
            keep = (
                detmath.exp(-0.12 * weight * strength)
                if drought
                else 1 - (0.7 if wave else 0.4) * weight
            )
            site.household_food *= keep
            site.reserve *= keep
            site.nursery *= keep
            site.reduce_managed_harvest(keep)
            pop = self.settlement_population(site)
            if site.species_id in refuges.get(pop, {}).get(site.region, ()):
                continue
            surviving = pop.stock[site.region]
            share = min(1, surviving / site.stock) if site.stock > 0 else 0
            site.stock = surviving
            site.trained_helpers *= share
            site.apprentices *= share
            if not pop.is_established(site.region):
                culture.report(when, site, 0, cause)
                culture.remove(k)
        culture.resolve_grid_losses(when)
        culture.current_level = max((s.current_level for s in culture.settlements), default=0)
