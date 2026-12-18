"""Paid instruction across operating ports, shared with PlanetsFarmTrainingTests."""

import pytest

from heaton_life.planet.simulator.industry import PlanetsIndustry
from heaton_life.planet.simulator.societies import PlanetsSettlement
from heaton_life.planet.simulator.survey import _open_workshop

YEAR = 500
REPLACEMENTS = 0.0625 * (0.05 - 0.03)
TUITION = 0.04 * REPLACEMENTS


def _town(connected=True):
    town = PlanetsSettlement(0, 0, 1, "Birds", None)
    town.stock = 1.0
    town.trained_helpers = 0.0625
    town.current_level = 9
    town.productive_harvests = 2
    town.nursery = town.managed_harvest = town.labor = 0.1
    town.reserve = 0.2
    town.apprentices = 2 * REPLACEMENTS
    town.industry._message_shift_year = YEAR
    _open_workshop(town, 9)
    peer = None
    if connected:
        peer = PlanetsSettlement(1, 1, 1, "Birds", None)
        peer.stock = 1.0
        peer.industry._message_shift_year = YEAR
        _open_workshop(peer, 9)
        PlanetsIndustry.operate_district_link(town.industry, peer.industry)
    assert town.industry.regional_port.operating == connected
    return town, peer


def test_two_classes_can_pay_for_reinforcement_but_the_lesson_still_expires():
    town, peer = _town()
    offline, _ = _town(False)
    no_students, _ = _town()
    no_students.industry.regional_port.students = 0.0
    for site in (town, offline, no_students):
        site.renew_farming(YEAR, peer=peer)

    # At exactly two classes the chance of missing the skill drops from 1/5 to 1/25.
    assert offline._farm_lapse == 21_970
    assert town._farm_lapse == 108_021
    assert offline.renewal_surplus == pytest.approx(0.03295, abs=1e-12)
    assert offline.renewal_surplus - town.renewal_surplus == pytest.approx(TUITION, abs=1e-12)
    assert no_students.renewal_surplus == offline.renewal_surplus
    assert no_students._farm_lapse == offline._farm_lapse


@pytest.mark.parametrize(
    ("cohorts", "due"), [(0, 21_970), (0.5, 27_348), (1, 43_483), (1.5, 70_373), (3, 108_021)]
)
def test_remote_instructors_are_limited_by_their_own_maintenance(cohorts, due):
    town, peer = _town()
    port = peer.industry.regional_port
    port.technicians = port.fitting_time + cohorts * REPLACEMENTS
    town.renew_farming(YEAR, peer=peer)
    assert town._farm_lapse == due
    tuition = TUITION if cohorts else 0
    assert town.renewal_surplus == pytest.approx(0.03295 - tuition, abs=1e-12)


def test_an_unavailable_partner_cannot_teach():
    town, peer = _town()
    peer.industry.regional_port.paid_power = 0
    town.renew_farming(YEAR, peer=peer)
    assert town._farm_lapse == 21_970
    assert town.renewal_surplus == pytest.approx(0.03295, abs=1e-12)


def test_a_partial_second_class_cannot_hire_network_instructors():
    town, peer = _town()
    town.apprentices = 1.999 * REPLACEMENTS
    town.renew_farming(YEAR, peer=peer)
    assert town.renewal_surplus == pytest.approx(0.03295, abs=1e-12)
    assert town._farm_lapse == 21_953


def test_reinforcement_must_leave_more_than_the_minimum_farm_surplus():
    town, peer = _town()
    # After two tuition payments the farm would have exactly .01 left.
    town.field_tending = 0.4 * town.managed_harvest - (0.007 + 2 * TUITION + 0.01)
    town.renew_farming(YEAR, peer=peer)
    assert town.renewal_surplus == pytest.approx(0.01 + TUITION, abs=1e-12)
    assert town._farm_lapse == 21_970

    town.field_tending -= 0.00001
    town.renew_farming(YEAR, peer=peer)
    assert town.renewal_surplus == pytest.approx(0.01001, abs=1e-12)
    assert town._farm_lapse == 108_021
