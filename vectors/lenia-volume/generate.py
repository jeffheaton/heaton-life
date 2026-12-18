"""Run Chan's unmodified CPU Board and Automaton from the pinned LeniaNDKC.py."""

import contextlib
import copy
import hashlib
import io
import itertools
import json
from fractions import Fraction
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np


def digest(data):
    return hashlib.sha256(data).hexdigest()


source = Path("LeniaNDKC.py").read_bytes()
catalog = Path("animals3D.json").read_bytes()
assert (
    digest(source) == "ffd8e4cc83156f44fb8f3ceae64c79517636713ce9414d2b9a49c397a9c61e99"
)
assert (
    digest(catalog)
    == "e678520127af498c28f06398f7ff922cb39fb5f3688fe01e35c97588322cfe72"
)
DIM = 3
DIM_DELIM = {0: "", 1: "$", 2: "%", 3: "#", 4: "@A", 5: "@B", 6: "@C"}
X_AXIS, Y_AXIS, Z_AXIS = -1, -2, -3
SIZE = [64] * 3
MID = [32] * 3
DEF_R = 15
EPSILON = 1e-10
ROUND = 10
CN = KN = XN = 1
CHANNEL = KERNEL = range(1)
# Load just the two upstream classes. They use Fraction, itertools and NumPy.
exec(compile(b"\n".join(source.splitlines()[74:504]), "LeniaNDKC.py", "exec"))


def generate():
    rows = ["source_index,width,height,depth,start_sha256,step_sha256"]
    with ZipFile("chan.zip", "w") as archive:
        for index, row in enumerate(json.loads(catalog)):
            if "cells" not in row:
                continue
            specimen = Board.from_data(row)
            print(index, specimen.cells[0].shape, row["code"], flush=True)
            world = Board(SIZE)
            world.add(specimen)
            world.params = copy.deepcopy(specimen.params)
            start = np.asarray(world.cells[0], dtype="<f8").tobytes()
            with (
                contextlib.redirect_stdout(io.StringIO()),
                np.errstate(divide="ignore"),
            ):
                engine = Automaton(world)
                assert not engine.is_gpu
                engine.calc_once()
            assert np.isfinite(world.cells).all()
            step = np.asarray(world.cells[0], dtype="<f8").tobytes()
            rows.append(f"{index},64,64,64,{digest(start)},{digest(step)}")
            archive.writestr(ZipInfo(f"{index}.f64"), step, compress_type=ZIP_DEFLATED)
        assert len(rows) == 37
        archive.writestr(ZipInfo("index.csv"), "\n".join(rows) + "\n")


if __name__ == "__main__":
    generate()
