"""Replay the language-neutral Planets clock fixture through the installed public API."""

import io
import json
from pathlib import Path

import pytest
from solar_fixture import solar_session

from heaton_life.planet import PlanetsSession


def test_wetter_formation_keeps_original_plate_paths():
    path = Path(__file__).resolve().parents[3] / "vectors/planets/water-delivery/params.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    old = solar_session(case["seed"], starter=case["starter"])
    new = PlanetsSession.create(case["starter"], case["seed"])
    tol = case["absolute_tolerance_km"]
    for sample in case["samples"]:
        for prefix, session in (("original_", old), ("", new)):
            session.advance_to(sample["year"])
            assert session.surface_water_inventory == pytest.approx(
                sample[prefix + "retained_km"], abs=tol
            )
            surface = session.observe_surface()
            assert sum(d == 0 for d in surface.water_depth_km) == sample[prefix + "exposed_regions"]
            assert [surface.elevation_km[i] for i in case["regions"]] == pytest.approx(
                sample["heights_km"], abs=tol
            )
        assert list(old.observe_surface().elevation_km) == list(new.observe_surface().elevation_km)


def _check_packets(web, pairs, species, year):
    for a, b in pairs:
        # The endpoints can be different from the original farming settlement.
        origin = next(
            t for t in web.societies.settlements if t.region == a and t.species_id == species
        )
        peer = web.societies.site_in_region(origin, b)
        assert peer is not None and peer is not origin
        for sender, receiver in ((origin, peer), (peer, origin)):
            port = sender.industry
            assert port._last_exchange_year == year
            assert port.power_consumed > 0 and port.computer_operations > 0
            assert port.packets_sent > 0 and port.packets_received > 0
            assert port.last_packet_peer == receiver.region
            assert port.sent_packet_value == receiver.industry.last_packet_value > 0


def test_shared_workshop_dates_and_network_service():
    path = Path(__file__).resolve().parents[3] / "vectors/planets/civilization-clock/params.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    session = PlanetsSession.create(case["starter"], case["seed"])
    assert case["spec_version"] == PlanetsSession.MODEL
    first = case["first_online"]
    species = case["species"]
    exchanged = []
    ranges = {point["year"]: point for point in case["range"]}
    steps = {step["year"]: step for step in case["steps"]}
    for year in sorted(ranges.keys() | steps.keys()):
        session.advance_to(year)
        if year in ranges:
            land = [r for r in session.inspect_regions() if r.depth_km <= 0]
            assert ranges[year]["occupied"] == [
                r.region
                for r in land
                if any(p.species_id == species and p.individuals > 0 for p in r.populations)
            ]
            assert ranges[year]["towns"] == [
                [r.region, t.civilization_id, t.current_level]
                for r in land
                for t in r.settlements
                if t.species_id == species and t.inhabitants > 0 and t.current_level > 0
            ]
        if year not in steps:
            continue
        step = steps[year]
        view = session.snapshot()
        assert session.world.next_civilization_year == (step["next"] or 2**63 - 1)
        assert view.current_level == step["level"]
        assert view.knowledge_level == step["knowledge"]
        assert view.peak_level == step["peak"]
        assert view.intelligent_population == step["people"]
        local = next(
            t
            for t in view.settlements
            if t.region == case["region"] and t.species_id == case["species"]
        )
        expected_local = step["local"]
        assert local.inhabitants == expected_local["residents"]
        assert local.carrying_capacity == expected_local["capacity"]
        assert local.births_per_thousand == pytest.approx(expected_local["births"], abs=1e-12)
        assert local.deaths_per_thousand == pytest.approx(expected_local["deaths"], abs=1e-12)
        assert local.planetary_readiness == pytest.approx(expected_local["reserve"], abs=1e-12)
        assert local.planetary_link_ready == expected_local["ready"]
        assert local.coordinated_links == expected_local["coordinated_links"]
        assert local.coordinated_reach == expected_local["coordinated_reach"]
        assert view.working_digital_links == len(step["pairs"])
        web = session.world.food_web
        assert list(web.working_digital_pairs()) == [tuple(pair) for pair in step["pairs"]]
        home = next(
            site
            for site in web.societies.settlements
            if site.region == case["region"] and site.species_id == case["species"]
        )
        communities = [
            site
            for site in web.societies.settlements
            if site.species_id == case["species"] and site.civilization_id == home.civilization_id
        ]
        if step["year"] == 1_395_010_788:
            (party,) = (m for m in web.societies.migrations if m.year == step["year"])
            assert party.is_founding
            assert (party.from_region, party.to_region, party.individuals) == (694, 690, 129_501)
            (outpost,) = session.inspect_region(party.to_region).settlements
            assert outpost.founded_by_migrants and outpost.current_level == 0
            assert outpost.inhabitants == party.individuals
            assert outpost.civilization_id == home.civilization_id
        for site, expected in zip(communities, step["communities"], strict=True):
            assert expected == {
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
            if site.current_level >= 3:
                assert site.working_tool_uses >= 2
                assert site.successful_teams >= 2
                assert site.productive_harvests >= 2
        _check_packets(web, step["pairs"], species, year)
        if step["pairs"]:
            exchanged.append(year)
        granary = home if home.industry.records else None
        if step["granary"] is None:
            assert granary is None
        else:
            assert granary is not None
            records = granary.industry.records
            assert granary.current_level == step["granary"]["level"]
            assert granary.knowledge_level == step["granary"]["knowledge"]
            assert records.granary_lessons == step["granary"]["lessons"]
            assert records.stored_rations == step["granary"]["stored"]
            assert records.issued_rations == step["granary"]["issued"]
            assert records.operating_granary == step["granary"]["operating"]
            assert granary.industry.recorded_trades == step["granary"]["trades"]
            assert granary.industry.operating_accounts == step["granary"]["operating_accounts"]
            assert granary.industry.research_labor == step["granary"]["research_labor"]
            assert (
                granary.industry.confirmed_predictions == step["granary"]["confirmed_predictions"]
            )
        assert [
            {
                "region": site.region,
                "species": site.species_id,
                "level": site.current_level,
                "knowledge": site.knowledge_level,
                "first_terminal_year": port.first_terminal_year,
                "first_operator_year": port.first_operator_year,
                "last_exchange_year": site.industry._last_exchange_year,
                "operating": port.operating,
            }
            for site in web.societies.settlements
            if site.species_id == case["species"] and (port := site.industry.regional_port)
        ] == step["terminals"]
        workshop = home.industry
        assert workshop.recorded_trades == step["workshop"]["trades"]
        assert workshop.operating_accounts == step["workshop"]["operating_accounts"]
        assert workshop.research_labor == step["workshop"]["research_labor"]
        assert workshop.experiments == step["workshop"]["experiments"]
        assert workshop.confirmed_predictions == step["workshop"]["confirmed_predictions"]
        school = workshop.school
        if step["laboratory"] is None:
            assert school is None
        else:
            assert school is not None
            assert school.classes_funded == step["laboratory"]["funded"]
            assert school.classes_graduated == step["laboratory"]["graduated"]
            assert school.local_experiments == step["laboratory"]["local_experiments"]
            assert school.samples_received == step["laboratory"]["specimens"]
            assert school.records_received == step["laboratory"]["records"]
            assert school.imported_assays == step["laboratory"]["local_assays_of_imports"]
            assert school.remote_tests == step["laboratory"]["joint_tests"]
            assert school.accepted_joints == step["laboratory"]["accepted_joints"]

    recovery = case["first_recovery"]
    assert exchanged[:2] == [first, first + 1]
    assert exchanged[3] == case["first_outage"] - 1
    assert exchanged[4:22] == list(range(recovery, recovery + 18))
    assert len(exchanged) >= 31
    assert case["first_outage"] - 1 in exchanged
    assert exchanged == [
        year
        for year in sorted(steps)
        if first <= year < case["first_outage"] or year >= case["first_recovery"]
    ]
    assert view.peak_level == 10 and view.working_digital_links == 1


def test_shared_planets_clock_and_impact():
    path = Path(__file__).resolve().parents[3] / "vectors" / "planets" / "clock-and-impact"
    case = json.loads((path / "params.json").read_text(encoding="utf-8"))
    session = solar_session(case["seed"], case["spec_version"], starter=case["starter"])
    for step in case["steps"]:
        session.advance_to(step["advance_to"])
        for region in step["strike"]:
            session.trigger_asteroid_impact(region)
        if step["reopen"]:
            recipe = io.BytesIO()
            session.save(recipe)
            recipe.seek(0)
            session = PlanetsSession.load(recipe)
        view = session.snapshot()
        world = session.world
        expected = step["expected"]
        assert view.age_years == expected["age_years"]
        assert view.region_count == expected["regions"]
        assert world.microbial_year == expected["microbial_year"]
        assert view.current_level == expected["current_level"]
        assert sum(row.living_species for row in view.groups) == expected["living_species"]
        assert [event.region for event in world.impacts.history] == expected["impact_regions"]
        assert view.impact_count == len(expected["impact_regions"])
        for key, observed in (
            ("biomass", view.biomass),
            ("sunlight", world.impacts.transmission(view.age_years)),
            ("cooling_kelvin", world.impacts.cooling(view.age_years)),
        ):
            assert observed == pytest.approx(
                expected[key], rel=case["epsilon"]["relative"], abs=case["epsilon"]["absolute"]
            )


def test_shared_shore_kiln_supplies_submerged_generators():
    path = Path(__file__).resolve().parents[3] / "vectors/planets/shore-industry/params.json"
    shore = json.loads(path.read_text(encoding="utf-8"))
    assert shore["spec_version"] == PlanetsSession.MODEL
    session = PlanetsSession.create(shore["starter"], shore["seed"])
    for step in shore["steps"]:
        session.advance_to(step["year"])
        view = session.snapshot()
        (town,) = (
            site
            for site in session.world.food_web.societies.settlements
            if site.civilization_id == shore["civilization"] and site.region == shore["region"]
        )
        assert town.species_id == shore["species"]
        assert town.region == shore["region"]
        assert town.current_level == step["level"]
        assert view.current_level == step["world_level"]
        assert town.peak_level == step["peak"]
        assert view.peak_level == step["world_peak"]
        kiln = town.industry.metalworking
        ledger = town.industry.electrical_materials
        assert [
            [t.region, t.civilization_id, t.current_level, t.inhabitants]
            for t in view.settlements
            if t.species_id == shore["species"] and t.founded_by_migrants
        ] == step["colonies"]
        assert kiln.shore_region == shore["shore_region"]
        assert kiln.first_firing_year == step["first_firing"]
        assert ledger.first_generator_year == step["first_generator"]
        assert kiln.shore_freight_used == step["freight"]
        assert kiln.fuel_gathered == step["fuel_gathered"]
        assert kiln.fuel_burned == step["fuel_burned"]
        assert kiln.fired_ceramic == step["fired"]
        assert kiln.insulator_mass == step["stock"]
        assert ledger.insulation_mass == step["used"]
        assert ledger.unfilled_insulator == step["unfilled"]
        assert kiln.first_smelt_year == step["first_smelt"]
        assert kiln.smelted_metal == step["smelted"]
        assert kiln.recycled_metal == step["recycled"]
        assert kiln.conductor_mass == step["conductors"]
        assert town.industry.computer_operations == step["operations"]
        web = session.world.food_web
        assert list(web.working_digital_pairs()) == [tuple(pair) for pair in step["pairs"]]
        _check_packets(web, step["pairs"], shore["species"], step["year"])
        assert ledger.insulator_bought == step["bought"]
        assert ledger.insulator_sold == step["sold"]
        if town.peak_level < 8:
            assert ledger.insulator_bought == ledger.insulator_sold == 0
        assert town.industry.power_generated == step["power"]
    assert [
        [m.year, m.from_region, m.to_region, m.target_before, m.individuals, m.target_after]
        for m in session.world.food_web.societies.migrations
        if m.species_id == shore["species"] and m.is_founding
    ] == shore["expeditions"]
