"""Paired experiments using two ordinary Lenia worlds and one immutable start."""

from __future__ import annotations

import copy
import math

import numpy as np
from numpy.typing import ArrayLike

from heaton_life.lenia.asymptotic import AsymptoticLenia
from heaton_life.lenia.base import LeniaBase
from heaton_life.lenia.classic import ClassicLenia
from heaton_life.lenia.flow import FlowLenia
from heaton_life.lenia.measurements import LeniaSample, LeniaTracker
from heaton_life.lenia.rule import LeniaRule


def _changed(source: LeniaBase, rule: LeniaRule, theta: float | None) -> int:
    original = source.rule
    if original.channels != rule.channels or len(original.interactions) != len(rule.interactions):
        raise ValueError("a comparison requires the same channel and interaction counts")
    count = sum(
        1 for k in ("radius", "dt", "growth_id") if getattr(original, k) != getattr(rule, k)
    )
    keys = (
        "source",
        "destination",
        "radius_scale",
        "strength",
        "mu",
        "sigma",
        "weights",
        "kernel_id",
    )
    for a, b in zip(original.interactions, rule.interactions, strict=True):
        count += sum(1 for k in keys if getattr(a, k) != getattr(b, k))
    if theta is not None:
        if not isinstance(source, FlowLenia):
            raise ValueError("theta requires Flow Lenia")
        count += int(source.params.theta != theta)
    return count


class LeniaComparison:
    """Compare two independent runs anchored at the current generation.

    The alternative may change a single physical setting, including one
    ordered ring vector, or match the control exactly. Advance and reset both
    arms through this object. The original world is never edited.
    """

    def __init__(
        self,
        source: LeniaBase,
        rule: LeniaRule | None = None,
        *,
        theta: float | None = None,
        by_time: bool = False,
        threshold: float = 0.05,
        runaway: float = 0.8,
        channel: int = 0,
    ) -> None:
        if rule is None:
            rule = source.rule
        if not isinstance(rule, LeniaRule):
            raise TypeError("expected a LeniaRule")
        if _changed(source, rule, theta) > 1:
            raise ValueError("a comparison can change only one setting")
        control = copy.copy(source)
        alternative = copy.copy(control)
        alternative.reconfigure(rule, theta=theta)
        self._initialize(control, alternative, by_time, threshold, runaway, channel)

    @classmethod
    def from_candidate(
        cls, selected: LeniaBase, base_rule: LeniaRule, *, by_time: bool = False, channel: int = 0
    ) -> LeniaComparison:
        """Compare an entire candidate rule with its control on the selected start.

        A uses the original rule. B uses the selected rule, which can differ
        in multiple settings after a search. Both use the candidate's cells.
        The regular constructor continues to enforce single-setting edits.
        """
        control = copy.copy(selected)
        control.reconfigure(base_rule)
        pair = cls.__new__(cls)
        pair._initialize(control, copy.copy(selected), by_time, 0.05, 0.8, channel)
        return pair

    @classmethod
    def from_field(
        cls,
        field: ArrayLike,
        family_a: str,
        family_b: str,
        *,
        rule: LeniaRule | None = None,
        theta: float = 2.0,
        seed: int = 0,
        by_time: bool = False,
        threshold: float = 0.05,
        runaway: float = 0.8,
        channel: int = 0,
    ) -> LeniaComparison:
        """Compare families on one declared numeric test field, with no Zoo provenance.

        Use lenia-classic, lenia-asymptotic or lenia-flow. Both arms start at
        generation zero and use a common kernel, growth profile and dt.
        """
        initial = np.asarray(field, dtype=np.float64)
        if (
            initial.ndim not in (2, 3)
            or min(initial.shape[-2:]) < 5
            or (
                initial.ndim == 3
                and (rule is None or rule.channels != initial.shape[0] or rule.channels == 1)
            )
            or not np.all((0 <= initial) & (initial <= 1))
        ):
            raise ValueError(
                "the common field must match the channels, be at least 5 by 5 and in [0, 1]"
            )
        if type(seed) is not int or not 0 <= seed <= 0xFFFFFFFF:
            raise ValueError("invalid seed")
        size = (initial.shape[-1], initial.shape[-2])
        common = rule if rule is not None else LeniaRule(radius=min(13, (min(size) - 1) // 2))

        def create(family: str) -> LeniaBase:
            world: LeniaBase
            if family == "lenia-classic":
                return ClassicLenia.from_rule(common, size=size, init=initial, seed=seed)
            if family == "lenia-asymptotic":
                world = AsymptoticLenia(size=size, radius=common.radius, init=initial, seed=seed)
            elif family == "lenia-flow":
                world = FlowLenia(
                    size=size, radius=common.radius, init=initial, theta=theta, seed=seed
                )
            else:
                raise ValueError("unknown Lenia family")
            world.reconfigure(common)
            return world

        pair = cls.__new__(cls)
        pair._initialize(create(family_a), create(family_b), by_time, threshold, runaway, channel)
        return pair

    def _initialize(
        self,
        a: LeniaBase,
        b: LeniaBase,
        by_time: bool,
        threshold: float,
        runaway: float,
        channel: int,
    ) -> None:
        self.channel = channel
        self.by_time = by_time
        self._threshold = threshold
        self._runaway = runaway
        self.a, self.b = a, b
        self._flow_fields = (
            a.capture_fields() if isinstance(a, FlowLenia) and a.is_extended else None
        )
        self._flow_events = a.events if isinstance(a, FlowLenia) else ()
        self._initial = a.state.copy()
        self._initial.setflags(write=False)
        self._generation = a.generation
        self._seed = a.params.seed
        self._control = self._settings(a)
        self._alternative = self._settings(b)
        self.reset()

    @staticmethod
    def _settings(world: LeniaBase) -> tuple[LeniaRule, float | None]:
        return world.rule, world.params.theta if isinstance(world, FlowLenia) else None

    def _restore(
        self, world: LeniaBase, settings: tuple[LeniaRule, float | None]
    ) -> tuple[LeniaTracker, LeniaSample]:
        tracker = LeniaTracker(
            threshold=self._threshold, runaway=self._runaway, channel=self.channel
        )
        world.reconfigure(settings[0], theta=settings[1])
        if isinstance(world, FlowLenia) and self._flow_fields is not None:
            world.restore_frame(self._initial, self._generation, self._flow_fields)
            world.clear_events()
            for event in self._flow_events:
                world.schedule(event)
        world.set_start(self._initial, self._generation)
        world.reset(seed=self._seed)
        sample = tracker.observe(world)
        assert sample is not None
        return tracker, sample

    def reset(self) -> None:
        """Restore the two original rules, start fields and clocks. Restart both traces."""
        self._tracker_a, self.sample_a = self._restore(self.a, self._control)
        self._tracker_b, self.sample_b = self._restore(self.b, self._alternative)

    def step(self, n: int = 1, *, by_time: bool | None = None) -> None:
        """Advance A by n steps and B by count or to the first matching or later time.

        The actual times in sample_a.elapsed and sample_b.elapsed can differ
        when the increments differ. Neither arm interpolates a fractional step.
        """
        if type(n) is not int or not 0 <= n <= 2_147_483_647 - self.a.generation:
            raise ValueError("invalid step count")
        if n == 0:
            return
        if (
            self.a.generation != self.sample_a.generation
            or self.b.generation != self.sample_b.generation
            or self._settings(self.a) != self._control
            or self._settings(self.b) != self._alternative
        ):
            raise ValueError("an arm changed outside the comparison. Reset both before stepping")
        count = n
        align = self.by_time if by_time is None else by_time
        if align:
            target = (self.a.generation - self._generation + n) * self.a.params.dt
            dt = self.b.params.dt
            ratio = (target - min(1e-12, dt * 1e-6)) / dt
            if not math.isfinite(ratio):
                raise ValueError("comparison time exceeds the supported range")
            count = max(0, math.ceil(ratio) - (self.b.generation - self._generation))
            if count > 1_000_000:
                raise ValueError("time comparison requires more than one million B steps")
        if count > 2_147_483_647 - self.b.generation:
            raise ValueError("invalid step count")
        for _ in range(n):
            self.a.step()
            sample = self._tracker_a.observe(self.a)
            assert sample is not None
            self.sample_a = sample
        for _ in range(count):
            self.b.step()
            sample = self._tracker_b.observe(self.b)
            assert sample is not None
            self.sample_b = sample
