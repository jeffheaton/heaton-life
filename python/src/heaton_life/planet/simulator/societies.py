"""Local societies, subsistence, trade and the ordered settlement season."""

from collections import deque
from dataclasses import dataclass

from heaton_life.core import detmath

from ..random import Pcg32
from ..summation import ordered_sum
from .adjustments import InterventionUnavailable
from .civil_water import PlanetsCivilWaterTransfer
from .distant_food import _DONOR_RESERVE, _RELIEF_TARGET, DistantFood, PlanetsDistantFoodRelief
from .foraging import PlanetsLearnedForaging
from .industry import PlanetsFoodPress, PlanetsIndustry, PlanetsWorkshopCrew
from .migration import PlanetsSettlementMigration
from .seaway import local_destination

_CARRY_FRACTION = 0.04


def notify(observers, *args):
    for observer in tuple(observers):
        observer(*args)


class PlanetsSocietyChange:
    def __init__(self, year, site, previous, level, evidence):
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


@dataclass(frozen=True, slots=True)
class PlanetsCivilizationResidents:
    """Local residents of one civilization, independent of the settlement's governor."""

    civilization_id: int
    civilization_name: str
    inhabitants: int

    def with_count(self, count: int):
        return PlanetsCivilizationResidents(self.civilization_id, self.civilization_name, count)


def _apportion_civic(census, total):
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
        self.last_drought_survival_year = -1
        self.last_migration_assessment = -1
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
        self.tool_effort = 0.0
        self.tool_harvest = 0.0
        self.managed_crop = False
        self.field_tending = 0.0
        self.slot = slot
        self.region = region
        self.species_id = species_id
        self.group = group
        self.civilization = civilization
        self._civic_census = ()

    @property
    def civilization_id(self) -> int:
        return self.civilization.id

    @property
    def civilization_name(self) -> str:
        return self.civilization.name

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

    def set_civic_census(self, rows):
        rows = tuple(
            sorted((r for r in rows if r.inhabitants > 0), key=lambda r: r.civilization_id)
        )
        self._civic_census = (
            () if len(rows) == 1 and rows[0].civilization_id == self.civilization_id else rows
        )

    def move_civic_residents(self, destination, source_before, destination_before, moving):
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
        self._civilizations = []
        self._survey_societies = {}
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
        self.sites = []
        self.land_trials = None
        self.current_level = 0
        self.peak_level = 0
        self.changed = []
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

    def at(self, key):
        return (
            None
            if (key < 0 or key >= len(self.index)) or self.index[key] == 0
            else self.sites[self.index[key] - 1]
        )

    def site_in_region(self, site, region):
        if region < 0:
            return None
        peer = self.at(site.slot - site.region + region)
        return (
            peer
            if (peer is not None and peer.species_id == site.species_id) and peer.region == region
            else None
        )

    @property
    def civilizations(self) -> tuple[PlanetsCivilization, ...]:
        return tuple(self._civilizations)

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
        self.sites.append(site)
        self.index[key] = len(self.sites)
        return site

    def _record_civilization(self, species_id, group, region, survey_name):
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
            self._web.year if self._web is not None else 0,
        )
        self._civilizations.append(civilization)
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

    def report(self, year, site, level, evidence):
        previous = site.current_level
        if level == previous:
            return
        site.current_level = level
        site.peak_level = max(level, site.peak_level)
        self.peak_level = max(self.peak_level, level)
        notify(self.changed, PlanetsSocietyChange(year, site, previous, level, evidence))

    @property
    def settlements(self):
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


class SocietyRules(HusbandryRules):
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
        if site is None:
            if wedge.functional_use_intervals < 2:
                return baseline_gain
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
        captured = 0
        team_cost = 0
        if instructors >= 0.002 * stock and self.crevices is not None:
            pool = self.crevices[region]
            prey = min(self.grazers.stock[region], pool.mature_sheltered)
            if prey > 0 and pool.access > 0:
                team = min(0.12 * stock, 2 * instructors)
                # The flusher dislodges a grazer and the second worker intercepts the escaping prey.
                captured = min(
                    prey,
                    team * pool.access * prey / (prey + 0.0003 / self.region_count),
                )
                team_cost = 0.035 * team
                pool.mature_sheltered -= captured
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

    def work_local_minerals(self, site, oxidant):
        if self.native_metal_remaining is None:
            self.native_metal_remaining = [0.0] * self.region_count
            for r in range(self.region_count):
                source = r if self.crust_sources is None else int(self.crust_sources[r])
                self.native_metal_remaining[r] = (
                    8 * self.founder_stock * self.terrain.native_metal_exposure(source)
                )
        i = site.region
        dry = (
            self.elevation[i] > max(self.last_waterline, self.waterline)
            and self.exposed[self.region_band[i]] > 0
        )
        plants = self.shore.plants.population if self.shore is not None else None
        growth = (
            min(max(0, plants.stock[i] - self.viable_stock), plants.local_growth[i])
            if plants is not None and plants.established[i]
            else 0
        )
        harvested, self.native_metal_remaining[i] = site.industry.work_minerals(
            self.year, oxidant, dry, max(0, growth), self.native_metal_remaining[i]
        )
        if plants is not None and harvested > 0:
            plants.stock[i] -= harvested
            plants.local_growth[i] -= harvested

    def finish_settlement_season(self, culture, atmospheric_oxidant):
        standing_routes = SocietyRules.previous_operating_routes(culture)
        powered_ports = self.run_settlement_workshops(culture, atmospheric_oxidant)
        SocietyRules.renew_operating_routes(culture, standing_routes)
        self.trade_settlement_goods(culture, powered_ports)
        self.supply_and_operate_district_ports(culture)
        self.trade_local_workshop_materials(culture.settlements)
        self.record_settlement_levels(culture)
        self.share_husbandry(culture)
        self.hire_foraging_mentors(culture)

    @staticmethod
    def previous_operating_routes(culture):
        # Keep the previous shift's operating routes. A regional terminal can
        # renew an actual maintenance delivery as soon as this shift's crews,
        # pay, parts and power are available. A route that cannot depart
        # can try again after the regular round of trade and repairs.
        standing_routes = []
        for site in culture.settlements:
            next = site.industry.last_packet_peer
            if not site.industry.port_operating or next <= site.region:
                continue
            peer = culture.site_in_region(site, next)
            if (
                peer is not None and peer.industry.port_operating
            ) and peer.industry.last_packet_peer == site.region:
                standing_routes.append((site, peer))
        return standing_routes

    def run_settlement_workshops(self, culture, atmospheric_oxidant):
        sites = culture.settlements
        powered_ports = []
        for k in range(len(sites) - 1, 0 - 1, -1):
            site = sites[k]
            i = site.region
            population, hunter, animal = self.settlement_residents(site)
            upkeep = hunter.upkeep if hunter is not None else animal.upkeep
            if not population.established[i] or site.species_id != (
                hunter.species_id if hunter is not None else animal.species_id
            ):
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
            if site.local_level >= 3:
                ration = site.stock * upkeep
                site.labor = min(1, site.paid_labor / ration)
                site.food_for_trade = min(1, site.paid_cargo / ration)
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
                    site.apprentices / site.stock,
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
                    == self.year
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
                self.work_local_minerals(site, atmospheric_oxidant)
                if site.industry.computer_operations > 0:
                    powered_ports.append(site)
            else:
                site.industry.idle()
            site.industry.open_district(
                site.stock,
                min(1, site.energy_access + site.industry.solar_input_gain),
                site.trained_helpers / site.stock,
                site.apprentices / site.stock,
                animal.learning if animal is not None else hunter.learning,
            )
        return powered_ports

    @staticmethod
    def renew_operating_routes(culture, standing_routes):
        if standing_routes is not None:
            for site, peer in standing_routes:
                # A settlement can have disappeared during this shift. Only
                # the surviving sites that prepaid their work may dispatch.
                if (
                    (site.local_level >= 3 and peer.local_level >= 3)
                    and culture.site_in_region(site, site.region) is site
                ) and culture.site_in_region(site, peer.region) is peer:
                    PlanetsIndustry.operate_district_link(site.industry, peer.industry)

    def trade_settlement_goods(self, culture, powered_ports):
        sites = culture.settlements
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

    def supply_and_operate_district_ports(self, culture):
        sites = culture.settlements
        # Established commerce brings a mill's finished instruments to other communities.
        # Finance both home and foreign terminals. Previously trained technicians can operate
        # them even while the supplying mill takes a different order or temporarily closes.
        for site in sites:
            hub = site.industry
            if (site.local_level < 3 or not hub.has_port_stock) or (
                hub.recorded_trades == 0 and hub.regional_port is None
            ):
                continue
            PlanetsIndustry.send_replacement_order(hub, hub)
            PlanetsIndustry.supply_district(hub, hub, site.apprentices / site.stock)
            for next in self.neighbors[site.region]:
                town = culture.site_in_region(site, next)
                if (
                    town is None
                    or town.industry.regional_port is None
                    or town.industry.regional_port.supplier != site.region
                    or (town.local_level < 3)
                ):
                    continue
                PlanetsIndustry.send_replacement_order(hub, town.industry)
            for receipt in hub.shipments():
                town = culture.site_in_region(site, receipt.peer)
                if (town is None or town.local_level < 3) or town.stock <= 0:
                    continue
                PlanetsIndustry.supply_district(hub, town.industry, town.apprentices / town.stock)
        for site in sites:
            if site.local_level < 3 or site.industry.regional_port is None:
                continue
            for next in self.neighbors[site.region]:
                if next <= site.region:
                    continue
                town = culture.site_in_region(site, next)
                if town is not None and town.local_level >= 3:
                    PlanetsIndustry.operate_district_link(site.industry, town.industry)

    def record_settlement_levels(self, culture):
        culture.current_level = 0
        for site in culture.settlements:
            if site.industry.machine_output > 0:
                if site.food_press is None:
                    site.food_press = PlanetsFoodPress()
                site.food_press.order(site, self.year, self.founder_stock)
            higher = 0 if site.local_level < 3 else site.industry.finish()
            level = max(site.local_level, higher)
            if level != site.current_level:
                culture.report(self.year, site, level, self.describe_change(site, level))
            culture.current_level = max(culture.current_level, level)
            if site.industry.records is not None:
                culture.observe_market(self.year, site)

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
                    else "No cargo crossed a working trade route this interval."
                )
            if level == 4:
                return "Trade continued, but the shared works fell below operating capacity."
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
            return "Trained trading partners recorded a new exchange. At least one had used an earlier supplier tally to fill a shortage."
        if level == 5:
            return "The settlement supplied and maintained shared public works."
        if level == 6:
            return "Local instruments and repeat measurements supported a tested prediction."
        if level == 7:
            return "A later crew reproduced the taught hoist design, fitted a mill coupling, and a powered mill processed ore."
        if level == 8:
            return "A successor learned the master gauge, fitted contacts to a different socket, and powered a working sensor."
        if level == 9:
            return "Two settlements delivered replacement contacts, powered both ends of their link, and exchanged computer messages."
        return "A working capability changed."
