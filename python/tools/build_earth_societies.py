"""Bake Modern Earth's six surveyed settlement affiliations from geographic source files.

See docs/planet-integration/earth-societies.md for inputs, versions, and the population policy.
Requires numpy, scipy, rasterio, fiona, and shapely >= 2 only when regenerating the catalog.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import fiona
import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.windows import Window, bounds, transform
from scipy.spatial import cKDTree
from shapely import STRtree, box, get_coordinates, get_parts
from shapely.geometry import shape

NAMES = ["Americas", "Europe", "Africa", "West & Central Asia", "South Asia", "East Asia & Pacific"]
M49_IDS = {"019": 1, "150": 2, "002": 3, "145": 4, "143": 4, "034": 5, "030": 6, "035": 6, "009": 6}
EARTH_RADIUS_KM = 6371.0


def un_groups(html_path: Path) -> dict[str, int]:
    """Read the English M49 region tree and propagate our six selected parent codes."""
    html = (
        html_path.read_text(encoding="utf-8")
        .split('id="GeoGroupsENG"', 1)[1]
        .split("</table>", 1)[0]
    )
    ids = {}
    groups = {}
    for attrs, row in re.findall(r"<tr\b([^>]*)>(.*?)</tr>", html, re.DOTALL):
        code = re.search(r'data-tt-id="(\d+)"', attrs)
        if code is None:
            continue
        parent = re.search(r'data-tt-parent-id="(\d+)"', attrs)
        number = code.group(1)
        ids[number] = M49_IDS.get(number, ids.get(parent.group(1), 0) if parent else 0)
        cells = re.findall(r"<td\b[^>]*>\s*([^<]*?)\s*</td>", row)
        if len(cells) >= 3 and re.fullmatch(r"[A-Z]{3}", cells[2]):
            groups[cells[2]] = ids[number]
    if len(groups) < 240 or [
        groups.get(k) for k in ("GRL", "RUS", "EGY", "TUR", "IRN", "IDN")
    ] != list(range(1, 7)):
        raise ValueError("Unexpected M49 region table")
    return groups


def sphere(lat, lon):
    lat, lon = np.radians(lat), np.radians(lon)
    return np.column_stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)))


def boundaries(path, groups):
    parts, owners, coords, coast_owners = [], [], [], []
    # Natural Earth includes map units without their own UN entry (e.g., northern Cyprus).
    # For these use the map unit's geographic region fields, independent of sovereignty.
    continent = {"Americas": 1, "Europe": 2, "Africa": 3, "Oceania": 6, "Antarctica": 0}
    asia = {
        "Central Asia": 4,
        "Western Asia": 4,
        "Southern Asia": 5,
        "Eastern Asia": 6,
        "South-Eastern Asia": 6,
    }
    with fiona.open("zip://" + str(path.resolve())) as src:
        for feature in src:
            p = feature["properties"]
            owner = groups.get(p["ISO_A3"])
            if owner is None:
                owner = (
                    continent.get(p["REGION_UN"])
                    if p["REGION_UN"] != "Asia"
                    else asia.get(p["SUBREGION"])
                )
            if owner is None:
                raise ValueError(f"Unclassified geographic unit {p['GEOUNIT']}")
            if owner == 0:
                continue
            for poly in get_parts(shape(feature["geometry"])):
                xy = get_coordinates(poly)
                parts.append(poly)
                owners.append(owner)
                coords.append(sphere(xy[:, 1], xy[:, 0]))
                coast_owners.append(np.full(len(xy), owner, dtype=np.uint8))
    return parts, np.asarray(owners), cKDTree(np.concatenate(coords)), np.concatenate(coast_owners)


def population_votes(population, geometry, bands, sectors):
    parts, owners, coast, coast_owners = geometry
    tree = STRtree(parts)
    region_count = bands * sectors
    votes = np.zeros((region_count, len(NAMES)))
    unmatched = 0.0
    with rasterio.open(population) as src:
        if src.crs.to_epsg() != 4326 or src.transform.b or src.transform.d:
            raise ValueError("Expected the original north-up WGS84 population raster")
        lon = src.transform.c + (np.arange(src.width) + 0.5) * src.transform.a
        lat = src.transform.f + (np.arange(src.height) + 0.5) * src.transform.e
        columns = np.floor(np.mod(lon, 360) * sectors / 360).astype(int) % sectors
        bands_by_row = np.clip(
            np.floor((np.sin(np.radians(lat)) + 1) * bands / 2).astype(int), 0, bands - 1
        )
        for top in range(0, src.height, 256):
            height = min(256, src.height - top)
            window = Window(0, top, src.width, height)
            data = src.read(1, window=window)
            row, col = np.nonzero(data > 0)
            if not len(row):
                continue
            relevant = sorted(tree.query(box(*bounds(window, src.transform))).tolist())
            grid = (
                rasterize(
                    [(parts[i], int(owners[i])) for i in relevant],
                    out_shape=data.shape,
                    transform=transform(window, src.transform),
                    dtype="uint8",
                )
                if relevant
                else np.zeros(data.shape, dtype="uint8")
            )
            affiliation = grid[row, col]
            weight = data[row, col].astype(float)
            # Coastlines differ slightly between GHSL and Natural Earth. Match offshore
            # populated pixels to the closest mapped shoreline vertex in spherical distance.
            missing = affiliation == 0
            if missing.any():
                _, nearest = coast.query(sphere(lat[top + row[missing]], lon[col[missing]]))
                affiliation[missing] = coast_owners[nearest]
                unmatched += weight[missing].sum()
            cells = bands_by_row[top + row] * sectors + columns[col]
            flat = cells * len(NAMES) + affiliation.astype(int) - 1
            votes += np.bincount(flat, weights=weight, minlength=votes.size).reshape(votes.shape)
    print(
        f"{votes.sum():,.0f} source residents, including {unmatched:,.0f} assigned to the nearest mapped coast."
    )
    return votes


def relocate_coastal_population(votes, elevation, bands, sectors):
    """Pool each affiliation’s source counts at the nearest dry cell within 350 km."""
    dry = np.flatnonzero(np.asarray(elevation) > 0)
    wet = np.flatnonzero((np.asarray(elevation) <= 0) & (votes.sum(axis=1) > 0))
    row, col = np.divmod(np.arange(votes.shape[0]), sectors)
    centers = sphere(np.degrees(np.arcsin((2 * row + 1) / bands - 1)), 360 * (col + 0.5) / sectors)
    result = np.zeros_like(votes)
    result[dry] = votes[dry]
    for offset in range(0, len(wet), 128):
        source = wet[offset : offset + 128]
        similarity = centers[source] @ centers[dry].T
        best = similarity.argmax(axis=1)
        near = similarity[np.arange(len(source)), best] >= np.cos(350 / EARTH_RADIUS_KM)
        np.add.at(result, dry[best[near]], votes[source[near]])
    return result


def settlement_populations(local_votes, pooled_votes, residents):
    """Apportion the existing integer population and identify each settlement's local affiliation."""
    governing = np.zeros(len(residents), dtype=np.uint8)
    counts = np.zeros_like(pooled_votes, dtype=np.int64)
    for cell in np.flatnonzero(residents > 0):
        weights = pooled_votes[cell]
        if not weights.any():
            raise ValueError(
                f"Populated opening region {cell} has no geographic population evidence"
            )
        quota = weights / weights.sum() * residents[cell]
        people = np.floor(quota).astype(np.int64)
        remaining = int(residents[cell] - people.sum())
        # Largest remainder preserves each region's exact headcount. Ties use affiliation order.
        order = np.argsort(-(quota - people), kind="stable")
        people[order[:remaining]] += 1
        counts[cell] = people

        # An offshore population can outnumber the host without changing who governs it.
        local = np.where(people > 0, local_votes[cell], 0)
        governing[cell] = np.argmax(local if local.any() else weights) + 1
    return governing, counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--population", type=Path, required=True)
    parser.add_argument("--map-units", type=Path, required=True)
    parser.add_argument("--m49", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    world = catalog["earth-modern"]
    config = world["conditions"]
    opening = config["opening"]
    human = next(s for s in opening["species"] if s["name"] == "Humans")
    local_votes = population_votes(
        args.population,
        boundaries(args.map_units, un_groups(args.m49)),
        config["bands"],
        config["sectors"],
    )
    pooled_votes = relocate_coastal_population(
        local_votes, opening["elevation_km"], config["bands"], config["sectors"]
    )
    residents = np.asarray(human["regional_individuals"], dtype=np.int64)
    governing, counts = settlement_populations(local_votes, pooled_votes, residents)
    human.pop("society", None)
    human["society_names"] = NAMES
    human["regional_societies"] = governing.tolist()
    # A settlement's governing affiliation receives the remainder of its existing total.
    # Store only other affiliations with actual residents to keep the catalog compact.
    human["regional_society_populations"] = [
        {"region": int(cell), "society": int(group + 1), "individuals": int(counts[cell, group])}
        for cell, group in zip(*np.nonzero(counts))
        if governing[cell] != group + 1
    ]
    world["lesson"] = (
        "Six human civilizations grow crops, trade between cities and connect computers "
        "across continents. Turn to the night side to see their settlements."
    )
    for group, name in enumerate(NAMES, 1):
        print(
            f"{name}: {np.count_nonzero(governing == group):,} governed settlements, "
            f"{np.count_nonzero(counts[:, group - 1]):,} regions with residents, "
            f"{counts[:, group - 1].sum():,} residents."
        )
    entries = [
        json.dumps(k, ensure_ascii=False)
        + ":"
        + json.dumps(v, ensure_ascii=False, separators=(",", ":"))
        for k, v in catalog.items()
    ]
    args.output.write_text("{\n" + ",\n".join(entries) + "\n}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
