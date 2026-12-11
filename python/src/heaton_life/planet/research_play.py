"""A text host with reversible turns and a persistent checkpoint for each choice."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from tempfile import mkdtemp
from typing import cast
from uuid import uuid4

from .engine import CONTROLS, CULTURE_MODELS, MAX_YEAR, SPECIES_MODELS, TERRAIN_MODELS, Engine
from .player_actions import compare_outcomes
from .research_runner import inspect_cell, load_checkpoint
from .runner import write_json
from .summation import ordered_sum
from .types import Comparison


def advance_to_milestone(world: Engine, years: int) -> None:
    """Let Enter skip quiet intervals while stopping at a natural event boundary."""
    first_unread = world.event_count
    reached = False

    def observe(step: Engine) -> None:
        nonlocal reached, first_unread
        if first_unread < step.event_count:
            new = step.events_since(first_unread)
            first_unread = step.event_count
            reached = any(e["rule"] in ("OBS", "R01", "SP") or e["kind"] == "origin" for e in new)

    world.advance_by(years, on_step=observe, should_stop=lambda: "milestone" if reached else None)


def describe_world(world: Engine) -> str:
    m = world.metrics()
    if world.model in SPECIES_MODELS:
        return (
            f"{int(m['diversity'])} living species. "
            f"{int(m['intelligent_species'])} intelligent species with {m['intelligent_population']:,.0f} estimated individuals. "
            f"{int(m['active_civilizations'])} active civilizations. Occupied surface {m['occupied_fraction']:.1%}."
        )
    return (
        f"{int(m['diversity'])} living lineages. Occupied surface {m['occupied_fraction']:.1%}. "
        f"Supported construction covers {m['built_fraction']:.1%}."
        + (" Sustained grazing is present." if m.get("sustained_grazing") else "")
    )


def session_comparison(world: Engine, directory: Path, trail: list[str]) -> Comparison:
    actions = [e for e in world.events if e["rule"] == "EXT"]
    if not actions:
        raise ValueError("Make an intervention before comparing its outcome.")
    action = actions[-1]
    # An exact-age turn save normally precedes the player's choice. An unrelated
    # fork can also have a save at that age, so match the entire prior action ledger.
    prefix = f"year-{action['year']}-"
    for name in reversed(trail):
        if name.startswith(prefix):
            opening = load_checkpoint(directory / name)
            prior = [e for e in opening.events if e["rule"] == "EXT"]
            if opening.age_years == action["year"] and prior == actions[:-1]:
                opening.advance_to(world.age_years)
                return compare_outcomes(world, opening, action)
    return world.untouched_comparison()


def describe_comparison(result: Comparison) -> str:
    action = result["action"]
    if action["kind"] == "intervention":
        immediate = f"{action['subject']} changed from {action['before']:g} to {action['after']:g}"
    elif action["kind"] == "chicxulub_impact":
        immediate = f"a Chicxulub-scale asteroid struck region {action['cell']}"
    else:
        unit = "planet-mean units" if action["kind"] == "regional_pulse" else "local units"
        immediate = f"the pulse at cell {action['cell']} released {cast(float, action['before']) - cast(float, action['after']):.4g} {unit} of rock"
    delta = result["difference"]
    message = (
        f"At year {action['year']:,}, {immediate}. At year {result['year']:,}, compared with leaving "
        f"that choice untouched, mean temperature differs by {delta['temperature_mean_k']:+.3g} K, "
        f"liquid access by {delta['mean_liquid_access']:+.3g}, available resource by {delta['resource']:+.3g}, "
        f"biomass by {delta['biomass']:+.3g}, and supported construction by {100 * delta['built_fraction']:+.3g} percentage points."
    )
    if "local_biomass" in delta:
        message += f" Within the pulse area, mean biomass differs by {delta['local_biomass']:+.3g}."
    if "intelligent_population" in delta:
        message += f" Intelligent population differs by {delta['intelligent_population']:+,.0f}. "
        message += f"Active civilizations differ by {delta['active_civilizations']:+.0f}."
        for difference in result.get("inhabitants", []):
            if difference["played"] != difference["alternative"]:
                message += f" {difference['label']} is {difference['played']} here and {difference['alternative']} in the comparison."
    return message


def describe_species(world: Engine, query: str) -> str:
    if world.model not in SPECIES_MODELS:
        return "This historical model records biomass by lineage."
    lines = []
    for lin in world.species:
        s = lin.species
        if query and query != str(lin.id) and query.casefold() not in s.name.casefold():
            continue
        status = (
            "extinct" if lin.extinct else "intelligent" if s.intelligent_year >= 0 else "living"
        )
        abundance = (
            f"{ordered_sum(s.population):,.0f} estimated individuals"
            if s.population is not None
            else f"mean biomass {ordered_sum(lin.biomass) / len(lin.biomass):.4g}"
        )
        line = f"{lin.id}. {s.name} ({s.group}), {status}, {abundance}."
        if query:
            line += f" First recorded in region {lin.birth_cell} at year {lin.birth_year:,}."
            if lin.parent_id:
                line += f" Parent species {lin.parent_id}."
            if s.intelligent_year >= 0:
                line += f" Shared learning first recorded in region {s.intelligent_cell} at year {s.intelligent_year:,}."
        lines.append(line)
    return "\n".join(lines) or ("No matching species." if query else "No species have appeared.")


def describe_region(world: Engine, cell: int) -> str:
    region = inspect_cell(world, cell)
    lines = [
        f"Cell {cell}. Standing works {region['standing_built']:.4g}, buried works {region['buried_built']:.4g}."
    ]
    if world.model in SPECIES_MODELS:
        residents = [
            f"{s['name']} ({s['population']:,.0f})"
            for s in region["species"]
            if s["intelligent"] and s["population"] >= 0.5
        ]
        if residents:
            lines.append("Estimated intelligent inhabitants include " + ", ".join(residents) + ".")
        for civ in region["civilizations"]:
            if civ["standing_built"] > 0 or civ["buried_built"] > 0:
                lines.append(
                    f"{civ['name']} ({civ['stage']}) left standing works {civ['standing_built']:.4g} "
                    f"and buried material {civ['buried_built']:.4g}."
                )
        return " ".join(lines)
    if region.get("builders"):
        top = region["builders"][0]
        lines.append(f"Lineage {top['lineage_id']} contributed the most surviving material here.")
    feeding = region.get("feeding", [])
    if feeding:
        top = max(feeding, key=lambda f: f["primary_intake"] + f["grazing_intake"])
        if top["primary_intake"] + top["grazing_intake"] > 0:
            lines.append(
                f"Lineage {top['lineage_id']} has taken in the most food here. "
                f"{top['realized_grazing_share']:.1%} of its lifetime local intake came from grazing."
            )
    contact = max(region.get("incoming_knowledge", []), key=lambda k: k["copied"], default=None)
    if contact and contact["copied"] > 0:
        lines.append(f"Cell {contact['source_cell']} supplied the most copied knowledge.")
    return " ".join(lines)


def play(
    directory: str | Path | None = None,
    starter: str | None = None,
    checkpoint: str | Path | None = None,
    *,
    initial_world: Engine | None = None,
    read: Callable[[str], str] = input,
    say: Callable[[str], None] = print,
) -> None:
    if directory is None:
        parent = Path("runs/play")
        parent.mkdir(parents=True, exist_ok=True)
        directory = Path(mkdtemp(prefix="session-", dir=parent))
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    pointer = directory / "session.json"
    trail: list[str] = []

    def save(world: Engine) -> None:
        # Every future remains an independently portable checkpoint after a fork.
        name = f"year-{world.age_years}-{uuid4().hex}.json"
        write_json(directory / name, world.snapshot())
        write_json(pointer, {"trail": trail + [name]})
        trail.append(name)

    if pointer.exists():
        if starter is not None or checkpoint is not None or initial_world is not None:
            raise ValueError("reopen a session using --session alone")
        trail = json.loads(pointer.read_text(encoding="utf-8"))["trail"]
        if (
            not isinstance(trail, list)
            or not trail
            or any(
                not isinstance(n, str) or Path(n).name != n or not n.startswith("year-")
                for n in trail
            )
        ):
            raise ValueError("invalid session checkpoint list")
        world = load_checkpoint(directory / trail[-1])
    else:
        if any(directory.iterdir()):
            raise ValueError("choose an empty directory or an existing play session")
        if initial_world is None:
            raise ValueError("Supply an archived research world to explore it.")
        world = initial_world
        save(world)
    say(describe_world(world))
    say(
        f"Session saved in {directory}. Enter advances toward the next milestone. Type back, help, or quit."
    )

    while True:
        hint = world.suggest_turn()
        window = {"construction": 2_000_000, "ecology": 5_000_000}.get(
            hint["reason"], hint["years"]
        )
        window = min(window, MAX_YEAR - world.age_years)
        try:
            line = read(f"Year {world.age_years:,} · advance up to {window:,} years > ")
        except (EOFError, KeyboardInterrupt):
            return
        words = line.strip().split()
        cmd, args = (words[0].lower(), words[1:]) if words else ("next", [])
        try:
            if cmd in ("quit", "q"):
                return
            if cmd == "help":
                say(
                    f"Enter stops at the next origin, moon event, or sustained change within {window:,} years. "
                    f"Type turn for a fine step of {hint['years']:,} years, or turn YEARS for an exact duration. "
                    "Type look for a summary, or look CELL to inspect a site."
                )
                if world.model in SPECIES_MODELS:
                    say(
                        "Species lists the inhabitants. Species NAME or ID shows its recorded origin. Civilizations lists current and past societies."
                    )
                say("Impact CELL drops a Chicxulub-scale asteroid. Back restores the previous turn.")
                if world.model in TERRAIN_MODELS:
                    say(
                        "Preview CELL shows how much rock a geographic pulse can release. Pulse CELL releases "
                        "a quarter of the covered rock. Both accept an optional fraction from 0 to 1."
                    )
                elif world.model in CULTURE_MODELS:
                    say("Pulse CELL releases a quarter of its bound rock (optional fraction).")
                say(
                    "Set CONTROL VALUE changes " + ", ".join(CONTROLS) + ". "
                    "Compare shows this age without your most recent intervention. "
                    "Back undoes your last choice. Rewind YEAR opens any earlier year. Add before to "
                    "undo every action at that year. Exit with quit."
                )
                continue
            if cmd == "back" and not args:
                if len(trail) < 2:
                    say("At the opening save. Use rewind YEAR to visit an earlier age.")
                else:
                    earlier = load_checkpoint(directory / trail[-2])
                    write_json(pointer, {"trail": trail[:-1]})
                    trail.pop()
                    world = earlier
                    say(f"Undid the last choice. Restored year {world.age_years:,}.")
                continue
            if cmd == "species":
                say(describe_species(world, " ".join(args)))
                continue
            if cmd == "civilizations" and not args:
                if world.model not in SPECIES_MODELS:
                    say("This historical model records planetwide construction.")
                else:
                    say(
                        "\n".join(
                            f"{c.name}. {c.stage.title()}, highest development {c.peak_stage}. Founded in region {c.home_cell} at year {c.founding_year:,}."
                            for c in world.civilizations
                        )
                        or "No civilizations have been recorded."
                    )
                continue
            if cmd == "look" and len(args) <= 1:
                say(describe_region(world, int(args[0])) if args else describe_world(world))
                continue
            if cmd == "compare" and not args:
                say(describe_comparison(session_comparison(world, directory, trail)))
                continue
            if cmd == "preview" and len(args) in (1, 2):
                p = world.preview_regional_pulse(
                    int(args[0]), float(args[1]) if len(args) == 2 else 0.25
                )
                say(
                    f"This pulse covers {p['surface_fraction']:.3%} of the planet across {p['cells']} "
                    f"{'cell' if p['cells'] == 1 else 'cells'} and would release {p['released']:.4g} "
                    "planet-mean units of bound rock."
                )
                continue
            if cmd == "rewind" and (len(args) == 1 or (len(args) == 2 and args[1] == "before")):
                changed = world.rewind_to(int(args[0]), before_actions=len(args) == 2)
            else:
                # Keep the current choice recoverable even if an advance or autosave fails.
                changed = Engine.restore(world.snapshot())
                if (cmd == "next" and not args) or (cmd == "turn" and len(args) <= 1):
                    years = window if cmd == "next" else hint["years"]
                    if args:
                        years = int(args[0])
                    if years == 0:
                        say("No time elapsed.")
                        continue
                    if cmd == "next":
                        advance_to_milestone(changed, years)
                    else:
                        changed.advance_by(years)
                elif cmd == "impact" and len(args) == 1:
                    changed.chicxulub_impact(int(args[0]))
                elif cmd == "pulse" and len(args) in (1, 2):
                    pulse = (
                        changed.regional_pulse
                        if changed.model in TERRAIN_MODELS
                        else changed.geological_pulse
                    )
                    pulse(int(args[0]), float(args[1]) if len(args) == 2 else 0.25)
                elif cmd == "set" and len(args) == 2:
                    changed.intervene(args[0], float(args[1]))
                else:
                    say("Type help for the available commands.")
                    continue
                if (
                    changed.age_years == world.age_years
                    and changed.event_count == world.event_count
                ):
                    say("The world is already in that state.")
                    continue
            save(changed)
            new_events = changed.events_since(world.event_count) if cmd != "rewind" else []
            for event in new_events:
                if event["rule"] in ("OBS", "R01") or event["kind"] == "origin":
                    label = event["kind"].replace("_", " ")
                    if world.model in TERRAIN_MODELS and event["kind"] in (
                        "consumers_established",
                        "consumers_lost",
                    ):
                        label = (
                            "sustained grazing began"
                            if event["kind"] == "consumers_established"
                            else "sustained grazing ended"
                        )
                    say(f"Year {event['year']:,} · {label}")
                elif event["kind"] == "chicxulub_impact":
                    say(f"An asteroid struck region {event['cell']} at planet age {event['year']:,}. "
                        "Sunlight dims as dust spreads. Type compare to follow the consequences.")
                elif event["kind"] == "regional_pulse":
                    say(
                        f"Released {cast(float, event['before']) - cast(float, event['after']):.4g} planet-mean units of rock "
                        f"around cell {event['cell']}. Type compare to track its effect."
                    )
                elif event["kind"] == "geological_pulse":
                    say(
                        f"Released {cast(float, event['before']) - cast(float, event['after']):.4g} units of rock in cell {event['cell']}."
                    )
                elif event["kind"] == "intervention":
                    say(
                        f"{event['subject']} changed from {event['before']:g} to {event['after']:g}."
                    )
            world = changed
            if cmd in ("turn", "next"):
                births = ordered_sum(e["kind"] == "mutation" for e in new_events)
                if births:
                    say(
                        f"{births} new descendant {'lineage' if births == 1 else 'lineages'} appeared."
                    )
            if cmd in ("turn", "next", "rewind"):
                say(describe_world(world))
        except (ValueError, OverflowError) as error:
            say(str(error))
        except KeyboardInterrupt:
            say("Turn interrupted. Your saved choice is available.")
            return
