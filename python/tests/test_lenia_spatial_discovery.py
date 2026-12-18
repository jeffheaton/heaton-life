"""Spatial discovery starts, map-relative matching and GUI handoff."""

import hashlib
import os
import struct
import time
from pathlib import Path

import numpy as np
import pytest

from heaton_life.lenia import (
    LeniaCourse,
    LeniaSearch,
    LeniaSearchRecipe,
    LeniaVolumeCatalog,
    find_lenia_matches,
    read_lenia_search,
    write_lenia_experiment,
    write_lenia_search,
    write_lenia_volume,
)


def test_keep_flow_position_against_environment() -> None:
    w = LeniaCourse.create(LeniaCourse.published(), 3)
    a = np.zeros_like(w.state)
    a[0, 8, 8] = 1
    w.set_state(a)

    def search() -> LeniaSearch:
        return LeniaSearch(
            LeniaSearchRecipe(w, size=1, horizon=1, warmup=0, interval=1, validation_seeds=())
        ).run()

    first = search()
    copy = read_lenia_search(write_lenia_search(first))
    assert find_lenia_matches(first.results[0], copy)[0].exact
    w.set_state(np.roll(a, 1, axis=-1))
    assert not find_lenia_matches(search().results[0], first)[0].near


def test_volume_identity_clock_and_corruption() -> None:
    w = LeniaVolumeCatalog.builtin().get("chan3d-003").create_world((32, 32, 32))
    recipe = LeniaSearchRecipe(w, size=1, horizon=2, warmup=0, interval=1)
    w.step(2)
    search = LeniaSearch(recipe).run()
    result = search.results[0]
    (match,) = find_lenia_matches(result, search)
    assert match.exact and match.id == w.source_id
    np.testing.assert_array_equal(
        result.create_control_volume().state, result.create_volume().state
    )
    with pytest.raises(TypeError):
        result.create_world()
    live = LeniaSearchRecipe(w, size=1, horizon=2, warmup=0, interval=1)
    assert live.create_volume().start_generation == 2
    np.testing.assert_array_equal(live.create_volume().copy_start(), w.state)
    assert live.worker_limit(4, live.worker_bytes) == 1
    with pytest.raises(ValueError):
        live.worker_limit(1, live.worker_bytes - 1)
    raw = write_lenia_search(search)
    assert raw[:8] == b"HSEARCH4"
    offset = 16 + struct.unpack_from("<i", raw, 12)[0]
    offset += 4 + struct.unpack_from("<i", raw, offset)[0]
    for pos in [7, offset, offset + 1]:
        data = bytearray(raw)
        data[pos] = ord("3") if pos == 7 else 2
        data[-32:] = hashlib.sha256(data[:-32]).digest()
        with pytest.raises(ValueError):
            read_lenia_search(bytes(data))


@pytest.mark.parametrize("volume", [True, False])
def test_spatial_dialog(volume: bool, tmp_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    from heaton_life.playground.lenia_discovery import DiscoveryDialog

    app = QApplication.instance() or QApplication([])
    raw = (
        write_lenia_volume(LeniaVolumeCatalog.builtin().entries[0].create_world((32, 32, 32)))
        if volume
        else write_lenia_experiment(LeniaCourse.create(LeniaCourse.published(), 3))
    )
    d = DiscoveryDialog(raw, zoo=tmp_path)

    def wait() -> None:
        until = time.monotonic() + 45
        while d._job is not None or d._preview is not None:
            assert time.monotonic() < until, d.status.text()
            app.processEvents()
            time.sleep(0.01)

    try:
        d.show()
        assert d.run.isEnabled()
        d.horizon.setValue(4)
        d.warmup.setValue(0)
        d.grid_size.setValue(1)
        d.rounds.setValue(0)
        d.run.click()
        wait()
        assert d.search and d.search.complete and d.selected and d._clips, d.status.text()
        assert d.search.recipe.is_volume == volume
        d.tabs.setCurrentIndex(2)
        if volume:
            d.projection.setCurrentText("YZ")
        wait()
        assert len(d._clips[0][0]) == 2
        d.horizons.setText("4, 8")
        d.verify.click()
        wait()
        assert d.report and len(d.report.trials) == 14, d.status.text()
        d._add_zoo()
        d._open_zoo()
        assert d.opened == raw
        assert (d.opened_volume is not None) == volume
    finally:
        d.close()
