"""Local material, population, and cultural rules. Time arguments are physical years."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from math import ceil, sqrt
from typing import Any, cast

from heaton_life.core.detmath import exp, expm1

from . import city_nutrition, demography, societies
from .demography import Civilization, SpeciesRecord
from .foraging import ForagingPractice
from .physics import Environment, PlanetConfig, neighbors
from .spatial import copy_knowledge_on_sphere, disperse_on_sphere
from .summation import ordered_sum
from .types import WorldEvent


def _square(x: float) -> float:
    """x * x: one rounding, the same on every platform (x ** 2 goes through libm pow)."""
    return x * x


@dataclass
class Lineage:
    id: int
    parent_id: int
    birth_year: int
    birth_cell: int
    optimum_k: float
    trophic: float
    skill: float
    biomass: list[float]
    extinct: bool = False


@dataclass
class Biosphere:
    resource: list[float]
    rock: list[float]
    knowledge: list[float]
    infrastructure: list[float]
    trace: list[float]
    primary_flux: list[float]
    construction_flux: list[float]
    lineages: list[Lineage]
    capacity_refusals: int = 0
    atmospheric_co2_ppm: float | None = None


@dataclass(kw_only=True)
class ContributingLineage(Lineage):
    mobility: float
    learning: float
    standing_built: list[float]
    buried_built: list[float]


@dataclass(kw_only=True)
class ConnectedBiosphere(Biosphere):
    # Cumulative increments copied from each receiver's west, east, south, north.
    knowledge_received: list[float]


@dataclass(kw_only=True)
class FeedingLineage(ContributingLineage):
    primary_intake: list[float]
    grazing_intake: list[float]


@dataclass(kw_only=True)
class ObservedBiosphere(ConnectedBiosphere):
    grazing_flux: list[float]
    communication_works: list[float]


@dataclass(kw_only=True)
class ModeledSpecies(FeedingLineage):
    species: SpeciesRecord


@dataclass(kw_only=True)
class SpeciesBiosphere(ObservedBiosphere):
    civilizations: list[Civilization] = field(default_factory=list)
    prey_composition: list[float] | None = None


TWO_USES = ("two_uses", "two_uses_no_exchange")


def initial(
    config: PlanetConfig, connected: bool = False, observed: bool = False, species: bool = False
) -> Biosphere:
    n = config.bands * config.sectors
    fields: dict[str, Any] = {
        "resource": [0.8] * n,
        "rock": [2.2] * n,
        "knowledge": [0.0] * n,
        "infrastructure": [0.0] * n,
        "trace": [0.0] * n,
        "primary_flux": [0.0] * n,
        "construction_flux": [0.0] * n,
        "lineages": [],
    }
    if observed or connected:
        fields["knowledge_received"] = [0.0] * (4 * n)
        if observed:
            return (SpeciesBiosphere if species else ObservedBiosphere)(
                **fields, grazing_flux=[0.0] * n, communication_works=[0.0] * n
            )
        return ConnectedBiosphere(**fields)
    return Biosphere(**fields)


def populate_opening(config: PlanetConfig, bio: ObservedBiosphere) -> None:
    opening = config.opening
    assert opening is not None
    n = config.bands * config.sectors
    for weights, scale, optimum, trophic, skill, mobility, learning, builders in (
        (opening.producer_biomass, 1.0, 294, 0.05, 0.24, 0.10, 0.04, False),
        (opening.consumer_biomass, 1.0, 296, 0.80, 0.38, 0.46, 0.08, False),
        (opening.settlement_density, 0.025, 294, 0.57, 0.82, 0.48, 0.92, True),
    ):
        if weights is None or not any(weights):
            continue
        lin = FeedingLineage(
            id=len(bio.lineages) + 1,
            parent_id=0,
            birth_year=opening.age_years,
            birth_cell=next(i for i, p in enumerate(weights) if p > 0),
            optimum_k=optimum,
            trophic=trophic,
            skill=skill,
            mobility=mobility,
            learning=learning,
            biomass=[scale * p for p in weights],
            standing_built=[0.0] * n,
            buried_built=[0.0] * n,
            primary_intake=[0.0] * n,
            grazing_intake=[0.0] * n,
        )
        for i, p in enumerate(weights):
            works = 0.35 * p if builders else 0.0
            if builders and p > 0:
                bio.knowledge[i] = 0.92
                bio.infrastructure[i] = lin.standing_built[i] = works
                bio.construction_flux[i] = 0.025 * p
            cost = lin.biomass[i] + works
            from_rock = min(cost, bio.rock[i])
            bio.rock[i] -= from_rock
            bio.resource[i] -= cost - from_rock
        bio.lineages.append(lin)


def _restore_species(data: Mapping[str, Any]) -> SpeciesRecord:
    values = dict(data)
    if values.get("foraging") is not None:
        values["foraging"] = ForagingPractice(**values["foraging"])
    return SpeciesRecord(**values)


def load_biosphere(
    data: Mapping[str, Any], connected: bool = False, observed: bool = False, species: bool = False
) -> Biosphere:
    state_type: type[Biosphere] = ConnectedBiosphere if connected else Biosphere
    lineage_type: type[Lineage] = ContributingLineage if connected else Lineage
    if observed:
        state_type, lineage_type = ObservedBiosphere, FeedingLineage
    try:
        if species:
            required_species = {f.name for f in fields(SpeciesRecord)} - {
                "population",
                "food_partner",
                "food_rates",
                "foraging",
                "regional_capacity_scale",
            }
            required_society = {f.name for f in fields(Civilization)} - {
                "food_observed_years",
                "food_surplus_years",
                "surveyed_capabilities",
            }
            if any(
                not required_species.issubset(lin["species"]) for lin in data["lineages"]
            ) or any(not required_society.issubset(civ) for civ in data["civilizations"]):
                raise ValueError("checkpoint lacks a required species or civilization field")
            return SpeciesBiosphere(
                **{
                    **data,
                    "lineages": [
                        ModeledSpecies(**{**item, "species": _restore_species(item["species"])})
                        for item in data["lineages"]
                    ],
                    "civilizations": [Civilization(**entry) for entry in data["civilizations"]],
                }
            )
        return state_type(
            **{**data, "lineages": [lineage_type(**item) for item in data["lineages"]]}
        )
    except (KeyError, TypeError) as error:
        raise ValueError(f"checkpoint fields disagree with the model: {error}") from error


def active(bio: Biosphere) -> bool:
    return any(not lin.extinct for lin in bio.lineages) or any(
        x >= 1e-8 for x in bio.infrastructure
    )


def cover(bio: Biosphere) -> list[float]:
    living = [lin for lin in bio.lineages if not lin.extinct]
    surface = [
        ordered_sum(lin.biomass[i] * (1 - lin.trophic) for lin in living)
        for i in range(len(bio.resource))
    ]
    return [b / (0.25 + b) for b in surface]


def _bounded_trait(parent: float, u: float) -> float:
    # Reflect the symmetric perturbation at the physical trait boundaries.
    x = parent + 0.42 * (2 * u - 1)
    return 1 - abs(1 - abs(x))


def proposal(
    config: PlanetConfig,
    bio: Biosphere,
    env: Environment,
    cell: int,
    kind: str,
    draws: list[float],
    year: int,
    lineage_cap: int = 0,
    ecology: bool = False,
) -> str:
    """Realize one externally timed and located marked proposal."""
    living = [lin for lin in bio.lineages if not lin.extinct]
    n = len(bio.resource)
    connected = isinstance(bio, ConnectedBiosphere)
    if kind == "origin":
        if isinstance(bio, SpeciesBiosphere):
            group = "Bacteria" if draws[2] < 0.5 else "Archaea"
            if any(s.species.group == group for s in cast(list[ModeledSpecies], bio.lineages)):
                return ""
        suitability = env.wet[cell] * max(0.0, 1 - abs(env.temperature_k[cell] - 296) / 32)
        packet = 0.00012 * n
        if draws[0] >= suitability or bio.resource[cell] < packet:
            return ""
        parent_id = 0
        optimum = 285 + 28 * draws[1]
        trophic = 0.08 * draws[2]
        skill = 0.12 * draws[3]
        mobility, learning = 0.5, 0.08
        donor = bio.resource
    elif kind == "mutation":
        # The proposal site is uniform in area. Successful birth additionally
        # requires local population support, then picks a biomass-weighted parent.
        total = ordered_sum(lin.biomass[cell] for lin in living)
        if total <= 0 or draws[0] >= total / (0.10 + total):
            return ""
        weights = [lin.biomass[cell] for lin in living]
        if ecology:
            # Local breeding populations diversify with diminishing returns to abundance.
            weights = [b / (0.10 + b) if 0.07 * b >= 1e-7 * n else 0.0 for b in weights]
        total_weight = ordered_sum(weights) if ecology else total
        if total_weight <= 0:
            return ""
        marker = draws[1] * total_weight
        cumulative = 0.0
        for parent, weight in zip(living, weights, strict=True):
            cumulative += weight
            if marker < cumulative:
                break
        packet = 0.07 * parent.biomass[cell]
        if packet < 1e-7 * n:
            return ""
        parent_id = parent.id
        # Mutating more axes still consumes the same four stochastic marks.
        axis = int(draws[2] * (5 if connected else 3))
        optimum = parent.optimum_k + (12 * (2 * draws[3] - 1) if axis == 0 else 0)
        trophic = _bounded_trait(parent.trophic, draws[3]) if axis == 1 else parent.trophic
        skill = _bounded_trait(parent.skill, draws[3]) if axis == 2 else parent.skill
        if connected:
            parent = cast(ContributingLineage, parent)
            mobility = _bounded_trait(parent.mobility, draws[3]) if axis == 3 else parent.mobility
            learning = _bounded_trait(parent.learning, draws[3]) if axis == 4 else parent.learning
        donor = parent.biomass
    else:
        raise ValueError("Unknown proposal kind")
    if lineage_cap and len(living) >= lineage_cap:
        bio.capacity_refusals += 1
        return ""
    if kind == "mutation" and isinstance(bio, SpeciesBiosphere):
        from .species import diverged

        if not diverged(cast(ModeledSpecies, parent), axis, draws, year):
            return ""
    biomass = [0.0] * n
    if isinstance(bio, SpeciesBiosphere) and parent_id:
        from .player_actions import pulse_footprint

        for site, overlap in pulse_footprint(config.bands, config.sectors, cell):
            biomass[site] = donor[site] * 0.07 * overlap
            donor[site] -= biomass[site]
    else:
        donor[cell] -= packet
        biomass[cell] = packet
    args = (len(bio.lineages) + 1, parent_id, year, cell, optimum, trophic, skill, biomass)
    lineage: Lineage
    if connected:
        traits: dict[str, Any] = {
            "mobility": mobility,
            "learning": learning,
            "standing_built": [0.0] * n,
            "buried_built": [0.0] * n,
        }
        if isinstance(bio, ObservedBiosphere):
            lineage = FeedingLineage(
                *args, **traits, primary_intake=[0.0] * n, grazing_intake=[0.0] * n
            )
        else:
            lineage = ContributingLineage(*args, **traits)
    else:
        lineage = Lineage(*args)
    if isinstance(bio, SpeciesBiosphere):
        from .species import identify

        lineage = identify(config, bio, env, cast(FeedingLineage, lineage), draws, ecology)
        if lineage.parent_id:
            societies.inherit(bio, lineage.parent_id, lineage)
    bio.lineages.append(lineage)
    return kind


def _weather_works(bio: ConnectedBiosphere, decay: float, erosion: float) -> None:
    # Extinct builders retain credit while their material survives.
    for lineage in cast(list[ContributingLineage], bio.lineages):
        standing = lineage.standing_built
        buried = lineage.buried_built
        for i, works in enumerate(standing):
            rubble = works * decay
            standing[i] -= rubble
            buried[i] -= buried[i] * erosion
            buried[i] += 0.20 * rubble


def _copy_knowledge(
    config: PlanetConfig,
    bio: ConnectedBiosphere,
    contacts: list[float],
    h: float,
    communication: list[float] | None = None,
) -> None:
    n = len(contacts)
    coefficient = (1 - exp(-4 * 0.02 * (n / 24) * h)) / 4
    if communication is not None:
        reach = [c / (0.08 + c) for c in communication]
    source = bio.knowledge[:]
    for i, contact in enumerate(contacts):
        if contact == 0:
            continue
        for direction, neighbor in enumerate(neighbors(config, i)):
            # The mesh omits the south neighbor of row zero from its adjacency list.
            if i < config.sectors and direction == 2:
                direction = 3
            difference = source[neighbor] - source[i]
            if difference > 0:
                if communication is not None:
                    rate_factor = 1 + min(reach[i], reach[neighbor])
                    coefficient = (1 - exp(-4 * 0.02 * (n / 24) * h * rate_factor)) / 4
                copied = coefficient * min(contact, contacts[neighbor]) * difference
                bio.knowledge[i] += copied
                bio.knowledge_received[4 * i + direction] += copied


@dataclass
class ExtinctionBudget:
    """Measured loss and potential growth in a single accepted interval."""

    losses: list[float] = field(default_factory=lambda: [0.0] * 5)
    limits: list[float] = field(default_factory=lambda: [0.0] * 6)
    total: float = 0.0
    growth: float = 0.0
    thermal: float = 0.0
    mortality: float = 0.0

    def add(self, eaten: float, deaths: float, gained: float, wet: float, cold: bool) -> None:
        # Competing mortality hazards share the actual deaths. Divide the
        # overlap between water and temperature equally.
        scale = 0.35 * deaths / self.mortality
        water = scale * (1 - wet) * (1 + self.thermal) / 2
        temperature = scale * (1 - self.thermal) * (1 + wet) / 2
        self.losses[0] += deaths - water - temperature
        self.losses[1] += eaten
        self.losses[2] += water
        self.losses[3 if cold else 4] += temperature
        self.total += eaten + deaths
        self.growth += gained

    def assess_growth(
        self,
        producer: float,
        grazer: float,
        light: float,
        material: float,
        prey: float,
        wet: float,
        cold: bool,
    ) -> None:
        food = producer * light * material + grazer * prey
        self.limits[0] += (1 - wet) * self.thermal * food
        self.limits[1 if cold else 2] += (1 - self.thermal) * wet * food
        fit = wet * self.thermal
        self.limits[3] += fit * producer * (1 - light) * material
        self.limits[4] += fit * producer * light * (1 - material)
        self.limits[5] += fit * grazer * (1 - prey)

    def describe(self, entry: WorldEvent) -> None:
        if self.total <= 0:
            return
        names = ("replacement", "grazing", "water", "cold", "heat")
        largest = self.losses.index(max(self.losses))
        entry["extinction_pressure"] = names[largest]
        entry["before"] = self.total
        entry["after"] = self.growth
        entry["fraction"] = min(1.0, self.losses[largest] / self.total)
        inputs = ("water", "cold", "heat", "light", "material", "prey")
        best, runner_up = sorted(range(len(inputs)), key=self.limits.__getitem__, reverse=True)[:2]
        if self.limits[best] > 1.1 * self.limits[runner_up]:
            entry["extinction_growth_limit"] = inputs[best]


def evolve(
    config: PlanetConfig,
    bio: Biosphere,
    env: Environment,
    dt_years: int,
    variant: str,
    *,
    exact_geology: bool = False,
    linear_dispersal: bool = False,
    spherical_dispersal: bool = False,
    extinctions: dict[int, ExtinctionBudget] | None = None,
    population_losses: dict[int, tuple[str, float]] | None = None,
    ecology: bool = False,
    practices: bool = False,
    end_year: int = 0,
    record_practice: bool = True,
) -> None:
    """Advance one positive numerical interval using the supplied environment."""
    if dt_years <= 0:
        raise ValueError("The integration interval must be positive")
    observed = isinstance(bio, ObservedBiosphere)
    two_uses = variant in TWO_USES
    if not observed and (two_uses or variant == "no_exchange"):
        raise ValueError(f"model variant {variant!r} requires a 0.4.0 biosphere")
    h = dt_years / 1_000_000
    n = len(bio.resource)
    living = [lin for lin in bio.lineages if not lin.extinct]
    habitat = None
    claims = {}
    if isinstance(bio, SpeciesBiosphere):
        all_habitats = demography.habitats(config, env)
        habitat = [all_habitats[lin.species.habit] for lin in cast(list[ModeledSpecies], living)]
        claims = societies.owners(bio)
    food_web = None
    if isinstance(bio, SpeciesBiosphere) and bio.prey_composition is not None:
        food_web = city_nutrition.RegionalFoodWeb(
            bio.prey_composition, cast(list[ModeledSpecies], living), ecology
        )
    if practices:
        for animal in cast(list[ModeledSpecies], living):
            if animal.species.population is not None and animal.species.foraging is None:
                animal.species.foraging = ForagingPractice.empty(n)
    groups = [lin.species.group for lin in cast(list[ModeledSpecies], living)] if ecology else []
    # Grazing cannot remove the trophic fraction. Even maximum mortality is
    # below 1/Myr. Account only for families that could approach extinction.
    survival_floor = exp(-h)
    budgets = [
        ExtinctionBudget()
        if extinctions is not None
        and ordered_sum(lin.biomass) * lin.trophic * survival_floor <= 2e-8 * n
        else None
        for lin in living
    ]
    trace_erosion = 1 - exp(-0.003 * h)
    sorption = 1 - exp(-0.020 * h)
    decay = 1 - exp(-0.09 * h)
    if isinstance(bio, SpeciesBiosphere):
        societies.decay_works(bio, decay, trace_erosion)
    connected = isinstance(bio, ConnectedBiosphere)
    # Model selection fixes which lineage records and ledgers exist. The views
    # share the original list and are only indexed in their corresponding model.
    builders = cast(list[ContributingLineage], living) if connected else []
    feeders = cast(list[FeedingLineage], living) if observed else []
    observed_state = cast(ObservedBiosphere, bio) if observed else None
    communication = observed_state.communication_works[:] if two_uses and observed_state else None
    if two_uses:
        old_knowledge = bio.knowledge[:]
    if connected:
        contacts = [0.0] * n
        _weather_works(cast(ConnectedBiosphere, bio), decay, trace_erosion)
    for i in range(n):
        eroded = bio.trace[i] * trace_erosion
        if exact_geology:
            # R04. Integrate the closed rock/resource pair at this interval's mixing.
            release_rate = 0.016 * config.geological_activity * env.mixing[i]
            total_rate = release_rate + 0.020
            transfer = (
                (release_rate * bio.rock[i] - 0.020 * bio.resource[i])
                * -expm1(-total_rate * h)
                / total_rate
            )
            bio.rock[i] += eroded - transfer
            bio.resource[i] += transfer
        else:
            released = bio.rock[i] * (
                1 - exp(-0.016 * h * config.geological_activity * env.mixing[i])
            )
            buried = bio.resource[i] * sorption
            bio.rock[i] += buried + eroded - released
            bio.resource[i] += released - buried
        bio.trace[i] -= eroded
        stock = bio.resource[i]
        k = bio.knowledge[i]
        works = bio.infrastructure[i]
        processing = works - communication[i] if communication is not None else works
        fix = []
        grazing = []
        survival = []
        accessible = (
            food_web.measure_prey(i)
            if food_web is not None
            else ordered_sum(lin.biomass[i] * (1 - lin.trophic) for lin in living)
        )
        for j, lin in enumerate(living):
            b, t, s = lin.biomass[i], lin.trophic, lin.skill
            endotherm = ecology and groups[j] in ("Birds", "Mammals")
            width = (15 + 20 * s) * (1.5 if endotherm else 1)
            offset = (env.temperature_k[i] - lin.optimum_k) / width
            thermal = max(0.0, 1 - offset * offset)
            wet = habitat[j][i] if habitat is not None else env.wet[i]
            if ecology and groups[j] in ("Plants", "Reptiles"):
                wet = sqrt(wet)
            fit = wet * thermal
            light = env.light[i] / (0.5 + env.light[i])
            capture = (1 + 0.45 * processing / (0.08 + processing)) * light
            fix.append(h * b * 1.8 * fit * (1 - t) * capture * stock / (0.15 + stock))
            grazing_effort = food_web.grazing_effort[j] if food_web is not None else t
            grazing.append(h * b * 2.0 * fit * grazing_effort * accessible / (0.08 + accessible))
            mortality = 0.18 + 0.14 * s * s + 0.10 * t * t + 0.35 * (1 - fit)
            if endotherm:
                mortality += 0.045
            if connected:
                mortality += 0.08 * builders[j].mobility * builders[j].mobility
            survival.append(exp(-h * mortality))
            if (budget := budgets[j]) is not None:
                budget.thermal, budget.mortality = thermal, mortality
        # R05. Allocate each common pool simultaneously in proportion to demand.
        if food_web is not None:
            food_web.share_production(fix)
        requested = ordered_sum(fix)
        fixed = min(stock, requested)
        fix_scale = fixed / requested if requested > 0 else 0.0
        requested_food = ordered_sum(grazing)
        food = min(accessible, requested_food)
        food_scale = food / requested_food if requested_food > 0 else 0.0
        prey_share = food / accessible if accessible > 0 else 0.0
        returned = 0.55 * food
        build = study = support = shared_learning = 0.0
        assimilated_food = 0.0
        for j, lin in enumerate(living):
            b = lin.biomass[i]
            exposure = food_web.prey_fraction(j) if food_web is not None else (1 - lin.trophic)
            remaining = b * (1 - exposure * prey_share)
            loss = remaining * (1 - survival[j])
            primary = fix[j] * fix_scale
            consumed = 0.45 * grazing[j] * food_scale
            if practices:
                species = cast(ModeledSpecies, lin).species
                if species.foraging is not None and species.population is not None:
                    adjustment = species.foraging.food_adjustment(
                        i,
                        species.population[i],
                        primary,
                        consumed,
                        loss + (b - remaining),
                        end_year,
                        variant != "without_foraging",
                        record_practice,
                    )
                    consumed += adjustment
                    returned -= adjustment
            intake = primary + consumed
            if (
                food_web is not None
                and (rates := food_web.living[j].species.food_rates) is not None
            ):
                rates[i], rates[n + i] = primary / h, consumed / h
                rates[2 * n + i] = (loss + (b - remaining)) / h
            if observed:
                feeders[j].primary_intake[i] += primary
                feeders[j].grazing_intake[i] += consumed
                assimilated_food += consumed
            learning = builders[j].learning if connected else lin.skill
            if habitat is not None:
                population = cast(ModeledSpecies, lin).species.population
                if population is not None and (p := population[i]) >= 1:
                    knowledge = learning * learning * p / (p + 10000)
                    if ecology:
                        encounters = min(p / (p + 10000), b / (0.02 + b))
                        knowledge = learning * learning * encounters
                    shared_learning = max(shared_learning, knowledge)
            effort = intake * 0.24 * learning
            if (budget := budgets[j]) is not None:
                cold = env.temperature_k[i] < lin.optimum_k
                wet = habitat[j][i] if habitat is not None else env.wet[i]
                if ecology and groups[j] in ("Plants", "Reptiles"):
                    wet = sqrt(wet)
                budget.add(b - remaining, loss, intake - effort, wet, cold)
                retained = h * b * (1 - 0.24 * learning)
                producer = (
                    retained
                    * 1.8
                    * (1 - lin.trophic)
                    * (1 + 0.45 * processing / (0.08 + processing))
                )
                if food_web is not None and food_web.animals[j]:
                    producer *= food_web.allocated_share[j]
                grazer = (
                    retained
                    * 0.45
                    * 2.0
                    * (food_web.grazing_effort[j] if food_web is not None else lin.trophic)
                )
                budget.assess_growth(
                    producer * (fix_scale if requested > 0 else 1),
                    grazer * (food_scale if requested_food > 0 else 1),
                    env.light[i] / (0.5 + env.light[i]),
                    stock / (0.15 + stock),
                    accessible / (0.08 + accessible),
                    wet,
                    cold,
                )
            construction = effort * k / (0.35 + k)
            if habitat is not None and (
                cast(ModeledSpecies, lin).species.intelligent_year < 0
                or all_habitats["land"][i] <= 0
            ):
                construction = 0.0
            build += 0.60 * construction
            if lin.id in claims and (owner := claims[lin.id][i]) is not None:
                owner.standing[i] += 0.60 * construction
            if connected:
                builders[j].standing_built[i] += 0.60 * construction
            study += effort - construction
            returned += loss + effort - 0.60 * construction
            lin.biomass[i] = remaining - loss + intake - effort
            support += learning * lin.biomass[i]
        # R07. Construction material remains in the structure until it decays.
        rubble = works * decay
        bio.trace[i] += 0.20 * rubble
        bio.resource[i] = stock - fixed + returned + 0.80 * rubble
        bio.infrastructure[i] = works - rubble + build
        if observed_state is not None:
            observed_state.grazing_flux[i] = assimilated_food / h
        if communication is not None and observed_state is not None:
            gradient = max(0.0, max(old_knowledge[j] - k for j in neighbors(config, i)))
            opportunity = gradient / (0.10 + gradient)
            need = 0.15 / (0.15 + stock)
            fraction = opportunity / (opportunity + need)
            observed_state.communication_works[i] = (
                communication[i] * (1 - decay) + fraction * build
            )
        innovation = 0.0 if variant == "no_learning" else 3.0 * study / h + 0.15 * shared_learning
        forgetting = 0.08 / (1 + 3 * support)
        rate = innovation + forgetting
        target = innovation / rate
        bio.knowledge[i] = k + (target - k) * (1 - exp(-h * rate))
        bio.primary_flux[i] = fixed / h
        bio.construction_flux[i] = build / h
        if connected:
            contacts[i] = support / (0.1 + support)

    if (
        connected
        and living
        and variant not in ("no_learning", "no_exchange", "two_uses_no_exchange")
    ):
        copy_knowledge = copy_knowledge_on_sphere if spherical_dispersal else _copy_knowledge
        copy_knowledge(config, cast(ConnectedBiosphere, bio), contacts, h, communication)

    if practices and habitat is not None:
        adjacent = demography.adjacency(config.bands, config.sectors)
        for j, animal in enumerate(cast(list[ModeledSpecies], living)):
            if animal.species.foraging is not None:
                animal.species.foraging.advance(
                    animal, habitat[j], adjacent, dt_years, end_year, variant, record_practice
                )

    # R06. Simultaneous symmetric exchange. Each row has at most four bonds.
    if living:
        bonds = (
            []
            if spherical_dispersal
            else [(i, j) for i in range(n) for j in neighbors(config, i) if i < j]
        )
        for j, lin in enumerate(living):
            mobility = 0.25 + 1.5 * builders[j].mobility if connected else 1.0
            if spherical_dispersal:
                settlement = None
                if (
                    ecology
                    and habitat is not None
                    and groups[j] != "Birds"
                    and cast(ModeledSpecies, lin).species.habit != "any"
                ):
                    settlement = habitat[j]
                disperse_on_sphere(config, lin.biomass, h, mobility, settlement)
            else:
                edge_rate = 0.012 * (n / 24) * mobility
                if linear_dispersal:
                    # Each of at most four edges can withdraw at most one eighth of
                    # the source. Substeps only advance dispersal, keeping the R06 rate.
                    passes = max(1, ceil(8 * edge_rate * h))
                    exchange = edge_rate * h / passes
                else:
                    passes = 1
                    exchange = (1 - exp(-4 * edge_rate * h)) / 4
                for _ in range(passes):
                    old = lin.biomass[:]
                    for i, neighbor in bonds:
                        moved = exchange * (old[i] - old[neighbor])
                        lin.biomass[i] -= moved
                        lin.biomass[neighbor] += moved
            # One unresolved breeding population, measured in planet-area units.
            if ordered_sum(lin.biomass) < 1e-8 * n:
                for i, b in enumerate(lin.biomass):
                    bio.resource[i] += b
                    lin.biomass[i] = 0.0
                lin.extinct = True
                if (budget := budgets[j]) is not None and extinctions is not None:
                    extinctions[lin.id] = budget
            if habitat is not None:
                member = cast(ModeledSpecies, lin)
                before = (
                    ordered_sum(member.species.population or [])
                    if population_losses is not None
                    else 0.0
                )
                cause = demography.advance_population(
                    config, bio, member, env, habitat[j], dt_years, ecology
                )
                if practices and (recent := member.species.foraging) is not None:
                    assert member.species.population is not None
                    for cell, count in enumerate(member.species.population):
                        if count < 1:
                            recent.skill[cell] = 0.0
                        if record_practice and recent.shortage_year[cell] == end_year:
                            recent.shortage_population_after[cell] = count
                if cause and population_losses is not None:
                    population_losses[lin.id] = (cause, before)


def metrics(bio: Biosphere) -> dict[str, float]:
    n = len(bio.resource)
    living = [lin for lin in bio.lineages if not lin.extinct]
    cell_biomass = [ordered_sum(lin.biomass[i] for lin in living) for i in range(n)]
    biomass = ordered_sum(cell_biomass) / n
    lineage_masses = [ordered_sum(lin.biomass) for lin in living]
    consumer = ordered_sum(mass * lin.trophic for mass, lin in zip(lineage_masses, living)) / n
    squared_mass = ordered_sum(mass * mass for mass in lineage_masses)
    total_mass = ordered_sum(lineage_masses)
    effective_diversity = total_mass * total_mass / squared_mass if squared_mass > 0 else 0.0
    material = biomass + ordered_sum(
        ordered_sum(a) / n for a in (bio.resource, bio.rock, bio.infrastructure, bio.trace)
    )
    built = ordered_sum(
        k >= 0.15 and w >= 0.015 and f >= 0.003
        for k, w, f in zip(bio.knowledge, bio.infrastructure, bio.construction_flux)
    )
    return {
        "biomass": biomass,
        "occupied_fraction": ordered_sum(b >= 0.001 for b in cell_biomass) / n,
        "consumer_fraction": consumer / biomass if biomass > 0 else 0.0,
        "diversity": float(len(living)),
        "effective_diversity": effective_diversity,
        "knowledge": ordered_sum(bio.knowledge) / n,
        "infrastructure": ordered_sum(bio.infrastructure) / n,
        "construction_rate": ordered_sum(bio.construction_flux) / n,
        "built_fraction": built / n,
        "trace": ordered_sum(bio.trace) / n,
        "resource": ordered_sum(bio.resource) / n,
        "rock": ordered_sum(bio.rock) / n,
        "material": material,
        "material_error": material - 3.0,
        "primary_rate": ordered_sum(bio.primary_flux) / n,
        "capacity_refusals": float(bio.capacity_refusals),
    }


def culture_metrics(bio: ConnectedBiosphere) -> dict[str, float]:
    """Report trait and construction shares for a displayed frame with cultural histories."""
    builders = cast(list[ContributingLineage], bio.lineages)
    masses = [ordered_sum(lin.biomass) for lin in builders]
    total = ordered_sum(masses)
    contributions = [
        ordered_sum(lin.standing_built) + ordered_sum(lin.buried_built) for lin in builders
    ]
    squares = ordered_sum(x * x for x in contributions)
    return {
        "mobility_mean": ordered_sum(lin.mobility * b for lin, b in zip(builders, masses)) / total
        if total
        else 0.0,
        "learning_mean": ordered_sum(lin.learning * b for lin, b in zip(builders, masses)) / total
        if total
        else 0.0,
        "knowledge_copied": ordered_sum(bio.knowledge_received) / len(bio.resource),
        "builder_effective_diversity": _square(ordered_sum(contributions)) / squares
        if squares
        else 0.0,
    }


def recent_grazing_share(bio: ObservedBiosphere) -> float:
    grazing = ordered_sum(bio.grazing_flux)
    total = grazing + ordered_sum(bio.primary_flux)
    return grazing / total if total else 0.0


def feeding_metrics(bio: ObservedBiosphere) -> dict[str, float]:
    n = len(bio.resource)
    feeders = cast(list[FeedingLineage], bio.lineages)
    primary = ordered_sum(ordered_sum(lin.primary_intake) for lin in feeders)
    grazing = ordered_sum(ordered_sum(lin.grazing_intake) for lin in feeders)
    total = primary + grazing
    return {
        "primary_intake": primary / n,
        "grazing_intake": grazing / n,
        "realized_grazing_share": grazing / total if total else 0.0,
        "recent_grazing_share": recent_grazing_share(bio),
        "communication_works": ordered_sum(bio.communication_works) / n,
        "processing_works": ordered_sum(
            w - c for w, c in zip(bio.infrastructure, bio.communication_works)
        )
        / n,
    }
