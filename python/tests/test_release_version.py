"""Check synchronized source versions and the download for the latest dated release."""

import re
import tomllib
from pathlib import Path

import heaton_life
from heaton_life import version

REPO = Path(__file__).resolve().parents[2]


def _one(pattern: str, path: str) -> str:
    matches = re.findall(pattern, (REPO / path).read_text(encoding="utf-8"))
    assert len(matches) == 1, f"{path}: expected one match for {pattern!r}, found {matches}"
    return str(matches[0])


def test_every_version_place_agrees() -> None:
    pyproject = tomllib.loads((REPO / "python/pyproject.toml").read_text(encoding="utf-8"))
    places = {
        "python/pyproject.toml": pyproject["project"]["version"],
        "heaton_life.__version__": heaton_life.__version__,
        "heaton_life.version.VERSION": version.VERSION,
        "HeatonLife.Core.csproj <Version>": _one(
            r"<Version>([^<]+)</Version>", "dotnet/src/HeatonLife.Core/HeatonLife.Core.csproj"
        ),
        "Version.cs Version": _one(
            r'public const string Version = "([^"]+)";', "dotnet/src/HeatonLife.Core/Version.cs"
        ),
    }
    assert len(set(places.values())) == 1, places


def test_readme_links_the_latest_release() -> None:
    # During playtesting the source can be ahead of the published DLL. The .NET
    # release workflow requires the link to catch up before packing the README.
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    release = re.search(r"^## (\d+\.\d+\.\d+) \(\d{4}-\d{2}-\d{2}\)", changelog, re.MULTILINE)
    assert release, "Missing dated release in CHANGELOG.md"
    filename = f"heaton-life-dotnet-{release[1]}.zip"
    readme = (REPO / "dotnet/README.md").read_text(encoding="utf-8")
    assert f"[`{filename}`](https://data.heatonresearch.com/library/{filename})" in readme
    assert readme.count("heaton-life-dotnet-") == 2
