"""Queued Lenia lab actions, generation cadence, fields and linked controls."""

import csv
import gzip
import os
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PyQt6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication, QFileDialog

from heaton_life.lenia import ClassicLenia, FlowLenia, LeniaBase, LeniaCatalog
from heaton_life.playground.app import MainWindow
from heaton_life.playground.engine import MAX_PENDING
from heaton_life.playground.lenia_study import Inspection, Pair, Reading

_ORBIUM = "chan-5eee3cb8e158551d"


@pytest.fixture(scope="module")
def app() -> QApplication:
    instance = QApplication.instance()
    assert instance is None or isinstance(instance, QApplication)
    return instance or QApplication([])


@pytest.fixture
def window(app: QApplication) -> Iterator[MainWindow]:
    w = MainWindow(threaded=False)
    w.select_family("lenia-classic")
    w._bridge.sig_open_creature.emit(LeniaCatalog.builtin().get(_ORBIUM), (256, 256))
    yield w
    w.close()


@pytest.mark.parametrize("key", ["lenia-classic", "lenia-asymptotic", "lenia-flow"])
def test_inspection_is_read_only_and_step_matches_preview(window: MainWindow, key: str) -> None:
    if key != "lenia-classic":
        window.select_family(key)
    sim = window._engine._sim
    assert isinstance(sim, LeniaBase)
    before = sim.state.tobytes()
    window._measure.click()
    lab = window._lab
    assert lab is not None
    lab.tabs.setCurrentIndex(1)
    page = lab.inspector
    assert page.snapshot is not None
    d = page.snapshot.diagnostic
    assert d.input_generation == 0
    assert d.kernel.sum() == pytest.approx(1.0)
    assert page.field.count() == (9 if key == "lenia-flow" else 6)
    for i in range(page.field.count()):
        page.field.setCurrentIndex(i)
        assert page.canvas.last_rgb is not None
    page.field.setCurrentIndex(page.field.findData("change"))
    assert "neutral 0" in page.legend.text()
    page.canvas.cell_pressed.emit(9, 2, 1)
    assert page.cell == (9, 2) and f"{d.change[2, 9]:.9g}" in page.probe.text()
    lab.palette_picker.setCurrentText("ice")
    lab.zoom.setCurrentText("8 px")
    lab.follow.click()
    page.canvas.cell_pressed.emit(9, 2, 1)
    dy, dx = page.shift
    h, w = sim.state.shape
    assert page.cell == ((9 - dx) % w, (2 - dy) % h)
    assert sim.generation == 0 and sim.state.tobytes() == before
    page.step.click()
    assert sim.generation == 1
    assert d.next_state.tobytes() == sim.state.tobytes()
    assert page.snapshot.diagnostic.input_generation == 1


def test_flow_brush_scales_only_the_display(window: MainWindow) -> None:
    window.select_family("lenia-flow")
    sim = window._engine._sim
    assert isinstance(sim, FlowLenia)
    sim.state.fill(0)
    sim.state[5, 4] = 2.5
    window._bridge.sig_paint.emit(4, 5, 1)
    assert sim.state[5, 4] == 3.5
    assert sim.frame()[5, 4] == 1
    assert "3.5" in window._status_readout.text()
    window._measure.click()
    lab = window._lab
    assert lab is not None and lab.behavior.reading is not None
    assert lab.behavior.reading.samples[-1].peak == 3.5
    lab.tabs.setCurrentIndex(2)
    page = lab.comparison
    page.variable.setCurrentIndex(page.variable.findData("family"))
    page.create_pair.click()
    assert page.pair is None and "[0, 1]" in lab.status.text()
    assert sim.state[5, 4] == 3.5
    window._bridge.sig_paint.emit(4, 5, 2)
    assert sim.state[5, 4] == 0


def test_cadence_survives_display_pressure_and_dt_edits(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window._measure.click()
    lab = window._lab
    assert lab is not None
    page = lab.behavior
    engine = window._engine
    page.cadence.setValue(3)
    page.restart.click()
    sim = engine._sim
    assert isinstance(sim, ClassicLenia)
    engine._pending = MAX_PENDING
    assert engine._advance(5)
    engine._publish()
    assert page.reading is not None and page.reading.count == 1
    engine.set_running(False)
    assert [s.generation for s in page.reading.samples] == [0, 3]
    before = page.reading.cells
    assert not before.flags.writeable and not np.shares_memory(before, sim.state)
    first_dt = sim.params.dt
    engine.set_params(sim.params.replace(dt=0.02))
    assert engine._advance(4)
    engine._publish(force=True)
    samples = page.reading.samples
    assert [s.generation for s in samples] == [0, 3, 6, 9]
    assert samples[-1].elapsed == pytest.approx(5 * first_dt + 4 * 0.02)
    assert samples[-1].revision == 1
    path = tmp_path / "trace"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
    page.export.click()
    with path.with_suffix(".csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 4 and rows[-1]["specimen_id"] == _ORBIUM
    assert rows[-1]["cadence"] == "3"
    window._undo.click()
    assert page.reading.count == 1 and page.reading.samples[0].generation == 5
    window._on_reset()
    assert page.reading.count == 1 and page.reading.samples[0].generation == 0
    lab.close()
    assert engine._study is None


@pytest.mark.parametrize("extinct", [True, False])
def test_pause_stops_at_sample_inside_transport_batch(window: MainWindow, extinct: bool) -> None:
    window._measure.click()
    lab = window._lab
    assert lab is not None
    page = lab.behavior
    page.cadence.setValue(2)
    if extinct:
        page.threshold.setValue(2)
        page.extinction.click()
    else:
        page.coverage.setValue(0.01)
        page.runaway.click()
    page.restart.click()
    window._bridge.sig_speed.emit(960)
    page.play_button.click()
    assert window.transport.playing
    window._engine._tick()
    assert window.canvas.generation == 2
    assert not window.transport.playing and not page.play_button.isChecked()
    assert "Paused at generation 2" in lab.status.text()
    assert page.reading is not None and page.reading.samples[-1].extinct == extinct


def test_compare_orbium_matches_edited_chan_field_and_resets_both_arms(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = window._engine
    assert engine._advance(150)
    sim = engine._sim
    assert isinstance(sim, ClassicLenia)
    control = sim.snapshot()
    window._measure.click()
    lab = window._lab
    assert lab is not None
    lab.tabs.setCurrentIndex(2)
    page = lab.comparison
    page.value.setText("0.005")
    page.create_pair.click()
    for _ in range(50):
        page.advance.click()
    assert page.pair is not None
    a, b = page.pair.a, page.pair.b
    assert (a.label, b.label) == ("sigma = 0.004", "sigma = 0.005")
    assert a.samples[-1].generation == b.samples[-1].generation == 200
    fixture = (
        Path(__file__).resolve().parents[2]
        / "vectors/lenia-experiments/orbium-256/orbium-200.f64.gz"
    )
    expected = np.frombuffer(gzip.decompress(fixture.read_bytes()), dtype="<f8")
    np.testing.assert_allclose(b.cells.ravel(), expected, atol=1e-6, rtol=0)
    assert a.cells.tobytes() != b.cells.tobytes()
    assert sim.snapshot() == control
    path = tmp_path / "pair.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
    page.export.click()
    with path.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 102 and rows[0]["arm"] == "A" and rows[-1]["arm"] == "B"
    page.reset.click()
    assert page.pair.a.cells.tobytes() == page.pair.b.cells.tobytes() == control.state
    assert page.pair.a.samples[-1].generation == 150
    assert len(page.pair.b.samples) == 1
    # A failed creation leaves the previous copies available.
    saved = page.pair
    page.value.setText("0")
    page.create_pair.click()
    assert page.pair is saved and page.advance.isEnabled()
    assert sim.snapshot() == control


def test_comparison_alignment_and_numeric_field(window: MainWindow) -> None:
    window._measure.click()
    lab = window._lab
    assert lab is not None
    lab.tabs.setCurrentIndex(2)
    page = lab.comparison
    page.create_pair.click()
    for _ in range(5):
        page.advance.click()
        assert page.pair is not None
        assert page.pair.a.cells.tobytes() == page.pair.b.cells.tobytes()
        assert page.pair.a.samples == page.pair.b.samples
    page.variable.setCurrentIndex(page.variable.findData("dt"))
    page.alignment.setCurrentIndex(1)
    page.value.setText(".002")
    page.create_pair.click()
    page.advance.click()
    assert page.pair.a.samples[-1].elapsed == pytest.approx(0.003125)
    assert page.pair.b.samples[-1].elapsed == pytest.approx(0.004)
    page.variable.setCurrentIndex(page.variable.findData("family"))
    page.variants.setCurrentIndex(page.variants.findData("lenia-flow"))
    page.create_pair.click()
    a, b = page.pair.a, page.pair.b
    assert a.cells.tobytes() == b.cells.tobytes()
    assert a.samples[-1].family == "lenia-classic" and b.samples[-1].family == "lenia-flow"
    assert a.samples[-1].specimen_id == b.samples[-1].specimen_id == ""
    page.advance.click()
    assert page.pair.a.cells.tobytes() != page.pair.b.cells.tobytes()
    window.select_family("lenia-flow")
    assert window._lab is None and window._engine._study is None


def test_worker_delivers_separate_samples_preview_and_paced_pairs(app: QApplication) -> None:
    w = MainWindow(threaded=True)
    w.show()
    loop = QEventLoop()
    timeout = QTimer()
    timeout.setSingleShot(True)
    timeout.timeout.connect(loop.quit)
    replies: list[object] = []

    def receive(_token: object, data: object) -> None:
        replies.append(data)
        loop.quit()

    def next_reply() -> object:
        timeout.start(10000)
        if not replies:
            loop.exec()
        assert timeout.isActive()
        timeout.stop()
        app.processEvents()
        return replies.pop(0)

    try:
        w.select_family("lenia-classic")
        w._engine.study_ready.connect(receive)
        w._measure.click()
        lab = w._lab
        assert lab is not None
        assert isinstance(next_reply(), Reading)
        lab.tabs.setCurrentIndex(1)
        assert isinstance(next_reply(), Inspection)
        lab.tabs.setCurrentIndex(2)
        lab.comparison.create_pair.click()
        assert isinstance(next_reply(), Pair)
        lab.comparison.steps.setValue(3)
        lab.comparison.advance.click()
        for _ in range(3):
            assert isinstance(next_reply(), Pair)
        pair = lab.comparison.pair
        assert pair is not None and pair.a.samples[-1].generation == 3
        assert pair.a.cells.tobytes() == pair.b.cells.tobytes()
        assert not lab.comparison.play.isChecked()
        lab.close()
        # Reopening observes the unchanged live world and starts with no active pair.
        w._measure.click()
        live = next_reply()
        assert isinstance(live, Reading) and live.samples[-1].generation == 0
        assert w._lab is not None and w._lab.comparison.pair is None
    finally:
        timeout.stop()
        w.close()


def test_time_alignment_rejects_excess_work_before_replacing_the_pair(window: MainWindow) -> None:
    window._measure.click()
    lab = window._lab
    assert lab is not None
    lab.tabs.setCurrentIndex(2)
    page = lab.comparison
    page.variable.setCurrentIndex(page.variable.findData("dt"))
    page.alignment.setCurrentIndex(1)
    page.value.setText(str(0.003125 / 256))
    page.create_pair.click()
    existing = page.pair
    assert existing is not None and existing.b.samples[0].dt == 0.003125 / 256
    page.value.setText(str(0.003125 / 257))
    page.create_pair.click()
    assert page.pair is existing and "256" in lab.status.text()
    page.alignment.setCurrentIndex(0)
    page.create_pair.click()
    assert page.pair is not existing and page.pair is not None
    assert page.pair.b.samples[0].dt == 0.003125 / 257
