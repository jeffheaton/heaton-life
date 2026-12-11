"""Batch execution of the same world and replay format as interactive play."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

if TYPE_CHECKING:
    from .simulator import PlanetsSession


def write_json(path: Path, value: object) -> None:
    """Publish a single complete file even when an experiment is interrupted."""
    staging = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        staging.write_text(
            json.dumps(value, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8"
        )
        staging.replace(path)
    finally:
        staging.unlink(missing_ok=True)


def summary(session: PlanetsSession) -> dict:
    """Describe one world, including whole animals and every biological group."""
    state = session.snapshot()
    return {
        "model": session.replay_model,
        "seed": session.seed,
        "actual_year": state.age_years,
        "animal_population": state.animal_population,
        "intelligent_population": state.intelligent_population,
        "current_level": state.current_level,
        "peak_level": state.peak_level,
        "working_digital_links": state.working_digital_links,
        "settlements": len(state.settlements),
        "impact_count": state.impact_count,
        "groups": [asdict(group) for group in state.groups],
        "populations": [asdict(row) for row in state.populations],
    }


def run_job(session: PlanetsSession, until: int, out: str | Path) -> dict:
    """Advance to an absolute planet age and publish a reopenable checkpoint."""
    from .simulator import PlanetsSession

    if not isinstance(session, PlanetsSession):
        raise TypeError("run_job expects a PlanetsSession.")
    output = Path(out)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise FileExistsError(f"Output directory must be empty: {output}")
    session.advance_to(until)
    report = summary(session)
    session.save(output / "checkpoint.json")
    write_json(output / "manifest.json", report)
    return report
