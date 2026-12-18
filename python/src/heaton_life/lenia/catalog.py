"""Bert Chan's 2D Lenia records and bundled catalog (spec/lenia-catalog.md)."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from collections.abc import Callable, Iterable
from concurrent.futures import CancelledError
from functools import cached_property, lru_cache
from importlib.resources import files
from itertools import groupby
from typing import Any

import numpy as np
from numpy.typing import NDArray

from heaton_life.init.patterns import stamp
from heaton_life.init.rle import _run, _walk, place
from heaton_life.lenia.classic import ClassicLenia
from heaton_life.lenia.rule import LeniaRule, _finite

_MAX_BYTES = 4 * 1024 * 1024
_MAX_SIDE = 4096
_MAX_CELLS = 4_194_304
_MAX_RECORDS = 4096
_MAX_CATALOG_CELLS = 16_777_216
_EXCLUDED = {"SmoothLife", "Conway's Game of Life"}


def _check_size(width: int, height: int) -> None:
    if (
        type(width) is not int
        or type(height) is not int
        or not 1 <= width <= _MAX_SIDE
        or not 1 <= height <= _MAX_SIDE
        or width * height > _MAX_CELLS
    ):
        raise ValueError(f"invalid or oversized Lenia grid: {width} x {height}")


def _measure_runs(text: str) -> tuple[int, int]:
    """Account for explicit dead runs and empty rows before allocating the crop."""
    if (
        not isinstance(text, str)
        or len(text) > _MAX_BYTES
        or not text.isascii()
        or not text.endswith("!")
        or text.count("!") != 1
        or re.search(r"\s", text)
    ):
        raise ValueError("cells must be bounded ASCII runs with one final ! and no whitespace")
    width = 0
    for x, y, count, state in _walk(text, True, chan_limit=_MAX_SIDE):
        if state < 0:
            _check_size(width, y)
            return width, y
        width = max(width, x + count)
        if width > _MAX_SIDE or y >= _MAX_SIDE:
            raise ValueError("cells exceed dimension limit")
    raise ValueError("missing cells terminator")


# Cap retained input and decoded payload separately. A digest in a manifest
# is an assertion to verify, never a trusted cache key for external records.
_CACHE_LIMIT = 64 * 1024
_cached_size = lru_cache(maxsize=128)(_measure_runs)


def _measure(text: str) -> tuple[int, int]:
    if type(text) is str and len(text) <= _CACHE_LIMIT:
        return _cached_size(text)
    return _measure_runs(text)


def _expand(text: str, width: int, height: int) -> NDArray[np.uint8]:
    grid = np.zeros((height, width), dtype=np.uint8)
    for x, y, length, state in _walk(text, True, chan_limit=_MAX_SIDE):
        if state > 0:
            grid[y, x : x + length] = state
    return grid


@lru_cache(maxsize=128)
def _decoded_bytes(text: str, width: int, height: int) -> bytes:
    return _expand(text, width, height).tobytes()


def decode_lenia_cells(text: str) -> NDArray[np.uint8]:
    """Decode a Chan RLE body to a fresh, right-zero-padded (height, width) byte grid."""
    width, height = _measure(text)
    if type(text) is str and max(len(text), width * height) <= _CACHE_LIMIT:
        pixels = _decoded_bytes(text, width, height)
        return np.frombuffer(pixels, dtype=np.uint8).reshape(height, width).copy()
    return _expand(text, width, height)


def encode_lenia_cells(grid: NDArray[np.uint8]) -> str:
    """Encode a 2D byte crop, including blank borders, as Chan's extended RLE."""
    if not isinstance(grid, np.ndarray) or grid.ndim != 2 or grid.dtype != np.uint8:
        raise ValueError("cells must be a 2D uint8 array")
    height, width = grid.shape
    _check_size(width, height)
    rows = []
    length = 0
    for row in grid:
        runs = groupby(row.tobytes())
        text = "".join(_run(len(list(group)), value, True) for value, group in runs)
        length += len(text) + 1  # row separator or final !
        if length > _MAX_BYTES:
            raise ValueError("Lenia cells exceed 4 MiB")
        rows.append(text)
    return "$".join(rows) + "!"


@dataclasses.dataclass(frozen=True)
class LeniaSpecimen:
    """A single Chan record, including its original T and ring-weight spelling."""

    code: str
    name: str
    cname: str
    rule: LeniaRule
    time_steps: float
    ring_text: str
    width: int
    height: int
    cells: str = dataclasses.field(repr=False)
    id: str | None = None
    source_index: int | None = None
    taxonomy: tuple[str, ...] = ()
    cells_sha256: str | None = None
    taxonomy_cnames: tuple[str, ...] = ()
    extra_planes: tuple[str, ...] = dataclasses.field(default=(), repr=False)

    @property
    def is_supported(self) -> bool:
        """Whether Classic implements this specimen's rule."""
        return self.rule.is_supported

    def decode(self) -> NDArray[np.uint8]:
        """Decode on demand and check the bundled crop's identity before use."""
        planes = (self.cells, *self.extra_planes)
        if len(planes) != self.rule.channels or self.width * self.height * len(planes) > _MAX_CELLS:
            raise ValueError("invalid channel layout")
        if any(_measure(body) != (self.width, self.height) for body in planes):
            raise ValueError(f"{self.id}: cells do not match the catalog manifest")
        crop = (
            decode_lenia_cells(self.cells)
            if not self.extra_planes
            else np.stack([decode_lenia_cells(p) for p in planes])
        )
        if self.cells_sha256 and hashlib.sha256(crop).hexdigest() != self.cells_sha256:
            raise ValueError(f"{self.id}: cells do not match the catalog manifest")
        return crop

    def initial_state(self, size: tuple[int, int] = (256, 256)) -> NDArray[np.float64]:
        """Place the native crop on a blank field without constructing the simulator."""
        width, height = size
        _check_size(width, height)
        if 2 * self.rule.radius + 1 > min(width, height):
            raise ValueError(f"radius {self.rule.radius} does not fit {width} x {height}")
        if width * height * self.rule.channels > _MAX_CELLS:
            raise ValueError("oversized planar Lenia world")
        if not self.rule.is_simple:
            self.rule.to_params(size=size)
        crop = self.decode()
        field = place(crop, size) if crop.ndim == 2 else np.stack([place(p, size) for p in crop])
        return field.astype(np.float64) / 255.0

    def stamp(
        self,
        world: ClassicLenia,
        x: int,
        y: int,
        *,
        allow_mismatch: bool = False,
        adopt_rule: bool = False,
    ) -> None:
        """Stamp onto a Classic torus, retaining the clock and reset point.

        Choose allow_mismatch to keep a different destination rule, or adopt_rule
        to apply this specimen's rule and cells as one edit.
        """
        if not isinstance(world, ClassicLenia):
            raise TypeError("only a Classic Lenia world can accept a Lenia specimen")
        if self.rule.channels != world.rule.channels:
            raise ValueError("stamping requires matching channel counts")
        if allow_mismatch and adopt_rule:
            raise ValueError("choose either allow_mismatch or adopt_rule")
        if world.rule != self.rule and not (allow_mismatch or adopt_rule):
            raise ValueError(
                "different Classic Lenia rule; choose allow_mismatch=True or adopt_rule=True"
            )
        target = world.state.copy() if adopt_rule else world.state
        crop = self.decode().astype(np.float64) / 255.0
        if target.ndim == 2:
            stamp(target, crop, x, y, torus=True)
        else:
            for plane, body in zip(target, crop, strict=True):
                stamp(plane, body, x, y, torus=True)
        if adopt_rule:
            world.reconfigure(self.rule)
            world._state = target

    def create_world(self, size: tuple[int, int] = (256, 256)) -> ClassicLenia:
        """Open on a blank torus, centered at native scale, with this crop as Reset."""
        self.rule.require_supported()
        world = ClassicLenia.from_rule(self.rule, size=size, init=self.initial_state(size))
        world._chan_source = self
        return world


def _single(item: object, field: str) -> object:
    if isinstance(item, list):
        if len(item) != 1:
            raise ValueError(f"{field} requires exactly one record, channel or kernel")
        return item[0]
    return item


def _parse_rule(params: object, *, excluded: bool = False) -> tuple[LeniaRule, float, str]:
    params = _single(params, "params")
    required = {"R", "T", "b", "m", "s", "kn", "gn"}
    if not isinstance(params, dict) or not required <= params.keys():
        raise ValueError("params requires R, T, b, m, s, kn, gn")
    extra = params.keys() - required - {"h", "r", "c"}
    if extra:
        raise ValueError(f"unsupported params: {sorted(extra)}")
    channels = params.get("c", [0, 0])
    if channels != [0, 0] or any(type(c) is not int for c in channels):
        raise ValueError("only c=[0,0] is supported")
    if any(_finite(params.get(key, 1), key) != 1 for key in ("h", "r")):
        raise ValueError("only h=1 and r=1 are supported")
    steps = _finite(params["T"], "T")
    if steps <= 0:
        raise ValueError("T must be positive")
    rings = params["b"]
    weights = LeniaRule.parse_weights(rings)
    # Only the excluded Conway section may use kn=4. Validate its other
    # fields with the common rule validator. These rows never enter the catalog.
    kernel = params["kn"]
    rule = LeniaRule(
        radius=params["R"],
        mu=_finite(params["m"], "m"),
        sigma=_finite(params["s"], "s"),
        dt=1 / steps,
        weights=weights,
        time_steps=steps,
        ring_text=rings,
        kernel_id=1 if excluded and type(kernel) is int and kernel == 4 else kernel,
        growth_id=params["gn"],
    )
    return rule, steps, rings


def _metadata(row: object) -> dict[str, Any]:
    if not isinstance(row, dict) or not row:
        raise ValueError("expected a Lenia object")
    extra = row.keys() - {"code", "name", "cname", "params", "cells"}
    if extra:
        raise ValueError(f"unsupported record fields: {sorted(extra)}")
    for key in ("code", "name", "cname"):
        value = row.get(key, "")
        if not isinstance(value, str) or re.search(r"[\ud800-\udfff]", value):
            raise ValueError(f"{key} must be a string")
    return row


def _heading(row: object, path: list[tuple[str, str]]) -> bool:
    """Update the heading stack, dropping any previous descendants."""
    if not isinstance(row, dict):
        return False
    code = row.get("code")
    if not isinstance(code, str) or not code.startswith(">"):
        return False
    _metadata(row)
    if not re.fullmatch(r">([1-9]|1[0-6])", code) or int(code[1:]) > len(path) + 1:
        raise ValueError("heading code must be >1 through >16 with no missing levels")
    if not row.get("name") or "params" in row or "cells" in row:
        raise ValueError("a heading needs a name and cannot have params or cells")
    path[int(code[1:]) - 1 :] = [(row["name"], row.get("cname", ""))]
    return True


def _record(
    row: object, entry: dict[str, Any] | None = None, *, excluded: bool = False
) -> LeniaSpecimen:
    row = _metadata(row)
    if row.get("code", "").startswith(">"):
        raise ValueError("a heading cannot be a specimen")
    rule, steps, rings = _parse_rule(row.get("params"), excluded=excluded)
    cells = _single(row.get("cells"), "cells")
    if not isinstance(cells, str) or not cells:
        raise ValueError("cells must be a string")
    if entry is None:
        try:
            width, height = _measure(cells)
        except ValueError as exc:
            raise ValueError(f"cells: {exc}") from exc
        entry = {}
    else:
        width, height = entry["width"], entry["height"]
        _check_size(width, height)
    return LeniaSpecimen(
        code=row.get("code", ""),
        name=row.get("name", ""),
        cname=row.get("cname", ""),
        rule=rule,
        time_steps=steps,
        ring_text=rings,
        width=width,
        height=height,
        cells=cells,
        id=entry.get("id"),
        source_index=entry.get("source_index"),
        taxonomy=tuple(entry.get("taxonomy", ())),
        cells_sha256=entry.get("cells_sha256"),
    )


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field {key!r}")
        result[key] = value
    return result


def _read_json(data: str | bytes) -> object:
    if len(data) > _MAX_BYTES:
        raise ValueError("Lenia input exceeds 4 MiB")
    if isinstance(data, bytes):
        data = data.decode("utf-8")
    elif len(data.encode("utf-8")) > _MAX_BYTES:
        raise ValueError("Lenia input exceeds 4 MiB")
    # Limit nesting before handing off to the recursive JSON parser.
    depth = 0
    quoted = escaped = False
    for ch in data:
        if escaped:
            escaped = False
        elif ch == "\\" and quoted:
            escaped = True
        elif ch == '"':
            quoted = not quoted
        elif not quoted:
            if ch in "[{":
                depth += 1
                if depth > 16:
                    raise ValueError("Lenia JSON exceeds 16 levels")
            elif ch in "]}":
                depth -= 1
    return json.loads(data.removeprefix("\ufeff"), object_pairs_hook=_unique_keys)


def read_lenia_specimen(data: str | bytes) -> LeniaSpecimen:
    """Read one Chan JSON object, optionally in a one-element array."""
    return _identify(_record(_single(_read_json(data), "specimen")))


@dataclasses.dataclass(frozen=True)
class LeniaCatalog:
    """Classic Lenia entries, in source order with duplicate names intact."""

    revision: str
    sha256: str
    entries: tuple[LeniaSpecimen, ...]
    skipped_count: int = 0

    @classmethod
    @lru_cache(maxsize=1)
    def builtin(cls) -> LeniaCatalog:
        """Load the packaged index once. The manifest selects Lenia rows only."""
        data = files("heaton_life.lenia").joinpath("data")
        source = data.joinpath("animals.json").read_bytes()
        manifest = json.loads(data.joinpath("manifest.json").read_bytes())
        if manifest["schema"] != 1 or hashlib.sha256(source).hexdigest() != manifest["sha256"]:
            raise ValueError("unexpected Lenia catalog revision or checksum")
        return _catalog(source, manifest=manifest)

    @cached_property
    def _by_id(self) -> dict[str, LeniaSpecimen]:
        return {item.id: item for item in self.entries if item.id}

    def get(self, specimen_id: str) -> LeniaSpecimen:
        """Look up an exact ID. Neither code nor name is unique."""
        return self._by_id[specimen_id]

    def search(self, query: str) -> tuple[LeniaSpecimen, ...]:
        """Case-insensitive substring matches on ID, code, name, Unicode name or taxonomy."""
        match = query.strip().casefold()
        return tuple(
            item
            for item in self.entries
            if any(
                match in field.casefold()
                for field in (
                    item.id or "",
                    item.code,
                    item.name,
                    item.cname,
                    *item.taxonomy,
                    *item.taxonomy_cnames,
                )
            )
        )


@lru_cache(maxsize=1)
def _by_digest() -> dict[str, list[LeniaSpecimen]]:
    index: dict[str, list[LeniaSpecimen]] = {}
    for item in LeniaCatalog.builtin().entries:
        assert item.cells_sha256
        index.setdefault(item.cells_sha256, []).append(item)
    return index


def _identify(item: LeniaSpecimen) -> LeniaSpecimen:
    """Recover a manifest ID only for one exact semantic match, independent of RLE spelling."""
    digest = hashlib.sha256(item.decode()).hexdigest()
    matches = [
        old.id
        for old in _by_digest().get(digest, ())
        if old.width == item.width
        and old.height == item.height
        and old.code == item.code
        and old.name == item.name
        and old.cname == item.cname
        and old.rule == item.rule
        and old.time_steps == item.time_steps
    ]
    return dataclasses.replace(
        item, cells_sha256=digest, id=matches[0] if len(matches) == 1 else None
    )


def _check_canceled(canceled: Callable[[], bool] | None) -> None:
    if canceled and canceled():
        raise CancelledError()


def read_lenia_catalog(
    data: str | bytes, *, canceled: Callable[[], bool] | None = None
) -> LeniaCatalog:
    """Read one record or an array with optional Chan headings, atomically.

    Source indices count headings and skipped SmoothLife and Conway records.
    Only exact matches recover pinned IDs. Other IDs are local to this collection.
    A callback returning True aborts the batch with concurrent.futures.CancelledError.
    """
    return _catalog(data, canceled=canceled)


def _catalog(
    source: str | bytes,
    *,
    manifest: dict[str, Any] | None = None,
    canceled: Callable[[], bool] | None = None,
) -> LeniaCatalog:
    _check_canceled(canceled)
    rows = _read_json(source)
    if not isinstance(rows, list):
        rows = [rows]
    if not 0 < len(rows) <= _MAX_RECORDS:
        raise ValueError(f"expected 1 to {_MAX_RECORDS} catalog rows")
    pinned = manifest["entries"] if manifest else []
    path: list[tuple[str, str]] = []
    counts: dict[str, int] = {}
    entries: list[LeniaSpecimen] = []
    total_cells = skipped = 0
    for i, row in enumerate(rows):
        _check_canceled(canceled)
        try:
            if _heading(row, path):
                continue
            excluded = bool(path and path[0][0] in _EXCLUDED)
            entry = None
            if manifest and not excluded:
                if len(entries) >= len(pinned) or pinned[len(entries)]["source_index"] != i:
                    raise ValueError("unexpected manifest index")
                entry = pinned[len(entries)]
                if not entry["id"] or entry["id"] in counts:
                    raise ValueError("invalid manifest ID")
            item = _record(row, entry, excluded=excluded)
            total_cells += item.width * item.height
            if total_cells > _MAX_CATALOG_CELLS:
                raise ValueError("catalog exceeds total cell limit")
            if excluded:
                skipped += 1
                continue
            if not manifest:
                item = _identify(item)
            taxonomy = tuple(name for name, _ in path)
            if manifest and item.taxonomy != taxonomy:
                raise ValueError("taxonomy does not match the catalog manifest")
            assert item.cells_sha256
            key = item.id or f"local-{item.cells_sha256[:16]}"
            counts[key] = counts.get(key, 0) + 1
            entries.append(
                dataclasses.replace(
                    item,
                    id=key if counts[key] == 1 else f"{key}-{counts[key]}",
                    source_index=i,
                    taxonomy=taxonomy,
                    taxonomy_cnames=tuple(cname for _, cname in path),
                )
            )
        except ValueError as exc:
            raise ValueError(f"catalog row {i}: {exc}") from exc
    if not entries or (manifest and len(entries) != len(pinned)):
        raise ValueError("expected a nonempty Classic Lenia catalog matching its inventory")
    _check_canceled(canceled)
    digest = hashlib.sha256(
        source.encode("utf-8") if isinstance(source, str) else source
    ).hexdigest()
    return LeniaCatalog(manifest["revision"] if manifest else "", digest, tuple(entries), skipped)


def _json(row: dict[str, Any]) -> str:
    _metadata(row)
    text = json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(text.encode("utf-8")) > _MAX_BYTES:
        raise ValueError("Lenia output exceeds 4 MiB")
    return text


def _write_record(
    grid: NDArray[np.uint8],
    rule: LeniaRule,
    code: str,
    name: str,
    cname: str,
    source: LeniaSpecimen | None,
) -> str:
    return _record_json(encode_lenia_cells(grid), rule, code, name, cname, source)


def _record_json(
    cells: str,
    rule: LeniaRule,
    code: str,
    name: str,
    cname: str,
    source: LeniaSpecimen | None = None,
) -> str:
    """Serialize the common Chan metadata independently of spatial dimension."""
    if not isinstance(code, str) or code.startswith(">"):
        raise ValueError("a specimen code cannot be a heading")
    steps = rule.time_steps or 1 / rule.dt
    rings = rule.weight_text
    if source is not None:
        if source.rule.dt == rule.dt and rule.time_steps is None:
            steps = source.time_steps
        if source.rule.weights == rule.weights and rule.ring_text is None:
            rings = source.ring_text
    params = {
        "R": rule.radius,
        "T": int(steps) if 0 < steps <= 2_147_483_647 and int(steps) == steps else steps,
        "b": rings,
        "m": rule.mu,
        "s": rule.sigma,
        "kn": rule.kernel_id,
        "gn": rule.growth_id,
    }
    if _parse_rule(params)[0] != rule:
        raise ValueError("Chan T and b cannot reproduce the exact rule (dt and weights)")
    return _json(
        {
            "code": code,
            "name": name,
            "cname": cname,
            "params": params,
            "cells": cells,
        }
    )


def write_lenia_specimen(item: LeniaSpecimen) -> str:
    """Write one Chan object, retaining the original T and spelling of b."""
    if not item.rule.is_simple:
        from heaton_life.lenia.expanded import _encode

        item.decode()
        return _encode(
            item.rule, [item.cells, *item.extra_planes], item.code, item.name, item.cname
        )
    return _write_record(item.decode(), item.rule, item.code, item.name, item.cname, item)


def write_lenia_world(
    world: ClassicLenia,
    *,
    crop: tuple[int, int, int, int] | None = None,
    code: str = "",
    name: str = "",
    cname: str = "",
    source: LeniaSpecimen | None = None,
) -> str:
    """Export the current field or an in-bounds (x, y, width, height) region.

    This is an 8-bit start, rounded ties to even. Worlds created by a specimen
    retain its original T and b spelling for an unchanged rule. Supply source
    explicitly to do the same for a restored world.
    """
    if not isinstance(world, ClassicLenia):
        raise TypeError("only Classic Lenia worlds support Chan export")
    if not world.rule.is_simple:
        from heaton_life.lenia.expanded import write_expanded_lenia

        return write_expanded_lenia(world, crop=crop, code=code, name=name, cname=cname)
    field = world.state
    if crop is not None:
        x, y, width, height = crop
        _check_size(width, height)
        if (
            type(x) is not int
            or type(y) is not int
            or not 0 <= x <= field.shape[1] - width
            or not 0 <= y <= field.shape[0] - height
        ):
            raise ValueError("crop must be inside the world")
        field = field[y : y + height, x : x + width]
    else:
        _check_size(field.shape[1], field.shape[0])
    if not np.all((0 <= field) & (field <= 1)):
        raise ValueError("Chan cells must be finite and in [0, 1]")
    grid = np.rint(field * 255.0).astype(np.uint8)
    return _write_record(grid, world.rule, code, name, cname, source or world._chan_source)


def write_lenia_catalog(
    catalog: LeniaCatalog | Iterable[LeniaSpecimen], *, canceled: Callable[[], bool] | None = None
) -> str:
    """Write an ordered array of Classic records with their heading paths.

    An empty path after a heading cannot be expressed in Chan JSON. A callback
    returning True aborts the batch with concurrent.futures.CancelledError.
    """
    rows: list[str] = []
    total_bytes = 1  # opening bracket, plus one separator or final bracket per row
    total_cells = 0

    def append(text: str) -> None:
        nonlocal total_bytes
        total_bytes += len(text.encode("utf-8")) + 1
        if total_bytes > _MAX_BYTES or len(rows) >= _MAX_RECORDS:
            raise ValueError("Lenia catalog exceeds 4 MiB or 4096 rows")
        rows.append(text)

    path: list[tuple[str, str]] = []
    entries = catalog.entries if isinstance(catalog, LeniaCatalog) else catalog
    _check_canceled(canceled)
    for item in entries:
        _check_canceled(canceled)
        if not item.rule.is_simple:
            raise ValueError(
                "write Expanded Lenia creatures individually with write_lenia_specimen"
            )
        total_cells += item.width * item.height
        if total_cells > _MAX_CATALOG_CELLS:
            raise ValueError("catalog exceeds total cell limit")
        if len(item.taxonomy) > 16 or (path and not item.taxonomy):
            raise ValueError("unrepresentable Chan heading path")
        cnames = item.taxonomy_cnames or ("",) * len(item.taxonomy)
        target = list(zip(item.taxonomy, cnames, strict=True))
        if target and target[0][0] in _EXCLUDED:
            raise ValueError("Classic records cannot have a SmoothLife or Conway heading")
        for i, (name, cname) in enumerate(target):
            if not name:
                raise ValueError("a heading needs a name")
            # Re-emit the last shared heading to clear any deeper descendants.
            if path[i : i + 1] != [(name, cname)] or (len(path) > len(target) == i + 1):
                append(_json({"code": f">{i + 1}", "name": name, "cname": cname}))
                path[i:] = [(name, cname)]
        append(write_lenia_specimen(item))
    if not rows:
        raise ValueError("cannot export an empty Lenia catalog")
    _check_canceled(canceled)
    return "[" + ",".join(rows) + "]"
