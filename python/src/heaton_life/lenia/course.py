"""Two-population Flow-Lenia obstacle course and bounded rule search.

The evaluator and every replay use ordinary Flow worlds. See spec/lenia-research.md.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from threading import Event

import numpy as np

from heaton_life.core.rng import Pcg32
from heaton_life.lenia.experiment import read_lenia_experiment, write_lenia_experiment
from heaton_life.lenia.flow import FlowLenia
from heaton_life.lenia.flow_course import FlowCourse
from heaton_life.lenia.rule import LeniaInteraction, LeniaRule
from heaton_life.lenia.scenario import FlowScenario, _check_cancel
from heaton_life.lenia.transport import FlowTransport


@dataclass(frozen=True)
class CourseCase:
    split: str
    seed: int
    gap: int


@dataclass(frozen=True)
class CourseTrial:
    rule: LeniaRule
    scores: tuple[float, ...]

    @property
    def mean(self) -> float:
        return sum(self.scores) / len(self.scores)


@dataclass(frozen=True)
class CourseResult:
    """The complete training record and evaluation on untouched layouts."""

    winner: CourseTrial
    candidates: tuple[CourseTrial, ...]
    held_out: tuple[float, ...]
    baseline: tuple[float, ...]

    def export(self, index: int = 3) -> bytes:
        """A generation-zero Flow experiment, including its obstacles and rule."""
        return write_lenia_experiment(LeniaCourse.create(self.winner.rule, index))


class LeniaCourse:
    """Learn two growth parameters on three layouts. The last four never select the rule."""

    size = 64
    steps = 32
    target = (50, 32)
    cases = (
        CourseCase("train", 11, 32),
        CourseCase("train", 23, 29),
        CourseCase("train", 37, 35),
        CourseCase("held out", 73, 27),
        CourseCase("held out", 89, 36),
        CourseCase("held out", 107, 31),
        CourseCase("stress", 131, 16),
    )
    means = (0.08, 0.10, 0.12, 0.16, 0.20, 0.30)
    widths = (0.04, 0.06, 0.08, 0.12)

    @staticmethod
    def rule(mu: float = 0.30, sigma: float = 0.08) -> LeniaRule:
        """The fixed baseline if called without arguments."""
        return LeniaRule.network(
            8,
            1.0,
            2,
            (
                LeniaInteraction(1, 0, mu=mu, sigma=sigma),
                LeniaInteraction(0, 1, mu=0.0, sigma=0.08),
            ),
        )

    @classmethod
    def _validate(cls, rule: LeniaRule) -> None:
        if not isinstance(rule, LeniaRule) or rule != cls.rule(rule.mu, rule.sigma):
            raise ValueError("expected the two-channel course rule with only mu and sigma varied")

    @classmethod
    @lru_cache(maxsize=1)
    def published(cls) -> LeniaRule:
        """Read the fitted rule from the portable experiment shared with .NET."""
        data = files("heaton_life.lenia").joinpath("data", "learned-course.hlenia").read_bytes()
        world = read_lenia_experiment(data)
        if not isinstance(world, FlowLenia):
            raise TypeError("expected a Flow-Lenia course")
        cls._validate(world.rule)
        return world.rule

    @classmethod
    def create(cls, rule: LeniaRule, index: int = 3) -> FlowLenia:
        """Build a fresh replay. Coordinates are x, y and arrays are [channel, y, x]."""
        cls._validate(rule)
        if type(index) is not int or not 0 <= index < len(cls.cases):
            raise ValueError("invalid course case")
        case = cls.cases[index]
        a = np.zeros((2, cls.size, cls.size), dtype=np.float64)
        rng = Pcg32(case.seed)
        for c, center in enumerate((22, 27)):
            for y in range(29, 36):
                for x in range(center - 3, center + 4):
                    if (x - center) ** 2 + (y - 32) ** 2 <= 9:
                        a[c, y, x] = (55 + rng.next_u32() % 11) / 100.0
        world = FlowLenia.from_rule(
            rule,
            size=(cls.size, cls.size),
            init=a,
            seed=case.seed,
            transport=FlowTransport(boundary="wall"),
        )
        for y in range(cls.size):
            if abs(y - case.gap) > 5:
                world.set_wall(32, y)
        world.set_start()
        return world

    @classmethod
    def score(cls, rule: LeniaRule, index: int, *, cancel: Event | None = None) -> float:
        """Mean distance gained toward the target in units of the board diagonal."""
        _check_cancel(cancel)
        return FlowScenario.run(
            cls.create(rule, index), cls.steps, *cls.target, cancel=cancel
        ).progress

    @classmethod
    def train(
        cls,
        *,
        candidates: Sequence[LeniaRule] | None = None,
        cancel: Event | None = None,
        progress: Callable[[int, int], None] | None = None,
    ) -> CourseResult:
        """Select by training mean, ties within 1e-12 favor the first candidate."""
        _check_cancel(cancel)
        course = FlowCourse.standard()
        if candidates is None:
            result = course.train(cancel=cancel, progress=progress)
        else:
            if not 1 <= len(candidates) <= 256:
                raise ValueError("provide 1 to 256 course candidates")
            choices = tuple(candidates)
            for rule in choices:
                cls._validate(rule)
            result = course._fit(choices, cancel, progress)
        # Adapt the shared trainer to the original progress-only result.
        trials = tuple(
            CourseTrial(rule, tuple(score.progress for score in scores))
            for rule, scores in zip(result.rules, result.selection, strict=True)
        )
        held = [i for i, c in enumerate(course.cases) if c.split == "held out"]
        return CourseResult(
            trials[result.winner_index],
            trials,
            tuple(result.fitted[i].progress for i in held),
            tuple(result.baseline[i].progress for i in held),
        )
