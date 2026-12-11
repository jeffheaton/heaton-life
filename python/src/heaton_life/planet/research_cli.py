"""Run the archived reference-model experiments under an explicit research command."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import Engine, config_from_dict
from .engine import CONTROLS, MODEL, MODELS, VARIANTS
from .research_runner import inspect_cell, load_checkpoint, run_job


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(
        prog="python -m heaton_life.planet research",
        description="Archived reference experiments with their recorded rules. Use the top-level commands for playable Planets worlds.",
    )
    commands = cli.add_subparsers(dest="command", required=True)
    for name in ("run", "resume", "branch", "pulse", "regional-pulse", "asteroid-impact"):
        action = commands.add_parser(name)
        if name == "run":
            action.add_argument("--config", type=Path, required=True)
            action.add_argument("--model", choices=MODELS, default=MODEL)
            action.add_argument(
                "--lineage-cap", type=int, help="maximum living lineages; 0 is uncapped"
            )
            action.add_argument("--spatial-policy", choices=("geographic", "legacy"))
            action.add_argument(
                "--grid", metavar="BANDSxSECTORS", help="override the starter's grid dimensions"
            )
            action.add_argument("--variant", choices=VARIANTS, default="baseline")
            action.add_argument(
                "--max-step-years",
                type=int,
                help="override the model's resolution-dependent step ceiling",
            )
        else:
            action.add_argument("--checkpoint", type=Path, required=True)
        if name == "branch":
            action.add_argument(
                "--set",
                dest="changes",
                action="append",
                required=True,
                metavar="CONTROL=VALUE",
                help=", ".join(CONTROLS),
            )
        if name in ("pulse", "regional-pulse", "asteroid-impact"):
            action.add_argument("--cell", type=int, required=True, help="zero-based regional index")
        if name in ("pulse", "regional-pulse"):
            action.add_argument(
                "--fraction",
                type=float,
                required=name == "pulse",
                default=0.25,
                help="fraction of covered rock released (0 to 1, geographic default 0.25)",
            )
        action.add_argument("--until", type=int, required=True, help="years since formation")
        action.add_argument("--out", type=Path, required=True)
        action.add_argument("--sample-years", type=int, default=5_000_000)
        action.add_argument("--max-steps", type=int, default=100_000)
        action.add_argument("--seconds", type=float, default=30)
        action.add_argument("--stop-event")
    from .ecology2a import COHORTS

    ecology = commands.add_parser(
        "ecology2a", help="run one bare model 1.0 ecology reference world"
    )
    ecology.add_argument("--cohort", choices=COHORTS, required=True)
    ecology.add_argument("--seed", type=int, required=True)
    ecology.add_argument("--until-myr", type=float, required=True, help="age in millions of years")
    ecology.add_argument("--gamma", type=float, default=1.0)
    ecology.add_argument("--chi", type=float, default=1.0)
    ecology.add_argument("--beta", type=float, default=1.0)
    ecology.add_argument("--lv", type=float, default=80.0, help="budding opportunities per Myr")
    inspect = commands.add_parser("inspect")
    inspect.add_argument("checkpoint", type=Path)
    inspect.add_argument(
        "--cell", type=int, help="regional builders, incoming knowledge and feeding records"
    )
    preview = commands.add_parser(
        "preview-pulse", help="measure a geographic pulse without applying it"
    )
    preview.add_argument("checkpoint", type=Path)
    preview.add_argument("cell", type=int)
    preview.add_argument("--fraction", type=float, default=0.25)
    untouched = commands.add_parser(
        "compare-untouched", help="compare this age without the last intervention"
    )
    untouched.add_argument("checkpoint", type=Path)
    rewind = commands.add_parser("rewind", help="open an earlier age in a fresh output directory")
    rewind.add_argument("--checkpoint", type=Path, required=True)
    rewind.add_argument("--year", type=int, required=True)
    rewind.add_argument("--before-actions", action="store_true")
    rewind.add_argument("--out", type=Path, required=True)
    survey = commands.add_parser("survey", help="sample a mystery planet and judge its history")
    survey.add_argument(
        "--checkpoint", type=Path, help="use a specific world in place of a mystery"
    )
    survey.add_argument("--budget", type=int, default=3)
    survey.add_argument(
        "--cell", type=int, action="append", help="sample this cell in scripted mode"
    )
    survey.add_argument("--verdict", choices=("yes", "no"), help="commit a verdict after sampling")
    compare = commands.add_parser("compare")
    compare.add_argument("checkpoints", type=Path, nargs="+")
    args = cli.parse_args(argv)
    try:
        if args.command == "ecology2a":
            from .ecology2a import GROUPS, opening
            from .ecology2a_reference import Phase2aReference

            reference = Phase2aReference(
                opening(args.cohort, args.seed), args.gamma, args.chi, args.beta, args.lv
            )
            state = reference.advance_to(args.until_myr)
            mass = {name: 0.0 for name in GROUPS}
            counts = dict.fromkeys(GROUPS, 0)
            for species, cells in sorted(state.biomass.items()):
                if reference.species_survives(cells):
                    mass[species.group] += float(cells.mean())
                    counts[species.group] += 1
            print(
                json.dumps(
                    {
                        "phase": "2a",
                        "rule": reference.rule,
                        "age_myr": reference.age_myr,
                        "cohort": args.cohort,
                        "seed": args.seed,
                        "co2_ppm": state.co2,
                        "oxygen": state.oxygen,
                        "species_by_group": counts,
                        "biomass_kg_eq_per_m2": mass,
                    },
                    indent=2,
                )
            )
            return 0
        if args.command == "preview-pulse":
            print(
                json.dumps(
                    load_checkpoint(args.checkpoint).preview_regional_pulse(
                        args.cell, args.fraction
                    )
                )
            )
            return 0
        if args.command == "compare-untouched":
            print(json.dumps(load_checkpoint(args.checkpoint).untouched_comparison()))
            return 0
        if args.command == "survey":
            from .archaeology import conduct_survey, mystery_world

            world = load_checkpoint(args.checkpoint) if args.checkpoint else mystery_world()
            verdict = None if args.verdict is None else args.verdict == "yes"
            result = conduct_survey(world, args.budget, args.cell, verdict)
            if result is not None and args.cell is None and verdict is None:
                try:
                    explore = input(
                        "Type play to explore or rewind this world, or Enter to finish > "
                    )
                except (EOFError, KeyboardInterrupt):
                    return 0
                if explore.strip().lower() == "play":
                    from .research_play import play

                    play(initial_world=world)
            return 0
        if args.command == "rewind":
            past = load_checkpoint(args.checkpoint).rewind_to(
                args.year, before_actions=args.before_actions
            )
            manifest = run_job(past, args.year, args.out)
            print(
                json.dumps(
                    {
                        "model": past.model,
                        "year": past.age_years,
                        "checkpoint": str(args.out / "checkpoint.json"),
                    }
                )
            )
            return 0 if manifest["complete"] else 1
        if args.command in ("compare", "inspect"):
            states = [args.checkpoint] if args.command == "inspect" else args.checkpoints
            for path in states:
                engine = load_checkpoint(path)
                details: dict[str, Any] = {
                    "path": str(path),
                    "metrics": engine.metrics(),
                    "next_turn": engine.suggest_turn(),
                }
                details.update(
                    model=engine.model,
                    lineage_cap=engine.lineage_cap,
                    spatial_policy=engine.spatial_policy,
                    max_step_years=engine.max_step_years,
                )
                if args.command == "inspect":
                    from dataclasses import asdict

                    details["moons"] = [asdict(m) for m in engine.environment.moons]
                    details["events"] = engine.event_count
                    if args.cell is not None:
                        details["region"] = inspect_cell(engine, args.cell)
                print(json.dumps(details, indent=2))
            return 0
        if args.command == "run":
            config = json.loads(args.config.read_text(encoding="utf-8"))
            if args.grid:
                config["bands"], config["sectors"] = map(int, args.grid.split("x"))
            engine = Engine(
                config_from_dict(config),
                max_step_years=args.max_step_years,
                variant=args.variant,
                model=args.model,
                lineage_cap=args.lineage_cap,
                spatial_policy=args.spatial_policy,
            )
        else:
            engine = load_checkpoint(args.checkpoint)
        if args.command == "branch":
            for change in args.changes:
                key, value = change.split("=", 1)
                engine.intervene(key, float(value))
        if args.command == "pulse":
            engine.geological_pulse(args.cell, args.fraction)
        elif args.command == "asteroid-impact":
            engine.chicxulub_impact(args.cell)
        elif args.command == "regional-pulse":
            engine.regional_pulse(args.cell, args.fraction)
        manifest = run_job(
            engine,
            args.until,
            args.out,
            sample_years=args.sample_years,
            seconds=args.seconds,
            max_steps=args.max_steps,
            stop_event=args.stop_event,
        )
        print(
            json.dumps(
                {k: manifest[k] for k in ("model", "actual_year", "accepted_steps", "stop_reason")}
            )
        )
        return 0 if manifest["complete"] else 1
    except (OSError, EOFError, ValueError, KeyError, TypeError) as error:
        cli.exit(2, f"{cli.prog}: {error}\n")


if __name__ == "__main__":
    sys.exit(main())
