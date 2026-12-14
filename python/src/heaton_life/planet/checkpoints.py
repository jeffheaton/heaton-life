"""Portable, versioned planet saves. A .gz suffix selects compressed JSON."""

from __future__ import annotations

import gzip
import json
import math
import re
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any, BinaryIO, Never

from .engine import Engine

if TYPE_CHECKING:
    from collections.abc import Callable

    from .simulator import PlanetsSession


# Bounds for playable recipes in spec/planets.md. Research snapshots contain the full
# simulated state and have their own readers.
MAX_REPLAY_BYTES = 16 * 1024 * 1024
MAX_REPLAY_DEPTH = 64
_REPLAY_TOO_LARGE = "The planet replay exceeds 16 MiB after decompression."


class _GzipSource:
    """Return the two sniffed bytes to GzipFile even when the caller cannot seek."""

    def __init__(self, header: bytes, source: BinaryIO) -> None:
        self.header = header
        self.source = source

    def read(self, size: int, /) -> bytes:
        head, self.header = self.header[:size], self.header[size:]
        return head + self.source.read(size - len(head))

    def seek(self, offset: int, /) -> int:
        raise OSError("Replay input is forward-only.")


def _read_replay(source: BinaryIO) -> bytes:
    # Binary streams may return a short read. Bound each request, including the final
    # byte needed to tell a full-sized recipe from an oversized one.
    header = source.read(1) + source.read(1)
    if header == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=_GzipSource(header, source), mode="rb") as decoded:
            return _read_bounded(decoded.read)
    return _read_bounded(source.read, header)


def _read_bounded(read: Callable[[int], bytes], prefix: bytes = b"") -> bytes:
    data = bytearray(prefix)
    while block := read(min(64 * 1024, MAX_REPLAY_BYTES + 1 - len(data))):
        if len(data) + len(block) > MAX_REPLAY_BYTES:
            raise ValueError(_REPLAY_TOO_LARGE)
        data.extend(block)
    return bytes(data)


def _replay_record(data: str | bytes) -> dict[str, Any]:
    if len(data) > MAX_REPLAY_BYTES:
        raise ValueError(_REPLAY_TOO_LARGE)
    if isinstance(data, str):
        if len(data.encode()) > MAX_REPLAY_BYTES:
            raise ValueError(_REPLAY_TOO_LARGE)
        text = data.removeprefix("\ufeff")
    else:
        text = data.decode("utf-8-sig")
    # Skip escaped characters, including escaped quotes. Let json.loads check the
    # grammar, but never ask it to recursively construct an overly deep structure.
    depth = 0
    quoted = False
    for token in re.finditer(r'\\.|["{}\[\]]', text):
        c = token[0]
        if c == '"':
            quoted = not quoted
        elif not quoted and c in ("{", "["):
            depth += 1
            if depth > MAX_REPLAY_DEPTH:
                raise ValueError("The planet replay exceeds 64 levels of JSON nesting.")
        elif not quoted and c in ("}", "]"):
            depth -= 1
            if depth < 0:
                raise ValueError("Unexpected closing delimiter in planet replay.")
    return _record(text)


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

    return PlanetsSession._from_recipe(_replay_record(text))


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
    from .simulator import PlanetsSession

    return PlanetsSession.load(path)


def load_research_world(path: str | Path) -> Engine:
    """Open a numbered research-model checkpoint from JSON or gzip."""
    return loads_research_world(_read(path))
