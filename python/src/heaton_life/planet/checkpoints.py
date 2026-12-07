"""Portable, versioned planet saves. A .gz suffix selects compressed JSON."""

from __future__ import annotations

import gzip
import json
import math
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any, Never

from .engine import Engine

if TYPE_CHECKING:
    from .simulator import PlanetsSession


def dumps_world(world: Engine | PlanetsSession) -> str:
    """Serialize a detached checkpoint, preserving the displayed and integration years."""
    from .simulator import PlanetsSession

    if isinstance(world, PlanetsSession):
        stream = BytesIO()
        world.save(stream)
        return stream.getvalue().decode("utf-8")
    return json.dumps(world.snapshot(), separators=(",", ":"), allow_nan=False)


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("duplicate field in planet checkpoint")
    return record


def _reject_nonfinite(token: str) -> Never:
    raise ValueError(f"nonfinite number in planet checkpoint: {token}")


def _finite_float(token: str) -> float:
    value = float(token)
    if not math.isfinite(value):
        _reject_nonfinite(token)
    return value


def _record(text: str | bytes) -> dict[str, Any]:
    """Restore a world from UTF-8 JSON written by Python or C#."""
    data = json.loads(
        text,
        object_pairs_hook=_unique_fields,
        parse_constant=_reject_nonfinite,
        parse_float=_finite_float,
    )
    if not isinstance(data, dict):
        raise ValueError("a planet checkpoint must be a JSON object")  # noqa: TRY004 - invalid wire data
    return data


def loads_world(text: str | bytes) -> PlanetsSession:
    """Restore a playable world using the same Planets rules as the catalog."""
    from .simulator import PlanetsSession

    return PlanetsSession._from_recipe(_record(text))


def loads_research_world(text: str | bytes) -> Engine:
    """Restore an archived numbered research model using its recorded rules."""
    record = _record(text)
    if "format" in record:
        raise ValueError("Playable Planets checkpoint. Open it with the regular Planets command.")
    return Engine.restore(record)


def save_world(world: Engine | PlanetsSession, path: str | Path) -> None:
    """Atomically create or replace a JSON or gzip save in an existing directory."""
    target = Path(path)
    encoded = dumps_world(world).encode("utf-8")
    staging: Path | None = None
    try:
        with NamedTemporaryFile(dir=target.parent, delete=False) as staged:
            staging = Path(staged.name)
            if target.suffix.lower() == ".gz":
                with gzip.GzipFile(filename="", fileobj=staged, mode="wb", mtime=0) as stream:
                    stream.write(encoded)
            else:
                staged.write(encoded)
        staging.replace(target)
    finally:
        if staging is not None:
            staging.unlink(missing_ok=True)


def _read(path: str | Path) -> bytes:
    """Restore a JSON or gzip save. The embedded model version determines its rules."""
    source = Path(path)
    if source.suffix.lower() == ".gz":
        with gzip.open(source, "rb") as stream:
            return stream.read()
    return source.read_bytes()


def load_world(path: str | Path) -> PlanetsSession:
    """Open a playable world from JSON or gzip."""
    return loads_world(_read(path))


def load_research_world(path: str | Path) -> Engine:
    """Open a numbered research-model checkpoint from JSON or gzip."""
    return loads_research_world(_read(path))
