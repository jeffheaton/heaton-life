"""Check current sample replays or compare archived fixed-terrain histories."""

import argparse
import gzip
import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
AGE = 4_540_000_000
SEEDS = range(20001, 20101)
EARLY = ("habitable", "microbial", "complex_cells", "multicellular")


def digest(value: object) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def observed(
    world: dict[str, Any], seed: int, arm: str, drift_profile: str = "plate-drift-v1"
) -> dict[str, Any]:
    profile = drift_profile if arm == "drift" else "continental-v1"
    config = (
        world["seed"],
        world["age_years"],
        world["arm"],
        world["terrain_seed"],
        world["terrain_profile"],
    )
    if config != (seed, AGE, arm, 77003, profile):
        raise ValueError(
            f"Unexpected starting conditions or cutoff for {arm} seed {seed}: {config}"
        )
    return {
        "seed": seed,
        "early": [world["milestones"][key] for key in EARLY],
        "tech": [world["peak_level"], world["final_level"], world["first_level"][1:]],
        "groups": {
            group: [
                g["appeared"],
                g["established"],
                g["living_species"] > 0,
                g["peak_level"],
                g["final_level"],
                g["max_digital_updates"],
                g["qualified_online_at_cutoff"],
                g["ten_at_cutoff"],
            ]
            for group, g in world["groups"].items()
        },
        "qualified": {
            identity: [s["group"], s["first_qualified"]]
            for identity, s in world["linked_species"].items()
            if s["first_qualified"] is not None
        },
        "online": sorted(int(i) for i, s in world["linked_species"].items() if s["last"] == AGE),
    }


def archived(world: dict[str, Any], seed: int) -> dict[str, Any]:
    if (world["seed"], world["age_years"], world["opening_year"]) != (seed, AGE, 0):
        raise ValueError(f"Unexpected archived history for seed {seed}")
    ecology = world["ecology"]
    ages = [
        ecology[key]
        for key in (
            "habitable_year",
            "microbial_year",
            "complex_cells_year",
            "complex_multicellularity_year",
        )
    ]
    first = {e["level"]: e["year"] for e in world["first_evidence_by_level"] if e}
    continuity = world["continuity_by_group"]
    return {
        "seed": seed,
        "early": [age if age >= 0 else None for age in ages],
        "tech": [
            world["peak_level"],
            world["current_level"],
            [first.get(i) for i in range(1, 11)],
        ],
        "groups": {
            group: [
                g["appeared"],
                g["established"],
                g["survived"],
                g["peak_level"],
                g["current_level"],
                continuity[group]["max_species_digital_updates"],
                continuity[group]["qualified_species_operating_at_cutoff"] > 0,
                continuity[group]["networked_species_ten_updates_at_cutoff"] > 0,
            ]
            for group, g in world["groups"].items()
        },
        "qualified": {
            str(s["species_id"]): [
                s["group"],
                s["first_sustained_digital"]["through_year"],
            ]
            for s in world["cognition"]["species"]
            if s["first_sustained_digital"]
        },
        "online": sorted(
            {s["species_id"] for s in world["settlements"] if s["current_level"] >= 9}
        ),
    }


def check_digest(label: str, actual: object, expected: str) -> None:
    result = digest(actual)
    if result != expected:
        raise ValueError(f"{label} changed: expected {expected}, observed {result}")


def controls(directory: Path, expected: dict[str, Any]) -> None:
    if (directory / "histories").is_dir():
        directory = directory / "histories"
    rows = [
        observed(json.loads((directory / f"fixed-{s}.json").read_text()), s, "fixed") for s in SEEDS
    ]
    check_digest("100 fixed histories", rows, expected["fixed_controls_sha256"])
    print("100 fixed-terrain histories matched the original benchmark.")


def archive(path: Path, expected: dict[str, Any]) -> None:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    if h.hexdigest() != expected["archive_sha256"]:
        raise ValueError("The supplied archive differs from the accepted benchmark.")
    with tarfile.open(path) as data:
        rows = []
        for seed in SEEDS:
            member = data.extractfile(f"combined/{seed}.json.gz")
            if member is None:
                raise ValueError(f"Missing archived history for seed {seed}")
            with member:
                rows.append(archived(json.loads(gzip.decompress(member.read())), seed))
    check_digest("archived fixed histories", rows, expected["fixed_controls_sha256"])
    print("The original 100 archived histories independently reproduced the reference digest.")


def smoke(expected: dict[str, Any], runner: Path | None) -> None:
    with tempfile.TemporaryDirectory(prefix="planets-earth-check-") as name:
        work = Path(name)
        if runner is None:
            project = HERE / "PlanetsEarthComparison.csproj"
            subprocess.run(
                [
                    "dotnet",
                    "build",
                    str(project),
                    "-c",
                    "Release",
                    "--nologo",
                    "--artifacts-path",
                    str(work / "build"),
                    "-o",
                    str(work / "bin"),
                ],
                check=True,
            )
            runner = work / "bin" / "PlanetsEarthComparison.dll"
        for case in expected["sample"]:
            seed, arm = case["seed"], case["arm"]
            output = work / f"{arm}-{seed}.json"
            profile = case.get("drift_profile", "plate-drift-v1")
            command = [
                "dotnet",
                str(runner),
                str(seed),
                arm,
                str(output),
                "--drift-profile",
                profile,
            ]
            if expected.get("continuity"):
                command.append("--continuity")
            subprocess.run(command, check=True)
            world = json.loads(output.read_text())
            row = observed(world, seed, arm, profile)
            if "model" in expected and world.get("model") != expected["model"]:
                raise ValueError(f"Expected {expected['model']}, got {world.get('model')}")
            if expected.get("continuity"):
                row["continuity"] = world["continuity"]
            if "planetary" in case and world["planetary"] != case["planetary"]:
                raise ValueError(f"{arm} {seed} changed Planetary continuity: {world['planetary']}")
            groups = sorted({v[0] for v in row["qualified"].values()})
            if groups != case["qualified_groups"] or world["journal_crossings"] != case["closures"]:
                raise ValueError(
                    f"{arm} {seed}: {groups} qualified, "
                    f"{world['journal_crossings']} occupied bridges closed"
                )
            check_digest(f"{arm} {seed}", row, case["history_sha256"])
            print(f"{profile if arm == 'drift' else arm} {seed}: matched")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    sample = commands.add_parser("smoke", help="check representative histories against their model")
    sample.add_argument(
        "--sample",
        type=Path,
        default=HERE / "current-sample.json",
        help="Use a saved sample with a matching runner",
    )
    sample.add_argument("--runner", type=Path, help="use an existing Release runner DLL")
    full = commands.add_parser("controls", help="verify all 100 fixed-arm JSON histories")
    full.add_argument("directory", type=Path)
    original = commands.add_parser("archive", help="verify provenance against the original raw TAR")
    original.add_argument("path", type=Path)
    args = parser.parse_args()
    expected = json.loads((HERE / "reference.json").read_text())
    if args.command == "controls":
        controls(args.directory, expected)
    elif args.command == "archive":
        archive(args.path, expected)
    else:
        smoke(json.loads(args.sample.read_text()), args.runner)


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        ValueError,
        KeyError,
        subprocess.CalledProcessError,
        tarfile.TarError,
    ) as error:
        sys.exit(f"Verification failed: {error}")
