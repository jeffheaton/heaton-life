"""Controlled environmental trials and held-out evaluation for Flow-Lenia."""

from __future__ import annotations

from concurrent.futures import CancelledError
from dataclasses import dataclass
from math import hypot
from threading import Event

import numpy as np

from heaton_life.lenia.flow import FlowLenia
from heaton_life.lenia.transport import _index


@dataclass(frozen=True)
class FlowScore:
    """Similarity to the control over time and at the end, target progress and mass ledger."""

    robustness: float
    recovery: float
    progress: float
    mass: float
    injected: float
    removed: float
    residual: float


@dataclass(frozen=True)
class FlowSearchResult:
    """The winning diffusion, mean scores and a fresh copy of the selected world."""

    diffusion: float
    training: float
    held_out: float
    world: FlowLenia


def _check_cancel(cancel: Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise CancelledError


class FlowScenario:
    """Run reproducible comparisons on copies. Caller state and its reset point are preserved."""

    @staticmethod
    def run(
        source: FlowLenia,
        steps: int,
        target_x: int,
        target_y: int,
        layout: str = "open",
        *,
        cancel: Event | None = None,
    ) -> FlowScore:
        """Compare the scheduled experiment to its undisturbed control."""
        return FlowScenario._run(source, steps, target_x, target_y, (layout,), cancel)[0]

    @staticmethod
    def _run(
        source: FlowLenia,
        steps: int,
        target_x: int,
        target_y: int,
        layouts: tuple[str, ...],
        cancel: Event | None,
    ) -> tuple[FlowScore, ...]:
        """Use one common control for layouts with the same diffusion and start."""
        _check_cancel(cancel)
        if not isinstance(source, FlowLenia) or not source.is_extended:
            raise ValueError("a scenario requires extended Flow")
        if type(steps) is not int or not 1 <= steps <= min(100000, 2**31 - 1 - source.generation):
            raise ValueError("choose a valid horizon in 1..100000")
        h, w = source.state.shape[-2:]
        _index(target_x, w, "target x")
        _index(target_y, h, "target y")
        gaps = {"upper": h // 4, "lower": 3 * h // 4, "center": h // 2}
        if any(layout != "open" and layout not in gaps for layout in layouts):
            raise ValueError("unknown obstacle layout")
        control = source.fork()
        control.clear_events()
        trials = []
        for layout in layouts:
            _check_cancel(cancel)
            trial = source.fork()
            if layout != "open":
                for i in range(h):
                    if abs(i - gaps[layout]) > h // 8:
                        trial.set_wall(w // 2, i)
            trials.append(trial)
        x = np.abs(np.arange(w) - target_x)
        y = np.abs(np.arange(h) - target_y)
        if source.transport.boundary == "torus":
            x = np.minimum(x, w - x)
            y = np.minimum(y, h - y)
        distance = np.hypot(y[:, None], x)
        scale = hypot(w, h)

        def mean_distance(world: FlowLenia) -> float:
            mass = world.mass
            return float((world.state * distance).sum()) / mass if mass > 0 else scale

        robustness = [0.0] * len(trials)
        similarity = [0.0] * len(trials)
        difference = np.empty_like(control.state)
        for _ in range(steps):
            _check_cancel(cancel)
            control.step()
            mass = control.mass
            for i, trial in enumerate(trials):
                _check_cancel(cancel)
                trial.step()
                total = mass + trial.mass
                np.subtract(control.state, trial.state, out=difference)
                np.abs(difference, out=difference)
                similarity[i] = 1 - float(difference.sum()) / total if total > 0 else 0.0
                robustness[i] += similarity[i]
        _check_cancel(cancel)
        baseline = mean_distance(source)
        scores = []
        for i, trial in enumerate(trials):
            progress = (baseline - mean_distance(trial)) / scale
            injected = trial.injected - source.injected
            removed = trial.removed - source.removed
            scores.append(
                FlowScore(
                    robustness[i] / steps,
                    similarity[i],
                    progress,
                    trial.mass,
                    injected,
                    removed,
                    trial.mass - source.mass - injected + removed,
                )
            )
        return tuple(scores)

    @classmethod
    def search(
        cls,
        source: FlowLenia,
        steps: int,
        target_x: int,
        target_y: int,
        objective: str,
        *,
        cancel: Event | None = None,
    ) -> FlowSearchResult:
        """Rank on open and upper, then evaluate only the winner on lower and center."""
        if objective not in ("robustness", "recovery", "progress"):
            raise ValueError("expected robustness, recovery or progress")
        if not isinstance(source, FlowLenia) or not source.is_extended:
            raise ValueError("a scenario requires extended Flow")

        size = source.params.width, source.params.height
        # Source, winner, candidate, control and at most two treatments.
        share = 6 * source.transport.estimate_bytes(source.rule, size) <= 512 * 1024**2

        def evaluate(world: FlowLenia, layouts: tuple[str, str]) -> float:
            groups = (layouts,) if share else ((layouts[0],), (layouts[1],))
            scores = (
                score
                for group in groups
                for score in cls._run(world, steps, target_x, target_y, group, cancel)
            )
            return sum(float(getattr(score, objective)) for score in scores) / 2

        best = -float("inf")
        winner = None
        for diffusion in (0.5, 1.0, 1.5):
            _check_cancel(cancel)
            candidate = source.fork(diffusion)
            score = evaluate(candidate, ("open", "upper"))
            if score > best + 1e-12:
                best = score
                winner = candidate
        assert winner is not None
        held_out = evaluate(winner, ("lower", "center"))
        return FlowSearchResult(winner.transport.diffusion, best, held_out, winner)
