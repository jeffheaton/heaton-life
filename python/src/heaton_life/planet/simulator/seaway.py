"""Two divergent plates on the fixed equal-area grid of the opening-seaway experiment."""

import numpy as np


def plate_destinations(elevation, sectors: int, waterline: float):
    """Map each old region to its new region after a one-sector rift on each flank."""
    destination = np.arange(len(elevation))
    boundary = sectors // 4
    for row in range(0, len(elevation), sectors):
        for bank, direction in ((boundary - 1, -1), (boundary, 1)):
            strip = [row + (bank + direction * dx) % sectors for dx in range(sectors // 2)]
            first = max(2, sectors // 8)
            # The first equally deep basin wins. A flank with no deep seabed stays put.
            deepest = min(range(first, len(strip)), key=lambda p: elevation[strip[p]])
            if elevation[strip[deepest]] >= waterline - 0.2:
                continue
            destination[strip[:deepest]] = strip[1 : deepest + 1]
            destination[strip[deepest]] = strip[0]
    return destination


def local_destination(previous, home, destination, neighbors):
    """Follow a remembered parcel while it remains accessible from the local community."""
    if previous < 0:
        return -1
    next_region = int(destination[previous])
    return next_region if next_region == home or next_region in neighbors else -1


def _transport(values, source):
    if isinstance(values, np.ndarray):
        values[:] = values[source]
    else:
        values[:] = [values[i] for i in source]


def open_seaway(web, age_myr: int):
    target = int(age_myr >= 3020) + int(age_myr >= 3040)
    while web.seaway_steps < target:
        if web.earthworks:
            web.restore_natural_heights()
        craters = web.crater_terrain
        if craters.craters:
            craters.apply_means(web.elevation, -1)
        destination = plate_destinations(web.elevation, web.sectors, web.waterline)
        source = np.argsort(destination)
        # Each region retains its latitude and area. Permuting heights also preserves
        # the sorted relief used for the water budget.
        _transport(web.elevation, source)
        if craters.craters:
            craters.move(destination)
            craters.apply_means(web.elevation)
            if not web.earthworks:
                web._sort_edited_heights()
        if web.earthworks:
            web.overlay_earthworks()
            web.refresh_crossings(destination)
        if web.crust_sources is None:
            web.crust_sources = source
        else:
            _transport(web.crust_sources, source)
        web.seaway_steps += 1
        transport_communities(web, destination, source)
        if web.stone_trial is not None:
            web.stone_trial.update_relief(web.elevation, web.neighbors)


def transport_communities(web, destination, source):
    """Move ground-bound stocks and infrastructure with their supporting crust."""
    for body in web.impact_populations():
        if body.aquatic:
            continue
        pop = body.population
        web.demography.move(pop, source)
        for values in (pop.stock, pop.local_growth, pop.present, pop.established, pop.ever):
            _transport(values, source)
        if body.animal is not None:
            _transport(body.animal.reproduction, source)
    if web.seasonal_front is not None:
        for fronts in (web.seasonal_front.available, web.seasonal_front.next):
            _transport(fronts[0], source)
    if web.societies is not None:
        web.societies.move_with_crust(destination, web.neighbors if web.transport_local_routes else None)
    if web.native_metal_remaining is not None:
        _transport(web.native_metal_remaining, source)
