"""Writers for the Planets conformance cases, called from gen_vectors.py.

Run as a script, this module writes only the clock-and-impact case.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
from copy import deepcopy
from pathlib import Path

from heaton_life.core import detmath
from heaton_life.planet import (
    PlanetConfig,
    PlanetsMegadrought,
    PlanetsSession,
    PlanetsTsunami,
    load_starter,
)


def write_planets_population_census(vector_root: Path) -> None:
    """Record the complete generated-world census and its response to a regional impact."""
    starter, seed, year, target = "solar-earth", 20005, 4_540_000_000, 635
    session = PlanetsSession.create(starter, seed)
    session.advance_to(year)
    world = session.snapshot()
    before = session.inspect_region(target).intelligent_population
    session.trigger_asteroid_impact(target)
    survivors = session.inspect_region(target).intelligent_population
    session.advance_to(year + 20)
    end = session.snapshot()
    case = {
        "starter": starter,
        "seed": seed,
        "year": year,
        "stock_units_to_unit_sized_animals": 1_000_000_000_000,
        "animals": world.animal_population,
        "intelligent": world.intelligent_population,
        "by_group_intelligent": {
            group.group: group.intelligent_population
            for group in world.groups
            if group.individuals is not None
        },
        "impact_region": target,
        "regional_intelligent_before_impact": before,
        "regional_intelligent_after_impact": survivors,
        "after_twenty_years_animals": end.animal_population,
        "after_twenty_years_intelligent": end.intelligent_population,
    }
    path = vector_root / "planets" / "population-census" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_case(vector_root: Path) -> None:
    seed = 20001
    starter = "solar-earth"
    session = PlanetsSession.create(starter, seed, model=PlanetsSession.ORIGINAL_MODEL)
    steps = []
    for age, hits, reopen in (
        (0, [], False),
        (449_999_998, [-1, 8], False),
        (450_000_004, [], True),
        (450_000_018, [], False),
    ):
        session.advance_to(age)
        for region in hits:
            session.trigger_asteroid_impact(region)
        if reopen:
            replay = io.BytesIO()
            session.save(replay)
            replay.seek(0)
            session = PlanetsSession.load(replay)
        view = session.snapshot()
        world = session.world
        steps.append(
            {
                "advance_to": age,
                "strike": hits,
                "reopen": reopen,
                "expected": {
                    "age_years": view.age_years,
                    "regions": view.region_count,
                    "microbial_year": world.microbial_year,
                    "current_level": view.current_level,
                    "living_species": sum(row.living_species for row in view.groups),
                    "impact_regions": [event.region for event in world.impacts.history],
                    "biomass": view.biomass,
                    "sunlight": world.impacts.transmission(view.age_years),
                    "cooling_kelvin": world.impacts.cooling(view.age_years),
                },
            }
        )
    case = {
        "family": "planets",
        "spec_version": PlanetsSession.ORIGINAL_MODEL,
        "tier": "epsilon",
        "epsilon": {"absolute": 1e-16, "relative": 1e-11},
        "starter": starter,
        "seed": seed,
        "steps": steps,
    }
    path = vector_root / "planets" / "clock-and-impact" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _landform_samples(crater, profile_points):
    slices = []
    # Eight crest transects pin raised ground, low saddles and angular variation.
    for bearing_degrees in range(0, 360, 45):
        bearing = math.radians(bearing_degrees)
        radius = crater.rim_radius_radians(bearing)
        crest = crater.rim_relief_km(bearing)
        for fraction, expected in profile_points(crest):
            # A single complete radial transect, plus the crest strike at each other bearing.
            if bearing_degrees and fraction != 1:
                continue
            arc = fraction * radius
            lat = crater.latitude_radians
            slices.append(
                {
                    "bearing_degrees_east_to_north": bearing_degrees,
                    "radius_fraction": fraction,
                    "rim_radius_radians": radius,
                    "latitude_radians": detmath.asin(
                        detmath.sin(lat) * detmath.cos(arc)
                        + detmath.cos(lat) * detmath.sin(arc) * detmath.sin(bearing)
                    ),
                    "longitude_radians": (
                        crater.longitude_radians
                        + detmath.atan2(
                            detmath.sin(arc) * detmath.cos(bearing),
                            detmath.cos(lat) * detmath.cos(arc)
                            - detmath.sin(lat) * detmath.sin(arc) * detmath.sin(bearing),
                        )
                    )
                    % math.tau,
                    "relief_km": expected,
                }
            )
    return slices


def write_planets_crater(vector_root: Path) -> None:
    """Directional relief samples and regional water budgets at two surveyed shelves."""
    starter, seed, region = "earth-modern", 23, 5599
    session = PlanetsSession.create(starter, seed)
    web = session.world.food_web
    before, old_level = session.natural_elevation_km(region), web.waterline
    session.trigger_asteroid_impact(region)
    (crater,) = session.craters
    slices = _landform_samples(
        crater,
        lambda crest: (
            (0, -2.0),
            (0.36, -1.6),
            (0.72, -1.2),
            (0.86, (-1.2 + crest) / 2),
            (1, crest),
            (1.15, crest / 2),
            (1.3, 0.0),
            (1.5, 0.0),
        ),
    )
    original = PlanetsSession.create(starter, seed)
    water_adjustment_percent = 1
    original.adjust_water(water_adjustment_percent)
    neighbor = 7621
    neighbor_before = original.natural_elevation_km(neighbor)
    neighbor_depth_before = original.world.food_web.depth_at(neighbor)
    original.trigger_asteroid_impact(7620)
    case = {
        "starter": starter,
        "seed": seed,
        "bands": session.initial_conditions.bands,
        "sectors": session.initial_conditions.sectors,
        "mass_earth": session.initial_conditions.mass_earth,
        "region": region,
        "radius_radians": crater.radius_radians,
        "radial_samples": slices,
        "regional_means": [
            {"region": i, "relief_km": relief}
            for i in range(web.region_count)
            if (relief := session.crater_mean_relief_km(i)) != 0
        ],
        "elevation_before_km": before,
        "elevation_after_km": session.natural_elevation_km(region),
        "waterline_before_km": old_level,
        "waterline_after_km": web.waterline,
        "coastal_case": {
            "region": 7620,
            "water_adjustment_percent": water_adjustment_percent,
            "neighbor_depth_before_km": neighbor_depth_before,
            "neighbor": neighbor,
            "neighbor_elevation_before_km": neighbor_before,
            "neighbor_elevation_after_km": original.natural_elevation_km(neighbor),
            "waterline_after_km": original.world.food_web.waterline,
        },
        "epsilon": {"absolute": 1e-11},
    }
    path = vector_root / "planets" / "impact-crater" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2) + "\n", encoding="utf-8")


def write_planets_caldera(vector_root: Path) -> None:
    """Pin a collapse on the Yucatán shelf and the corresponding regional water budget."""
    starter, seed, region = "earth-modern", 58104, 5599
    session = PlanetsSession.create(starter, seed)
    web = session.world.food_web
    before, previous_sea = session.natural_elevation_km(region), web.waterline
    event = session.trigger_disaster("explosive_eruption", region)
    (caldera,) = session.craters
    case = {
        "starter": starter,
        "seed": seed,
        "region": region,
        "setting": event.setting,
        "clearing_years": event.end_year - event.year,
        "nominal_radius_radians": caldera.radius_radians,
        "center_elevation_before_km": before,
        "center_elevation_after_km": session.natural_elevation_km(region),
        "waterline_before_km": previous_sea,
        "waterline_after_km": web.waterline,
        "radial_samples": _landform_samples(
            caldera,
            lambda crest: (
                (0, -0.9),
                (0.34, -0.86),
                (0.68, -0.82),
                (0.84, (crest - 0.82) / 2),
                (1, crest),
                (1.11, crest / 2),
                (1.22, 0),
                (1.5, 0),
            ),
        ),
        "regional_means": [
            {"region": i, "relief_km": mean}
            for i in range(web.region_count)
            if (mean := session.crater_mean_relief_km(i)) != 0
        ],
        "epsilon": {"absolute": 1e-11},
    }
    path = vector_root / "planets" / "volcanic-caldera" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_tsunami(vector_root: Path) -> None:
    """Pin hydraulic reach on synthetic shores and coarse damage on a surveyed Earth coast."""
    cases = []

    def grid(name, ground_rows, cap_rows, east_west, north_south, sea=0.0, wrap=False):
        # None designates connected ocean. All numbers here are meters above local sea level.
        ground = [z for row in ground_rows for z in row]
        params = {
            "width": len(ground_rows[0]), "height": len(ground_rows), "sea_level_km": sea,
            "ground_km": [sea + (-0.010 if z is None else z / 1000.0) for z in ground],
            "ocean": [z is None for z in ground],
            "runup_km": [z / 1000.0 for row in cap_rows for z in row],
            "east_west_step_km": east_west, "north_south_step_km": north_south,
            "wrap_longitude": wrap,
        }
        cases.append({
            "name": name, **params, "expected_depths_km": PlanetsTsunami.flood_depths(**params)
        })

    grid("ridge shelters low basin",
         [[None, 2, 5, 21, 0, 0], [None, 1, 3, 22, -2, 0], [None, 0, 2, 25, 0, 1]],
         [[0, 12, 12, 12, 12, 12]] * 3, [2.0, 2.0, 2.0], [1.0, 1.0])
    grid("breach, longer paths and lower runup limits",
         [[None, 0, 18, 0, 0, 0], [None, 1, 1, 0, 0, 0], [None, 2, 18, 0, 0, 0]],
         [[0, 12, 12, 6, 3, 0]] * 3, [2.0, 1.0, 2.0], [0.5, 0.8])
    for wrap in (False, True):
        grid("longitude seam " + ("joined" if wrap else "open"), [[None, 3, 25, 20, 3]],
             [[0, 12, 12, 12, 12]], [2.0], [], sea=0.125, wrap=wrap)
    grid("no ocean beyond the divide", [[-3, 0, -2]], [[12, 12, 12]], [1.0], [])

    starter, seed, region = "earth-modern", 58104, 5600
    session = PlanetsSession.create(starter, seed)
    report = session.trigger_disaster("tsunami", region)
    wave = report.tsunami
    amounts = (
        "managed_food_before", "managed_food_after", "biomass_before", "biomass_after",
        "intelligent_population_before", "intelligent_population_after"
    )
    modern = {
        "starter": starter, "seed": seed, "region": region, "affected_regions": report.affected_regions,
        "sea_level_km": wave.sea_level_km, "cells": [
            {"region_id": i, "runup_km": wave.runup_km[i], "exposed_land_fraction": fraction}
            for i, fraction in sorted(wave.exposed_land_fraction.items())
        ], **{field: getattr(report, field) for field in amounts},
    }
    case = {
        "cases": cases,
        "residue_by_elapsed_year": [
            {"elapsed_years": y, "fraction": PlanetsTsunami.residue_fraction(y)}
            for y in (-1, 0, 1, 2, 3, 50)
        ],
        "modern": modern, "epsilon": {"absolute": 1e-11},
    }
    path = vector_root / "planets" / "tsunami-coast" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_megadrought(vector_root: Path) -> None:
    """Record water and canopy stress at the lake, a neighbor, and outside the missing rain."""
    starter, seed, region, neighbor = "earth-modern", 58104, 1969, 1968
    world = PlanetsSession.create(starter, seed)
    report = world.trigger_disaster("megadrought", region)
    drought = report.drought
    observations = []
    for offset in (0, 1, 5, 15, 20, 39, 40, 42, 45, 50, 60, 80, 100, 200):
        world.advance_to(report.year + offset)
        plants = world.world.food_web.shore.plants.population
        origin = drought.response_at(region, report.year + offset)
        nearby = drought.response_at(neighbor, report.year + offset)
        observations.append({
            "offset": offset, "origin_stress": origin.vegetation_stress,
            "origin_drawdown_km": origin.lake_drawdown_km, "neighbor_stress": nearby.vegetation_stress,
            "neighbor_drawdown_km": nearby.lake_drawdown_km,
            "origin_plant_biomass": plants.biomass_at(region),
            "neighbor_plant_biomass": plants.biomass_at(neighbor),
        })
    def lake(name, rows):
        wet = [s == "~" for row in rows for s in row]
        return {"name": name, "width": len(rows[0]), "height": len(rows), "surface_water": wet,
                "lake_components": PlanetsMegadrought.lake_components(len(rows[0]),len(rows),wet).tolist()}

    case = {
        "starter": starter, "seed": seed, "region": region, "setting": 0,
        "duration_years": report.end_year - report.year, "origin": region, "neighbor": neighbor,
        "outside": 0, "exposure": dict(sorted(drought.exposure.items())),
        "opening_plant_biomass": dict(sorted(drought.opening_plant_biomass.items())),
        "observations": observations, "lakes": [
            lake("ocean across the seam; enclosed and diagonal ponds", ["~..~..~~","~...~..~","~~.....~"]),
            lake("equal water bodies choose first as ocean", ["~~..~~."]),
            lake("dry planet", ["...", "..."]),
            lake("polar rows stay apart", [".~~..", ".....", "~~..."]),
        ],
    }
    path = vector_root / "planets" / "megadrought-landscape" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _settlement_power_reading(site):
    return {
        "region": site.region, "species_id": site.species_id, "civilization_id": site.civilization_id,
        "power_before": site.power_before, "restored_year": site.restored_year,
    }


def write_planets_wartime_services(vector_root: Path) -> None:
    """Pin smoke observations and metered civilian lighting on the shared Modern Earth history."""
    scenario, seed, setting = "earth-modern", 58104, 0
    session = PlanetsSession.create(scenario, seed)
    report = session.trigger_disaster("nuclear_war", setting=setting)
    observations = []
    for offset in range(report.end_year - report.year + 1):
        year = report.year + offset
        session.advance_to(year)
        observations.append({
            "year_offset": offset, "sunlight_loss": round(report.smoke_sunlight_loss_at(year), 8),
            "spread": report.smoke_spread_at(year),
            "powered": sum(s.industry.power_consumed > 0 for s in session.world.food_web.societies.settlements),
            "working_links": session.snapshot().working_digital_links,
        })
    sample_regions = (7427, 7428, 7429, 7554, 7557, 7685)
    case = {
        "scenario": scenario, "seed": seed, "setting": setting, "year": report.year,
        "end_year": report.end_year, "affected_regions": report.affected_regions,
        "settlement_count": len(report.power_outages), "working_links_before": report.working_links_before,
        "observations": observations,
        "sample_settlements": [
            {**_settlement_power_reading(site), "powered_at_clearing": site.is_powered_at(report.end_year)}
            for site in sorted(report.power_outages, key=lambda site: site.region)
            if site.region in sample_regions
        ],
    }
    dark = {
        (site.region, site.species_id)
        for site in report.power_outages
        if not site.is_powered_at(report.end_year)
    }
    culture = session.world.food_web.societies
    ever = set()
    following = []
    first = None
    for elapsed in range(101):
        session.advance_to(report.end_year + elapsed)
        powered = {
            (s.region, s.species_id) for s in culture.settlements if s.industry.power_consumed > 0
        }
        ever.update(powered & dark)
        if elapsed > 25 and elapsed not in (50, 100):
            continue
        links = session.snapshot().working_digital_links
        ports = [
            site.industry.regional_port for site in culture.settlements if site.industry.regional_port
        ]
        following.append(
            {
                "years_after_clearing": elapsed,
                "formerly_dark_powered": len(powered & dark),
                "formerly_dark_ever_powered": len(ever),
                "total_powered": len(powered),
                "working_links": links,
                "contact_workshops": sum(1 for port in ports if port.contacts_made > 0),
                "contact_exporters": sum(1 for port in ports if port.contacts_exported > 0),
                "contact_importers": sum(1 for port in ports if port.supplied_contacts > 0),
            }
        )
        if first is None and links:
            a = min(
                (
                    s
                    for s in culture.settlements
                    if s.industry.packets_sent > 0 and s.industry.last_packet_peer > s.region
                ),
                key=lambda s: (s.region, s.species_id),
            )
            b = culture.site_in_region(a, a.industry.last_packet_peer)
            first = {
                "years_after_clearing": elapsed,
                "region_a": a.region,
                "region_b": b.region,
                "species_id": a.species_id,
                "sent_a": a.industry.sent_packet_value,
                "sent_b": b.industry.sent_packet_value,
            }
    case["post_smoke"] = {"dark_at_clearing": len(dark), "first_link": first, "observations": following}
    link = next(
        r for r in session.snapshot().recovery_links
        if (r.first.region, r.second.region) == (7602, 7730)
    )
    case["link_evidence_sample"] = {
        "species_id": link.species_id,
        "years_after_clearing": link.observed_year - report.end_year,
        "last_exchange_after_clearing": link.last_exchange_year - report.end_year,
        "online": link.online,
        "terminals": [
            {
                "region": end.region, "inhabited": end.inhabited, "powered": end.powered,
                "repair_coverage": end.repair_coverage,
                "deliveries": [
                    {"sender_region": d.sender_region, "repair_share": d.repair_share}
                    for d in end.deliveries
                ],
            }
            for end in (link.first, link.second)
        ],
    }
    path = vector_root / "planets" / "nuclear-war-services" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_solar_storm(vector_root: Path) -> None:
    """Pin the aurora and three powered settlements in a northern European view."""

    scenario, seed, region, severity = "earth-modern", 58104, 7557, 2
    session = PlanetsSession.create(scenario, seed)
    report = session.trigger_disaster("solar_storm", setting=severity)
    storm = report.solar_storm
    observations = []
    for offset in (0, 1, 2, 3, 5, 10):
        session.advance_to(report.year + offset)
        census = session.snapshot()
        observations.append({
            "offset": offset,
            "powered": sum(s.power_consumed > 0 for s in census.settlements),
            "working_links": census.working_digital_links,
        })
    case = {
        "scenario": scenario, "seed": seed, "region": region, "severity": severity,
        "year": report.year, "end_year": report.end_year, "affected_regions": report.affected_regions,
        "settlement_count": len(storm.settlements),
        "observations": observations,
        "aurora_strength": [storm.aurora_strength_at(report.year + offset) for offset in (-1, 0, 1, 2, 3)],
        "sample_settlements": [_settlement_power_reading(site) for site in storm.settlements if site.region in (7428, 7557, 7685)],
        "working_links": [report.working_links_before, report.working_links_after, report.working_links_at_end],
    }
    path = vector_root / "planets" / "solar-storm-grid" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_climate_case(vector_root: Path) -> None:
    """Record the engine's own climate and biosphere samples around two volcanic releases."""
    session = PlanetsSession.create("solar-earth", 20005)
    session.advance_to(218_000_000)
    climate = {s.year: s for s in session.world.climate_history}
    life = {s.year: s for s in session.world.biosphere_history}
    samples = []
    for year in (0, 1_000_000, 47_000_000, 48_000_000, 100_000_000,
                 131_000_000, 132_000_000, 217_000_000, 218_000_000):
        sample, census = climate[year], life[year]
        samples.append(
            {
                "year": year,
                "mean_temperature_k": sample.mean_temperature_k,
                "carbon_dioxide_ppm": sample.carbon_dioxide_ppm,
                "volcanic_release_ppm": sample.volcanic_release_ppm,
                "volcanic_warming_k": sample.volcanic_warming_k,
                "biomass": census.biomass,
                "living_species": census.living_species,
                "microbial_carbon_metric_tons": census.microbial_carbon_metric_tons,
            }
        )
    case = {
        "family": "planets",
        # The model that first produced this case; later models reproduce it.
        "spec_version": "planets-coastal/15",
        "starter": "solar-earth",
        "seed": session.seed,
        "samples": samples,
        "events": [
            {
                "year": event.after.year,
                "previous_year": event.before.year,
                "kind": event.kind,
                "cause": event.cause,
                "all_basins_vapor": event.all_basins_vapor,
                "biosphere_lost": event.biosphere_lost,
            }
            for event in session.world.climate_events
        ],
    }
    path = vector_root / "planets" / "climate-history" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_snowball_climate(vector_root: Path) -> None:
    """Reproduce the Unity player's uninterrupted 50-million-year Snowball thaw."""
    session = load_starter("earth-snowball")
    samples = []
    for update in range(51):
        elapsed = update * 1_000_000
        session.advance_to(session.opening_year + elapsed)
        surface = session.observe_surface()
        climate = session.world.climate_history[-1]
        temperature = math.fsum(surface.temperature_k) / len(surface.temperature_k)
        ocean_ice = [
            float(frozen)
            for frozen, depth in zip(surface.ice_fraction, surface.water_depth_km, strict=True)
            if depth > 0
        ]
        samples.append(
            {
                "elapsed_years": elapsed,
                "co2_ppm": round(climate.carbon_dioxide_ppm, 8),
                "mean_temperature_k": round(temperature, 8),
                "mean_ocean_ice_fraction": round(math.fsum(ocean_ice) / len(ocean_ice), 8),
                "ocean_regions": len(ocean_ice),
                "ice_free_ocean_regions": sum(frozen == 0 for frozen in ocean_ice),
            }
        )

    # Captured independently from the shipping Unity core. Round to eight decimal
    # places in both ports before hashing so floating-point noise cannot change the
    # fixture. Refresh the digest when a new app replay is deliberately adopted.
    canonical = json.dumps(samples, sort_keys=True, separators=(",", ":")).encode()
    reference_digest = "cd6ae60cdbcfcaa69cffc43b0db95d9188643cec30b815225c3925abe0f269e6"
    if hashlib.sha256(canonical).hexdigest() != reference_digest:
        raise ValueError("Snowball climate differs from the recorded Unity replay.")
    unity_core_digest = "10351b117947132ffd756bf4e4f85c7d487acb6f0e809082161ec4acaadd9d02"
    case = {
        "starter": "earth-snowball",
        "seed": session.seed,
        "opening_year": session.opening_year,
        "abs_tol": 1e-8,
        "reference_model": PlanetsSession.MODEL,
        "reference_unity_core_sha256": unity_core_digest,
        "samples": samples,
    }
    path = vector_root / "planets" / "snowball-climate" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_disaster_settings(vector_root: Path) -> None:
    """Observe each configured disaster independently from the same surveyed opening."""
    starter, seed = "earth-modern", 23
    cases = []
    # This inhabited stretch of coast also has inhabited neighbors in both flooding rings.
    for kind, region in (
        ("tsunami", 6186),
        ("megadrought", 6186),
        ("explosive_eruption", 6186),
        ("solar_storm", -1),
        ("nuclear_war", -1),
    ):
        for setting in (1, 2):
            session = PlanetsSession.create(starter, seed)
            report = session.trigger_disaster(kind, region, setting)
            session.advance_to(report.end_year)
            cases.append(
                {
                    "kind": kind,
                    "setting": setting,
                    "requested_region": region,
                    "resolved_region": report.region,
                    "duration_years": report.end_year - report.year,
                    "affected_regions": report.affected_regions,
                    "managed_food_after": report.managed_food_after,
                    "managed_food_at_end": report.managed_food_at_end,
                    "links_after": report.working_links_after,
                    "links_at_end": report.working_links_at_end,
                }
            )
    path = vector_root / "planets" / "player-disaster-settings" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"starter": starter, "seed": seed, "cases": cases}, indent=2) + "\n")


def write_planets_surface_light(vector_root: Path) -> None:
    """Check stellar brightening and overlapping light reductions in every region."""
    seed, mass, year, percent = 1, 1.8, 500_000_000, 17
    session = PlanetsSession.create(PlanetConfig(seed=seed, stellar_mass_solar=mass), seed)
    session.advance_to(year)
    clear = session.observe_surface().light
    session.adjust_sunlight(percent)
    eruption = session.trigger_disaster("explosive_eruption")
    impact = session.trigger_asteroid_impact()
    case = {
        "seed": seed,
        "stellar_mass_solar": mass,
        "year": year,
        "clear_light": clear,
        "adjust_percent": percent,
        "eruption_region": eruption.region,
        "impact_region": impact.region,
        "obscured_light": session.observe_surface().light,
    }
    path = vector_root / "planets" / "surface-light" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_adjustments(vector_root: Path) -> None:
    """Compare immediate stocks, a funded shore and the exact solar restoration in both ports."""
    starter, seed, region, species = "earth-modern", 23, 6186, 3000021
    session = PlanetsSession.create(starter, seed)
    label = "Coastal stores"
    world = session.world

    def checkpoint():
        surface = session.observe_surface()
        site = next(
            s for s in session.inspect_region(region).settlements if s.species_id == species
        )
        return {
            "year": session.age_years,
            "sunlight": world.sunlight_multiplier,
            "water": world.surface_water_inventory,
            "temperature": world.climate_history[-1].mean_temperature_k,
            "wet_regions": sum(d > 0 for d in surface.water_depth_km),
            "food": site.food_inventory,
            "ore": site.ore_inventory,
            "spare_parts": site.spare_parts,
        }

    checkpoints = [checkpoint()]
    actions = []
    for kind, percent, duration in (
        ("adjust_water", -20, 0),
        ("adjust_sunlight", 10, 0),
        ("adjust_sunlight", -20, 5),
        ("gift_ore", 25, 0),
        ("gift_spare_parts", 10, 0),
        ("gift_food", 20, 0),
    ):
        if kind == "adjust_water":
            receipt = session.adjust_water(percent)
        elif kind == "adjust_sunlight":
            receipt = session.adjust_sunlight(percent, duration)
        else:
            receipt = session.give_settlement_supplies(
                species, region, kind.removeprefix("gift_"), percent, label
            )
        entry = {"kind": kind, "percent": percent, "before": receipt.before, "after": receipt.after}
        if duration:
            entry["duration_years"] = duration
        actions.append(entry)
    checkpoints.append(checkpoint())
    session.advance_to(session.age_years + 5)
    checkpoints.append(checkpoint())
    path = vector_root / "planets" / "player-adjustments" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "starter": starter,
                "seed": seed,
                "target_region": region,
                "target_species": species,
                "recipient_name": label,
                "actions": actions,
                "checkpoints": checkpoints,
            },
            indent=2,
        )
        + "\n"
    )


def write_planets_crossings(vector_root: Path) -> None:
    """Run both interventions from the same state and capture observed passages."""
    starter, seed, year, through = "solar-earth", 20005, 1_750_000_000, 1_800_000_000
    base = PlanetsSession.create(starter, seed)
    base.advance_to(year)
    cases = []
    for kind, region in (("land_bridge", 505), ("sea_channel", 373)):
        session = deepcopy(base)
        session.apply_crossing(kind, region)
        session.advance_to(through)
        watch, = session.crossings
        keys = ("group", "species_id", "from_region", "to_region", "year", "established_year")
        cases.append({
            "kind": kind, "region": region, "bank_a": watch.bank_a, "bank_b": watch.bank_b,
            "arrivals": [{k: getattr(entry, k) for k in keys} for entry in watch.entries],
        })
    path = vector_root / "planets" / "coastal-crossings" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "starter": starter, "seed": seed, "year": year, "through": through, "cases": cases
    }, indent=2) + "\n", encoding="utf-8")


# Each scenario opens a 40-year megadrought at one Modern Earth region. The first two find
# relief at home and move nobody. The third, 6959, is a mixed settlement (one governing
# civilization, residents of another) whose water shortage persists after aid and sends
# people across a civilization boundary.
_MIGRATION_REGIONS = (5665, 5516, 6959)
_MIGRATION_OBSERVATIONS = (0, 1, 2, 3, 4, 9, 10, 40)
_MIGRATION_RECEIPT_FIELDS = (
    "from_region", "to_region", "from_civilization_id", "to_civilization_id", "species_id",
    "individuals", "food_short", "water_short", "source_before", "source_after", "target_before",
    "target_after", "source_food", "source_water", "target_food_before", "target_food_after",
    "target_water", "host_capacity_before", "biomass_moved", "food_carried",
)


def write_planets_settlement_migration(vector_root: Path) -> None:
    """Record drought deaths, departures and arrivals at each scenario's settlement."""
    starter, seed, duration = "earth-modern", 58104, _MIGRATION_OBSERVATIONS[-1]
    scenarios = []
    for region in _MIGRATION_REGIONS:
        session = PlanetsSession.create(starter, seed)
        start = session.opening_year
        culture = session.world.food_web.societies
        moves, deaths = [], []
        culture.residents_migrated.append(moves.append)
        culture.drought_survival_observed.append(deaths.append)
        opening = session.inspect_region(region).intelligent_population
        session.trigger_disaster("megadrought", region)
        observations = []
        for year in _MIGRATION_OBSERVATIONS:
            session.advance_to(start + year)
            observations.append({
                "year": year,
                "inhabitants": session.inspect_region(region).settlements[0].inhabitants,
            })
        closing = session.inspect_region(region).intelligent_population
        related = [m for m in moves if region in (m.from_region, m.to_region)]
        departed = sum(m.individuals for m in related if m.from_region == region)
        arrived = sum(m.individuals for m in related if m.to_region == region)
        dead = [r for r in deaths if r.region == region]
        food_deaths = sum(r.food_deaths for r in dead)
        water_deaths = sum(r.water_deaths for r in dead)
        scenarios.append({
            "region": region,
            "opening_population": opening,
            "closing_population": closing,
            "departed": departed,
            "arrived": arrived,
            "food_deaths": food_deaths,
            "water_deaths": water_deaths,
            "background_net": closing - opening + departed - arrived + food_deaths + water_deaths,
            "observations": observations,
            "receipts": [
                {
                    "year": m.year - start,
                    "first_need_year": m.first_need_year - start,
                    **{key: getattr(m, key) for key in _MIGRATION_RECEIPT_FIELDS},
                }
                for m in related
            ],
        })
    case = {"starter": starter, "seed": seed, "duration": duration, "scenarios": scenarios}
    path = vector_root / "planets" / "settlement-migration" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write_planets_case(Path(__file__).resolve().parents[2] / "vectors")
