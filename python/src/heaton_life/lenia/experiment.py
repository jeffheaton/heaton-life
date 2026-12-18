"""Portable Lenia experiments. The manifest precedes two full-precision planes."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import struct
from typing import Any

import numpy as np
from numpy.typing import NDArray

from heaton_life.lenia.asymptotic import AsymptoticLenia
from heaton_life.lenia.base import LeniaBase
from heaton_life.lenia.catalog import _MAX_CELLS, _check_size, _read_json
from heaton_life.lenia.classic import ClassicLenia, LeniaSource
from heaton_life.lenia.flow import FlowLenia
from heaton_life.lenia.rule import LeniaRule, _finite
from heaton_life.lenia.transport import FlowEvent, FlowFields, FlowTransport

_MAGIC = b"HLENIA1\n"
_HEADER = struct.Struct("<8sI")
_MAX_MANIFEST = 65_536
MAX_EXPERIMENT_BYTES = _HEADER.size + _MAX_MANIFEST + 16 * _MAX_CELLS

_CLASSIC = "lenia-classic"
_ASYMPTOTIC = "lenia-asymptotic"
_FLOW = "lenia-flow"
_KEYS = {
    "version",
    "family",
    "width",
    "height",
    "generation",
    "start_generation",
    "seed",
    "rule",
    "state_length",
    "start_length",
    "state_sha256",
    "start_sha256",
}


def _integer(value: object, name: str, limit: int = 2_147_483_647) -> int:
    if type(value) is not int or not 0 <= value <= limit:
        raise ValueError(f"invalid Lenia {name}")
    return value


def _source(data: object) -> LeniaSource:
    required = {"id", "code", "name", "cname", "width", "height"}
    if not isinstance(data, dict) or set(data) not in (required, required | {"revision"}):
        raise ValueError("invalid Lenia source metadata")
    _check_size(data["width"], data["height"])
    for key in data.keys() - {"width", "height"}:
        if type(data[key]) is not str:
            raise ValueError(f"expected a string for source {key}")
        data[key].encode("utf-8")  # reject unpaired surrogates
    return LeniaSource(**data)


def _validate(field: NDArray[np.float64], family: str) -> None:
    if (
        not np.isfinite(field).all()
        or (family != _ASYMPTOTIC and field.min() < 0)
        or (family == _CLASSIC and field.max() > 1)
    ):
        raise ValueError(f"invalid {family} cells")


def _auxiliary_size(rule: LeniaRule, transport: FlowTransport, n: int) -> int:
    k = len(rule.interactions) if transport.mixing != "none" else 0
    total = (rule.channels + k + 2) * n + 2
    if total > _MAX_CELLS:
        raise ValueError("Flow fields exceed experiment cell limit")
    return total


def _encode_fields(density: NDArray[np.float64], fields: FlowFields) -> NDArray[np.float64]:
    fields.validate(density)
    parts = [density.ravel()]
    if fields.parameters is not None:
        parts.append(fields.parameters.ravel())
    parts.extend(
        (
            fields.walls.ravel().astype(np.float64),
            fields.resources.ravel(),
            np.array([fields.injected, fields.removed]),
        )
    )
    return np.concatenate(parts)


def _decode_fields(data: NDArray[np.float64], density: NDArray[np.float64]) -> FlowFields:
    h, w = density.shape[-2:]
    planes = data[:-2].reshape((-1, h, w))
    wall = planes[-2]
    if not np.all((wall == 0) | (wall == 1)):
        raise ValueError("invalid Flow obstacle mask")
    fields = FlowFields(
        planes[:-2] if len(planes) > 2 else None,
        wall.astype(bool),
        planes[-1],
        float(data[-2]),
        float(data[-1]),
    )
    fields.validate(density)
    return fields


def write_lenia_experiment(world: LeniaBase) -> bytes:
    """Capture a .hlenia experiment at a step boundary, without changing the world."""
    if isinstance(world, ClassicLenia):
        family = _CLASSIC
    elif isinstance(world, AsymptoticLenia):
        family = _ASYMPTOTIC
    elif isinstance(world, FlowLenia):
        family = _FLOW
    else:
        raise TypeError("expected a Classic, Asymptotic or Flow Lenia world")

    p = world.params
    _check_size(p.width, p.height)
    channels = world.rule.channels
    if channels * p.width * p.height > _MAX_CELLS:
        raise ValueError("oversized planar Lenia experiment")
    meta: dict[str, object] = {
        "version": 1 if world.rule.is_simple else 2,
        "family": family,
        "width": p.width,
        "height": p.height,
        "generation": _integer(world.generation, "generation"),
        "start_generation": _integer(world.start_generation, "start generation"),
        "seed": _integer(p.seed, "seed", 0xFFFFFFFF),
        "rule": world.rule.to_metadata(),
    }
    if isinstance(world, FlowLenia):
        meta["theta"] = world.params.theta
        if world.is_extended:
            _auxiliary_size(world.rule, world.transport, p.width * p.height)
            meta.update(
                version=3,
                transport=world.transport.to_dict(),
                events=[event.to_dict() for event in world.events],
            )
    if isinstance(world, ClassicLenia) and (origin := world.source_metadata) is not None:
        source = dataclasses.asdict(origin)
        if origin.revision is None:
            del source["revision"]
        _source(source)
        meta["source"] = source

    state, start = world.state, world.copy_start()
    payloads = []
    for key, field in (("state", state), ("start", start)):
        if field.shape != ((p.height, p.width) if channels == 1 else (channels, p.height, p.width)):
            raise ValueError(f"invalid {key} shape")
        _validate(field, family)
        if isinstance(world, FlowLenia) and world.is_extended:
            field = _encode_fields(field, world.capture_fields(start=key == "start"))
        raw = memoryview(np.ascontiguousarray(field, dtype="<f8")).cast("B")
        payloads.append(raw)
    return _pack_experiment(meta, payloads)


def _pack_experiment(meta: dict[str, object], payloads: list[memoryview]) -> bytes:
    for key, raw in zip(("state", "start"), payloads, strict=True):
        meta[key + "_length"] = len(raw)
    for key, raw in zip(("state", "start"), payloads, strict=True):
        meta[key + "_sha256"] = hashlib.sha256(raw).hexdigest()
    manifest = json.dumps(meta, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(manifest) > _MAX_MANIFEST:
        raise ValueError("Lenia experiment manifest exceeds 64 KiB")
    return b"".join((_HEADER.pack(_MAGIC, len(manifest)), manifest, *payloads))


def _unpack_manifest(data: bytes) -> tuple[dict[str, Any], int]:
    if not isinstance(data, bytes) or not _HEADER.size < len(data) <= MAX_EXPERIMENT_BYTES:
        raise ValueError("invalid Lenia experiment size")
    magic, count = _HEADER.unpack_from(data)
    boundary = _HEADER.size + count
    if magic != _MAGIC or not 1 <= count <= _MAX_MANIFEST or boundary >= len(data):
        raise ValueError("invalid Lenia experiment header")
    manifest = data[_HEADER.size : boundary]
    if manifest.startswith(b"\xef\xbb\xbf"):
        raise ValueError("unexpected Lenia manifest byte order mark")
    meta = _read_json(manifest)
    if type(meta) is not dict:
        raise ValueError("invalid Lenia experiment manifest")
    return meta, boundary


def _unpack_field(
    data: bytes, meta: dict[str, object], key: str, start: int, length: int
) -> NDArray[np.float64]:
    raw = memoryview(data)[start : start + length]
    if (
        _integer(meta[key + "_length"], key + " length") != length
        or hashlib.sha256(raw).hexdigest() != meta[key + "_sha256"]
    ):
        raise ValueError(f"invalid {key} length or SHA-256")
    values: NDArray[np.float64] = np.frombuffer(raw, dtype="<f8")
    return values


def read_lenia_experiment(data: bytes, *, memory_bytes: int | None = None) -> LeniaBase:
    """Read a private world, optionally bounding estimated simulation workspace before allocation."""
    meta, boundary = _unpack_manifest(data)
    if _integer(meta.get("version"), "version") not in (1, 2, 3):
        raise ValueError("unsupported Lenia experiment version")
    family = meta.get("family")
    if family not in (_CLASSIC, _ASYMPTOTIC, _FLOW):
        raise ValueError("unknown Lenia family")
    keys = _KEYS
    if family == _FLOW:
        keys = keys | {"theta"}
        if meta["version"] == 3:
            keys = keys | {"events", "transport"}
    if family == _CLASSIC and "source" in meta:
        keys = keys | {"source"}
    if meta.keys() != keys:
        raise ValueError("invalid Lenia experiment fields")
    width, height = meta["width"], meta["height"]
    _check_size(width, height)
    generation = _integer(meta["generation"], "generation")
    start_generation = _integer(meta["start_generation"], "start generation")
    seed = _integer(meta["seed"], "seed", 0xFFFFFFFF)
    raw_rule = meta["rule"]
    if not isinstance(raw_rule, dict) or "version" not in raw_rule:
        raise ValueError("expected a versioned Lenia rule")
    try:
        rule = LeniaRule.from_metadata(raw_rule)
    except TypeError as exc:
        raise ValueError("invalid Lenia rule") from exc
    transport = None
    if meta["version"] == 3:
        raw_transport = meta.get("transport")
        if (
            family != _FLOW
            or not isinstance(raw_transport, dict)
            or raw_transport.keys() != FlowTransport().to_dict().keys()
        ):
            raise ValueError("invalid Flow transport manifest")
        transport = FlowTransport.from_dict(raw_transport)
        transport.check(rule, (width, height))
    elif meta["version"] != (1 if rule.is_simple else 2) or (
        not rule.is_simple and family != _CLASSIC
    ):
        raise ValueError("Lenia experiment version or family disagrees with its rule")
    if width * height * rule.channels > _MAX_CELLS:
        raise ValueError("oversized planar Lenia experiment")
    size = (width, height)
    if memory_bytes is not None:
        need = (
            transport.estimate_bytes(rule, size)
            if transport is not None
            else rule.estimate_bytes(size)
        )
        if type(memory_bytes) is not int or need > memory_bytes:
            raise ValueError("experiment exceeds the workspace limit")
    if transport is None:
        params = rule.to_params(size=size)
        if family != _CLASSIC:
            params.require_default_profile()
    theta = _finite(meta["theta"], "theta") if family == _FLOW else None
    if theta is not None and theta <= 0:
        raise ValueError("theta must be positive")
    source = _source(meta["source"]) if "source" in meta else None
    count = width * height * rule.channels
    auxiliary: dict[str, FlowFields] = {}
    length = 8 * (count if transport is None else _auxiliary_size(rule, transport, width * height))
    if len(data) != boundary + 2 * length:
        raise ValueError("invalid Lenia experiment payload length")

    def plane(key: str, start: int) -> NDArray[np.float64]:
        shape = (height, width) if rule.channels == 1 else (rule.channels, height, width)
        values = _unpack_field(data, meta, key, start, length)
        field = values[:count].reshape(shape)
        if transport is not None:
            auxiliary[key] = _decode_fields(values[count:], field)
        _validate(field, family)
        return field

    state = plane("state", boundary)
    start = plane("start", boundary + length)
    world: LeniaBase
    if transport is not None:
        assert theta is not None
        flow = FlowLenia.from_rule(
            rule,
            size=size,
            init=start,
            seed=seed,
            theta=theta,
            transport=transport,
            parameters=auxiliary["start"].parameters,
        )
        flow._start_generation = start_generation
        flow.restore_fields(auxiliary["start"], start=True)
        flow.restore_frame(state, generation, auxiliary["state"])
        events = meta["events"]
        if not isinstance(events, list) or len(events) > 128:
            raise ValueError("invalid Flow schedule")
        for row in events:
            if not isinstance(row, dict) or row.keys() != {
                "kind",
                "x",
                "y",
                "channel",
                "amount",
                "seed",
                "generation",
            }:
                raise ValueError("incomplete Flow event")
            event = FlowEvent.from_dict(row)
            if flow.events and event.generation < flow.events[-1].generation:
                raise ValueError("events must be ordered")
            flow.schedule(event)
        return flow
    if family == _CLASSIC:
        world = ClassicLenia.from_rule(rule, size=size, init=start, seed=seed)
        world._origin = source
    else:
        if theta is None:
            world = AsymptoticLenia(size=size, init=start, radius=rule.radius, seed=seed)
        else:
            world = FlowLenia(size=size, init=start, radius=rule.radius, seed=seed, theta=theta)
        world.reconfigure(rule)
    world._start_generation = start_generation
    world.set_state(state, generation, keep_start=True)
    return world
