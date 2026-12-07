"""Play the same native Planets sessions used by the Unity Worlds screen."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .simulator.console import play as play_session
from .simulator.session import PlanetsSession


def play(
    directory: str | Path | None = None,
    starter: str | None = None,
    checkpoint: str | Path | None = None,
    *,
    initial_world: PlanetsSession | None = None,
    read: Callable[[str], str] = input,
    say: Callable[[str], None] = print,
) -> None:
    if initial_world is not None and not isinstance(initial_world, PlanetsSession):
        raise TypeError("play expects a PlanetsSession.")
    if sum(x is not None for x in (starter, checkpoint, initial_world)) > 1:
        raise ValueError("Choose one starting world or checkpoint.")
    play_session(directory, starter, checkpoint, initial_world, read, say)
