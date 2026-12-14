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


def test_shared_workshop_dates_and_network_service():
    path = Path(__file__).resolve().parents[3] / "vectors/planets/civilization-clock/params.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    session = PlanetsSession.create(case["starter"], case["seed"])
    assert case["spec_version"] == PlanetsSession.MODEL
    first = case["first_online"]
    exchanged = []
    for step in case["steps"]:
        session.advance_to(step["year"])
        view = session.snapshot()
        assert session.world.next_civilization_year == (step["next"] or 2**63 - 1)
        assert view.current_level == step["level"]
        assert view.knowledge_level == step["knowledge"]
        assert view.peak_level == step["peak"]
        assert view.intelligent_population == step["people"]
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
        if first <= step["year"] <= first + 164:
            # Do not count a retained display level as a new message.
            peer = web.societies.site_in_region(home, home.industry.last_packet_peer)
            assert peer is not None and peer is not home
            for sender, receiver in ((home, peer), (peer, home)):
                port = sender.industry
                assert port._last_exchange_year == step["year"]
                assert port.power_consumed > 0 and port.computer_operations > 0
                assert port.packets_sent > 0 and port.packets_received > 0
                assert port.last_packet_peer == receiver.region
                assert port.sent_packet_value == receiver.industry.last_packet_value > 0
            exchanged.append(step["year"])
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

    assert exchanged == [*range(first, first + 11), first + 23, first + 100, first + 164]
    assert view.peak_level == 9 and view.working_digital_links == 0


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
