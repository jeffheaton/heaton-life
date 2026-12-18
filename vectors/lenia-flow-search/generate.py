"""Regenerate search summaries in a scratch directory using the project environment."""

import csv
from pathlib import Path

from heaton_life.lenia import (
    FlowEvent,
    FlowLenia,
    LeniaSearch,
    LeniaSearchOptions,
    LeniaSearchRecipe,
)


def recipe(method: str) -> LeniaSearchRecipe:
    source = FlowLenia.example(size=(32, 32))
    source.set_wall(10, 16)
    source.set_resource(19, 14, -0.007)
    source.set_resource(10, 15, 0.013)
    source.schedule(FlowEvent(2, "inject", 16, 11, 0.25))
    source.schedule(FlowEvent(2, "drain", 16, 11, 0.15))
    source.schedule(FlowEvent(3, "noise", 0, 0, 0.00001, 731))
    return LeniaSearchRecipe(
        source,
        options=LeniaSearchOptions(method, "mass", "area", 4, True, (3, 2, 1)),
        interaction=1,
        size=3,
        horizon=8,
        warmup=0,
        interval=2,
        batch_size=3,
        rounds=3,
        mutate_cells=True,
    )


def generate() -> None:
    with Path("search.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            [
                "method",
                "id",
                "parent",
                "edit",
                "value",
                "mu",
                "sigma",
                "mean_area",
                "speed",
                "final_mass",
                "final_area",
                "bodies",
                "score",
                "bin",
                "elite",
                "winner",
            ]
        )
        for method in ("map_elites", "cma_me"):
            s = LeniaSearch(recipe(method)).run()
            assert s.best is not None
            elite = {r.id for r in s.elites}
            print(method, s.completed, len(elite), s.best.id)
            for r in s.results:
                writer.writerow(
                    [
                        method,
                        r.id,
                        r.candidate.parent_id,
                        r.candidate.cell_index,
                        r.candidate.cell_value,
                        r.target.mu,
                        r.target.sigma,
                        r.mean_area,
                        r.speed,
                        r.primary.final_mass,
                        r.primary.final_area,
                        r.primary.final_bodies,
                        r.score,
                        s.bin_for(r),
                        int(r.id in elite),
                        int(r.id == s.best.id),
                    ]
                )


if __name__ == "__main__":
    generate()
