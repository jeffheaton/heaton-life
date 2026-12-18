"""Regional Planets ecology and its observers."""

from __future__ import annotations

import math

from .foraging import PlanetsLearnedForaging


class LandCommunityRules:
    @staticmethod
    def invention_readiness(animal):
        # The learner must copy four actions before demonstrating the technique alone.
        reach = math.sqrt(animal.body_size / (animal.body_size + 0.5))
        step = animal.learning * min(1, animal.sequence_capacity / 4) * reach
        return step * step * step * step

    def bank_prey(self, i):
        prey, donor = self.shore_prey(i)
        if donor < 0:
            return 0, donor
        return min(prey, max(0, self.grazers.stock[donor] - self.founder_stock)), donor

    def take_bank_prey(self, donor, caught):
        if caught <= 0:
            return
        self.debit_hunter_prey(donor, caught)
        shore = self.shore
        shore.grazer_surplus[donor] = max(0, shore.grazer_surplus[donor] - caught)

    def repeat_land_trial(self, site, animal, plants, ration):
        i = site.region
        available = max(0, plants.stock[i] - self.founder_stock) if plants.established[i] else 0
        prey, donor = self.bank_prey(i)
        effort = 0.065 * site.stock
        food = animal.plant_diet * available + (1 - animal.plant_diet) * prey
        success = site.mineral_access * animal.manipulation * food / (food + 4 * self.founder_stock)
        gathered = min(0.12 * available, effort * success * animal.plant_diet)
        caught = min(0.12 * prey, effort * success * (1 - animal.plant_diet))
        net = self.grazing_yield * (gathered + caught) - 0.035 * effort
        if net <= 0:
            return
        plants.stock[i] -= gathered
        plants.local_growth[i] = max(0, plants.local_growth[i] - gathered)
        self.take_bank_prey(donor, caught)
        self.teach_tool(site, ration, animal.learning, effort, gathered + caught, net)

    def team_harvest(
        self, site, stock, experienced, material, plant_share, edible_plant, edible_prey, gain=0.0
    ):
        # One participant holds open a sheltered patch while the other takes the newly
        # accessible food. Harvest is limited by available partners, food and the ground.
        team = min(0.19 * stock, 2 * experienced)
        team_plants = min(
            0.15 * edible_plant,
            team * material * plant_share * edible_plant / (edible_plant + 5 * self.founder_stock),
        )
        team_prey = min(
            0.15 * edible_prey,
            team
            * material
            * (1 - plant_share)
            * edible_prey
            / (edible_prey + 5 * self.founder_stock),
        )
        edible_plant -= team_plants
        edible_prey -= team_prey
        site.cooperative_catch = team_plants + team_prey
        site.cooperative_cost = 0.035 * team
        net_team = self.grazing_yield * site.cooperative_catch - site.cooperative_cost
        gain += net_team
        if net_team > 0 and site.successful_teams < 2:
            site.successful_teams += 1
        organized = site.successful_teams >= 2 and experienced >= 0.002 * stock
        if organized and net_team > 0:
            site.local_level = 2
        # Which local resource is worth managing follows from *this* haul and this animal's
        # diet. Planted stands and live grazer pens both need labor and real local production.
        if site.nursery <= self.viable_stock:
            site.managed_crop = plant_share * team_plants >= (1 - plant_share) * team_prey
        stocking = (
            min(
                0.34 * (team_plants if site.managed_crop else team_prey),
                max(0, 3 * stock - site.nursery),
            )
            if organized
            else 0
        )
        site.broodstock_added = stocking
        gain -= self.grazing_yield * stocking
        site.nursery += stocking
        return organized, gain, edible_plant, edible_prey, team_plants

    def feed_land_settlement(
        self, animal, region, stock, wild_gain, habitat, edible_plant, edible_prey
    ):
        culture = self.societies
        if ((culture is None or habitat <= 0) or stock <= 0) or not animal.population.established[
            region
        ]:
            return (wild_gain, edible_plant, edible_prey)
        slot = animal.culture_slot * self.region_count + region
        site = culture.at(slot)
        upkeep = stock * animal.upkeep
        relief = self.stone_trial.relief[region]
        mineral = relief / (0.25 + relief)
        plant_share = animal.plant_diet
        skill = animal.manipulation
        useful_food = plant_share * edible_plant + (1 - plant_share) * edible_prey
        material = mineral * skill
        # Experimentation requires a fed local worker, a manipulable stone, and accessible
        # tough food. An unsuccessful experiment still consumes the worker's effort.
        can_work = (useful_food > self.viable_stock and material > 0) and wild_gain + upkeep > 0
        works = can_work and (
            (site.working_tool_uses if site is not None else None) is not None
            and (site.working_tool_uses if site is not None else None) > 0
            or culture.tries_tool(
                self.history_seed,
                min(0.35, 0.06 * animal.learning * material * stock / self.founder_stock)
                * self.invention_readiness(animal),
            )
        )
        effort = 0.065 * stock if works else 0
        success = material * useful_food / (useful_food + 4 * self.founder_stock) if works else 0
        tool_plants = min(0.12 * edible_plant, effort * success * plant_share)
        tool_prey = min(0.12 * edible_prey, effort * success * (1 - plant_share))
        edible_plant -= tool_plants
        edible_prey -= tool_prey
        tool_food = tool_prey + tool_plants
        gain = wild_gain + self.grazing_yield * tool_food - 0.035 * effort
        paid = self.grazing_yield * tool_food > 0.035 * effort
        if site is None:
            if not paid:
                return (gain, edible_plant, edible_prey)
            site = culture.add(slot, region, animal.species_id, animal.group)
        site.stock = stock
        site.mineral_access = mineral
        sun = (
            self.initial_flux * (1 + self.brightening * (self.year // 1000000)) * self.light[region]
        )
        site.energy_access = min(1, sun * self.exposed[self.region_band[region]])
        site.tool_effort = effort
        site.tool_harvest = tool_food
        if paid and site.working_tool_uses < 2:
            site.working_tool_uses += 1
        site.repeat_tool_due = paid and site.working_tool_uses == 1 and site.nursery <= 0
        if site.working_tool_uses < 2:
            self.idle_tool_site(site)
            return (gain, edible_plant, edible_prey)
        if self.first_tool_use_year < 0:
            self.first_tool_use_year = self.year
            self.first_tool_use_region = region
            self.first_tool_use_species_id = animal.species_id
        # Assess the previous harvest before adding seed from this meal.
        wild = self.shore.plants.population.established[region]
        standing_farm = (
            self.can_cultivate_seed(site)
            if site.managed_crop
            else (
                site.local_level >= 3
                and site.productive_harvests >= 2
                and site.nursery > self.viable_stock
                and relief > 0
                and site.energy_access > 0
                and wild
            )
        )
        site.local_level = 1 if paid else 0
        team_recently_worked = (
            site.cooperative_catch * self.grazing_yield > site.cooperative_cost
            or site.managed_harvest > 0
        )
        experienced = min(0.23 * stock, 0.91 * site.trained_helpers)
        # Handling practice or a working team provides actual demonstrators. New workers
        # can coordinate on the next meal only; charging apprentices takes available food.
        teachers = (effort * animal.learning if paid else 0) + (
            experienced if team_recently_worked else 0
        )
        site.apprentices = min(teachers, max(0, 0.23 * stock - experienced))
        site.teaching_effort = 0.04 * site.apprentices
        site.trained_helpers = experienced + site.apprentices
        gain -= site.teaching_effort
        if experienced < 0.002 * stock and site.apprentices == 0:
            site.successful_teams = 0
        organized, gain, edible_plant, edible_prey, team_plants = self.team_harvest(
            site, stock, experienced, material, plant_share, edible_plant, edible_prey, gain
        )
        site.farm_feed = site.managed_harvest = site.field_tending = 0
        if organized and site.nursery > 0:
            if standing_farm:
                cultivated, gathered = self.nursery_inputs(
                    site,
                    site.energy_access,
                    self.diversity.moisture[region],
                    edible_plant if wild else 0,
                    self.shore.field_budget[region],
                    stock * (animal.upkeep + animal.added_development_cost),
                )
                self.shore.field_budget[region] -= cultivated
                site.farm_feed = cultivated + gathered
                edible_plant -= gathered
            elif site.managed_crop:
                # Starter plots still need a share of actual wild plant growth.
                unclaimed_growth = max(
                    0,
                    self.diversity.plant_production[region] - tool_plants - team_plants,
                )
                local_growth = min(edible_plant, unclaimed_growth)
                site.farm_feed = min(0.25 * local_growth, site.nursery * 0.8 * habitat)
                edible_plant -= site.farm_feed
            else:
                site.farm_feed = min(
                    0.15 * edible_plant,
                    0.74 * site.nursery * edible_plant / (edible_plant + 4 * self.founder_stock),
                )
                edible_plant -= site.farm_feed
            growth_input = (
                site.farm_feed if site.managed_crop else self.grazing_yield * site.farm_feed
            )
            growth = (
                growth_input
                - (self.algal_upkeep if site.managed_crop else self.grazer_upkeep) * site.nursery
            )
            site.nursery = max(0, site.nursery + growth)
            site.managed_harvest = min(
                site.nursery,
                max(0.48 * max(0, growth), site.nursery - (stock if standing_farm else 5 * stock)),
            )
            site.nursery -= site.managed_harvest
            site.field_tending = 0.007 * min(site.nursery, stock)
            gain += self.grazing_yield * site.managed_harvest - site.field_tending
            if (
                site.farm_feed > 0
                and self.grazing_yield * site.managed_harvest > site.field_tending
            ):
                site.local_level = 2
        else:
            site.nursery *= 1 - (self.algal_upkeep if site.managed_crop else self.grazer_upkeep)
        if site.trained_helpers > 0:
            if site.learned_foraging is None:
                site.learned_foraging = PlanetsLearnedForaging()
            (extra_plants, extra_prey, tuition) = site.learned_foraging.forage(
                site,
                self.year,
                stock,
                upkeep,
                wild_gain,
                habitat,
                animal.learning,
                animal.manipulation,
                plant_share * edible_plant,
                (1 - plant_share) * edible_prey,
                self.grazing_yield,
            )
            edible_plant -= extra_plants
            edible_prey -= extra_prey
            gain += self.grazing_yield * (extra_plants + extra_prey) - tuition
        if site.food_press is not None:
            (ground_plants, shelled) = site.food_press.harvest(
                self.year,
                upkeep,
                gain,
                site.reserve,
                plant_share,
                edible_plant,
                edible_prey,
                self.grazing_yield,
            )
            edible_plant -= ground_plants
            edible_prey -= shelled
            gain += self.grazing_yield * (ground_plants + shelled)
        gain += self.follow_season(
            site,
            stock,
            upkeep,
            wild_gain,
            animal.manipulation,
            animal.learning,
            plant_share,
            animal.movement_rate,
        )
        remaining = self.provision_settlement(site, upkeep, gain)
        if standing_farm:
            # Extra field rations support residents and work, as on the workshop clock.
            remaining = min(remaining, max(0, gain - self.grazing_yield * site.managed_harvest))
        return remaining, edible_plant, edible_prey
