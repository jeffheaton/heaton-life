"""Checkpoint invariants, checked on restore without modifying state."""

from __future__ import annotations

from sys import float_info

from .dynamics import (
    TWO_USES,
    Biosphere,
    ConnectedBiosphere,
    ContributingLineage,
    FeedingLineage,
    Lineage,
    ModeledSpecies,
    ObservedBiosphere,
    SpeciesBiosphere,
)
from .physics import PlanetConfig
from .spatial import KNOWLEDGE_SPEED, directional_contacts
from .summation import ordered_sum

# Absolute density tolerances. Pool updates involve subtraction; material_error is
# a planet-wide mean of many floating-point transfers. Neither tolerance adds mass.
POOL_EPSILON = 1e-13
MEAN_MATERIAL_EPSILON = 1e-9


def _finite(value: object) -> bool:
    return (
        type(value) is int or type(value) is float
    ) and -float_info.max <= value <= float_info.max


def _array(
    name: str,
    values: list[float],
    size: int,
    minimum: float = -POOL_EPSILON,
    maximum: float = float_info.max,
) -> None:
    if not isinstance(values, list) or len(values) != size:
        raise ValueError(f"checkpoint {name} must have one value per region")
    if any(not _finite(x) or not minimum <= x <= maximum for x in values):
        raise ValueError(f"invalid checkpoint {name} value")


def validate_snapshot_state(
    config: PlanetConfig,
    bio: Biosphere,
    anchor_year: int,
    lineage_cap: int = 0,
    variant: str = "baseline",
    *,
    spherical_contacts: bool = False,
    practices: bool = False,
) -> None:
    """Validate persistent regional state at the last accepted numerical boundary."""
    n = config.bands * config.sectors
    if not isinstance(bio, Biosphere) or not isinstance(bio.lineages, list):
        raise ValueError("checkpoint requires a biosphere and lineage list")  # noqa: TRY004 - invalid checkpoint data
    if type(bio.capacity_refusals) is not int or not 0 <= bio.capacity_refusals <= 2**63 - 1:
        raise ValueError("invalid checkpoint capacity refusal count")
    material = 0.0
    for name in ("resource", "rock", "infrastructure", "trace"):
        values = getattr(bio, name)
        _array(name, values, n)
        material += ordered_sum(values) / n
    _array("knowledge", bio.knowledge, n, maximum=1 + POOL_EPSILON)
    _array("primary_flux", bio.primary_flux, n)
    _array("construction_flux", bio.construction_flux, n)

    connected = isinstance(bio, ConnectedBiosphere)
    observed = isinstance(bio, ObservedBiosphere)
    if isinstance(bio, ObservedBiosphere):
        _array("grazing flux", bio.grazing_flux, n, minimum=0)
        _array("communication works", bio.communication_works, n, minimum=0)
        if any(c > w + POOL_EPSILON for c, w in zip(bio.communication_works, bio.infrastructure)):
            raise ValueError("checkpoint communication works exceed total works")
        if variant not in TWO_USES and any(bio.communication_works):
            raise ValueError("checkpoint communication works require the two-use construction rule")
    if isinstance(bio, ConnectedBiosphere):
        # Contact and positive knowledge difference are each at most one.
        elapsed = anchor_year / 1_000_000 * (2 if variant in TWO_USES else 1)

        def limit(rate: float) -> float:
            total = rate * elapsed
            return total + 1e-9 * max(1.0, total) if anchor_year else 0.0

        if spherical_contacts:
            _array("directional knowledge receipts", bio.knowledge_received, 4 * n, minimum=0)
            for i, _, slot, inverse_distance in directional_contacts(config.bands, config.sectors):
                if bio.knowledge_received[4 * i + slot] > limit(KNOWLEDGE_SPEED * inverse_distance):
                    raise ValueError(
                        "checkpoint directional knowledge receipts exceed physical contact rate"
                    )
        else:
            _array(
                "directional knowledge receipts",
                bio.knowledge_received,
                4 * n,
                minimum=0,
                maximum=limit(0.02 * (n / 24)),
            )
        if variant in ("no_exchange", "two_uses_no_exchange") and any(bio.knowledge_received):
            raise ValueError("checkpoint records knowledge copied with exchange disabled")
        for col in range(config.sectors):
            south = 4 * col + 2
            north = 4 * (n - config.sectors + col) + 3
            if bio.knowledge_received[south] or bio.knowledge_received[north]:
                raise ValueError("checkpoint records knowledge copied across a closed polar face")
        standing = [0.0] * n
        buried = [0.0] * n
    alive = 0
    previous_birth = 0
    for index, lin in enumerate(bio.lineages, start=1):
        if not isinstance(lin, Lineage) or type(lin.id) is not int or lin.id != index:
            raise ValueError("checkpoint lineage IDs must be consecutive in birth order")
        if type(lin.parent_id) is not int or not 0 <= lin.parent_id < lin.id:
            raise ValueError("checkpoint lineage must reference an earlier parent or zero")
        if type(lin.birth_year) is not int or not previous_birth <= lin.birth_year <= anchor_year:
            raise ValueError("invalid checkpoint lineage birth year")
        previous_birth = lin.birth_year
        if type(lin.birth_cell) is not int or not 0 <= lin.birth_cell < n:
            raise ValueError("invalid checkpoint lineage birth region")
        if type(lin.extinct) is not bool or not _finite(lin.optimum_k):
            raise ValueError("invalid checkpoint lineage metadata")
        if any(not _finite(x) or not 0 <= x <= 1 for x in (lin.skill, lin.trophic)):
            raise ValueError("invalid checkpoint lineage trait")
        if connected:
            if not isinstance(lin, ContributingLineage) or any(
                not _finite(x) or not 0 <= x <= 1 for x in (lin.mobility, lin.learning)
            ):
                raise ValueError("invalid checkpoint mobility or learning trait")
            _array("standing construction by builder", lin.standing_built, n, minimum=0)
            _array("buried construction by builder", lin.buried_built, n, minimum=0)
            for i in range(n):
                standing[i] += lin.standing_built[i]
                buried[i] += lin.buried_built[i]
        if observed:
            if not isinstance(lin, FeedingLineage):
                raise ValueError("checkpoint lineage requires feeding observations")
            _array("primary intake", lin.primary_intake, n, minimum=0)
            _array("grazing intake", lin.grazing_intake, n, minimum=0)
        # The radius expands at most 12 K per mutation; descendants have no
        # universal Earth-temperature bound. A founder only samples 285..313 K.
        if lin.parent_id:
            parent = bio.lineages[lin.parent_id - 1]
            if abs(lin.optimum_k - parent.optimum_k) > 12 + POOL_EPSILON:
                raise ValueError("checkpoint optimum exceeds the inherited mutation range")
        elif not 285 <= lin.optimum_k <= 313:
            raise ValueError("checkpoint founder optimum outside the origin range")
        # Living biomass supplies cover and every dispersal edge. A negative
        # density cannot be passed on to the strictly bounded R02 cover interface.
        _array("biomass", lin.biomass, n, minimum=0)
        total = ordered_sum(lin.biomass)
        if (total == 0) != lin.extinct:
            raise ValueError("checkpoint extinction status disagrees with biomass")
        alive += not lin.extinct
        material += total / n
    if lineage_cap and alive > lineage_cap:
        raise ValueError("checkpoint exceeds simultaneous lineage capacity")
    if connected:
        for regional, attributed in ((bio.infrastructure, standing), (bio.trace, buried)):
            if any(abs(a - b) > 1e-9 for a, b in zip(regional, attributed)):
                raise ValueError("checkpoint builder contributions do not sum to regional material")
    if isinstance(bio, SpeciesBiosphere):
        validate_species_state(bio, config, anchor_year, practices)
    if abs(material - 3.0) > MEAN_MATERIAL_EPSILON:
        raise ValueError("checkpoint mean material is inconsistent with the closed inventory")


def validate_species_state(
    bio: SpeciesBiosphere, config: PlanetConfig, year: int, practices: bool,
) -> None:
    from .city_nutrition import eligible_partner
    from .demography import ANIMAL_SCALE, GROUPS, adjacency

    n = config.bands * config.sectors

    def integer(v: object, low: int, high: int) -> bool:
        return type(v) is int and low <= v <= high

    nutrition = bio.prey_composition is not None
    if bio.prey_composition is not None:
        _array("local prey", bio.prey_composition, n * len(GROUPS), minimum=0)

    for lin in bio.lineages:
        if not isinstance(lin, ModeledSpecies):
            raise ValueError("missing species identity")  # noqa: TRY004 - invalid checkpoint data
        s = lin.species
        if (
            not isinstance(s.name, str)
            or not s.name.strip()
            or s.group not in GROUPS
            or s.habit not in ("land", "marine", "shore", "any")
            or any(
                not _finite(v) or v < 0
                for v in (s.capacity_scale, s.births, s.deaths, s.migrants, s.divergence)
            )
            or any(
                not integer(v, -1, year)
                for v in (s.learning_since, s.society_since, s.intelligent_year)
            )
        ):
            raise ValueError("invalid species record")
        if s.group in ANIMAL_SCALE:
            if s.population is None or s.capacity_scale <= 0:
                raise ValueError("missing regional animal populations")
            _array("species population", s.population, n, minimum=0)
            if lin.extinct and any(s.population):
                raise ValueError("extinct species retains inhabitants")
        elif s.population is not None or s.capacity_scale != 0:
            raise ValueError("unexpected headcount for a biomass-only species")
        if s.regional_capacity_scale is not None:
            if s.population is None:
                raise ValueError("regional carrying capacities require a population")
            _array("surveyed carrying capacities", s.regional_capacity_scale, n, minimum=0)
        if nutrition and s.population is not None:
            if s.food_rates is None:
                raise ValueError("missing local food budget")
            _array("local food budget", s.food_rates, n * 3, minimum=0)
        elif s.food_rates is not None:
            raise ValueError("unexpected food budget")
        if (practice := s.foraging) is not None:
            if not practices or s.population is None:
                raise ValueError("unexpected regional foraging practice")
            _array("foraging skill", practice.skill, n, minimum=0, maximum=1)
            _array("unaided food ratio", practice.unaided_ratio, n, minimum=0, maximum=1)
            _array("aided food ratio", practice.aided_ratio, n, minimum=0, maximum=1 + 1e-12)
            _array("population before shortage", practice.shortage_population_before, n, minimum=0)
            _array("population after shortage", practice.shortage_population_after, n, minimum=0)
            for values, maximum in ((practice.learned_year, year), (practice.shortage_year, year),
                                    (practice.source_cell, n - 1)):
                if not isinstance(values, list) or len(values) != n or any(
                    not integer(value, -1, maximum) for value in values
                ):
                    raise ValueError("invalid regional foraging history")
            adjacent = adjacency(config.bands, config.sectors)
            for i, learned in enumerate(practice.learned_year):
                source = practice.source_cell[i]
                shortage = practice.shortage_year[i]
                unaided, aided = practice.unaided_ratio[i], practice.aided_ratio[i]
                before, after = practice.shortage_population_before[i], practice.shortage_population_after[i]
                if (
                    (s.population[i] < 1 and practice.skill[i] > 0)
                    or (learned == -1 and (practice.skill[i] >= 0.5 or source != -1))
                    or (learned >= 0 and learned < lin.birth_year)
                    or (source != -1 and (source not in adjacent[i]
                        or not 0 <= practice.learned_year[source] < learned))
                    or (shortage == -1 and (unaided != 0 or aided != 0 or before != 0 or after != 0))
                    or (shortage >= 0 and (shortage < lin.birth_year or before < 1 or aided + 1e-12 < unaided))
                ):
                    raise ValueError("inconsistent regional foraging history")
        if s.food_partner is not None:
            if not nutrition or s.population is None or not integer(s.food_partner, 1, len(bio.lineages)):
                raise ValueError("invalid microbial food partner")
            partner = bio.lineages[s.food_partner - 1]
            if not isinstance(partner, ModeledSpecies) or not eligible_partner(partner, allow_extinct=True):
                raise ValueError("invalid microbial food partner")
        if (s.intelligent_year < 0 and s.intelligent_cell != -1) or (
            s.intelligent_year >= 0
            and (
                s.intelligent_year < lin.birth_year
                or s.population is None
                or not integer(s.intelligent_cell, 0, n - 1)
            )
        ):
            raise ValueError("inconsistent intelligence history")

    from .demography import valid_survey_capabilities

    stages = ("building", "established", "advanced")
    claims: set[tuple[int, int]] = set()
    standing, buried = [0.0] * n, [0.0] * n
    for index, civ in enumerate(bio.civilizations, 1):
        if (
            not integer(civ.id, index, index)
            or civ.surveyed_capabilities is not None and not valid_survey_capabilities(civ.surveyed_capabilities)
            or not integer(civ.founder_species, 1, len(bio.lineages))
            or not isinstance(civ.name, str)
            or not civ.name.strip()
            or not integer(civ.home_cell, 0, n - 1)
            or not integer(civ.founding_year, 0, year)
            or civ.peak_stage not in stages
            or any(
                not integer(v, -1, year)
                for v in (civ.advanced_year, civ.collapse_year, civ.stressed_since)
            )
            or (civ.stage != "collapsed" if civ.collapse_year >= 0 else civ.stage not in stages)
            or civ.founder_species not in civ.member_species
            or any(not integer(v, 1, len(bio.lineages)) for v in civ.member_species)
            or len(set(civ.member_species)) != len(civ.member_species)
            or any(not integer(i, 0, n - 1) for i in civ.territory)
            or len(set(civ.territory)) != len(civ.territory)
        ):
            raise ValueError("invalid civilization history")
        if getattr(bio, "prey_composition", None) is not None:
            observed = civ.food_observed_years
            durations = civ.food_surplus_years
            last = civ.collapse_year if civ.collapse_year >= 0 else year
            if (
                observed is None or not integer(observed, 0, last - civ.founding_year)
                or not isinstance(durations, list) or len(durations) != n
                or any(not integer(value, 0, observed) for value in durations)
            ):
                raise ValueError("invalid city food observation history")
            territory = set(civ.territory)
            if any(value and i not in territory for i, value in enumerate(durations)):
                raise ValueError("food surplus recorded outside society territory")
        elif civ.food_observed_years is not None or civ.food_surplus_years is not None:
            raise ValueError("city food observations require a food history")
        _array("standing works of civilization", civ.standing, n, minimum=0)
        _array("buried works of civilization", civ.buried, n, minimum=0)
        founder = bio.lineages[civ.founder_species - 1]
        if (
            not isinstance(founder, ModeledSpecies)
            or not 0 <= founder.species.intelligent_year <= civ.founding_year
            or civ.home_cell not in civ.territory
            or (
                civ.advanced_year >= 0
                and (civ.advanced_year < civ.founding_year or civ.peak_stage != "advanced")
            )
            or (civ.advanced_year < 0 and (civ.stage == "advanced" or civ.peak_stage == "advanced"))
            or (
                civ.collapse_year >= 0
                and civ.collapse_year < max(civ.founding_year, civ.advanced_year)
            )
        ):
            raise ValueError("inconsistent civilization chronology or territory")
        for member in civ.member_species:
            resident = bio.lineages[member - 1]
            if not isinstance(resident, ModeledSpecies) or resident.species.intelligent_year < 0:
                raise ValueError("society members must have attained intelligence")
            if civ.collapse_year < 0:
                for i in civ.territory:
                    if (member, i) in claims:
                        raise ValueError("regional inhabitants belong to two active societies")
                    claims.add((member, i))
        for i in range(n):
            standing[i] += civ.standing[i]
            buried[i] += civ.buried[i]
    if any(s > total + 1e-9 for s, total in zip(standing, bio.infrastructure, strict=True)) or any(
        s > total + 1e-9 for s, total in zip(buried, bio.trace, strict=True)
    ):
        raise ValueError("attributed society structures exceed regional material")
