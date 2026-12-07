"""Regional Planets ecology and its observers."""

from __future__ import annotations

from .food_types import notify
from .tool_types import HunterForagingStep


class AquaticRules:
    def advance_hunters(self):
        variants_first = self.year // 1000000 % 2 == 0
        if self.inheritance is not None:
            self.inheritance.shelf_brood[:] = [0] * len(self.inheritance.shelf_brood)
            self.inheritance.stones_shaped[:] = [0] * len(self.inheritance.stones_shaped)
            if variants_first:
                self.feed_inherited_swimmers(False)
        if self.diversity is not None:
            self.diversity.fish_reproduction[:] = [0] * len(self.diversity.fish_reproduction)
        if self.foraging is not None:
            self.feed_foraging_hunters(self.foraging)
        else:
            if self.stone_trial is not None:
                self.feed_stone_hunters(self.stone_trial)
            else:
                self.feed_hunters_locally()
        if not variants_first:
            self.feed_inherited_swimmers(True)
        for hunter in self.hunters:
            pop = hunter.population
            birthplace = self.choose_hunter_origin(hunter) if pop.raw_occupied == 0 else -1
            self.disperse(pop, hunter)
            if birthplace >= 0:
                # The grazer and both potential daughters share one local reproductive budget.
                self.grazers.stock[birthplace] -= self.founder_stock
                self.grazers.local_growth[birthplace] = max(
                    0, self.grazers.local_growth[birthplace] - self.founder_stock
                )
                self.grazer_surplus[birthplace] -= self.founder_stock
                hunter.parent_id = self.grazer_species_id
                hunter.species_id = 3 * pop.births + (2 if hunter.shelf else 3)
                self.deposit_founder(pop, birthplace)
            self.commit(pop, hunter.loss, True)

    def available_grazer_prey(self, region):
        return (
            min(self.grazer_opening[region], self.grazers.stock[region])
            if self.algal_rate[region] > 0
            else 0
        )

    def debit_hunter_prey(self, region, removed):
        after_hunt = self.grazers.stock[region] - removed
        if self.grazers.stock[region] >= self.viable_stock and after_hunt < self.viable_stock:
            self.grazer_loss[region] = "Local hunters consumed the remaining grazer population."
        self.grazers.stock[region] = after_hunt
        self.grazers.local_growth[region] = max(0, self.grazers.local_growth[region] - removed)
        self.grazer_surplus[region] -= removed

    def update_hunter_site(self, hunter, region):
        surplus = self.grazer_surplus[region]
        hunter.sites[region] = (
            surplus
            if (
                (self.grazers.established[region] and surplus >= self.founder_stock)
                and self.mobile_grazers(region) >= 2 * self.founder_stock
            )
            and hunter.catch_rate[region] * self.grazing_yield > hunter.upkeep
            else 0
        )

    def apply_hunter_catch(self, hunter, region, caught, travel, stone_work=0):
        hunter.total_prey_eaten += caught
        pop = hunter.population
        stock = pop.stock[region]
        if stock <= 0:
            return
        gain = (
            self.grazing_yield * caught - hunter.upkeep * stock - travel - stone_work
            if caught > 0
            else -stock
        )
        if self.societies is not None and self.stone_trial is not None:
            gain = self.feed_settlement(
                self.societies, hunter, region, stock, caught, travel + stone_work, gain
            )
        if self.inheritance is not None and hunter.shelf:
            self.inheritance.shelf_brood[region] = self.reproductive_output(
                gain, stock * hunter.upkeep
            )
        if self.diversity is not None and (not hunter.shelf):
            self.diversity.fish_reproduction[region] = self.reproductive_output(
                gain, stock * hunter.upkeep
            )
        pop.stock[region] = stock + gain
        pop.local_growth[region] = max(0, pop.local_growth[region] + gain)
        if pop.stock[region] < self.viable_stock:
            hunter.loss[region] = (
                "Usable liquid water disappeared from this region."
                if self.algal_rate[region] <= 0
                else (
                    "No local grazer prey remained to eat."
                    if travel == 0
                    else "Neither local hunting nor the foraging trip returned food."
                )
                if caught == 0
                else "The catch could not cover maintenance and stone work."
                if stone_work > 0
                else "The grazer catch was too small to cover upkeep."
                if travel == 0
                else "The grazer catch was too small to cover upkeep and travel."
            )

    def feed_hunters_locally(self):
        for i in range(self.region_count):
            depth = self.depth_at(i)
            # Grazers have already paid maintenance. New grazer growth is unavailable to hunters this tick.
            prey = self.available_grazer_prey(i)
            requested = 0
            for hunter in self.hunters:
                rate = hunter.attack_rate(depth, prey, self.region_count)
                hunter.catch_rate[i] = rate
                requested += hunter.population.stock[i] * rate
            allocation = prey / requested if requested > prey else 1
            self.debit_hunter_prey(i, min(prey, requested))
            for hunter in self.hunters:
                stock = hunter.population.stock[i]
                caught = stock * hunter.catch_rate[i] * allocation
                self.apply_hunter_catch(hunter, i, caught, 0)
                self.update_hunter_site(hunter, i)
                if stock > 0:
                    notify(
                        self.foraged,
                        HunterForagingStep(
                            self.year, hunter, i, -1, False, -1, stock, caught, 0, 0, 0
                        ),
                    ) if self.foraged else None

    def choose_hunter_origin(self, hunter):
        weight = 0
        for i in range(self.region_count):
            # Another daughter may already have claimed part of this interval's local surplus.
            hunter.sites[i] = (
                min(hunter.sites[i], self.grazer_surplus[i])
                if self.mobile_grazers(i) >= 2 * self.founder_stock
                else 0
            )
            if hunter.sites[i] < self.founder_stock:
                hunter.sites[i] = 0
            weight += hunter.sites[i]
        if weight <= 0:
            return -1
        pop = hunter.population
        pop.opportunity_left -= weight / self.hunting_innovation_biomass
        if pop.opportunity_left > 0:
            return -1
        return self.choose_weighted_site(pop, hunter.sites, weight)

    @property
    def hunting_innovation_biomass(self):
        return 160 * self.founder_stock
