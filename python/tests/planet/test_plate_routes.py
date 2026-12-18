"""The replayable plate profiles and their treatment of neighboring partners."""

import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from solar_fixture import before_digital

from heaton_life.planet import PlanetsSession, list_starters
from heaton_life.planet.simulator.industry import PlanetsIndustry, PlanetsWorkshopCrew
from heaton_life.planet.simulator.societies import PlanetsSocieties
from heaton_life.planet.terrain import DRIFT_PROFILES

CASE = json.loads(
    (Path(__file__).resolve().parents[3] / "vectors/planets/plate-routes/params.json").read_text()
)
EARTH = next(s.config for s in list_starters() if s.id == "solar-earth")


@pytest.mark.parametrize("case", CASE["cases"], ids=lambda case: case["name"])
def test_learned_routes_and_networks_follow_reachable_partners(case):
    web = PlanetsSession.create(
        replace(
            EARTH,
            bands=CASE["bands"],
            sectors=CASE["sectors"],
            terrain_profile=CASE["terrain_profile"],
        ),
        20005,
    ).world.food_web
    culture = web.societies
    left, right = CASE["source"]
    a = culture.add(left, left, 101, "Reptiles")
    b = culture.add(right, right, 101, "Reptiles")
    for site, peer in ((a, b), (b, a)):
        site.industry.last_packet_peer = site.seasonal_route = site.last_paid_front = peer.region
        site.seasonal_demonstration = 12_000_000
        site.seasonal_pupils = 0.004
    culture.move_with_crust(np.array(case["destination"]), web.neighbors)
    for site, expected in zip((a, b), case["remembered_peer"], strict=True):
        assert (
            site.industry.last_packet_peer
            == site.seasonal_route
            == site.last_paid_front
            == expected
        )
        assert site.seasonal_demonstration == (12_000_000 if expected >= 0 else -1)
        assert site.seasonal_pupils == (0.004 if expected >= 0 else 0)


@pytest.mark.parametrize("profile", DRIFT_PROFILES)
def test_replay_keeps_its_original_plate_rule(profile, tmp_path):
    s = PlanetsSession.create(replace(EARTH, bands=3, sectors=8, terrain_profile=profile), 20005)
    s.advance_to(20_000_000)
    path = tmp_path / "world.json"
    s.save(path)
    reopened = PlanetsSession.load(path)
    assert json.loads(path.read_text())["config"]["terrain_profile"] == profile
    assert reopened.world.food_web.transport_local_routes == (profile == CASE["terrain_profile"])
    assert reopened.snapshot() == s.snapshot()


def _exchanged(left, right):
    a, b = left.industry, right.industry
    return (
        a.last_packet_peer == right.region
        and b.last_packet_peer == left.region
        and a.packets_sent == b.packets_sent == 1
        and a.last_packet_value == b.sent_packet_value
        and b.last_packet_value == a.sent_packet_value
        and a.regional_port.paid_power > 0
        and b.regional_port.paid_power > 0
    )


def test_round_trip_relabeling_preserves_the_network_that_legacy_loses():
    opening = before_digital()
    opening.advance_to(1_312_010_058)

    def receipts(*, move, legacy=False):
        # Start each arm with the same earned equipment and current route.
        session = deepcopy(opening)
        web = session.world.food_web
        culture = web.societies
        payer = next(
            s for s in culture.sites if s.region == 690 and s.industry.last_packet_peer == 738
        )
        assert _exchanged(payer, culture.site_in_region(payer, 738))
        if move:
            cells = np.arange(web.region_count)
            neighbors = None if legacy else web.neighbors
            for shift in (1, -1):
                destination = cells // web.sectors * web.sectors + (cells + shift) % web.sectors
                culture.move_with_crust(destination, neighbors)
            # The original profile forgets the route and requires a fresh dispatch.
            assert payer.industry.last_packet_peer == (-1 if legacy else 738)
        session.advance_to(1_312_010_059)
        links = []
        for site in culture.sites:
            peer = site.industry.last_packet_peer
            if peer > site.region:
                assert _exchanged(site, culture.site_in_region(site, peer))
                links.append((site.region, peer))
        return sorted(links)

    control = receipts(move=False)
    assert control == [
        (449, 450),
        (497, 498),
        (499, 500),
        (501, 502),
        (544, 545),
        (546, 547),
        (548, 549),
        (550, 551),
        (593, 641),
        (595, 596),
        (597, 645),
        (598, 599),
        (642, 643),
        (644, 692),
        (646, 647),
        (649, 697),
        (690, 738),
        (691, 739),
        (693, 741),
        (694, 695),
        (696, 744),
        (740, 788),
        (742, 790),
        (785, 833),
        (789, 837),
        (791, 792),
        (838, 839),
    ]
    assert receipts(move=True) == control
    # None of the 27 pairs can pay for a fresh dispatch this shift.
    assert receipts(move=True, legacy=True) == []


def test_drifting_workshops_exhaust_contacts_only_when_their_supplier_is_isolated():
    # With colonization this is a working pair that still imports its contacts.
    seed, opening = 20043, 1_312_010_027
    session = before_digital()
    session.advance_to(opening)
    web = session.world.food_web
    first = next(
        s for s in web.societies.sites if s.region == 690 and s.industry.last_packet_peer == 738
    )
    second = web.societies.site_in_region(first, 738)
    assert second.industry.regional_port.supplier == 739
    supplier = web.societies.site_in_region(second, 739)
    animals = web.diversity.animals + web.inheritance.animals
    animal = next(a for a in animals if a.species_id == first.species_id)

    assert _exchanged(first, second)

    def run_market(mode):
        # Keep the three real workshops, their food, wages and earned equipment identical.
        culture = PlanetsSocieties(len(web.societies.index))
        culture.sites = list(deepcopy((first, second, supplier)))
        destination = np.arange(web.region_count)
        if mode == "shift":
            destination = destination // web.sectors * web.sectors + (destination + 1) % web.sectors
        elif mode == "flood":
            destination[0], destination[739] = 739, 0
        culture.move_with_crust(destination, web.neighbors)
        left, right, hub = culture.sites
        assert right.region in web.neighbors[left.region]
        assert (hub.region in web.neighbors[right.region]) == (mode != "flood")
        readings = []
        for tick in range(1, 17):
            connected = _exchanged(left, right)
            for site in culture.sites:
                industry = site.industry
                ration = site.stock * animal.upkeep
                helpers, pupils = site.trained_helpers / site.stock, site.workshop_pupils
                crew = PlanetsWorkshopCrew(
                    animal.body_size,
                    animal.manipulation,
                    animal.learning,
                    helpers,
                    pupils,
                    True,
                    animal.sequence_capacity,
                )
                industry.produce(
                    site.paid_labor / ration,
                    site.paid_cargo / ration,
                    site.mineral_access,
                    site.energy_access,
                    site.region,
                    site.stock,
                    opening + tick * 1_000_000,
                    seed,
                    site.species_id,
                    crew,
                    site.energy_access,
                    material_grade=site.mineral_access,
                )
                industry.open_district(
                    site.stock,
                    min(1, site.energy_access + industry.solar_input_gain),
                    helpers,
                    pupils,
                    animal.learning,
                )
            if connected:
                PlanetsIndustry.operate_district_link(left.industry, right.industry)
            # Isolate the equipment contract from one-time orders on the wider market.
            for seller in culture.sites:
                for buyer in culture.sites:
                    if seller is buyer or buyer.region in web.neighbors[seller.region]:
                        PlanetsIndustry.send_replacement_order(seller.industry, buyer.industry)
            PlanetsIndustry.operate_district_link(left.industry, right.industry)
            port = right.industry.regional_port
            readings.append(
                (
                    _exchanged(left, right),
                    port.contacts,
                    port.supplied_contacts,
                    port.generation,
                    port.technicians,
                )
            )
        return readings

    fixed = run_market("fixed")
    assert run_market("shift") == fixed
    assert all(online for online, *_ in fixed)
    assert any(delivered > 0 for _, _, delivered, _, _ in fixed)
    flooded = run_market("flood")
    reserve_shifts = 11
    assert [row[0] for row in flooded] == [True] * reserve_shifts + [False] * (16 - reserve_shifts)
    assert all(delivered == 0 for _, _, delivered, _, _ in flooded)
    _, contacts, _, power, crew = flooded[reserve_shifts]
    assert contacts < 0.0002 * first.stock / second.stock
    assert power >= 0.00030 and crew > 0.001
