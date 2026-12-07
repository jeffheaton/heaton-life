"""Optional observations at the fish and shore-grazer founding gates."""

from dataclasses import dataclass

from .food_types import notify
from .shore import ShoreDonorStatus


@dataclass(slots=True)
class ShoreFounderObservation:
    parent_origin: int
    established_donors: int
    occupied_shore_grazer_regions: int
    threshold_left: float
    edible_land_regions: int = 0
    adjacent_donors: int = 0
    low_surplus_only: int = 0
    low_mobile_stock_only: int = 0
    both_low: int = 0
    funded_donors: int = 0
    funded_surplus: float = 0.0
    clock_credit: float = 0.0


@dataclass(frozen=True, slots=True)
class PlanetsCoastObservation:
    year: int
    region: int
    founder_net_food: float
    adjacent_fish: bool
    stocked_fish: bool
    max_brood_in_founder_units: float
    can_found: bool


class FoodEvents:
    def observe_shore_founder(self, branch, parent, surplus):
        sample = ShoreFounderObservation(
            parent.births,
            parent.count,
            branch.population.raw_occupied,
            branch.population.opportunity_left,
        )
        for i in range(self.region_count):
            sample.edible_land_regions += bool(branch.suitable[i])
            status = self.assess_shore_donor(branch, parent, i, surplus[i], include_shortfalls=True)
            if status == ShoreDonorStatus.unavailable:
                continue
            sample.adjacent_donors += 1
            if status == ShoreDonorStatus.funded:
                sample.funded_donors += 1
                sample.funded_surplus += surplus[i]
            elif status == ShoreDonorStatus.low_surplus:
                sample.low_surplus_only += 1
            elif status == ShoreDonorStatus.low_stock:
                sample.low_mobile_stock_only += 1
            else:
                sample.both_low += 1
        if not sample.occupied_shore_grazer_regions:
            sample.clock_credit = sample.funded_surplus / self.shore_innovation_cost(parent)
        notify(self.shore_grazer_founding_checked, sample)

    def observe_fish_coasts(self, shore, land, animal):
        if not self.fish_coast_observed:
            return
        parents = self.structural_parents(shore, land, animal)
        for region, moisture in enumerate(land.moisture):
            if moisture <= 0:
                continue
            coast = fish = stocked = False
            largest = 0.0
            for i in self.neighbors[region]:
                if self.algal_rate[i] <= 0:
                    continue
                coast = True
                for source in parents:
                    if source.population is None or not source.population.established[i]:
                        continue
                    fish = True
                    if source.population.stock[i] < 2 * self.founder_stock:
                        continue
                    stocked = True
                    largest = max(largest, source.production[i])
            if coast:
                sample = PlanetsCoastObservation(
                    self.year,
                    region,
                    self.founder_food_balance_at(land, animal, region),
                    fish,
                    stocked,
                    largest / self.founder_stock,
                    animal.population.raw_occupied == 0,
                )
                notify(self.fish_coast_observed, sample)
