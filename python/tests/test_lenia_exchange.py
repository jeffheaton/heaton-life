"""Chan interchange and catalog identity (spec/lenia-catalog.md)."""

import dataclasses
import hashlib
import json
from concurrent.futures import CancelledError
from importlib.resources import files

import numpy as np
import pytest

from heaton_life.lenia import (
    AsymptoticLenia,
    ClassicLenia,
    LeniaCatalog,
    decode_lenia_cells,
    encode_lenia_cells,
    read_lenia_catalog,
    read_lenia_specimen,
    write_lenia_catalog,
    write_lenia_specimen,
    write_lenia_world,
)

DATA = files("heaton_life.lenia").joinpath("data")
PARAMS = {"R": 2, "m": 0.15, "s": 0.015, "T": 10, "b": "1", "kn": 1, "gn": 1}
RECORD = {"params": PARAMS, "cells": "o!"}


def test_pinned_source_single_and_bulk_round_trips() -> None:
    raw = DATA.joinpath("animals.json").read_bytes()
    reference = json.loads(raw)
    pinned = LeniaCatalog.builtin()
    imported = read_lenia_catalog(raw)
    assert imported.entries == pinned.entries
    assert imported.sha256 == pinned.sha256
    assert len(imported.entries) == 530
    assert imported.skipped_count == 18
    assert imported.entries[0] in imported.search("外核綱")

    text = write_lenia_catalog(imported)
    exported = json.loads(text)
    restored = read_lenia_catalog(text)
    assert len(restored.entries) == 530
    assert restored.skipped_count == 0
    assert len(exported) == 594
    for actual, original in zip(exported, reference[:594], strict=True):
        if "cells" not in original:
            assert actual == original
    for item, bulk in zip(imported.entries, restored.entries, strict=True):
        assert item.id and item.source_index is not None
        assert restored.get(item.id) is bulk
        assert bulk.source_index == item.source_index
        assert bulk.taxonomy == item.taxonomy
        assert bulk.taxonomy_cnames == item.taxonomy_cnames
        single = write_lenia_specimen(item)
        row = json.loads(single)
        assert row == exported[item.source_index]
        original = reference[item.source_index]
        assert row.keys() == original.keys()
        assert row["params"] == original["params"]
        for result in (bulk, read_lenia_specimen(single)):
            assert result.id == item.id
            assert result.rule == item.rule
            assert result.ring_text == item.ring_text
            assert result.time_steps == item.time_steps
            assert (result.code, result.name, result.cname) == (item.code, item.name, item.cname)
            crop = result.decode()
            assert crop.shape == (item.height, item.width)
            assert hashlib.sha256(crop).hexdigest() == item.cells_sha256


def test_ids_follow_content_with_reordering_duplicates_and_edits() -> None:
    reference = json.loads(DATA.joinpath("animals.json").read_bytes())
    a, b = reference[9:11]  # Both are O2v.
    first, second = LeniaCatalog.builtin().search("O2v")
    assert first.id and second.id
    changed = {**a, "name": "edited"}
    local = "local-" + first.id.removeprefix("chan-")
    batch = read_lenia_catalog(json.dumps([b, a, a, changed, changed]))
    assert [item.id for item in batch.entries] == [
        second.id,
        first.id,
        first.id + "-2",
        local,
        local + "-2",
    ]
    assert batch.search("O2v") == batch.entries
    assert batch.get(local + "-2").source_index == 4
    with pytest.raises(KeyError):
        batch.get(first.id.upper())
    assert read_lenia_catalog(write_lenia_catalog(batch)).entries == tuple(
        dataclasses.replace(item, cells=encode_lenia_cells(item.decode())) for item in batch.entries
    )
    assert read_lenia_catalog(json.dumps(changed)).get(local).source_index == 0
    assert read_lenia_specimen(json.dumps(changed)).id is None
    equivalent = {**a, "params": [{**a["params"], "b": "2/2", "h": 1, "r": 1, "c": [0, 0]}]}
    assert read_lenia_specimen(json.dumps(equivalent)).id == first.id
    for edit in (
        {"code": "x"},
        {"cname": ""},
        {"params": {**a["params"], "T": 42}},
        {"params": {**a["params"], "b": "1,0"}},
        {"cells": "o!"},
        {"cells": encode_lenia_cells(first.decode().reshape(1, -1))},
    ):
        assert read_lenia_specimen(json.dumps({**a, **edit})).id is None


def test_mixed_sections_unicode_and_return_to_parent_heading() -> None:
    parent = {"code": ">1", "name": "custom", "cname": "魚"}
    rows = [
        parent,
        {"code": ">2", "name": "nested"},
        RECORD,
        {"code": ">1", "name": "SmoothLife"},
        RECORD,
        {"code": ">1", "name": "Conway's Game of Life"},
        {**RECORD, "params": {**PARAMS, "kn": 4}},
        parent,
        {"code": "🙂", "name": 'A "quote"', "cname": "動物", **RECORD},
    ]
    catalog = read_lenia_catalog("\ufeff" + json.dumps(rows))
    a, b = catalog.entries
    assert catalog.skipped_count == 2
    assert (a.source_index, b.source_index) == (2, 8)
    assert a.taxonomy == ("custom", "nested") and b.taxonomy == ("custom",)
    assert catalog.search("魚") == (a, b)
    copy = read_lenia_catalog(write_lenia_catalog(catalog)).entries
    assert copy == (
        dataclasses.replace(a, cells="yO!"),
        dataclasses.replace(b, source_index=4, cells="yO!"),
    )
    with pytest.raises(ValueError, match="heading"):
        write_lenia_catalog([a, read_lenia_specimen(json.dumps(RECORD))])


@pytest.mark.parametrize(
    "bad",
    [
        {"code": ">0", "name": "bad"},
        {"code": ">01", "name": "bad"},
        {"code": ">2", "name": "missing parent"},
        {"code": ">1", "name": ""},
        {"code": ">1", "name": "bad", **RECORD},
        {"code": ">1", "name": "bad", "extra": 1},
        {**RECORD, "id": "chan-d6475252fc81b1c0"},
        {**RECORD, "cells": "z!"},
        {**RECORD, "params": {**PARAMS, "kn": 4}},
    ],
)
def test_invalid_row_rejects_whole_catalog(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="row 1"):
        read_lenia_catalog(json.dumps([RECORD, bad]))


def test_batch_limits_and_cancellation() -> None:
    for rows in (
        [],
        [{"code": ">1", "name": "custom"}],
        [RECORD] * 4097,
        [{**RECORD, "cells": "4096o1023$!"}] * 5,
    ):
        with pytest.raises(ValueError):
            read_lenia_catalog(json.dumps(rows))
    catalog = read_lenia_catalog(json.dumps([RECORD, RECORD]))
    with pytest.raises(ValueError, match="4 MiB"):
        write_lenia_catalog([dataclasses.replace(catalog.entries[0], name="魚" * 800_000)] * 2)
    with pytest.raises(CancelledError):
        read_lenia_catalog(
            json.dumps([RECORD, RECORD]), canceled=iter([False, False, True]).__next__
        )
    with pytest.raises(CancelledError):
        write_lenia_catalog(catalog, canceled=iter([False, False, True]).__next__)


def test_canonical_rle_and_empty_borders() -> None:
    cells = np.arange(256, dtype=np.uint8).reshape(16, 16)
    np.testing.assert_array_equal(decode_lenia_cells(encode_lenia_cells(cells)), cells)
    assert encode_lenia_cells(decode_lenia_cells("$bo2A2$!")) == "4.$.yO2A$4.$4.!"
    for invalid in (np.zeros(4, np.uint8), np.zeros((4097, 1), np.uint8)):
        with pytest.raises(ValueError):
            encode_lenia_cells(invalid)
    with pytest.raises(ValueError):
        encode_lenia_cells(np.zeros((4, 4)))  # type: ignore[arg-type]  # reject float cells


def test_world_export_rounds_ties_preserves_crop_and_leaves_world_unchanged() -> None:
    world = ClassicLenia(size=(9, 7), radius=2, init=np.zeros((7, 9)), weights=(1e-7, 1.0))
    world.state[3, 2:6] = np.array([0.5, 1.5, 2.5, 254.5]) / 255
    before = world.state.copy()
    item = read_lenia_specimen(write_lenia_world(world, crop=(2, 2, 4, 3), name="new"))
    assert item.rule == world.rule and item.name == "new"
    assert item.cells == "4.$.2ByN$4.!"
    assert read_lenia_specimen(write_lenia_world(world)).decode().shape == before.shape
    np.testing.assert_array_equal(world.state, before)
    assert world.generation == 0


def test_world_preserves_unchanged_fractional_rule_after_step() -> None:
    (item,) = LeniaCatalog.builtin().search("3GH2s")
    world = item.create_world()
    world.step()
    copy = read_lenia_specimen(write_lenia_world(world))
    assert copy.rule == item.rule
    assert copy.ring_text == "11/12,11/12,1"
    np.testing.assert_array_equal(copy.decode(), np.rint(world.state * 255).astype(np.uint8))


def test_world_export_rejects_lossy_rule_invalid_cells_and_out_of_bounds_crops() -> None:
    with pytest.raises(TypeError):
        write_lenia_world(AsymptoticLenia())  # type: ignore[arg-type]  # reject other families
    with pytest.raises(ValueError, match="dt"):
        write_lenia_world(ClassicLenia(dt=0.11))
    world = ClassicLenia()
    for crop in ((0, 0, 0, 1), (-1, 0, 1, 1), (0, 127, 1, 2), (128, 0, 1, 1)):
        with pytest.raises(ValueError):
            write_lenia_world(world, crop=crop)
    for value in (-0.1, 1.01, np.inf, np.nan):
        world.state[0, 0] = value
        with pytest.raises(ValueError, match="finite"):
            write_lenia_world(world)
