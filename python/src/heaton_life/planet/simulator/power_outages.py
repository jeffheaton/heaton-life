"""Direct observations of settlement electricity during disaster recovery."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..summation import ordered_sum

if TYPE_CHECKING:
    from .societies import PlanetsSettlement


@dataclass(slots=True)
class PlanetsPowerOutage:
    """Electric service history for one previously powered settlement."""

    region: int
    species_id: int
    civilization_id: int
    power_before: float
    restored_year: int | None = None
    _outage_year: int = field(default=0, repr=False)
    _changes: list[int] = field(default_factory=list, repr=False)

    _original_site: PlanetsSettlement | None = field(default=None, repr=False, compare=False)

    def is_powered_at(self, year: int) -> bool:
        """Was electricity observed on by this year in the recorded aftermath?"""
        return (
            year < self._outage_year
            or ordered_sum(change <= year for change in self._changes) % 2 == 1
        )

    def _observe(self, year: int, powered: bool) -> None:
        if powered == (len(self._changes) % 2 == 1):
            return
        self._changes.append(year)
        if powered and self.restored_year is None:
            self.restored_year = year


@dataclass(frozen=True, slots=True)
class PlanetsContactDelivery:
    """Share of one terminal repair delivered by a specific regional workshop."""

    sender_region: int
    repair_share: float


@dataclass(frozen=True, slots=True)
class PlanetsRecoveryTerminal:
    """Power and contact stock for one endpoint of a recovering digital link."""

    region: int
    inhabited: bool
    powered: bool
    repair_coverage: float | None
    deliveries: tuple[PlanetsContactDelivery, ...] = ()


@dataclass(frozen=True, slots=True)
class PlanetsRecoveryLink:
    """Measured recovery of an original pair of reciprocal digital terminals."""

    species_id: int
    first: PlanetsRecoveryTerminal
    second: PlanetsRecoveryTerminal
    online: bool
    observed_year: int
    last_exchange_year: int | None


class _RecoveryLinks:
    """Only the latest shift and the last successful year need to survive a clock advance."""

    def __init__(self, culture, year):
        self.year = year
        self.latest = ()
        self.pairs = []
        self.last_exchanges = {}
        self.coverage = {}
        self.deliveries = {}
        for site in culture.settlements:
            peer_region = site.industry.last_packet_peer
            if peer_region <= site.region:
                continue
            peer = culture.site_in_region(site, peer_region)
            if peer is not None and self._exchanged(site, peer):
                self.pairs.append((site.region, peer.region, site, peer))
                last = site.industry._last_exchange_year
                self.last_exchanges[site] = (
                    last if last == peer.industry._last_exchange_year else None
                )
        self.pairs.sort(key=lambda pair: (pair[2].species_id, pair[0], pair[1]))

    @staticmethod
    def _exchanged(a, b):
        x, y = a.industry, b.industry
        return bool(
            min(x.power_consumed, y.power_consumed, x.computer_operations, y.computer_operations)
            > 0
            and min(x.packets_sent, y.packets_sent, x.packets_received, y.packets_received) > 0
            and x.last_packet_peer == b.region
            and y.last_packet_peer == a.region
            and 0 < x.last_packet_value == y.sent_packet_value
            and 0 < y.last_packet_value == x.sent_packet_value
        )

    def reset_shift(self, year):
        self.year = year
        self.coverage.clear()
        self.deliveries.clear()

    def delivery(
        self, buyer: PlanetsSettlement, seller_region: int, received: float, required: float
    ) -> None:
        sources = self.deliveries.setdefault(buyer, {})
        sources[seller_region] = sources.get(seller_region, 0.0) + received / required

    def terminal(self, web, site, region):
        present = (
            web.societies.at(site.slot) is site
            and site.region == region
            and web.demography.inhabitants(web, site) > 0
        )
        return PlanetsRecoveryTerminal(
            region,
            present,
            present and bool(site.industry.power_consumed > 0),
            self.coverage.get(site) if present else None,
            tuple(
                PlanetsContactDelivery(sender, float(share))
                for sender, share in sorted(self.deliveries.get(site, {}).items())
            )
            if present
            else (),
        )

    def observe(self, web):
        records = []
        for ar, br, a, b in self.pairs:
            first = self.terminal(web, a, ar)
            second = self.terminal(web, b, br)
            online = first.powered and second.powered and self._exchanged(a, b)
            last = a.industry._last_exchange_year
            if online and last is not None and last == b.industry._last_exchange_year:
                self.last_exchanges[a] = last
            records.append(
                PlanetsRecoveryLink(
                    a.species_id, first, second, online, self.year, self.last_exchanges[a]
                )
            )
        self.latest = tuple(records)
