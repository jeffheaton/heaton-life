"""Chan 2D network JSON. Native experiments retain unquantized fields and reset points."""

from __future__ import annotations

from importlib.resources import files

import numpy as np

from heaton_life.lenia.catalog import (
    _MAX_CELLS,
    LeniaSpecimen,
    _check_size,
    _json,
    _measure,
    _metadata,
    _read_json,
    encode_lenia_cells,
)
from heaton_life.lenia.classic import ClassicLenia
from heaton_life.lenia.rule import LeniaInteraction, LeniaRule, _finite


def _network(data: object, channels: int) -> LeniaRule:
    if not isinstance(data, list) or not 1 <= len(data) <= 64:
        raise ValueError("expected 1 to 64 kernels")
    edges = []
    required = {"R", "T", "b", "m", "s", "kn", "gn"}
    for p in data:
        if not isinstance(p, dict) or not required <= p.keys() <= required | {"h", "r", "c"}:
            raise ValueError("incomplete or unknown Chan parameters")
        if type(p["R"]) is not int or p["R"] != data[0]["R"] or _finite(p["T"], "T") <= 0:
            raise ValueError("expected a common R and positive time steps")
        route = p.get("c", [0, 0] if channels == 1 else None)
        if not isinstance(route, list) or len(route) != 2:
            raise ValueError("expected a source and destination channel pair")
        edges.append(
            LeniaInteraction(
                source=route[0],
                destination=route[1],
                radius_scale=p.get("r", 1.0),
                strength=p.get("h", 1.0),
                mu=p["m"],
                sigma=p["s"],
                weights=LeniaRule.parse_weights(p["b"]),
                ring_text=p["b"],
                kernel_id=p["kn"],
                growth_id=p["gn"],
            )
        )
    # Chan's Automaton uses the first T even when later records have a different T.
    steps = _finite(data[0]["T"], "T")
    return LeniaRule.network(data[0]["R"], 1 / steps, channels, edges, time_steps=steps)


def read_expanded_lenia(data: str | bytes, *, size: tuple[int, int] = (256, 256)) -> ClassicLenia:
    """Open one Chan 2D network at native scale, centered on a new world."""
    return read_expanded_specimen(data).create_world(size)


def read_expanded_specimen(data: str | bytes) -> LeniaSpecimen:
    """Read one 2D creature for preview, stamping or opening on a new torus."""
    row = _metadata(_read_json(data))
    if row.get("code", "").startswith(">"):
        raise ValueError("expected a creature, not a catalog heading")
    planes = row.get("cells")
    if isinstance(planes, str):
        planes = [planes]
    if not isinstance(planes, list) or not 1 <= len(planes) <= 8:
        raise ValueError("expected 1 to 8 channel bodies")
    rule = _network(row.get("params"), len(planes))
    w, h = _measure(planes[0])
    if w * h * len(planes) > _MAX_CELLS or any(_measure(body) != (w, h) for body in planes[1:]):
        raise ValueError("expected equal channel dimensions within the cell limit")
    return LeniaSpecimen(
        row.get("code", ""),
        row.get("name", ""),
        row.get("cname", ""),
        rule,
        rule.time_steps or 1 / rule.dt,
        rule.weight_text,
        w,
        h,
        planes[0],
        extra_planes=tuple(planes[1:]),
    )


def expanded_example(channels: int = 3, *, size: tuple[int, int] = (256, 256)) -> ClassicLenia:
    """Load a pinned Chan example with two, four or nine interactions."""
    if type(channels) is not int or not 1 <= channels <= 3:
        raise ValueError("examples have one, two or three channels")
    name = ("sample212.json", "sample221.json", "sample231.json")[channels - 1]
    return read_expanded_lenia(
        files("heaton_life.lenia").joinpath("data", name).read_bytes(), size=size
    )


def write_expanded_lenia(
    world: ClassicLenia,
    *,
    crop: tuple[int, int, int, int] | None = None,
    code: str = "",
    name: str = "",
    cname: str = "",
) -> str:
    """Encode the same region of every channel at Chan's eight-bit precision."""
    if not isinstance(world, ClassicLenia):
        raise TypeError("expected a Classic Lenia world")
    rule = world.rule
    origin = world.source_metadata
    if origin is not None:
        code, name, cname = code or origin.code, name or origin.name, cname or origin.cname
    w, h = world.params.width, world.params.height
    x, y, width, height = (0, 0, w, h) if crop is None else crop
    _check_size(width, height)
    if (
        type(x) is not int
        or type(y) is not int
        or not 0 <= x <= w - width
        or not 0 <= y <= h - height
    ):
        raise ValueError("crop must be inside the world")
    if rule.channels * width * height > _MAX_CELLS:
        raise ValueError("oversized planar Lenia crop")
    planes = []
    for i in range(rule.channels):
        field = world.channel(i)[y : y + height, x : x + width]
        if not np.all((0 <= field) & (field <= 1)):
            raise ValueError("Chan cells must be finite and in [0, 1]")
        planes.append(encode_lenia_cells(np.rint(field * 255.0).astype(np.uint8)))
    return _encode(rule, planes, code, name, cname)


def _encode(rule: LeniaRule, planes: list[str], code: str, name: str, cname: str) -> str:
    steps = rule.time_steps or 1 / rule.dt
    if code.startswith(">") or 1 / steps != rule.dt:
        raise ValueError("cannot represent code or time step in Chan JSON, use a native save")
    params = [
        {
            "R": rule.radius,
            "T": steps,
            "b": p.weight_text,
            "m": p.mu,
            "s": p.sigma,
            "kn": p.kernel_id,
            "gn": p.growth_id,
            "r": p.radius_scale,
            "h": p.strength,
            "c": [p.source, p.destination],
        }
        for p in rule.interactions
    ]
    return _json({"code": code, "name": name, "cname": cname, "params": params, "cells": planes})
