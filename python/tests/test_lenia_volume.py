"""3D Classic checks against Chan's published catalog and direct circular sums."""

import csv
import hashlib
import json
import struct
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest

from heaton_life.lenia import (
    LeniaRule,
    LeniaSearch,
    LeniaSearchRecipe,
    LeniaVolume,
    LeniaVolumeCatalog,
    decode_volume_cells,
    encode_volume_cells,
    read_lenia_experiment,
    read_lenia_search,
    read_lenia_specimen,
    read_lenia_volume,
    read_volume_specimen,
    volume_kernel,
    write_lenia_search,
    write_lenia_volume,
    write_volume_specimen,
)

_REFERENCE = Path(__file__).resolve().parents[2] / "vectors/lenia-volume/chan.zip"


def test_chan_volume_catalog() -> None:
    catalog = LeniaVolumeCatalog.builtin()
    assert len(catalog.entries) == len({item.id for item in catalog.entries}) == 36
    with ZipFile(_REFERENCE) as archive:
        rows = csv.DictReader(archive.read("index.csv").decode().splitlines())
        for item, ref in zip(catalog.entries, rows, strict=True):
            assert item.source_index == int(ref["source_index"])
            assert item.id is not None and catalog.get(item.id) is item
            world = item.create_world()
            assert world.size == tuple(int(ref[k]) for k in ("width", "height", "depth"))
            start = world.state.astype("<f8").tobytes()
            assert hashlib.sha256(start).hexdigest() == ref["start_sha256"], item.id
            recipe = LeniaSearchRecipe(
                world, size=1, horizon=1, warmup=0, interval=1, validation_seeds=()
            )
            search = read_lenia_search(write_lenia_search(LeniaSearch(recipe).run()))
            match = search.results[0].create_volume()
            assert match.source_id == world.source_id and match.rule == world.rule
            np.testing.assert_array_equal(match.state, world.state)
            match.step()
            record = read_volume_specimen(write_volume_specimen(item))
            assert record.id == item.id
            assert record.rule == item.rule
            assert (
                record.name == item.name and record.cname == item.cname and record.code == item.code
            )
            np.testing.assert_array_equal(record.decode(), item.decode())
            data = archive.read(f"{item.source_index}.f64")
            expected = np.frombuffer(data, dtype="<f8").reshape(match.state.shape)
            np.testing.assert_allclose(match.state, expected, rtol=0, atol=1e-6)
            assert hashlib.sha256(data).hexdigest() == ref["step_sha256"]
            expected = np.frombuffer(data, "<f8").reshape(world.state.shape)
            world.step()
            np.testing.assert_allclose(world.state, expected, rtol=0, atol=1e-6, err_msg=item.id)
            reopened = read_lenia_volume(write_lenia_volume(world))
            assert reopened.source_id == item.id and reopened.rule == world.rule
            assert reopened.state.tobytes() == world.state.tobytes()
            reopened.reset()
            assert reopened.generation == 0 and reopened.state.astype("<f8").tobytes() == start


@pytest.mark.parametrize("kernel,growth", [(1, 1), (2, 2), (3, 3)])
def test_volume_wrap_and_direct_convolution(kernel: int, growth: int) -> None:
    size = (7, 8, 9)
    rule = LeniaRule(3, 0.24, 0.053, 0.1, (1.0, 0.5), kernel, growth)
    state = np.zeros(size[::-1])
    state[0, 0, 0] = 1
    state[2, 0, 1] = 0.6
    state[0, 2, 1] = 0.4
    world = LeniaVolume(size, rule, state)
    weights = volume_kernel(size, rule)
    assert weights.sum() == pytest.approx(1)
    # Independent spatial sum, test-only. The seam on each axis must contribute.
    expected = np.zeros_like(state)
    for index in np.ndindex(state.shape):
        expected += weights[index] * np.roll(state, index, (0, 1, 2))
    assert min(expected[-1, 0, 0], expected[0, -1, 0], expected[0, 0, -1]) > 0
    np.testing.assert_allclose(world.potential(), expected, rtol=0, atol=1e-14)
    next_state = world.preview_step()
    np.testing.assert_array_equal(state, world.state)
    world.step()
    np.testing.assert_array_equal(next_state, world.state)


def test_volume_slices_and_bounded_edits() -> None:
    state = np.arange(6 * 7 * 8).reshape(8, 7, 6) / (6 * 7 * 8)
    w = LeniaVolume((6, 7, 8), LeniaRule(radius=2), state)
    for axis, view in enumerate(("XY", "XZ", "YZ")):
        view2 = w.slice(view, 2)
        np.testing.assert_array_equal(view2, np.take(state, 2, axis=axis))
        np.testing.assert_array_equal(w.projection(view), state.max(axis=axis))
        view2.fill(0.0)
        with pytest.raises(ValueError):
            w.slice(view, state.shape[axis])
    np.testing.assert_array_equal(w.state, state)
    np.testing.assert_array_equal(w.frame(), w.projection("XY"))
    selected = w.extract((4, 4, 6), (2, 3, 3))
    assert selected.shape == (4, 2, 3)
    w.fill((2, 3, 3), (4, 4, 6), 0)
    np.testing.assert_array_equal(w.state[3:7, 3:5, 2:5], 0)
    w.paste(selected, (2, 3, 3))
    np.testing.assert_array_equal(w.state, state)
    for cells, pos in [
        (selected, (3, 6, 1)),
        (selected[0], (0, 0, 0)),
        (selected * np.nan, (0, 0, 0)),
    ]:
        with pytest.raises(ValueError):
            w.paste(cells, pos)
    np.testing.assert_array_equal(w.state, state)
    record = read_volume_specimen(write_volume_specimen(w, selection=((4, 4, 6), (2, 3, 3))))
    assert record.rule == w.rule
    np.testing.assert_array_equal(record.decode(), np.rint(selected * 255).astype(np.uint8))


def test_volume_codec_and_invalid_interchange() -> None:
    crop = decode_volume_cells("b2o$2pA%%2yO!")
    assert crop.shape == (3, 2, 3)
    assert crop[0].tolist() == [[0, 255, 255], [25, 25, 0]]
    assert not crop[1].any()
    assert crop[2].tolist() == [[255, 255, 0], [0, 0, 0]]
    np.testing.assert_array_equal(decode_volume_cells(encode_volume_cells(crop)), crop)
    for text in (
        "A!",
        "A2%B!",
        "A%B",
        "0A%B!",
        "A%yP!",
        "1.A%#!",
        "%!",
        "4096.1024$%o!",
        "A!%B!",
        "o" + "%" * 4096 + "o!",
    ):
        with pytest.raises(ValueError):
            decode_volume_cells(text)
    with pytest.raises(ValueError):
        encode_volume_cells(crop[:1])
    data = write_volume_specimen(LeniaVolumeCatalog.builtin().entries[0])
    with pytest.raises(ValueError):
        read_lenia_specimen(data)
    row = json.loads(data)
    row["cells"] = "yO!"
    with pytest.raises(ValueError):
        read_volume_specimen(json.dumps(row))


def test_volume_checkpoints_and_allocation_limits() -> None:
    item = LeniaVolumeCatalog.builtin().entries[0]
    size = (23, 24, 25)
    memory = LeniaVolume.estimate_bytes(size)
    with pytest.raises(ValueError):
        item.create_world(size, memory_bytes=memory - 1)
    with pytest.raises(ValueError):
        item.initial_state((64, 64, 20))
    with pytest.raises(ValueError):
        LeniaVolume((4096, 4096, 4096))
    w = item.create_world(size, memory_bytes=memory)
    w.step()
    w.set_start()
    w.step(2)
    raw = write_lenia_volume(w)
    reopened = read_lenia_volume(raw, memory_bytes=memory)
    assert reopened.generation == 3 and reopened.start_generation == 1
    assert write_lenia_volume(reopened) == raw
    reopened.reset()
    assert reopened.generation == 1
    np.testing.assert_array_equal(reopened.state, w.copy_start())
    reopened.step(2)
    np.testing.assert_array_equal(reopened.state, w.state)
    with pytest.raises(ValueError):
        read_lenia_experiment(raw)
    with pytest.raises(ValueError):
        read_lenia_volume(raw, memory_bytes=memory - 1)
    for corrupt in (raw[:-1], raw + b"x", raw[:-1] + bytes([raw[-1] ^ 1])):
        with pytest.raises(ValueError):
            read_lenia_volume(corrupt)
    h = struct.unpack_from("<I", raw, 8)[0] + 12
    for key, value in (
        ("depth", False),
        ("depth", 10),
        ("source_id", None),
        ("seed", 1),
        ("generation", 2**31),
        ("state_sha256", "bad"),
    ):
        manifest = json.loads(raw[12:h])
        manifest[key] = value
        changed = json.dumps(manifest).encode()
        with pytest.raises(ValueError):
            read_lenia_volume(raw[:8] + struct.pack("<I", len(changed)) + changed + raw[h:])


@pytest.mark.parametrize("plane, axis", [("XY", 0), ("XZ", 1), ("YZ", 2)])
def test_volume_render_order_and_occlusion(plane: str, axis: int) -> None:
    world = LeniaVolume((6, 7, 8), LeniaRule(radius=2))
    layers = np.moveaxis(world.state, axis, 0)
    layers[0, 0, 0] = 0.5
    layers[1, 0, 0] = 0.25
    layers[2, 0, 0] = 1.0
    layers[3, 0, 0] = 0.75
    layers[-1, 1, 0] = 0.25
    image = world.render_volume(plane)
    assert image.shape == layers.shape[1:]
    assert image[0, 0] == 0.25 + 0.5 * 0.25 * 0.25 + 0.5 * 0.75
    assert image[1, 0] == 0.0625
    assert np.count_nonzero(image) == 2
    assert world.projection(plane)[0, 0] == 1
    assert world.generation == 0
    with pytest.raises(ValueError):
        world.render_volume("ZX")
