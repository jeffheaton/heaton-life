"""Train and evaluate a common rule on detached Flow worlds. See spec/lenia-custom-course.md."""

from __future__ import annotations

import csv
import hashlib
import io
import math
import struct
from collections.abc import Callable, Sequence
from dataclasses import InitVar, dataclass, field
from threading import Event

import numpy as np

from heaton_life.lenia.experiment import read_lenia_experiment, write_lenia_experiment
from heaton_life.lenia.flow import FlowLenia
from heaton_life.lenia.rule import LeniaRule, _finite
from heaton_life.lenia.scenario import FlowScenario, FlowScore, _check_cancel
from heaton_life.lenia.transport import _index

MAX_COURSE_BYTES = 64 << 20
_LAYOUT_BYTES = 96 << 20
_MAGIC = b"HCOURSE1"
_HEADER = struct.Struct("<8s6i")
_CASE = struct.Struct("<4i")
_SPLITS = ("train", "held out", "stress")
_OBJECTIVES = ("progress", "robustness", "recovery")


def _decode(data: bytes) -> FlowLenia:
    world = read_lenia_experiment(data, memory_bytes=_LAYOUT_BYTES)
    if not isinstance(world, FlowLenia) or not world.is_extended or not world.matches_start:
        raise ValueError("expected an extended Flow experiment at its reset point")
    return world


@dataclass(frozen=True, slots=True)
class FlowCourseCase:
    """One captured start, its role in the course and a target in world coordinates."""

    world: InitVar[FlowLenia]
    split: str
    target_x: int
    target_y: int
    experiment: bytes = field(init=False, repr=False)
    width: int = field(init=False)
    height: int = field(init=False)
    generation: int = field(init=False)
    rule: LeniaRule = field(init=False)
    _density_hash: bytes = field(init=False, repr=False, compare=False)

    def __post_init__(self, world: FlowLenia) -> None:
        if not isinstance(world, FlowLenia) or not world.is_extended:
            raise ValueError("a course requires extended Flow worlds")
        if self.split not in _SPLITS:
            raise ValueError("expected train, held out or stress")
        w, h = world.params.width, world.params.height
        _index(self.target_x, w, "target x")
        _index(self.target_y, h, "target y")
        if world.transport.estimate_bytes(world.rule, (w, h)) > _LAYOUT_BYTES:
            raise ValueError("course layout exceeds the 96 MiB workspace limit")
        object.__setattr__(self, "width", w)
        object.__setattr__(self, "height", h)
        object.__setattr__(self, "generation", world.generation)
        object.__setattr__(self, "rule", world.rule)
        object.__setattr__(self, "experiment", write_lenia_experiment(world.fork()))
        # Normalize signed zeros. Equal densities still require a full environment comparison.
        digest = hashlib.sha256((world.state + 0.0).tobytes()).digest()
        object.__setattr__(self, "_density_hash", digest)

    def create(self) -> FlowLenia:
        """Reopen a private copy at the captured generation."""
        return _decode(self.experiment)

    def _open(self, rule: LeniaRule) -> FlowLenia:
        world = self.create()
        if world.rule != rule:
            world.reconfigure(rule)
        return world


def _counts(m: int, s: int, n: int) -> None:
    if not (2 <= n <= 32 and m > 0 and s > 0 and m * s <= 256):
        raise ValueError("choose 2 to 32 layouts and 1 to 256 parameter pairs")


@dataclass(frozen=True, slots=True, init=False)
class FlowCourse:
    """A portable growth-parameter grid, training split and independent test layouts."""

    cases: tuple[FlowCourseCase, ...]
    steps: int
    interaction: int
    objective: str
    means: tuple[float, ...]
    widths: tuple[float, ...]

    def __init__(
        self,
        cases: Sequence[FlowCourseCase],
        steps: int = 32,
        interaction: int = 0,
        objective: str = "progress",
        means: Sequence[float] | None = None,
        widths: Sequence[float] | None = None,
    ) -> None:
        from heaton_life.lenia.course import LeniaCourse

        if means is None:
            means = LeniaCourse.means
        if widths is None:
            widths = LeniaCourse.widths
        _counts(len(means), len(widths), len(cases))
        if type(steps) is not int or not 1 <= steps <= 4096:
            raise ValueError("choose a horizon from 1 to 4096")
        if objective not in _OBJECTIVES:
            raise ValueError("expected progress, robustness or recovery")
        object.__setattr__(self, "cases", tuple(cases))
        object.__setattr__(self, "means", tuple(_finite(v, "mu") for v in means))
        object.__setattr__(self, "widths", tuple(_finite(v, "sigma") for v in widths))
        if min(self.widths) <= 0:
            raise ValueError("sigma must be positive")
        if not all(isinstance(c, FlowCourseCase) for c in self.cases):
            raise ValueError("expected Flow course layouts")
        if not {"train", "held out"}.issubset(c.split for c in self.cases):
            raise ValueError("include both training and held-out layouts")
        _index(interaction, len(self.rule.interactions), "interaction")
        object.__setattr__(self, "steps", steps)
        object.__setattr__(self, "interaction", interaction)
        object.__setattr__(self, "objective", objective)
        length = _HEADER.size + 32 + 8 * (len(means) + len(widths))
        by_density: dict[bytes, list[FlowCourseCase]] = {}
        for case in self.cases:
            length += _CASE.size + len(case.experiment)
            if length > MAX_COURSE_BYTES:
                raise ValueError("course exceeds 64 MiB")
            if case.rule != self.rule:
                raise ValueError("all course layouts must use the same rule")
            if case.generation + steps > 2**31 - 1:
                raise ValueError("course would overflow the generation clock")
            similar = by_density.setdefault(case._density_hash, [])
            if similar:
                current = case.create()
                for previous in similar:
                    old = previous.create()
                    if old.same_environment(current) and np.array_equal(old.state, current.state):
                        raise ValueError("duplicate course start, choose an independent layout")
            similar.append(case)

    @classmethod
    def standard(cls) -> FlowCourse:
        """The original two-channel demonstration with all seven seeded layouts."""
        from heaton_life.lenia.course import LeniaCourse

        rule = LeniaCourse.rule()
        return cls(
            tuple(
                FlowCourseCase(LeniaCourse.create(rule, i), case.split, *LeniaCourse.target)
                for i, case in enumerate(LeniaCourse.cases)
            ),
            steps=LeniaCourse.steps,
        )

    @property
    def rule(self) -> LeniaRule:
        return self.cases[0].rule

    @property
    def candidate_count(self) -> int:
        return len(self.means) * len(self.widths)

    @property
    def first_held_out(self) -> int:
        return next(i for i, c in enumerate(self.cases) if c.split == "held out")

    @property
    def trial_count(self) -> int:
        return self.candidate_count * sum(c.split == "train" for c in self.cases) + 2 * len(
            self.cases
        )

    def write(self) -> bytes:
        """Write the input recipe, including the exact reset fields and pending events."""
        out = io.BytesIO()
        out.write(
            _HEADER.pack(
                _MAGIC,
                self.steps,
                self.interaction,
                _OBJECTIVES.index(self.objective),
                len(self.means),
                len(self.widths),
                len(self.cases),
            )
        )
        for axis in (self.means, self.widths):
            out.write(struct.pack(f"<{len(axis)}d", *axis))
        for case in self.cases:
            out.write(
                _CASE.pack(
                    _SPLITS.index(case.split), case.target_x, case.target_y, len(case.experiment)
                )
            )
            out.write(case.experiment)
        checksum = hashlib.sha256(out.getbuffer()).digest()
        out.write(checksum)
        return out.getvalue()

    @classmethod
    def read(cls, data: bytes) -> FlowCourse:
        """Verify the checksums, fields, budgets, rules and split before use."""
        if not isinstance(data, bytes) or not _HEADER.size + 32 <= len(data) <= MAX_COURSE_BYTES:
            raise ValueError("invalid course size")
        end = len(data) - 32
        if hashlib.sha256(memoryview(data)[:end]).digest() != data[end:]:
            raise ValueError("invalid course checksum")
        magic, steps, interaction, objective, m, s, n = _HEADER.unpack_from(data)
        if magic != _MAGIC:
            raise ValueError("expected HCOURSE1")
        _index(objective, len(_OBJECTIVES), "course objective")
        _counts(m, s, n)
        pos = _HEADER.size

        def take(length: int) -> bytes:
            nonlocal pos
            if length <= 0 or pos + length > end:
                raise ValueError("invalid course field length")
            pos += length
            return data[pos - length : pos]

        means = struct.unpack(f"<{m}d", take(8 * m))
        widths = struct.unpack(f"<{s}d", take(8 * s))
        cases = []
        for _ in range(n):
            split, x, y, size = _CASE.unpack(take(_CASE.size))
            _index(split, len(_SPLITS), "split")
            raw = take(size)
            case = FlowCourseCase(_decode(raw), _SPLITS[split], x, y)
            # Preserve producer-specific JSON spelling in the embedded experiment.
            object.__setattr__(case, "experiment", raw)
            cases.append(case)
        if pos != end:
            raise ValueError("trailing data in course")
        return cls(cases, steps, interaction, _OBJECTIVES[objective], means, widths)

    def train(
        self, *, cancel: Event | None = None, progress: Callable[[int, int], None] | None = None
    ) -> FlowCourseResult:
        """Select on training layouts only and compare the winner against the original rule."""
        edge = self.rule.interactions[self.interaction]
        rules = tuple(
            self.rule.with_interaction(self.interaction, edge.replace(mu=m, sigma=s))
            for m in self.means
            for s in self.widths
        )
        return self._fit(rules, cancel, progress)

    def _fit(
        self,
        rules: tuple[LeniaRule, ...],
        cancel: Event | None,
        progress: Callable[[int, int], None] | None,
    ) -> FlowCourseResult:
        def evaluate(case: FlowCourseCase, rule: LeniaRule) -> FlowScore:
            _check_cancel(cancel)
            score = FlowScenario.run(
                case._open(rule), self.steps, case.target_x, case.target_y, cancel=cancel
            )
            if not all(math.isfinite(v) for v in _metrics(score)):
                raise ValueError("non-finite course result")
            return score

        selection = []
        means = []
        best = 0
        for i, rule in enumerate(rules):
            scores = tuple(evaluate(c, rule) for c in self.cases if c.split == "train")
            selection.append(scores)
            means.append(sum(_objective(s, self.objective) for s in scores) / len(scores))
            if means[i] > means[best] + 1e-12:
                best = i
            if progress is not None:
                progress(i + 1, len(rules))
        # No held-out or stress trial is run before the winning index is frozen.
        baseline = []
        fitted = []
        for case in self.cases:
            baseline.append(evaluate(case, self.rule))
            fitted.append(evaluate(case, rules[best]))
        _check_cancel(cancel)
        return FlowCourseResult(
            self, best, tuple(means), tuple(baseline), tuple(fitted), rules, tuple(selection)
        )


def _objective(score: FlowScore, objective: str) -> float:
    return float(getattr(score, objective))


def _metrics(score: FlowScore) -> tuple[float, ...]:
    return (
        score.robustness,
        score.recovery,
        score.progress,
        score.mass,
        score.injected,
        score.removed,
        score.residual,
    )


@dataclass(frozen=True, slots=True)
class FlowCourseResult:
    """Complete selection results and paired scores in original layout order."""

    course: FlowCourse
    winner_index: int
    training: tuple[float, ...]
    baseline: tuple[FlowScore, ...]
    fitted: tuple[FlowScore, ...]
    rules: tuple[LeniaRule, ...]
    selection: tuple[tuple[FlowScore, ...], ...]

    @property
    def winner(self) -> LeniaRule:
        return self.rules[self.winner_index]

    def create(self, index: int, fitted: bool = True) -> FlowLenia:
        _index(index, len(self.course.cases), "course layout")
        return self.course.cases[index]._open(self.winner if fitted else self.course.rule)

    def export(self, index: int) -> bytes:
        return write_lenia_experiment(self.create(index))

    def to_csv(self) -> str:
        stream = io.StringIO()
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            [
                "version",
                "phase",
                "candidate",
                "case",
                "split",
                "objective",
                "steps",
                "interaction",
                "mu",
                "sigma",
                "target_x",
                "target_y",
                "generation",
                "score",
                "robustness",
                "recovery",
                "progress",
                "mass",
                "injected",
                "removed",
                "residual",
            ]
        )
        course = self.course

        def row(phase: str, candidate: int, index: int, score: FlowScore) -> None:
            edge = (course.rule if candidate == -1 else self.rules[candidate]).interactions[
                course.interaction
            ]
            case = course.cases[index]
            writer.writerow(
                (
                    1,
                    phase,
                    candidate,
                    index,
                    case.split,
                    course.objective,
                    course.steps,
                    course.interaction,
                    edge.mu,
                    edge.sigma,
                    case.target_x,
                    case.target_y,
                    case.generation,
                    _objective(score, course.objective),
                    *_metrics(score),
                )
            )

        train = [i for i, case in enumerate(course.cases) if case.split == "train"]
        for candidate, scores in enumerate(self.selection):
            for index, score in zip(train, scores, strict=True):
                row("selection", candidate, index, score)
        for index, score in enumerate(self.fitted):
            row("baseline", -1, index, self.baseline[index])
            row("winner", self.winner_index, index, score)
        return stream.getvalue()
