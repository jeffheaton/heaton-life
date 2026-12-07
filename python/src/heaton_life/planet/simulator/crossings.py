"""Regional earthworks and observations of food-web dispersal through them."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from itertools import chain

import numpy as np

from .adjustments import InterventionUnavailable

CROSSING_KINDS = ("land_bridge", "sea_channel")


@dataclass(frozen=True)
class PlanetsCrossingPreview:
    kind: str
    region: int
    elevation_before_km: float
    elevation_after_km: float
    waterline_before_km: float
    waterline_after_km: float
    bank_a: int = -1
    bank_b: int = -1
    reason: str = ""

    @property
    def valid(self) -> bool:
        return not self.reason


@dataclass(frozen=True)
class PlanetsSpeciesCrossing:
    year: int
    from_region: int
    to_region: int
    species_id: int
    name: str
    group: str
    established_year: int = -1


@dataclass(frozen=True)
class PlanetsCrossingWatch:
    year: int
    kind: str
    region: int
    bank_a: int
    bank_b: int
    open: bool
    entries: tuple[PlanetsSpeciesCrossing, ...]


class _Watch:
    def __init__(self, preview, year):
        self.year = year
        self.kind = preview.kind
        self.region = preview.region
        self.a, self.b = preview.bank_a, preview.bank_b
        self.wet = preview.kind == "sea_channel"
        self.open = True
        self.entries = []

    def observe(self):
        entries = sorted(
            self.entries,
            key=lambda e: (e.year, e.from_region, e.to_region, e.species_id, e.name),
        )
        return PlanetsCrossingWatch(
            self.year, self.kind, self.region, self.a, self.b, self.open, tuple(entries)
        )


@dataclass
class _Witness:
    body: object
    birth: int
    source: int = -1
    incoming: int = -1
    leaving: int = -1
    can_found: bool = False
    arrivals: dict = field(default_factory=dict)
    pending: set = field(default_factory=set)

    def forget_transit(self):
        self.source = self.incoming = self.leaving = -1
        self.can_found = False


@dataclass
class _Earthwork:
    natural_height: float
    built_height: float
    watch: _Watch
    witnesses: dict = field(default_factory=dict)


class CrossingRules:
    def _crossing_kind(self, kind, region):
        if kind not in CROSSING_KINDS:
            raise ValueError("Unknown habitat crossing")
        if type(region) is not int or not 0 <= region < self.region_count:
            raise ValueError("Invalid crossing region")
        return kind == "sea_channel"

    def _banks(self, region, wet, sea):
        edges = self.neighbors[region]
        for j in range(0, len(edges) - 1, 2):
            a, b = edges[j : j + 2]
            if a != b and all(
                (self.elevation[i] < sea) == wet and (self.elevation[i] < self.waterline) == wet
                for i in (a, b)
            ):
                return int(a), int(b)
        return None

    def preview_crossing(self, kind, region, inventory):
        wet = self._crossing_kind(kind, region)
        sea = self.waterline
        level = sea + (-0.10 if wet else 0.10)
        result = PlanetsCrossingPreview(
            kind, region, float(self.elevation[region]), level, sea, sea
        )
        if (self.elevation[region] < sea) == wet:
            return replace(
                result,
                reason=(
                    "Choose a strip of land between two bodies of water."
                    if wet
                    else "Choose water between two stretches of land."
                ),
            )
        if self._banks(region, wet, sea) is None:
            return replace(
                result,
                reason=(
                    "The channel needs water on opposite sides."
                    if wet
                    else "The bridge needs land on opposite sides."
                ),
            )
        heights = self.elevation.copy()
        heights[region] = level
        next_sea = self.terrain.waterline_for_heights(sorted(heights.tolist()), inventory)
        result = replace(result, waterline_after_km=next_sea)
        banks = self._banks(region, wet, next_sea)
        if (level < next_sea) != wet or banks is None:
            return replace(
                result,
                reason="The new waterline would leave this crossing disconnected.",
            )
        return replace(result, bank_a=banks[0], bank_b=banks[1])

    def find_crossing(self, kind, near_region, inventory):
        wet = self._crossing_kind(kind, near_region)
        col = near_region % self.sectors

        def distance(i):
            apart = abs(col - i % self.sectors)
            return abs(i // self.sectors - near_region // self.sectors) + min(
                apart, self.sectors - apart
            )

        possible = (
            i
            for i in range(self.region_count)
            if (self.elevation[i] < self.waterline) != wet and self._banks(i, wet, self.waterline)
        )
        for region in sorted(possible, key=distance):
            if self.preview_crossing(kind, region, inventory).valid:
                return region
        return -1

    def build_crossing(self, preview, year):
        if not preview.valid:
            raise InterventionUnavailable(preview.reason)
        r = preview.region
        previous = self.earthworks.get(r)
        natural = float(self.elevation[r]) if previous is None else previous.natural_height
        if previous is not None:
            previous.watch.open = False
            for witness in previous.witnesses.values():
                witness.forget_transit()
            if any(witness.pending for witness in previous.witnesses.values()):
                self.retired_crossings.append(previous)
        watch = _Watch(preview, year)
        self.earthworks[r] = _Earthwork(natural, preview.elevation_after_km, watch)
        self.crossing_history.append(watch)
        self.crossing_banks.update((watch.a, watch.b))
        self.elevation[r] = preview.elevation_after_km
        self._sort_edited_heights()
        self.waterline = preview.waterline_after_km
        if self.stone_trial is not None:
            self.stone_trial.update_relief(self.elevation, self.neighbors)
        self.refresh_crossings()

    def _sort_edited_heights(self):
        self.terrain.heights = np.sort(self.elevation)
        self.terrain.ordered = self.terrain.heights.tolist()

    def restore_natural_heights(self):
        for region, work in self.earthworks.items():
            self.elevation[region] = work.natural_height

    def overlay_earthworks(self):
        for region, work in self.earthworks.items():
            work.natural_height = float(self.elevation[region])
            self.elevation[region] = work.built_height
        self._sort_edited_heights()

    def refresh_crossings(self, transported=None):
        for work in self.earthworks.values():
            w = work.watch
            cells = (w.region, w.a, w.b)
            w.open = all((self.depth_at(r) > 0) == w.wet for r in cells)
            moved = (
                transported is not None and not w.wet and any(transported[r] != r for r in cells)
            )
            if not w.open or moved:
                for witness in work.witnesses.values():
                    witness.forget_transit()

        if transported is not None:
            for work in chain(self.earthworks.values(), self.retired_crossings):
                if not work.watch.wet:
                    for witness in work.witnesses.values():
                        witness.pending.difference_update(
                            bank
                            for bank in (work.watch.a, work.watch.b)
                            if transported[bank] != bank
                        )

    def _witness(self, work, pop):
        if not work.watch.open:
            return None
        witness = work.witnesses.get(pop)
        if witness is None or witness.birth != pop.births:
            body = next((b for b in self.impact_populations() if b.population is pop), None)
            if body is None:
                return None
            witness = work.witnesses[pop] = _Witness(body, pop.births)
        return witness if witness.body.aquatic == work.watch.wet else None

    def _vacant_for_passage(self, pop, region):
        return not pop.present[region] and pop.stock[region] < self.viable_stock

    def observe_crossing_transfer(self, pop, source, target):
        work = self.earthworks.get(target)
        if work is not None and (visitor := self._witness(work, pop)) is not None:
            w = work.watch
            donor = source if source in (w.a, w.b) else -2
            if visitor.incoming == -1:
                visitor.incoming = donor
                visitor.can_found = (
                    donor >= 0
                    and self._vacant_for_passage(pop, target)
                    and self._vacant_for_passage(pop, w.b if donor == w.a else w.a)
                )
            elif visitor.incoming != donor:
                visitor.incoming = -2
        work = self.earthworks.get(source)
        sender = self._witness(work, pop) if work is not None else None
        if target in self.crossing_banks:
            # Include competing migrants even if their donor was outside every route.
            key = (pop, target)
            origin = (source, work.watch, sender.source) if sender else (source, None, -1)
            if self.crossing_donors.setdefault(key, origin) != origin:
                self.crossing_donors[key] = (-2, None, -1)
        if sender is not None:
            visitor = sender
            w = work.watch
            if (
                visitor.source >= 0
                and target == (w.b if visitor.source == w.a else w.a)
                and self._vacant_for_passage(pop, target)
            ):
                visitor.leaving = target

    def _crossing_identity(self, visitor, source, target):
        body = visitor.body
        rows = self.demography.cohorts.get(body.population)
        identity, group, name = 0, body.group, body.group
        if rows and rows[0].birth == visitor.birth:
            if len(rows) == 1:
                identity, group, name = rows[0].species_id, rows[0].group, rows[0].name
            else:
                group = " / ".join(dict.fromkeys(row.group for row in rows))
                name = group + " (shared population)"
        elif not body.producer:
            identity = self.demography.species_id(self, body)
            name = f"{body.group} #{identity}"
        return PlanetsSpeciesCrossing(self.year, source, target, identity, name, group)

    def finish_passages(self):
        for work in chain(self.earthworks.values(), self.retired_crossings):
            w = work.watch
            for visitor in work.witnesses.values():
                pop = visitor.body.population
                if visitor.birth != pop.births:
                    visitor.forget_transit()
                    visitor.pending.clear()
                    continue
                target = visitor.leaving
                if target >= 0:
                    if target not in visitor.arrivals:
                        visitor.arrivals[target] = len(w.entries)
                        w.entries.append(self._crossing_identity(visitor, visitor.source, target))
                    if w.entries[visitor.arrivals[target]].established_year < 0:
                        visitor.pending.add(target)
                for bank in tuple(visitor.pending):
                    donor = self.crossing_donors.get((pop, bank))
                    origin = w.b if bank == w.a else w.a
                    if not pop.present[bank] or (
                        donor is not None and donor != (w.region, w, origin)
                    ):
                        visitor.pending.remove(bank)
                    elif pop.established[bank]:
                        index = visitor.arrivals[bank]
                        w.entries[index] = replace(w.entries[index], established_year=self.year)
                        visitor.pending.remove(bank)
                if not pop.present[w.region]:
                    visitor.source = -1
                elif visitor.incoming != -1:
                    if visitor.can_found and visitor.incoming >= 0:
                        visitor.source = visitor.incoming
                    elif visitor.incoming != visitor.source:
                        visitor.source = -1
                visitor.leaving = visitor.incoming = -1
                visitor.can_found = False
        self.crossing_donors.clear()
        if self.retired_crossings:
            self.retired_crossings[:] = [
                work
                for work in self.retired_crossings
                if any(witness.pending for witness in work.witnesses.values())
            ]
