"""Portable Lenia search results and batch checkpoints (spec/lenia-search.md)."""

from __future__ import annotations

import hashlib
import io
import math
import struct
from typing import Any

import numpy as np

from heaton_life.lenia.base import LeniaBase
from heaton_life.lenia.experiment import (
    MAX_EXPERIMENT_BYTES,
    _unpack_manifest,
    read_lenia_experiment,
)
from heaton_life.lenia.flow import FlowLenia
from heaton_life.lenia.optimization import DESCRIPTORS, METHODS, LeniaSearchOptions
from heaton_life.lenia.search import (
    LeniaCandidate,
    LeniaResult,
    LeniaSearch,
    LeniaSearchRecipe,
    LeniaTrial,
    Objective,
)
from heaton_life.lenia.volume import LeniaVolume
from heaton_life.lenia.volume_io import read_lenia_volume

MAX_SEARCH_BYTES = 256 * 1024**2
_MAGIC = b"HSEARCH1"
_NETWORK = b"HSEARCH2"
_OPTIMIZED = b"HSEARCH3"
_SPATIAL = b"HSEARCH4"
_OPTIONS = struct.Struct("<8i")
_SELECTION = struct.Struct("<ii")
_OBJECTIVES: tuple[Objective, ...] = ("mover", "oscillator", "replicator")
_HEADER = struct.Struct("<8sii")
_RECIPE = struct.Struct("<7iIB4di")
_PROPOSAL = struct.Struct("<3idi3di")
_TRIAL = struct.Struct("<6d2i5d4Bd")
_INT = struct.Struct("<i")


def _proposal(candidate: LeniaCandidate) -> bytes:
    rule = candidate.rule
    selected = rule.interactions[candidate.recipe.interaction]
    return _PROPOSAL.pack(
        candidate.id,
        candidate.parent_id,
        candidate.cell_index,
        candidate.cell_value,
        rule.radius,
        selected.mu,
        selected.sigma,
        rule.dt,
        len(selected.weights),
    ) + struct.pack(f"<{len(selected.weights)}d", *selected.weights)


def _record_size(r: LeniaSearchRecipe) -> int:
    return (
        _PROPOSAL.size
        + 8 * len(r.rule.interactions[r.interaction].weights)
        + _TRIAL.size * (1 + len(r.validation_seeds))
    )


def write_lenia_search(search: LeniaSearch) -> bytes:
    """Save completed batches as .hsearch including measured results and the exact base field."""
    from heaton_life import __version__

    r = search.recipe
    committed = search.results
    options = r.options
    magic = _OPTIMIZED if options is not None else (_MAGIC if r.rule.is_simple else _NETWORK)
    if r.is_volume or r.is_extended_flow:
        magic = _SPATIAL
    producer = f"heaton-life {__version__}".encode("ascii")
    length = (
        _HEADER.size
        + len(producer)
        + 4
        + len(r.experiment)
        + int(magic == _SPATIAL)
        + (0 if magic == _MAGIC else _SELECTION.size)
        + (0 if options is None else _OPTIONS.size)
        + _RECIPE.size
        + 4 * len(r.validation_seeds)
        + 4
        + _record_size(r) * len(committed)
        + 32
    )
    if length > MAX_SEARCH_BYTES:
        raise ValueError("Lenia search archive exceeds 256 MiB")
    stream = io.BytesIO()
    stream.write(_HEADER.pack(magic, r.scoring_version, len(producer)))
    stream.write(producer)
    stream.write(_INT.pack(len(r.experiment)))
    stream.write(r.experiment)
    if magic == _SPATIAL:
        stream.write(bytes([options is not None]))
    if magic != _MAGIC:
        stream.write(_SELECTION.pack(r.channel, r.interaction))
    if options is not None:
        stream.write(
            _OPTIONS.pack(
                METHODS.index(options.method),
                DESCRIPTORS.index(options.x),
                DESCRIPTORS.index(options.y),
                options.bins,
                int(options.adaptive),
                *options.weights,
            )
        )
    stream.write(
        _RECIPE.pack(
            r.size,
            r.horizon,
            r.warmup,
            r.interval,
            _OBJECTIVES.index(r.objective),
            r.rounds,
            r.batch_size,
            r.seed,
            r.mutate_cells,
            *r.mu_range,
            *r.sigma_range,
            len(r.validation_seeds),
        )
    )
    stream.write(struct.pack(f"<{len(r.validation_seeds)}I", *r.validation_seeds))
    stream.write(_INT.pack(len(committed)))
    for result in committed:
        stream.write(_proposal(result.candidate))
        for t in result.trials:
            stream.write(
                _TRIAL.pack(
                    t.mean_area,
                    t.speed,
                    t.path,
                    t.directionality,
                    t.final_mass,
                    t.final_peak,
                    t.final_area,
                    t.final_bodies,
                    t.confidence,
                    t.period,
                    t.min_mass,
                    t.max_mass,
                    t.localization,
                    t.ever_extinct,
                    t.ever_runaway,
                    t.uniform,
                    t.replicated,
                    t.score,
                )
            )
    digest = hashlib.sha256(stream.getbuffer()).digest()
    stream.write(digest)
    return stream.getvalue()


def _flag(value: int) -> bool:
    if value not in (0, 1):
        raise ValueError("invalid Lenia search flag")
    return bool(value)


def _trial(numbers: tuple[Any, ...]) -> LeniaTrial:
    if not all(math.isfinite(v) for v in numbers):
        raise ValueError("nonfinite Lenia search measurement")
    values = list(numbers)
    values[13:17] = [_flag(item) for item in values[13:17]]
    t = LeniaTrial(*values)
    return t


def read_lenia_search(data: bytes) -> LeniaSearch:
    """Validate a search and restore its selection state without rerunning simulations.

    The producer string is available as search.software_version. The caller
    can change worker count at the next batch without changing proposals.
    """
    if not isinstance(data, bytes) or not _HEADER.size + 32 < len(data) <= MAX_SEARCH_BYTES:
        raise ValueError("invalid Lenia search size")
    payload = memoryview(data)[:-32]
    if hashlib.sha256(payload).digest() != data[-32:]:
        raise ValueError("invalid Lenia search checksum")
    offset = 0

    def take(size: int) -> memoryview:
        nonlocal offset
        if size < 0 or offset + size > len(payload):
            raise ValueError("truncated Lenia search")
        offset += size
        return payload[offset - size : offset]

    magic, version, length = _HEADER.unpack(take(_HEADER.size))
    if (
        magic not in (_MAGIC, _NETWORK, _OPTIMIZED, _SPATIAL)
        or version != 1
        or not 1 <= length <= 128
    ):
        raise ValueError("invalid Lenia search header")
    producer = bytes(take(length))
    if not all(32 <= b <= 126 for b in producer):
        raise ValueError("invalid Lenia search producer")
    (world_size,) = _INT.unpack(take(4))
    if not 0 < world_size <= MAX_EXPERIMENT_BYTES:
        raise ValueError("invalid Lenia search control size")
    control = bytes(take(world_size))
    base: LeniaBase | LeniaVolume
    spatial = magic == _SPATIAL
    if spatial and _unpack_manifest(control)[0].get("version") == 4:
        base = read_lenia_volume(control)
    else:
        base = read_lenia_experiment(control)
    extended = isinstance(base, FlowLenia) and base.is_extended
    if spatial != (isinstance(base, LeniaVolume) or extended):
        raise ValueError("Lenia search version does not match geometry or transport")
    if isinstance(base, FlowLenia) and base.is_extended and not base.matches_start:
        raise ValueError("Flow environment must reset to its captured state")
    if base.start_generation != base.generation or not np.array_equal(
        base.state, base.copy_start()
    ):
        raise ValueError("Lenia search control must reset to its current field")

    if not spatial and magic != _OPTIMIZED and (magic == _MAGIC) != base.rule.is_simple:
        raise ValueError("Lenia search version does not match control")
    optimized = _flag(take(1)[0]) if spatial else magic == _OPTIMIZED
    channel, interaction = (0, 0) if magic == _MAGIC else _SELECTION.unpack(take(_SELECTION.size))
    options = None
    if optimized:
        method, x, y, bins, adaptive, a, b, c = _OPTIONS.unpack(take(_OPTIONS.size))
        if not (
            0 <= method < len(METHODS) and 0 <= x < len(DESCRIPTORS) and 0 <= y < len(DESCRIPTORS)
        ):
            raise ValueError("invalid Lenia optimizer or descriptor")
        options = LeniaSearchOptions(
            method=METHODS[method],
            x=DESCRIPTORS[x],
            y=DESCRIPTORS[y],
            bins=bins,
            adaptive=_flag(adaptive),
            weights=(a, b, c),
        )
    size, horizon, warmup, interval, objective, rounds, batch, seed, mutate, m0, m1, s0, s1, n = (
        _RECIPE.unpack(take(_RECIPE.size))
    )
    if not 0 <= n <= 32 or not 0 <= objective < len(_OBJECTIVES):
        raise ValueError("invalid Lenia search recipe")
    seeds = struct.unpack(f"<{n}I", take(4 * n))
    r = LeniaSearchRecipe(
        base,
        size,
        horizon,
        warmup,
        interval,
        _OBJECTIVES[objective],
        rounds,
        batch,
        seed,
        _flag(mutate),
        m0,
        m1,
        s0,
        s1,
        seeds,
        channel=channel,
        interaction=interaction,
        options=options,
    )
    (count,) = _INT.unpack(take(4))
    if not 0 <= count <= r.total or len(payload) - offset != count * _record_size(r):
        raise ValueError("invalid Lenia search result count")
    grid = r.size * r.size
    if (count if count < grid else count - grid) % r.batch_size:
        raise ValueError("incomplete Lenia search batch")

    # Regenerate proposals from the stored population and counter-addressed
    # streams. Only the archived measurements and scores drive selection.
    search = LeniaSearch(r)
    search.software_version = producer.decode("ascii")
    while search.completed < count:
        results = []
        for candidate in search._proposals():
            expected = _proposal(candidate)
            if take(len(expected)) != expected:
                raise ValueError("Lenia search proposal does not match its recipe and population")
            trials = tuple(_trial(_TRIAL.unpack(take(_TRIAL.size))) for _ in range(n + 1))
            results.append(LeniaResult(candidate, trials))
        search._commit(tuple(results))
    return search
