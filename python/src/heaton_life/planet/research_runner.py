"""Archived bounded experiments and observations for the numbered research models."""

from __future__ import annotations

import hashlib
import json
import math
import platform
import time
from dataclasses import asdict
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Any, TextIO, cast

from .dynamics import (
    Biosphere,
    ConnectedBiosphere,
    ContributingLineage,
    FeedingLineage,
    ModeledSpecies,
    ObservedBiosphere,
    SpeciesBiosphere,
)
from .engine import (
    CULTURE_MODELS,
    DISPERSAL_MODELS,
    ECOLOGY_MODELS,
    FEEDING_MODELS,
    LEGACY_MODEL,
    MAX_YEAR,
    MODEL,
    NUTRITION_MODELS,
    PRACTICE_MODELS,
    SCHEMA,
    SPECIES_MODELS,
    SPHERE_MODELS,
    TERRAIN_MODELS,
    Engine,
    integer_in,
)
from .physics import Environment, neighbors
from .runner import write_json
from .summation import ordered_sum

TRANSITIONS = {
    "biosphere_established",
    "biosphere_lost",
    "civilization_established",
    "civilization_lost",
    "consumers_established",
    "consumers_lost",
    "moon_captured",
    "moon_disrupted",
    "moon_escaped",
    "species_intelligent",
    "society_founded",
    "society_advanced",
    "society_collapsed",
}


def load_checkpoint(path: str | Path) -> Engine:
    """Restore a portable checkpoint, optionally stored as gzip-compressed JSON."""
    from .checkpoints import load_research_world

    return load_research_world(path)


def inspect_cell(engine: Engine, cell: int) -> dict[str, Any]:
    """Report the builders of surviving material and the adjacent sources of copied knowledge."""
    cfg = engine.config
    integer_in(cell, 0, cfg.bands * cfg.sectors - 1, "cell")
    bio = engine.biosphere
    result: dict[str, Any] = {
        "cell": cell,
        "rock": bio.rock[cell],
        "resource": bio.resource[cell],
        "standing_built": bio.infrastructure[cell],
        "buried_built": bio.trace[cell],
        "knowledge": bio.knowledge[cell],
    }
    if engine.model not in CULTURE_MODELS:
        return result
    builders = []
    for lineage in cast(list[ContributingLineage], bio.lineages):
        standing, buried = lineage.standing_built[cell], lineage.buried_built[cell]
        if standing > 0 or buried > 0:
            builders.append(
                {
                    "lineage_id": lineage.id,
                    "parent_id": lineage.parent_id,
                    "extinct": lineage.extinct,
                    "biomass": lineage.biomass[cell],
                    "mobility": lineage.mobility,
                    "learning": lineage.learning,
                    "standing_built": standing,
                    "buried_built": buried,
                }
            )
    builders.sort(key=lambda entry: -(entry["standing_built"] + entry["buried_built"]))
    row = cell // cfg.sectors
    directions = [(0, "west"), (1, "east")]
    if row > 0:
        directions.append((2, "south"))
    if row + 1 < cfg.bands:
        directions.append((3, "north"))
    incoming = [
        {
            "source_cell": source,
            "direction": direction,
            "copied": cast(ConnectedBiosphere, bio).knowledge_received[4 * cell + slot],
        }
        for source, (slot, direction) in zip(neighbors(cfg, cell), directions)
    ]
    result.update(builders=builders, incoming_knowledge=incoming)
    if engine.model in FEEDING_MODELS:
        observed = cast(ObservedBiosphere, bio)
        result["communication_works"] = observed.communication_works[cell]
        result["processing_works"] = bio.infrastructure[cell] - observed.communication_works[cell]
        feeding = []
        for feeder in cast(list[FeedingLineage], bio.lineages):
            primary = feeder.primary_intake[cell]
            grazing = feeder.grazing_intake[cell]
            if primary + grazing > 0 or feeder.biomass[cell] > 0:
                feeding.append(
                    {
                        "lineage_id": feeder.id,
                        "extinct": feeder.extinct,
                        "trophic": feeder.trophic,
                        "primary_intake": primary,
                        "grazing_intake": grazing,
                        "realized_grazing_share": grazing / (primary + grazing)
                        if primary + grazing
                        else 0.0,
                    }
                )
        result["feeding"] = feeding
    if isinstance(bio, SpeciesBiosphere):
        result["species"] = [
            {
                "id": lin.id,
                "name": lin.species.name,
                "group": lin.species.group,
                "biomass": lin.biomass[cell],
                "population": lin.species.population[cell]
                if lin.species.population is not None
                else None,
                "intelligent": lin.species.intelligent_year >= 0,
            }
            for lin in cast(list[ModeledSpecies], bio.lineages)
            if not lin.extinct
            and (
                lin.biomass[cell] > 0
                or (lin.species.population is not None and lin.species.population[cell] > 0)
            )
        ]
        result["civilizations"] = [
            {
                "id": civ.id,
                "name": civ.name,
                "stage": civ.stage,
                "founder_species": civ.founder_species,
                "standing_built": civ.standing[cell],
                "buried_built": civ.buried[cell],
            }
            for civ in bio.civilizations
            if cell in civ.territory or civ.standing[cell] > 0 or civ.buried[cell] > 0
        ]
    return result


@lru_cache
def model_hash() -> str:
    digest = hashlib.sha256()
    for name in (
        "engine.py",
        "dynamics.py",
        "demography.py",
        "city_nutrition.py",
        "city_food.py",
        "societies.py",
        "species.py",
        "physics.py",
        "random.py",
        "spatial.py",
        "player_actions.py",
    ):
        path = files(__package__).joinpath(name)
        digest.update(name.encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def _line(file: TextIO, record: object) -> None:
    file.write(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n")
    file.flush()


def _region_measures(
    bio: Biosphere, env: Environment
) -> tuple[tuple[str, str, float, list[float]], ...]:
    """Sample physical quantities used to recognize geographic transitions."""
    living = [lineage for lineage in bio.lineages if not lineage.extinct]
    occupancy = [ordered_sum(l.biomass[i] for l in living) for i in range(len(bio.resource))]
    frozen = [f if d > 0 else 0.0 for f, d in zip(env.ice_fraction, env.water_depth_km)]
    # A site qualifies only when all three published construction tests pass.
    construction = [
        min(k / 0.15, w / 0.015, f / 0.003)
        for k, w, f in zip(bio.knowledge, bio.infrastructure, bio.construction_flux)
    ]
    return (
        ("occupancy", "R05/R06", 0.001, occupancy),
        ("ice_cover", "R02", 0.5, frozen),
        ("supported_construction", "R07", 1.0, construction),
    )


def run_job(
    engine: Engine,
    until: int,
    out: str | Path,
    *,
    sample_years: int = 5_000_000,
    max_steps: int = 100_000,
    seconds: float = 30.0,
    stop_event: str | None = None,
) -> dict[str, Any]:
    integer_in(until, engine.age_years, MAX_YEAR, "until")
    integer_in(sample_years, 1, MAX_YEAR, "sample_years")
    integer_in(max_steps, 0, (1 << 63) - 1, "max_steps")
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("seconds must be positive and finite")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise FileExistsError(f"output directory must be empty: {out}")
    checkpoints = out / "checkpoints"
    checkpoints.mkdir()
    spec_root = files(__package__).joinpath("data", "rules")
    specs = ["engine.md", "physics.md", "rules.md"]
    if engine.model != LEGACY_MODEL:
        specs.append("spatial-refinement.md")
    if engine.model in CULTURE_MODELS:
        specs.append("model-0.3.md")
    if engine.model in FEEDING_MODELS:
        specs.append("model-0.4.md")
    if engine.model in TERRAIN_MODELS:
        specs.append("model-0.5.md")
    if engine.model in DISPERSAL_MODELS:
        specs.append("model-0.6.md")
    if engine.model in SPHERE_MODELS:
        specs.append("model-0.7.md")
    if engine.model in SPECIES_MODELS:
        specs.append("model-0.8.md")
    if engine.model in NUTRITION_MODELS:
        specs.append("model-0.9.md")
    if engine.carbon_cycle_enabled:
        specs.append("model-0.10.md")
    if engine.model in ECOLOGY_MODELS:
        specs.append("model-0.11.md")
    if engine.model in PRACTICE_MODELS:
        specs.append("model-0.12.md")
    if engine.model == MODEL:
        specs.append("model-0.13.md")
    policy = (
        f"Model {engine.model}, {engine.config.bands} × {engine.config.sectors} grid, "
        f"{engine.spatial_policy} event locations, living lineage cap {engine.lineage_cap} "
        "(0 allows every eligible candidate).\n"
    )
    definition = "\n\n".join(
        [policy] + [spec_root.joinpath(name).read_text(encoding="utf-8") for name in specs]
    )
    (out / "model.md").write_text(definition, encoding="utf-8")
    started = time.monotonic()
    start_age, start_steps = engine.age_years, engine.steps
    deadline = started + seconds
    last_saved = None
    event_index = 0
    error = None
    interrupted = False
    previous_regions = None
    previous_sample = None

    def stop() -> str | None:
        if interrupted:
            return "user_canceled"
        return "wall_budget" if time.monotonic() >= deadline else None

    with (
        (out / "metrics.jsonl").open("w", encoding="utf-8") as metrics_file,
        (out / "events.jsonl").open("w", encoding="utf-8") as event_file,
        (out / "regions.jsonl").open("w", encoding="utf-8") as region_file,
    ):

        def save() -> None:
            nonlocal last_saved
            path = checkpoints / f"{engine.age_years}.json"
            snapshot = engine.snapshot()
            # A transition can trigger a save between regular balance observations.
            # Only promote a checkpoint after the reader has accepted its invariants.
            Engine.restore(snapshot)
            write_json(path, snapshot)
            last_saved = path

        def observe() -> None:
            nonlocal previous_regions, previous_sample
            m: dict[str, Any] = engine.metrics()
            if abs(m["material_error"]) > 1e-9 or not all(map(math.isfinite, m.values())):
                raise ArithmeticError("material balance or finite-state check failed")
            m["runtime_seconds"] = time.monotonic() - started
            bio = engine.biosphere
            m["lineage_biomass"] = {
                str(l.id): ordered_sum(l.biomass) / len(bio.resource)
                for l in bio.lineages
                if not l.extinct
            }
            env = engine.environment
            count = len(bio.resource)
            m["water_depth_mean_km"] = ordered_sum(env.water_depth_km) / count
            m["ice_depth_mean_km"] = (
                ordered_sum(f * d for f, d in zip(env.ice_fraction, env.water_depth_km)) / count
            )
            m["vapor_depth_mean_km"] = (
                ordered_sum(f * d for f, d in zip(env.vapor_fraction, env.water_depth_km)) / count
            )
            m["active_moons"] = [asdict(moon) for moon in env.moons]
            _line(metrics_file, m)
            regions = _region_measures(bio, env)
            if previous_regions is not None:
                for old, (measure, rule, threshold, values) in zip(previous_regions, regions):
                    for cell, (before, after) in enumerate(zip(old[3], values)):
                        if (before >= threshold) != (after >= threshold):
                            _line(
                                region_file,
                                {
                                    "start_year": previous_sample,
                                    "end_year": engine.age_years,
                                    "cell": cell,
                                    "measure": measure,
                                    "rule": rule,
                                    "threshold": threshold,
                                    "before": before,
                                    "after": after,
                                },
                            )
            previous_regions, previous_sample = regions, engine.age_years

        def flush_events(current: Engine) -> None:
            nonlocal event_index
            new = current.events_since(event_index)
            for event in new:
                _line(event_file, event)
            event_index += len(new)
            if any(e["kind"] in TRANSITIONS and e["year"] == current.age_years for e in new):
                save()

        # SIGINT only sets a flag; mutation and atomic checkpoint writes finish.
        import signal
        import threading

        previous_handler = None
        if threading.current_thread() is threading.main_thread():

            def request_cancel(*_: object) -> None:
                nonlocal interrupted
                interrupted = True

            previous_handler = signal.signal(signal.SIGINT, request_cancel)
        try:
            save()
            flush_events(engine)
            observe()
            reason = "horizon"
            while engine.age_years < until:
                target = min(until, (engine.age_years // sample_years + 1) * sample_years)
                reason = engine.advance_to(
                    target,
                    max_steps=max_steps - (engine.steps - start_steps),
                    should_stop=stop,
                    on_step=flush_events,
                    stop_event=stop_event,
                )
                observe()
                save()
                if reason != "horizon":
                    break
        except (ArithmeticError, ValueError) as exc:
            # Report the last published valid checkpoint if a failing step partially mutated the live object.
            error = str(exc)
            reason = "numerical_failure"
        finally:
            if previous_handler is not None:
                signal.signal(signal.SIGINT, previous_handler)
    if error and last_saved is not None:
        snapshot = json.loads(last_saved.read_text(encoding="utf-8"))
    elif error:
        raise ValueError(f"invalid initial state: {error}")
    else:
        snapshot = engine.snapshot()
    write_json(out / "checkpoint.json", snapshot)
    manifest = {
        "schema": SCHEMA,
        "model": engine.model,
        "variant": engine.variant,
        "source_sha256": model_hash(),
        "lineage_cap": engine.lineage_cap,
        "spatial_policy": engine.spatial_policy,
        "python_runtime": platform.python_implementation() + " " + platform.python_version(),
        "initial_config": snapshot["initial_config"],
        "effective_config": snapshot["config"],
        "model_definition_sha256": hashlib.sha256(definition.encode()).hexdigest(),
        "seed": snapshot["config"]["seed"],
        "rng": "PCG32 XSH-RR; streams 31 and 32",
        "max_step_years": engine.max_step_years,
        "sample_years": sample_years,
        "start_year": start_age,
        "requested_year": until,
        "actual_year": snapshot["age_years"],
        "max_steps": max_steps,
        "max_wall_seconds": seconds,
        "requested_event": stop_event,
        "stop_reason": reason,
        "complete": reason in ("horizon", "milestone"),
        "error": error,
        "accepted_steps": snapshot["steps"] - start_steps,
        "runtime_seconds": time.monotonic() - started,
        "interventions": [e for e in snapshot["events"] if e["rule"] == "EXT"],
        "files": {
            "metrics": "metrics.jsonl",
            "events": "events.jsonl",
            "regional_changes": "regions.jsonl",
            "model_definition": "model.md",
            "checkpoint": "checkpoint.json",
            "history": "checkpoints/",
        },
    }
    write_json(out / "manifest.json", manifest)
    return manifest
