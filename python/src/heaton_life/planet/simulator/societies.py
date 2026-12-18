"""Local societies, subsistence, trade and the ordered settlement season."""

from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from heaton_life.core import detmath

from ..random import Pcg32
from ..summation import ordered_sum
from .adjustments import InterventionUnavailable
from .civil_water import PlanetsCivilWaterTransfer
from .crafts import _covers_order
from .distant_food import _DONOR_RESERVE, _RELIEF_TARGET, DistantFood, PlanetsDistantFoodRelief
from .foraging import PlanetsLearnedForaging
from .habitat import MILLION
from .industry import PlanetsFoodPress, PlanetsIndustry, PlanetsWorkshopCrew
from .migration import (
    PlanetsSettlementMigration,
    found_outpost,
    is_swimmer,
    outpost_return,
    short_of_food,
)
from .orbital_trade import supply_remote_contacts
from .orbits import Spaceflight
from .seaway import local_destination
from .tool_practice import ToolPractice

if TYPE_CHECKING:
    from .session import PlanetsSettlementSnapshot

_SHARED_RESERVE = (
    "Crews across the region coordinated emergency repairs on at least three working links. "
    "Each settlement used spare solar power to recycle worn contacts and stock replacement parts."
)
_LOST_RESERVE = "The backup network lost a ready district. Digital service continues here."
_CARRY_FRACTION = 0.04
_YEARS_PER_LOST_LEVEL = 75
_PREPARATION_YEARS = {3: 1000, 4: 500, 5: 250, 6: 50, 7: 25, 8: 5}


def notify(observers: Iterable[Callable[..., None]], *args: Any) -> None:
    for observer in tuple(observers):
        observer(*args)


class PlanetsSocietyChange:
    def __init__(
        self, year: int, site: "PlanetsSettlement", previous: int, level: int, evidence: str
    ) -> None:
        self.site = site
        self.year = year
        self.region = site.region
        self.species_id = site.species_id
        self.group = site.group
        self.previous_level = previous
        self.level = level
        self.evidence = evidence


@dataclass(frozen=True, slots=True)
class PlanetsCivilization:
    """Persistent identity of a settlement's society, including its observed founding."""

    id: int
    name: str
    founder_species_id: int
    founding_region: int
    founded_year: int
    parent_civilization_id: int | None = None


@dataclass(frozen=True, slots=True)
class PlanetsCivilizationLevels:
    """Highest historical operation and capabilities of living settlements, by governor."""

    civilization_id: int
    peak_level: int
    knowledge_level: int
    current_level: int
    active_since_year: int | None = None
    administration_since_year: int | None = None
    previous_end_year: int | None = None
    administration_number: int = 0
    administration_peak: int = 0
    previous_peak: int = 0
    urban_since_year: int | None = None
    previous_urban_end_year: int | None = None
    urban_period_number: int = 0
    urban_peak: int = 0
    previous_urban_peak: int = 0


@dataclass(slots=True)
class _OperatingPeriod:
    since: int | None = None
    previous_end: int | None = None
    number: int = 0
    peak: int = 0
    previous_peak: int = 0

    def settle(self, year: int, level: int, minimum_level: int) -> None:
        if level >= minimum_level:
            if self.since is None:
                self.since = year
                self.number += 1
            self.peak = max(self.peak, level)
        elif self.since is not None:
            self.previous_end, self.previous_peak = year, self.peak
            self.since, self.peak = None, 0


@dataclass(slots=True)
class _CivilizationHistory:
    """Count occupied levels so each change costs at most one pass over the tech ladder."""

    counts: list[int] = field(default_factory=lambda: [0] * 11)
    administration: _OperatingPeriod = field(default_factory=_OperatingPeriod)
    urban: _OperatingPeriod = field(default_factory=_OperatingPeriod)
    year: int = -1
    highest: int = 0
    peak: int = 0
    active_since: int | None = None

    def settle(self) -> None:
        if self.highest == 0:
            self.active_since = None
        self.administration.settle(self.year, self.highest, 3)
        self.urban.settle(self.year, self.highest, 4)

    def change(self, year: int, previous: int, level: int) -> None:
        # Keep this year's result open for other settlements changing on the same date.
        if year > self.year:
            self.settle()
            self.year = year
        if previous > 0:
            self.counts[previous] -= 1
        if level > 0:
            self.counts[level] += 1
            if self.active_since is None:
                self.active_since = year
        self.highest = max(self.highest, level)
        while self.highest and not self.counts[self.highest]:
            self.highest -= 1
        self.peak = max(self.peak, level)

    def observe(self, identity: int, known: int, current: int) -> PlanetsCivilizationLevels:
        administration = replace(self.administration)
        administration.settle(self.year, current, 3)
        urban = replace(self.urban)
        urban.settle(self.year, current, 4)
        return PlanetsCivilizationLevels(
            identity,
            self.peak,
            known,
            current,
            self.active_since if current else None,
            administration.since,
            administration.previous_end,
            administration.number,
            administration.peak,
            administration.previous_peak,
            urban.since,
            urban.previous_end,
            urban.number,
            urban.peak,
            urban.previous_peak,
        )


@dataclass(frozen=True, slots=True)
class PlanetsCivilizationResidents:
    """Local residents of one civilization, independent of the settlement's governor."""

    civilization_id: int
    civilization_name: str
    inhabitants: int

    def with_count(self, count: int) -> "PlanetsCivilizationResidents":
        return PlanetsCivilizationResidents(self.civilization_id, self.civilization_name, count)


def _apportion_civic(
    census: tuple[PlanetsCivilizationResidents, ...], total: int
) -> tuple[PlanetsCivilizationResidents, ...]:
    """Use exact largest remainders; census order (civilization ID) breaks ties."""
    surveyed = ordered_sum(row.inhabitants for row in census)
    if total == surveyed:
        return census
    quotients = [divmod(row.inhabitants * total, surveyed) for row in census]
    counts = [whole for whole, _ in quotients]
    order = sorted(range(len(census)), key=lambda i: -quotients[i][1])
    for i in order[: total - ordered_sum(counts)]:
        counts[i] += 1
    return tuple(row.with_count(count) for row, count in zip(census, counts, strict=True) if count)


@dataclass(frozen=True, slots=True)
class PlanetsFoodRelief:
    """A shipment between neighboring households, measured in stored food."""

    year: int
    from_civilization_id: int
    to_civilization_id: int
    from_region: int
    to_region: int
    from_species_id: int
    to_species_id: int
    food_sent: float
    food_received: float


@dataclass(frozen=True, slots=True)
class PlanetsDroughtSurvival:
    """One occupied settlement's food and water after deliveries and its drought death toll."""

    year: int
    region: int
    species_id: int
    civilization_id: int
    population_before: int
    food_deaths: int
    water_deaths: int
    population_after: int
    food_reserve: float
    freshwater_access: float
    food_sufficiency: float
    water_sufficiency: float


class PlanetsSettlement:
    def __init__(self, slot, region, species_id, group, civilization):
        self.seasonal_route = -1
        self.last_paid_front = -1
        self.seasonal_demonstration = -1
        self.seasonal_pupils = 0.0
        self.stock = 0.0
        self.reserve = 0.0
        self._household_food = None
        self.drought_death_remainder = 0.0
        self.projected_residents = 0
        self.resident_fraction = 0.0
        self.last_drought_survival_year = -1
        self.last_migration_assessment = -1
        self.last_departure_year = -1
        self.founded_by_migrants = False
        self.founding_feed = 0.0
        self.feed_rounds = 0
        self._distant_colony = False
        self._planetary_partner: PlanetsSettlement | None = None
        self.coordinated_links = 0
        self.coordinated_reach = 0
        self.migration_shortage = None
        self.nursery = 0.0
        self.managed_harvest = 0.0
        self.cooperative_catch = 0.0
        self.cooperative_cost = 0.0
        self.successful_teams = 0
        self.productive_harvests = 0
        self.labor = 0.0
        self.food_for_trade = 0.0
        self.mineral_access = 0.0
        self.energy_access = 0.0
        self.local_level = 0
        self.current_level = 0
        self.peak_level = 0
        self.knowledge_level = 0
        self._unsupported_since: int | None = None
        self.new_workshop_peak = False
        self._farm_lapse: int | None = None
        self._recovered = False
        self.renewal_surplus = 0.0
        self._lost_farm_income = 0.0
        self._keeping_farms = False
        self._local_support = 0
        self._next_planting: int | None = None
        self.retained_farm_level = 0
        self.industry = PlanetsIndustry()
        self.food_press = None
        self.learned_foraging = None
        self.trained_helpers = 0.0
        self.teaching_effort = 0.0
        self.apprentices = 0.0
        self.farm_feed = 0.0
        self.broodstock_added = 0.0
        self.reserve_withdrawal = 0.0
        self.paid_labor = 0.0
        self.paid_cargo = 0.0
        self.working_tool_uses = 0
        self.repeat_tool_due = False
        self.tool_effort = 0.0
        self.tool_harvest = 0.0
        self.managed_crop = False
        self.field_tending = 0.0
        self.slot = slot
        self.region = region
        self.species_id = species_id
        self.group = group
        self.civilization = civilization
        self._civic_census: tuple[PlanetsCivilizationResidents, ...] = ()

    @property
    def planetary_readiness(self) -> float:
        return self.industry.planetary_readiness

    @property
    def planetary_link_ready(self) -> bool:
        return self._planetary_partner is not None

    @property
    def workshop_pupils(self) -> float:
        """Experienced helpers can rotate into paid instruction when new recruits are scarce."""
        return max(self.apprentices, 0.1 * self.trained_helpers) / self.stock

    @property
    def civilization_id(self) -> int:
        return self.civilization.id

    @property
    def civilization_name(self) -> str:
        return self.civilization.name

    def farm_crew_unavailable(self, year: int) -> bool:
        """A recovery shift cannot employ a town's retired public workshop crew."""
        return (
            self._keeping_farms
            or (self._recovered and self._farm_lapse is None and self.local_level < 3)
            or (
                self.renewal_surplus > 0
                and self._farm_lapse is not None
                and year >= self._farm_lapse
            )
        )

    @property
    def available_network_surplus(self) -> float:
        return max(0.0, self.renewal_surplus - self._lost_farm_income)

    def reduce_managed_harvest(self, retained: float) -> None:
        """Cut ongoing income without changing the trained crew's term."""
        previous = self.managed_harvest
        self.managed_harvest *= retained
        if self.stock > 0 and self.renewal_surplus > 0:
            self._lost_farm_income += 0.4 * max(0.0, previous - self.managed_harvest) / self.stock

    def renew_farming(
        self, year: int, *, surveyed: bool = False, peer: "PlanetsSettlement | None" = None
    ) -> None:
        """Project trained organizers from demonstrated work, independent of observation dates."""
        self.renewal_surplus = 0.0
        self._lost_farm_income = 0.0
        self._next_planting = None
        if self.current_level < 3:
            self._keeping_farms = False
            self.retained_farm_level = 0
            self._local_support = 0
            if (
                self.current_level == 2
                and self.peak_level >= 3
                and self.managed_crop
                and self.productive_harvests == 1
                and self.managed_harvest > 0
            ):
                self._next_planting = year + 100
            self._farm_lapse = None
            return
        if self._farm_lapse is None:
            self._farm_lapse = year + 1
        if self.stock <= 0 or self.managed_harvest <= 0 or (not surveyed and self.labor <= 0):
            return
        share = min(0.23, self.trained_helpers / self.stock)
        support = min(
            1.0, self.reserve / (0.10 * self.stock), self.managed_harvest / (0.05 * self.stock)
        )
        loss = -detmath.log(0.95 + 0.03 * support)
        years = int(25 * detmath.log(max(1.0, share / 0.002)) / loss)
        self._farm_lapse = year + years + 1
        self._local_support = 0
        self._keeping_farms = False
        self.retained_farm_level = 0
        # A second crew can take over the fields as the first retires.
        replacements = share * (0.05 - 0.03 * support)
        pupils = (
            max(self.apprentices, 0.1 * self.trained_helpers)
            if self._recovered
            else self.apprentices
        )
        surplus = (
            (0.4 * self.managed_harvest - self.field_tending) / self.stock
            - 0.04 * replacements
            - 0.007
        )
        if (
            self.current_level >= 4
            and self.productive_harvests >= 2
            and self.industry.public_works >= 0.012
            and self.nursery > 0
            and share >= 0.002
            and pupils >= replacements * self.stock
            and self.reserve >= 0.07 * self.stock
            and surplus > 0.01
        ):
            self.renewal_surplus = surplus
            # Each extra class reduces the risk of a missing skill at handoff.
            seats = share * (0.06 + 0.015 * min(1.0, surplus / 0.10))
            classes = min(pupils / self.stock, seats) / replacements
            missed = 1 / (1 + classes * classes)
            # Use the peer's paid shift, independent of the order towns publish their new levels.
            port = self.industry.regional_port
            partner = peer.industry.regional_port if peer is not None else None
            if (
                port is not None
                and port.operating
                and port.students > 0
                and classes >= 2
                and surplus - 0.04 * replacements > 0.01
                and peer is not None
                and partner is not None
                and partner.operating
                and self.industry.last_packet_peer == peer.region
                and peer.industry.last_packet_peer == self.region
            ):
                free = max(0.0, partner.technicians - partner.fitting_time)
                instructors = free * peer.industry._site_population
                remote = min(classes, instructors / (replacements * self.stock))
                if remote > 0:
                    self.renewal_surplus -= 0.04 * replacements
                    missed /= 1 + remote * remote
            attrition = -detmath.log(1 - (0.05 - 0.03 * support) * missed)
            self._farm_lapse = year + 1 + int(25 * detmath.log(share / 0.002) / attrition)
            return
        if self._recovered and self.current_level >= 4 and self.can_replant():
            # The teaching allocation has already come out of this harvest.
            retirement = 0.002 * self.stock * (0.05 - 0.03 * support)
            tuition = min(self.teaching_effort, 0.04 * self.apprentices)
            if retirement > 0 and self.managed_harvest * 0.4 > self.field_tending + tuition:
                budget = min(0.2 * self.reserve, tuition)
                self._local_support = 25 * int(budget / (0.04 * retirement))

    def can_replant(self) -> bool:
        return (
            self.peak_level >= 4
            and self.stock > 0
            and self.trained_helpers >= 0.002 * self.stock
            and self.nursery > 0
            and self.reserve >= 0.05 * self.stock
        )

    def farm_endowment(self) -> tuple[int, float]:
        if not self._local_support or not self.can_replant():
            return 0, 0.0
        fee = 0.04 * 0.002 * self.stock * 0.02
        extra = min(max(0.0, self.reserve - 0.1 * self.stock), 0.04 * self.apprentices)
        cohorts = int(extra / fee)
        return self._local_support + 25 * cohorts, fee * cohorts

    def _fund_farmers(self, year: int, level: int) -> bool:
        # Reserve whole cohorts through the next ordinary harvest, once per payroll.
        cohorts = 1 + (MILLION - year % MILLION) // 25
        cost = 0.04 * 0.002 * self.stock * 0.02 * cohorts
        if self.reserve - cost < 0.05 * self.stock:
            return False
        self.reserve -= cost
        self._farm_lapse = year + 25 * cohorts
        self._keeping_farms = True
        self.retained_farm_level = min(6, level)
        return True

    def replant(self, web, year: int) -> None:
        self._next_planting = None
        if not web.try_local_harvest(self, year):
            return
        if self.productive_harvests == 1:
            self._next_planting = year + 100
        elif self.local_level == 3:
            if not self._fund_farmers(year, 3):
                self.local_level = 2
                self.paid_labor = self.paid_cargo = 0.0
                return
            web.societies.report(year, self, 3, "Local farmers replanted and earned two harvests.")

    def lose_farming(self, year: int, web=None) -> int:
        self._farm_lapse = None
        may_restart = (
            self.managed_crop
            and not self._keeping_farms
            and self.productive_harvests >= 2
            and self.managed_harvest > 0.15 * self.stock
        )
        continued = (
            web is not None
            and may_restart
            and self.available_network_surplus > 0.01
            and self.can_replant()
            and web.can_continue_farm(self)
            and self._fund_farmers(year, self.current_level)
        )
        self.renewal_surplus = 0.0
        self._lost_farm_income = 0.0
        if self.food_press is not None:
            self.food_press.local_batch = False
        self.age_knowledge(year)
        self.industry.close_administration(year)
        if continued:
            self.local_level = 3
            return 3
        years, cost = self.farm_endowment()
        if years:
            self.reserve -= cost
            self._farm_lapse = year + years
            self._local_support = 0
            self._keeping_farms = True
            self.local_level = 3
            return 3
        if may_restart and self.peak_level >= 3 and self.reserve > 0.05 * self.stock:
            self._next_planting = year + 100
        self._recovered = True
        self.retained_farm_level = 0
        self._keeping_farms = False
        self._local_support = 0
        self.productive_harvests = 0
        self.paid_labor = self.paid_cargo = self.labor = self.food_for_trade = 0.0
        self.new_workshop_peak = False
        self.local_level = 2 if self.trained_helpers > 0 else 1
        return self.local_level

    def learn_operation(self, year: int, level: int) -> None:
        if 0 < level < self.knowledge_level:
            if self._unsupported_since is None:
                self._unsupported_since = year
            return
        self.knowledge_level = level
        self._unsupported_since = None
        if not level and self.industry.design is not None:
            self.industry.design.retained_ratio = 0

    def knowledge_at(self, year: int) -> int:
        """Project a reading without changing the next paid shift."""
        since = self._unsupported_since
        if since is None or year <= since:
            return self.knowledge_level
        return max(
            self.current_level, self.knowledge_level - (year - since) // _YEARS_PER_LOST_LEVEL
        )

    def age_knowledge(self, year: int) -> None:
        """Settle elapsed generations before using any remembered milling pattern."""
        since = self._unsupported_since
        if since is None or year - since < _YEARS_PER_LOST_LEVEL:
            return
        loss = self.knowledge_level - self.knowledge_at(year)
        self.knowledge_level -= loss
        self._unsupported_since = (
            since + loss * _YEARS_PER_LOST_LEVEL
            if self.knowledge_level > self.current_level
            else None
        )
        if self.knowledge_level < 7 and self.industry.design is not None:
            self.industry.design.retained_ratio = 0

    def maintain_knowledge(self, year: int) -> None:
        shop = self.industry
        design = shop.design
        if (
            self.current_level >= 7
            and shop.machine_output > 0.0001
            and design
            and design.output_ratio
        ):
            design.retained_ratio = design.output_ratio
        if self.knowledge_level <= self.current_level:
            return
        if shop.taught_practice(year):
            self._unsupported_since = None
        elif self._unsupported_since is None:
            self._unsupported_since = year

    def civic_population_at(self, inhabitants: int) -> tuple[PlanetsCivilizationResidents, ...]:
        if not inhabitants:
            return ()
        if not self._civic_census:
            return (
                PlanetsCivilizationResidents(
                    self.civilization_id, self.civilization_name, inhabitants
                ),
            )
        return _apportion_civic(self._civic_census, inhabitants)

    def set_civic_census(self, rows: Iterable[PlanetsCivilizationResidents]) -> None:
        active = tuple(
            sorted((r for r in rows if r.inhabitants > 0), key=lambda r: r.civilization_id)
        )
        self._civic_census = (
            () if len(active) == 1 and active[0].civilization_id == self.civilization_id else active
        )

    def move_civic_residents(
        self,
        destination: "PlanetsSettlement",
        source_before: int,
        destination_before: int,
        moving: int,
    ) -> None:
        if (
            not self._civic_census
            and not destination._civic_census
            and self.civilization_id == destination.civilization_id
        ):
            return
        source = self.civic_population_at(source_before)
        migrants = _apportion_civic(source, moving)
        departed = {r.civilization_id: r.inhabitants for r in migrants}
        self.set_civic_census(
            r.with_count(r.inhabitants - departed.get(r.civilization_id, 0)) for r in source
        )
        arrivals = {
            r.civilization_id: r for r in destination.civic_population_at(destination_before)
        }
        for row in migrants:
            prior = arrivals.get(row.civilization_id)
            arrivals[row.civilization_id] = row.with_count(
                row.inhabitants + (prior.inhabitants if prior else 0)
            )
        destination.set_civic_census(arrivals.values())

    @property
    def household_food(self) -> float:
        if self._household_food is None:
            return min(1.0, max(0.0, self.reserve / self.stock)) if self.stock > 0 else 0.0
        return self._household_food

    @household_food.setter
    def household_food(self, value: float) -> None:
        self._household_food = max(0.0, min(1.0, value))

    def gift_inventory(self, kind: str) -> float:
        return self.household_food if kind == "gift_food" else self.industry.gift_inventory(kind)

    def accept_gift(self, kind: str, quantity: float) -> tuple[float, float]:
        if kind != "gift_food":
            return self.industry.accept_gift(kind, quantity)
        before = self.household_food
        if before >= 1:
            raise InterventionUnavailable(
                "The settlement already has a full store of this resource"
            )
        self.household_food = before + quantity
        return before, self.household_food


class PlanetsSocieties:
    def __init__(self, slots, web=None):
        self._web = web
        self.spaceflight = Spaceflight()
        self._civilizations = []
        self._histories: list[_CivilizationHistory] = []
        self._survey_societies = {}
        self._grid_losses: set[int] = set()
        self._civil_water_transfers = deque(maxlen=512)
        self.civil_water_transferred = []
        self._drought_survival = deque(maxlen=512)
        self.drought_survival_observed = []
        self._migrations = deque(maxlen=512)
        self.residents_migrated = []
        self._distant_food = DistantFood()
        self._distant_food_receipts = deque(maxlen=256)
        self.distant_food_relief_observed = []
        self._food_relief = deque(maxlen=256)
        self.food_relief_sent = []
        self._last_relief_year = -1
        self.sites: list[PlanetsSettlement] = []
        self._working_civilizations: set[int] | None = None
        self.land_trials = None
        self.current_level = 0
        self.peak_level = 0
        self.changed: list[Callable[[PlanetsSocietyChange], None]] = []
        self.settlement_lost = []
        self.husbandry_shipped = []
        self.mentor_travel_paid = []
        self.trade_practice_observed = []
        self.index = [0] * slots

    def report_mentor_payment(self, payer, home, fare, delivered):
        notify(self.mentor_travel_paid, payer, home, fare, delivered)

    def report_husbandry(self, shipment):
        notify(self.husbandry_shipped, shipment)

    def observe_market(self, year, site):
        notify(self.trade_practice_observed, year, site)

    def tries_tool(self, seed, probability):
        if self.land_trials is None:
            self.land_trials = Pcg32(seed & 18446744073709551615, 511)
        return self.land_trials.uniform() < probability

    def at(self, key: int) -> PlanetsSettlement | None:
        return (
            None
            if (key < 0 or key >= len(self.index)) or self.index[key] == 0
            else self.sites[self.index[key] - 1]
        )

    def site_in_region(self, site: PlanetsSettlement, region: int) -> PlanetsSettlement | None:
        if region < 0:
            return None
        peer = self.at(site.slot - site.region + region)
        return (
            peer
            if peer is not None
            and peer.species_id == site.species_id
            and peer.region == region
            and (
                self._working_civilizations is None
                or peer.civilization_id in self._working_civilizations
            )
            else None
        )

    @property
    def civilizations(self) -> tuple[PlanetsCivilization, ...]:
        return tuple(self._civilizations)

    def observe_levels(
        self, settlements: Iterable["PlanetsSettlementSnapshot"]
    ) -> tuple[PlanetsCivilizationLevels, ...]:
        """Use each occupied snapshot once, preserving peaks for now-extinct civilizations."""
        known = [0] * len(self._histories)
        current = [0] * len(self._histories)
        for site in settlements:
            if site.inhabitants <= 0:
                continue
            i = site.civilization_id - 1
            known[i] = max(known[i], site.knowledge_level)
            current[i] = max(current[i], site.current_level)
        return tuple(
            history.observe(i + 1, known[i], current[i])
            for i, history in enumerate(self._histories)
        )

    def administration_changed(self, civilization_id: int, since: int) -> bool:
        history = self._histories[civilization_id - 1]
        first = history.administration.since
        return (history.year if first is None else first) > since

    def record_opening_administrations(self) -> None:
        # The opening already existed before any player action that same year.
        for history in self._histories:
            history.settle()

    def add(self, key, region, species_id, group, *, founder=None, survey_name=None):
        if key >= len(self.index):
            self.index.extend([0] * (max(2 * len(self.index), key + 1) - len(self.index)))
        civilization = founder.civilization if founder is not None else None
        if survey_name:
            civilization = self._survey_societies.get(survey_name)
        elif civilization is None and self._web is not None:
            for neighbor in sorted(self._web.neighbors[region]):
                peer = self.at(key - region + neighbor)
                if (
                    peer is not None
                    and peer.region == neighbor
                    and peer.species_id == species_id
                    and peer.stock > 0
                    and peer.current_level > 0
                ):
                    civilization = peer.civilization
                    break
        if civilization is None:
            civilization = self._record_civilization(species_id, group, region, survey_name)
        site = PlanetsSettlement(key, region, species_id, group, civilization)
        site._distant_colony = (
            founder is not None
            and self._web is not None
            and founder.region not in self._web.neighbors[region]
        )
        self.sites.append(site)
        self.index[key] = len(self.sites)
        return site

    def _record_civilization(
        self, species_id, group, region, survey_name, *, year=None, parent_id=None
    ):
        if year is None:
            year = self._web.year if self._web is not None else 0
        identity = len(self._civilizations) + 1
        name = survey_name
        if name is None:
            name = f"{group} · region {region}"
            if any(c.name == name for c in self._civilizations):
                name += f" (#{identity})"
        civilization = PlanetsCivilization(
            identity,
            name,
            species_id,
            region,
            year,
            parent_id,
        )
        self._civilizations.append(civilization)
        self._histories.append(_CivilizationHistory())
        if survey_name:
            self._survey_societies[survey_name] = civilization
        return civilization

    def open_civic_population(self, site, template, others):
        members = []
        governing = int(template.regional_individuals[site.region])
        for entry in sorted(others, key=lambda e: e["society"]):
            name = template.society_names[entry["society"] - 1]
            member = self._survey_societies.get(name)
            if member is None:
                member = self._record_civilization(site.species_id, site.group, site.region, name)
            members.append(PlanetsCivilizationResidents(member.id, name, entry["individuals"]))
            governing -= entry["individuals"]
        members.append(
            PlanetsCivilizationResidents(site.civilization_id, site.civilization_name, governing)
        )
        site.set_civic_census(members)

    @property
    def food_relief(self) -> tuple[PlanetsFoodRelief, ...]:
        """The most recent 256 receipts. Subscribers can observe every shipment."""
        return tuple(self._food_relief)

    @property
    def drought_survival(self) -> tuple[PlanetsDroughtSurvival, ...]:
        """The latest 512 annual settlement observations, including years without deaths."""
        return tuple(self._drought_survival)

    def record_drought_survival(self, sample: PlanetsDroughtSurvival) -> None:
        self._drought_survival.append(sample)
        notify(self.drought_survival_observed, sample)

    @property
    def civil_water_transfers(self) -> tuple[PlanetsCivilWaterTransfer, ...]:
        return tuple(self._civil_water_transfers)

    def record_civil_water(self, reading: PlanetsCivilWaterTransfer) -> None:
        self._civil_water_transfers.append(reading)
        notify(self.civil_water_transferred, reading)

    @property
    def migrations(self) -> tuple[PlanetsSettlementMigration, ...]:
        """The latest 512 completed moves. Subscribers can observe every departure."""
        return tuple(self._migrations)

    def record_migration(self, reading):
        self._migrations.append(reading)
        notify(self.residents_migrated, reading)

    @property
    def distant_food_relief(self) -> tuple[PlanetsDistantFoodRelief, ...]:
        """The most recent 256 distant deliveries and closures of relief requests."""
        return tuple(self._distant_food_receipts)

    def record_distant_food(self, receipt):
        self._distant_food_receipts.append(receipt)
        notify(self.distant_food_relief_observed, receipt)

    def dispatch_food_relief(self, year: int) -> bool:
        if self._last_relief_year == year or self._web is None:
            return False
        self._last_relief_year = year
        local = self._share_with_neighbors(year) if len(self.sites) >= 2 else False
        distant = self._distant_food.dispatch(self, year)
        return local or distant

    def transfer_food(
        self, year: int, donor: PlanetsSettlement, recipient: PlanetsSettlement, quantity: float
    ) -> None:
        """Move stored food once and publish the same receipt to both civilizations' aid ledgers."""
        donor.household_food -= quantity / donor.stock
        recipient.household_food += quantity / recipient.stock
        receipt = PlanetsFoodRelief(
            year,
            donor.civilization_id,
            recipient.civilization_id,
            donor.region,
            recipient.region,
            donor.species_id,
            recipient.species_id,
            quantity,
            quantity,
        )
        self._food_relief.append(receipt)
        notify(self.food_relief_sent, receipt)

    def _share_with_neighbors(self, year: int) -> bool:
        """Share actual stored food across one regional border per route."""
        web = self._web
        needy = [
            site
            for site in self.sites
            if site.stock > 0
            and site.current_level > 0
            and site.household_food < _RELIEF_TARGET
            and web.demography.inhabitants(web, site) > 0
        ]
        if not needy:
            return False
        donors = {}
        for site in self.sites:
            if (
                site.stock > 0
                and site.current_level > 0
                and site.household_food > _DONOR_RESERVE
                and web.demography.inhabitants(web, site) > 0
            ):
                donors.setdefault(site.region, []).append(site)
        if not donors:
            return False

        routes = []
        for recipient in sorted(needy, key=lambda site: (site.region, site.species_id)):
            neighbors = sorted(set(self._web.neighbors[recipient.region]) - {recipient.region})
            sources = [
                donor
                for region in neighbors
                for donor in sorted(donors.get(region, ()), key=lambda site: site.species_id)
            ]
            routes.append((recipient, sources))
        shipped = False
        for domestic in (True, False):
            for recipient, sources in routes:
                for donor in sources:
                    if (donor.civilization_id == recipient.civilization_id) != domestic:
                        continue
                    need = (_RELIEF_TARGET - recipient.household_food) * recipient.stock
                    surplus = (donor.household_food - _DONOR_RESERVE) * donor.stock
                    quantity = min(
                        need, surplus, _CARRY_FRACTION * min(donor.stock, recipient.stock)
                    )
                    if quantity <= 0:
                        continue
                    self.transfer_food(year, donor, recipient, quantity)
                    shipped = True
        return shipped

    def remove(self, i):
        notify(self.settlement_lost, self.sites[i])
        last = self.sites[len(self.sites) - 1]
        self.index[self.sites[i].slot] = 0
        if i != len(self.sites) - 1:
            self.sites[i] = last
            self.index[last.slot] = i + 1
        self.sites.pop(len(self.sites) - 1)

    def move_with_crust(self, destination, neighbors):
        for site in self.sites:
            self.index[site.slot] = 0
        for i, site in enumerate(self.sites):
            new_region = int(destination[site.region])
            adjacent = None if neighbors is None else neighbors[new_region]
            if adjacent is not None:
                site.seasonal_route = local_destination(
                    site.seasonal_route, new_region, destination, adjacent
                )
                site.last_paid_front = local_destination(
                    site.last_paid_front, new_region, destination, adjacent
                )
                if site.last_paid_front < 0:
                    site.seasonal_demonstration = -1
                    site.seasonal_pupils = 0.0
            elif new_region != site.region or any(
                r >= 0 and destination[r] != r for r in (site.seasonal_route, site.last_paid_front)
            ):
                site.seasonal_route = site.last_paid_front = site.seasonal_demonstration = -1
                site.seasonal_pupils = 0.0
            site.industry.move_with_crust(destination, site.region, new_region, adjacent)
            site.slot += new_region - site.region
            site.region = new_region
            if site.slot >= len(self.index):
                self.index.extend([0] * (site.slot + 1 - len(self.index)))
            self.index[site.slot] = i + 1

    def _isolated_colony(self, site: PlanetsSettlement) -> bool:
        if (
            not site._distant_colony
            or not site.founded_by_migrants
            or site.stock <= 0
            or site.local_level < 3
            or site.managed_harvest <= 0
        ):
            return False

        def contact(region):
            other = self.site_in_region(site, region)
            return (
                other is not None
                and other.civilization_id == site.civilization_id
                and other.stock > 0
                and other.current_level > 0
            )

        return not any(contact(i) for i in self._web.neighbors[site.region]) and not any(
            contact(trade.peer) for trade in site.industry.shipments()
        )

    def prepare_grid_reserves(self, year: int, sites: list[PlanetsSettlement]) -> dict[int, int]:
        """A detailed shift includes all sites under each participating government."""
        ready: dict[int, int] = {}
        for site in sites:
            site._planetary_partner = None
            if site.local_level >= 3 and site.industry.packets_received:
                site.industry.recover_grid_parts(year)
        for site in sites:
            if site.planetary_readiness < 1 or site.industry.last_packet_peer <= site.region:
                continue
            peer = self.site_in_region(site, site.industry.last_packet_peer)
            if (
                peer is not None
                and peer.civilization_id == site.civilization_id
                and peer.planetary_readiness == 1
                and peer.industry.last_packet_peer == site.region
                and peer.industry._last_exchange_year == year
                and site.industry._last_exchange_year == year
            ):
                site._planetary_partner, peer._planetary_partner = peer, site
                key = site.civilization_id
                ready[key] = ready.get(key, 0) + 1
        self._coordinate_reserves(year, sites)
        return ready

    REQUIRED_LINKS = 3

    @staticmethod
    def required_reach(sectors: int) -> int:
        return max(3, (sectors + 11) // 12)

    def _has_coordination(self, site: PlanetsSettlement) -> bool:
        return (
            site.coordinated_links >= self.REQUIRED_LINKS
            and site.coordinated_reach >= self.required_reach(self._web.sectors)
        )

    def _coordinate_reserves(self, year: int, sites: list[PlanetsSettlement]) -> None:
        """Flood through domestic crews on working reserve-backed pairs."""
        for site in sites:
            site.coordinated_links = site.coordinated_reach = 0
        if self._web is None:
            return
        sectors = self._web.sectors
        limit = self.required_reach(sectors)
        for root in sites:
            if not root.planetary_link_ready or root.coordinated_links:
                continue
            component = [root]
            remaining = iter(sites)
            root.coordinated_links = -1  # queued
            reach = 0
            for index, site in enumerate(component):
                if reach < limit:
                    row, col = divmod(site.region, sectors)
                    for other in component:
                        r, c = divmod(other.region, sectors)
                        dx = abs(c - col)
                        reach = max(reach, abs(r - row) + min(dx, sectors - dx))
                        if reach >= limit:
                            reach = limit
                            break
                peer = site._planetary_partner
                if peer is not None and not peer.coordinated_links:
                    peer.coordinated_links = -1
                    component.append(peer)
                for region in self._web.neighbors[site.region]:
                    neighbor = self.site_in_region(site, region)
                    if (
                        neighbor is not None
                        and neighbor.planetary_link_ready
                        and neighbor.civilization_id == root.civilization_id
                        and not neighbor.coordinated_links
                    ):
                        neighbor.coordinated_links = -1
                        component.append(neighbor)
                # Exhaust every free local path before using the relay to contact
                # one crew in the next disconnected group. No new pair is created.
                if index + 1 == len(component) and self.spaceflight.has_service(
                    root.civilization_id
                ):
                    for remote in remaining:
                        if (
                            remote.civilization_id == root.civilization_id
                            and remote.planetary_link_ready
                            and not remote.coordinated_links
                        ):
                            self.spaceflight.record_use(year, "grid", root, remote)
                            remote.coordinated_links = -1
                            component.append(remote)
                            break
            for member in component:
                member.coordinated_links = len(component) // 2
                member.coordinated_reach = reach

    def resolve_grid_losses(self, year: int, gains: set[int] | None = None) -> None:
        """Review each affected government once, after all losses and gains this year."""
        if not self._grid_losses and not gains:
            return
        self.spaceflight.age(year)
        # Unaffected governments retain their plans without broadcasting again.
        governments = self._grid_losses | gains if gains else self._grid_losses
        affected = [s for s in self.sites if s.civilization_id in governments]
        self._coordinate_reserves(year, affected)
        self.current_level = 0
        for site in self.sites:
            if site.civilization_id in governments:
                if site.current_level == 10 and not self._has_coordination(site):
                    self.report(year, site, 9, _LOST_RESERVE)
                elif (
                    site.current_level == 9
                    and gains
                    and site.civilization_id in gains
                    and self._has_coordination(site)
                ):
                    self.report(year, site, 10, _SHARED_RESERVE)
            self.current_level = max(self.current_level, site.current_level)
        self._grid_losses.clear()

    def report(self, year: int, site: PlanetsSettlement, level: int, evidence: str) -> None:
        previous = site.current_level
        if level == previous:
            return
        prior = previous
        if level >= 3 and site.peak_level < 3 and self._isolated_colony(site):
            parent = site.civilization_id
            self._histories[parent - 1].change(year, previous, 0)
            site.civilization = self._record_civilization(
                site.species_id, site.group, site.region, None, year=year, parent_id=parent
            )
            if site._civic_census:
                site.set_civic_census(
                    PlanetsCivilizationResidents(
                        site.civilization_id, site.civilization_name, row.inhabitants
                    )
                    if row.civilization_id == parent
                    else row
                    for row in site._civic_census
                )
            prior = 0
            evidence += (
                " The colony grew its own food and formed a new government"
                " beyond the reach of its sponsor's towns and trade."
            )
        if site.knowledge_level > previous:
            site.age_knowledge(year)
        if level < 9 and previous >= 9:
            site.industry._grid_parts = 0.0
            if site._planetary_partner is not None:
                site._planetary_partner._planetary_partner = None
                site._planetary_partner = None
                self._grid_losses.add(site.civilization_id)
        site.current_level = level
        self._histories[site.civilization_id - 1].change(year, prior, level)
        site.learn_operation(year, level)
        if level > site.peak_level:
            site.peak_level = level
            self.peak_level = max(self.peak_level, level)
        notify(self.changed, PlanetsSocietyChange(year, site, previous, level, evidence))

    @property
    def settlements(self) -> list[PlanetsSettlement]:
        return self.sites


class PlanetsHusbandryShipment:
    def __init__(self, sender, receiver, workers, seed, food):
        self.sender = sender
        self.receiver = receiver
        self.workers = workers
        self.seed_sent = seed
        self.seed_received = 0.85 * seed
        self.food_sent = food
        self.food_received = 0.8 * food


class HusbandryRules:
    def share_husbandry(self, culture):
        count = len(culture.settlements)
        for k in range(count):
            home = culture.settlements[k]
            if (
                ((home.productive_harvests < 2 or home.managed_harvest <= 0) or home.nursery <= 0)
                or home.trained_helpers <= 0
            ) or home.reserve <= 0:
                continue
            population, hunter, animal = self.settlement_residents(home)
            target = -1
            best = 0
            for neighbor in self.neighbors[home.region]:
                if not population.established[neighbor]:
                    continue
                site = culture.site_in_region(home, neighbor)
                if site is not None and (
                    site.nursery >= 0.4 * population.stock[neighbor]
                    or (site.successful_teams >= 2 and site.managed_crop != home.managed_crop)
                ):
                    continue
                stock = population.stock[neighbor]
                food = (
                    self.algae.stock[neighbor]
                    if hunter is not None or (animal.is_inherited and self.depth_at(neighbor) > 0)
                    else self.shore.plants.population.stock[neighbor]
                )
                score = min(stock, food) / (
                    1 + (site.nursery if site is not None else 0) / self.founder_stock
                )
                if score > best:
                    best = score
                    target = neighbor
            if target < 0:
                continue
            parent_stock = population.stock[home.region]
            crew = min(
                0.08 * home.trained_helpers,
                min(0.1 * max(0, parent_stock - self.founder_stock), home.reserve),
            )
            seed = min(0.12 * home.nursery, 2 * crew)
            packed = min(0.1 * home.reserve, crew)
            if min(crew, seed) <= self.viable_stock or packed <= self.viable_stock:
                continue
            away = culture.site_in_region(home, target)
            if away is None:
                away = culture.add(
                    home.slot - home.region + target,
                    target,
                    home.species_id,
                    home.group,
                    founder=home,
                )
            cargo = PlanetsHusbandryShipment(home, away, crew, seed, packed)
            population.stock[home.region] -= crew
            population.stock[target] += crew
            home.stock = population.stock[home.region]
            away.stock = population.stock[target]
            home.trained_helpers -= crew
            away.trained_helpers += crew
            home.reserve -= cargo.food_sent
            away.reserve += cargo.food_received
            home.nursery -= cargo.seed_sent
            away.nursery += cargo.seed_received
            away.managed_crop = home.managed_crop
            # One experienced team can demonstrate a technique to its hosts.
            # A locally profitable use still has to be recorded in their own patch.
            if away.working_tool_uses == 0 and home.working_tool_uses >= 2:
                away.working_tool_uses = 1
            culture.report_husbandry(cargo)


class SocietyRules(HusbandryRules, ToolPractice):
    neighbors: list[list[int]]
    year: int
    societies: PlanetsSocieties | None

    if TYPE_CHECKING:
        founder_stock: float
        algal_upkeep: float
        grazer_upkeep: float
        grazing_yield: float

        def depth_at(self, region: int) -> float: ...

    def settlement_population(self, site):
        return self.settlement_residents(site)[0]

    def settlement_residents(self, site):
        # Settlement slots follow the ecology's order: aquatic hunters, land animals, inherited animals.
        plan = site.slot // self.region_count
        hunter = self.hunters[plan] if plan < len(self.hunters) else None
        if hunter is not None:
            animal = None
            return (hunter.population, hunter, animal)
        animal_index = plan - len(self.hunters)
        land_plans = len(self.diversity.animals) if self.diversity is not None else 0
        animal = (
            self.diversity.animals[animal_index]
            if animal_index < land_plans
            else self.inheritance.animals[animal_index - land_plans]
        )
        return (animal.population, hunter, animal)

    def enable_societies(self):
        if self.stone_trial is None:
            raise RuntimeError("Local tool use must be enabled to found a society.")
        if self.societies is not None:
            return self.societies
        self.societies = PlanetsSocieties(len(self.hunters) * self.region_count, self)
        # A development checkpoint can predate the society ledger. Recognize only techniques its inhabitants already use.
        for h in range(len(self.hunters)):
            for i in range(self.region_count):
                if (
                    self.hunters[h].population.established[i]
                    and self.stone_trial.practices[h][i].functional_use_intervals >= 2
                ):
                    site = self.societies.add(
                        h * self.region_count + i,
                        i,
                        self.hunters[h].species_id,
                        self.hunters[h].group,
                    )
                    site.stock = self.hunters[h].population.stock[i]
                    site.local_level = 1
                    self.societies.report(
                        self.year,
                        site,
                        1,
                        "A living community has a recorded local tool tradition.",
                    )
                    self.societies.current_level = 1
        return self.societies

    def feed_settlement(
        self, culture, hunter, region, stock, wild_catch, ordinary_work, baseline_gain
    ):
        slot = 0 if hunter.shelf else 1
        return self.feed_aquatic_settlement(
            culture,
            slot,
            hunter.species_id,
            hunter.group,
            hunter.population,
            hunter.upkeep,
            region,
            stock,
            wild_catch,
            ordinary_work,
            baseline_gain,
            self.stone_trial.practices[slot][region],
            self.stone_trial.harvests[slot][region],
        )

    def idle_tool_site(self, site):
        # A visitor may have left a nursery or funded an earlier field shift.
        # Supplies persist, but receipts for work do not carry over.
        site.local_level = 0
        site.nursery *= 1 - (self.algal_upkeep if site.managed_crop else self.grazer_upkeep)
        site.farm_feed = site.managed_harvest = site.field_tending = site.broodstock_added = 0
        site.cooperative_catch = site.cooperative_cost = site.teaching_effort = site.apprentices = 0
        site.paid_labor = site.paid_cargo = site.labor = site.food_for_trade = 0

    def feed_aquatic_settlement(
        self,
        culture,
        slot,
        species_id,
        group,
        population,
        maintenance,
        region,
        stock,
        wild_catch,
        ordinary_work,
        baseline_gain,
        wedge,
        tool,
    ):
        key = slot * self.region_count + region
        site = culture.at(key)
        if not population.established[region]:
            return baseline_gain
        if wedge.functional_use_intervals < 2:
            if site is not None:
                self.idle_tool_site(site)
            if wedge.functional_use_intervals == 1 and wedge.previous_wedge_paid:
                if site is None:
                    site = culture.add(key, region, species_id, group)
                site.stock = stock
                site.working_tool_uses = 1
                site.tool_effort = tool.shaped
                site.tool_harvest = tool.sheltered_catch
                site.repeat_tool_due = True
            return baseline_gain
        if site is None:
            site = culture.add(key, region, species_id, group)
            site.stock = stock
            site.local_level = 1
            culture.report(
                self.year,
                site,
                1,
                "Residents made a stone wedge and caught sheltered prey in two distinct intervals.",
            )
        site.local_level = 1
        site.stock = stock
        upkeep = maintenance * stock
        site.repeat_tool_due = False
        site.working_tool_uses = wedge.functional_use_intervals
        site.tool_effort = tool.shaped
        site.tool_harvest = tool.sheltered_catch
        relief = self.stone_trial.relief[region]
        site.mineral_access = relief / (0.25 + relief)
        # Benthic collectors receive attenuated surface light, with a 50-meter optical depth.
        # Increasing water depth, ice, dimmer sunlight and local shade all limit usable power.
        sunlight = (
            self.light[region] * self.initial_flux * (1 + self.brightening * (self.year // 1000000))
        )
        site.energy_access = min(
            1,
            sunlight
            * self.exposed[self.region_band[region]]
            * detmath.exp(-self.depth_at(region) / 0.05),
        )
        previous_team = site.cooperative_catch * self.grazing_yield > site.cooperative_cost
        previous_farm_work = site.managed_harvest > 0
        site.cooperative_catch = site.cooperative_cost = site.managed_harvest = site.labor = (
            site.food_for_trade
        ) = 0
        site.teaching_effort = site.apprentices = site.farm_feed = site.broodstock_added = (
            site.reserve_withdrawal
        ) = 0
        if self.algal_rate[region] <= 0:
            site.nursery = site.reserve = site.trained_helpers = 0
            site.paid_labor = site.paid_cargo = site.labor = site.food_for_trade = 0
            return baseline_gain
        # Apprentices learn to position a catcher when experienced members demonstrate a working wedge.
        # On later meals the flusher teaches that role to new participants. Both jobs cost feeding energy.
        instructors = min(0.22 * stock, 0.92 * site.trained_helpers)
        if (tool.sheltered_catch > 0 or previous_team) or previous_farm_work:
            # In a tool demonstration each experienced handler can instruct one apprentice.
            # On a later hunt or farm task, the trained helpers can teach their own replacements.
            demonstrators = (tool.shaped if tool.sheltered_catch > 0 else 0) + instructors
            site.apprentices = min(demonstrators, max(0, 0.22 * stock - instructors))
            site.teaching_effort = 0.035 * site.apprentices
        site.trained_helpers = instructors + site.apprentices
        if instructors < 0.002 * stock and site.apprentices == 0:
            site.successful_teams = 0
        captured, team_cost = self.paired_catch(region, stock, instructors, 0)
        if captured > 0:
            self.crevices[region].mature_sheltered -= captured
            self.debit_hunter_prey(region, captured)
            if self.grazing_yield * captured > team_cost and site.successful_teams < 2:
                site.successful_teams += 1
        site.cooperative_catch = captured
        site.cooperative_cost = team_cost
        coordinated = site.successful_teams >= 2 and instructors >= 0.002 * stock
        if coordinated and captured * self.grazing_yield > team_cost:
            site.local_level = 2
        # A share of a live catch becomes broodstock. The enclosed grazers must eat real algae here;
        # the rest of the food web loses that feed. Their young provide a managed harvest.
        seed = 0
        care = 0
        if coordinated and self.algae.stock[region] > self.viable_stock:
            seed = min(0.3 * captured, max(0, 3 * stock - site.nursery))
            site.broodstock_added = seed
            site.nursery += seed
            if site.nursery > 0:
                algae = self.algae.stock[region]
                feed = min(
                    0.15 * algae,
                    site.nursery * 0.72 * algae / (algae + 0.003 / self.region_count),
                )
                site.farm_feed = feed
                self.algae.stock[region] -= feed
                self.algae.local_growth[region] = max(0, self.algae.local_growth[region] - feed)
                if self.shore is not None:
                    self.shore.algal_surplus[region] = max(
                        0, self.shore.algal_surplus[region] - feed
                    )
                growth = self.grazing_yield * feed - self.grazer_upkeep * site.nursery
                site.nursery = max(0, site.nursery + growth)
                # The enclosure size and animal care are limited by the labor of local residents.
                site.managed_harvest = min(
                    site.nursery, max(0.45 * max(0, growth), site.nursery - 5 * stock)
                )
                site.nursery -= site.managed_harvest
                care = 0.008 * min(stock, site.nursery)
                if feed > 0 and site.managed_harvest * self.grazing_yield > care:
                    site.local_level = 2
        else:
            site.nursery *= 1 - self.grazer_upkeep
        meal = self.grazing_yield * (wild_catch + captured - seed + site.managed_harvest)
        gain = meal - upkeep - ordinary_work - team_cost - site.teaching_effort - care
        _, hunter, animal = self.settlement_residents(site)
        learning = hunter.learning if hunter is not None else animal.learning
        manipulation = hunter.manipulation if hunter is not None else animal.manipulation
        if self.crevices is not None and site.trained_helpers > 0:
            protected_pool = self.crevices[region]
            remaining = self.available_grazer_prey(region)
            sheltered = max(
                0,
                min(remaining, protected_pool.mature_sheltered),
            )
            # An observer can also predict where mobile prey will pass on its next
            # route. Keep it separate from the prey extracted from fixed crevices.
            moving = max(0, min(self.mobile_grazers(region), remaining - sheltered))
            depth = self.depth_at(region)
            open_fraction = depth / (depth + self.shelf_depth_km)
            mobile_patch = open_fraction * moving
            hard = sheltered + mobile_patch
            access = (
                (sheltered * protected_pool.access + mobile_patch * open_fraction) / hard
                if hard > 0
                else 0
            )
            if site.learned_foraging is None:
                site.learned_foraging = PlanetsLearnedForaging()
            from_shelter, from_mobile, tuition = site.learned_foraging.forage(
                site,
                self.year,
                stock,
                upkeep,
                baseline_gain,
                access,
                learning,
                manipulation,
                sheltered,
                mobile_patch,
                self.grazing_yield,
            )
            extra = from_shelter + from_mobile
            protected_pool.mature_sheltered -= from_shelter
            protected_pool.taken_by_tools += from_shelter
            self.debit_hunter_prey(region, extra)
            gain += self.grazing_yield * extra - tuition
            meal += self.grazing_yield * extra
        if site.food_press is not None and self.crevices is not None:
            pool = self.crevices[region]
            protected_prey = min(self.grazers.stock[region], pool.mature_sheltered)
            _, shelled = site.food_press.harvest(
                self.year,
                upkeep,
                gain,
                site.reserve,
                0,
                0,
                protected_prey * pool.access,
                self.grazing_yield,
            )
            pool.mature_sheltered -= shelled
            pool.taken_by_tools += shelled
            self.debit_hunter_prey(region, shelled)
            gain += self.grazing_yield * shelled
            meal += self.grazing_yield * shelled
        seasonal = self.follow_season(
            site,
            stock,
            upkeep,
            baseline_gain,
            manipulation,
            learning,
            0,
            hunter.movement_fraction if hunter is not None else animal.movement_rate,
        )
        meal += seasonal
        gain = self.provision_settlement(site, upkeep, gain + seasonal)
        return gain if meal + site.reserve_withdrawal > 0 else -stock

    def provision_settlement(self, site, upkeep, gain):
        # Last season's actual paid jobs set demand for working rations. Residents
        # still eat first, and this season's deposit is unavailable for payroll.
        previous_jobs = site.paid_labor + site.paid_cargo if site.current_level >= 3 else 0
        site.paid_cargo = site.paid_labor = site.labor = site.food_for_trade = 0
        site.reserve *= 0.8
        withdrawal = min(site.reserve, max(0, -gain))
        site.reserve_withdrawal = withdrawal
        site.reserve -= withdrawal
        gain += withdrawal
        saved_for_work = max(0, site.reserve - 0.12 * upkeep)
        if (
            site.managed_harvest * self.grazing_yield > 0.05 * upkeep
            and site.productive_harvests < 2
        ):
            site.productive_harvests += 1
        if (site.local_level >= 2 and gain > 0) and site.managed_harvest > 0:
            stored = min(0.24 * gain, max(0, 3 * upkeep - site.reserve))
            site.reserve += stored
            gain -= stored
        if (
            (site.local_level >= 2 and site.productive_harvests >= 2)
            and site.reserve > 0.12 * upkeep
        ) and site.managed_harvest > 0:
            site.local_level = 3
            available = max(0, gain)
            labor = min(upkeep, 0.38 * available)
            cargo = min(upkeep, 0.23 * available)
            reserve_budget = min(saved_for_work, max(0, previous_jobs - labor - cargo))
            labor_from_store = min(upkeep - labor, reserve_budget * (38.0 / 61.0))
            cargo_from_store = min(upkeep - cargo, reserve_budget - labor_from_store)
            site.paid_labor = labor + labor_from_store
            site.paid_cargo = cargo + cargo_from_store
            site.reserve -= labor_from_store + cargo_from_store
            gain -= labor + cargo
        return gain

    def _dry_kiln_ground(self, region):
        return (
            self.elevation[region] > max(self.last_waterline, self.waterline)
            and self.exposed[self.region_band[region]] > 0
        )

    def _kiln_shore(self, site, oxidant, plants):
        shop = site.industry.metalworking
        order = max(site.industry.unfilled_insulator_order, site.industry.unfilled_conductor_order)
        if (
            shop is None
            or not 0 < shop.water_depth_km <= self.shelf_depth_km
            or oxidant <= 0.15
            or (order <= 0 and shop.shore_region < 0)
        ):
            return -1, -1, 0.0

        best, origin, available = -1, -1, 0.0
        for region in self.neighbors[site.region]:
            if not self._dry_kiln_ground(region):
                continue
            source = region if self.crust_sources is None else int(self.crust_sources[region])
            growth = (
                min(max(0, plants.stock[region] - self.founder_stock), plants.local_growth[region])
                if plants is not None and plants.established[region]
                else 0.0
            )
            # Keep a surviving kiln even if another patch now has more fuel.
            if region == shop.shore_region and source == shop.shore_origin:
                return region, source, growth
            if order > 0 and (growth > available or (growth == available and region < best)):
                best, origin, available = region, source, growth
        return best, origin, available

    def work_local_minerals(self, site, oxidant):
        if self.native_metal_remaining is None:
            self.native_metal_remaining = [0.0] * self.region_count
            for r in range(self.region_count):
                source = r if self.crust_sources is None else int(self.crust_sources[r])
                self.native_metal_remaining[r] = (
                    8 * self.founder_stock * self.terrain.native_metal_exposure(source)
                )
        i = site.region
        dry = self._dry_kiln_ground(i)
        plants = self.shore.plants.population if self.shore is not None else None
        shore, origin, growth = self._kiln_shore(site, oxidant, plants)
        fuel_region = shore if shore >= 0 else i
        if dry and plants is not None and plants.established[i]:
            growth = min(max(0, plants.stock[i] - self.viable_stock), plants.local_growth[i])
        residue = (
            0.15 * site.managed_harvest
            if dry and site.managed_crop and site.farm_feed > 0 and site.nursery > 0
            else 0.0
        )
        harvested, self.native_metal_remaining[i] = site.industry.work_minerals(
            self.year,
            oxidant,
            dry or shore >= 0,
            max(0, growth) + residue,
            self.native_metal_remaining[i],
            shore,
            origin,
        )
        surplus = (
            min(growth, max(0, plants.stock[fuel_region] - self.founder_stock))
            if plants is not None and growth > 0
            else 0.0
        )
        if harvested > surplus:
            harvested = max(surplus, harvested - residue)
        if plants is not None and harvested > 0:
            plants.stock[fuel_region] -= harvested
            plants.local_growth[fuel_region] -= harvested

    def _start_neighbor_farm(self, home):
        if (
            home.local_level < 3
            or home.nursery <= 0
            or home.trained_helpers <= 0
            or home.stock <= 0
            or self.diversity is None
            or home.managed_harvest <= 0
        ):
            return False
        pop, hunter, animal = self.settlement_residents(home)
        if is_swimmer(hunter, animal) or self.depth_at(home.region) > 0:
            return False
        key = home.slot - home.region
        plants = self.shore.plants.population
        best = 0.0
        target = -1
        for j in self.neighbors[home.region]:
            peer = self.societies.at(key + j)
            if peer is not None:
                if peer.local_level >= 3 or peer.nursery > 0:
                    continue
                if peer.civilization_id != home.civilization_id:
                    continue
            if (
                pop.stock[j] < self.viable_stock
                or self.depth_at(j) > 0
                or not plants.established[j]
                or animal.suitability[j] <= 0
            ):
                continue
            score = min(pop.stock[j], plants.stock[j]) * animal.suitability[j]
            if score > best and self.founder_food_balance_at(self.diversity, animal, j) > 0:
                best = score
                target = j
        if target < 0:
            return False
        _, census = self.demography.settlement_cohort(self, home)
        if census is None or census.counts[target] <= 0 or census.counts[home.region] <= 0:
            return False
        seed = min(0.16 * home.nursery, 0.1 * pop.stock[target])
        cost = min(0.2 * home.reserve, 0.25 * seed)
        if (
            seed <= self.viable_stock
            or cost <= 0
            or home.reserve - cost < 0.12 * home.stock * animal.upkeep
        ):
            return False
        home.nursery -= seed
        home.reserve -= cost
        away = self.societies.at(key + target) or self.societies.add(
            key + target, target, home.species_id, home.group, founder=home
        )
        away.stock = pop.stock[target]
        away.nursery += 0.85 * seed
        away.managed_crop = home.managed_crop
        away.trained_helpers += min(
            0.1 * home.trained_helpers, cost * animal.learning, 0.1 * away.stock
        )
        away.working_tool_uses = max(away.working_tool_uses, 1)
        return True

    def _feed_new_nursery(self, site: PlanetsSettlement, between_harvests: bool) -> None:
        """Imported algae feed the starting herd, never the local harvest ledger."""
        if site.feed_rounds <= 0:
            return
        if between_harvests and self.depth_at(site.region) > 0:
            meal = min(site.founding_feed, 0.72 * site.nursery)
            site.nursery += self.grazing_yield * meal - self.grazer_upkeep * site.nursery
            site.founding_feed -= meal
            site.feed_rounds -= 1
        if not between_harvests or site.feed_rounds <= 0 or site.founding_feed <= 0:
            site.founding_feed = 0.0
            site.feed_rounds = 0

    def _grow_outpost(self, site, hunter, animal):
        i = site.region
        body = hunter if hunter is not None else animal
        pop = body.population
        wet = is_swimmer(hunter, animal)
        if (
            site.nursery <= 0
            or site.trained_helpers <= 0
            or pop.stock[i] <= 0
            or (self.depth_at(i) > 0) != wet
            or (wet and not site.founded_by_migrants)
        ):
            return
        food_source = self.grazers if wet else self.shore.plants.population
        if not food_source.established[i]:
            return
        available = self.mobile_grazers(i) if wet else food_source.stock[i]
        # Sponsor a few generations of local feeding, never count seed as offspring.
        rate = outpost_return(self, hunter, animal, i)
        growth = min(rate * pop.stock[i], 0.05 * available * self.grazing_yield)
        development = animal.added_development_cost if animal is not None else 0
        food = (growth + (body.upkeep + development) * pop.stock[i]) / self.grazing_yield
        if growth <= 0 or food > available - self.founder_stock:
            return
        if wet:
            self.take_bank_prey(i, food)
        else:
            food_source.stock[i] -= food
            food_source.local_growth[i] = max(0, food_source.local_growth[i] - food)
        pop.stock[i] += growth
        pop.local_growth[i] += growth
        site.stock = pop.stock[i]
        losses = hunter.loss if hunter is not None else self.shore.grazers.loss
        self.commit(pop, losses, land_animal=animal, only_region=i)
        for row in self.demography.cohorts.get(pop, ()):
            row.previous[i] = pop.stock[i]

    def can_cultivate_seed(self, site: PlanetsSettlement, stock: float | None = None) -> bool:
        """A proven land crop can keep growing from seed after wild plants disappear."""
        i = site.region
        if stock is None:
            stock = site.stock
        return (
            site.managed_crop
            and site.peak_level >= 3
            and site.nursery > self.viable_stock
            and site.working_tool_uses >= 2
            and site.successful_teams >= 2
            and stock > 0
            and site.trained_helpers >= 0.002 * stock
            and self.depth_at(i) <= 0
            and self.diversity is not None
            and self.diversity.moisture[i] > 0
            and self.stone_trial is not None
            and self.stone_trial.relief[i] > 0
            and self.initial_flux > 0
            and self.light[i] > 0
            and self.exposed[self.region_band[i]] > 0
        )

    def can_continue_farm(self, site):
        """Require a local breeding population in the right habitat for this field."""
        if site.repeat_tool_due or not self.can_cultivate_seed(site):
            return False
        pop, hunter, animal = self.settlement_residents(site)
        return (
            not is_swimmer(hunter, animal)
            and pop.established[site.region]
            and pop.stock[site.region] >= self.viable_stock
            and site.species_id == animal.species_id
            and self.demography.inhabitants(self, site) > 0
        )

    def try_local_harvest(self, site, at):
        """Work a single lapsed nursery without running trade or production elsewhere."""
        if (
            site.current_level != 2
            or site.local_level != 2
            or site.peak_level < 3
            or site.productive_harvests >= 2
            or site.reserve <= 0.05 * site.stock
            or not self.can_continue_farm(site)
        ):
            return False
        _, hunter, animal = self.settlement_residents(site)
        upkeep = hunter.upkeep if hunter is not None else animal.upkeep
        previous = site.productive_harvests
        harvest_year = self.year
        self.year = at
        try:
            self._tend_nursery(site, hunter, animal, site.stock * upkeep)
            return site.productive_harvests > previous and site.managed_harvest > 0
        finally:
            self.year = harvest_year

    def crop_covers_needs(
        self, site: PlanetsSettlement, stock: float, cultivated: float, needs: float
    ) -> bool:
        """A shrinking nursery cannot cover future meals by selling off its seed."""
        growth = cultivated - self.algal_upkeep * site.nursery
        if growth <= 0:
            return False
        harvest = max(0.48 * growth, site.nursery + growth - stock)
        return self.grazing_yield * harvest - 0.007 * min(site.nursery, stock) >= needs

    def nursery_inputs(
        self,
        site: PlanetsSettlement,
        sunlight: float,
        moisture: float,
        plants: float,
        budget: float,
        needs: float,
    ) -> tuple[float, float]:
        """Return fresh cultivation and the separate withdrawal from wild vegetation."""
        capacity = 0.8 * min(site.nursery, site.stock) * sunlight
        cultivated = min(budget, capacity * min(1, 2 * moisture))
        if (
            needs > 0
            and site.reserve >= needs
            and site.productive_harvests >= 2
            and not short_of_food(site.household_food)
            and self.can_cultivate_seed(site)
            and self.crop_covers_needs(site, site.stock, cultivated, needs)
        ):
            return cultivated, 0.0
        gathered = min(0.15 * max(0, plants - self.founder_stock), capacity - cultivated)
        return cultivated, gathered

    def _tend_nursery(self, site, hunter, animal, ration):
        """Grow the seed already entrusted to this community, debiting local forage."""
        i = site.region
        wet = self.depth_at(i) > 0
        if site.nursery > 0:
            site.managed_harvest = site.farm_feed = site.field_tending = 0.0
        aquatic = is_swimmer(hunter, animal)
        if site.repeat_tool_due:
            site.repeat_tool_due = False
            if site.stock <= 0 or aquatic != wet or self.demography.inhabitants(self, site) <= 0:
                return
            if wet:
                self.repeat_wedge(site, hunter, animal, ration)
            else:
                self.repeat_land_trial(site, animal, self.shore.plants.population, ration)
            return
        if (
            site.stock <= 0
            or site.trained_helpers <= 0
            or aquatic != wet
            or (not wet and self.diversity is None)
            or self.demography.inhabitants(self, site) <= 0
        ):
            return
        plants = self.algae if wet else self.shore.plants.population
        relief = self.stone_trial.relief[i]
        sun = self.initial_flux * (1 + self.brightening * (self.year // 1000000)) * self.light[i]
        light = min(1, sun * self.exposed[self.region_band[i]])
        if light <= 0 or relief <= 0:
            return
        if wet and site.founded_by_migrants and site.local_level < 2:
            if site.working_tool_uses == 1:
                self.repeat_wedge(site, hunter, animal, ration, instructor=True)
            elif site.working_tool_uses >= 2:
                self.work_shelf_team(site, ration)
            return
        if site.nursery <= 0:
            if site.working_tool_uses < 2 or site.local_level < 1:
                return
            if wet:
                self.work_shelf_team(site, ration)
                return
            available = max(0, plants.stock[i] - self.founder_stock) if plants.established[i] else 0
            prey, donor = self.bank_prey(i)
            _, profit, _, remaining, gathered = self.team_harvest(
                site,
                site.stock,
                site.trained_helpers,
                animal.manipulation * site.mineral_access,
                animal.plant_diet,
                available,
                prey,
            )
            self.take_bank_prey(donor, prey - remaining)
            plants.stock[i] -= gathered
            plants.local_growth[i] = max(0, plants.local_growth[i] - gathered)
            site.reserve = max(0, min(3 * ration, site.reserve + profit))
            return
        if not plants.established[i] and (wet or not self.can_cultivate_seed(site)):
            return
        moisture = self.algal_rate[i] if wet else self.diversity.moisture[i]
        wild = plants.stock[i] if plants.established[i] else 0
        needs = 0 if wet else site.stock * (animal.upkeep + animal.added_development_cost)
        cultivated, gathered = self.nursery_inputs(site, light, moisture, wild, float("inf"), needs)
        feed = cultivated + gathered
        growth = (
            feed * (1 if site.managed_crop else self.grazing_yield)
            - (self.algal_upkeep if site.managed_crop else self.grazer_upkeep) * site.nursery
        )
        if growth <= 0:
            return
        harvest = max(0.48 * growth, site.nursery + growth - site.stock)
        pupils = min(site.trained_helpers, max(0, 0.23 * site.stock - site.trained_helpers))
        work = 0.007 * min(site.nursery, site.stock)
        net = self.grazing_yield * harvest - work
        if net <= 0:
            return
        plants.stock[i] -= gathered
        plants.local_growth[i] = max(0, plants.local_growth[i] - gathered)
        if wet and self.shore is not None:
            self.shore.algal_surplus[i] = max(0, self.shore.algal_surplus[i] - gathered)
        site.nursery += growth - harvest
        site.farm_feed = feed
        site.field_tending = work
        site.managed_harvest = harvest
        site.mineral_access = relief / (0.25 + relief)
        if wet:
            site.energy_access = min(
                1, sun * self.exposed[self.region_band[i]] * detmath.exp(-self.depth_at(i) / 0.05)
            )
        else:
            site.energy_access = light
            if site.working_tool_uses < 2 and animal.manipulation * site.mineral_access > 0:
                site.working_tool_uses += 1
        instructors = site.trained_helpers
        site.apprentices = min(pupils, 0.25 * net / 0.04)
        site.trained_helpers += site.apprentices
        site.teaching_effort = 0.04 * site.apprentices
        net -= site.teaching_effort
        site.reserve = min(3 * ration, site.reserve + net)
        if self.grazing_yield * harvest > 0.05 * ration and site.productive_harvests < 2:
            site.productive_harvests += 1
        if site.local_level < 2:
            if (
                not wet
                and site.working_tool_uses >= 2
                and instructors >= 0.002 * site.stock
                and net > 0
            ):
                site.successful_teams = min(2, site.successful_teams + 1)
                if site.successful_teams >= 2:
                    site.local_level = 2
            return
        if site.productive_harvests >= 2 and site.reserve > 0.12 * ration:
            site.local_level = 3
            site.paid_labor = max(site.paid_labor, min(ration, 0.38 * net))
            site.paid_cargo = max(site.paid_cargo, min(ration, 0.23 * net))

    def workshop_delay(self, civ_id: int, *, planning: bool = False) -> int | None:
        """Plan a follow-up, then recheck real surplus on the work date."""
        if self.societies is None:
            return None
        delay = None
        for site in self.societies.settlements:
            if site.civilization_id != civ_id:
                continue
            if site.repeat_tool_due:
                delay = 1000 if delay is None else min(1000, delay)
                continue
            if site.current_level < 1:
                continue
            _, hunter, animal = self.settlement_residents(site)
            if site.local_level < 3:
                if site.working_tool_uses >= 2 and site.trained_helpers > 0:
                    if is_swimmer(hunter, animal) and site.nursery <= 0:
                        if site.local_level >= 2 and not self.algae.established[site.region]:
                            continue
                        caught, cost = self.paired_catch(
                            site.region, site.stock, site.trained_helpers, self.founder_stock
                        )
                        if self.grazing_yield * caught <= cost:
                            continue
                    years = 1000 if site.local_level < 2 else 100
                    delay = years if delay is None else min(years, delay)
                continue
            ration = site.stock * (hunter.upkeep if hunter is not None else animal.upkeep)
            paid, _ = self._workshop_budget(site, ration)
            if paid <= 0 and not (
                planning
                and site.paid_labor > 0
                and site.managed_harvest > 0
                and site.peak_level < 9
            ):
                continue
            if site.current_level >= 9 or site.industry.district_retry_due:
                return 1
            years = int(_PREPARATION_YEARS[site.current_level] * (2 - min(1, site.labor)) + 0.5)
            delay = years if delay is None else min(years, delay)
        return delay

    def _workshop_budget(self, site: PlanetsSettlement, ration: float) -> tuple[float, float]:
        if (
            site.stock <= 0
            or site.managed_harvest <= 0
            or site.paid_labor <= 0
            or self.demography.inhabitants(self, site) <= 0
        ):
            return 0.0, 0.0
        pantry = max(0, site.household_food - _DONOR_RESERVE) * site.stock
        stores = max(0, site.reserve - 0.12 * ration)
        ledger = site.industry.records
        granary = ledger.available_rations if ledger else 0.0
        available = pantry + stores + granary
        # Annual service has a recurring payroll. Preserve food for the following shifts.
        if site.current_level >= 9 or site.industry.district_retry_due:
            available = min(available, max(0.15 * ration, 0.25 * available))
        if site.current_level == 3 and granary > 0:
            # Leave some surplus for successors while they learn to manage the stores.
            available = min(available, max(0.04 * ration, 0.25 * available))
        # A rounding remainder left at the reserve floor cannot fund another round.
        if available <= 1e-12 * ration:
            return 0.0, pantry
        return min(site.paid_labor + site.paid_cargo, available), pantry

    def _pay_workshop(self, site: PlanetsSettlement, ration: float) -> tuple[float, float]:
        paid, pantry = self._workshop_budget(site, ration)
        if paid <= 0:
            return 0.0, 0.0
        ledger = site.industry.records
        issued = ledger.issue_rations(paid) if ledger else 0.0
        food = min(paid - issued, pantry)
        site.household_food -= food / site.stock
        site.reserve -= paid - issued - food
        return paid / (site.paid_labor + site.paid_cargo), issued

    def work_between_harvests(
        self, year: int, oxidant: float, working: list[PlanetsSettlement]
    ) -> None:
        if self.societies is None:
            return
        harvest_year = self.year
        self.year = year
        try:
            # A neighboring settlement of the same species may be on a different clock.
            self.societies._working_civilizations = {site.civilization_id for site in working}
            self._work_and_trade(self.societies, oxidant, working, harvest_year, True)
            # Work from the opening roster so today's arrivals cannot sponsor another move.
            for home in tuple(working):
                if not self._start_neighbor_farm(home):
                    found_outpost(self, home)
            if self.earthworks or self.retired_crossings:
                self.finish_passages()
        finally:
            self.societies._working_civilizations = None
            self.year = harvest_year

    def finish_settlement_season(
        self, culture: PlanetsSocieties, atmospheric_oxidant: float
    ) -> None:
        self._work_and_trade(culture, atmospheric_oxidant, culture.settlements, self.year, False)
        self.share_husbandry(culture)
        self.hire_foraging_mentors(culture)

    def _work_and_trade(
        self,
        culture: PlanetsSocieties,
        atmospheric_oxidant: float,
        sites: list[PlanetsSettlement],
        harvest_year: int,
        between_harvests: bool,
    ) -> None:
        # Ordinary harvests and paid rounds run the same operations in settlement order.
        culture.spaceflight.age(self.year)
        standing_routes = self.previous_operating_routes(culture, sites)
        powered_ports = self.run_settlement_workshops(
            culture, atmospheric_oxidant, sites, harvest_year, between_harvests
        )
        self.renew_operating_routes(culture, standing_routes)
        self.trade_settlement_goods(culture, powered_ports, sites)
        self.supply_and_operate_district_ports(culture, sites)
        supply_remote_contacts(self, sites)
        self.trade_local_workshop_materials(sites)
        for site in sites:
            school = site.industry.school
            if school is None or not school.needs_sample(self.year):
                continue
            wet = self.depth_at(site.region) > 0
            for peer in self.neighbors[site.region]:
                if (self.depth_at(peer) > 0) != wet:
                    continue
                relief = self.stone_trial.relief[peer]
                school.receive_sample(
                    site.industry, site.industry, peer, self.year, relief / (0.25 + relief), 4, 0
                )
                if not school.needs_sample(self.year):
                    break
        self.record_settlement_levels(culture, sites, between_harvests)

    def previous_operating_routes(
        self, culture: PlanetsSocieties, sites: list[PlanetsSettlement]
    ) -> list[tuple[PlanetsSettlement, PlanetsSettlement]]:
        # Keep the previous shift's operating routes. A regional terminal can
        # renew an actual maintenance delivery as soon as this shift's crews,
        # pay, parts and power are available. A route that cannot depart
        # can try again after the regular round of trade and repairs.
        standing_routes = []
        for site in sites:
            next = site.industry.district_service_peer(self.year)
            if next <= site.region:
                continue
            peer = culture.site_in_region(site, next)
            if peer is not None and peer.industry.district_service_peer(self.year) == site.region:
                standing_routes.append((site, peer))
        return standing_routes

    def run_settlement_workshops(
        self, culture, atmospheric_oxidant, sites, harvest_year, between_harvests
    ):
        powered_ports = []
        for k in range(len(sites) - 1, -1, -1):
            site = sites[k]
            i = site.region
            population, hunter, animal = self.settlement_residents(site)
            upkeep = hunter.upkeep if hunter is not None else animal.upkeep
            if site.feed_rounds:
                self._feed_new_nursery(site, between_harvests)
            if between_harvests and not population.established[i]:
                self._grow_outpost(site, hunter, animal)
            if not population.established[i] or site.species_id != (
                hunter.species_id if hunter is not None else animal.species_id
            ):
                # Only the ecology census can remove a site from the global list.
                if between_harvests:
                    continue
                culture.report(
                    self.year,
                    site,
                    0,
                    hunter.loss[i]
                    if hunter is not None and hunter.loss[i] is not None
                    else "The local breeding population was lost.",
                )
                culture.remove(k)
                continue
            site.stock = population.stock[i]
            if between_harvests:
                if site.food_press is not None and site.food_press.local_batch:
                    self._local_press(site, hunter, animal, order=False)
                self._tend_nursery(site, hunter, animal, site.stock * upkeep)
            if site.knowledge_level > site.current_level:
                site.age_knowledge(self.year)
            # Restart cultivation before paying to reopen an abandoned workshop.
            if site.local_level >= 3:
                ration = site.stock * upkeep
                paid, issued = self._pay_workshop(site, ration) if between_harvests else (1, 0.0)
                site.labor = min(1, paid * site.paid_labor / ration)
                site.food_for_trade = min(1, paid * site.paid_cargo / ration)
                if site.current_level < 3 and site.peak_level >= 4 and site.knowledge_level < 4:
                    site.industry.idle()
                    continue
                has_tools = (
                    site.working_tool_uses >= 2
                    if hunter is None
                    else self.stone_trial.practices[site.slot // self.region_count][
                        i
                    ].functional_use_intervals
                    >= 2
                )
                crew = PlanetsWorkshopCrew(
                    hunter.body_size if hunter is not None else animal.body_size,
                    hunter.manipulation if hunter is not None else animal.manipulation,
                    hunter.learning if hunter is not None else animal.learning,
                    site.trained_helpers / site.stock,
                    site.workshop_pupils,
                    has_tools,
                    animal.sequence_capacity
                    if animal is not None
                    else PlanetsWorkshopCrew.ancestral_capacity(hunter.body_size, hunter.learning),
                )
                site.industry.learned_inquiry_share = (
                    site.learned_foraging.skilled_share
                    if (
                        site.learned_foraging.work_year
                        if site.learned_foraging is not None
                        else None
                    )
                    == harvest_year
                    else 0
                )
                site.industry.cohort_biomass = self.founder_stock
                site.industry.configure_metalworking(self.depth_at(i))
                site.industry.produce(
                    site.labor,
                    site.food_for_trade,
                    site.mineral_access,
                    site.energy_access,
                    i,
                    site.stock,
                    self.year,
                    self.history_seed,
                    site.species_id,
                    crew,
                    self.light[i]
                    * self.exposed[self.region_band[i]]
                    * self.initial_flux
                    * (1 + self.brightening * (self.year // 1000000)),
                    self.depth_at(i),
                )
                if site.managed_harvest > 0 and site.productive_harvests >= 2:
                    site.industry.stock_granary(crew, ration, site.food_for_trade, issued)
                self.work_local_minerals(site, atmospheric_oxidant)
                if site.industry.computer_operations > 0:
                    powered_ports.append(site)
            else:
                site.industry.idle()
            site.industry.open_district(
                site.stock,
                min(1, site.energy_access + site.industry.solar_input_gain),
                site.trained_helpers / site.stock,
                site.workshop_pupils,
                animal.learning if animal is not None else hunter.learning,
            )
        return powered_ports

    def _buy_service_contacts(
        self,
        culture: PlanetsSocieties,
        town: PlanetsSettlement,
        peer: PlanetsSettlement,
        due: float,
    ) -> None:
        buyer = town.industry
        port = buyer.regional_port
        assert port is not None
        if _covers_order(port.contacts, due):
            return
        PlanetsIndustry.send_replacement_order(buyer, buyer, service_target=due)
        if not _covers_order(port.contacts, due):
            PlanetsIndustry.send_replacement_order(peer.industry, buyer, service_target=due)
        for other in self.neighbors[town.region]:
            if _covers_order(port.contacts, due):
                return
            if other != peer.region:
                seller = culture.site_in_region(town, other)
                if seller is not None and seller.local_level >= 3:
                    PlanetsIndustry.send_replacement_order(
                        seller.industry, buyer, service_target=due
                    )

    def _restock_district_pair(
        self, culture: PlanetsSocieties, site: PlanetsSettlement, peer: PlanetsSettlement
    ) -> None:
        a, b = site.industry, peer.industry
        if site.stock <= 0 or peer.stock <= 0:
            return
        send_a = 0.0002 * peer.stock / site.stock
        send_b = 0.0002 * site.stock / peer.stock
        assert a.regional_port is not None and b.regional_port is not None
        if _covers_order(a.regional_port.contacts, send_a) and _covers_order(
            b.regional_port.contacts, send_b
        ):
            return
        hold_a = a._terminal_reservation(send_a)
        hold_b = b._terminal_reservation(send_b)
        if hold_a is None or hold_b is None:
            return
        # Only uncommitted resources may go into making or carrying replacements.
        with a._reserve_terminal_shift(*hold_a), b._reserve_terminal_shift(*hold_b):
            self._buy_service_contacts(culture, site, peer, send_a)
            self._buy_service_contacts(culture, peer, site, send_b)

    def renew_operating_routes(
        self,
        culture: PlanetsSocieties,
        standing_routes: list[tuple[PlanetsSettlement, PlanetsSettlement]] | None,
    ) -> None:
        if standing_routes is not None:
            for site, peer in standing_routes:
                # A settlement can have disappeared during this shift. Only
                # the surviving sites that prepaid their work may dispatch.
                if (
                    (site.local_level >= 3 and peer.local_level >= 3)
                    and culture.site_in_region(site, site.region) is site
                ) and culture.site_in_region(site, peer.region) is peer:
                    self._restock_district_pair(culture, site, peer)
                    PlanetsIndustry.operate_district_link(site.industry, peer.industry)

    def trade_settlement_goods(self, culture, powered_ports, sites):
        contact_freight = {}
        if len(powered_ports) >= 2:
            for site in powered_ports:
                for neighbor in self.neighbors[site.region]:
                    if neighbor <= site.region:
                        continue
                    partner = culture.site_in_region(site, neighbor)
                    if partner is None:
                        continue
                    quoted, here, there = PlanetsIndustry.quote_contact_freight(
                        site.industry, partner.industry
                    )
                    if not quoted:
                        continue
                    # One port can serve just one link. Allow its largest funded
                    # order, without adding all possible orders together.
                    contact_freight[site.industry] = max(
                        here, contact_freight.get(site.industry, 0.0)
                    )
                    contact_freight[partner.industry] = max(
                        there, contact_freight.get(partner.industry, 0.0)
                    )
        for site in sites:
            if site.local_level < 3:
                continue
            for neighbor in self.neighbors[site.region]:
                if neighbor <= site.region:
                    continue
                partner = culture.site_in_region(site, neighbor)
                if partner is not None and partner.local_level >= 3:
                    PlanetsIndustry.exchange(
                        site.industry,
                        partner.industry,
                        contact_freight.get(site.industry, 0.0),
                        contact_freight.get(partner.industry, 0.0),
                    )
        # Isolated markets can send their carriers farther after direct neighbors
        # have had first call on the transport budget. Both endpoints must have goods.
        for site in sites:
            if (site.local_level < 3 or site.labor <= 0) or site.industry.physical_trades > 0:
                continue
            population = self.settlement_population(site)
            self.try_occupied_market(culture, site, population, contact_freight)

    def supply_and_operate_district_ports(self, culture, sites):
        # A district order pays its own freight and ore, independently of food barter.
        for site in sites:
            hub = site.industry
            if site.local_level < 3 or not hub.has_port_stock:
                continue
            PlanetsIndustry.send_replacement_order(hub, hub)
            PlanetsIndustry.supply_district(hub, hub, site.workshop_pupils)
            for next in self.neighbors[site.region]:
                town = culture.site_in_region(site, next)
                if town is None or town.local_level < 3 or town.stock <= 0:
                    continue
                port = town.industry.regional_port
                if port is not None and port.supplier == site.region:
                    PlanetsIndustry.send_replacement_order(hub, town.industry)
                PlanetsIndustry.supply_district(hub, town.industry, town.workshop_pupils)
        for site in sites:
            if site.local_level < 3 or site.industry.regional_port is None:
                continue
            for next in self.neighbors[site.region]:
                if next <= site.region:
                    continue
                town = culture.site_in_region(site, next)
                if town is not None and town.local_level >= 3:
                    PlanetsIndustry.operate_district_link(site.industry, town.industry)

    def _local_press(self, site, hunter, animal, order):
        i = site.region
        ration = site.stock * (hunter.upkeep if hunter is not None else animal.upkeep)
        if order and site.reserve >= ration:
            return
        wet = self.depth_at(i) > 0
        aquatic = is_swimmer(hunter, animal)
        if wet != aquatic or site.local_level < 3 or self.demography.inhabitants(self, site) <= 0:
            return
        if wet:
            if self.crevices is None:
                return
            pool = self.crevices[i]
            prey = min(pool.mature_sheltered, max(0, self.grazers.stock[i] - self.founder_stock))
            prey *= pool.access
            share = plants = 0.0
        else:
            stock = self.shore.plants.population
            plants = max(0, stock.stock[i] - self.founder_stock) if stock.established[i] else 0
            share = animal.plant_diet
            prey, donor = self.bank_prey(i)
        if order:
            request = min(
                (ration - site.reserve) / self.grazing_yield,
                0.24 * share * plants + 0.22 * (1 - share) * prey,
            )
            if request > 0:
                if site.food_press is None:
                    site.food_press = PlanetsFoodPress()
                site.food_press.order(site, self.year, self.founder_stock, request)
            return
        ground, shelled = site.food_press.harvest(
            self.year,
            ration,
            0,
            site.reserve,
            share,
            plants,
            prey,
            self.grazing_yield,
            local=True,
        )
        if wet:
            pool.mature_sheltered -= shelled
            pool.taken_by_tools += shelled
            self.debit_hunter_prey(i, shelled)
        else:
            stock.stock[i] -= ground
            stock.local_growth[i] = max(0, stock.local_growth[i] - ground)
            self.take_bank_prey(donor, shelled)
        site.reserve += self.grazing_yield * (ground + shelled)

    def record_settlement_levels(self, culture, sites, between_harvests):
        culture.prepare_grid_reserves(self.year, sites)
        # A harvest can remove sites before this all-government review.
        culture._grid_losses.clear()
        culture.current_level = 0
        for site in sites:
            if between_harvests and site.industry.machine_output > 0 and site.labor > 0:
                _, hunter, animal = self.settlement_residents(site)
                self._local_press(site, hunter, animal, order=True)
            elif not between_harvests and site.industry.machine_output > 0:
                if site.food_press is None:
                    site.food_press = PlanetsFoodPress()
                site.food_press.order(site, self.year, self.founder_stock)
            higher = 0 if site.local_level < 3 else site.industry.finish()
            level = max(site.local_level, higher)
            if level == 9 and culture._has_coordination(site):
                level = 10
            if site.local_level >= 3:
                site.industry.record_terminal_progress(self.year)
            site.new_workshop_peak = level > site.peak_level
            if level != site.current_level:
                culture.report(self.year, site, level, self.describe_change(site, level))
            site.maintain_knowledge(self.year)
            site.renew_farming(
                self.year, peer=culture.site_in_region(site, site.industry.last_packet_peer)
            )
            culture.current_level = max(culture.current_level, level)
            if site.industry.records is not None:
                culture.observe_market(self.year, site)
        if between_harvests:
            for site in culture.settlements:
                culture.current_level = max(culture.current_level, site.current_level)

        if culture.peak_level >= 8:
            culture.spaceflight.refresh(self.year, culture.settlements, sites)

    def hire_foraging_mentors(self, culture):
        for lab in culture.settlements:
            if (
                (lab.industry.confirmed_predictions < 2 or lab.industry.experiments <= 0)
                or lab.reserve <= 0
            ) or (
                lab.learned_foraging.skilled_share if lab.learned_foraging is not None else 0
            ) > 0.03:
                continue
            animals = self.settlement_population(lab)
            for adjacent in self.neighbors[lab.region]:
                from_ = culture.site_in_region(lab, adjacent)
                if (
                    from_.learned_foraging if from_ is not None else None
                ) is None or not animals.established[adjacent]:
                    continue
                workers = from_.learned_foraging.offer_mentor(
                    min(
                        0.02 * lab.stock,
                        min(
                            lab.reserve,
                            max(0, animals.stock[adjacent] - self.founder_stock),
                        ),
                    )
                )
                if workers <= self.viable_stock:
                    continue
                if lab.learned_foraging is None:
                    lab.learned_foraging = PlanetsLearnedForaging()
                from_.learned_foraging.send_mentor(lab.learned_foraging, workers, self.year)
                animals.stock[adjacent] -= workers
                animals.stock[lab.region] += workers
                from_.stock = animals.stock[adjacent]
                lab.stock = animals.stock[lab.region]
                delivered = 0.8 * workers
                lab.reserve -= workers
                from_.reserve += delivered
                culture.report_mentor_payment(lab, from_, workers, delivered)
                break

    def trade_local_workshop_materials(self, sites):
        sellers = None
        for buyer in sites:
            order = buyer.industry
            if (buyer.local_level < 3 or order.physical_trades == 0) or (
                order.unfilled_conductor_order <= 0 and order.unfilled_insulator_order <= 0
            ):
                continue
            if sellers is None:
                sellers = {}
                for site in sites:
                    stock = site.industry.metalworking
                    if (
                        stock is None or site.local_level < 3
                    ) or site.industry.physical_trades == 0:
                        continue
                    sellers.setdefault(site.region, []).append(site)
            for neighbor in self.neighbors[buyer.region]:
                for seller in sellers.get(neighbor, ()):
                    if seller.species_id != buyer.species_id:
                        PlanetsIndustry.fill_electrical_orders(seller.industry, order, 1)
                    PlanetsIndustry.quote_shore_materials(seller.industry, order, self.year)

    def try_occupied_market(self, culture, home, population, contact_freight):
        carrying_range = 4
        visited = [0] * (1 + 2 * carrying_range * (carrying_range + 1))
        start = 0
        count = 1
        visited[0] = home.region
        for distance in range(1, carrying_range + 1):
            end = count
            for i in range(start, end):
                for next in self.neighbors[visited[i]]:
                    if not population.established[next] or next in visited[:count]:
                        continue
                    visited[count] = next
                    count += 1
                    if distance == 1:
                        continue
                    partner = culture.site_in_region(home, next)
                    if (partner is None or partner.local_level < 3) or partner.labor <= 0:
                        continue
                    PlanetsIndustry.exchange_cargo(
                        home.industry,
                        partner.industry,
                        distance,
                        contact_freight.get(home.industry, 0.0),
                        contact_freight.get(partner.industry, 0.0),
                    )
                    if home.industry.physical_trades > 0:
                        return
            if count == end:
                return
            start = end

    def describe_change(self, site, level):
        if site.working_tool_uses >= 2 and level > site.current_level:
            if level == 1:
                return "Residents repeatedly shaped tools and used them to pry open food."
            if level == 2:
                return "Experienced gatherers taught helpers to work the same patch together; the food paid for their work."
            if level == 3:
                return (
                    "Tended food plants yielded repeated harvests and residents stored surplus rations."
                    if site.managed_crop
                    else "Enclosed grazers fed on local plants and supplied repeated harvests and stored rations."
                )
        if level < site.current_level:
            if level == 0 and site.working_tool_uses >= 2:
                return "The residents could no longer obtain enough food from their tools, team work, or managed food supply."
            if level == 1:
                return (
                    "Too few trained helpers remained to work as a team."
                    if site.trained_helpers < 0.002 * site.stock
                    else "The team no longer earned its working costs through a coordinated hunt or the managed nursery."
                )
            if level == 2:
                return (
                    "The managed nursery supplied no harvest this interval."
                    if site.managed_harvest <= 0
                    else "The harvest and stored rations could no longer support a permanent settlement."
                )
            if level == 3:
                if site.labor <= 0:
                    return "Food consumption left no available labor to ship cargo."
                return (
                    "Neighbors bartered, but the communities could not maintain a shared written account of the exchange."
                    if site.industry.physical_trades > 0
                    else "Neither the local granary nor an exchange with a neighbor kept a ledger in use."
                )
            if level == 4:
                return "Accounting continued, but the shared works fell below operating capacity."
            if level == 5:
                return "The settlement maintained public works but could no longer reproduce its instrument measurements."
            if (
                level == 6
                and (
                    site.industry.design.has_builders if site.industry.design is not None else None
                )
                != True
            ):
                return "The workshop could no longer reproduce and fit its mill design with local workers and tools."
            if (
                level == 6
                and (
                    (service := site.industry.maintenance) is not None
                    and service.mill_parts_required > 0
                    and (service.parts_installed <= 0)
                )
            ) and site.industry.power_generated > 0:
                return (
                    "The mill had no qualified specialists to service its worn bearings."
                    if service.specialists <= 0
                    else "The workshop could not fit enough replacement bearings to run the mill."
                )
            if level == 6 and site.industry.power_generated <= 0:
                if site.industry.unfilled_insulator_order > 0:
                    return "The submerged workshop could not get enough watertight insulation for its generator."
                if site.industry.unfilled_conductor_order > 0:
                    return "The workshop lacked conductive metal to build or replace its generator."
            if level == 6:
                return (
                    "The settlement generated no power for its industry."
                    if site.industry.power_generated <= 0
                    else "The machine output fell below operating capacity."
                )
            if level == 7 and (bench := site.industry.precision) is not None:
                if bench.status == "contact outside fit tolerance":
                    return "The mill kept running, but the workshop's new contacts did not fit the control socket."
                if bench.status == "no trained successor":
                    return "The mill kept running, but no trained successor could fit the electronic controls."
            if level == 7:
                return "The machines kept working but precision electronics supplied no usable readings."
            if level == 8 and (
                (port := site.industry.maintenance) is not None
                and port.attempted_network_supply == True
            ):
                return (
                    "The other port could not supply its end of the link."
                    if port.network_shortage is None
                    else "The link could not be serviced because this port ran short of "
                    + port.network_shortage
                    + "."
                )
            if level == 8:
                return (
                    "Electronics were active, but the local computer processed no data."
                    if site.industry.computer_operations <= 0
                    else "The local computer operated, but no packet was exchanged with a powered peer."
                )
        if level == 1:
            return "Local residents practiced tool use."
        if level == 2:
            return (
                "Trained workers cooperated in a productive nursery, retaining the coordination learned by flushers and catchers."
                if site.managed_harvest > 0
                and site.cooperative_catch * self.grazing_yield <= site.cooperative_cost
                else "Trained flushers and catchers repeated a coordinated hunt that paid both workers' costs."
            )
        if level == 3:
            return (
                "Managed grazers produced repeated harvests and the settlement stored surplus food."
            )
        if level == 4:
            if site.industry.records and site.industry.records.operating_granary:
                return "Trained clerks used the granary ledger to pay workers and store food for the next crew."
            return "Clerks in both settlements read their predecessors’ records and signed for a new shipment."
        if level == 5:
            return "The settlement supplied and maintained shared public works."
        if level == 6:
            return "Local crews invested food, materials and labor in experiments and correctly predicted two measurements."
        if level == 7:
            return "A later crew reproduced the taught hoist design, fitted a mill coupling, and a powered mill processed ore."
        if level == 8:
            return "A successor learned the master gauge, fitted contacts to a different socket, and powered a working sensor."
        if level == 10:
            return _SHARED_RESERVE
        if level == 9:
            if site.current_level == 10:
                return _LOST_RESERVE
            return "Two settlements delivered replacement contacts, powered both ends of their link, and exchanged computer messages."
        return "A working capability changed."
