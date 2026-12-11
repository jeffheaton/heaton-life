"""Play, run and observe catalog or custom worlds with the native Planets engine."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .engine import config_from_dict
from .play import play
from .runner import run_job, summary
from .simulator import PlanetsSession
from .simulator.console import _replay_to
from .starters import list_starters, load_relic, load_starter


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["research"]:
        from .research_cli import main as research

        return research(args[1:])

    parser = argparse.ArgumentParser(prog="python -m heaton_life.planet")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("starters", help="list playable worlds and suggested starting ages")
    start = commands.add_parser("play", help="play or reopen an interactive Planets session")
    origin = start.add_mutually_exclusive_group()
    origin.add_argument("--starter", help="catalog name or buried-works for Copper Basin")
    origin.add_argument("--checkpoint", type=Path)
    start.add_argument("--session", type=Path, help="save or reopen this play directory")
    run = commands.add_parser("run", help="simulate from the opening to a specified planet age")
    origin = run.add_mutually_exclusive_group()
    origin.add_argument("--starter", help="catalog name (default: solar-earth)")
    origin.add_argument("--config", type=Path, help="custom planet initial conditions as JSON")
    run.add_argument("--seed", type=int, help="override the starter's evolutionary seed")
    resume = commands.add_parser("resume", help="continue a saved world")
    impact = commands.add_parser("asteroid-impact", help="strike a region and advance")
    impact.add_argument("--cell", type=int, required=True)
    rewind = commands.add_parser("rewind", help="replay a saved world to an earlier age")
    rewind.add_argument("--year", type=int, required=True)
    rewind.add_argument("--before-actions", action="store_true")
    for command in (resume, impact, rewind):
        command.add_argument("--checkpoint", type=Path, required=True)
    for command in (run, resume, impact):
        command.add_argument(
            "--until", type=int, required=True, help="age in years since formation"
        )
    for command in (run, resume, impact, rewind):
        command.add_argument("--out", type=Path, required=True, help="empty output directory")
    inspect = commands.add_parser("inspect", help="report the world or a selected region")
    inspect.add_argument("checkpoint", type=Path)
    inspect.add_argument("--cell", type=int)
    compare = commands.add_parser("compare", help="report two or more saved worlds")
    compare.add_argument("checkpoints", type=Path, nargs="+")
    commands.add_parser("research", help="archived experiments with their recorded rules")
    options = parser.parse_args(args)
    try:
        if options.command == "starters":
            for starter in list_starters():
                print(f"{starter.id:20} {starter.age_years:>12,} years   {starter.lesson}")
            print("buried-works          160,000,000 years   Investigate Copper Basin's ruins.")
            return 0
        if options.command == "play":
            play(options.session, options.starter, options.checkpoint)
            return 0
        if options.command == "compare":
            print(
                json.dumps([summary(PlanetsSession.load(p)) for p in options.checkpoints], indent=2)
            )
            return 0
        if options.command == "run":
            if options.config is not None:
                config = config_from_dict(json.loads(options.config.read_text(encoding="utf-8")))
                session = PlanetsSession.create(
                    config, config.seed if options.seed is None else options.seed
                )
            elif options.starter == "buried-works":
                session = load_relic()
                if options.seed is not None:
                    session = PlanetsSession.create(session.initial_conditions, options.seed)
            else:
                session = load_starter(
                    options.starter or "solar-earth", seed=options.seed, at_formation=True
                )
        else:
            session = PlanetsSession.load(options.checkpoint)
        if options.command == "inspect":
            report = summary(session)
            if options.cell is not None:
                region = session.inspect_region(options.cell)
                report["region"] = {
                    **asdict(region),
                    "animal_population": region.animal_population,
                    "intelligent_population": region.intelligent_population,
                }
            print(json.dumps(report, indent=2))
            return 0
        if options.command == "rewind":
            session = _replay_to(session, options.year, options.before_actions)
        if options.command == "asteroid-impact":
            session.trigger_asteroid_impact(options.cell)
        until = session.age_years if options.command == "rewind" else options.until
        print(json.dumps(run_job(session, until, options.out), indent=2))
        return 0
    except (OSError, EOFError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    sys.exit(main())
