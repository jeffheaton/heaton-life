"""Worker-owned, bounded history for a Lenia world with one independent reset point."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from heaton_life.lenia import ClassicLenia, FlowEvent, FlowFields, FlowLenia, LeniaBase, LeniaParams
from heaton_life.playground.registry import reconfigure_lenia


@dataclass(frozen=True, eq=False)
class Frame:
    sequence: int
    generation: int
    params: LeniaParams
    cells: NDArray[np.float64]
    fields: FlowFields | None = None
    events: tuple[FlowEvent, ...] = ()


class LeniaHistory:
    """One frame per completed batch, not per display refresh.

    Undo points reference the frame before an edit, so playing for another hundred
    batches doesn't lose its exact state. The two stacks and the rolling timeline
    have separate limits. A new seed, open, resize or Set start begins a new history.
    """

    def __init__(self, world: LeniaBase) -> None:
        self.world = world
        # Resolving a portable source may read the catalog. Do it once, never per frame.
        self.original = world.source if isinstance(world, ClassicLenia) else None
        size = world.state.nbytes
        if isinstance(world, FlowLenia) and world.is_extended:
            size += world.walls.nbytes + world.resources.nbytes
            if world.parameters is not None:
                size += world.parameters.nbytes
        edits = min(32, max(1, 32 * 1024**2 // size))
        self.undo: deque[Frame] = deque(maxlen=edits)
        self.redo: deque[Frame] = deque(maxlen=edits)
        self.frames: deque[Frame] = deque(maxlen=min(240, max(2, 64 * 1024**2 // size)))
        self._next = 0
        self._cursor = -1
        self._append()

    @property
    def position(self) -> tuple[int, int, bool, bool]:
        # A scrub is a preview. Editing it commits a branch and drops the future.
        return (
            self._cursor,
            len(self.frames),
            bool(self.undo) and self.at_end,
            bool(self.redo) and self.at_end,
        )

    @property
    def at_end(self) -> bool:
        return self._cursor == len(self.frames) - 1

    @property
    def current(self) -> Frame:
        return self.frames[self._cursor]

    def _append(self, *, rule_only: bool = False) -> None:
        world = self.world
        # Params are immutable, so ordinary steps can share the revision.
        params = world.params
        if self.frames and self.current.params is not params:
            for frame in reversed(self.frames):
                if params == frame.params and params.to_dict() == frame.params.to_dict():
                    params = frame.params
                    break
        cells = self.current.cells if rule_only else world.state.copy()
        cells.setflags(write=False)
        frame = Frame(self._next, world.generation, params, cells)
        if isinstance(world, FlowLenia) and world.is_extended:
            frame = Frame(
                self._next, world.generation, params, cells, world.capture_fields(), world.events
            )
        self.frames.append(frame)
        self._next += 1
        self._cursor = len(self.frames) - 1

    def record(self, *, edit: bool = False, rule_only: bool = False) -> None:
        if not self.at_end:
            while len(self.frames) > self._cursor + 1:
                self.frames.pop()
            while self.undo and self.undo[-1].sequence >= self.current.sequence:
                self.undo.pop()
        self.redo.clear()
        if edit:
            self.undo.append(self.current)
        self._append(rule_only=rule_only)

    def _restore(self, frame: Frame) -> None:
        if isinstance(self.world, FlowLenia) and frame.fields is not None:
            self.world.restore_frame(frame.cells, frame.generation, frame.fields)
            self.world.clear_events()
            for event in frame.events:
                self.world.schedule(event)
            return
        reconfigure_lenia(self.world, frame.params)
        self.world.set_state(frame.cells, frame.generation, keep_start=True)

    def seek(self, index: int) -> None:
        if 0 <= index < len(self.frames) and index != self._cursor:
            self._restore(self.frames[index])
            self._cursor = index

    def revert(self, *, redo: bool) -> None:
        source, target = (self.redo, self.undo) if redo else (self.undo, self.redo)
        if self.at_end and source:
            self._restore(source[-1])
            target.append(self.current)
            source.pop()
            self._append()
