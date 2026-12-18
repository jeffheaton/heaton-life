"""Paid network operation and loss of one endpoint, shared with PlanetsNetworkServiceTests."""

import io

from heaton_life.planet import PlanetsSession
from heaton_life.planet.simulator.network_service import maintain_networks


def test_paid_service_is_independent_of_step_size_and_needs_training_at_both_ends():
    w = PlanetsSession.create("earth-modern", 20005)
    year = w.opening_year
    count = w.snapshot().working_digital_links
    culture = w.world.food_web.societies
    a = next(s for s in culture.settlements if s.current_level == 9)
    b = culture.site_in_region(a, a.industry.last_packet_peer)
    pair = (a, b)

    def balances(site):
        shop = site.industry
        return shop.food_inventory, shop.ore_inventory, shop.regional_port.contacts

    opening = [balances(s) for s in pair]
    w.advance_to(year + 73)
    save = io.BytesIO()
    w.save(save)
    w.advance_to(year + 100)
    save.seek(0)
    replay = PlanetsSession.load(save)
    for n in range(74, 101):
        replay.advance_to(year + n)
    reloaded = replay.world.food_web.societies
    for site, initial in zip(pair, opening, strict=True):
        shop = site.industry
        twin = next(
            s
            for s in reloaded.settlements
            if s.region == site.region and s.species_id == site.species_id
        )
        assert balances(site) == balances(twin)
        assert shop.sent_packet_value & 1023 == round(1023 * shop.ore_inventory)
        assert all(0 <= x <= y for x, y in zip(balances(site), initial, strict=True))
        assert shop._last_exchange_year == year + 100 and shop.power_consumed > 0
    assert w.snapshot().working_digital_links == count

    # An empty class at one end prevents a renewal at both. Do not charge either side.
    paid = [balances(s) for s in pair]
    a.industry.regional_port.students = 0
    w.advance_to(year + 101)
    assert w.snapshot().working_digital_links == count - 1
    assert [balances(s) for s in pair] == paid
    for site in pair:
        assert site.industry._last_exchange_year == year + 100
        assert site.current_level < 9 and site.industry.power_consumed == 0


def test_network_renewal_spends_new_production_and_only_draws_the_shortfall():
    w = PlanetsSession.create("earth-modern", 20005)
    year = w.opening_year
    web = w.world.food_web
    culture = web.societies
    a = next(s for s in culture.settlements if s.current_level == 9)
    b = culture.site_in_region(a, a.industry.last_packet_peer)
    pair = (a, b)

    def balances(site):
        shop = site.industry
        return shop.food_inventory, shop.ore_inventory, shop.regional_port.contacts

    for site in pair:
        site.renewal_surplus = 0.02
        site.mineral_access = 0.9
    opening = [balances(s) for s in pair]
    maintain_networks(web, year + 5000)
    assert opening == [balances(s) for s in pair]
    for site in pair:
        shop = site.industry
        assert shop._last_exchange_year == year + 5000
        assert shop.regional_port.contacts_made > 0
        assert shop.power_consumed > shop.regional_port.paid_power

    # A smaller surplus still pays part of each year's bill. The other end is independent.
    a.renewal_surplus = 0.002
    maintain_networks(web, year + 5001)
    part = balances(a)
    assert balances(b) == opening[1]
    assert a.industry.regional_port.contacts_made > 0
    a.mineral_access = 0.0
    maintain_networks(web, year + 5002)
    assert a.industry.regional_port.contacts_made == 0
    for before, middle, after in zip(opening[0], part, balances(a), strict=True):
        assert 0 < before - middle < middle - after
    assert balances(b) == opening[1]

    # Once stored contacts run out, spare boards are useful only with power for milling.
    maintain_networks(web, year + 5150)
    assert a.industry.regional_port.contacts == 0
    assert a.industry.regional_port.contacts_made > 0
    a.industry.regional_port.generation = a.industry.regional_port.paid_power
    maintain_networks(web, year + 5151)
    for site in pair:
        assert site.industry._last_exchange_year == year + 5150
        assert site.current_level < 9


def test_drought_forces_the_damaged_terminal_to_spend_stores_without_retiring_its_crew():
    world = PlanetsSession.create("earth-modern", 20005)
    year = world.opening_year
    web = world.world.food_web
    culture = web.societies
    a = next(s for s in culture.settlements if s.current_level == 9)
    b = culture.site_in_region(a, a.industry.last_packet_peer)
    a.mineral_access = b.mineral_access = 0.9
    lapse, surplus = a._farm_lapse, a.renewal_surplus
    assert surplus > 0 and lapse > year + 25

    def balances(site):
        shop = site.industry
        return shop.food_inventory, shop.ore_inventory, shop.regional_port.contacts

    opening, unaffected = balances(a), balances(b)
    # Apply the annual crop loss at one endpoint, isolating it from migration and relief.
    for i in range(1, 25):
        maintain_networks(web, year + i)
        if i == 1:
            assert opening == balances(a)
        web.disturb_regions(year + i, {a.region: 1.0}, "megadrought", 1 - (i - 0.5) / 40)

    # The crop no longer covers field operations. Working terminals must spend stored supplies.
    assert 0.4 * a.managed_harvest < 0.007 * a.stock
    assert a._farm_lapse == lapse and a.renewal_surplus == surplus
    food, ore, contacts = balances(a)
    maintain_networks(web, year + 25)
    assert a.industry._last_exchange_year == b.industry._last_exchange_year == year + 25
    assert a.industry.food_inventory < food and a.industry.regional_port.contacts < contacts
    assert abs(ore - a.industry.ore_inventory - 0.25 * 0.00030) < 1e-12
    assert a.industry.regional_port.contacts_made == 0
    assert balances(b) == unaffected and b.industry.regional_port.contacts_made > 0


def test_emergency_service_cannot_renew_an_expired_farm_crew():
    world = PlanetsSession.create("earth-modern", 20005)
    culture = world.world.food_web.societies
    site = next(s for s in culture.settlements if 4700 < s.region < 4850 and s.current_level == 9)
    peer = culture.site_in_region(site, site.industry.last_packet_peer)
    year = world.opening_year
    # Move the existing training term so it expires on the second annual repair shift.
    term = site._farm_lapse - year
    site.renew_farming(year + 2 - term, surveyed=True, peer=peer)
    assert site.renewal_surplus > 0 and site._farm_lapse == year + 2
    world.trigger_disaster("solar_storm", setting=2)
    world.advance_to(year + 1)
    assert site.current_level == 9 and site.industry.power_consumed > 0
    assert site.industry._last_exchange_year == year + 1
    for offset in (2, 3, 5):
        world.advance_to(year + offset)
        assert site.farm_crew_unavailable(year + offset)
        assert site.current_level < 3 and site.industry.power_consumed == 0
        assert site.industry._last_exchange_year == peer.industry._last_exchange_year == year + 1
        assert peer.current_level < 9 and peer.industry.power_consumed > 0
