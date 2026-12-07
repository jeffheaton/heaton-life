"""Regional Planets ecology and its observers."""

from __future__ import annotations

import copy

from .tool_types import CreviceStockStep, Ground


class CreviceRules:
    def crevice_stock_at(self, region):
        if region < 0 or region >= self.region_count:
            raise ValueError("region")
        stock = CreviceStockStep() if self.crevices is None else copy.copy(self.crevices[region])
        stock.exposed = self.grazers.stock[region] - stock.sheltered
        return stock

    def initialize_crevices(self, trial):
        self.crevices = [CreviceStockStep() for _ in range(self.region_count)]
        for i in range(self.region_count):
            ground = Ground(
                self.depth_at(i) if self.algal_rate[i] > 0 else 0,
                trial.relief[i],
                self.region_count,
                self.grazers.stock[i],
            )
            # At the switch the former instantaneous partition already put this much living
            # stock in cover. Mark its membership once, without changing total biomass.
            self.crevices[i].opening_sheltered = self.crevices[i].mature_sheltered = ground.sheltered_prey
            self.crevices[i].access = ground.access

    def begin_crevice_tick(self):
        if self.crevices is None:
            return
        for i in range(len(self.crevices)):
            old = self.crevices[i]
            old.opening_sheltered = old.mature_sheltered = old.sheltered
            old.maintenance_loss = old.habitat_release = old.new_sheltered = 0.0
            old.taken_by_tools = old.cutoff_loss = old.exposed = 0.0

    def feed_crevice_grazers(self, region, growth, fed_closing_stock, ate):
        reserve = self.crevices[region]
        ground = Ground(
            self.depth_at(region), self.stone_trial.relief[region], self.region_count, 0
        )
        if reserve.access > ground.access:
            reserve.habitat_release = reserve.sheltered * (1 - ground.access / reserve.access)
        reserve.access = ground.access
        reserve.mature_sheltered -= reserve.habitat_release
        reserve.maintenance_loss = reserve.sheltered * self.grazer_upkeep
        reserve.mature_sheltered -= reserve.maintenance_loss
        # Exposed grazers retain the existing one-interval starvation rule. Sheltered
        # survivors pay maintenance from their own biomass even on intervals with no intake.
        if not ate:
            return reserve.sheltered
        # The standard grazer budget covers growth and maintenance for the whole population.
        # Only a share of newly synthesized tissue can refill cover. Existing exposed stock
        # does not become new food for the reserve simply because a wedge emptied it.
        fraction = ground.shelter_fraction
        space = max(0, fraction * fed_closing_stock - reserve.sheltered)
        reserve.new_sheltered = min(growth * fraction, space)
        return fed_closing_stock

    def mobile_grazers(self, region):
        return (
            self.grazers.stock[region]
            if self.crevices is None
            else max(0, self.grazers.stock[region] - self.crevices[region].sheltered)
        )

    def debit_stone_meal(self, region, meal):
        if self.crevices is not None:
            reserve = self.crevices[region]
            # Debit the donor before dividing the catch. Rounded individual shares can
            # leave a fictitious meal for a second full hunting team.
            taken = min(reserve.mature_sheltered, meal.sheltered_taken)
            reserve.taken_by_tools += taken
            reserve.mature_sheltered -= taken
        self.debit_hunter_prey(region, min(self.available_grazer_prey(region), meal.removed))
