"""Chan's catalog and independent Classic checkpoints (spec/lenia-catalog.md)."""

import hashlib
import json
from fractions import Fraction
from importlib.resources import files
from pathlib import Path

import numpy as np
import pytest

from heaton_life.lenia import (
    ClassicLenia,
    LeniaCatalog,
    LeniaParams,
    LeniaRule,
    decode_lenia_cells,
    read_lenia_specimen,
)

CASES = Path(__file__).resolve().parents[2] / "vectors" / "lenia-classic"
CATALOG_CASES = sorted(
    path.parent
    for path in CASES.glob("*/params.json")
    if "catalog" in json.loads(path.read_bytes())
)
DATA = files("heaton_life.lenia").joinpath("data")


def test_parorbium_identity() -> None:
    vector = json.loads((CASES / "parorbium-256" / "params.json").read_bytes())
    entry = vector["catalog"]
    catalog = LeniaCatalog.builtin()
    parorbium = catalog.get(entry["id"])
    assert catalog.revision == entry["revision"]
    assert catalog.search(entry["id"].upper()) == (parorbium,)
    assert parorbium in catalog.search("subfamily: Parorbinae")
    assert parorbium.source_index == entry["source_index"] == 22
    assert parorbium.code == "O4dp"
    assert parorbium.name == "Parorbium dividuus pedes"
    assert parorbium.rule == LeniaRule(radius=25, mu=0.11, sigma=0.011, dt=0.1)
    assert (parorbium.width, parorbium.height) == (79, 54)


@pytest.mark.parametrize("case", CATALOG_CASES, ids=lambda case: case.name)
def test_catalog_to_classic(case: Path) -> None:
    vector = json.loads((case / "params.json").read_bytes())
    entry = vector["catalog"]
    catalog = LeniaCatalog.builtin()
    item = catalog.get(entry["id"])
    assert catalog.revision == entry["revision"]
    assert item.code == entry["code"] and item.source_index == entry["source_index"]
    assert (item.width, item.height) == (entry["width"], entry["height"])
    assert item.decode().tobytes() == (case / entry["crop"]).read_bytes()
    assert item.rule == LeniaRule.from_params(LeniaParams.from_dict(vector["params"]))

    sim = item.create_world()
    assert isinstance(sim, ClassicLenia)
    assert sim.params.init == "array"
    assert sim.rule == item.rule
    start = sim.state.copy()
    for checkpoint in vector["checkpoints"]:
        expected = np.fromfile(case / checkpoint["file"], "<f8").reshape(checkpoint["shape"])
        sim.step(checkpoint["step"] - sim.generation)
        assert np.isfinite(sim.state).all()
        if sim.generation == 0:
            np.testing.assert_array_equal(sim.state, expected)
        else:
            np.testing.assert_allclose(sim.state, expected, atol=vector["epsilon"], rtol=0)
    sim.reset()
    assert sim.generation == 0
    np.testing.assert_array_equal(sim.state, start)


def test_corpus_counts_identity_duplicates_and_decoded_digests() -> None:
    catalog = LeniaCatalog.builtin()
    manifest = json.loads(DATA.joinpath("manifest.json").read_bytes())
    raw = DATA.joinpath("animals.json").read_bytes()
    assert catalog.sha256 == hashlib.sha256(raw).hexdigest()
    rows = json.loads(raw)
    assert len(catalog.entries) == len({item.id for item in catalog.entries}) == 530
    assert len({item.code for item in catalog.entries}) == 439
    assert len({item.name for item in catalog.entries}) == 435
    assert all(item.is_supported for item in catalog.entries)
    duplicates = catalog.search(" o2V ")
    assert duplicates == catalog.search("Orbium virtualis")
    assert [item.source_index for item in duplicates] == [9, 10]
    assert [item.rule.dt for item in duplicates] == [1 / 320, 1 / 1280]
    assert duplicates[0].id != duplicates[1].id
    with pytest.raises(KeyError):
        catalog.get("O2v")
    for item, entry in zip(catalog.entries, manifest["entries"], strict=True):
        assert item.id == entry["id"] and item.source_index == entry["source_index"]
        assert item.taxonomy == tuple(entry["taxonomy"])
        assert item.id == "chan-" + entry["cells_sha256"][:16]
        params = rows[entry["source_index"]]["params"]
        canonical = json.dumps(params, sort_keys=True, separators=(",", ":")).encode()
        assert hashlib.sha256(canonical).hexdigest() == entry["rule_sha256"]
        assert item.ring_text == params["b"] and item.time_steps == params["T"]
        assert item.rule == LeniaRule(
            params["R"],
            params["m"],
            params["s"],
            1 / params["T"],
            tuple(float(Fraction(b)) for b in params["b"].split(",")),
            params["kn"],
            params["gn"],
        )
        crop = item.decode()
        assert crop.dtype == np.uint8
        assert crop.shape == (entry["height"], entry["width"])
        assert hashlib.sha256(crop).hexdigest() == entry["cells_sha256"]


def test_multiring_metadata_and_rule_serialization() -> None:
    catalog = LeniaCatalog.builtin()
    (triple,) = catalog.search("3GH2s")
    assert triple.rule.weights == (11 / 12, 11 / 12, 1)
    assert triple.ring_text == "11/12,11/12,1"
    assert triple.is_supported
    assert triple.initial_state().shape == (256, 256)
    assert triple.decode().shape == (71, 75)
    for code in ("O2u", "3GH2s", "~S2p", "~4T2v"):
        item = next(entry for entry in catalog.entries if entry.code == code)
        assert LeniaRule.from_json(item.rule.to_json()) == item.rule
        params = item.rule.to_params(size=(256, 256))
        assert LeniaRule.from_params(LeniaParams.from_json(params.to_json())) == item.rule


def test_decoder_handles_extended_tags_repeat_counts_and_blank_rows() -> None:
    np.testing.assert_array_equal(
        decode_lenia_cells("BO.oX2pA2$byO!"),
        [[2, 15, 0, 255, 24, 25, 25], [0] * 7, [0, 255, 0, 0, 0, 0, 0]],
    )
    from heaton_life.init.rle import rle_decode, state_tag

    all_tags = "".join(state_tag(v) for v in range(256))
    assert decode_lenia_cells(all_tags + "!").tobytes() == bytes(range(256))
    # Ordinary Life files retain their two-state interpretation.
    assert rle_decode("BO.o!")[0].tolist() == [[2, 15, 0, 1]]
    assert rle_decode("BOo!")[0].tolist() == [[0, 1, 1]]


RULE = {"R": 2, "m": 0.11, "s": 0.011, "T": 10, "b": "1", "kn": 2, "gn": 2}


def test_single_record_lists_and_odd_centering() -> None:
    record = {"params": [{**RULE, "r": 1, "h": 1, "c": [0, 0]}], "cells": ["o$3B!"]}
    item = read_lenia_specimen(json.dumps([record]).encode())
    assert item.id is None
    assert item == read_lenia_specimen("\ufeff" + json.dumps(record))
    assert item.code == item.name == item.cname == ""
    assert item.rule.dt == 0.1
    assert item.time_steps == 10
    assert LeniaRule.from_params(item.rule.to_params()) == item.rule
    sim = item.create_world(size=(10, 9))
    expected = np.zeros((9, 10))
    expected[3, 3] = 1
    expected[4, 3:6] = 2 / 255
    np.testing.assert_array_equal(sim.state, expected)
    np.testing.assert_array_equal(item.initial_state(size=(10, 9)), expected)
    with pytest.raises(ValueError, match="radius"):
        ClassicLenia.from_rule(item.rule, size=(4, 9))
    with pytest.raises(ValueError, match="radius"):
        item.create_world(size=(4, 9))
    with pytest.raises(ValueError, match="oversized"):
        item.create_world(size=(4096, 4096))


def test_fractional_zero_bands_are_preserved_and_immutable() -> None:
    record = {"params": {**RULE, "b": "1,0, .5, 2., 1/3"}, "cells": "A!"}
    rule = read_lenia_specimen(json.dumps(record)).rule
    assert rule.weights == (1, 0, 0.5, 2, 1 / 3)
    data = rule.to_dict()
    restored = LeniaRule.from_dict(data)
    data["weights"].clear()
    assert hash(restored) == hash(rule) and restored == rule


@pytest.mark.parametrize(
    "cells",
    [
        "",
        "!",
        "o",
        "o!!",
        "o!b",
        "0o!",
        "01o!",
        "o2!",
        "p!",
        "p0X!",
        "yP!",
        "zA!",
        "A B!",
        "o%o!",
        "4097o!",
        "4096oA!",
        "A4096$!",
        "4096o1024$A!",
        pytest.param("9" * 10_000 + "o!", id="oversized-run"),
    ],
)
def test_bad_cells(cells: str) -> None:
    with pytest.raises(ValueError):
        decode_lenia_cells(cells)


@pytest.mark.parametrize(
    "changes",
    [
        {"R": 0},
        {"R": 13.5},
        {"T": 0},
        {"T": float("nan")},
        {"s": float("inf")},
        {"m": None},
        {"s": -1},
        {"kn": 0},
        {"gn": 4},
        {"kn": True},
        {"h": 0.5},
        {"r": 2},
        {"c": [0, 1]},
        {"b": ""},
        {"b": "1/0"},
        {"b": "-1"},
        {"b": "1/2/3"},
        {"b": ",1"},
        {"b": "1e3"},
        {"b": "0,0"},
        {"b": "1," * 64 + "1"},
        {"oops": 1},
    ],
)
def test_bad_rule(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        read_lenia_specimen(json.dumps({"cells": "A!", "params": {**RULE, **changes}}))


@pytest.mark.parametrize(
    "data",
    [
        "{}",
        "[]",
        '["A", "B"]',
        '{"cells":"A!", "cells":"B!"}',
        pytest.param(" " * 4_194_305, id="oversized-input"),
        "[" * 17 + "0" + "]" * 17,
        b"\xff",
        json.dumps({"cells": ["A!", "B!"], "params": RULE}),
        json.dumps({"cells": "A!", "params": [RULE, RULE]}),
    ],
)
def test_bad_records(data: str | bytes) -> None:
    with pytest.raises(ValueError):
        read_lenia_specimen(data)
