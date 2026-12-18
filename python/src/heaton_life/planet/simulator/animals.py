"""Regional Planets ecology and its observers."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from .food_types import FoodWebPopulation, notify, shore_grazer_id
from .industry import PlanetsWorkshopCrew
from .migration import short_of_food

if TYPE_CHECKING:
    from numpy.typing import NDArray

    from .societies import PlanetsSettlement, PlanetsSocieties


class PlanetsAnimal:
    def __init__(
        self,
        index,
        parent,
        regions,
        seed,
        group,
        trait,
        diet,
        body_size,
        plant_diet,
        moisture_tolerance,
        cold_tolerance,
        movement,
        upkeep,
        manipulation,
        learning,
    ):
        self.species_id = 0
        self.parent_id = 0
        self.inheritance_trait = None
        self.culture_slot = 2 + index
        self.parent_slot = parent
        self.group = group
        self.trait = trait
        self.diet = diet
        self.body_size = body_size
        self.plant_diet = plant_diet
        self.moisture_tolerance = moisture_tolerance
        self.cold_tolerance = cold_tolerance
        self.movement_rate = movement
        self.upkeep = upkeep
        self.manipulation = manipulation
        self.learning = learning
        self.population = FoodWebPopulation(
            regions, group, seed, 530 + index & 18446744073709551615
        )
        self.reproduction = np.zeros(regions)
        self.sites = np.zeros(regions)
        self.suitability = np.zeros(regions)

    @property
    def is_inherited(self):
        return self.inheritance_trait is not None

    @property
    def parent_capacity(self):
        return (
            self.inheritance_trait.parent_capacity
            if self.inheritance_trait is not None
            else self.sequence_capacity
        )

    @property
    def sequence_capacity(self):
        return (
            self.inheritance_trait.capacity
            if self.inheritance_trait is not None
            else self.basal_capacity
        )

    @property
    def basal_capacity(self):
        return PlanetsWorkshopCrew.ancestral_capacity(self.body_size, self.learning)

    @property
    def added_development_cost(self):
        return self.inheritance_trait.development_cost if self.inheritance_trait is not None else 0

    @property
    def development_food_paid(self):
        return self.inheritance_trait.food_paid if self.inheritance_trait is not None else 0

    @property
    def food_unlocked(self):
        return self.inheritance_trait.food_unlocked if self.inheritance_trait is not None else 0

    @property
    def founding_year(self):
        return self.inheritance_trait.year if self.inheritance_trait is not None else -1

    @property
    def founding_region(self):
        return self.inheritance_trait.region if self.inheritance_trait is not None else -1

    @property
    def founder_biomass(self):
        return self.inheritance_trait.founder_biomass if self.inheritance_trait is not None else 0

    @property
    def parent_stock_before(self):
        return (
            self.inheritance_trait.parent_stock_before if self.inheritance_trait is not None else 0
        )


class PlanetsLandEvent:
    def __init__(
        self,
        year,
        region,
        animal,
        kind,
        donor_region=(-1),
        parent_stock_before=0,
        founder_biomass=0,
        donor_debit=0,
    ):
        self.year = year
        self.region = region
        self.species_id = animal.species_id
        self.parent_id = animal.parent_id
        self.group = animal.group
        self.trait = animal.trait
        self.diet = animal.diet
        self.kind = kind
        self.inherited = animal.is_inherited
        self.parent_capacity = animal.parent_capacity
        self.sequence_capacity = animal.sequence_capacity
        self.added_development_cost = animal.added_development_cost
        self.body_size = animal.body_size
        self.manipulation = animal.manipulation
        self.learning = animal.learning
        self.founder_biomass = (
            animal.inheritance_trait.founder_biomass
            if animal.inheritance_trait is not None
            else founder_biomass
        )
        self.parent_stock_before = (
            animal.inheritance_trait.parent_stock_before
            if animal.inheritance_trait is not None
            else parent_stock_before
        )
        self.donor_region = (
            (donor_region if donor_region >= 0 else region) if kind == "founder" else -1
        )
        self.donor_debit = (
            (
                animal.inheritance_trait.founder_biomass
                if animal.inheritance_trait is not None
                else donor_debit
            )
            if kind == "founder"
            else 0
        )


class PlanetsDiversity:
    def __init__(self, n, seed, plant_production):
        self.first_feeder = 0
        self.moisture = np.zeros(n)
        self.warmth = np.zeros(n)
        self.plant_production = plant_production
        self.shore_reproduction = np.zeros(n)
        self.fish_reproduction = np.zeros(n)
        # Ancestry follows related structures, including two independent reproductive solutions
        # from a moisture-dependent tetrapod. Names stand for analogues on other planets.
        self.animals = [
            PlanetsAnimal(
                0,
                -1,
                n,
                seed,
                "Invertebrates",
                "Grasping mouthparts and a jointed outer shell protect a small ground forager.",
                "Seeds, fallen vegetation and small shore grazers",
                0.08,
                0.8,
                0.58,
                0.3,
                0.055,
                0.045,
                0.77,
                0.49,
            ),
            PlanetsAnimal(
                1,
                -2,
                n,
                seed,
                "Amphibians",
                "Air breathing and weight-bearing fins open moist ground; exposed eggs dry out on high banks.",
                "Shore grazers and ground arthropods and streamside vegetation",
                0.8,
                0.32,
                0.1,
                0.28,
                0.08,
                0.05,
                0.58,
                0.48,
            ),
            PlanetsAnimal(
                2,
                1,
                n,
                seed,
                "Reptiles",
                "Water-retaining scales and protected eggs allow an amphibious ancestor to feed and nest away from the water.",
                "Grazers, ground arthropods, seeds and ground vegetation",
                1.2,
                0.56,
                0.86,
                0.14,
                0.075,
                0.055,
                0.61,
                0.55,
            ),
            PlanetsAnimal(
                3,
                2,
                n,
                seed,
                "Birds",
                "Flight and insulating feathers carry a reptile descendant between scattered feeding patches; flight raises maintenance.",
                "Seeds and exposed small grazers and arthropods",
                0.6,
                0.77,
                0.7,
                0.72,
                0.24,
                0.076,
                0.75,
                0.75,
            ),
            PlanetsAnimal(
                4,
                1,
                n,
                seed,
                "Mammals",
                "An insulated, internally brooding tetrapod can forage in cooler, drier habitats; sustained body heat costs food.",
                "Vegetation, seeds, grazers and ground arthropods",
                1.5,
                0.64,
                0.8,
                0.9,
                0.12,
                0.077,
                0.8,
                0.79,
            ),
        ]

    @property
    def has_living_stock(self):
        for animal in self.animals:
            if animal.population.raw_occupied > 0:
                return True
        return False


class StructuralBrood:
    def __init__(self, source=None, population=None, production=None):
        if isinstance(source, PlanetsAnimal):
            self.species_id = source.species_id
            self.population = source.population
            self.production = source.reproduction
        else:
            self.species_id = source or 0
            self.population = population
            self.production = production

    def eligible_mass(self, region, founder):
        if (
            self.population is None or not self.population.established[region]
        ) or self.population.stock[region] < 2 * founder:
            return 0
        return min(self.production[region], 0.25 * self.population.stock[region])

    @property
    def established_anywhere(self):
        return (self.population.count if self.population is not None else None) is not None and (
            self.population.count if self.population is not None else None
        ) > 0


class AnimalRules:
    if TYPE_CHECKING:
        # Supplied by PlanetsFoodWeb and SocietyRules.
        societies: PlanetsSocieties | None
        region_count: int
        year: int
        founder_stock: float
        grazing_yield: float
        initial_flux: float
        brightening: float
        light: NDArray[np.float64]
        exposed: NDArray[np.float64]
        region_band: NDArray[np.int_]

        def can_cultivate_seed(
            self, site: PlanetsSettlement, stock: float | None = None
        ) -> bool: ...
        def crop_covers_needs(
            self, site: PlanetsSettlement, stock: float, cultivated: float, needs: float
        ) -> bool: ...

    spawning_survival = 0.98

    def enable_diversity(self):
        if self.shore is None or len(self.hunters) == 0:
            raise RuntimeError(
                "Terrestrial branches require living aquatic ancestry and a shore food web."
            )
        if self.diversity is None:
            self.diversity = PlanetsDiversity(
                self.region_count, self.history_seed, self.shore.plant_production
            )
        return self.diversity

    @staticmethod
    def land_habitat(animal, moisture, warmth):
        if moisture <= 0:
            return 0
        # An amphibious skin loses much more water on a high bank; insulation protects against
        # cold but all animals still pay its continuing maintenance, including on warm ground.
        available_water = moisture / (moisture + 0.3 * (1 - animal.moisture_tolerance))
        thermal = warmth + (1 - warmth) * animal.cold_tolerance
        return available_water * thermal

    @staticmethod
    def feeding_rates(animal, habitat, plant_encounter, prey_encounter):
        bite = 0.9 * habitat
        plant_rate = bite * animal.plant_diet * plant_encounter
        prey_rate = bite * (1 - animal.plant_diet) * prey_encounter
        return (plant_rate, prey_rate)

    @classmethod
    def founder_food_balance(cls, animal, habitat, plants, prey, cohort):
        (plant_rate, prey_rate) = AnimalRules.feeding_rates(
            animal, habitat, plants / (plants + 4 * cohort), prey / (prey + 2 * cohort)
        )
        meal = cls.grazer_intake(0.22 * plants, cohort * plant_rate, True) + cls.grazer_intake(
            0.25 * prey, cohort * prey_rate, True
        )
        return cls.grazing_yield * meal / cohort - animal.upkeep

    @classmethod
    def reachable_shore_prey(cls, height, depth, mobile_stock):
        if (height < 0 or depth <= 0) or mobile_stock <= 0:
            return 0
        return cls.shelf_depth_km / (cls.shelf_depth_km + height + depth) * mobile_stock

    def shore_prey(self, region):
        donor = -1
        height = self.elevation[region] - max(self.last_waterline, self.waterline)
        if height < 0:
            return (0, donor)
        best = 0
        for neighbor in self.neighbors[region]:
            if self.algal_rate[neighbor] <= 0:
                continue
            exposed_prey = self.reachable_shore_prey(
                height, self.depth_at(neighbor), self.mobile_grazers(neighbor)
            )
            if exposed_prey <= best:
                continue
            best = exposed_prey
            donor = neighbor
        return (best, donor)

    def founder_food_balance_at(self, land, animal, target):
        shore = self.shore
        ground_forager = land.animals[0]
        (_result, _) = self.shore_prey(target)
        prey = shore.grazers.population.stock[target] + _result
        if animal.body_size >= 3 * ground_forager.body_size:
            prey += 0.5 * (
                ground_forager.population.stock[target]
                + (
                    self.inheritance.animals[2].population.stock[target]
                    if self.inheritance is not None
                    else 0
                )
                + (
                    self.later_land_descendant(2).population.stock[target]
                    if self.later_land_descendant(2) is not None
                    else 0
                )
            )
        habitat = self.land_habitat(animal, land.moisture[target], land.warmth[target])
        return self.founder_food_balance(
            animal,
            habitat,
            shore.plants.population.stock[target],
            prey,
            self.founder_stock,
        )

    def recruitment_return(self, land, animal, target):
        if animal.suitability[target] <= 0:
            return 0
        balance = self.founder_food_balance_at(land, animal, target)
        return 1 + balance / animal.upkeep if balance > 0 else 0

    def advance_land(self, shore, land):
        if (
            (shore.plants.population.raw_occupied == 0 and (not land.has_living_stock))
            and (self.inheritance.has_living_stock if self.inheritance is not None else None)
            != True
        ) and self.hunters[1].population.count == 0:
            return
        n = len(land.animals)
        # Alternate the first feeder so no body plan is always first at a shared food patch.
        land.first_feeder = (land.first_feeder + 1) % n
        for j in range(n):
            animal = land.animals[(j + land.first_feeder) % n]
            plan = animal.culture_slot
            daughter = self.inheritance.animals[plan] if self.inheritance is not None else None
            grandchild = self.later_land_descendant(plan)
            tick = self.year // 1000000 + plan
            if (
                grandchild.population.raw_occupied if grandchild is not None else None
            ) is not None and (
                grandchild.population.raw_occupied if grandchild is not None else None
            ) > 0:
                first = int(tick % 3)
                for k in range(3):
                    generation = (first + k) % 3
                    relative = (
                        animal if generation == 0 else daughter if generation == 1 else grandchild
                    )
                    if generation == 0 or relative.population.raw_occupied > 0:
                        self.feed_land_body(shore, land, relative)
            else:
                daughter_first = tick % 2 == 0
                if daughter_first and (
                    (daughter.population.raw_occupied if daughter is not None else None) is not None
                    and (daughter.population.raw_occupied if daughter is not None else None) > 0
                ):
                    self.feed_land_body(shore, land, daughter)
                self.feed_land_body(shore, land, animal)
                if not daughter_first and (
                    (daughter.population.raw_occupied if daughter is not None else None) is not None
                    and (daughter.population.raw_occupied if daughter is not None else None) > 0
                ):
                    self.feed_land_body(shore, land, daughter)
        # A larger predator may have fed after the arthropods' turn. Resolve the remaining
        # tiny stocks before settlements sample which residents are actually present.
        if land.animals[0].population.raw_occupied != 0:
            self.commit(
                land.animals[0].population,
                shore.grazers.loss,
                land_animal=land.animals[0],
            )
        secondary_forager = self.inheritance.animals[2] if self.inheritance is not None else None
        if (
            secondary_forager.population.raw_occupied if secondary_forager is not None else None
        ) is not None and (
            secondary_forager.population.raw_occupied if secondary_forager is not None else None
        ) > 0:
            self.commit(
                secondary_forager.population,
                shore.grazers.loss,
                land_animal=secondary_forager,
            )
        later_forager = self.later_land_descendant(2)
        if (
            later_forager.population.raw_occupied if later_forager is not None else None
        ) is not None and (
            later_forager.population.raw_occupied if later_forager is not None else None
        ) > 0:
            self.commit(later_forager.population, shore.grazers.loss, land_animal=later_forager)

    def later_land_descendant(self, plan):
        slot = len(self.hunters) + len(self.diversity.animals) + plan
        return (
            self.inheritance.animals[slot]
            if self.inheritance is not None and slot < len(self.inheritance.animals)
            else None
        )

    @staticmethod
    def debit_ground_prey(prey, region, eaten):
        if prey is None or eaten <= 0:
            return
        prey.population.stock[region] = max(0, prey.population.stock[region] - eaten)
        prey.population.local_growth[region] = max(0, prey.population.local_growth[region] - eaten)
        prey.reproduction[region] = max(0, prey.reproduction[region] - eaten)

    def provisioned_growers(
        self, animal: PlanetsAnimal, i: int, stock: float, budget: float
    ) -> bool:
        if self.societies is None or not animal.population.established[i]:
            return False
        site = self.societies.at(animal.culture_slot * self.region_count + i)
        if (
            site is None
            or site.species_id != animal.species_id
            or site.current_level < 3
            or site.productive_harvests < 2
            or short_of_food(site.household_food)
            or 0.91 * site.trained_helpers < 0.002 * stock
            or not self.can_cultivate_seed(site, stock)
        ):
            return False
        needs = stock * (animal.upkeep + animal.added_development_cost)
        if self.grazing_yield * site.managed_harvest - site.field_tending < needs:
            return False
        sun = self.initial_flux * (1 + self.brightening * (self.year // 1_000_000)) * self.light[i]
        sunlight = min(1, sun * self.exposed[self.region_band[i]])
        capacity = 0.8 * min(site.nursery, stock) * sunlight
        cultivated = min(budget, capacity * min(1, 2 * self.diversity.moisture[i]))
        return self.crop_covers_needs(site, stock, cultivated, needs)

    def feed_land_body(self, shore, land, animal):
        pop = animal.population
        vacant = pop.raw_occupied == 0
        parents = (StructuralBrood(), StructuralBrood(), StructuralBrood())
        if vacant:
            parents = self.structural_parents(shore, land, animal)
        if (not animal.is_inherited and animal.parent_slot == -2) and self.fish_coast_observed:
            self.observe_fish_coasts(shore, land, animal)
        if vacant and (
            animal.is_inherited
            or not (
                (parents[0].established_anywhere or parents[1].established_anywhere)
                or parents[2].established_anywhere
            )
        ):
            return
        for i in range(self.region_count):
            habitat = self.land_habitat(animal, land.moisture[i], land.warmth[i])
            plants = shore.plants.population.stock[i]
            grazers = shore.grazers.population.stock[i]
            # A grounded arthropod is edible to larger mouths. Count only exposed adults;
            # the sheltered fraction cannot be caught by a hunter, herder, or tool maker.
            forager = land.animals[0]
            smaller_relative = self.inheritance.animals[2] if self.inheritance is not None else None
            later_forager = self.later_land_descendant(2)
            all_foragers = (
                forager.population.stock[i]
                + (smaller_relative.population.stock[i] if smaller_relative is not None else 0)
                + (later_forager.population.stock[i] if later_forager is not None else 0)
            )
            insects = 0.5 * all_foragers if animal.body_size >= 3 * forager.body_size else 0
            water_region = -1
            (shore_prey, water_region) = self.shore_prey(i) if habitat > 0 else (0.0, -1)
            prey = grazers + insects + shore_prey
            plant_encounter = plants / (plants + self.founder_stock * 4)
            prey_encounter = prey / (prey + self.founder_stock * 2)
            (plant_rate, prey_rate) = self.feeding_rates(
                animal, habitat, plant_encounter, prey_encounter
            )
            animal.suitability[i] = (
                self.grazing_yield * (plant_rate + prey_rate)
                - animal.upkeep
                - animal.added_development_cost
            )
            animal.reproduction[i] = 0
            stock = pop.stock[i]
            if stock <= 0:
                continue
            if habitat <= 0:
                pop.stock[i] = pop.local_growth[i] = 0
                continue
            # Only exposed parts of each stock can be found; a scarce plant or grazer
            # survives in root stores or crevices. No competing strategy can eat the same biomass.
            accessible = plants
            if (
                shore.tended[i]
                and plants < self.founder_stock
                and shore.plants.population.established[i]
            ):
                accessible *= plants / self.founder_stock
            if plants > 0 and self.provisioned_growers(animal, i, stock, shore.field_budget[i]):
                accessible = min(accessible, land.plant_production[i])
                shore.forage_ceiling[i] = max(shore.forage_ceiling[i], plants)
            protected = plants - accessible
            plants = accessible
            eaten_plant = self.grazer_intake(0.22 * plants, stock * plant_rate, True)
            eaten_prey = self.grazer_intake(0.25 * prey, stock * prey_rate, True)
            extra_plants = 0
            extra_prey = 0
            if animal.is_inherited:
                extra_plants = self.sequence_meal(
                    animal, habitat, plants - eaten_plant, stock * animal.plant_diet
                )
                extra_prey = self.sequence_meal(
                    animal, habitat, prey - eaten_prey, stock * (1 - animal.plant_diet)
                )
                animal.inheritance_trait.food_unlocked += extra_plants + extra_prey
            eaten_plant += extra_plants
            eaten_prey += extra_prey
            plants_after_wild_meal = plants - eaten_plant
            shore.plants.population.stock[i] = plants_after_wild_meal
            shore.plants.population.local_growth[i] = max(
                0, shore.plants.population.local_growth[i] - eaten_plant
            )
            land.plant_production[i] = max(0, land.plant_production[i] - eaten_plant)
            remaining_prey = prey - eaten_prey
            shore.plants_eaten += eaten_plant
            gain = self.grazing_yield * (eaten_plant + eaten_prey) - animal.upkeep * stock
            gain = self.charge_development(animal, stock, gain)
            if self.societies is not None and pop.established[i]:
                (gain, shore.plants.population.stock[i], remaining_prey) = (
                    self.feed_land_settlement(
                        animal,
                        i,
                        stock,
                        gain,
                        habitat,
                        shore.plants.population.stock[i],
                        remaining_prey,
                    )
                )
            removed = prey - remaining_prey
            insects_eaten = removed * (insects / prey) if prey > 0 else 0
            caught_at_bank = removed * (shore_prey / prey) if prey > 0 else 0
            if caught_at_bank > 0:
                self.debit_hunter_prey(water_region, caught_at_bank)
                shore.grazer_surplus[water_region] = max(
                    0, shore.grazer_surplus[water_region] - caught_at_bank
                )
            grazers_eaten = max(0, removed - insects_eaten - caught_at_bank)
            shore.grazers.population.stock[i] = max(0, grazers - grazers_eaten)
            if insects_eaten > 0:
                secondary = insects_eaten * (
                    (smaller_relative.population.stock[i] if smaller_relative is not None else 0)
                    / all_foragers
                )
                late = insects_eaten * (
                    (later_forager.population.stock[i] if later_forager is not None else 0)
                    / all_foragers
                )
                self.debit_ground_prey(smaller_relative, i, secondary)
                self.debit_ground_prey(later_forager, i, late)
                self.debit_ground_prey(forager, i, insects_eaten - secondary - late)
            tended_plants = plants_after_wild_meal - shore.plants.population.stock[i]
            shore.plants.population.stock[i] += protected
            shore.plants.population.local_growth[i] = max(
                0, shore.plants.population.local_growth[i] - tended_plants
            )
            land.plant_production[i] = max(0, land.plant_production[i] - tended_plants)
            shore.grazers.population.local_growth[i] = max(
                0, shore.grazers.population.local_growth[i] - grazers_eaten
            )
            land.shore_reproduction[i] = max(0, land.shore_reproduction[i] - grazers_eaten)
            pop.stock[i] = max(0, stock + gain)
            pop.local_growth[i] = max(0, pop.local_growth[i] + gain)
            animal.reproduction[i] = self.reproductive_output(gain, animal.upkeep * stock)
        if vacant:
            self.found_land_animal(land, animal, parents)
        if pop.count > 0:
            self.disperse_land(animal)
        self.commit(pop, shore.grazers.loss, land_animal=animal)

    def disperse_land(self, animal, *, aquatic=False):
        pop = animal.population
        pop.movement[:] = [0] * len(pop.movement)
        for i in range(self.region_count):
            if not pop.established[i]:
                continue
            for t in self.neighbors[i]:
                if animal.suitability[t] <= 0:
                    continue
                mass = animal.movement_rate * (pop.stock[i] - pop.stock[t]) / len(self.neighbors[i])
                if mass < self.viable_stock:
                    continue
                pop.movement[i] -= mass
                pop.movement[t] += 0.98 * mass
                if self.earthworks:
                    self.observe_crossing_transfer(pop, i, t)
                if not aquatic:
                    for observe in self.land_dispersed:
                        observe(self.year, animal.species_id, i, t, 0.98 * mass)
        for i in range(self.region_count):
            pop.stock[i] += pop.movement[i]

    @staticmethod
    def reproductive_output(gain, maintenance):
        return gain + 0.25 * maintenance if gain >= 0 else 0

    def migratory_bank(self, land, animal, donor):
        bank = via = -1
        best = 0
        for channel in self.neighbors[donor]:
            if self.algal_rate[channel] <= 0 or self.depth_at(channel) <= 0:
                continue
            for target in self.neighbors[channel]:
                if target == donor or land.moisture[target] <= 0:
                    continue
                value = (
                    self.recruitment_return(land, animal, target)
                    * self.hunters[1].movement_fraction
                    * self.spawning_survival
                )
                if value <= best:
                    continue
                best = value
                bank = target
                via = channel
        return (best, bank, via)

    def structural_parents(self, shore, land, target):
        if target.parent_slot == -1:
            grazers = shore.grazers.population
            return (
                StructuralBrood(shore_grazer_id(grazers), grazers, land.shore_reproduction),
                StructuralBrood(),
                StructuralBrood(),
            )
        from_water = target.parent_slot == -2
        native = (
            StructuralBrood(
                self.hunters[1].species_id,
                self.hunters[1].population,
                land.fish_reproduction,
            )
            if from_water
            else StructuralBrood(land.animals[target.parent_slot])
        )
        plan = 1 if from_water else land.animals[target.parent_slot].culture_slot
        return (
            native,
            StructuralBrood(
                self.inheritance.animals[plan] if self.inheritance is not None else None
            ),
            StructuralBrood(self.later_land_descendant(plan)),
        )

    def found_land_animal(self, land, animal, parents):
        amphibious_origin = animal.parent_slot == -2
        migration_stock = self.founder_stock + self.founder_stock / self.spawning_survival

        def weights(region):
            a = parents[0].eligible_mass(region, self.founder_stock)
            b = parents[1].eligible_mass(region, self.founder_stock)
            c = parents[2].eligible_mass(region, self.founder_stock)
            if a + b + c <= 0:
                return (0.0, 0.0, 0.0)
            distant = 0

            def can_migrate(source, mass):
                return mass > 0 and source.population.stock[region] >= migration_stock

            if amphibious_origin:
                nearby = 0
                for target_region in self.neighbors[region]:
                    nearby = max(nearby, self.recruitment_return(land, animal, target_region))
                if (can_migrate(parents[0], a) or can_migrate(parents[1], b)) or can_migrate(
                    parents[2], c
                ):
                    (_result, _, _) = self.migratory_bank(land, animal, region)
                    distant = _result
            else:
                nearby = self.recruitment_return(land, animal, region)

            def weight(source, mass):
                return mass * (
                    distant if distant > nearby and can_migrate(source, mass) else nearby
                )

            return (weight(parents[0], a), weight(parents[1], b), weight(parents[2], c))

        weight = 0
        for region in range(self.region_count):
            w = weights(region)
            animal.sites[region] = w[0] + w[1] + w[2]
            weight += animal.sites[region]
        pop = animal.population
        if amphibious_origin:
            notify(
                self.fish_founding_decision,
                self.year,
                weight / self.hunting_innovation_biomass,
                pop.opportunity_left,
            ) if self.fish_founding_decision else None
        if weight <= 0:
            return
        pop.opportunity_left -= weight / self.hunting_innovation_biomass
        if pop.opportunity_left > 0:
            return
        # One draw picks a (region, contributor) pair. Reuse its position inside
        # that region instead of drawing again because a relative happened to be present.
        (_result, within_region) = self.choose_weighted_site_within(pop, animal.sites, weight)
        donor = _result
        donor_weights = weights(donor)
        actual = parents[0]
        if donor_weights[0] == 0 or within_region > donor_weights[0]:
            if donor_weights[1] > 0 and (
                donor_weights[2] == 0 or within_region <= donor_weights[0] + donor_weights[1]
            ):
                actual = parents[1]
            else:
                if donor_weights[2] > 0:
                    actual = parents[2]
        parent = actual.population
        target = donor
        via = -1
        founder_debit = self.founder_stock
        if amphibious_origin:
            # The weighted donor assessment used its best viable feeding ground. Choose
            # among equally good banks using the existing placement draw.
            best = 0
            choices = 0
            for t in self.neighbors[donor]:
                value = self.recruitment_return(land, animal, t)
                if value > best:
                    best = value
                    choices = 1
                else:
                    if value == best and value > 0:
                        choices += 1
            (_result, bank, channel) = self.migratory_bank(land, animal, donor)
            remote = _result
            choice = int(pop.random.uniform() * choices)
            if (
                remote > best
                and parent.stock[donor]
                >= self.founder_stock + self.founder_stock / self.spawning_survival
            ):
                target = bank
                via = channel
                founder_debit = self.founder_stock / self.spawning_survival
            else:
                for t in self.neighbors[donor]:
                    if self.recruitment_return(land, animal, t) == best:
                        if choice == 0:
                            target = t
                            break
                        choice -= 1
        parent_stock_before = parent.stock[donor]
        parent.stock[donor] -= founder_debit
        parent.local_growth[donor] = max(0, parent.local_growth[donor] - founder_debit)
        animal.parent_id = actual.species_id
        actual.production[donor] = max(0, actual.production[donor] - founder_debit)
        if via >= 0:
            notify(
                self.spawning_trip, self.year, donor, via, target, founder_debit
            ) if self.spawning_trip else None
        pop.stock[target] += self.founder_stock
        pop.births += 1
        animal.species_id = 1000000 + 16 * pop.births + animal.culture_slot - 2
        notify(
            self.land_species_changed,
            PlanetsLandEvent(
                self.year,
                target,
                animal,
                "founder",
                donor,
                parent_stock_before,
                self.founder_stock,
                founder_debit,
            ),
        ) if self.land_species_changed else None
