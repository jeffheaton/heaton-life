"""Slow, terrain-seeded plate motion on a fixed equal-area grid."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..random import Pcg32
from .seaway import transport_communities


@dataclass(frozen=True)
class PlateIsolation:
    year: int
    species_id: int
    group: str
    first_region: int
    second_region: int
    first_crust: int
    second_crust: int
    bridge_region: int


class PlateDrift:
    """Kinematic flanks extend into adjacent basins, driven by geological activity."""

    def __init__(self, config, opening, waterline):
        self.opening = np.array(opening, copy=True)
        self.sectors = sectors = config.sectors
        bands = config.bands
        self.activity_units = math.floor(config.geological_activity * 1024 + 0.5)
        self.plate_count = count = min(4, max(2, sectors // 6))
        rng = Pcg32(config.terrain_seed, 781)
        offset = int(rng.uniform() * sectors)
        global_bend = int(rng.uniform() * bands)
        self.directions = []
        self.speed_units = []
        bend_phase = []
        for _ in range(count):
            self.directions.append(-1 if rng.uniform() < 0.5 else 1)
            self.speed_units.append(12 + int(21 * rng.uniform()))
            bend_phase.append(int(rng.uniform() * bands))

        cells, starts, locals_, lengths, plates, limits = [], [], [], [], [], []
        for row in range(bands):
            boundaries = []
            for p in range(count):
                turn = (row + bend_phase[p] + global_bend) % bands
                bend = ((sectors // count) // 4) * (bands - abs(2 * turn - bands)) // bands
                boundaries.append(offset + (p * sectors) // count + bend)
            boundaries.append(boundaries[0] + sectors)
            for p in range(count):
                strip = [
                    row * sectors + col % sectors for col in range(boundaries[p], boundaries[p + 1])
                ]
                if self.directions[p] < 0:
                    strip.reverse()
                start = max(2, len(strip) // 2)
                if start >= len(strip):
                    continue
                k = min(range(start, len(strip)), key=lambda j: opening[strip[j]])
                limit = 0
                while (
                    limit < min(max(1, sectors // 8), k - 1)
                    and opening[strip[k - limit]] < waterline - 0.2
                ):
                    limit += 1
                if not limit:
                    continue
                size = k + 1
                starts.extend([len(cells)] * size)
                cells.extend(strip[:size])
                locals_.extend(range(size))
                lengths.extend([size] * size)
                plates.extend([p] * size)
                limits.extend([limit] * size)
        self.cells = np.asarray(cells, dtype=np.intp)
        self.starts = np.asarray(starts, dtype=np.intp)
        self.offsets = np.asarray(locals_, dtype=np.intp)
        self.lengths = np.asarray(lengths, dtype=np.intp)
        self.plates = np.asarray(plates, dtype=np.intp)
        self.limits = np.asarray(limits, dtype=np.intp)
        self.identity = np.arange(len(opening))
        self.current_sources = self.identity.copy()

    def geometry(self, age_myr):
        """Current heights and original crust IDs sampled at fixed grid centers."""
        travel = np.asarray(
            [
                age_myr * self.activity_units * speed * self.sectors / (1024 * 48000)
                for speed in self.speed_units
            ]
        )
        excursion = travel[self.plates] % (2 * self.limits)
        shift = np.minimum(excursion, 2 * self.limits - excursion)
        lower = shift.astype(np.intp)
        fraction = shift - lower

        def origin_at(integer):
            return self.cells[self.starts + (self.offsets - integer) % self.lengths]

        start = self.opening[origin_at(lower)]
        end = self.opening[origin_at(lower + 1)]
        heights = self.opening.copy()
        heights[self.cells] = start + fraction * (end - start)
        sources = self.identity.copy()
        sources[self.cells] = origin_at(np.floor(shift + 0.5).astype(np.intp))
        return heights, sources

    def advance(self, web, age_myr, inventory):
        if self.activity_units == 0 or not len(self.cells):
            return
        candidates = [
            a
            for a in (web.diversity.animals if web.diversity else ())
            if a.species_id > 0 and a.population.count > 1
        ]
        if web.inheritance:
            candidates.extend(
                a
                for a in web.inheritance.animals
                if a.parent_slot >= 0 and a.species_id > 0 and a.population.count > 1
            )
        old_dry = None
        if candidates:
            old_dry = web.elevation >= max(web.waterline, web.terrain.waterline(inventory))
        old_for_new = self.identity
        heights, sources = self.geometry(age_myr)
        moved = not np.array_equal(sources, self.current_sources)
        if moved:
            # At each center crossing, the cell's terrestrial populations follow the
            # same parcel. A fractional height change alone cannot duplicate a colony.
            old_for_new = np.argsort(self.current_sources)[sources]
            destination = np.argsort(old_for_new)
            transport_communities(web, destination, old_for_new)
            web.crust_sources = self.current_sources = sources
        if web.crater_terrain.craters:
            if moved:
                web.crater_terrain.move(destination)
            web.crater_terrain.apply_means(heights)
        web.elevation[:] = heights
        if web.earthworks:
            web.overlay_earthworks()
            heights = web.elevation
            if moved:
                web.refresh_crossings(destination)
        else:
            web.terrain.heights = np.sort(heights)
            web.terrain.ordered = web.terrain.heights.tolist()
        if web.stone_trial is not None:
            h = heights.reshape(-1, self.sectors)
            relief = np.maximum(
                np.abs(h - np.roll(h, 1, axis=1)), np.abs(h - np.roll(h, -1, axis=1))
            )
            north = np.abs(h[1:] - h[:-1])
            np.maximum(relief[1:], north, out=relief[1:])
            np.maximum(relief[:-1], north, out=relief[:-1])
            web.stone_trial.relief[:] = relief.ravel()
        if old_dry is not None:
            new_dry = heights >= web.terrain.waterline(inventory)
            if np.any(old_dry & ~new_dry):
                return LandSplit(web, old_dry, new_dry, old_for_new, candidates)
        return None


def _components(dry, neighbors):
    """Globally connected dry land, using the food web's four-neighbor graph."""
    labels = np.full(len(dry), -1, dtype=np.intp)
    for first in np.flatnonzero(dry):
        if labels[first] != -1:
            continue
        labels[first] = first
        pending = [first]
        while pending:
            here = pending.pop()
            for nxt in neighbors[here]:
                if dry[nxt] and labels[nxt] == -1:
                    labels[nxt] = first
                    pending.append(nxt)
    return labels


def _distance(a, b, sectors):
    row_a, col_a = divmod(a, sectors)
    row_b, col_b = divmod(b, sectors)
    apart = abs(col_a - col_b)
    return abs(row_a - row_b) + min(apart, sectors - apart)


class LandSplit:
    def __init__(self, web, old_dry, new_dry, source, candidates):
        self.old = _components(old_dry, web.neighbors)
        self.new = _components(new_dry, web.neighbors)
        self.previous = self.old[source]
        self.source = source
        self.flooded = np.flatnonzero(old_dry & ~new_dry)
        self.populations = []
        surviving = (self.previous >= 0) & new_dry
        branches = {}
        for i in np.flatnonzero(surviving):
            branches.setdefault(self.previous[i], set()).add(self.new[i])
        flooded_groups = set(self.old[self.flooded])
        geographic = {}
        for i in np.flatnonzero(old_dry & new_dry):
            geographic.setdefault(self.old[i], set()).add(self.new[i])
        split_groups = [
            group
            for group, parts in branches.items()
            if group in flooded_groups and len(parts & geographic.get(group, set())) > 1
        ]
        self.geographic = geographic
        if not split_groups:
            return
        for animal in candidates:
            colonies = np.flatnonzero(
                animal.population.established & surviving & np.isin(self.previous, split_groups)
            )
            if len(colonies) > 1:
                self.populations.append((animal, animal.species_id, colonies))

    def _land_distances(self, start, neighbors, group):
        distances = {start: 0}
        queue = [start]
        for i in queue:
            for nxt in neighbors[i]:
                if self.old[nxt] == group and nxt not in distances:
                    queue.append(nxt)
                    distances[nxt] = distances[i] + 1
        return distances

    def finish(self, web):
        for animal, species, established in self.populations:
            if animal.species_id != species:
                continue
            colonies = established[animal.population.established[established]]
            for group in np.unique(self.previous[colonies]):
                candidates = colonies[
                    (self.previous[colonies] == group)
                    & np.isin(self.new[colonies], list(self.geographic[group]))
                ]
                if len(np.unique(self.new[candidates])) <= 1:
                    continue
                closest = min(
                    (_distance(int(a), int(b), web.sectors), int(a), int(b))
                    for j, a in enumerate(candidates)
                    for b in candidates[j + 1 :]
                    if self.new[a] != self.new[b]
                )
                _, a, b = closest
                flooded = self.flooded[self.old[self.flooded] == group]
                old_a, old_b = self.source[a], self.source[b]
                dist_a = self._land_distances(old_a, web.neighbors, group)
                dist_b = self._land_distances(old_b, web.neighbors, group)
                route = dist_a[old_b]
                bridge = min(
                    (int(i) for i in flooded if dist_a[i] + dist_b[i] == route),
                    key=lambda i: (max(dist_a[i], dist_b[i]), i),
                    default=None,
                )
                if bridge is None:
                    continue
                crust = web.drift.current_sources
                web.isolations.append(
                    PlateIsolation(
                        web.year, species, animal.group, a, b, int(crust[a]), int(crust[b]), bridge
                    )
                )
