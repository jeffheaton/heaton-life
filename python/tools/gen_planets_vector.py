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
    config_from_dict,
    list_starters,
    load_starter,
)
from heaton_life.planet.engine import _config_record


def _original_earth() -> PlanetConfig:
    """Replay historical cases from the input that originally produced their observations."""
    root = Path(__file__).resolve().parents[2] / "vectors" / "planets"
    return config_from_dict(json.loads((root / "water-delivery/earth-original.json").read_text()))


def write_planets_water_delivery(vector_root: Path) -> None:
    """Pin water and moving crust together using the current catalog and prior input."""
    starter, seed = "solar-earth", 20005
    original = PlanetsSession.create(_original_earth(), seed)
    current = PlanetsSession.create(starter, seed)
    samples = []
    regions = [730, 849, 297]
    for year in (0, 50_000_000, 218_000_000):
        original.advance_to(year)
        current.advance_to(year)
        before = original.observe_surface()
        after = current.observe_surface()
        if list(before.elevation_km) != list(after.elevation_km):
            raise ValueError("Water delivery changed the reference plate paths")
        samples.append(
            {
                "year": year,
                "retained_km": current.surface_water_inventory,
                "exposed_regions": sum(1 for depth in after.water_depth_km if depth == 0),
                "original_retained_km": original.surface_water_inventory,
                "original_exposed_regions": sum(1 for depth in before.water_depth_km if depth == 0),
                "heights_km": [after.elevation_km[i] for i in regions],
            }
        )
    case = {
        "starter": starter,
        "seed": seed,
        "regions": regions,
        "absolute_tolerance_km": 1e-11,
        "samples": samples,
    }
    path = vector_root / "planets" / "water-delivery" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_seed_dispersal(vector_root: Path) -> None:
    """Pin two airborne arrivals and the first establishment on the isolated landmass."""
    case = {
        "starter": "solar-earth",
        "seed": 20005,
        "save_year": 840_000_000,
        "target": 693,
        "established_year": 927_000_000,
    }
    session = PlanetsSession.create(case["starter"], case["seed"])
    web = session.world.food_web
    flights = []
    web.plant_dispersed.append(
        lambda year, source, target, spent, received: flights.append(
            {"year": year, "source": source, "target": target, "spent": spent, "received": received}
        )
    )
    plants = web.shore.plants.population
    session.advance_to(case["established_year"] - 1_000_000)
    assert plants.biomass_at(case["target"]) > 0 and not plants.is_established(case["target"])
    session.advance_to(case["established_year"])
    assert plants.is_established(case["target"])
    case["flights"] = flights
    path = vector_root / "planets" / "seed-dispersal" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_demographics(vector_root: Path) -> None:
    """Check Modern Earth before and after services and organized farming lapse."""
    starter, seed = "earth-modern", 58104
    session = PlanetsSession.create(starter, seed)
    opening = session.world.biosphere_history[-1]
    observations = []
    # Separate skill loss between harvests from the first full ecology update.
    for elapsed in (0, 100, 1_000, 10_000, 500_000, 999_999, 1_000_000):
        session.advance_to(session.opening_year + elapsed)
        view = session.snapshot()
        humans = next(p for p in view.populations if p.name == "Humans")
        observations.append(
            {
                "elapsed_years": elapsed,
                "animal_population": view.animal_population,
                "intelligent_population": view.intelligent_population,
                "human_population": humans.individuals,
                "living_species": sum(group.living_species for group in view.groups),
                "settlements": len(view.settlements),
                "current_level": view.current_level,
                "working_digital_links": view.working_digital_links,
            }
        )
    case = {
        "starter": starter,
        "seed": seed,
        "opening_year": session.opening_year,
        "case": "Surveyed human census, live Digital service and ordinary forward update",
        "first_intelligent_group": opening.first_intelligent_group,
        "first_intelligent_year": opening.first_intelligent_year,
        "observations": observations,
    }
    path = vector_root / "planets" / "demographics" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_population_census(vector_root: Path) -> None:
    """Record the complete generated-world census and its response to a regional impact."""
    # Sample a living coast with both mobile and settled intelligent residents.
    starter, seed, year, target = "solar-earth", 20005, 1_200_000_000, 635
    session = PlanetsSession.create(_original_earth(), seed)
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


def write_planets_sheltered_prey(vector_root: Path) -> None:
    """Test prey recovery on a smaller survey, preserving full-scale freight cases."""
    relative = Path("planets/mature-sheltered-prey")
    source = Path(__file__).resolve().parents[2] / "vectors" / relative / "params.json"
    case = json.loads(source.read_text(encoding="utf-8"))
    config = next(s.config for s in list_starters() if s.id == case["starter"])
    survey = config.opening
    assert survey and survey.producer_biomass and survey.consumer_biomass
    # Sample the center of each 8x8 block of the Pangaea survey. Save these
    # exact inputs once so that both implementations use the same coastline.
    assert (config.bands, config.sectors) == (64, 128)
    cells = [(row * 8 + 4) * 128 + col * 8 + 4 for row in range(8) for col in range(16)]
    survey.elevation_km = [survey.elevation_km[i] for i in cells]
    survey.producer_biomass = [survey.producer_biomass[i] for i in cells]
    survey.consumer_biomass = [survey.consumer_biomass[i] for i in cells]
    config.bands, config.sectors = 8, 16
    session = PlanetsSession.create(config, case["seed"])
    web = session.world.food_web
    for check in case["checks"]:
        session.advance_to(session.opening_year + check["elapsed_myr"] * 1_000_000)
        # Retain the full-sized workshop and freight observations verified in the
        # .NET suite. Only refresh the census when this is still a crevice case.
        (site,) = (
            s
            for s in web.societies.settlements
            if s.region == check["region"] and s.species_id == case["fish_species_id"]
        )
        pool = web.crevice_stock_at(site.region)
        assert site.group == "Fish" and site.working_tool_uses >= 2
        assert site.trained_helpers > 0.002 * site.stock
        assert pool.taken_by_tools > 0 and pool.new_sheltered > 0
        assert pool.mature_sheltered == 0
        assert site.cooperative_catch == site.cooperative_cost == 0
        check["intelligent_population"] = session.snapshot().intelligent_population

    # Recheck the pinned mixed harvest and shortage before updating the census.
    scenario = case["survey_workshops"]
    small = PlanetsSession.create(config, scenario["seed"])

    def observe(row):
        small.advance_to(small.opening_year + row["elapsed_years"])
        (site,) = (
            s
            for s in small.world.food_web.societies.settlements
            if s.region == row["region"] and s.species_id == row["species_id"]
        )
        return site

    press = observe(scenario["food_press"]).food_press
    assert press and min(press.paid_work, press.paid_material, press.paid_power) > 0
    assert 0 < press.working_batches <= press.orders
    assert min(press.last_plant_meal, press.last_prey_meal) > 0
    cargo = scenario["exhausted_freight"]
    shop = observe(cargo).industry
    assert shop.physical_trades > 0 and shop.unfilled_conductor_order > 0
    assert shop.metalworking.conductor_mass == 0
    small.advance_to(small.opening_year + cargo["later_myr"] * 1_000_000)
    cargo["intelligent_population"] = small.snapshot().intelligent_population
    folder = vector_root / relative
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in (("pangaea-8x16.json", _config_record(config)), ("params.json", case)):
        (folder / name).write_text(
            json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )


def write_planets_shore_industry(vector_root: Path) -> None:
    """Track the shelf town and its neighbors from ceramics to two-way messages."""
    starter, seed = "solar-earth", 20005
    session = PlanetsSession.create(starter, seed)
    steps = []
    civilization = 3
    for year in (
        1_248_012_035,
        1_248_012_129,
        1_248_012_222,
        1_248_012_314,
        1_248_012_405,
        1_248_012_534,
        1_248_012_569,
        1_248_012_618,
        1_248_012_660,
        1_248_012_841,
        1_248_012_842,
        1_248_012_843,
        1_248_012_940,
        1_248_012_941,
        1_248_174_830,
    ):
        session.advance_to(year)
        (town,) = (
            site
            for site in session.world.food_web.societies.settlements
            if site.civilization_id == civilization and site.region == 566
        )
        view = session.snapshot()
        kiln = town.industry.metalworking
        ledger = town.industry.electrical_materials
        assert (town.species_id, town.region, kiln.shore_region) == (29, 566, 565)
        shop = town.industry
        pairs = list(session.world.food_web.working_digital_pairs())
        if town.peak_level < 8:
            assert ledger.insulator_bought == ledger.insulator_sold == 0
        steps.append(
            {
                "year": year,
                "level": town.current_level,
                "peak": town.peak_level,
                "world_level": view.current_level,
                "world_peak": view.peak_level,
                "bought": ledger.insulator_bought,
                "sold": ledger.insulator_sold,
                "colonies": [
                    [t.region, t.civilization_id, t.current_level, t.inhabitants]
                    for t in view.settlements
                    if t.species_id == town.species_id and t.founded_by_migrants
                ],
                "first_firing": kiln.first_firing_year,
                "first_smelt": kiln.first_smelt_year,
                "smelted": kiln.smelted_metal,
                "recycled": kiln.recycled_metal,
                "conductors": kiln.conductor_mass,
                "operations": shop.computer_operations,
                "pairs": pairs,
                "first_generator": ledger.first_generator_year,
                "freight": kiln.shore_freight_used,
                "fuel_gathered": kiln.fuel_gathered,
                "fuel_burned": kiln.fuel_burned,
                "fired": kiln.fired_ceramic,
                "stock": kiln.insulator_mass,
                "used": ledger.insulation_mass,
                "unfilled": ledger.unfilled_insulator,
                "power": town.industry.power_generated,
            }
        )
    assert any(step["smelted"] > 0 and step["recycled"] > 0 for step in steps)
    assert any(step["pairs"] and step["operations"] > 0 for step in steps)
    case = {
        "starter": starter,
        "seed": seed,
        "spec_version": PlanetsSession.MODEL,
        "civilization": civilization,
        "species": town.species_id,
        "region": town.region,
        "shore_region": kiln.shore_region,
        "expeditions": [
            [m.year, m.from_region, m.to_region, m.target_before, m.individuals, m.target_after]
            for m in session.world.food_web.societies.migrations
            if m.species_id == town.species_id and m.is_founding
        ],
        "steps": steps,
    }
    path = vector_root / "planets" / "shore-industry" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_orbits(vector_root: Path) -> None:
    """Pin natural industrial launches and maintenance of an existing surveyed fleet."""
    cases = []
    for starter, seed, years in (
        (
            "solar-earth",
            20005,
            (
                1_248_012_534,
                1_248_012_569,
                1_248_012_593,
                1_248_012_842,
                1_248_012_849,
                1_248_012_884,
                1_248_012_887,
            ),
        ),
        ("earth-modern", 58104, (4_540_000_000, 4_540_000_100)),
    ):
        session = PlanetsSession.create(starter, seed)
        steps = []
        for year in years:
            session.advance_to(year)
            steps.append(
                {
                    "year": year,
                    "satellites": [
                        [
                            s.civilization_id,
                            s.slot,
                            s.region,
                            s.launch_year,
                            s.retirement_year,
                            s.active,
                        ]
                        for s in session.satellites
                    ],
                    "links": [
                        [
                            link.civilization_id,
                            link.from_region,
                            link.to_region,
                            link.sent,
                            link.received,
                        ]
                        for link in session.satellite_links
                    ],
                }
            )
        cases.append(
            {
                "starter": starter,
                "seed": seed,
                "steps": steps,
                "events": [
                    [e.year, e.civilization_id, e.phase, e.region]
                    for e in session.satellite_history
                ],
            }
        )
    result = {"spec_version": PlanetsSession.MODEL, "cases": cases}
    path = vector_root / "planets" / "orbits" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_satellite_coordination(vector_root: Path) -> None:
    """Capture relief, electrical work and the first long-range grid plans."""
    columns = [
        "civilization_id",
        "kind",
        "count",
        "first_year",
        "first_from",
        "first_to",
        "year",
        "from",
        "to",
    ]
    cases = []
    for name, starter, seed, disaster, region, setting, dates in (
        ("Food", "earth-modern", 58104, "megadrought", 5665, 0, (9, 10, 40)),
        ("Storm", "earth-modern", 58104, "solar_storm", -1, 2, (2, 3, 4, 5)),
        (
            "Maranor",
            "solar-earth",
            20005,
            "",
            -1,
            0,
            (1_396_000_013, 1_396_000_014, 1_396_000_025),
        ),
    ):
        world = PlanetsSession.create(starter, seed)
        if disaster:
            world.trigger_disaster(disaster, region, setting)
        checks = []
        for offset in dates:
            world.advance_to(world.opening_year + offset)
            actions = [
                [
                    u.civilization_id,
                    u.kind,
                    u.count,
                    u.first_year,
                    u.first_from,
                    u.first_to,
                    u.year,
                    u.from_region,
                    u.to_region,
                ]
                for u in world.satellite_benefits
            ]
            checks.append(
                {
                    "offset": offset,
                    "links": world.snapshot().working_digital_links,
                    "actions": actions,
                }
            )
        cases.append(
            {
                "scenario": name,
                "starter": starter,
                "seed": seed,
                "disaster": disaster,
                "region": region,
                "setting": setting,
                "checks": checks,
            }
        )
    result = {"spec_version": PlanetsSession.MODEL, "columns": columns, "cases": cases}
    path = vector_root / "planets" / "satellite-coordination" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_civilization_clock(vector_root: Path) -> None:
    """Trace a farming community through network expansion, loss and recovery."""
    case = {
        "starter": "solar-earth",
        "spec_version": PlanetsSession.MODEL,
        "seed": 20005,
        "species": 1_000_017,
        "region": 694,
        "first_online": 1_395_010_833,
        "first_outage": 1_395_010_985,
        "first_recovery": 1_395_017_407,
        "steps": [],
    }
    session = PlanetsSession.create(case["starter"], case["seed"])
    first, outage, recovery = case["first_online"], case["first_outage"], case["first_recovery"]
    # This land society follows the shelf network. Its inland colony becomes independent.
    case["range"] = []
    range_years = {
        1_393_001_000,
        1_395_003_700,
        1_395_010_787,
        1_395_010_788,
        first,
        1_395_010_855,
        outage,
        recovery,
        1_396_149_951,
    }
    workshop_years = {
        # Tools, teams and the first two harvests.
        1_393_001_000,
        1_395_000_000,
        1_395_001_000,
        1_395_002_000,
        1_395_003_699,
        1_395_003_700,
        # Public works, experiments and machinery.
        1_395_007_669,
        1_395_009_161,
        1_395_009_561,
        1_395_010_622,
        1_395_010_761,
        1_395_010_787,
        1_395_010_788,
        first - 1,
        first,
        first + 1,
        1_395_010_855,
        outage - 1,
        outage,
        1_395_016_728,
        1_395_016_928,
        recovery - 1,
        *range(recovery, recovery + 18),
        recovery + 100,
        recovery + 500,
        1_395_025_768,
        1_395_032_873,
        1_395_097_873,
        # A later generation coordinates regional repairs, then loses all but one link.
        1_396_000_000,
        # The first satellite-assisted grid plan precedes Planetary by one year.
        1_396_000_013,
        1_396_000_014,
        1_396_000_016,
        1_396_000_017,
        1_396_000_095,
        1_396_001_975,
        1_396_090_205,
        1_396_096_055,
        1_396_149_950,
        1_396_149_951,
    }
    for year in sorted(range_years | workshop_years):
        session.advance_to(year)
        if year in range_years:
            land = [r for r in session.inspect_regions() if r.depth_km <= 0]
            occupied = [
                r.region
                for r in land
                if any(p.species_id == case["species"] and p.individuals > 0 for p in r.populations)
            ]
            towns = [
                [r.region, t.civilization_id, t.current_level]
                for r in land
                for t in r.settlements
                if t.species_id == case["species"] and t.inhabitants > 0 and t.current_level > 0
            ]
            case["range"].append({"year": year, "occupied": occupied, "towns": towns})
        if year not in workshop_years:
            continue
        view = session.snapshot()
        due = session.world.next_civilization_year
        web = session.world.food_web
        home = next(
            site
            for site in web.societies.settlements
            if site.region == case["region"] and site.species_id == case["species"]
        )
        local = next(
            s
            for s in view.settlements
            if s.region == home.region and s.species_id == home.species_id
        )
        workshop = home.industry
        granary = home if workshop.records else None
        laboratory = workshop.school
        case["steps"].append(
            {
                "year": year,
                "next": due if due < 2**63 - 1 else None,
                "level": view.current_level,
                "knowledge": view.knowledge_level,
                "peak": view.peak_level,
                "people": view.intelligent_population,
                "local": {
                    "residents": local.inhabitants,
                    "capacity": local.carrying_capacity,
                    "births": local.births_per_thousand,
                    "deaths": local.deaths_per_thousand,
                    "reserve": local.planetary_readiness,
                    "ready": local.planetary_link_ready,
                    "coordinated_links": local.coordinated_links,
                    "coordinated_reach": local.coordinated_reach,
                },
                "pairs": list(web.working_digital_pairs()),
                "communities": [
                    {
                        "region": site.region,
                        "civilization": site.civilization_id,
                        "level": site.current_level,
                        "tools": site.working_tool_uses,
                        "teams": site.successful_teams,
                        "harvests": site.productive_harvests,
                        "helpers": site.trained_helpers,
                        "catch": site.cooperative_catch,
                        "cost": site.cooperative_cost,
                        "nursery": site.nursery,
                    }
                    for site in web.societies.settlements
                    if site.species_id == case["species"]
                    and site.civilization_id == home.civilization_id
                ],
                "granary": None
                if granary is None
                else {
                    "level": granary.current_level,
                    "knowledge": granary.knowledge_level,
                    "lessons": granary.industry.records.granary_lessons,
                    "stored": granary.industry.records.stored_rations,
                    "issued": granary.industry.records.issued_rations,
                    "operating": bool(granary.industry.records.operating_granary),
                    "trades": granary.industry.recorded_trades,
                    "operating_accounts": bool(granary.industry.operating_accounts),
                    "research_labor": granary.industry.research_labor,
                    "confirmed_predictions": granary.industry.confirmed_predictions,
                },
                "terminals": [
                    {
                        "region": site.region,
                        "species": site.species_id,
                        "level": site.current_level,
                        "knowledge": site.knowledge_level,
                        "first_terminal_year": port.first_terminal_year,
                        "first_operator_year": port.first_operator_year,
                        "last_exchange_year": site.industry._last_exchange_year,
                        "operating": bool(port.operating),
                    }
                    for site in web.societies.settlements
                    if site.species_id == case["species"] and (port := site.industry.regional_port)
                ],
                "workshop": {
                    "trades": workshop.recorded_trades,
                    "operating_accounts": bool(workshop.operating_accounts),
                    "research_labor": workshop.research_labor,
                    "experiments": workshop.experiments,
                    "confirmed_predictions": workshop.confirmed_predictions,
                },
                "laboratory": None
                if laboratory is None
                else {
                    "funded": laboratory.classes_funded,
                    "graduated": laboratory.classes_graduated,
                    "local_experiments": laboratory.local_experiments,
                    "specimens": laboratory.samples_received,
                    "records": laboratory.records_received,
                    "local_assays_of_imports": laboratory.imported_assays,
                    "joint_tests": laboratory.remote_tests,
                    "accepted_joints": laboratory.accepted_joints,
                },
            }
        )
    path = vector_root / "planets" / "civilization-clock" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_case(vector_root: Path) -> None:
    seed = 20001
    starter = "solar-earth"
    session = PlanetsSession.create(_original_earth(), seed, model=PlanetsSession.ORIGINAL_MODEL)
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
            "width": len(ground_rows[0]),
            "height": len(ground_rows),
            "sea_level_km": sea,
            "ground_km": [sea + (-0.010 if z is None else z / 1000.0) for z in ground],
            "ocean": [z is None for z in ground],
            "runup_km": [z / 1000.0 for row in cap_rows for z in row],
            "east_west_step_km": east_west,
            "north_south_step_km": north_south,
            "wrap_longitude": wrap,
        }
        cases.append(
            {"name": name, **params, "expected_depths_km": PlanetsTsunami.flood_depths(**params)}
        )

    grid(
        "ridge shelters low basin",
        [[None, 2, 5, 21, 0, 0], [None, 1, 3, 22, -2, 0], [None, 0, 2, 25, 0, 1]],
        [[0, 12, 12, 12, 12, 12]] * 3,
        [2.0, 2.0, 2.0],
        [1.0, 1.0],
    )
    grid(
        "breach, longer paths and lower runup limits",
        [[None, 0, 18, 0, 0, 0], [None, 1, 1, 0, 0, 0], [None, 2, 18, 0, 0, 0]],
        [[0, 12, 12, 6, 3, 0]] * 3,
        [2.0, 1.0, 2.0],
        [0.5, 0.8],
    )
    for wrap in (False, True):
        grid(
            "longitude seam " + ("joined" if wrap else "open"),
            [[None, 3, 25, 20, 3]],
            [[0, 12, 12, 12, 12]],
            [2.0],
            [],
            sea=0.125,
            wrap=wrap,
        )
    grid("no ocean beyond the divide", [[-3, 0, -2]], [[12, 12, 12]], [1.0], [])

    starter, seed, region = "earth-modern", 58104, 5600
    session = PlanetsSession.create(starter, seed)
    report = session.trigger_disaster("tsunami", region)
    wave = report.tsunami
    amounts = (
        "managed_food_before",
        "managed_food_after",
        "biomass_before",
        "biomass_after",
        "intelligent_population_before",
        "intelligent_population_after",
    )
    modern = {
        "starter": starter,
        "seed": seed,
        "region": region,
        "affected_regions": report.affected_regions,
        "sea_level_km": wave.sea_level_km,
        "cells": [
            {"region_id": i, "runup_km": wave.runup_km[i], "exposed_land_fraction": fraction}
            for i, fraction in sorted(wave.exposed_land_fraction.items())
        ],
        **{field: getattr(report, field) for field in amounts},
    }
    case = {
        "cases": cases,
        "residue_by_elapsed_year": [
            {"elapsed_years": y, "fraction": PlanetsTsunami.residue_fraction(y)}
            for y in (-1, 0, 1, 2, 3, 50)
        ],
        "modern": modern,
        "epsilon": {"absolute": 1e-11},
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
        observations.append(
            {
                "offset": offset,
                "origin_stress": origin.vegetation_stress,
                "origin_drawdown_km": origin.lake_drawdown_km,
                "neighbor_stress": nearby.vegetation_stress,
                "neighbor_drawdown_km": nearby.lake_drawdown_km,
                "origin_plant_biomass": plants.biomass_at(region),
                "neighbor_plant_biomass": plants.biomass_at(neighbor),
            }
        )

    def lake(name, rows):
        wet = [s == "~" for row in rows for s in row]
        return {
            "name": name,
            "width": len(rows[0]),
            "height": len(rows),
            "surface_water": wet,
            "lake_components": PlanetsMegadrought.lake_components(
                len(rows[0]), len(rows), wet
            ).tolist(),
        }

    case = {
        "starter": starter,
        "seed": seed,
        "region": region,
        "setting": 0,
        "duration_years": report.end_year - report.year,
        "origin": region,
        "neighbor": neighbor,
        "outside": 0,
        "exposure": dict(sorted(drought.exposure.items())),
        "opening_plant_biomass": dict(sorted(drought.opening_plant_biomass.items())),
        "observations": observations,
        "lakes": [
            lake(
                "ocean across the seam; enclosed and diagonal ponds",
                ["~..~..~~", "~...~..~", "~~.....~"],
            ),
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
        "region": site.region,
        "species_id": site.species_id,
        "civilization_id": site.civilization_id,
        "power_before": site.power_before,
        "restored_year": site.restored_year,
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
        observations.append(
            {
                "year_offset": offset,
                "sunlight_loss": round(report.smoke_sunlight_loss_at(year), 8),
                "spread": report.smoke_spread_at(year),
                "powered": sum(
                    s.industry.power_consumed > 0
                    for s in session.world.food_web.societies.settlements
                ),
                "working_links": session.snapshot().working_digital_links,
            }
        )
    sample_regions = (7427, 7428, 7429, 7554, 7557, 7685)
    case = {
        "scenario": scenario,
        "seed": seed,
        "setting": setting,
        "year": report.year,
        "end_year": report.end_year,
        "affected_regions": report.affected_regions,
        "settlement_count": len(report.power_outages),
        "working_links_before": report.working_links_before,
        "observations": observations,
        "sample_settlements": [
            {
                **_settlement_power_reading(site),
                "powered_at_clearing": site.is_powered_at(report.end_year),
            }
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
            site.industry.regional_port
            for site in culture.settlements
            if site.industry.regional_port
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
    case["post_smoke"] = {
        "dark_at_clearing": len(dark),
        "first_link": first,
        "observations": following,
    }
    link = next(
        r
        for r in session.snapshot().recovery_links
        if (r.first.region, r.second.region) == (7602, 7730)
    )
    case["link_evidence_sample"] = {
        "species_id": link.species_id,
        "years_after_clearing": link.observed_year - report.end_year,
        "last_exchange_after_clearing": link.last_exchange_year - report.end_year,
        "online": link.online,
        "terminals": [
            {
                "region": end.region,
                "inhabited": end.inhabited,
                "powered": end.powered,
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
    for offset in (0, 1, 2, 3, 4, 5, 10):
        session.advance_to(report.year + offset)
        census = session.snapshot()
        observations.append(
            {
                "offset": offset,
                "powered": sum(s.power_consumed > 0 for s in census.settlements),
                "working_links": census.working_digital_links,
                "repair_dispatches": sum(
                    r.count for r in session.satellite_benefits if r.kind == "repair"
                ),
            }
        )
    case = {
        "scenario": scenario,
        "seed": seed,
        "region": region,
        "severity": severity,
        "year": report.year,
        "end_year": report.end_year,
        "affected_regions": report.affected_regions,
        "settlement_count": len(storm.settlements),
        "observations": observations,
        "aurora_strength": [
            storm.aurora_strength_at(report.year + offset) for offset in (-1, 0, 1, 2, 3)
        ],
        "sample_settlements": [
            _settlement_power_reading(site)
            for site in storm.settlements
            if site.region in (7428, 7557, 7685)
        ],
        "working_links": [
            report.working_links_before,
            report.working_links_after,
            report.working_links_at_end,
        ],
    }
    path = vector_root / "planets" / "solar-storm-grid" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_climate_case(vector_root: Path) -> None:
    """Record the engine's own climate and biosphere samples around two volcanic releases."""
    session = PlanetsSession.create(_original_earth(), 20005)
    session.advance_to(218_000_000)
    climate = {s.year: s for s in session.world.climate_history}
    life = {s.year: s for s in session.world.biosphere_history}
    samples = []
    for year in (
        0,
        1_000_000,
        47_000_000,
        48_000_000,
        100_000_000,
        131_000_000,
        132_000_000,
        217_000_000,
        218_000_000,
    ):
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


def write_planets_territory(vector_root: Path) -> None:
    """Refresh the generated history without changing the independently surveyed cases."""
    relative = Path("planets/territorial-politics/params.json")
    source = Path(__file__).resolve().parents[2] / "vectors" / relative
    fixture = json.loads(source.read_text(encoding="utf-8"))
    sample = fixture["generated"]
    config = _original_earth()
    config.bands, config.sectors = sample["bands"], sample["sectors"]
    session = PlanetsSession.create(config, sample["seed"])
    shift = sample["harvest_shift"]
    session.advance_to(shift["year"])
    # Both settlements and their charter arose unaided. For one dim year, give the
    # community with depleted stores a greater share of the same total harvest.
    sites = session.world.food_web.societies.settlements
    first, second = (
        next(s for s in sites if s.region == sample["region"] and s.civilization_id == civ)
        for civ in (sample["first"], sample["second"])
    )
    first_harvest, second_harvest = first.managed_harvest, second.managed_harvest
    first.household_food = shift["first_food"]
    moved = second_harvest * shift["second_to_first"]
    first.managed_harvest += moved
    second.managed_harvest -= moved
    session.adjust_sunlight(shift["sunlight_percent"], 1)
    session.advance_to(shift["year"] + 1)
    first.managed_harvest, second.managed_harvest = first_harvest, second_harvest
    session.advance_to(sample["end"])
    sample["events"] = [
        {
            "year": e.year,
            "phase": e.phase,
            "reason": e.reason,
            "term": e.territory_term,
            "claimant": e.claimant_civilization_id,
            "controller": e.controller_civilization_id,
        }
        for e in session.world.conflict_history
        if e.cause == "territory"
        and e.territory_region == sample["region"]
        and (e.first_civilization_id, e.second_civilization_id)
        == (sample["first"], sample["second"])
    ]
    reasons = {e["reason"] for e in sample["events"]}
    required = {
        "charter_breached",
        "jurisdiction_conceded",
        "levy_challenged",
        "joint_control_restored",
    }
    if not required <= reasons or not any(e["phase"] == "war" for e in sample["events"]):
        raise ValueError("The territory case needs an actual takeover and return to joint rule")
    path = vector_root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fixture, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_planets_crossings(vector_root: Path) -> None:
    """Observe bridge arrivals, an occupied bank, and a sea channel colony."""
    starter, seed = "solar-earth", 20005
    base = PlanetsSession.create(_original_earth(), seed)
    cases = []
    for year, kind, region in (
        (1_045_000_000, "land_bridge", 314),
        (1_450_000_000, "land_bridge", 717),
        (1_450_000_000, "sea_channel", 765),
    ):
        base.advance_to(year)
        session = deepcopy(base)
        through = year + 50_000_000
        session.apply_crossing(kind, region)
        session.advance_to(through)
        (watch,) = session.crossings
        keys = ("group", "species_id", "from_region", "to_region", "year", "established_year")
        cases.append(
            {
                "year": year,
                "through": through,
                "kind": kind,
                "region": region,
                "bank_a": watch.bank_a,
                "bank_b": watch.bank_b,
                "arrivals": [{k: getattr(entry, k) for k in keys} for entry in watch.entries],
            }
        )
    path = vector_root / "planets" / "coastal-crossings" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"starter": starter, "seed": seed, "cases": cases}, indent=2) + "\n",
        encoding="utf-8",
    )


# Each scenario opens a 40-year megadrought at one Modern Earth region. Region 5665
# finds relief at home. Food shortages in 5516 send residents to nearby settlements.
# In the mixed settlement of 6959, a persistent water shortage sends people across a
# civilization boundary.
_MIGRATION_REGIONS = (5665, 5516, 6959)
_MIGRATION_OBSERVATIONS = (0, 1, 2, 3, 4, 9, 10, 40)
_MIGRATION_RECEIPT_FIELDS = (
    "from_region",
    "to_region",
    "from_civilization_id",
    "to_civilization_id",
    "species_id",
    "individuals",
    "food_short",
    "water_short",
    "source_before",
    "source_after",
    "target_before",
    "target_after",
    "source_food",
    "source_water",
    "target_food_before",
    "target_food_after",
    "target_water",
    "host_capacity_before",
    "biomass_moved",
    "food_carried",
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
            observations.append(
                {
                    "year": year,
                    "inhabitants": session.inspect_region(region).settlements[0].inhabitants,
                }
            )
        closing = session.inspect_region(region).intelligent_population
        related = [m for m in moves if region in (m.from_region, m.to_region)]
        departed = sum(m.individuals for m in related if m.from_region == region)
        arrived = sum(m.individuals for m in related if m.to_region == region)
        dead = [r for r in deaths if r.region == region]
        food_deaths = sum(r.food_deaths for r in dead)
        water_deaths = sum(r.water_deaths for r in dead)
        scenarios.append(
            {
                "region": region,
                "opening_population": opening,
                "closing_population": closing,
                "departed": departed,
                "arrived": arrived,
                "food_deaths": food_deaths,
                "water_deaths": water_deaths,
                "background_net": closing
                - opening
                + departed
                - arrived
                + food_deaths
                + water_deaths,
                "observations": observations,
                "receipts": [
                    {
                        "year": m.year - start,
                        "first_need_year": m.first_need_year - start,
                        **{key: getattr(m, key) for key in _MIGRATION_RECEIPT_FIELDS},
                    }
                    for m in related
                ],
            }
        )
    case = {"starter": starter, "seed": seed, "duration": duration, "scenarios": scenarios}
    path = vector_root / "planets" / "settlement-migration" / "params.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write_planets_case(Path(__file__).resolve().parents[2] / "vectors")
