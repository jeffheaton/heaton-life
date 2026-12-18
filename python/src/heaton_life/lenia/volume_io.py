"""Chan volume records, bundled stereolenia and full-precision 3D .hlenia files."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from functools import lru_cache
from importlib.resources import files

import numpy as np
from numpy.typing import NDArray

from heaton_life.init.rle import _walk
from heaton_life.lenia.catalog import (
    _MAX_BYTES,
    _MAX_SIDE,
    _expand,
    _heading,
    _metadata,
    _parse_rule,
    _read_json,
    _record_json,
    _single,
    encode_lenia_cells,
)
from heaton_life.lenia.experiment import (
    _CLASSIC,
    _KEYS,
    _integer,
    _pack_experiment,
    _unpack_field,
    _unpack_manifest,
    _validate,
)
from heaton_life.lenia.rule import _MAX_WORLD_BYTES, LeniaRule
from heaton_life.lenia.volume import (
    DEFAULT_VOLUME_SIZE,
    XYZ,
    LeniaVolume,
    _check_extent,
    _check_volume,
)

_FAMILY = "lenia-classic-3d"
_CATALOG_SHA256 = "e678520127af498c28f06398f7ff922cb39fb5f3688fe01e35c97588322cfe72"


def _measure_volume(text: str) -> XYZ:
    """Bound each axis, then check the padded total before allocating cells."""
    if (
        not isinstance(text, str)
        or len(text) > _MAX_BYTES
        or not text.isascii()
        or not text.endswith("!")
        or text.count("!") != 1
        or re.search(r"\s", text)
        or not 1 <= text.count("%") < _MAX_SIDE
    ):
        raise ValueError("3D cells need bounded ASCII slices separated by % and a final !")
    width = height = 0
    planes = text[:-1].split("%")
    for body in planes:
        # The terminal ! also rejects a count immediately before %.
        for x, y, length, state in _walk(body + "!", True, chan_limit=_MAX_SIDE):
            if state < 0:
                height = max(height, y)
            else:
                width = max(width, x + length)
    size = width, height, len(planes)
    _check_extent(size)
    return size


def decode_volume_cells(text: str) -> NDArray[np.uint8]:
    """Read Chan slices, padding each short row or plane with zeros."""
    width, height, depth = _measure_volume(text)
    result = np.empty((depth, height, width), dtype=np.uint8)
    for z, body in enumerate(text[:-1].split("%")):
        result[z] = _expand(body + "!", width, height)
    return result


def encode_volume_cells(cells: NDArray[np.uint8]) -> str:
    """Preserve the extent of each axis, including empty boundary slices."""
    if not isinstance(cells, np.ndarray) or cells.ndim != 3 or cells.dtype != np.uint8:
        raise ValueError("expected a 3D byte array")
    _check_extent(cells.shape[::-1])
    if len(cells) < 2:
        raise ValueError("Chan 3D interchange requires at least two slices")
    planes = []
    total = 0
    for plane in cells:
        encoded = encode_lenia_cells(plane)
        total += len(encoded)
        if total > _MAX_BYTES:
            raise ValueError("3D cells exceed 4 MiB")
        planes.append(encoded[:-1])
    return "%".join(planes) + "!"


@dataclass(frozen=True)
class LeniaVolumeSpecimen:
    """A single Chan 3D crop and its rule. Catalog IDs retain the original row index."""

    code: str
    name: str
    cname: str
    rule: LeniaRule
    width: int
    height: int
    depth: int
    cells: str = field(repr=False)
    source_index: int | None = None

    @property
    def id(self) -> str | None:
        return None if self.source_index is None else f"chan3d-{self.source_index:03d}"

    @property
    def size(self) -> XYZ:
        return self.width, self.height, self.depth

    def decode(self) -> NDArray[np.uint8]:
        crop = decode_volume_cells(self.cells)
        if crop.shape != self.size[::-1]:
            raise ValueError("3D record dimensions do not match cells")
        return crop

    def initial_state(
        self, size: XYZ = DEFAULT_VOLUME_SIZE, *, memory_bytes: int = _MAX_WORLD_BYTES
    ) -> NDArray[np.float64]:
        """Center on all three axes at native scale, with floor rounding."""
        _check_volume(size, self.rule, memory_bytes)
        if any(n > limit for n, limit in zip(self.size, size, strict=True)):
            raise ValueError("3D crop does not fit the requested board")
        axes = tuple(
            slice((n - k) // 2, (n - k) // 2 + k) for n, k in zip(size, self.size, strict=True)
        )
        out = np.zeros(size[::-1], dtype=np.float64)
        out[axes[::-1]] = self.decode().astype(np.float64) / 255.0
        return out

    def create_world(
        self, size: XYZ = DEFAULT_VOLUME_SIZE, *, memory_bytes: int = _MAX_WORLD_BYTES
    ) -> LeniaVolume:
        start = self.initial_state(size, memory_bytes=memory_bytes)
        return LeniaVolume(size, self.rule, start, source_id=self.id, memory_bytes=memory_bytes)


def _record(raw: object, index: int | None = None) -> LeniaVolumeSpecimen:
    row = _metadata(raw)
    if row.get("code", "").startswith(">"):
        raise ValueError("a heading cannot be a 3D specimen")
    rule, _, _ = _parse_rule(row.get("params"))
    cells = _single(row.get("cells"), "cells")
    if not isinstance(cells, str) or not cells:
        raise ValueError("3D cells must be a string")
    return LeniaVolumeSpecimen(
        row.get("code", ""),
        row.get("name", ""),
        row.get("cname", ""),
        rule,
        *_measure_volume(cells),
        cells,
        index,
    )


@dataclass(frozen=True)
class LeniaVolumeCatalog:
    """The independent animals3D.json collection, including repeated and unnamed entries."""

    entries: tuple[LeniaVolumeSpecimen, ...]
    sha256: str
    revision: str = "adfc542939266de7f4bb7ebb552e8499701ee107"

    @classmethod
    @lru_cache(maxsize=1)
    def builtin(cls) -> LeniaVolumeCatalog:
        raw = files("heaton_life.lenia").joinpath("data/animals3D.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != _CATALOG_SHA256:
            raise ValueError("unexpected 3D catalog checksum")
        rows = _read_json(raw)
        if not isinstance(rows, list) or len(rows) != 47:
            raise ValueError("invalid 3D Lenia inventory")
        path: list[tuple[str, str]] = []
        items = tuple(_record(row, i) for i, row in enumerate(rows) if not _heading(row, path))
        if len(items) != 36:
            raise ValueError("incomplete 3D Lenia inventory")
        return cls(items, _CATALOG_SHA256)

    def get(self, specimen_id: str) -> LeniaVolumeSpecimen:
        for record in self.entries:
            if record.id == specimen_id:
                return record
        raise KeyError(specimen_id)


def read_volume_specimen(data: str | bytes) -> LeniaVolumeSpecimen:
    """Read one Chan 3D object, rejecting 2D patterns and multichannel records."""
    item = _record(_single(_read_json(data), "specimen"))
    for record in LeniaVolumeCatalog.builtin().entries:
        if (
            item.code == record.code
            and item.name == record.name
            and item.cname == record.cname
            and item.size == record.size
            and item.rule == record.rule
            and item.rule.time_steps == record.rule.time_steps
            and np.array_equal(item.decode(), record.decode())
        ):
            return record
    return item


def write_volume_specimen(
    item: LeniaVolumeSpecimen | LeniaVolume,
    *,
    selection: tuple[XYZ, XYZ] | None = None,
) -> str:
    """Export a Chan record. Live worlds are quantized to bytes, with round-to-even ties."""
    if isinstance(item, LeniaVolumeSpecimen):
        if selection is not None:
            raise ValueError("selection requires a live 3D world")
        return _record_json(
            encode_volume_cells(item.decode()), item.rule, item.code, item.name, item.cname
        )
    if not isinstance(item, LeniaVolume):
        raise TypeError("expected a 3D Lenia world or specimen")
    values = item.state if selection is None else item.extract(*selection)
    _validate(values, _CLASSIC)
    cells = encode_volume_cells(np.rint(values * 255).astype(np.uint8))
    return _record_json(cells, item.rule, "", "", "")


def write_lenia_volume(world: LeniaVolume) -> bytes:
    """Capture both unquantized 3D fields at a generation boundary."""
    if not isinstance(world, LeniaVolume):
        raise TypeError("expected a 3D Lenia world")
    meta: dict[str, object] = {
        "version": 4,
        "family": _FAMILY,
        "width": world.width,
        "height": world.height,
        "depth": world.depth,
        "generation": world.generation,
        "start_generation": world.start_generation,
        "seed": 0,
        "rule": world.rule.to_metadata(),
    }
    if world.source_id is not None:
        meta["source_id"] = world.source_id
    arrays = []
    for values in (world.state, world.copy_start()):
        if values.shape != world.size[::-1]:
            raise ValueError("invalid 3D field shape")
        _validate(values, _CLASSIC)
        arrays.append(memoryview(np.ascontiguousarray(values, dtype="<f8")).cast("B"))
    return _pack_experiment(meta, arrays)


def read_lenia_volume(data: bytes, *, memory_bytes: int = _MAX_WORLD_BYTES) -> LeniaVolume:
    """Read a version 4 .hlenia volume after validating both payloads."""
    meta, boundary = _unpack_manifest(data)
    keys = _KEYS | {"depth"}
    if "source_id" in meta:
        keys.add("source_id")
        if not isinstance(meta["source_id"], str):
            raise ValueError("invalid 3D source metadata")
    if (
        meta.keys() != keys
        or meta["family"] != _FAMILY
        or _integer(meta["version"], "version") != 4
        or _integer(meta["seed"], "seed") != 0
    ):
        raise ValueError("expected a 3D Classic Lenia experiment")
    raw = meta["rule"]
    if not isinstance(raw, dict) or raw.get("version") != 1:
        raise ValueError("expected a version 1 Classic rule")
    try:
        rule = LeniaRule.from_metadata(raw)
    except TypeError as exc:
        raise ValueError("invalid 3D Classic rule") from exc
    size = meta["width"], meta["height"], meta["depth"]
    _check_volume(size, rule, memory_bytes)
    generation = _integer(meta["generation"], "generation")
    start_generation = _integer(meta["start_generation"], "start generation")
    length = 8 * size[0] * size[1] * size[2]
    if len(data) != boundary + 2 * length:
        raise ValueError("invalid 3D experiment length")
    current = _unpack_field(data, meta, "state", boundary, length).reshape(size[::-1])
    start = _unpack_field(data, meta, "start", boundary + length, length).reshape(size[::-1])
    _validate(current, _CLASSIC)
    world = LeniaVolume(
        size, rule, start, source_id=meta.get("source_id"), memory_bytes=memory_bytes
    )
    world._start_generation = start_generation
    world.set_state(current, generation)
    return world
