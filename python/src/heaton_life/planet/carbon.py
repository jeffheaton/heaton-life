"""Planetwide atmospheric carbon feedback, with time measured in millions of years."""

from __future__ import annotations

from heaton_life.core.detmath import exp, log, pow

from .physics import Environment, PlanetConfig

REFERENCE_PPM = 280.0
REFERENCE_FLUX = 420.0
REFERENCE_WEATHERING = 0.2247650908452794
MIN_PPM = 1.0
MAX_PPM = 1_000_000.0


def warming(concentration: float | None) -> float:
    """Additional greenhouse warming since carbon observations began."""
    return 0.0 if concentration is None else 4.0 * log(concentration / REFERENCE_PPM) / log(2.0)


def liquid_runoff(kelvin: float, vapor: float) -> float:
    return max(0.0, min(1.0, (kelvin - 273.15) / 15)) * (1 - vapor)


def rock_reaction(kelvin: float, runoff: float) -> float:
    return runoff * exp(max(-3.0, min(1.5, (kelvin - 288) / 20)))


def wet_rock_sink(
    ppm: float,
    land: float,
    evaporating: float,
    land_reaction: float,
    sea_reaction: float,
    water_km: float,
) -> float:
    # One unit of evaporating ocean supplies rain to at most half a unit of land.
    rain = min(1.0, 0.5 * evaporating / land) if land > 0 else 0.0
    reaction = (rain * land_reaction + 0.06 * sea_reaction) * min(1.0, water_km / 0.1)
    return REFERENCE_FLUX * pow(ppm / REFERENCE_PPM, 0.35) * reaction / 0.27


def fluxes(
    config: PlanetConfig, env: Environment, concentration: float, calibrated: bool = False
) -> tuple[float, float]:
    """Return global volcanic supply and continental weathering removal in ppm/Myr."""
    film = min(0.005, 0.1 * config.water_inventory) + 1e-7
    wet_supply = min(1.0, config.water_inventory / 0.1)
    if wet_supply == 0:
        return REFERENCE_FLUX * config.geological_activity, 0.0
    if calibrated:
        land = evaporation = exposed = submerged = 0.0
        for depth, temperature, vapor in zip(
            env.water_depth_km, env.temperature_k, env.vapor_fraction
        ):
            runoff = liquid_runoff(temperature, vapor)
            reaction = rock_reaction(temperature, runoff)
            if depth > film:
                evaporation += runoff
                submerged += reaction
            else:
                land += 1
                exposed += reaction
        n = len(env.water_depth_km)
        return REFERENCE_FLUX * config.geological_activity, wet_rock_sink(
            concentration,
            land / n,
            evaporation / n,
            exposed / n,
            submerged / n,
            config.water_inventory,
        )
    total = 0.0
    for depth, ice, vapor, temperature in zip(
        env.water_depth_km, env.ice_fraction, env.vapor_fraction, env.temperature_k
    ):
        if depth <= film:
            liquid = 1.0 - ice - vapor
            total += liquid * exp(max(-3.0, min(0.0, (temperature - 288.0) / 20.0)))
    weatherable = total / len(env.water_depth_km) * wet_supply / REFERENCE_WEATHERING
    return (
        REFERENCE_FLUX * config.geological_activity,
        REFERENCE_FLUX * pow(concentration / REFERENCE_PPM, 0.35) * weatherable,
    )


def advance(
    config: PlanetConfig,
    env: Environment,
    concentration: float,
    years: int,
    calibrated: bool = False,
) -> float:
    source, sink = fluxes(config, env, concentration, calibrated)
    elapsed = years / 1e6
    next_ppm = (concentration + elapsed * source) / (1.0 + elapsed * sink / concentration)
    return min(MAX_PPM, max(MIN_PPM, next_ppm))
