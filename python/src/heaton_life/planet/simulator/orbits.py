"""Bounded satellite fleets supported by the ordinary settlement clock."""

from __future__ import annotations

from bisect import insort_right
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .societies import PlanetsSettlement


@dataclass(frozen=True, slots=True)
class PlanetsSatellite:
    """One vehicle. A surveyed vehicle's launch year denotes the opening observation."""

    civilization_id: int
    slot: int
    region: int
    launch_year: int
    retirement_year: int
    active: bool
    commissioned: bool


@dataclass(frozen=True, slots=True)
class PlanetsSatelliteLink:
    """Current alternate channel carrying the two endpoints' inventory messages."""

    civilization_id: int
    from_region: int
    to_region: int
    sent: int
    received: int
    year: int


@dataclass(frozen=True, slots=True)
class PlanetsSatelliteEvent:
    """A dated change in coverage, including periods with hardware but no service."""

    year: int
    civilization_id: int
    civilization_name: str
    phase: str
    region: int
    count: int
    links: int


@dataclass(slots=True)
class _Craft:
    region: int
    launch: int
    commissioned: bool


@dataclass(slots=True)
class _Fleet:
    name: str
    slots: dict[int, _Craft] = field(default_factory=dict)
    sponsors: set[int] = field(default_factory=set)
    stations: int = 0
    beacon: bool = False
    last_launch: int = -1

    @property
    def links(self) -> int:
        return _capacity(len(self.slots), self.stations)


def _capacity(count: int, stations: int) -> int:
    return min(count // 2, max(0, stations - 1))


def _lifetime(slot: int) -> int:
    return 24 + 2 * slot


def _ground(site: PlanetsSettlement) -> bool:
    shop = site.industry
    return (
        site.stock > 0
        and shop.power_consumed > 0
        and shop.computer_operations > 0
        and shop.packets_received > 0
    )


def _can_replace(site: PlanetsSettlement) -> bool:
    port = site.industry.regional_port
    return (
        port is not None
        and port.generation >= 0.0004
        and port.technicians >= 0.002
        and site.industry._machine >= 0.001
        and site.mineral_access > 0
        and site.available_network_surplus >= 0.005
    )


@dataclass(frozen=True, slots=True)
class PlanetsSatelliteBenefit:
    """Cumulative work by service, with the first and most recent routes."""

    civilization_id: int
    kind: str
    count: int
    first_year: int
    first_from: int
    first_to: int
    year: int
    from_region: int
    to_region: int


class Spaceflight:
    """Only governments with hardware still in orbit need a service review."""

    def __init__(self) -> None:
        self._fleets: dict[int, _Fleet] = {}
        self._events: list[PlanetsSatelliteEvent] = []
        self._launched: set[int] = set()
        self._connected: set[int] = set()
        self._retired: set[int] = set()
        self._benefits: dict[tuple[int, str], PlanetsSatelliteBenefit] = {}

    def has_service(self, civilization_id: int) -> bool:
        """Only relays in service at the preceding review can take new orders."""
        fleet = self._fleets.get(civilization_id)
        return fleet is not None and fleet.links > 0

    def record_use(
        self, year: int, kind: str, sender: PlanetsSettlement, recipient: PlanetsSettlement
    ) -> None:
        key = (sender.civilization_id, kind)
        prior = self._benefits.get(key)
        self._benefits[key] = PlanetsSatelliteBenefit(
            sender.civilization_id,
            kind,
            prior.count + 1 if prior else 1,
            prior.first_year if prior else year,
            prior.first_from if prior else sender.region,
            prior.first_to if prior else recipient.region,
            year,
            sender.region,
            recipient.region,
        )

    @property
    def benefits(self) -> tuple[PlanetsSatelliteBenefit, ...]:
        return tuple(self._benefits[key] for key in sorted(self._benefits))

    @property
    def history(self) -> tuple[PlanetsSatelliteEvent, ...]:
        return tuple(self._events)

    def _record(self, year: int, civ: int, phase: str, region: int) -> None:
        fleet = self._fleets[civ]
        event = PlanetsSatelliteEvent(
            year, civ, fleet.name, phase, region, len(fleet.slots), fleet.links
        )
        # A long step can retire hardware in several governments on different dates.
        insort_right(self._events, event, key=lambda e: (e.year, e.civilization_id))
        if len(self._events) > 512:
            self._events.pop(256)

    @property
    def satellites(self) -> tuple[PlanetsSatellite, ...]:
        return tuple(
            PlanetsSatellite(
                civ,
                slot,
                craft.region,
                craft.launch,
                craft.launch + _lifetime(slot),
                fleet.beacon,
                craft.commissioned,
            )
            for civ, fleet in sorted(self._fleets.items())
            for slot, craft in sorted(fleet.slots.items())
        )

    def links(self, year: int, sites: list[PlanetsSettlement]) -> tuple[PlanetsSatelliteLink, ...]:
        # Read live payloads even when the terminal budget advanced in a single jump.
        endpoints: dict[int, dict[int, int]] = {
            civ: {} for civ, fleet in self._fleets.items() if len(fleet.slots) >= 2
        }
        if not endpoints:
            return ()
        for site in sites:
            if site.civilization_id in endpoints and _ground(site):
                endpoints[site.civilization_id].setdefault(
                    site.region, site.industry.sent_packet_value
                )
        result = []
        for civ, messages in sorted(endpoints.items()):
            count = _capacity(len(self._fleets[civ].slots), len(messages))
            if count:
                hub = next(iter(messages))
                for peer in list(reversed(messages))[:count]:
                    result.append(
                        PlanetsSatelliteLink(civ, hub, peer, messages[hub], messages[peer], year)
                    )
        return tuple(result)

    def age(self, year: int) -> None:
        """Apply the previous service contract up through this date in one pass."""
        if not self._fleets:
            return
        for civ, fleet in tuple(self._fleets.items()):
            expired = []
            for slot, craft in fleet.slots.items():
                period = _lifetime(slot)
                if craft.launch + period > year:
                    continue
                if craft.region in fleet.sponsors:
                    craft.launch += ((year - craft.launch) // period) * period
                    craft.commissioned = False
                else:
                    expired.append((craft.launch + period, slot))
            for when, slot in sorted(expired):
                previous = fleet.links
                craft = fleet.slots.pop(slot)
                if previous and not fleet.links:
                    self._record(when, civ, "offline", craft.region)
                if not fleet.slots:
                    if civ not in self._retired:
                        self._record(when, civ, "last_retired", craft.region)
                        self._retired.add(civ)
                    del self._fleets[civ]

    def _launch(self, year: int, site: PlanetsSettlement, survey: bool) -> None:
        if site.current_level < 8 or site.stock <= 0 or site.trained_helpers <= 0:
            return
        civ = site.civilization_id
        fleet = self._fleets.get(civ)
        limit = 8 if site.current_level >= 9 else 1
        slot = 0
        if fleet is not None:
            if not survey and fleet.last_launch == year:
                return
            while slot in fleet.slots:
                slot += 1
            if slot >= limit:
                return
        if survey:
            port = site.industry.regional_port
            if limit == 1 or not port or not port.installed or not port.operating:
                return
        elif not site.industry.launch_satellite(year):
            return
        if fleet is None:
            self._fleets[civ] = fleet = _Fleet(site.civilization_name)
        fleet.slots[slot] = _Craft(site.region, year, survey)
        fleet.last_launch = year
        if not survey and civ not in self._launched:
            self._record(year, civ, "first_launch", site.region)
        self._launched.add(civ)

    def refresh(
        self,
        year: int,
        sites: list[PlanetsSettlement],
        working: list[PlanetsSettlement] | None = None,
        *,
        survey: bool = False,
    ) -> None:
        """Settle expirations before launches and assess the completed shift together."""
        self.age(year)
        if not self._fleets and working is None:
            return
        before = {civ: fleet.links for civ, fleet in self._fleets.items()}
        if working is not None:
            for site in working:
                self._launch(year, site, survey)
        if not self._fleets:
            return
        grounds: dict[int, dict[int, PlanetsSettlement]] = {}
        for civ, fleet in self._fleets.items():
            grounds[civ] = {}
            fleet.beacon = False
        for site in sites:
            civ = site.civilization_id
            if civ not in grounds or site.stock <= 0 or site.industry.power_consumed <= 0:
                continue
            if site.industry.electronic_readings > 0:
                self._fleets[civ].beacon = True
            if _ground(site):
                grounds[civ].setdefault(site.region, site)
        for civ, stations in grounds.items():
            fleet = self._fleets[civ]
            previous = before.get(civ, 0)
            fleet.stations = len(stations)
            fleet.sponsors.clear()
            if fleet.stations >= 2:
                fleet.sponsors.update(
                    region for region, site in stations.items() if _can_replace(site)
                )
            home = fleet.slots[min(fleet.slots)].region
            if survey:
                self._record(year, civ, "survey", home)
            elif not previous and fleet.links:
                phase = "restored" if civ in self._connected else "online"
                self._record(year, civ, phase, next(iter(stations)))
            elif previous and not fleet.links:
                self._record(year, civ, "offline", home)
            if fleet.links:
                self._connected.add(civ)
                self._retired.discard(civ)
