"""Two-ended player interventions in the native Planets ecology."""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import partial
from typing import TYPE_CHECKING, Any

from ..physics import MAX_AGE
from .adjustments import InterventionUnavailable, PlanetsIntervention
from .civil_water import DRINKING_WATER_TARGET, CivilWater
from .habitat import clamp

if TYPE_CHECKING:
    from .societies import PlanetsSettlement

EXCHANGE_KINDS = (
    "send_teachers",
    "open_trade_route",
    "close_trade_route",
    "divert_freshwater",
)
GOODS = ("food", "ore", "spare_parts")
SKILLS = ("toolmaking", "farming")
NEVER = MAX_AGE + 1


@dataclass(frozen=True, slots=True)
class PlanetsExchangePreview:
    valid: bool
    reason: str
    amount: float = 0.0


@dataclass(frozen=True, slots=True)
class PlanetsExchangeWatch:
    """Dated evidence for one player intervention.

    For trade, amount and received sum delivered fractions of the sending
    and receiving stores, respectively. For a diversion, amount is the
    current fraction of one region’s water access transferred.
    """

    action: PlanetsIntervention
    status: str
    active: bool = True
    recipient_could_teach_before: bool = False
    deliveries: int = 0
    amount: float = 0.0
    received: float = 0.0
    last_year: int = -1
    practiced_year: int = -1
    retaught_year: int = -1
    source_water_before: float = 0.0
    target_water_before: float = 0.0
    source_water: float = 0.0
    target_water: float = 0.0
    source_stock_before: float = 0.0
    target_stock_before: float = 0.0
    source_grazers_before: float = 0.0
    target_grazers_before: float = 0.0
    source_stock: float = 0.0
    target_stock: float = 0.0
    source_grazers: float = 0.0
    target_grazers: float = 0.0


@dataclass(slots=True)
class _Project:
    watch: PlanetsExchangeWatch
    source: PlanetsSettlement | None = None
    target: PlanetsSettlement | None = None
    due: int = NEVER
    class_size: float = 0.0
    crop: bool = False
    water_control: str = "existing_diversion"
    last_delivery_year: int = -1


def validate_exchange(kind, source, target, source_species, target_species, option, percent, n):
    if kind not in EXCHANGE_KINDS:
        raise ValueError("Unknown regional intervention")
    if any(type(i) is not int or not 0 <= i < n for i in (source, target)):
        raise ValueError("Choose two regions on the planet")
    if source == target:
        raise ValueError("Choose two different regions")
    if any(type(i) is not int or not 0 <= i <= 2**31 - 1 for i in (source_species, target_species)):
        raise ValueError("Invalid settlement species")
    if type(percent) is not int or type(option) is not str:
        raise ValueError("Invalid exchange setting")
    if kind == "divert_freshwater":
        if not 1 <= percent <= 100 or source_species or target_species or option:
            raise ValueError("A diversion requires two regions and a percentage from 1 to 100")
    elif (
        not source_species
        or not target_species
        or percent
        or option not in (SKILLS if kind == "send_teachers" else GOODS)
    ):
        raise ValueError("Select two settlements and a skill or cargo")


def _site(web, species_id, region):
    if web.societies is not None:
        for site in web.societies.settlements:
            if site.region == region and site.species_id == species_id:
                return site
    return None


def _inhabited(web, site, region):
    return (
        site is not None
        and site.region == region
        and web.societies.at(site.slot) is site
        and site.stock > 0
        and web.demography.inhabitants(web, site) > 0
    )


def _knows(site: PlanetsSettlement, skill: str) -> bool:
    if site.trained_helpers <= 0 or site.stock <= 0:
        return False
    return (
        site.working_tool_uses >= 2
        if skill == "toolmaking"
        else site.productive_harvests >= 2 and site.managed_harvest > 0
    )


def _can_practice(web, site, skill, crop):
    if skill == "toolmaking":
        elevations = [web.elevation[i] for i in (site.region, *web.neighbors[site.region])]
        return site.industry.ore_inventory > 0 or max(elevations) - min(elevations) > 0.025
    aquatic = web.depth_at(site.region) > 0
    plant = web.algae if aquatic else web.shore.plants.population if web.shore else None
    return crop != aquatic and plant is not None and plant.stock[site.region] > web.viable_stock


def local_freshwater(world: Any, region: int, year: int) -> float:
    band = world.food_web.region_band[region]
    return clamp(
        world.habitat.band_habitat[band]
        * world.habitat.band_surface_share[band]
        * world.disasters.wetness(region, year)
    )


def _water_flow(web, source, target, percent, source_water, target_water):
    if web.depth_at(source) > 0 or web.depth_at(target) > 0:
        return 0.0
    return min(max(0.0, source_water) * percent / 100, max(0.0, 1 - target_water))


class PlanetsExchanges:
    def __init__(self):
        self.civil_water = CivilWater()
        self.history: list[_Project] = []
        self.diversions: list[_Project] = []
        self.next_year = NEVER
        self.water_year = 0

    def teaching_skills(self, world, species, region):
        site = _site(world.food_web, species, region)
        if not _inhabited(world.food_web, site, region):
            return ()
        return tuple(skill for skill in SKILLS if _knows(site, skill))

    def _next(self):
        self.next_year = min((p.due for p in self.history), default=NEVER)

    def _route(self, source, target, species, peer, cargo):
        for p in self.history:
            a = p.watch.action
            if (
                a.kind == "open_trade_route"
                and p.watch.active
                and a.region == source
                and a.target_region == target
                and a.species_id == species
                and a.target_species_id == peer
                and a.option == cargo
            ):
                return p
        return None

    def _water_parts(self, world, year):
        manual, _ = self._flows(world, year)
        civil = self.civil_water
        if not civil.links and not (year == civil.foreign_year and civil.foreign_links):
            civil.domestic_deliveries.clear()
            civil.foreign_deliveries.clear()
            civil.foreign_readings.clear()
            return manual, {}

        def supply(region):
            raw = clamp(local_freshwater(world, region, year) + manual.get(region, 0.0))
            return raw + world._reserves.draw(region, year, raw)

        return manual, self.civil_water.reflow(world.food_web, year, supply)

    def water_deltas(self, world, year):
        """Total local access, including the flows reserved for household drinking water."""
        manual, civil = self._water_parts(world, year)
        for region, moved in civil.items():
            manual[region] = manual.get(region, 0.0) + moved
        return manual

    def _connect_diversions(self, world):
        refresh = partial(self.refresh_water, world)
        world.food_web.refresh_diversions = refresh
        world.livelihood.refresh_diversions = refresh

    def plan_civil_water(self, world, year):
        web = world.food_web
        if web is None or web.societies is None:
            return False
        delta, _ = self._flows(world, year)

        def supply(region):
            raw = clamp(local_freshwater(world, region, year) + delta.get(region, 0.0))
            return raw + world._reserves.draw(region, year, raw)

        changed = self.civil_water.plan(web, year, supply)
        if changed:
            self.refresh_water(world, year)
            if self.civil_water.links or self.diversions:
                self._connect_diversions(world)
            else:
                web.refresh_diversions = None
                world.livelihood.refresh_diversions = None
        return changed

    def refresh_water(self, world, year):
        self.water_year = year
        web = world.food_web
        web.diverted_water, web.civil_drinking_water = self._water_parts(world, year)

    def _flows(self, world, year):
        delta, amounts = {}, []
        for p in self.diversions:
            a = p.watch.action
            i, j = a.region, a.target_region
            source = local_freshwater(world, i, year) + delta.get(i, 0.0)
            q = _water_flow(
                world.food_web, i, j, a.percent, source,
                local_freshwater(world, j, year) + delta.get(j, 0.0),
            )
            if p.water_control == "shared":
                q = min(q, max(0.0, source - DRINKING_WATER_TARGET))
            elif p.water_control == "contested":
                q *= 0.5
            if q <= 1e-12:
                q = 0.0
            delta[i] = delta.get(i, 0.0) - q
            delta[j] = delta.get(j, 0.0) + q
            amounts.append(q)
        return delta, amounts

    def preview(self, world, kind, source, target, species, peer, option, percent):
        web = world.food_web
        try:
            validate_exchange(
                kind, source, target, species, peer, option, percent, web.region_count
            )
        except ValueError as exc:
            return PlanetsExchangePreview(False, str(exc))
        if kind == "divert_freshwater":
            if web.depth_at(source) > 0 or web.depth_at(target) > 0:
                return PlanetsExchangePreview(False, "Both regions must be on land.")
            if target not in web.neighbors[source]:
                return PlanetsExchangePreview(False, "Choose land regions that share an edge.")
            if any(
                p.watch.action.region == source and p.watch.action.target_region == target
                for p in self.diversions
            ):
                return PlanetsExchangePreview(
                    False, "These regions already have a diversion in that direction."
                )
            delta, _ = self._flows(world, world.age_years)
            q = _water_flow(
                web,
                source,
                target,
                percent,
                local_freshwater(world, source, world.age_years) + delta.get(source, 0.0),
                local_freshwater(world, target, world.age_years) + delta.get(target, 0.0),
            )
            if q <= 1e-12:
                return PlanetsExchangePreview(
                    False,
                    "The source has no transferable freshwater or the destination is already saturated.",
                )
            return PlanetsExchangePreview(True, "", q)
        route = self._route(source, target, species, peer, option)
        if kind == "close_trade_route":
            return PlanetsExchangePreview(
                route is not None,
                "" if route else "Choose an open route carrying that supply in that direction.",
            )
        first, second = _site(web, species, source), _site(web, peer, target)
        if not _inhabited(web, first, source) or not _inhabited(web, second, target):
            return PlanetsExchangePreview(False, "Choose two inhabited settlements.")
        if kind == "open_trade_route":
            return PlanetsExchangePreview(
                route is None,
                "" if route is None else "That trade route is already open.",
            )
        if not _knows(first, option):
            return PlanetsExchangePreview(
                False,
                "The sending settlement needs experienced teachers who use this skill.",
            )
        if first.household_food < 0.02:
            return PlanetsExchangePreview(
                False, "The sending settlement needs food for the journey."
            )
        if any(
            p.watch.action.kind == kind
            and p.watch.active
            and p.target is second
            and p.watch.action.option == option
            for p in self.history
        ):
            return PlanetsExchangePreview(
                False, "This settlement already has a class studying that skill."
            )
        return PlanetsExchangePreview(True, "")

    def apply(self, world, kind, source, target, species, peer, option, percent):
        web, year = world.food_web, world.age_years
        validate_exchange(kind, source, target, species, peer, option, percent, web.region_count)
        preview = self.preview(world, kind, source, target, species, peer, option, percent)
        if not preview.valid:
            raise InterventionUnavailable(preview.reason)
        a = PlanetsIntervention(
            year,
            kind,
            source,
            percent,
            species or None,
            target_region=target,
            target_species_id=peer or None,
            option=option,
        )
        w = PlanetsExchangeWatch(a, "", last_year=year)
        project = _Project(w)
        if kind == "divert_freshwater":
            delta = self.water_deltas(world, year)
            project.watch = replace(
                w,
                status="Freshwater is flowing from the source to the receiving land.",
                amount=preview.amount,
                source_water_before=local_freshwater(world, source, year) + delta.get(source, 0),
                target_water_before=local_freshwater(world, target, year) + delta.get(target, 0),
            )
            if web.shore:
                plants, grazers = (
                    web.shore.plants.population.stock,
                    web.shore.grazers.population.stock,
                )
                project.watch = replace(
                    project.watch,
                    source_stock_before=float(plants[source]),
                    target_stock_before=float(plants[target]),
                    source_grazers_before=float(grazers[source]),
                    target_grazers_before=float(grazers[target]),
                )
            self.diversions.append(project)
            self._connect_diversions(world)
        elif kind == "close_trade_route":
            route = self._route(source, target, species, peer, option)
            route.due = NEVER
            route.watch = replace(
                route.watch,
                active=False,
                status="Route closed. Shipments have stopped.",
                last_year=year,
            )
            project.watch = replace(route.watch, action=a)
        else:
            project.source, project.target = (
                _site(web, species, source),
                _site(web, peer, target),
            )
            project.due = year + 1
            if kind == "send_teachers":
                school = project.source
                school.household_food -= 0.02
                project.class_size = 0.10 * school.trained_helpers
                project.crop = school.managed_crop
                project.watch = replace(
                    w,
                    status="Teachers are traveling to the receiving settlement.",
                    recipient_could_teach_before=_knows(project.target, option),
                )
            else:
                project.watch = replace(w, status="Route open. First shipment check in one year.")
        self.history.append(project)
        self._next()
        if kind in ("send_teachers", "divert_freshwater"):
            world.livelihood.reset(year)
        world.action_history.append(a)
        world._schedule_census()
        return a

    def observe(self, world):
        web = world.food_web
        _, flows = self._flows(world, world.age_years)
        delta = self.water_deltas(world, world.age_years)
        flows = iter(flows)
        rows = []
        for p in self.history:
            w = p.watch
            if w.action.kind == "divert_freshwater":
                i, j = w.action.region, w.action.target_region
                q = next(flows)
                if p.water_control == "shared":
                    status = (
                        "The agreement reserves upstream drinking water and sends the available surplus downstream."
                        if q > 1e-12 else "The agreement reserves the available upstream water for drinking."
                    )
                elif p.water_control == "contested" and q > 1e-12:
                    status = "The freshwater dispute has cut the diversion's normal flow in half."
                else:
                    status = (
                        "Freshwater is flowing from the source to the receiving land."
                        if q > 1e-12 else "Flow is paused because the source, destination, or coastline changed."
                    )
                w = replace(
                    w,
                    active=q > 1e-12,
                    last_year=self.water_year,
                    amount=q,
                    status=status,
                    source_water=local_freshwater(world, i, world.age_years) + delta.get(i, 0.0),
                    target_water=local_freshwater(world, j, world.age_years) + delta.get(j, 0.0),
                    source_stock=float(web.shore.plants.population.stock[i]) if web.shore else 0.0,
                    target_stock=float(web.shore.plants.population.stock[j]) if web.shore else 0.0,
                    source_grazers=float(web.shore.grazers.population.stock[i])
                    if web.shore
                    else 0.0,
                    target_grazers=float(web.shore.grazers.population.stock[j])
                    if web.shore
                    else 0.0,
                )
            rows.append(w)
        return tuple(rows)

    def after_ecology(self, world, year):
        for p in self.history:
            if (
                p.watch.active
                and p.watch.action.kind == "open_trade_route"
                and year > p.watch.action.year + 1000
                and (p.watch.action.option != "food" or p.watch.last_year != year)
            ):
                self._ship(world, year, p)

    def deliver_ordered_food(self, world, year, production_tick):
        # Other cargo and teaching retain their usual place after the annual census.
        changed = False
        for project in self.history:
            action = project.watch.action
            if (
                project.watch.active
                and action.kind == "open_trade_route"
                and action.option == "food"
                and project.watch.last_year != year
                and (project.due == year or (production_tick and year > action.year + 1000))
            ):
                changed |= self._ship(world, year, project)
        return changed

    def advance(self, world, year):
        changed = False
        for p in self.history:
            if p.due != year:
                continue
            if p.watch.action.kind == "send_teachers":
                changed |= self._teach(world, year, p)
            else:
                if p.watch.action.option != "food" or p.watch.last_year != year:
                    changed |= self._ship(world, year, p)
                p.due = year + 1 if year < p.watch.action.year + 1000 else NEVER
        self._next()
        if changed:
            world.livelihood.reset(year)

    def _teach(self, world, year, p):
        w, web, site = p.watch, world.food_web, p.target
        a = w.action
        first = w.practiced_year < 0
        p.due = NEVER
        if not _inhabited(web, site, a.target_region):
            reason = "The receiving community no longer lives here."
        elif site.household_food < 0.02:
            reason = "The receiving community lacked food for the lesson."
        elif not _can_practice(web, site, a.option, p.crop):
            reason = (
                "The pupils could not find workable material."
                if a.option == "toolmaking"
                else "The pupils could not find a suitable local crop."
            )
        elif not first and site.apprentices <= 0:
            reason = "No trained pupils remained to teach."
        else:
            pupils = min(p.class_size, 0.02 * site.stock if first else site.apprentices)
            if a.option == "farming":
                crop = web.shore.plants.population if p.crop else web.algae
                sample = min(
                    0.01 * site.stock,
                    0.10 * max(0.0, crop.stock[site.region] - web.viable_stock),
                )
                if sample < 0.10 * pupils:
                    p.watch = replace(
                        w,
                        active=False,
                        last_year=year,
                        status="The local crop could not supply a practice harvest.",
                    )
                    return False
                crop.stock[site.region] -= sample
                seed = min(0.50 * sample, max(0.0, 0.40 * site.stock - site.nursery))
                site.nursery += seed
                site.reserve += 0.40 * (sample - seed)
                site.managed_harvest = max(site.managed_harvest, sample - seed)
                site.productive_harvests = min(2, site.productive_harvests + 1)
                site.managed_crop = p.crop
            site.household_food -= 0.02
            if first:
                p.class_size = pupils
                site.apprentices += pupils
            else:
                site.trained_helpers += pupils
            if a.option == "toolmaking":
                site.working_tool_uses = (
                    max(1, site.working_tool_uses) if first else max(2, site.working_tool_uses)
                )
            reason = (
                "Local pupils practiced the skill. The visiting teachers have left."
                if first
                else "Local pupils taught a second generation after the visitors left."
            )
            p.watch = replace(
                w,
                status=reason,
                active=first,
                practiced_year=year if first else w.practiced_year,
                retaught_year=-1 if first else year,
                last_year=year,
            )
            p.due = a.year + 25 if first else NEVER
            return True
        p.watch = replace(w, active=False, status=reason, last_year=year)
        return False

    def _ship(self, world, year, p):
        w, web = p.watch, world.food_web
        a, first, second = w.action, p.source, p.target
        if not _inhabited(web, first, a.region) or not _inhabited(web, second, a.target_region):
            reason = "Shipments stopped because an endpoint lost its settlement."
        else:
            kind = "gift_" + a.option
            supply, fill = first.gift_inventory(kind), second.gift_inventory(kind)
            floor = 0.25 if a.option == "food" else 0.0
            q = min(
                0.10 * first.stock,
                max(0.0, supply - floor) * first.stock,
                max(0.0, 1 - fill) * second.stock,
            )
            sent, received = q / first.stock, q / second.stock
            if min(sent, received) > 1e-12:
                if a.option == "food":
                    first.household_food = supply - sent
                elif a.option == "ore":
                    first.industry._ore = supply - sent
                else:
                    first.industry.maintenance.spare_parts = supply - sent
                second.accept_gift(kind, received)
                p.last_delivery_year = year
                p.watch = replace(
                    w,
                    amount=w.amount + sent,
                    received=w.received + received,
                    deliveries=w.deliveries + 1,
                    last_year=year,
                    status="Cargo delivered from the sending store to the receiving store.",
                )
                return a.option == "food"
            reason = (
                "No shipment: the sender has no exportable surplus."
                if supply <= floor + 1e-12
                else "No shipment: the receiving store is full."
            )
        p.watch = replace(w, status=reason, last_year=year)
        return False
