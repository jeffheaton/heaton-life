"""Player changes to a planet or to the goods held by one inhabited settlement."""

from typing import NamedTuple


class InterventionUnavailable(ValueError):
    """A well-formed action that the present world cannot accept."""


class PlanetsIntervention(NamedTuple):
    """The requested change and measured stocks at delivery.

    Sunlight is relative to unmodified stellar output. Water is the mean surface
    inventory in kilometers. Settlement inventories are fractions of capacity.
    The two readings are measured again when a saved command is replayed.
    """

    year: int
    kind: str
    region: int
    percent: int
    species_id: int | None
    before: float | None = None
    after: float | None = None
    duration_years: int = 0
    recipient_name: str | None = None
    target_region: int | None = None
    target_species_id: int | None = None
    option: str = ""


class PlanetsGiftFollowUp(NamedTuple):
    """Observed stores at the first ecological update after this delivery."""

    gift: PlanetsIntervention
    year: int
    inhabited: bool
    remaining: float
    region: int
    power_consumed: float


class PlanetsWaterPreview(NamedTuple):
    inventory_before: float
    inventory_after: float
    waterline_before: float
    waterline_after: float
    flooded_regions: int
    exposed_regions: int


CLIMATE_CHANGES = ("adjust_sunlight", "adjust_water")
GIFT_KINDS = ("gift_food", "gift_ore", "gift_spare_parts")


def validate_percent(kind: str, percent: int) -> None:
    lower = -90 if kind == "adjust_sunlight" else -100 if kind == "adjust_water" else 1
    if type(percent) is not int or percent == 0 or not lower <= percent <= 100:
        raise ValueError("Invalid intervention percentage")


def valid_recipient(name: object) -> bool:
    # The portable label limit uses UTF-16 code units, as in the desktop player.
    return isinstance(name, str) and bool(name.strip()) and len(name.encode("utf-16-le")) <= 512


def give_supplies(
    world, species_id: int, region: int, kind: str, percent: int, recipient_name: str | None
) -> PlanetsIntervention:
    if kind not in GIFT_KINDS:
        raise ValueError("Unknown settlement gift")
    validate_percent(kind, percent)
    if type(region) is not int or type(species_id) is not int or species_id <= 0:
        raise ValueError("A gift requires an inhabited settlement and its species")
    if recipient_name is not None and not valid_recipient(recipient_name):
        raise ValueError("Invalid gift recipient name")
    web = world.food_web
    site = (
        next(
            (
                s
                for s in web.societies.settlements
                if s.region == region and s.species_id == species_id
            ),
            None,
        )
        if web is not None
        else None
    )
    if site is None or web.demography.inhabitants(web, site) <= 0:
        raise InterventionUnavailable("The selected settlement is no longer inhabited")
    before, after = site.accept_gift(kind, percent / 100)
    if kind == "gift_food":
        world.livelihood.reset(world.age_years)
    receipt = PlanetsIntervention(
        world.age_years,
        kind,
        region,
        percent,
        species_id,
        before,
        after,
        recipient_name=recipient_name,
    )
    world._pending_gifts.append((site, receipt))
    return receipt


def observe_gifts(world, year: int) -> None:
    web = world.food_web
    for site, gift in world._pending_gifts:
        if year <= gift.year:
            continue
        present = site in web.societies.settlements
        inhabited = present and web.demography.inhabitants(web, site) > 0
        world.gift_follow_ups.append(
            PlanetsGiftFollowUp(
                gift,
                year,
                inhabited,
                site.gift_inventory(gift.kind) if inhabited else 0.0,
                site.region if inhabited else gift.region,
                site.industry.power_consumed if inhabited else 0.0,
            )
        )
    world._pending_gifts[:] = [(s, g) for s, g in world._pending_gifts if g.year >= year]
