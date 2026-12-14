"""Settle the running costs of commissioned district terminals between production shifts."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .crafts import PlanetsElectricalLedger

_ORE = 1.05 / 0.78
_WORK = _ORE + 0.55
_POWER = 0.32 * _ORE + 0.28

if TYPE_CHECKING:
    from .food_web import PlanetsFoodWeb
    from .industry import PlanetsIndustry
    from .societies import PlanetsSettlement

_REPLACEMENT = 0.00020 / 25


class ServiceBudget:
    """Opening stores and annual costs. Do not round or reissue stores on observation."""

    def __init__(self, site: PlanetsSettlement, other: PlanetsSettlement, start: int):
        shop = site.industry
        port = shop.regional_port
        self.start = start
        self.years = 0
        if (
            not port
            or not port.operating
            or not port.installed
            or port.generation < shop._terminal_power
            or shop._site_population <= 0
            or other.industry._site_population <= 0
        ):
            return
        self.shipment = _REPLACEMENT * other.industry._site_population
        self.delivery = self.shipment / shop._site_population
        self.freight = 0.00020 + self.delivery
        self.handling = shop._terminal_handling(self.delivery)
        self.sleeve = shop._sleeve_per_unit * shop._port_seals_due(port, shop._terminal_power)
        # Train the next generation of fitters. Hauling and generating power take
        # two local workers per unit, even if the workshop has finished trading.
        self.work = (
            self.handling
            + self.handling / 25
            + 2 * (self.freight + shop._terminal_power)
            + 1.5 * self.sleeve
        )
        self.meals = 0.25 * self.work
        self.metal = 0.25 * shop._terminal_power
        self.contacts = port.contacts
        self.food = shop.food_inventory
        self.ore = shop.ore_inventory
        self.insulation = self.sleeve * shop._site_population
        if self.insulation > 0:
            if shop._metalworking is None:
                return
            self.supply = shop._metalworking.insulator_mass
            ledger = shop._electrical_materials
            self.installed = ledger.insulation_mass if ledger else 0.0
            self.fitted = ledger.insulation_work if ledger else 0.0
        self.boards = shop._circuits
        self.mill = self._can_cut(shop, self.delivery)
        self.deficit = self._unfunded(site)
        # Solve for the overlap of four budgets. A replacement face is cut only
        # once stored contacts can no longer cover the whole outgoing shipment.
        spare = max(0.0, self.boards - 0.00035) if self.mill else 0.0
        free_food = self.food - shop._food_for_sale
        free_ore = self.ore - shop._ore_for_sale
        funded = min(
            (self.contacts + spare) / self.delivery,
            (free_food + self.contacts * (0.25 * _WORK))
            / (self.meals + self.delivery * (0.25 * _WORK)),
            (free_ore + self.contacts * _ORE) / (self.metal + self.delivery * _ORE),
            free_food / self.meals,
            free_ore / self.metal,
        )
        self.years = max(0, int(funded / self.deficit)) if self.deficit else (1 << 63) - 1 - start
        if self.insulation > 0:
            self.years = min(self.years, int(self.supply / self.insulation))

    @staticmethod
    def _can_cut(shop: PlanetsIndustry, amount: float) -> bool:
        port = shop.regional_port
        return (
            port is not None
            and amount <= 0.01 * min(shop._machine, shop._instrument)
            and amount * _POWER <= port.generation - shop._terminal_power
            and amount * 0.55 <= port.technicians
        )

    def _unfunded(self, site: PlanetsSettlement) -> float:
        cut = self.delivery + 0.00035 / 25
        income = site.available_network_surplus
        if site.mineral_access <= 0 or income <= 0 or not self._can_cut(site.industry, cut):
            return 1.0
        extraction = (self.metal + cut * _ORE) / (0.24 * site.mineral_access)
        crew = self.work + cut * _WORK + extraction
        if (
            site.trained_helpers < crew * site.stock
            or site.managed_harvest < 0.25 * crew * site.stock
        ):
            return 1.0
        return 1 - min(1.0, 0.23 * income / (0.25 * crew), 0.38 * income / crew)

    def unchanged(self, site: PlanetsSettlement, last: int) -> bool:
        shop = site.industry
        if self.mill != self._can_cut(shop, self.delivery) or self.deficit != self._unfunded(site):
            return False
        elapsed = (last - self.start) * self.deficit
        made = max(0.0, elapsed * self.delivery - self.contacts)
        return (
            shop._food == max(0, self.food - elapsed * self.meals - 0.25 * _WORK * made)
            and shop._ore == max(0, self.ore - elapsed * self.metal - _ORE * made)
            and shop._circuits == self.boards - made
            and shop.regional_port is not None
            and shop.regional_port.contacts == max(0, self.contacts - elapsed * self.delivery)
            and (
                not self.insulation
                or (
                    shop._metalworking is not None
                    and shop._metalworking.insulator_mass
                    == max(0, self.supply - (last - self.start) * self.insulation)
                )
            )
        )

    def through(self, site: PlanetsSettlement, last: int) -> int:
        shop = site.industry
        port = shop.regional_port
        if (
            self.years == 0
            or site.stock <= 0
            or site.local_level < 3
            or shop.grid_repair_work > 0
            or port is None
            or not port.installed
            or port.generation < shop._terminal_power
            or port.technicians < self.handling
            or port.students < self.handling / 25
            or site.trained_helpers < self.work * site.stock
            or site.managed_harvest < self.meals * site.stock
        ):
            return last
        if (
            site.trained_helpers < (self.work + _WORK * self.delivery) * site.stock
            or site.managed_harvest < (self.meals + 0.25 * _WORK * self.delivery) * site.stock
        ):
            return max(last, self.start + min(self.years, int(self.contacts / self.delivery)))
        return self.start + self.years

    def operate(self, site: PlanetsSettlement, year: int, received: float) -> None:
        shop = site.industry
        port = shop.regional_port
        assert port is not None
        years = (year - self.start) * self.deficit
        made = max(0.0, years * self.delivery - self.contacts)
        shop._food = max(0.0, self.food - years * self.meals - 0.25 * _WORK * made)
        shop._ore = max(0.0, self.ore - years * self.metal - _ORE * made)
        shop._circuits = self.boards - made
        port.contacts = max(0.0, self.contacts - years * self.delivery)
        if self.insulation > 0:
            assert shop._metalworking is not None
            if shop._electrical_materials is None:
                shop._electrical_materials = PlanetsElectricalLedger()
            used = (year - self.start) * self.insulation
            shop._metalworking.insulator_mass = max(0, self.supply - used)
            shop._electrical_materials.insulation_mass = self.installed + used
            shop._electrical_materials.insulation_work = self.fitted + 1.5 * used
        port.clear_contact_receipts()
        renewed = 1 - self.deficit
        port.contacts_made = renewed * self.delivery + min(self.deficit * self.delivery, made)
        port.shipped, port.received = self.shipment, received
        port.repaired = received / shop._site_population
        port.freight, port.fitting_time = self.freight, self.handling
        shop.power_generated = port.generation
        port.paid_power = shop._terminal_power
        shop.power_consumed = port.paid_power + _POWER * (
            port.contacts_made + renewed * (0.00035 / 25)
        )
        shop._message_shift_year = year
        shop.electronic_readings, shop.computer_operations = 1, 3
        shop._send_inventory()


def _budget(site: PlanetsSettlement, other: PlanetsSettlement, last: int) -> ServiceBudget:
    plan = site.industry._service_budget
    if plan and plan.unchanged(site, last):
        return plan
    return ServiceBudget(site, other, last)


def maintain_networks(web: PlanetsFoodWeb | None, through: int) -> int | None:
    if web is None or web.societies is None or web.societies.peak_level < 3:
        return None
    culture = web.societies
    missed: list[tuple[int, PlanetsSettlement]] = []
    for a in culture.settlements:
        x = a.industry
        last = x._last_exchange_year
        if last is None or last >= through:
            continue
        if x.packets_received == 0:
            if a.current_level >= 9:
                missed.append((last + 1, a))
            continue
        b = culture.site_in_region(a, x.last_packet_peer)
        if (
            b is None
            or b.industry.last_packet_peer != a.region
            or b.industry._last_exchange_year != last
            or b.industry.packets_received == 0
        ):
            missed.append((last + 1, a))
            continue
        if a.region > b.region:
            continue
        y = b.industry
        left = _budget(a, b, last)
        right = _budget(b, a, last)
        end = min(through, left.through(a, last), right.through(b, last))
        for endpoint in (a, b):
            if endpoint.renewal_surplus > 0 and endpoint._farm_lapse is not None:
                end = min(end, max(last, endpoint._farm_lapse - 1))
        if end > last:
            left.operate(a, end, right.shipment)
            right.operate(b, end, left.shipment)
            x._receive(y)
            y._receive(x)
            x._service_budget, y._service_budget = left, right
        if end < through:
            missed.extend(((end + 1, a), (end + 1, b)))
    last_outage = max((when for when, _ in missed), default=None)
    # Service has now been projected through the requested date or the first
    # shortfall. Its paid crews prove continuity while exchanging messages.
    changes = [(when, site, False) for when, site in missed]
    for site in culture.settlements:
        due = site._farm_lapse
        if due is None or due > through or site.current_level < 3:
            continue
        due = max(due, (site.industry._last_exchange_year or 0) + 1)
        if due <= through:
            changes.append((due, site, True))
            years, _ = site.farm_endowment()
            if years and due + years <= through:
                changes.append((due + years, site, True))
    if changes:
        for when, site, lapse in sorted(changes, key=lambda item: item[0]):
            if lapse:
                local = site._keeping_farms
                level = site.lose_farming(when)
                culture.report(
                    when,
                    site,
                    level,
                    "The town lost its workshops, but apprentices kept the farms running."
                    if level == 3
                    else "The farmers ran out of provisions set aside to train replacements."
                    if local
                    else "Too few trained organizers remained to keep the farms and public workshops running.",
                )
                continue
            shop = site.industry
            shop.clear_recovery_readings()
            shop._message_shift_year = when
            shop.power_generated = shop.power_consumed = 0.0
            fallback = shop.finish()
            if shop.public_works >= 0.012 and site.stock > 0 and site.trained_helpers > 0:
                fallback = max(fallback, 5)
            shop.level = min(site.current_level, fallback)
            culture.report(
                when,
                site,
                shop.level,
                "The two settlements could no longer pay for staffed terminals and deliveries.",
            )
        culture.current_level = max(site.current_level for site in culture.settlements)
        if last_outage is not None and web.first_working_digital_site() is None:
            return last_outage
    return None
