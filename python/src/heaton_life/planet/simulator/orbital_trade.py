"""Surplus contact orders over satellite service and physical freight routes."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from typing import TYPE_CHECKING

from .crafts import _covers_order
from .industry import PlanetsIndustry

if TYPE_CHECKING:
    from .food_web import PlanetsFoodWeb
    from .power_outages import _RecoveryLinks
    from .societies import PlanetsSettlement


def _powered(site: PlanetsSettlement) -> bool:
    return site.stock > 0 and site.industry.power_consumed > 0


def orbital_sources(
    web: PlanetsFoodWeb, buyer: PlanetsSettlement, minimum: int, *, require_power: bool
) -> Iterator[tuple[PlanetsSettlement, int]]:
    """Repair vans can cross inhabited districts with a dark grid."""
    culture = web.societies
    if culture is None:
        return
    seen = {buyer.region}
    frontier = [buyer.region]
    for distance in range(1, 6):
        if not frontier:
            break
        following = []
        for stop in frontier:
            for region in web.neighbors[stop]:
                if region in seen:
                    continue
                seen.add(region)
                site = culture.site_in_region(buyer, region)
                if (
                    site is not None
                    and site.civilization_id == buyer.civilization_id
                    and site.stock > 0
                    and (not require_power or site.industry.power_consumed > 0)
                ):
                    following.append(region)
        frontier = following
        if distance >= minimum:
            frontier.sort()
            for region in frontier:
                source = culture.site_in_region(buyer, region)
                if source is not None:
                    yield source, distance


def seek_remote_contacts(
    web: PlanetsFoodWeb,
    buyer: PlanetsSettlement,
    target: float,
    year: int,
    *,
    emergency: Mapping[PlanetsSettlement, float] | None = None,
    monitor: _RecoveryLinks | None = None,
) -> None:
    culture = web.societies
    if culture is None:
        return
    port = buyer.industry.regional_port
    if (
        port is None
        or not port.installed
        or not _powered(buyer)
        or _covers_order(port.contacts, target)
        or not culture.spaceflight.has_service(buyer.civilization_id)
    ):
        return
    minimum = 2 if emergency is None else 3
    for seller, distance in orbital_sources(web, buyer, minimum, require_power=True):
        source = seller.industry
        depot = source.regional_port
        if depot is None or not depot.installed:
            continue
        if emergency is not None:
            if seller not in emergency:
                continue
            keep = emergency[seller]
        else:
            if not depot.operating:
                continue
            keep = depot.shipped / source.population
        received = source.ship_replacement_contacts(buyer.industry, keep, target, distance=distance)
        if received <= 0:
            continue
        if monitor is not None:
            monitor.delivery(buyer, seller.region, received, target)
        culture.spaceflight.record_use(
            year, "repair" if emergency is not None else "parts", seller, buyer
        )
        if _covers_order(port.contacts, target):
            return


def supply_remote_contacts(web: PlanetsFoodWeb, sites: Iterable[PlanetsSettlement]) -> None:
    """After all neighboring orders, retry terminals able to pay for a missing part."""
    culture = web.societies
    if culture is None:
        return
    for a in sites:
        x = a.industry
        if (
            a.local_level < 3
            or x.regional_port is None
            or not x.regional_port.installed
            or x.packets_received
            or not _powered(a)
            or not culture.spaceflight.has_service(a.civilization_id)
        ):
            continue
        for region in web.neighbors[a.region]:
            if region <= a.region:
                continue
            b = culture.site_in_region(a, region)
            if (
                b is None
                or b.civilization_id != a.civilization_id
                or b.local_level < 3
                or not _powered(b)
            ):
                continue
            y = b.industry
            if y.packets_received or y.regional_port is None or not y.regional_port.installed:
                continue
            due_a = 0.0002 * y.population / x.population
            due_b = 0.0002 * x.population / y.population
            if _covers_order(x.regional_port.contacts, due_a) and _covers_order(
                y.regional_port.contacts, due_b
            ):
                continue
            hold_a, hold_b = (
                x._terminal_reservation(due_a),
                y._terminal_reservation(due_b),
            )
            if hold_a is None or hold_b is None:
                continue
            with x._reserve_terminal_shift(*hold_a), y._reserve_terminal_shift(*hold_b):
                seek_remote_contacts(web, a, due_a, web.year)
                seek_remote_contacts(web, b, due_b, web.year)
            PlanetsIndustry.operate_district_link(x, y)
            if x.packets_received:
                break
