"""Generate independent first-step planes using the pinned Chan CPU reference.

See docs/audits/lenia-behavior.md for the exact input sources. Run offline.
No Heaton Life simulation code is imported here.
"""

import argparse
import contextlib
import copy
import hashlib
import io
import json
from fractions import Fraction
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

SOURCE = "ffd8e4cc83156f44fb8f3ceae64c79517636713ce9414d2b9a49c397a9c61e99"
MANIFEST = "9718faec3ed33da95535ad85fc5072f139bee048106025a34f2c584bff2f59aa"


def verify(data: bytes, digest: str, label: str) -> bytes:
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{label} does not match the pinned SHA-256")
    return data


def read(archive: ZipFile, name: str, digest: str) -> bytes:
    if archive.getinfo(name).file_size > 4 * 1024**2:
        raise ValueError(f"Oversized entry {name}")
    return verify(archive.read(name), digest, name)


def cpu_classes(path: Path):
    # Check the complete source before executing the two unmodified class
    # definitions. Omit the GUI, argument parser and optional GPU imports.
    source = verify(path.read_bytes(), SOURCE, path.name)
    namespace = {
        "np": np,
        "copy": copy,
        "Fraction": Fraction,
        "DIM": 2,
        "DIM_DELIM": {0: "", 1: "$", 2: "%", 3: "#", 4: "@A", 5: "@B", 6: "@C"},
        "X_AXIS": -1,
        "Y_AXIS": -2,
        "Z_AXIS": -3,
        "SIZE": [256, 256],
        "MID": [128, 128],
        "MIDX": 128,
        "MIDY": 128,
        "SIZER": 128,
        "SIZETH": 256,
        "SIZEX": 256,
        "SIZEY": 256,
        "DEF_R": 40,
        "CN": 1,
        "KN": 1,
        "XN": 1,
        "CHANNEL": range(1),
        "KERNEL": range(1),
        "EPSILON": 1e-10,
        "ROUND": 10,
    }
    classes = b"\n".join(source.splitlines()[74:504])
    exec(compile(classes, str(path), "exec"), namespace)  # noqa: S102 - bytes verified against SOURCE
    return namespace["Board"], namespace["Automaton"]


def generate(reference: Path, source: Path, output: Path) -> None:
    board, automaton = cpu_classes(source)
    with ZipFile(reference) as archive:
        manifest = json.loads(read(archive, "manifest.json", MANIFEST))
        catalog = json.loads(read(archive, "source/animals.json", manifest["catalog_sha256"]))
        with ZipFile(output, "x", ZIP_DEFLATED, compresslevel=1) as out:
            for case in manifest["cases"]:
                index = case["source_index"]
                part = board.from_data(catalog[index])
                world = board([256, 256])
                world.params = copy.deepcopy(part.params)
                world.add(part)
                current = world.cells[0].copy()
                verify(
                    current.astype("<f8").tobytes(),
                    case["initial_f64_sha256"],
                    case["code"],
                )
                # Upstream reports the optional GPU import and evaluates a bump
                # at its endpoints before masking. Only the CPU calculation is valid.
                with (
                    contextlib.redirect_stdout(io.StringIO()),
                    np.errstate(divide="ignore"),
                ):
                    sim = automaton(world)
                    if sim.is_gpu:
                        raise RuntimeError("Expected the NumPy CPU backend")
                    sim.calc_once()
                checkpoint = case["checkpoints"][0]
                raw = read(archive, checkpoint["file"], checkpoint["sha256"])
                np.testing.assert_allclose(
                    world.cells[0],
                    np.frombuffer(raw, dtype="<f8").reshape(256, 256),
                    rtol=0,
                    atol=1e-6,
                    equal_nan=False,
                    err_msg=f"Row {index}",
                )
                dt = 1 / world.params[0]["T"]
                planes = {
                    "current": current,
                    "kernel": np.fft.ifftshift(sim.kernel[0] / sim.kernel_sum[0]),
                    "potential": sim.potential[0],
                    "growth": sim.field[0],
                    "change": sim.change[0] * dt,
                    "next": world.cells[0],
                }
                for name, plane in planes.items():
                    if not np.isfinite(plane).all():
                        raise ValueError(f"Nonfinite {name} at row {index}")
                    out.writestr(f"{index}/{name}.f64", plane.astype("<f8").tobytes())
            print(f"Wrote {len(out.namelist())} fields to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="Lenia-catalog-reference.zip")
    parser.add_argument("source", type=Path, help="pinned LeniaNDKC.py")
    parser.add_argument("output", type=Path, help="new observation ZIP")
    args = parser.parse_args()
    generate(args.reference, args.source, args.output)
