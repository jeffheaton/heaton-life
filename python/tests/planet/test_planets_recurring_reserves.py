"""The annual service clock should sustain reserves without production ticks."""

import io

import pytest

from heaton_life.planet import PlanetsSession
from heaton_life.planet.simulator.industry import PlanetsIndustry
from heaton_life.planet.simulator.network_service import maintain_networks
from heaton_life.planet.simulator.survey import _open_workshop


def _network():
    web = PlanetsSession.create("solar-earth", 20005).world.food_web
    web.year = 100
    culture = web.societies
    for region in range(6):
        site = culture.add(region, region, 1, "Mammals", survey_name="A")
        site.local_level = 3
        site.stock = 1.0
        site.trained_helpers = 0.15
        site.managed_harvest = 0.12
        site.mineral_access = 0.9
        site.renewal_surplus = 0.02
        site.industry._message_shift_year = 100
        _open_workshop(site, 9)
        culture.report(100, site, 9, "Commissioned terminal")
    for a, b in zip(culture.sites[::2], culture.sites[1::2], strict=True):
        PlanetsIndustry.operate_district_link(a.industry, b.industry)
        assert a.industry.packets_received == 1
    culture.current_level = 9
    return web


@pytest.mark.parametrize("split", [True, False])
def test_first_fully_backed_year_is_independent_of_observation_dates(split):
    web = _network()
    culture = web.societies
    events, losses = [], []
    culture.changed.append(events.append)
    if split:
        for year in (101, 149, 230, 349):
            maintain_networks(web, year, losses.append)
        assert not events
        assert culture.sites[0].planetary_readiness == pytest.approx(0.996)
    maintain_networks(web, 10000, losses.append)
    assert not losses
    assert [(e.year, e.previous_level, e.level) for e in events] == [(350, 9, 10)] * 6
    assert culture.current_level == 10
    for site in culture.sites:
        shop = site.industry
        port = shop.regional_port
        assert shop._grid_parts == 0.001
        assert (site.coordinated_links, site.coordinated_reach) == (3, 4)
        assert shop._last_exchange_year == 10000
        assert port.fitting_time == pytest.approx(0.000414)
        assert port.paid_power == pytest.approx(0.000302)
        assert shop.power_consumed > port.paid_power


@pytest.mark.parametrize("resource", ["generation", "technicians", "surplus"])
def test_service_can_pay_for_messages_without_rotating_reserves(resource):
    web = _network()
    culture = web.societies
    first, peer = culture.sites[:2]
    port = first.industry.regional_port
    events = []
    culture.changed.append(events.append)
    maintain_networks(web, 200)
    # These crews can stay online but cannot cover a recycling shift.
    if resource == "generation":
        port.generation = 0.0005
    elif resource == "technicians":
        # Enough for either job on its own, short if both draw from the same crew.
        port.technicians = 0.00042
    else:
        first.renewal_surplus = 0.002
    maintain_networks(web, 350)
    assert not events
    assert first.planetary_readiness == pytest.approx(0.4)
    assert peer.planetary_readiness == 1
    assert not peer.planetary_link_ready
    assert port.paid_power == pytest.approx(0.0003)
    assert first.industry._last_exchange_year == 350
    port.generation, port.technicians, first.renewal_surplus = 0.006, 0.015, 0.02
    maintain_networks(web, 1000)
    assert [(e.year, e.level) for e in events] == [(500, 10)] * 6


@pytest.mark.parametrize("failure", [350, 351])
def test_reserves_count_only_while_both_terminals_are_online(failure):
    web = _network()
    culture = web.societies
    # The first pair has a head start and reaches full stock in year 250.
    for site in culture.sites[:2]:
        site.industry._grid_parts = 0.0004
    culture.sites[0]._farm_lapse = failure
    events = []
    culture.changed.append(events.append)
    maintain_networks(web, 1000)
    gained = [e.year for e in events if e.level == 10]
    assert gained == ([350] * 6 if failure == 351 else [])
    assert culture.current_level == 9
    assert not culture.sites[0].planetary_link_ready
    assert all(s.current_level == 9 for s in culture.sites[2:])


def test_modern_earth_can_maintain_all_six_grids_between_production_shifts():
    session = PlanetsSession.create("earth-modern", 58104)
    start = session.opening_year
    session.advance_to(start + 249)
    before = session.snapshot()
    assert before.current_level == 9
    assert not any(s.planetary_link_ready for s in before.settlements)
    assert max(s.planetary_readiness for s in before.settlements) == pytest.approx(0.996)

    save = io.BytesIO()
    session.save(save)
    save.seek(0)
    replay = PlanetsSession.load(save)
    events = []
    culture = replay.world.food_web.societies
    culture.changed.append(events.append)
    replay.advance_to(start + 250)
    snapshot = replay.snapshot()
    planetary = [s for s in snapshot.settlements if s.current_level == 10]
    assert len(planetary) == 1954
    assert len({s.civilization_id for s in planetary}) == 6
    for site in planetary:
        assert site.planetary_link_ready
        assert site.coordinated_links >= culture.REQUIRED_LINKS
        assert site.coordinated_reach == culture.required_reach(snapshot.sectors)

    direct = PlanetsSession.create("earth-modern", 58104)
    direct.advance_to(start + 10_000)
    replay.advance_to(start + 10_000)
    assert [e.year for e in events if e.level == 10] == [start + 250] * 1954
    assert not any(e.previous_level == 10 for e in events)
    final = replay.snapshot()
    assert sum(c.current_level == 10 for c in final.civilization_levels) == 6
    assert direct.snapshot() == final
    assert direct.satellite_benefits == replay.satellite_benefits
