"""Text host for the same starter sessions opened by the Unity Worlds screen."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import mkdtemp
from uuid import uuid4

from ..physics import MAX_AGE
from ..runner import write_json
from ..starters import load_relic, load_starter
from ..summation import ordered_sum
from .session import PlanetsSession


def _describe(session) -> str:
    state = session.snapshot()
    species = ordered_sum(g.living_species for g in state.groups)
    return (
        f"{species} living species. Estimated intelligent population {state.intelligent_population:,}. "
        f"{len(state.settlements):,} settlements. Technology level {state.current_level}. "
        f"{state.working_digital_links:,} working digital links."
    )


def _region(session, i):
    state = session.inspect_region(i)
    members = ", ".join(f"{s.name}: {s.individuals:,}" for s in state.populations)
    return (
        f"Region {i}. {state.habitat.value}. {len(state.settlements)} settlements. "
        f"Estimated intelligent population {state.intelligent_population:,}. {members}"
    ).strip()


def _replay_to(session, year, before):
    return session.replay_to(year, include_actions_at_year=not before)


def play(directory, starter, checkpoint, initial, read, say):
    if directory is None:
        parent = Path("runs/play")
        parent.mkdir(parents=True, exist_ok=True)
        directory = mkdtemp(prefix="session-", dir=parent)
    base = Path(directory)
    base.mkdir(parents=True, exist_ok=True)
    pointer = base / "session.json"
    trail = []

    def save(session):
        name = f"year-{session.age_years}-{uuid4().hex}.json"
        session.save(base / name)
        write_json(pointer, {"trail": trail + [name]})
        trail.append(name)

    if pointer.exists():
        if any(x is not None for x in (starter, checkpoint, initial)):
            raise ValueError("Reopen a session using --session alone.")
        trail = json.loads(pointer.read_bytes())["trail"]
        if (
            not isinstance(trail, list)
            or not trail
            or any(
                not isinstance(n, str) or Path(n).name != n or not n.startswith("year-")
                for n in trail
            )
        ):
            raise ValueError("Invalid session checkpoint list.")
        world = PlanetsSession.load(base / trail[-1])
    else:
        if any(base.iterdir()):
            raise ValueError("Choose an empty directory or an existing play session.")
        if initial is not None:
            world = initial
        elif checkpoint is not None:
            world = PlanetsSession.load(checkpoint)
        elif starter == "buried-works":
            world = load_relic()
        else:
            world = load_starter(starter or "brackish-plain")
        save(world)

    say(_describe(world))
    say(f"Session saved in {base}. Enter advances a million years. Type help for other commands.")
    while True:
        try:
            words = read(f"Year {world.age_years:,} > ").strip().split()
        except (EOFError, KeyboardInterrupt):
            return
        cmd, args = (words[0].lower(), words[1:]) if words else ("next", [])
        try:
            if cmd in ("quit", "q"):
                return
            if cmd == "help":
                say(
                    "Enter advances one million years. turn YEARS advances by the given duration. "
                    "look shows the world, look CELL inspects a region, species lists current populations, "
                    "civilizations lists settlements, and impact CELL drops an asteroid. "
                    "back undoes the last turn. rewind YEAR restores a past age. Type quit to exit."
                )
            elif cmd == "look" and len(args) <= 1:
                say(_region(world, int(args[0])) if args else _describe(world))
            elif cmd == "species":
                snapshot = world.snapshot()
                query = " ".join(args).casefold()
                if not query:
                    say(
                        "\n".join(f"{g.group}: {g.living_species} species" for g in snapshot.groups)
                    )
                for animal in snapshot.populations:
                    if (
                        not query
                        or query in animal.name.casefold()
                        or query in animal.group.casefold()
                        or query == str(animal.species_id)
                    ):
                        say(f"{animal.name} ({animal.group}): {animal.individuals:,}")
            elif cmd == "civilizations" and not args:
                sites = world.snapshot().settlements
                say(
                    "\n".join(
                        f"Region {s.region}, {s.group} #{s.species_id}: "
                        f"level {s.current_level}, {s.inhabitants:,} residents."
                        for s in sites
                    )
                    or "No settlements."
                )
            elif cmd == "back" and not args:
                if len(trail) <= 1:
                    say("At the opening save.")
                    continue
                world = PlanetsSession.load(base / trail[-2])
                write_json(pointer, {"trail": trail[:-1]})
                trail.pop()
                say(_describe(world))
            elif cmd == "rewind" and (len(args) == 1 or len(args) == 2 and args[1] == "before"):
                world = _replay_to(world, int(args[0]), len(args) == 2)
                save(world)
                say(_describe(world))
            elif cmd == "impact" and len(args) == 1:
                impact = world.trigger_asteroid_impact(int(args[0]))
                save(world)
                say(f"An asteroid struck region {impact.region}. " + _describe(world))
            elif (cmd == "turn" and len(args) <= 1) or (cmd == "next" and not args):
                duration = int(args[0]) if args else min(1_000_000, MAX_AGE - world.age_years)
                world.advance_to(world.age_years + duration)
                save(world)
                say(_describe(world))
            else:
                say("Type help for the available commands.")
        except (ValueError, OverflowError) as error:
            say(str(error))
        except KeyboardInterrupt:
            return
