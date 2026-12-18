"""Eight- or 26-neighbor labels and deterministic overlap matching."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

Labels = NDArray[np.int64]


@dataclass(frozen=True)
class LeniaComponent:
    """A connected region of occupied cells. IDs are local to one trace."""

    id: int
    area: int


class BodySample(Protocol):
    """Measurements used to screen both planar and volumetric descendants."""

    @property
    def components(self) -> tuple[LeniaComponent, ...]: ...

    @property
    def splits(self) -> tuple[int, ...]: ...

    @property
    def topology(self) -> str: ...

    @property
    def area(self) -> int: ...


def _regions(occupied: NDArray[np.bool_], wall: bool = False) -> tuple[Labels, int]:
    """Label contiguous horizontal runs, then join neighboring runs.

    Run numbers and the final region numbers increase with the first cell
    in row-major order. The background always has label zero.
    """
    shape = occupied.shape
    height, width = shape[-2:]
    depth = shape[0] if occupied.ndim == 3 else 1
    occupied = occupied.reshape(height * depth, width)
    starts = occupied.copy()
    starts[:, 1:] &= ~occupied[:, :-1]
    runs = np.cumsum(starts, dtype=np.int64).reshape(height * depth, width)
    count = int(runs[-1, -1])
    runs[~occupied] = 0
    if count < 2:
        return runs.reshape(shape), count
    parent = list(range(count + 1))

    def find(value: int) -> int:
        while value != parent[value]:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value

    def join(left: int, right: int) -> None:
        a, b = find(left), find(right)
        if a != b:
            parent[max(a, b)] = min(a, b)

    # A row can wrap into itself, including the first and last rows.
    if not wall:
        for y in np.flatnonzero(occupied[:, 0] & occupied[:, -1]):
            join(int(runs[y, 0]), int(runs[y, -1]))

    # Touching runs in consecutive rows must intersect at one of their
    # left endpoints, or one cell to its left for a diagonal (including
    # the seam). The start indexes are zero-based and run IDs start at 1.
    rows, cols = np.nonzero(starts)
    # In 3D each horizontal run has eight neighboring rows, including
    # diagonals through the preceding and following slices.
    neighbors = [(-1, 0), (1, 0)]
    if depth > 1:
        neighbors.extend((dy, dz) for dy in (-1, 0, 1) for dz in (-1, 1))
    for dy, dz in neighbors:
        y = rows % height + dy
        z = rows // height + dz
        adjacent_rows = z % depth * height + y % height
        for dx in (0, -1):
            adjacent = runs[adjacent_rows, (cols + dx) % width]
            if wall:
                adjacent[(y < 0) | (y >= height) | (z < 0) | (z >= depth) | (cols + dx < 0)] = 0
            connected = np.flatnonzero(adjacent)
            for i, j in zip((connected + 1).tolist(), adjacent[connected].tolist(), strict=True):
                join(i, j)

    labels = np.zeros(count + 1, dtype=np.int64)
    n = 0
    for run in range(1, count + 1):
        root = find(run)
        if run == root:
            n += 1
        labels[run] = n if run == root else labels[root]
    return labels[runs].reshape(shape), n


class ComponentTracker:
    """One prior labeled frame suffices for overlap, split and merge detection."""

    def __init__(self) -> None:
        self.labels: Labels | None = None
        self._next_id = 1

    def update(
        self, occupied: NDArray[np.bool_], wall: bool = False
    ) -> tuple[tuple[LeniaComponent, ...], tuple[int, ...], tuple[int, ...]]:
        # Trim fully empty borders without introducing false seam contacts.
        # Leave one blank row or column on every trimmed side. Occupied rows
        # touching either actual edge keep that edge in the cropped torus.
        def bounds(active: NDArray[np.bool_]) -> slice:
            indices = np.flatnonzero(active)
            if not indices.size:
                return slice(0, 1)
            return slice(max(0, int(indices[0]) - 1), int(indices[-1]) + 2)

        if occupied.ndim == 3:
            window: tuple[slice, ...] = (
                bounds(occupied.any(axis=(1, 2))),
                bounds(occupied.any(axis=(0, 2))),
                bounds(occupied.any(axis=(0, 1))),
            )
        else:
            window = bounds(occupied.any(axis=1)), bounds(occupied.any(axis=0))
        regions, count = _regions(occupied[window], wall)
        assigned: dict[int, int] = {}
        old_counts: Counter[int] = Counter()
        new_counts: Counter[int] = Counter()
        if self.labels is not None and count:
            previous = self.labels[window]
            overlap = (previous > 0) & occupied[window]
            stride = count + 1
            pairs = previous[overlap] * stride + regions[overlap]
            keys, weights = np.unique(pairs, return_counts=True)
            used: set[int] = set()
            for key in keys[np.argsort(-weights, kind="stable")].tolist():
                # np.unique sorts pairs by old ID and then new scan order.
                old, new = divmod(key, stride)
                old_counts[old] += 1
                new_counts[new] += 1
                if old not in used and new not in assigned:
                    assigned[new] = old
                    used.add(old)

        sizes = np.bincount(regions.ravel())
        remap = np.zeros(count + 1, dtype=np.int64)
        components = []
        for index in range(1, count + 1):
            if index not in assigned:
                assigned[index] = self._next_id
                self._next_id += 1
            remap[index] = assigned[index]
            components.append(LeniaComponent(assigned[index], int(sizes[index])))
        self.labels = np.zeros(occupied.shape, dtype=np.int64)
        self.labels[window] = remap[regions]
        splits = tuple(sorted(old for old, n in old_counts.items() if n > 1))
        merges = tuple(sorted(assigned[new] for new, n in new_counts.items() if n > 1))
        return tuple(components), splits, merges
