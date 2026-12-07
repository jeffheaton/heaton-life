"""Bake the Modern Earth temperature survey from NOAA NCEP–DOE Reanalysis 2 monthly normals.

The input and its provenance are documented in spec/planets.md. SciPy is only needed
when rebuilding the catalog. The installed simulator reads the finished survey.
"""

from __future__ import annotations

import argparse
import calendar
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.io import netcdf_file

SOURCE_SHA256 = "a8dfdfbd7ea3161aa377bbcbd895ff85a0275dbe4a9d92c4999e72b2580e64d4"
CATALOG = Path(__file__).resolve().parents[1] / "src/heaton_life/planet/data/earths.json"


def overlaps(target_edges, source_edges):
    """Lengths of the source intervals inside each target interval."""
    left = np.maximum(target_edges[:-1, None], source_edges[None, :-1])
    right = np.minimum(target_edges[1:, None], source_edges[None, 1:])
    return np.maximum(0, right - left)


def annual_temperature(source: Path, bands: int, sectors: int):
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the 1991–2020 NCEP–DOE Reanalysis 2 near-surface air normals.")
    with netcdf_file(source, mmap=False) as dataset:
        lat = dataset.variables["lat"][:].astype(float)[::-1]
        lon = dataset.variables["lon"][:].astype(float)
        # The Gaussian grid starts at the north pole. Planets row 0 is in the south.
        monthly = dataset.variables["air"][:, 0, ::-1, :].astype(float)
    days = [sum(calendar.monthrange(y, m)[1] for y in range(1991, 2021)) for m in range(1, 13)]
    annual = np.average(monthly, axis=0, weights=days)
    if not np.all((annual > 150) & (annual < 350)):
        raise ValueError("Missing or invalid temperatures in the reference file.")

    # The Gaussian quadrature weights give the source rows' shares of surface area.
    nodes, weights = np.polynomial.legendre.leggauss(len(lat))
    np.testing.assert_allclose(lat, np.degrees(np.arcsin(nodes)), atol=0.0001)
    row_edges = np.concatenate(([-1.0], -1 + np.cumsum(weights)))
    row_weights = overlaps(np.linspace(-1, 1, bands + 1), row_edges) * (bands / 2)

    width = 360.0 / len(lon)
    np.testing.assert_allclose(lon, np.arange(len(lon)) * width)
    source_edges = np.arange(len(lon) + 1) * width - width / 2
    target_edges = np.linspace(0, 360, sectors + 1)
    # The source bin centered on Greenwich straddles the first and last target sectors.
    col_weights = overlaps(target_edges, source_edges) + overlaps(target_edges, source_edges + 360)
    col_weights /= 360 / sectors
    np.testing.assert_allclose(row_weights.sum(axis=1), 1)
    np.testing.assert_allclose(col_weights.sum(axis=1), 1)
    grid = row_weights @ annual @ col_weights.T
    np.testing.assert_allclose(grid.mean(), np.average(annual.mean(axis=1), weights=weights))
    return grid.round(2).ravel().tolist()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    args = parser.parse_args()
    records = json.loads(args.catalog.read_text(encoding="utf-8"))
    config = records["earth-modern"]["conditions"]
    config["opening"]["regional_temperature_k"] = annual_temperature(
        args.source, config["bands"], config["sectors"]
    )
    # Keep the catalog's one-record-per-line representation and ordering.
    rows = [
        json.dumps(k) + ":" + json.dumps(v, separators=(",", ":"), ensure_ascii=False)
        for k, v in records.items()
    ]
    args.catalog.write_text("{\n" + ",\n".join(rows) + "\n}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
