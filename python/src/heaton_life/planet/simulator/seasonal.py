"""Reproduction and travel during a recurring local food season."""

import math

from .foraging import PlanetsLearnedForaging


class PlanetsSeasonalFront:
    def __init__(self, n):
        self.offered = 0.0
        self.eaten = 0.0
        self.expired = 0.0
        self.pending = 0.0
        self.still_in_season = 0.0
        self.travel_cost = 0.0
        self.gains_over_home = 0.0
        self.provisioned_young = 0.0
        self.food_supported_classes = 0
        self.visits = 0
        self.shared_routes = 0
        self.after_other_species = 0
        self.after_other_group = 0
        self.available = [[0.0] * n, [0.0] * n]
        self.next = [[0.0] * n, [0.0] * n]
        self.taken_by = [0] * n
        self.taken_group = [None] * n

    def open(self):
        self.expired += self.still_in_season
        self.still_in_season = self.pending
        self.pending = 0
        old = self.available
        self.available = self.next
        self.next = old
        for a in self.next:
            a[:] = [0] * len(a)
        self.taken_by[:] = [0] * len(self.taken_by)
        self.taken_group[:] = [None] * len(self.taken_group)

    def supply(self, food_type, i, stock):
        if stock <= 0:
            return
        self.next[food_type][i] += stock
        self.offered += stock
        self.pending += stock


class SeasonalRules:
    def initialize_legacy_seasonal_observations(self):
        if self.societies is None:
            return
        for settlement in self.societies.settlements:
            settlement.last_paid_front = settlement.seasonal_route = -1
            settlement.seasonal_demonstration = -1

    def flower_or_spawn(self, plant, region, growth, water_or_moisture, population):
        if (
            (self.societies is None or len(self.societies.settlements) == 0) or growth <= 0
        ) or water_or_moisture <= 0:
            return
        if self.seasonal_front is None:
            self.seasonal_front = PlanetsSeasonalFront(self.region_count)
        fronts = self.seasonal_front
        burst = min(
            0.25 * growth * water_or_moisture,
            max(0, population.stock[region] - self.viable_stock),
        )
        if not plant and self.crevices is not None:
            burst = min(
                burst,
                max(0, population.stock[region] - self.crevices[region].sheltered),
            )
        if burst <= 0:
            return
        population.stock[region] -= burst
        population.local_growth[region] = max(0, population.local_growth[region] - burst)
        if not plant:
            self.grazer_surplus[region] = max(0, self.grazer_surplus[region] - burst)
            if self.shore is not None:
                self.shore.grazer_surplus[region] = max(
                    0, self.shore.grazer_surplus[region] - burst
                )
        else:
            if self.diversity is not None:
                self.diversity.plant_production[region] = max(
                    0, self.diversity.plant_production[region] - burst
                )
        patch = region
        if not plant:
            # Gather mobile spawning animals where the shallow nutrient return
            # meets a productive slope. Migrants travel at most one grid edge.
            best = self.algal_rate[region]
            for j in self.neighbors[region]:
                if self.depth_at(j) > 0 and self.algal_rate[j] > best:
                    best = self.algal_rate[j]
                    patch = j
        fronts.supply(0 if plant else 1, patch, burst)

    def follow_season(
        self,
        site,
        stock,
        upkeep,
        ordinary_gain,
        manipulation,
        learning,
        plant_diet,
        mobility,
    ):
        f = self.seasonal_front
        if (f is None or site.trained_helpers <= 0) or stock <= 0:
            return 0
        home = site.region

        def visitor_can_eat(t):
            return (
                self.depth_at(t) > 0 or (plant_diet > 0 and self.shore_prey(t)[0] > 0)
                if self.depth_at(home) > 0
                else self.depth_at(t) <= 0 or self.depth_at(t) <= self.shelf_depth_km
            )

        def valuable(t):
            return plant_diet * f.available[0][t] + (1 - plant_diet) * f.available[1][t]

        def crew_catch(food, effort):
            return (
                effort * food / (food + effort + 2 * self.founder_stock)
                if food > 0 and effort > 0
                else 0
            )

        home_food = valuable(home)
        destination = home
        best = home_food
        # A returning party can teach the next generation which connected site
        # had a productive gathering. Scouting uncovers only a mobility-limited
        # share of the signs at an unfamiliar destination.
        for j in self.neighbors[home]:
            if not visitor_can_eat(j):
                continue
            signal = valuable(j) * (1 if j == site.seasonal_route else mobility / (mobility + 0.07))
            if signal > best:
                best = signal
                destination = j
        if best <= 0:
            site.seasonal_pupils = 0
            return 0
        people = min(0.12 * stock, site.trained_helpers)
        effort = people * manipulation
        travel = 0 if destination == home else 0.007 * people / max(0.03, math.sqrt(mobility))
        novice = self.grazing_yield * crew_catch(home_food, effort)
        replacement = max(0, ordinary_gain + upkeep) * people / stock
        food = valuable(destination)
        ripe = crew_catch(food, effort)
        if self.grazing_yield * ripe <= travel + replacement:
            site.seasonal_pupils = 0
            return 0
        f.available[0][destination] -= ripe * plant_diet * f.available[0][destination] / food
        f.available[1][destination] -= ripe * (1 - plant_diet) * f.available[1][destination] / food
        if f.taken_by[destination] != 0 and f.taken_by[destination] != site.species_id:
            f.after_other_species += 1
        if f.taken_group[destination] is not None and f.taken_group[destination] != site.group:
            f.after_other_group += 1
        f.taken_by[destination] = site.species_id
        f.taken_group[destination] = site.group
        f.eaten += ripe
        f.still_in_season -= ripe
        f.travel_cost += travel
        returned = self.grazing_yield * ripe - travel - replacement
        advantage = max(0, self.grazing_yield * ripe - travel - max(novice, replacement))
        if destination != home:
            f.visits += 1
            f.gains_over_home += advantage
            hosts = self.societies.site_in_region(site, destination)
            witnessed = site.last_paid_front
            if (
                (
                    ((hosts is not None and witnessed >= 0) and witnessed != destination)
                    and hosts.seasonal_route != witnessed
                )
                and site.seasonal_demonstration == self.year - 1000000
            ) and witnessed in self.neighbors[destination]:
                # The visitor personally brought food back from this site. The
                # receiving camp can reach it along one of its own edges.
                hosts.seasonal_route = witnessed
                f.shared_routes += 1
        tuition = 0.06 + 0.016 / learning
        if (
            (
                (
                    site.seasonal_demonstration == self.year - 1000000
                    and site.last_paid_front == destination
                )
                and advantage >= site.seasonal_pupils * tuition
            )
            and site.seasonal_pupils > 0
        ) and destination != home:
            if site.learned_foraging is None:
                site.learned_foraging = PlanetsLearnedForaging()
            site.learned_foraging.graduate_field_class(self.year, stock, site.seasonal_pupils)
            f.food_supported_classes += 1
        site.seasonal_pupils = (
            0 if destination == home else min(0.12 * people, min(advantage, returned) / tuition)
        )
        provision = site.seasonal_pupils * tuition
        f.provisioned_young += provision
        site.seasonal_demonstration = self.year
        site.seasonal_route = site.last_paid_front = destination
        return returned - provision
