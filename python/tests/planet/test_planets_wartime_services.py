"""Civilian lighting uses actual settlement supplies throughout the smoke episode."""

import io
import json
from pathlib import Path

import pytest

from heaton_life.planet import PlanetsSession

CASE = json.loads(
    (
        Path(__file__).resolve().parents[3] / "vectors/planets/nuclear-war-services/params.json"
    ).read_text()
)


def modern():
    return PlanetsSession.create(CASE["scenario"], CASE["seed"])


def test_shared_smoke_outages_and_recovery_match_metered_settlement_power():
    session = modern()
    sites = session.world.food_web.societies
    opening = {
        (s.region, s.species_id): s for s in sites.settlements if s.industry.power_consumed > 0
    }
    before = session.snapshot()
    report = session.trigger_disaster("nuclear_war", setting=CASE["setting"])
    outages = {(s.region, s.species_id): s for s in report.power_outages}
    assert set(outages) == set(opening)
    assert before.recovery_links == ()
    opening_links = session.snapshot().recovery_links
    assert len(opening_links) == before.working_digital_links
    assert all(
        link.last_exchange_year == CASE["year"] and not link.online for link in opening_links
    )
    assert all(
        not end.powered and end.repair_coverage is None and not end.deliveries
        for link in opening_links
        for end in (link.first, link.second)
    )
    assert len(outages) == CASE["settlement_count"]
    assert report.year == CASE["year"] and report.end_year == CASE["end_year"]
    assert report.affected_regions == CASE["affected_regions"]
    assert (
        report.working_links_before == before.working_digital_links == CASE["working_links_before"]
    )
    assert all(s.is_powered_at(report.year - 1) for s in outages.values())
    for row in CASE["observations"]:
        year = report.year + row["year_offset"]
        session.advance_to(year)
        assert report.smoke_spread_at(year) == row["spread"]
        assert report.smoke_sunlight_loss_at(year) == pytest.approx(row["sunlight_loss"])
        assert report.smoke_sunlight_loss_at(year) == pytest.approx(
            1 - session.world.disasters.transmission(year)
        )
        measured = {
            key
            for key, s in opening.items()
            if sites.at(s.slot) is s and s.industry.power_consumed > 0
        }
        assert {key for key, s in outages.items() if s.is_powered_at(year)} == measured
        assert len(measured) == row["powered"]
        assert session.snapshot().working_digital_links == row["working_links"]
    for expected in CASE["sample_settlements"]:
        site = outages[expected["region"], expected["species_id"]]
        assert site.civilization_id == expected["civilization_id"]
        assert site.power_before == pytest.approx(expected["power_before"])
        assert site.restored_year == expected["restored_year"]
        assert site.is_powered_at(report.end_year) == expected["powered_at_clearing"]


def test_emergency_shift_pays_for_crew_and_material_and_keeps_working_network_offline():
    session = modern()
    report = session.trigger_disaster("nuclear_war")
    site = next(s for s in session.world.food_web.societies.settlements if s.region == 7557)
    shop = site.industry
    initial_food = site.household_food
    original_ore = shop.ore_inventory
    shop.supply_emergency_lighting(site, report.power_outages[0].power_before, 1)
    assert (
        shop.power_consumed == 0
        and site.household_food == initial_food
        and shop.ore_inventory == original_ore
    )
    site.household_food = 0.8
    shop.supply_emergency_lighting(site, 0.0003, 1)
    load = shop.power_consumed
    assert load > 0 and shop.power_generated == load
    assert 0.8 - site.household_food == pytest.approx(0.5 * load)
    assert original_ore - shop.ore_inventory == pytest.approx(0.25 * load)
    assert shop.packets_received == shop.computer_operations == 0
    site.trained_helpers = 0
    food = site.household_food
    shop.supply_emergency_lighting(site, 0.0003, 1)
    assert shop.power_consumed == shop.power_generated == 0 and site.household_food == food


def test_quiet_control_keeps_power_and_no_smoke_appears_during_a_solar_storm():
    session = modern()
    session.advance_to(session.world.age_years + 8)
    sites = session.world.food_web.societies.settlements
    assert sum(s.industry.power_consumed > 0 for s in sites) == CASE["settlement_count"]
    assert session.snapshot().working_digital_links == CASE["working_links_before"]
    storm = session.trigger_disaster("solar_storm")
    assert storm.smoke_spread_at(storm.year) == storm.smoke_sunlight_loss_at(storm.year) == 0
    assert storm.power_outages is storm.solar_storm.settlements
    links = session.snapshot().recovery_links
    assert len(links) == CASE["working_links_before"]
    assert storm.year == CASE["year"] + 8
    assert all(not link.online and link.last_exchange_year == storm.year for link in links)
    assert all(link.observed_year == storm.year for link in links)
    lit = sum(s.industry.power_consumed > 0 for s in sites)
    assert 0 < lit < len(storm.power_outages)
    session.advance_to(storm.end_year)
    links = session.snapshot().recovery_links
    assert any(link.online and link.last_exchange_year == storm.end_year for link in links)
    assert all(link.first.powered and link.second.powered for link in links if link.online)


def test_history_records_second_outage_without_losing_first_recovery_or_rewinding_it_early():
    session = modern()
    war = session.trigger_disaster("nuclear_war")
    session.advance_to(war.year + 5)
    returning = [s for s in war.power_outages if s.is_powered_at(war.year + 5)]
    assert returning
    earlier_service = [(s, s.restored_year, s.is_powered_at(war.year + 4)) for s in returning]
    solar = session.trigger_disaster("solar_storm", setting=2)
    assert (
        0
        < sum(s.industry.power_consumed > 0 for s in session.world.food_web.societies.settlements)
        < len(returning)
    )
    session.advance_to(solar.end_year)
    current = session.snapshot()
    assert current.working_digital_links == 0  # Smoke still prevents normal terminal shifts.
    assert {s.region for s in war.power_outages if s.is_powered_at(solar.end_year)} == {
        s.region for s in current.settlements if s.power_consumed > 0
    }
    for s, restored, previously_powered in earlier_service:
        assert s.restored_year == restored
        assert s.is_powered_at(war.year + 4) == previously_powered
    session.advance_to(war.end_year)
    assert any(s.is_powered_at(war.end_year) for s in returning)
    memory = io.BytesIO()
    session.save(memory)
    replay = PlanetsSession.load(io.BytesIO(memory.getvalue()))
    assert replay.world.disaster_history[0].power_outages == war.power_outages
    earlier = replay.replay_to(war.year + 2)
    assert all(s.restored_year is None for s in earlier.world.disaster_history[0].power_outages)


def test_coarse_and_yearly_advances_match():
    coarse = modern()
    annual = modern()
    r = coarse.trigger_disaster("nuclear_war")
    other = annual.trigger_disaster("nuclear_war")
    coarse.advance_to(r.end_year)
    for year in range(r.year + 1, r.end_year + 1):
        annual.advance_to(year)
    assert r.power_outages == other.power_outages
    assert annual.snapshot() == coarse.snapshot()


def test_post_smoke_service_and_live_packets_match_shared_replay():
    session = modern()
    war = session.trigger_disaster("nuclear_war")
    session.advance_to(war.end_year)
    expected = CASE["post_smoke"]
    dark = {
        (o.region, o.species_id) for o in war.power_outages if not o.is_powered_at(war.end_year)
    }
    assert war.checking_service_recovery
    assert len(dark) == expected["dark_at_clearing"]
    ever = set()
    sites = session.world.food_web.societies
    seen = {r["years_after_clearing"]: r for r in expected["observations"]}
    first = expected["first_link"]
    first_exchange = None
    for elapsed in range(101):
        session.advance_to(war.end_year + elapsed)
        powered = {
            (s.region, s.species_id) for s in sites.settlements if s.industry.power_consumed > 0
        }
        ever.update(powered & dark)
        if elapsed not in seen:
            continue
        row = seen[elapsed]
        snapshot = session.snapshot()
        assert len(ever) == row["formerly_dark_ever_powered"]
        assert len(powered & dark) == row["formerly_dark_powered"]
        assert len(powered) == row["total_powered"]
        assert snapshot.working_digital_links == row["working_links"]
        ports = [
            (s.industry.population, s.industry.regional_port)
            for s in sites.settlements
            if s.industry.regional_port is not None
        ]
        assert sum(p.contacts_made > 0 for _, p in ports) == row["contact_workshops"]
        assert sum(p.contacts_exported > 0 for _, p in ports) == row["contact_exporters"]
        assert sum(p.supplied_contacts > 0 for _, p in ports) == row["contact_importers"]
        shipped = sum(n * p.contacts_exported for n, p in ports)
        received = sum(n * p.supplied_contacts for n, p in ports)
        assert received == pytest.approx(shipped, rel=1e-12, abs=1e-25)
        if snapshot.working_digital_links and first_exchange is None:
            first_exchange = elapsed
            a = next(
                s
                for s in sites.settlements
                if s.region == first["region_a"] and s.species_id == first["species_id"]
            )
            b = sites.site_in_region(a, first["region_b"])
            assert (
                a.industry.last_packet_peer == b.region and b.industry.last_packet_peer == a.region
            )
            assert a.industry.sent_packet_value == b.industry.last_packet_value == first["sent_a"]
            assert b.industry.sent_packet_value == a.industry.last_packet_value == first["sent_b"]
            for site in (a, b):
                assert site.industry.computer_operations > 0 and site.industry.port_operating
                assert site.industry.packets_sent > 0 and site.industry.packets_received > 0
    assert first_exchange == first["years_after_clearing"]
    sample = CASE["link_evidence_sample"]
    ends = sample["terminals"]
    link = next(
        r
        for r in session.snapshot().recovery_links
        if r.species_id == sample["species_id"]
        and (r.first.region, r.second.region) == tuple(end["region"] for end in ends)
    )
    assert link.observed_year == war.end_year + sample["years_after_clearing"]
    assert link.last_exchange_year == war.end_year + sample["last_exchange_after_clearing"]
    assert link.online is sample["online"]
    for end, expected_end in zip((link.first, link.second), ends, strict=True):
        assert end.inhabited is expected_end["inhabited"] and end.powered is expected_end["powered"]
        assert end.repair_coverage == pytest.approx(expected_end["repair_coverage"])
        deliveries = expected_end["deliveries"]
        assert [d.sender_region for d in end.deliveries] == [d["sender_region"] for d in deliveries]
        assert [d.repair_share for d in end.deliveries] == pytest.approx(
            [d["repair_share"] for d in deliveries]
        )
    # The receipt is the historical clearing observation even after the city recovers.
    assert dark == {
        (o.region, o.species_id) for o in war.power_outages if not o.is_powered_at(war.end_year)
    }
    assert (
        sum(
            session.world.food_web.current_outage_power(o) is True
            for o in war.power_outages
            if (o.region, o.species_id) in dark
        )
        == seen[100]["formerly_dark_powered"]
    )
    capture = io.BytesIO()
    session.save(capture)
    loaded = PlanetsSession.load(io.BytesIO(capture.getvalue()))
    assert loaded.snapshot() == session.snapshot()
    earlier = loaded.replay_to(war.end_year)
    assert earlier.snapshot().working_digital_links == 0
    earlier.advance_to(war.end_year + 1)
    assert earlier.snapshot().working_digital_links == seen[1]["working_links"]


def test_post_smoke_solar_blackout_and_sparse_later_reviews(monkeypatch):
    session = modern()
    war = session.trigger_disaster("nuclear_war")
    session.advance_to(war.end_year + 1)
    ports = [
        s.industry.regional_port
        for s in session.world.food_web.societies.settlements
        if s.industry.power_consumed > 0 and s.industry.regional_port
    ]
    assert any(p.contacts_made > 0 for p in ports)
    assert any(p.supplied_contacts > 0 for p in ports)
    disasters = session.world.disasters
    dates = []
    original = disasters._light_sites

    def record(world, event, year, *, recover_links=False):
        if recover_links:
            dates.append(year)
        return original(world, event, year, recover_links=recover_links)

    monkeypatch.setattr(disasters, "_light_sites", record)
    storm = session.trigger_disaster("solar_storm", setting=2)
    rows = session.snapshot().recovery_links
    assert len(rows) == CASE["working_links_before"]
    assert all(not row.online and row.observed_year == storm.year for row in rows)
    powered = {s.region for s in session.snapshot().settlements if s.power_consumed > 0}
    assert 0 < len(powered) < len(storm.power_outages)
    for row in rows:
        for end in (row.first, row.second):
            assert end.powered == (end.region in powered)
            assert end.repair_coverage is None and not end.deliveries
    assert all(p.contacts_made == p.contacts_exported == p.supplied_contacts == 0 for p in ports)
    session.advance_to(storm.end_year)
    assert session.snapshot().working_digital_links > 0
    session.advance_to(war.end_year + 10000)
    assert len(dates) == len(set(dates))  # One paid shift per year across both reports.
    assert [y - storm.year for y in dates if y > storm.year + 100] == [
        200,
        400,
        800,
        1600,
        3200,
        6400,
    ]


def test_a_lit_lamp_cannot_substitute_for_terminal_power_or_food_for_both_crews():
    session = modern()
    war = session.trigger_disaster("nuclear_war")
    session.advance_to(war.end_year)
    culture = session.world.food_web.societies
    pair = CASE["post_smoke"]["first_link"]
    a = next(
        s
        for s in culture.settlements
        if s.region == pair["region_a"] and s.species_id == pair["species_id"]
    )
    b = culture.site_in_region(a, pair["region_b"])
    for site in (a, b):
        site.household_food = 0.8
        site.industry.supply_emergency_lighting(site, 0.0003, 0.01)
        assert site.industry.power_consumed > 0
    contacts = a.industry.regional_port.contacts, b.industry.regional_port.contacts
    a.industry.restart_district_link(a, b, 0.01)
    assert a.industry.packets_sent == b.industry.packets_sent == 0
    b.household_food = 0.55
    a.industry.restart_district_link(a, b, 1.0)
    assert a.industry.packets_sent == b.industry.packets_sent == 0
    assert contacts == (a.industry.regional_port.contacts, b.industry.regional_port.contacts)
    b.household_food = 0.8
    a.industry.restart_district_link(a, b, 1.0)
    assert a.industry.packets_sent == b.industry.packets_received == 1
    assert a.household_food < 0.8 and b.household_food < 0.8
    assert (
        a.industry.regional_port.contacts < contacts[0]
        and b.industry.regional_port.contacts < contacts[1]
    )


def test_workshop_pays_for_contacts_and_preserves_working_circuit_stock():
    from heaton_life.planet.simulator.crafts import PlanetsRegionalPort
    from heaton_life.planet.simulator.industry import PlanetsIndustry

    shop = PlanetsIndustry()
    shop._site_population = 2
    shop._machine = shop._instrument = 0.1
    shop._generator = 0.2
    shop._food = shop._labor = shop._ore = 0.1
    shop.power_consumed = 0.00014
    shop.regional_port = port = PlanetsRegionalPort()
    port.lesson_from, port.technicians = 0, 0.01
    metal = shop.configure_metalworking(0)
    metal.conductor_mass = 0.15 * shop.population * 0.0004
    shop._circuits = 0.00035 + 0.0002

    for instrument, light in ((0.0, 1.0), (0.1, 0.01)):
        shop._instrument = instrument
        shop.make_replacement_contacts(0.001, light)
        assert port.contacts_made == port.contacts == 0
    shop.make_replacement_contacts(0.001, 1.0)
    made = port.contacts_made
    assert made == pytest.approx(0.0006)
    assert port.contacts == made
    ore = 1.05 / 0.78
    labor = made * (0.55 + ore)
    assert shop._ore == pytest.approx(0.1 - ore * made)
    assert shop._labor == pytest.approx(0.1 - labor)
    assert shop._food == pytest.approx(0.1 - 0.25 * labor)
    assert shop.power_consumed == pytest.approx(0.00014 + made * (0.28 + 0.32 * ore))
    assert metal.conductor_mass == pytest.approx(0.0)
    assert shop._circuits == pytest.approx(0.00035)
    shop.make_replacement_contacts(0.001, 1.0)
    assert port.contacts == pytest.approx(made)


@pytest.mark.parametrize("distance", [1, 2])
def test_contact_trade_pays_both_crews_and_freight_with_no_digital_link(distance):
    from heaton_life.planet.simulator.crafts import PlanetsRegionalPort
    from heaton_life.planet.simulator.industry import PlanetsIndustry

    seller, buyer = PlanetsIndustry(), PlanetsIndustry()
    for shop, population in ((seller, 5), (buyer, 2)):
        shop._site_population = population
        shop.regional_port = PlanetsRegionalPort()
        shop.power_consumed = 0.00014
        shop._food = shop._labor = shop._ore = 0.1
        shop._freight = 0.02
    a, b = seller.regional_port, buyer.regional_port
    a.contacts, b.contacts = 0.003, 0.0001
    buyer._freight = 0
    seller.ship_replacement_contacts(buyer, 0.0025, 0.002, distance=distance)
    assert a.contacts_exported == b.supplied_contacts == 0
    buyer._freight = 0.004
    seller.ship_replacement_contacts(buyer, 0.0025, 0.002, distance=distance)
    purchased = min(0.00125, 0.004 / (2 * distance))
    assert a.contacts == pytest.approx(0.003 - purchased * buyer.population / seller.population)
    assert b.contacts == pytest.approx(0.0001 + purchased)
    exported, imported = a.contacts_exported, b.supplied_contacts
    assert exported * seller.population == pytest.approx(imported * buyer.population)
    assert seller._ore == pytest.approx(0.1 + exported)
    assert buyer._ore == pytest.approx(0.1 - imported)
    for shop, quantity, initial_freight in ((seller, exported, 0.02), (buyer, imported, 0.004)):
        assert shop._freight == pytest.approx(initial_freight - 2 * distance * quantity)
        assert shop._labor == pytest.approx(0.1 - quantity)
        assert shop._food == pytest.approx(0.1 - 0.25 * quantity)
        assert shop.packets_sent == shop.packets_received == 0


@pytest.mark.parametrize("relative_shortage, should_connect", [(1.2e-15, True), (1e-10, False)])
def test_terminal_can_use_the_last_contacts_without_overdrawing(relative_shortage, should_connect):
    session = modern()
    sites = session.world.food_web.societies
    a = next(s for s in sites.settlements if s.industry.last_packet_peer > s.region)
    b = sites.site_in_region(a, a.industry.last_packet_peer)
    for site in (a, b):
        site.industry.interrupt_for_impact()
        site.household_food = 1.0
        site.industry.supply_emergency_lighting(site, 0.0003, 1.0)
    x, y = a.industry, b.industry
    required = 0.00020 * y.population / x.population
    held = required * (1 - relative_shortage)
    x.regional_port.contacts = held
    y.regional_port.contacts = 0.01
    x.restart_district_link(a, b, 1)
    if should_connect:
        assert x.packets_received == y.packets_received == 1
        assert x.regional_port.shipped == y.regional_port.received == held * x.population
        assert 0 <= x.regional_port.contacts < 1e-19
    else:
        assert x.packets_received == y.packets_received == 0
        assert x.regional_port.contacts == held


@pytest.mark.parametrize(
    "donor_stock, middle_powered, expected_distant",
    [(0.0006, True, 0), (0.001, True, 0.0004), (0.001, False, 0)],
)
def test_direct_buyers_go_first_and_distant_orders_need_a_powered_middle(
    donor_stock, middle_powered, expected_distant
):
    from types import SimpleNamespace

    from heaton_life.planet.simulator.crafts import PlanetsRegionalPort
    from heaton_life.planet.simulator.disasters import PlanetsDisasters
    from heaton_life.planet.simulator.societies import PlanetsSocieties

    culture = PlanetsSocieties(5)
    sites = [culture.add(i, i, 1, "Mammals") for i in range(5)]
    distant, partner, middle, supplier, adjacent = sites
    web = SimpleNamespace(societies=culture, neighbors=[[1, 2], [0], [0, 3], [2, 4], [3]])
    for site in sites:
        site.stock = site.trained_helpers = site.household_food = 1.0
        shop = site.industry
        shop._site_population = 1
        shop.power_consumed = 0.00014
        shop._ore = 0.1
        shop.regional_port = PlanetsRegionalPort()
        shop.regional_port.technicians = 0.01
    partner.industry.regional_port.contacts = 0.0002
    supplier.industry.regional_port.contacts = donor_stock
    event = SimpleNamespace(
        district_pairs=[(distant, partner), (supplier, adjacent)],
        lighting_sites={s: SimpleNamespace(region=s.region) for s in sites},
    )
    powered = set(sites) if middle_powered else set(sites) - {middle}
    PlanetsDisasters._supply_and_operate_ports(web, event, powered, 1)
    assert adjacent.industry.regional_port.supplied_contacts == pytest.approx(0.0004)
    assert distant.industry.regional_port.supplied_contacts == pytest.approx(expected_distant)


@pytest.mark.parametrize(
    "neighbor_freight, expected_delivery, connects",
    [
        (0.0024, 0.0002, True),
        (0.0022, 0.0001, False),
    ],
)
def test_neighbor_can_resell_distant_arrivals_with_its_remaining_freight(
    neighbor_freight, expected_delivery, connects
):
    from types import SimpleNamespace

    from heaton_life.planet.simulator.crafts import PlanetsRegionalPort
    from heaton_life.planet.simulator.disasters import PlanetsDisasters
    from heaton_life.planet.simulator.societies import PlanetsSocieties

    culture = PlanetsSocieties(4)
    sites = [culture.add(i, i, 1, "Birds") for i in range(4)]
    buyer, neighbor, middle, supplier = sites
    web = SimpleNamespace(societies=culture, neighbors=[[1], [0, 2], [1, 3], [2]])
    event = SimpleNamespace(
        district_pairs=[(buyer, neighbor)],
        lighting_sites={s: SimpleNamespace(region=s.region) for s in sites},
    )
    for site in sites:
        site.stock = site.trained_helpers = site.household_food = 1.0
        shop = site.industry
        shop._site_population = 1
        shop._generator = shop._ore = 0.1
        shop.power_consumed = 0.00014
        shop.regional_port = port = PlanetsRegionalPort()
        port.generation = port.mounted = port.frames = port.technicians = 0.01
        port.lesson_from = 0
    supplier.industry.regional_port.contacts = 0.0004
    neighbor.trained_helpers = 2 * (neighbor_freight + 0.00014)

    PlanetsDisasters._supply_and_operate_ports(web, event, set(sites), 1)

    assert supplier.industry.regional_port.contacts_exported == pytest.approx(0.0004)
    assert middle.industry.regional_port.supplied_contacts == 0
    assert neighbor.industry.regional_port.supplied_contacts == pytest.approx(0.0004)
    assert neighbor.industry.regional_port.contacts_exported == pytest.approx(expected_delivery)
    assert buyer.industry.regional_port.supplied_contacts == pytest.approx(expected_delivery)
    assert buyer.industry.packets_received == neighbor.industry.packets_received == int(connects)


def terminal_pair():
    from types import SimpleNamespace

    from heaton_life.planet.simulator.crafts import PlanetsRegionalPort
    from heaton_life.planet.simulator.societies import PlanetsSocieties

    culture = PlanetsSocieties(2)
    a, b = [culture.add(i, i, 1, "Birds") for i in range(2)]
    for site in (a, b):
        site.household_food = site.stock = 1
        site.trained_helpers = 0.0017
        shop = site.industry
        shop._site_population = 1
        shop.power_consumed = 0.00014
        shop._generator = shop._ore = 0.1
        shop.regional_port = port = PlanetsRegionalPort()
        port.generation = port.mounted = port.frames = port.technicians = 0.001
        port.lesson_from = 0
    web = SimpleNamespace(societies=culture, neighbors=[[1], [0]])
    event = SimpleNamespace(
        district_pairs=[(a, b)],
        lighting_sites={s: SimpleNamespace(region=s.region) for s in (a, b)},
    )
    return a, b, web, event


@pytest.mark.parametrize("peer_can_operate", [True, False])
def test_terminal_operators_and_their_meals_take_priority_over_milling(peer_can_operate):
    from heaton_life.planet.simulator.disasters import PlanetsDisasters

    a, b, web, event = terminal_pair()
    for site in (a, b):
        shop = site.industry
        shop._machine = shop._instrument = 0.1
        shop.configure_metalworking(0).conductor_mass = 1
        shop.regional_port.contacts = 0.0002
    if not peer_can_operate:
        b.industry.regional_port.mounted = 0
    PlanetsDisasters._supply_and_operate_ports(web, event, {a, b}, 1)
    opening_labor = (a.trained_helpers - 2 * 0.00014) * 0.5
    terminal_labor = 0.00055 if peer_can_operate else 0
    terminal_freight = 0.0004 if peer_can_operate else 0
    expected_made = (opening_labor - terminal_labor) / (0.55 + 1.05 / 0.78)
    for site in (a, b):
        shop = site.industry
        assert shop.regional_port.contacts_made == pytest.approx(expected_made)
        assert shop.packets_received == int(peer_can_operate)
        assert shop.regional_port.freight == pytest.approx(terminal_freight)
        assert site.household_food == pytest.approx(1 - 0.25 * (opening_labor + terminal_freight))


def test_contact_trade_uses_only_freight_left_after_both_terminals_are_staffed():
    from heaton_life.planet.simulator.disasters import PlanetsDisasters

    a, b, web, event = terminal_pair()
    a.industry.regional_port.contacts = 0.001
    b.industry.regional_port.contacts = 0.0001
    PlanetsDisasters._supply_and_operate_ports(web, event, {a, b}, 1)
    opening_freight = (a.trained_helpers - 2 * 0.00014) * 0.5
    traded = (opening_freight - 0.0004) / 2
    assert (
        a.industry.regional_port.contacts_exported
        == b.industry.regional_port.supplied_contacts
        == pytest.approx(traded)
    )
    for site in (a, b):
        assert site.industry.packets_received == 1
        assert site.household_food == pytest.approx(1 - 0.25 * (0.00055 + traded + opening_freight))
    assert a.industry.sent_packet_value == b.industry.last_packet_value


def test_underwater_terminal_reserves_real_seal_work_and_does_not_file_hypothetical_orders():
    a, *_ = terminal_pair()
    shop = a.industry
    metal = shop.configure_metalworking(0.2)
    with shop._recovery_crew(a):
        assert shop._terminal_reservation(0.0002, 1) is None
        assert shop.unfilled_insulator_order == 0
        metal.insulator_mass = 0.01
        freight, labor = shop._terminal_reservation(0.0002, 1)
        seal_work = 1.5 * (
            shop._sleeve_per_unit * shop._port_seals_due(shop.regional_port, shop._terminal_power)
        )
        assert labor == pytest.approx(0.00055 + seal_work)
        balances = shop._freight, shop._labor, shop._food
        with shop._reserve_terminal_shift(freight, labor):
            assert shop._food == balances[2] - 0.25 * labor
            assert shop.available_fitting_labor == balances[1] - labor
            assert shop._freight == balances[0] - freight
        assert (shop._freight, shop._labor, shop._food) == balances
    assert a.household_food == 1


def test_only_original_settlements_at_their_recorded_sites_can_reconnect():
    from heaton_life.planet.simulator.disasters import PlanetsDisasters

    a, b, web, event = terminal_pair()
    for site in (a, b):
        site.industry.regional_port.contacts = 0.002
    event.lighting_sites[b].region = b.region + 1
    PlanetsDisasters._supply_and_operate_ports(web, event, {a, b}, 1)
    assert a.industry.packets_received == b.industry.packets_received == 0
