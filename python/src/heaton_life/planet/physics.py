"""Annual surface diagnostics on an equal-area terrestrial mesh (rules R01–R02)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import TypedDict

from heaton_life.core import detmath

from .summation import ordered_sum
from .terrain import CONTINENTAL_PROFILE, DRIFT_PROFILES, RIFT_PROFILE, continental_relief

MAX_AGE = 10_000_000_000
EARTH_RADIUS_KM = 6371.0
AU_KM = 149_597_870.7
GM_EARTH = 398_600.435507  # km³/s²
GM_MOON = 4902.800118
GM_SUN = 132_712_440_041.27942
SIGMA = 5.670374419e-8
INNER_RADIUS = 2.9
REFERENCE_MOON_RADIUS = 384_400.0 / EARTH_RADIUS_KM


@dataclass
class MoonConfig:
    moon_id: str = "Luna"
    origin: str = "formation"
    arrival_year: int = 0
    mass_lunar: float = 1.0
    orbit_radii: float = REFERENCE_MOON_RADIUS
    drift_radii_per_myr: float = 0.0


class SurveyedCivicPopulation(TypedDict):
    """Residents outside their settlement's governing civilization."""

    region: int
    society: int
    individuals: int


@dataclass
class SpeciesTemplate:
    """Starting observations for one modeled species in a regional opening."""

    name: str
    group: str
    stock: str
    habit: str = "any"
    weight: float = 1
    individuals: float | None = None
    intelligent: bool = False
    society: str | None = None
    society_capabilities: list[str] | None = None
    regional_individuals: list[float] | None = None
    opening_distribution: str | None = None
    society_names: list[str] | None = None
    regional_societies: list[int] | None = None
    regional_society_populations: list[SurveyedCivicPopulation] | None = None


def _validate_civic_counts(t: SpeciesTemplate) -> None:
    if (
        not isinstance(t.regional_society_populations, list)
        or t.regional_individuals is None
        or t.regional_societies is None
        or t.society_names is None
    ):
        raise ValueError("surveyed civic counts need regional populations and affiliations")
    used: set[tuple[int, int]] = set()
    remaining: dict[int, int] = {}
    for row in t.regional_society_populations:
        if not isinstance(row, dict) or set(row) != {"region", "society", "individuals"}:
            raise ValueError("invalid regional civic count")
        i, tag, count = row["region"], row["society"], row["individuals"]
        if (
            any(type(v) is not int for v in (i, tag, count))
            or not 0 <= i < len(t.regional_societies)
            or not 1 <= tag <= len(t.society_names)
            or t.regional_societies[i] in (0, tag)
            or count <= 0
            or (i, tag) in used
        ):
            raise ValueError("invalid regional civic count")
        surveyed = t.regional_individuals[i]
        if (
            surveyed != int(surveyed)
            or surveyed >= 2**63
            or count >= remaining.get(i, int(surveyed))
        ):
            raise ValueError("invalid regional civic population total")
        used.add((i, tag))
        remaining[i] = remaining.get(i, int(surveyed)) - count


@dataclass
class RegionalOpening:
    """A dated observation of the surface and the communities living on it."""

    age_years: int
    elevation_km: list[float]
    biosphere_duration_years: int = 0
    greenhouse_k: float = 33
    producer_biomass: list[float] | None = None
    consumer_biomass: list[float] | None = None
    settlement_density: list[float] | None = None
    species: list[SpeciesTemplate] | None = None
    calendar_year: int | None = None
    buried_works: list[float] | None = None
    standing_ruins: list[float] | None = None
    regional_temperature_k: list[float] | None = None
    atmospheric_co2_ppm: float | None = None


@dataclass
class PlanetConfig:
    seed: int = 1
    terrain_seed: int = 1
    bands: int = 3
    sectors: int = 6
    stellar_mass_solar: float = 1.0
    stellar_luminosity_solar: float = 1.0
    orbit_au: float = 1.0
    geological_activity: float = 1.0
    water_inventory: float = 1.0
    formation_heat_k: float = 0.0
    moons: list[MoonConfig] = field(default_factory=list)
    terrain_profile: str | None = None
    opening: RegionalOpening | None = None
    mass_earth: float = 1.0
    water_reserve_years: float = 3.0
    water_delivery_spread: float = 1.55
    plate_reference_water_km: float | None = None


@dataclass
class MoonState:
    moon_id: str
    orbit_radii: float
    sidereal_days: float
    synodic_days: float
    spring_neap_days: float
    tide_lunar: float


@dataclass
class Environment:
    temperature_k: list[float]
    wet: list[float]
    light: list[float]
    mixing: list[float]
    elevation_km: list[float]
    water_depth_km: list[float]
    ice_fraction: list[float]
    vapor_fraction: list[float]
    planet_period_days: float
    moons: list[MoonState]
    land_water_film_km: float = 0.0

    def freezable_water_depth_km(self, region: int) -> float:
        """Water available to freeze on land or in the local ocean column."""
        depth = self.water_depth_km[region]
        return depth if depth > 0 else self.land_water_film_km


def _bounded(name: str, value: object, low: float, high: float, integer: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")  # noqa: TRY004 - the public configuration validator raises ValueError
    if integer and not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if not low <= value <= high:
        raise ValueError(f"{name} must lie in [{low}, {high}]")


def _outer_radius(config: PlanetConfig) -> float:
    hill_km = (
        config.orbit_au
        * AU_KM
        * detmath.pow(GM_EARTH / (3 * GM_SUN * config.stellar_mass_solar), 1 / 3)
    )
    return 0.49 * hill_km / EARTH_RADIUS_KM


def validate(config: PlanetConfig) -> None:
    """Validate a model input before initializing an engine or applying a control."""
    for name in ("seed", "terrain_seed"):
        _bounded(name, getattr(config, name), 0, 2**31 - 1, integer=True)
    opening = config.opening
    _bounded("bands", config.bands, 2, 64 if opening else 32, integer=True)
    _bounded("sectors", config.sectors, 3, 128 if opening else 64, integer=True)
    if opening is not None:
        if not isinstance(opening, RegionalOpening) or config.terrain_profile is not None:
            raise ValueError("choose either surveyed elevations or procedural terrain")
        _bounded("age_years", opening.age_years, 0, MAX_AGE, integer=True)
        _bounded(
            "biosphere_duration_years",
            opening.biosphere_duration_years,
            0,
            opening.age_years,
            integer=True,
        )
        _bounded("greenhouse_k", opening.greenhouse_k, 0, 100)
        if opening.atmospheric_co2_ppm is not None:
            _bounded("atmospheric_co2_ppm", opening.atmospheric_co2_ppm, 1, 1_000_000)
        if opening.calendar_year is not None:
            _bounded("calendar_year", opening.calendar_year, -(2**31), 2**31 - 1, integer=True)
        if opening.species is not None:
            from .demography import ANIMAL_SCALE, GROUPS, valid_survey_capabilities

            if not isinstance(opening.species, list):
                raise ValueError("opening species must be an array")
            for t in opening.species:
                if (
                    not isinstance(t, SpeciesTemplate)
                    or not isinstance(t.name, str)
                    or not t.name.strip()
                    or t.group not in GROUPS
                    or t.stock not in ("producer", "consumer", "settlement")
                    or t.opening_distribution not in (None, "settled_land")
                    or t.society_capabilities is not None
                    and (
                        (t.society is None and t.society_names is None)
                        or not valid_survey_capabilities(t.society_capabilities)
                    )
                    or t.regional_individuals is not None
                    and (
                        not isinstance(t.regional_individuals, list)
                        or len(t.regional_individuals) != config.bands * config.sectors
                        or any(
                            type(x) not in (int, float) or not math.isfinite(x) or x < 0
                            for x in t.regional_individuals
                        )
                        or type(t.individuals) not in (int, float)
                        or abs(ordered_sum(t.regional_individuals) - t.individuals) > 0.001
                    )
                    or t.habit not in ("any", "land", "shore", "marine")
                    or type(t.weight) not in (int, float)
                    or not math.isfinite(t.weight)
                    or t.weight <= 0
                    or type(t.intelligent) is not bool
                    or t.intelligent
                    and t.group not in ANIMAL_SCALE
                    or t.society is not None
                    and (
                        not t.intelligent or not isinstance(t.society, str) or not t.society.strip()
                    )
                    or t.individuals is not None
                    and (
                        t.group not in ANIMAL_SCALE
                        or type(t.individuals) not in (int, float)
                        or not math.isfinite(t.individuals)
                        or t.individuals <= 0
                    )
                ):
                    raise ValueError("invalid regional species template")
                if t.society_names is not None or t.regional_societies is not None:
                    names, members = t.society_names, t.regional_societies
                    if (
                        not t.intelligent
                        or t.stock != "settlement"
                        or not isinstance(names, list)
                        or not names
                        or any(not isinstance(name, str) or not name.strip() for name in names)
                        or len(set(names)) != len(names)
                        or not isinstance(members, list)
                        or len(members) != config.bands * config.sectors
                        or any(
                            type(tag) is not int or not 0 <= tag <= len(names) for tag in members
                        )
                    ):
                        raise ValueError("invalid regional civilization affiliations")
                if t.regional_society_populations is not None:
                    _validate_civic_counts(t)
            if len({(t.group, t.name) for t in opening.species}) != len(opening.species):
                raise ValueError("each opening species requires a distinct name within its group")
        for name in (
            "elevation_km",
            "producer_biomass",
            "consumer_biomass",
            "settlement_density",
            "buried_works",
            "standing_ruins",
            "regional_temperature_k",
        ):
            values = getattr(opening, name)
            if values is None and name != "elevation_km":
                continue
            if not isinstance(values, list) or len(values) != config.bands * config.sectors:
                raise ValueError(f"{name} requires one value per region")
            field_min, field_max = (-20, 20) if name == "elevation_km" else (0, 1)
            if name == "regional_temperature_k":
                field_max = 10_000
            elif name in ("buried_works", "standing_ruins"):
                field_max = 1.7976931348623157e308
            for v in values:
                _bounded(name, v, field_min, field_max)
    if config.terrain_profile not in (None, CONTINENTAL_PROFILE, RIFT_PROFILE, *DRIFT_PROFILES):
        raise ValueError(f"unknown terrain profile {config.terrain_profile!r}")
    if config.terrain_profile in DRIFT_PROFILES and config.sectors < 8:
        raise ValueError("plate drift requires at least eight longitude sectors")
    if config.terrain_profile == RIFT_PROFILE and (config.sectors < 8 or config.sectors % 2):
        raise ValueError("the seaway profile requires an even grid with at least eight sectors")
    for name, low, high in (
        ("mass_earth", 0.00001, 10),
        ("stellar_mass_solar", 0.1, 3),
        ("stellar_luminosity_solar", 0.01, 8),
        ("orbit_au", 0.2, 5),
        ("geological_activity", 0, 4),
        ("water_inventory", 0, 10),
        ("water_reserve_years", 0, 10),
        ("water_delivery_spread", 0, 1.55),
        ("formation_heat_k", 0, 1000),
    ):
        _bounded(name, getattr(config, name), low, high)
    if config.plate_reference_water_km is not None:
        _bounded("plate_reference_water_km", config.plate_reference_water_km, 0, 10)
    if not isinstance(config.moons, list):
        raise ValueError("moons must be a list")  # noqa: TRY004 - persist the existing validation contract
    seen = set()
    outer = _outer_radius(config)
    for moon in config.moons:
        if not isinstance(moon, MoonConfig):
            raise ValueError("each moon must be a MoonConfig")  # noqa: TRY004 - persist the existing validation contract
        if not isinstance(moon.moon_id, str) or not moon.moon_id.strip() or moon.moon_id in seen:
            raise ValueError("moon_id must be nonempty and unique")
        seen.add(moon.moon_id)
        if moon.origin not in ("formation", "capture"):
            raise ValueError("moon origin must be formation or capture")
        _bounded("arrival_year", moon.arrival_year, 0, MAX_AGE, integer=True)
        _bounded("mass_lunar", moon.mass_lunar, 0.000001, 5)
        _bounded("drift_radii_per_myr", moon.drift_radii_per_myr, -20, 20)
        _bounded("orbit_radii", moon.orbit_radii, INNER_RADIUS, outer)
        if not INNER_RADIUS < moon.orbit_radii < outer:
            raise ValueError("a moon must arrive inside the supported orbital interval")


def neighbors(config: PlanetConfig, i: int) -> list[int]:
    """Index order west, east, south if present, north if present."""
    row, col = divmod(i, config.sectors)
    start = row * config.sectors
    sites = [start + (col - 1) % config.sectors, start + (col + 1) % config.sectors]
    if row:
        sites.append(i - config.sectors)
    if row + 1 < config.bands:
        sites.append(i + config.sectors)
    return sites


def _loss(config: PlanetConfig, moon: MoonConfig) -> tuple[int, str, str] | None:
    speed = moon.drift_radii_per_myr
    if speed == 0:
        return None
    boundary = INNER_RADIUS if speed < 0 else _outer_radius(config)
    # Compare the required travel with the available time before dividing.
    # Tiny nonzero speeds may put the physical crossing outside float/integer range.
    travel = moon.orbit_radii * (detmath.pow(boundary / moon.orbit_radii, 6.5) - 1) / 6.5
    if abs(travel) > abs(speed) * ((MAX_AGE - moon.arrival_year) / 1e6):
        return None
    lifetime_years = max(1, math.ceil(travel / speed * 1e6))
    kind = "moon_disrupted" if speed < 0 else "moon_escaped"
    return moon.arrival_year + lifetime_years, kind, moon.moon_id


def moon_events(config: PlanetConfig) -> list[tuple[int, str, str]]:
    """Deterministic lifecycle boundaries since planet formation, including age zero."""
    events = []
    for moon in config.moons:
        kind = "moon_formed" if moon.origin == "formation" else "moon_captured"
        events.append((moon.arrival_year, kind, moon.moon_id))
        loss = _loss(config, moon)
        if loss is not None:
            events.append(loss)
    return sorted(events)


def _period_days(distance_km: float, gm: float) -> float:
    return 2 * math.pi * math.sqrt(detmath.pow(distance_km, 3) / gm) / 86400


def _satellites(config: PlanetConfig, age: int, planet_period: float) -> list[MoonState]:
    bodies = []
    for moon in config.moons:
        if age < moon.arrival_year:
            continue
        loss = _loss(config, moon)
        if loss is not None and age >= loss[0]:
            continue
        elapsed_myr = (age - moon.arrival_year) / 1e6
        ratio = 1 + 6.5 * moon.drift_radii_per_myr * elapsed_myr / moon.orbit_radii
        radius = moon.orbit_radii * detmath.pow(ratio, 1 / 6.5)
        sidereal = _period_days(radius * EARTH_RADIUS_KM, GM_EARTH + moon.mass_lunar * GM_MOON)
        synodic = 1 / (1 / sidereal - 1 / planet_period)
        tide = moon.mass_lunar * detmath.pow(REFERENCE_MOON_RADIUS / radius, 3)
        bodies.append(MoonState(moon.moon_id, radius, sidereal, synodic, synodic / 2, tide))
    return bodies


@lru_cache(maxsize=64)
def _geometry(
    bands: int,
    sectors: int,
    seed: int,
    profile: str | None,
    surveyed: tuple[float, ...] | None = None,
) -> tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...]]:
    # Start with the classic long-wavelength surface at each region center.
    if surveyed is not None:
        mean_p2 = -0.5 / (bands * bands)
        rows = [(2 * row + 1) / bands - 1 for row in range(bands)]
        surveyed_weights = tuple(
            1 - 0.42 * ((3 * y * y - 1) / 2 - mean_p2) for y in rows for _ in range(sectors)
        )
        return surveyed, surveyed_weights, tuple(sorted(surveyed))
    phase = 2 * math.pi * ((seed * 2654435761 % 2**32) / 2**32)
    heights, weights = [], []
    mean_p2 = -0.5 / (bands * bands)
    for row in range(bands):
        y = (2 * row + 1) / bands - 1  # sin(latitude)
        ring = math.sqrt(1 - y * y)
        for col in range(sectors):
            lon = 2 * math.pi * (col + 0.5) / sectors
            z = (
                1.6 * ring * detmath.cos(lon + phase)
                + 0.9 * ring * ring * detmath.sin(2 * lon - phase)
                + 1.1 * y * ring * detmath.cos(lon - 2 * phase)
                + 0.8 * (3 * y * y - 1)
            )
            heights.append(z)
            weights.append(1 - 0.42 * ((3 * y * y - 1) / 2 - mean_p2))
    if profile in (CONTINENTAL_PROFILE, RIFT_PROFILE, *DRIFT_PROFILES):
        heights = continental_relief(heights, bands, sectors, seed)
    elif profile is not None:
        raise ValueError(f"unknown terrain profile {profile!r}")
    return tuple(heights), tuple(weights), tuple(sorted(heights))


def _surface_film_km(inventory: float) -> float:
    return min(0.005, 0.10 * inventory)


@lru_cache(maxsize=64)
def _terrain(
    bands: int,
    sectors: int,
    seed: int,
    inventory: float,
    profile: str | None = None,
    surveyed: tuple[float, ...] | None = None,
) -> tuple[tuple[float, ...], tuple[float, ...], float, tuple[float, ...]]:
    heights, weights, ordered = _geometry(bands, sectors, seed, profile, surveyed)
    # Retain an equal shallow mobile water store across the terrain. Pool the rest.
    film = _surface_film_km(inventory)
    remaining = (inventory - film) * len(heights)
    level = ordered[0]
    for count, next_height in enumerate(ordered[1:], 1):
        needed = count * (next_height - level)
        if remaining <= needed:
            level += remaining / count
            break
        remaining -= needed
        level = next_height
    else:
        level += remaining / len(heights)
    depths = [film + max(0.0, level - h) for h in heights]
    return heights, weights, level, tuple(depths)


def _sample_orbit(config: PlanetConfig, age_years: int) -> tuple[float, list[MoonState], float]:
    planet_period = _period_days(
        config.orbit_au * AU_KM, GM_SUN * config.stellar_mass_solar + GM_EARTH
    )
    moons = _satellites(config, age_years, planet_period)
    solar_tide = (
        GM_SUN
        / GM_MOON
        * config.stellar_mass_solar
        * detmath.pow(384_400 / (config.orbit_au * AU_KM), 3)
    )
    tide = solar_tide + ordered_sum(m.tide_lunar for m in moons)
    return planet_period, moons, tide


def forcing(
    config: PlanetConfig,
    absolute_age_years: int,
    cover: Sequence[float],
    *,
    formation_water_inventory: float | None = None,
    co2_warming_k: float = 0.0,
) -> Environment:
    """Diagnostic annual climate at an absolute age, with immutable cached geometry."""
    _bounded("age", absolute_age_years, 0, MAX_AGE)
    surveyed = tuple(config.opening.elevation_km) if config.opening else None
    heights, weights, sea, depths = _terrain(
        config.bands,
        config.sectors,
        config.terrain_seed,
        config.water_inventory,
        config.terrain_profile,
        surveyed,
    )
    thermal_reference = sea
    if (
        formation_water_inventory is not None
        and formation_water_inventory != config.water_inventory
    ):
        thermal_reference = _terrain(
            config.bands,
            config.sectors,
            config.terrain_seed,
            formation_water_inventory,
            config.terrain_profile,
            surveyed,
        )[2]
    if len(cover) != len(heights) or any(not 0 <= c <= 1 for c in cover):
        raise ValueError("cover requires one fraction in [0, 1] per region")
    planet_period, moons, tide = _sample_orbit(config, absolute_age_years)
    stellar = config.stellar_luminosity_solar / (config.orbit_au * config.orbit_au)
    light = [stellar * w for w in weights]
    absorbed = [(1361 / 4) * q * (0.70 + 0.09 * c) for q, c in zip(light, cover)]
    mean_q = ordered_sum(absorbed) / len(absorbed)
    formation_heat = config.formation_heat_k * detmath.exp(-absolute_age_years / 8e6)
    temperature, wet, mixing, ice, vapor = [], [], [], [], []
    for h, d, q in zip(heights, depths, absorbed):
        t = (
            detmath.pow((0.55 * q + 0.45 * mean_q) / SIGMA, 0.25)
            + (config.opening.greenhouse_k if config.opening else 33)
            + co2_warming_k
            + formation_heat
            - 5.5 * max(0, h - thermal_reference)
        )
        frozen = min(1.0, max(0.0, (279 - t) / 12))
        steam = min(1.0, max(0.0, (t - 367) / 12))
        access = d / (0.02 + d) * (1 - frozen - steam)
        temperature.append(t)
        ice.append(frozen)
        vapor.append(steam)
        wet.append(access)
        mixing.append(1 + access * (tide / (1 + tide)) / (1 + abs(h - sea) / 0.65))
    return Environment(
        temperature,
        wet,
        light,
        mixing,
        list(heights),
        list(depths),
        ice,
        vapor,
        planet_period,
        moons,
    )
