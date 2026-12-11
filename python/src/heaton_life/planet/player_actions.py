"""Geographic player actions and like-for-like observations of a reversible choice."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from .types import Comparison, PulsePreview, WorldEvent

if TYPE_CHECKING:
    from .engine import Engine

from copy import deepcopy

from .summation import ordered_sum


def pulse_footprint(bands: int, sectors: int, center: int) -> Iterator[tuple[int, float]]:
    """Yield (cell, covered fraction) over a 1/32-sphere equal-area rectangle."""
    row, col = divmod(center, sectors)
    # Cell edges in integer coordinates on the equal-area axes. Slide inside the poles
    # to preserve the area and split an interval crossing the longitude seam.
    south = min(max(0, 8 * row + 4 - bands), 6 * bands)
    circumference = 16 * sectors
    west = (16 * col + 8 - sectors) % circumference
    east = west + 2 * sectors
    for row in range(bands):
        height = min(8 * (row + 1), south + 2 * bands) - max(8 * row, south)
        if height <= 0:
            continue
        for col in range(sectors):
            left = 16 * col
            right = left + 16
            width = max(0, min(right, east) - max(left, west))
            width += max(0, min(right, east - circumference) - left)
            if width:
                yield row * sectors + col, height * width / 128


def pulse_plan(
    world: Engine, cell: int, fraction: float
) -> tuple[PulsePreview, list[tuple[int, float]]]:
    from .engine import TERRAIN_MODELS, integer_in

    if world.model not in TERRAIN_MODELS:
        raise ValueError("geographic pulses require model 0.5.0")
    cfg = world.config
    integer_in(cell, 0, cfg.bands * cfg.sectors - 1, "pulse region")
    if type(fraction) not in (float, int) or not 0 <= fraction <= 1:
        raise ValueError("pulse fraction must be finite and in [0, 1]")
    rock = world._view().rock
    available = released = 0.0
    cells = 0
    transfers = []
    for i, weight in pulse_footprint(cfg.bands, cfg.sectors, cell):
        donor = rock[i] * weight
        amount = rock[i] - (rock[i] - donor * fraction)
        cells += 1
        available += donor
        released += amount
        if amount > 0:
            transfers.append((i, amount))
    return (
        {
            "cell": cell,
            "cells": cells,
            "fraction": fraction,
            "surface_fraction": 1 / 32,
            "available_rock": available / len(rock),
            "released": released / len(rock),
        },
        transfers,
    )


def comparison_measures(world: Engine, action: WorldEvent) -> dict[str, float]:
    metrics = world.metrics()
    fields = (
        "temperature_mean_k",
        "mean_liquid_access",
        "rock",
        "resource",
        "biomass",
        "diversity",
        "occupied_fraction",
        "built_fraction",
        "trace",
    )
    values = {key: metrics[key] for key in fields}
    values.update(
        {
            k: metrics[k]
            for k in ("intelligent_population", "intelligent_species", "active_civilizations")
            if k in metrics
        }
    )
    if action["kind"] in ("regional_pulse", "geological_pulse"):
        cfg = world.config
        sites = (
            pulse_footprint(cfg.bands, cfg.sectors, action["cell"])
            if action["kind"] == "regional_pulse"
            else [(action["cell"], 1.0)]
        )
        state = world._view()
        weight_sum = biomass = resource = 0.0
        for i, weight in sites:
            weight_sum += weight
            biomass += weight * ordered_sum(l.biomass[i] for l in state.lineages)
            resource += weight * state.resource[i]
        values.update(local_biomass=biomass / weight_sum, local_resource=resource / weight_sum)
    return values


def compare_outcomes(world: Engine, control: Engine, action: WorldEvent) -> Comparison:
    if world.age_years != control.age_years:
        raise ValueError("Compare the worlds at the same age.")
    played, untouched = (comparison_measures(w, action) for w in (world, control))
    result: Comparison = {
        "year": world.age_years,
        "action": deepcopy(action),
        "played": played,
        "untouched": untouched,
        "difference": {k: played[k] - untouched[k] for k in played},
    }
    if "intelligent_species" in played:
        result["inhabitants"] = world.compare_inhabitants(control)
    return result
