"""Run matched Solar Earth histories with fixed terrain and continental drift."""

import argparse
import json
import os
import subprocess
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
PROJECT = HERE / "PlanetsEarthComparison.csproj"
AGE = 4_540_000_000
GROUPS = (
    "Bacteria",
    "Archaea",
    "Protists",
    "Algae",
    "Fungi",
    "Plants",
    "Invertebrates",
    "Fish",
    "Amphibians",
    "Reptiles",
    "Birds",
    "Mammals",
)
ARMS = ("fixed", "drift")


World = dict[str, Any]
Histories = dict[int, dict[str, World]]
Summary = dict[str, Any]


def qualifying_groups(world: World) -> list[str]:
    return [name for name in GROUPS if world["groups"][name]["qualified"]]


def first_groups(world: World) -> list[str]:
    years = {name: world["groups"][name]["first_qualified"] for name in qualifying_groups(world)}
    return [name for name in years if years[name] == min(years.values())]


def paired(histories: Histories, condition: Callable[[World], bool]) -> Summary:
    fixed, drift = ({s for s, pair in histories.items() if condition(pair[arm])} for arm in ARMS)
    return {
        "fixed": len(fixed),
        "drift": len(drift),
        "both": len(fixed & drift),
        "neither": len(histories) - len(fixed | drift),
        "only_fixed": sorted(fixed - drift),
        "only_drift": sorted(drift - fixed),
    }


def reached_milestone(key: str, world: World) -> bool:
    return world["milestones"][key] is not None


def observed_group(name: str, key: str, world: World) -> bool:
    return bool(world["groups"][name][key])


def qualified_first(name: str, world: World) -> bool:
    return name in first_groups(world)


def summarize(histories: Histories) -> Summary:
    sample = next(iter(histories.values()))["fixed"]
    milestones = {}
    for key in sample["milestones"]:
        metric = paired(histories, partial(reached_milestone, key))
        metric["seeds_with_different_ages"] = [
            s
            for s, w in histories.items()
            if w["fixed"]["milestones"][key] != w["drift"]["milestones"][key]
        ]
        milestones[key] = metric
    stages: dict[str, Callable[[World], bool]] = {
        "First tools": lambda w: w["peak_level"] >= 1,
        "Industrial": lambda w: w["peak_level"] >= 7,
        "Any working Digital network": lambda w: any(
            g["ever_digital"] for g in w["groups"].values()
        ),
        "Sustained Digital": lambda w: bool(qualifying_groups(w)),
        "Previously qualified species online at the cutoff": lambda w: any(
            g["qualified_online_at_cutoff"] for g in w["groups"].values()
        ),
        "Active ten-update streak at the cutoff": lambda w: any(
            g["ten_at_cutoff"] for g in w["groups"].values()
        ),
        "Two or more groups sustained Digital": lambda w: len(qualifying_groups(w)) >= 2,
        "All 12 groups appeared": lambda w: all(g["appeared"] for g in w["groups"].values()),
    }
    if sample.get("continuity") is not None:
        stages.update(
            {
                "All links went offline after first service": lambda w: (
                    w["continuity"]["outages"] > 0
                ),
                "Service returned after an outage": lambda w: w["continuity"]["recoveries"] > 0,
                "Service returned after a late outage": lambda w: (
                    w["continuity"]["late_recoveries"] > 0
                ),
                "Service throughout the final 100 million years": lambda w: (
                    w["continuity"]["online_years_in_final_window"] == 100_000_000
                ),
                "Service at the cutoff": lambda w: w["continuity"]["online_at_cutoff"],
            }
        )
    census = {}
    for name in GROUPS:
        census[name] = {
            key: paired(histories, partial(observed_group, name, key))
            for key in (
                "appeared",
                "established",
                "living_species",
                "ever_digital",
                "qualified",
                "qualified_online_at_cutoff",
            )
        }
        census[name]["first"] = paired(histories, partial(qualified_first, name))
    return {
        "world_pairs": len(histories),
        "model": sample.get("model"),
        "age_years": AGE,
        "terrain_seed": sample["terrain_seed"],
        "drift_profile": next(iter(histories.values()))["drift"]["terrain_profile"],
        "seeds": list(histories),
        "milestones": milestones,
        "stages": {name: paired(histories, condition) for name, condition in stages.items()},
        "groups": census,
    }


def render(histories: Histories, directory: Path) -> Summary:
    summary = summarize(histories)
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    count = len(histories)

    def cell(metric: Summary) -> str:
        return f"{metric['fixed']} → {metric['drift']}"

    lines = [
        "# Continental drift on Solar Earth",
        "",
        f"{count} paired evolutionary seed{'s' if count != 1 else ''}, {min(histories)}–{max(histories)}, from formation to 4.54 billion years. Both runs start on terrain seed {summary['terrain_seed']}. The moving plates use `{summary['drift_profile']}`.",
        "",
        "## Development",
        "",
        "| Milestone | Fixed | Drift | Only fixed | Only drift |",
        "|---|---:|---:|---:|---:|",
    ]
    labels = {
        "habitable": "Habitable",
        "microbial": "First microbes",
        "sustained": "Sustained habitability",
        "complex_cells": "Complex cells",
        "multicellular": "Complex multicellular life",
    }
    outcomes = {labels[key]: value for key, value in summary["milestones"].items()}
    outcomes.update(summary["stages"])
    for label, value in outcomes.items():
        lines.append(
            f"| {label} | {value['fixed']} | {value['drift']} | {len(value['only_fixed'])} | {len(value['only_drift'])} |"
        )
    if next(iter(histories.values()))["fixed"].get("continuity") is not None:
        lines += [
            "",
            "Service means at least one working link anywhere on the planet. The last network observation in each year holds until the next change. A late outage starts more than 100 million years after first service.",
        ]
    lines += [
        "",
        "## Biological groups",
        "",
        "Each cell gives the number of worlds with fixed terrain → with drift. A founder counts as an appearance even if it dies. Surviving groups have living biomass at the cutoff. Sustained Digital requires one species to exchange messages between inhabited, powered computers for ten consecutive million-year updates. Several groups can qualify on a world. A tie for first credits each tied group.",
        "",
        "| Group | Appeared | Alive at cutoff | Sustained Digital | First to sustain Digital | Qualified and online at cutoff |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, metrics in summary["groups"].items():
        values = (
            metrics[key]
            for key in (
                "appeared",
                "living_species",
                "qualified",
                "first",
                "qualified_online_at_cutoff",
            )
        )
        lines.append(f"| {name} | " + " | ".join(cell(v) for v in values) + " |")
    lines += [
        "",
        "![Animal groups on the paired Earths](histogram.svg)",
        "",
        "[All seeds](worlds.md) · [Paired results and changed seed IDs](summary.json) · [Individual histories](histories/)",
        "",
    ]
    (directory / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    lines = [
        "# Which groups sustained Digital on each Earth?",
        "",
        "The endpoint columns count groups whose previously qualified species was online at 4.54 billion years.",
        "",
        "| Seed | Fixed, ever sustained | Drift, ever sustained | Fixed, online at cutoff | Drift, online at cutoff |",
        "|---:|---|---|---|---|",
    ]
    for seed, pair in histories.items():
        members = [qualifying_groups(pair[a]) for a in ARMS]
        members += [
            [g for g in GROUPS if pair[a]["groups"][g]["qualified_online_at_cutoff"]] for a in ARMS
        ]
        lines.append(
            f"| {seed} | " + " | ".join(", ".join(names) or "—" for names in members) + " |"
        )
    (directory / "worlds.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_histogram(summary, directory / "histogram.svg")
    return summary


def write_histogram(summary: Summary, destination: Path) -> None:
    count = summary["world_pairs"]
    animals = GROUPS[6:]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1020 430" role="img" aria-labelledby="title desc">',
        '<title id="title">Animal groups on paired Solar Earths</title>',
        f'<desc id="desc">World counts for each group, with fixed terrain and drift. {count} worlds per arm. Exact counts are also in the summary table.</desc>',
        '<rect width="1020" height="430" fill="#fafaf7"/><g font-family="sans-serif" fill="#193240">',
    ]

    def text(x: float, y: float, value: str | int, size: int = 14, bold: bool = False) -> None:
        svg.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}">{value}</text>'
        )

    text(
        22,
        33,
        f"Animal life on {count} paired Solar Earth{'s' if count != 1 else ''}",
        24,
        True,
    )
    colors = {"fixed": "#507789", "drift": "#ac511e"}
    for side, x, label in (
        ("fixed", 24, "Fixed terrain"),
        ("drift", 178, "Moving plates"),
    ):
        svg.append(f'<rect x="{x}" y="54" width="20" height="8" fill="{colors[side]}"/>')
        text(x + 28, 64, label)
    for x, label, metric in (
        (163, "Worlds where a species appeared", "appeared"),
        (605, "Worlds that sustained Digital", "qualified"),
    ):
        text(x, 103, label, 17, True)
        for i, group in enumerate(animals):
            y = 129 + 44 * i
            if x == 163:
                text(22, y + 12, group, 15, True)
            for j, side in enumerate(ARMS):
                n = summary["groups"][group][metric][side]
                length = 340 * n / count
                svg.append(
                    f'<rect x="{x}" y="{y + 14 * j}" width="{length:.2f}" height="9" fill="{colors[side]}"/>'
                )
                text(round(x + length + 4, 2), y + 14 * j + 9, n, 11)
    text(
        22,
        408,
        "Each bar counts worlds. The same world can support several Digital groups.",
        13,
    )
    svg.append("</g></svg>")
    destination.write_text("\n".join(svg) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--first",
        type=int,
        default=20001,
        help="First evolutionary seed, inclusive (default 20001)",
    )
    parser.add_argument(
        "--last",
        type=int,
        default=20100,
        help="Last evolutionary seed, inclusive (default 20100)",
    )
    parser.add_argument(
        "--terrain-seed",
        type=int,
        default=77003,
        help="Starting map shared by both histories (default 77003)",
    )
    parser.add_argument(
        "--drift-profile",
        choices=("plate-drift-v1", "plate-drift-v2"),
        default="plate-drift-v2",
        help="Plate rules for the moving arm. Version 1 replays the original pilot.",
    )
    parser.add_argument(
        "--continuity",
        action="store_true",
        help="Count planet years with a working Digital link, outages and recoveries",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=min(4, os.cpu_count() or 1),
        help="Maximum concurrent histories (default up to four)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New or empty directory for reports and individual histories",
    )
    args = parser.parse_args()
    if not 0 <= args.first <= args.last <= 2**31 - 1 or args.workers < 1:
        parser.error("Choose an ordered range of nonnegative 32-bit seeds and at least one worker.")
    if not 0 <= args.terrain_seed <= 2**31 - 1:
        parser.error("Choose a nonnegative 32-bit terrain seed.")
    output = args.output.resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        parser.error(f"Choose a new or empty output directory. {output} already contains data.")
    output.parent.mkdir(parents=True, exist_ok=True)
    seeds = range(args.first, args.last + 1)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".planets-comparison-") as temp:
        staging = Path(temp)
        directory = staging / "report"
        raw = directory / "histories"
        raw.mkdir(parents=True)
        build = staging / "build"
        subprocess.run(
            [
                "dotnet",
                "build",
                str(PROJECT),
                "-c",
                "Release",
                "--artifacts-path",
                str(staging / "artifacts"),
                "-o",
                str(build),
                "--nologo",
            ],
            check=True,
        )

        def run(job: tuple[int, str]) -> tuple[int, str, World]:
            seed, arm = job
            target = raw / f"{arm}-{seed}.json"
            subprocess.run(
                [
                    "dotnet",
                    str(build / "PlanetsEarthComparison.dll"),
                    str(seed),
                    arm,
                    str(target),
                    *(["--continuity"] if args.continuity else []),
                    "--terrain-seed",
                    str(args.terrain_seed),
                    "--drift-profile",
                    args.drift_profile,
                ],
                check=True,
            )
            world = json.loads(target.read_text(encoding="utf-8"))
            if (
                world["seed"] != seed
                or world["arm"] != arm
                or (world.get("continuity") is not None) != args.continuity
                or world["terrain_seed"] != args.terrain_seed
                or world["terrain_profile"]
                != (args.drift_profile if arm == "drift" else "continental-v1")
                or world["age_years"] != AGE
                or set(world["groups"]) != set(GROUPS)
            ):
                raise ValueError(f"Unexpected history for seed {seed}, {arm}.")
            return seed, arm, world

        jobs = [(s, arm) for s in seeds for arm in ARMS]
        histories: Histories = {s: {} for s in seeds}
        with ThreadPoolExecutor(max_workers=min(args.workers, len(jobs))) as pool:
            for i, (s, arm, world) in enumerate(pool.map(run, jobs), 1):
                histories[s][arm] = world
                if i % 20 == 0 or i == len(jobs):
                    print(f"{i}/{len(jobs)} histories finished", flush=True)
        summary = render(histories, directory)
        if output.is_dir():
            output.rmdir()  # Fails safely if the directory acquired any files during the run.
        directory.rename(output)
    q = summary["stages"]["Sustained Digital"]
    print(
        f"Sustained Digital on {q['fixed']}/{len(seeds)} fixed worlds and {q['drift']}/{len(seeds)} drifting worlds."
    )
    print(output / "summary.md")


if __name__ == "__main__":
    main()
