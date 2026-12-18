"""Rebuild the custom course and trial table in an empty working directory."""

from pathlib import Path

import numpy as np

from heaton_life.core.rng import Pcg32
from heaton_life.lenia import (
    FlowCourse,
    FlowCourseCase,
    FlowEvent,
    FlowLenia,
    FlowTransport,
    LeniaCourse,
)


def example() -> FlowCourse:
    cases = []
    for role, seed, gap in (
        ("train", 11, 16),
        ("held out", 73, 12),
        ("train", 23, 18),
        ("stress", 131, 6),
    ):
        rng = Pcg32(seed)
        density = np.zeros((2, 32, 32))
        for channel, center in enumerate((8, 13)):
            for y in range(13, 20):
                for x in range(center - 3, center + 4):
                    if (x - center) ** 2 + (y - 16) ** 2 <= 9:
                        density[channel, y, x] = (55 + rng.next_u32() % 11) / 100
        occupied = density.sum(axis=0) > 0
        strengths = np.stack((occupied + 0.1 * density[1], occupied + 0.2 * density[0]))
        world = FlowLenia.from_rule(
            LeniaCourse.rule(),
            size=(32, 32),
            init=density,
            parameters=strengths,
            seed=seed,
            transport=FlowTransport(boundary="wall", mixing="average"),
        )
        for y in range(32):
            if abs(y - gap) > 4:
                world.set_wall(17, y)
        world.set_resource(9, 16, 0.012)
        world.set_resource(13, 17, -0.006)
        world.schedule(FlowEvent(0, "inject", 5, 15, 0.1))
        world.schedule(FlowEvent(3, "drain", 12, 16, 0.2, channel=1))
        world.schedule(FlowEvent(5, "noise", 0, 0, 0.00002, seed=seed + 900))
        world.step()
        cases.append(FlowCourseCase(world, role, 26, 16))
    return FlowCourse(cases, steps=8, interaction=1, means=(0.1, 0.0, 0.2), widths=(0.08, 0.04))


if __name__ == "__main__":
    course = example()
    Path("custom.hcourse").write_bytes(course.write())
    result = course.train()
    Path("results.csv").write_text(result.to_csv(), encoding="utf-8", newline="\n")
    print(result.winner_index, result.training)
