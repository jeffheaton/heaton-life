import csv
import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from heaton_life.lenia.course import LeniaCourse as c

a = c.train()
print(a.winner, a.held_out, a.baseline, flush=True)
p = Path("learned-course.hlenia")
p.write_bytes(a.export())
with open("training.csv", "w", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["mu", "sigma", "seed_11", "seed_23", "seed_37", "mean", "selected"])
    for row in a.candidates:
        w.writerow(
            [row.rule.mu, row.rule.sigma, *row.scores, row.mean, int(row == a.winner)]
        )
with (
    ZipFile("course.zip", "w", ZIP_DEFLATED) as z,
    open("course.csv", "w", newline="") as f,
):
    w = csv.writer(f, lineterminator="\n")
    w.writerow(
        [
            "rule",
            "layout",
            "split",
            "seed",
            "gap",
            "progress",
            "passed_fraction",
            "mass",
            "initial_sha256",
        ]
    )
    for i, case in enumerate(c.cases):
        for name, r in [("baseline", c.rule()), ("learned", a.winner.rule)]:
            v = c.create(r, i)
            h = hashlib.sha256(v.state.tobytes()).hexdigest()
            for g in [1, 8, 16, 24, 32]:
                v.step(g - v.generation)
                z.writestr(f"{name}-{i}-{g}.f64", v.state.astype("<f8").tobytes())
            passed = v.state[:, :, 33:].sum() / v.state.sum()
            print(i, name, r.mu, r.sigma, c.score(r, i), round(passed, 3))
            w.writerow(
                [
                    name,
                    i,
                    case.split,
                    case.seed,
                    case.gap,
                    c.score(r, i),
                    passed,
                    v.mass,
                    h,
                ]
            )
