"""Run Chan's unmodified CPU Board and Automaton from the pinned LeniaNDKC.py."""

import contextlib
import copy
import csv
import hashlib
import io
import itertools
import json
from fractions import Fraction
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np

from heaton_life.core.rng import Pcg32
from heaton_life.lenia import (
    LeniaSearch,
    LeniaSearchOptions,
    LeniaSearchRecipe,
    LeniaVolumeCatalog,
    validate_candidate,
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


source = Path("LeniaNDKC.py").read_bytes()
catalog = Path("animals3D.json").read_bytes()
assert digest(source) == "ffd8e4cc83156f44fb8f3ceae64c79517636713ce9414d2b9a49c397a9c61e99"
assert digest(catalog) == "e678520127af498c28f06398f7ff922cb39fb5f3688fe01e35c97588322cfe72"
DIM = 3
DIM_DELIM = {0: "", 1: "$", 2: "%", 3: "#", 4: "@A", 5: "@B", 6: "@C"}
X_AXIS, Y_AXIS, Z_AXIS = -1, -2, -3
SIZE = [32] * 3
MID = [16] * 3
DEF_R = 15
EPSILON = 1e-10
ROUND = 10
CN = KN = XN = 1
CHANNEL = KERNEL = range(1)
# Load just the two upstream classes. They use Fraction, itertools and NumPy.
exec(compile(b"\n".join(source.splitlines()[74:504]), "LeniaNDKC.py", "exec"))


def generate():
    record = Board.from_data(json.loads(catalog)[3])
    base = Board(SIZE)
    base.add(record)
    start = LeniaVolumeCatalog.builtin().get("chan3d-003").create_world((32, 32, 32))
    np.testing.assert_array_equal(start.state, base.cells[0])
    with ZipFile("chan.zip", "w") as archive, open("search.csv", "w", newline="") as f:
        table = csv.writer(f, lineterminator="\n")
        table.writerow(
            "method,id,parent,index,value,radius,mu,sigma,dt,bin,elite,mover,oscillator,replicator,score,start,perturbed".split(
                ","
            )
        )
        for method in ("map_elites", "cma_me"):
            options = LeniaSearchOptions(method, "speed", "mass", 5, True, (3, 2, 1))
            search = LeniaSearch(
                LeniaSearchRecipe(
                    start,
                    size=3,
                    rounds=2,
                    batch_size=3,
                    horizon=6,
                    warmup=0,
                    interval=1,
                    mutate_cells=True,
                    options=options,
                )
            ).run()
            initial = {-1: base.cells[0]}
            for result in search.results:
                c = result.candidate
                cells = initial[c.parent_id].copy()
                if c.cell_index >= 0:
                    cells.flat[c.cell_index] = c.cell_value
                initial[c.id] = cells
                rule = c.rule
                hashes = []
                for seed in (None, 17):
                    w = c.create_volume() if seed is None else c.create_validation_volume(seed)
                    board = Board(SIZE)
                    board.params = copy.deepcopy(record.params)
                    board.params[0].update(R=rule.radius, m=rule.mu, s=rule.sigma, T=1 / rule.dt)
                    board.cells[0] = cells.copy()
                    if seed is not None:
                        rng = Pcg32((seed << 32) | c.id, 4)
                        active = np.flatnonzero(cells > 0)
                        index = active[rng.next_u32() % len(active)]
                        value = cells.flat[index] + (rng.next_u32() / 2147483648 - 1) * 0.01
                        board.cells[0].flat[index] = np.clip(value, 0, 1)
                    np.testing.assert_array_equal(board.cells[0], w.state)
                    hashes.append(digest(board.cells[0].astype("<f8").tobytes()))
                    with contextlib.redirect_stdout(io.StringIO()), np.errstate(divide="ignore"):
                        sim = Automaton(board)
                    assert not sim.is_gpu
                    for _ in range(6):
                        sim.calc_once()
                    w.step(6)
                    np.testing.assert_allclose(board.cells[0], w.state, atol=1e-6, rtol=0)
                    name = f"{method}/{c.id}-{seed or 0}.f64"
                    archive.writestr(
                        ZipInfo(name),
                        board.cells[0].astype("<f8").tobytes(),
                        compress_type=ZIP_DEFLATED,
                    )
                table.writerow(
                    [
                        method,
                        c.id,
                        c.parent_id,
                        c.cell_index,
                        c.cell_value,
                        rule.radius,
                        rule.mu,
                        rule.sigma,
                        rule.dt,
                        search.bin_for(result),
                        int(result in search.elites),
                        *result.objective_scores,
                        result.score,
                        *hashes,
                    ]
                )
            if method == "map_elites":
                report = validate_candidate(search.results[4], horizons=(4, 8), cadence=1)
                Path("challenge.csv").write_text(report.to_csv(), encoding="utf-8", newline="\n")
            print(method, len(search.results), len(search.elites), search.best.id)


if __name__ == "__main__":
    generate()
