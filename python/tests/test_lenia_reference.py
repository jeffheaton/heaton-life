"""Always verify counts. Optional Chan CPU archives independently check evolution and diagnostics."""

import hashlib
import json
import os
from collections import Counter
from dataclasses import replace
from zipfile import ZipFile

import numpy as np

from heaton_life.lenia import (
    ClassicLenia,
    LeniaCatalog,
    LeniaRule,
    LeniaSnapshot,
    read_lenia_experiment,
    write_lenia_experiment,
)

MANIFEST_SHA256 = "9718faec3ed33da95535ad85fc5072f139bee048106025a34f2c584bff2f59aa"


def _read(archive: ZipFile, name: str, digest: str) -> bytes:
    # The manifest and individual 256 × 256 fields each fit in 1 MiB.
    assert archive.getinfo(name).file_size <= 1024 * 1024, name
    data = archive.read(name)
    assert hashlib.sha256(data).hexdigest() == digest, name
    return data


def _check_observations(catalog: LeniaCatalog, archive: ZipFile) -> None:
    """Compare six planes per creature for the first step on the 256 × 256 torus."""
    checked = 0
    for item in catalog.entries:
        label = f"{item.id} ({item.code}, row {item.source_index})"
        control, world = item.create_world(), item.create_world()
        control.step()
        capture = world.step_diagnostics()
        assert capture.input_generation == 0 and world.generation == 1, label
        baseline = control.state.tobytes()
        assert baseline == world.state.tobytes() == capture.next_state.tobytes(), label
        for name, plane in (
            ("current", capture.state),
            ("kernel", capture.kernel),
            ("potential", capture.potential),
            ("growth", capture.growth),
            ("change", capture.change),
            ("next", capture.next_state),
        ):
            key = f"{item.source_index}/{name}.f64"
            assert archive.getinfo(key).file_size == 256 * 256 * 8, key
            raw = archive.read(key)
            if name == "current":
                assert plane.astype("<f8", copy=False).tobytes() == raw, label
            expected = np.frombuffer(raw, dtype="<f8").reshape(256, 256)
            np.testing.assert_allclose(
                plane, expected, rtol=0, atol=1e-6, equal_nan=False, err_msg=f"{label} {name}"
            )
            checked += 1
    assert checked == 530 * 6


def test_classic_catalog_compatibility() -> None:
    catalog = LeniaCatalog.builtin()
    entries = catalog.entries
    assert len(entries) == 530
    assert len({e.code for e in entries}) == 439
    assert sum(len(e.rule.weights) > 1 for e in entries) == 402
    profiles = Counter((e.rule.kernel_id, e.rule.growth_id) for e in entries)
    assert profiles == {(1, 1): 523, (2, 2): 5, (3, 3): 2}

    observations = os.environ.get("HEATON_LIFE_LENIA_OBSERVATIONS")
    if observations:
        with ZipFile(observations) as planes:
            _check_observations(catalog, planes)

    path = os.environ.get("HEATON_LIFE_LENIA_REFERENCE")
    if not path:
        return

    checked: Counter[int] = Counter()
    with ZipFile(path) as archive:
        manifest = json.loads(_read(archive, "manifest.json", MANIFEST_SHA256))
        assert manifest["catalog_sha256"] == catalog.sha256
        for item, case in zip(entries, manifest["cases"], strict=True):
            label = f"{item.id} ({item.code}, row {item.source_index})"
            assert item.source_index == case["source_index"] and item.code == case["code"], label
            world = item.create_world()
            start = world.state.astype("<f8", copy=False).tobytes()
            assert hashlib.sha256(start).hexdigest() == case["initial_f64_sha256"], label
            for checkpoint in case["checkpoints"]:
                step = checkpoint["step"]
                data = _read(archive, checkpoint["file"], checkpoint["sha256"])
                expected = np.frombuffer(data, dtype="<f8").reshape(256, 256)
                world.step(step - world.generation)
                assert world.generation == step, label
                np.testing.assert_allclose(
                    world.state,
                    expected,
                    rtol=0,
                    atol=1e-6,
                    equal_nan=False,
                    err_msg=f"{label} at generation {step}",
                )
                checked[step] += 1

            # Resume without looking up the source creature. Both planes must be lossless.
            saved = world.snapshot()
            rule = LeniaRule.from_metadata(saved.rule.to_metadata())
            restored = ClassicLenia.restore(
                LeniaSnapshot(
                    saved.width, saved.height, saved.generation, rule, saved.state, saved.start
                )
            )
            assert restored.generation == world.generation and restored.rule == item.rule, label
            assert restored.state.tobytes() == world.state.tobytes(), label
            # Recompile a different profile on the live field, save that edit, and
            # switch back after a portable round trip. The next step must still agree.
            world.reconfigure(LeniaRule(radius=7))
            resumed = read_lenia_experiment(write_lenia_experiment(world))
            assert isinstance(resumed, ClassicLenia) and resumed.source == item, label
            assert resumed.snapshot() == replace(saved, rule=world.rule), label
            resumed.reconfigure(item.rule)
            resumed.step()
            restored.step()
            assert resumed.state.tobytes() == restored.state.tobytes(), label
            restored.reset()
            assert restored.generation == 0, label
            assert restored.state.astype("<f8", copy=False).tobytes() == start, label
    assert checked == {1: 530, 10: 13}
