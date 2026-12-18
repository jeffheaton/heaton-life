"""Offscreen tests of the Classic browser and queued engine commands."""

import gzip
import os
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PyQt6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QComboBox, QFileDialog, QLineEdit, QMessageBox

from heaton_life.lenia import ClassicLenia, LeniaCatalog, read_lenia_specimen, write_lenia_catalog
from heaton_life.playground.app import MainWindow
from heaton_life.playground.lenia_browser import LeniaBrowser
from heaton_life.playground.registry import ClassicFormParams


@pytest.fixture(scope="module")
def app() -> QApplication:
    instance = QApplication.instance()
    assert instance is None or isinstance(instance, QApplication)
    return instance or QApplication([])


@pytest.fixture
def window(app: QApplication) -> Iterator[MainWindow]:
    w = MainWindow(threaded=False)
    w.select_family("lenia-classic")
    yield w
    w.close()


@pytest.mark.parametrize(
    ("index", "time_steps", "mass", "center"),
    [
        (0, 320, 22.399571463737544, 0.22548909238934317),
        (1, 1280, 1.9812288228512647, 0.026681826834614973),
    ],
)
def test_browser_opens_each_virtualis_at_its_exact_scale(
    window: MainWindow,
    monkeypatch: pytest.MonkeyPatch,
    index: int,
    time_steps: int,
    mass: float,
    center: float,
) -> None:
    # Generation-one values from Chan's CPU fields for animals.json rows 9 and 10.
    def choose(dialog: LeniaBrowser) -> int:
        dialog.search.setText("O2v")
        assert len(dialog.model.rows) == 2
        dialog.list.setCurrentIndex(dialog.model.index(index, 0))
        assert dialog.current is not None and dialog.current.time_steps == time_steps
        dialog._advance()
        dialog._open_button.click()
        return dialog.result()

    monkeypatch.setattr(LeniaBrowser, "exec", choose)
    window._creatures.click()
    sim = window._engine._sim
    assert isinstance(sim, ClassicLenia)
    item = LeniaCatalog.builtin().search("O2v")[index]
    assert sim.generation == 0 and sim.source == item
    assert window._form is not None and window._form.values()["dt"] == 1 / time_steps
    reference = item.create_world()
    np.testing.assert_array_equal(sim.state, reference.state)
    window._bridge.sig_step.emit()
    reference.step()
    np.testing.assert_array_equal(sim.state, reference.state)
    assert sim.state.sum() == pytest.approx(mass, abs=1e-10)
    assert sim.state[128, 128] == pytest.approx(center, abs=1e-12)
    window._bridge.sig_reset.emit()
    np.testing.assert_array_equal(sim.state, item.initial_state())


def test_browser_search_preview_cancel_and_filtered_import(
    window: MainWindow, app: QApplication, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sim = window._engine._sim
    browser = LeniaBrowser(window)
    browser.show()
    app.processEvents()
    assert len(browser.model.rows) == 530
    assert 0 < browser.model.thumbnail.cache_info().currsize <= 64
    browser.category.setCurrentIndex(1)
    assert 0 < len(browser.model.rows) < 530
    browser.category.setCurrentIndex(0)
    browser.search.setText("chan-96ba9af8df7fa144")
    item = browser.current
    assert item is not None and item.code == "3GH2s"
    browser._advance()
    assert browser._preview and browser._preview.generation > 0
    out = tmp_path / "creature.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(out), ""))
    browser._export_button.click()
    assert read_lenia_specimen(out.read_bytes()).id == item.id
    clipboard = QApplication.clipboard()
    assert clipboard is not None
    previous = clipboard.text()
    try:
        browser._copy_button.click()
        assert read_lenia_specimen(clipboard.text()).id == item.id
        browser._paste_button.click()
        assert browser._future is not None
        browser._future.result(timeout=10)
        browser._read_done()
        assert (
            len(browser.model.rows) == 1
            and browser.current is not None
            and browser.current.id == item.id
        )
    finally:
        clipboard.setText(previous)
    path = tmp_path / "group.json.gz"
    path.write_bytes(
        gzip.compress(write_lenia_catalog(LeniaCatalog.builtin().search("O2v")).encode())
    )
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    browser._import_button.click()
    assert browser._future is not None
    browser._future.result(timeout=10)
    browser._read_done()
    assert len(browser.model.rows) == 2
    before = browser.catalog
    browser._read_catalog(text="[{}]")
    with pytest.raises(ValueError):
        browser._future.result(timeout=10)
    browser._read_done()
    assert browser.catalog is before and "Cannot import" in browser.status.text()
    browser.reject()
    assert browser.chosen is None and not browser._timer.isActive()
    assert window._engine._sim is sim


def test_all_pinned_rules_round_trip_through_the_classic_editor(window: MainWindow) -> None:
    form = window._form
    assert form is not None
    for item in LeniaCatalog.builtin().entries:
        params = item.rule.to_params(size=(256, 256)).replace(init="array")
        form.set_values(params.to_dict())
        values = form.values()
        assert ClassicFormParams.from_dict(values).to_dict() == params.to_dict(), item.id


def test_linked_time_weights_and_functions_keep_exact_cells_and_reset(
    window: MainWindow, tmp_path: Path
) -> None:
    item = LeniaCatalog.builtin().get("chan-96ba9af8df7fa144")
    window._bridge.sig_open_creature.emit(item, (256, 256))
    window._bridge.sig_step.emit()
    engine = window._engine
    original = engine._sim
    assert isinstance(original, ClassicLenia)
    current = original.state.copy()
    form = window._form
    assert form is not None and form._period is not None
    weights = form._widgets["weights"]
    assert isinstance(weights, QLineEdit)
    assert weights.text() == "11/12,11/12,1"
    weights.setText("1/0")
    form._emit()
    assert engine._sim is original and weights.styleSheet()
    weights.setText("1,0,1/3")
    for key in ("kernel_id", "growth_id"):
        combo = form._widgets[key]
        assert isinstance(combo, QComboBox)
        combo.setCurrentIndex(2)
    form._period.setText("1280")
    form._period.textEdited.emit("1280")
    assert form.values()["dt"] == 1 / 1280
    form._emit()
    edited = engine._sim
    assert isinstance(edited, ClassicLenia)
    assert edited.rule.time_steps == 1280 and edited.rule.weights == (1, 0, 1 / 3)
    assert edited.rule.kernel_id == edited.rule.growth_id == 3
    assert edited.generation == 1
    np.testing.assert_array_equal(edited.state, current)
    path = tmp_path / "grid.json"
    window._bridge.sig_save_pattern.emit(str(path))
    assert read_lenia_specimen(path.read_bytes()).rule == edited.rule
    dt = form._widgets["dt"]
    assert isinstance(dt, QLineEdit)
    dt.setText("0.19")
    dt.textEdited.emit("0.19")
    assert float(form._period.text()) == 1 / 0.19
    form._emit()
    assert isinstance(engine._sim, ClassicLenia) and engine._sim.rule.dt == 0.19
    window._bridge.sig_reset.emit()
    np.testing.assert_array_equal(engine._sim.state, item.initial_state())
    window._on_preset(1)
    assert isinstance(engine._sim, ClassicLenia) and engine._sim.params.init == "blobs"
    assert engine._sim.params.width == 128 and engine._sim.rule.weights == (1.0,)


def test_stamp_mismatch_needs_confirmation_and_keeps_the_active_rule(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = LeniaCatalog.builtin().get("chan-d6475252fc81b1c0")
    sim = window._engine._sim
    assert isinstance(sim, ClassicLenia)
    saved = sim.snapshot()
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.No)
    window._bridge.sig_stamp_creature.emit(item, False)
    assert sim.snapshot() == saved
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
    window._bridge.sig_stamp_creature.emit(item, False)
    assert sim.rule == saved.rule and sim.snapshot().start == saved.start
    np.testing.assert_array_equal(sim.state[54:74, 54:74], item.decode() / 255.0)


def test_world_export_keeps_native_crop_until_an_edit_crosses_it(
    window: MainWindow, tmp_path: Path
) -> None:
    item = LeniaCatalog.builtin().get("chan-96ba9af8df7fa144")
    window._bridge.sig_open_creature.emit(item, (256, 256))
    path = tmp_path / "world.json"
    window._bridge.sig_save_pattern.emit(str(path))
    original = read_lenia_specimen(path.read_bytes())
    assert original.id == item.id
    assert (original.width, original.height) == (item.width, item.height)
    assert original.ring_text == item.ring_text
    sim = window._engine._sim
    assert isinstance(sim, ClassicLenia)
    sim.state[0, 0] = 0.5
    window._bridge.sig_save_pattern.emit(str(path))
    edited = read_lenia_specimen(path.read_bytes())
    assert edited.id is None and (edited.width, edited.height) == (256, 256)
    assert edited.decode()[0, 0] == 128 and sim.state[0, 0] == 0.5


def test_orbium_undo_restores_the_edit_boundary_after_fifty_steps(window: MainWindow) -> None:
    item = LeniaCatalog.builtin().get("chan-d6475252fc81b1c0")
    window._bridge.sig_open_creature.emit(item, (256, 256))
    engine = window._engine
    world = engine._sim
    assert isinstance(world, ClassicLenia)
    assert engine._advance(150)
    original = world.snapshot()
    form = window._form
    assert form is not None
    sigma = form._widgets["sigma"]
    assert isinstance(sigma, QLineEdit)
    for text in ("0.01", "0.016", "0.0165"):
        sigma.setText(text)
        sigma.textEdited.emit(text)
    form.flush()
    assert engine._sim is world and world.generation == 150
    assert world.rule == item.rule.replace(sigma=0.0165)
    assert world.snapshot().state == original.state
    assert engine._advance(50)
    edited = world.snapshot()
    window._undo.click()
    assert world.snapshot() == original and not window._undo.isEnabled()
    assert form.values()["sigma"] == item.rule.sigma
    window._redo.click()
    assert world.snapshot() == edited
    assert form.values()["sigma"] == 0.0165
    window._on_reset()
    assert world.generation == 0 and world.rule == edited.rule
    assert world.snapshot().state == original.start
    assert window._original.isEnabled()
    window._original.trigger()
    reopened = engine._sim
    assert isinstance(reopened, ClassicLenia)
    assert reopened.rule == item.rule and reopened.generation == 0


@pytest.mark.parametrize("family", ["lenia-classic", "lenia-asymptotic", "lenia-flow"])
def test_reconfigure_timeline_branch_and_start_clocks(window: MainWindow, family: str) -> None:
    from heaton_life.lenia import FlowLenia, LeniaBase

    window.select_family(family, {"init": "blobs"})
    engine = window._engine
    world, form = engine._sim, window._form
    assert isinstance(world, LeniaBase) and form is not None
    original = world.state.tobytes()
    window._bridge.sig_step.emit()
    old = world.state.tobytes()
    history = engine._history
    assert history is not None
    assert history.frames[0].params is history.frames[1].params
    change = {"theta": 1.31872341567285} if isinstance(world, FlowLenia) else {}
    window.transport.set_playing(True)
    window._on_params_edited(form.values() | {"radius": 14, "dt": 0.0287839823} | change)
    assert engine._running
    window.transport.set_playing(False)
    assert engine._sim is world and world.generation == 1 and world.state.tobytes() == old
    assert world.rule.radius == 14 and world.rule.dt == 0.0287839823
    assert world.copy_start().tobytes() == original
    window._bridge.sig_step.emit()
    altered = world.state.tobytes()
    window._timeline.setValue(1)
    assert world.rule.radius == 13 and world.state.tobytes() == old
    assert form.values()["radius"] == 13 and world.generation == 1
    window._timeline.setValue(3)
    assert world.rule.radius == 14 and world.state.tobytes() == altered
    assert form.values()["dt"] == 0.0287839823
    if isinstance(world, FlowLenia):
        assert world.params.theta == form.values()["theta"] == change["theta"]
    window._timeline.setValue(1)
    window._on_params_edited(form.values() | {"sigma": 0.010579129})
    assert window._timeline.maximum() == 2 and world.rule.radius == 13
    assert not window._redo.isEnabled()
    window._set_start()
    assert world.start_generation == 1
    window._bridge.sig_step.emit()
    window._on_params_edited(form.values() | {"radius": 15})
    window._on_reset()
    assert world.generation == 1 and world.state.tobytes() == old and world.rule.radius == 15
    window._reseed()
    seeded = engine._sim
    assert isinstance(seeded, LeniaBase) and seeded is not world and seeded.generation == 0
    assert seeded.rule == world.rule and seeded.params.seed == form.values()["seed"]


@pytest.mark.parametrize("adopt", [False, True])
def test_stamp_preference_through_browser_is_one_edit(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, adopt: bool
) -> None:
    item = LeniaCatalog.builtin().get("chan-d6475252fc81b1c0")

    def stamp(browser: LeniaBrowser) -> int:
        browser.search.setText(item.id)
        browser._stamp_button.click()
        return browser.result()

    monkeypatch.setattr(LeniaBrowser, "exec", stamp)
    sim = window._engine._sim
    assert isinstance(sim, ClassicLenia)
    window._bridge.sig_step.emit()
    before = sim.snapshot()
    window._stamp_rule.setCurrentText("Use specimen rule" if adopt else "Keep current rule")
    window.transport.set_playing(True)
    window._creatures.click()
    assert window.transport.playing and window._engine._running
    window.transport.set_playing(False)
    after = sim.snapshot()
    assert after.rule == (item.rule if adopt else before.rule)
    assert after.start == before.start and after.generation == before.generation
    assert after.state != before.state
    window._undo.click()
    assert sim.snapshot() == before and not window._undo.isEnabled()
    window._redo.click()
    assert sim.snapshot() == after


def test_superseded_rule_and_invalid_stamp_never_reach_history(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    from heaton_life.lenia import base

    engine = window._engine
    world = engine._sim
    assert isinstance(world, ClassicLenia) and window._form is not None
    before = world.snapshot()
    compile_spectrum = base._ring_spectrum

    def superseded(*args, **kwargs):
        engine.next_edit()  # a newer request arrived while this replacement was building
        return compile_spectrum(*args, **kwargs)

    monkeypatch.setattr(base, "_ring_spectrum", superseded)
    window._on_params_edited(window._form.values() | {"radius": 14})
    assert world.snapshot() == before and not window._undo.isEnabled()
    monkeypatch.setattr(base, "_ring_spectrum", compile_spectrum)

    window.select_family("lenia-classic", {"width": 32, "height": 32})
    world = engine._sim
    assert isinstance(world, ClassicLenia)
    before = world.snapshot()
    errors: list[str] = []
    engine.error.connect(errors.append)
    window._bridge.sig_adopt.emit(LeniaCatalog.builtin().get("chan-96ba9af8df7fa144"))
    assert errors and world.snapshot() == before and not window._undo.isEnabled()


@pytest.mark.parametrize("family", ["lenia-classic", "lenia-asymptotic", "lenia-flow"])
def test_portable_menu_round_trip_and_corruption(
    window: MainWindow, family: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from heaton_life.lenia import LeniaBase, write_lenia_experiment

    window.select_family(family, {"seed": 0xFFFFFFFF})
    engine = window._engine
    world = engine._sim
    assert isinstance(world, LeniaBase)
    window._bridge.sig_step.emit()
    window._set_start()
    window._bridge.sig_step.emit()
    before_paint = world.state.tobytes()
    window.canvas.stroke.emit(True)
    for x in range(12, 25):
        window._on_cell_pressed(x, 14, 1)
    window.canvas.stroke.emit(False)
    painted = world.state.tobytes()
    window._undo.click()
    assert world.state.tobytes() == before_paint
    window._redo.click()
    assert world.state.tobytes() == painted != before_paint
    expected = write_lenia_experiment(world)
    path = tmp_path / "painted.hlenia"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(path.with_suffix("")), ""))
    window._save_experiment()
    assert path.read_bytes() == expected
    window.select_family("lenia-classic")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    window._open_experiment()
    assert window._family is not None and window._family.key == family
    reopened = engine._sim
    assert isinstance(reopened, LeniaBase) and write_lenia_experiment(reopened) == expected
    assert window._form is not None and window._form.values()["seed"] == 0xFFFFFFFF
    window._on_params_edited(window._form.values() | {"radius": 14})
    assert engine._sim is reopened and reopened.generation == 2
    assert reopened.state.tobytes() == painted
    path.write_bytes(expected[:-1] + bytes([expected[-1] ^ 1]))
    window._open_experiment()
    assert engine._sim is reopened and reopened.rule.radius == 14
    window._on_reset()
    assert reopened.generation == 1 and reopened.state.tobytes() == world.copy_start().tobytes()


def test_external_source_labels_survive_experiment_then_chan_export(
    window: MainWindow, tmp_path: Path
) -> None:
    from dataclasses import replace

    item = replace(
        LeniaCatalog.builtin().entries[0],
        id="local-orbit",
        code="alt-1",
        name="First orbit",
        cname="環",
    )
    window._bridge.sig_open_creature.emit(item, (256, 256))
    path = tmp_path / "incoming.hlenia"
    window._bridge.sig_save_experiment.emit(str(path))
    window._bridge.sig_open_experiment.emit(str(path))
    assert not window._original.isEnabled()
    output = tmp_path / "outgoing.json"
    window._bridge.sig_save_pattern.emit(str(output))
    result = read_lenia_specimen(output.read_bytes())
    assert (result.code, result.name, result.cname) == (item.code, item.name, item.cname)
    np.testing.assert_array_equal(result.decode(), item.decode())


def test_pausing_a_backlogged_worker_publishes_the_final_lenia_frame(app: QApplication) -> None:
    from heaton_life.playground.engine import SimEngine

    engine = SimEngine()
    engine.start()
    frames: list[int] = []
    positions: list[tuple[int, int]] = []
    engine.frame_ready.connect(lambda _, gen: frames.append(gen))
    engine.history_changed.connect(lambda cursor, size, *_: positions.append((cursor, size)))
    try:
        engine.load("lenia-classic", ClassicFormParams(), "ice")
        engine.set_running(True)
        for _ in range(3):
            engine._tick()
        assert engine.generation == 3
        assert frames == [0, 1] and positions[-1] == (1, 2)
        engine.set_running(False)
        engine.frame_shown()
        engine.frame_shown()
        engine.set_running(False)
        assert frames == [0, 1, 3] and positions[-1] == (3, 4)
    finally:
        engine.shutdown()


def test_delayed_flow_edit_does_not_reconfigure_asymptotic(window: MainWindow) -> None:
    from heaton_life.lenia import AsymptoticLenia
    from heaton_life.playground.registry import FlowFormParams

    window.select_family("lenia-asymptotic")
    engine = window._engine
    world = engine._sim
    assert isinstance(world, AsymptoticLenia)
    before = world.params
    engine.edit_lenia(FlowFormParams(theta=0.25, radius=15), engine.next_edit())
    assert world.params is before and engine._sim is world
    assert not window._undo.isEnabled()


def test_time_authority_and_ring_spelling_are_undoable_edits(window: MainWindow) -> None:
    from heaton_life.lenia import read_lenia_experiment, write_lenia_experiment

    item = LeniaCatalog.builtin().get("chan-5eee3cb8e158551d")
    window._bridge.sig_open_creature.emit(item, (256, 256))
    window._bridge.sig_step.emit()
    world = window._engine._sim
    form = window._form
    assert isinstance(world, ClassicLenia) and form is not None
    field = world.state.tobytes()
    dt, weights = form._widgets["dt"], form._widgets["weights"]
    assert isinstance(dt, QLineEdit) and isinstance(weights, QLineEdit)
    assert world.rule.time_steps == 320 and world.rule.ring_text == "1"
    dt.textEdited.emit(dt.text())
    form.flush()
    assert world.rule.time_steps is None and world.rule.dt == 0.003125
    weights.setText("1/1")
    weights.textEdited.emit(weights.text())
    form.flush()
    assert world.rule.ring_text == "1/1" and world.rule == item.rule
    saved = read_lenia_experiment(write_lenia_experiment(world))
    assert saved.rule.ring_text == "1/1" and saved.rule.time_steps is None
    window._undo.click()
    assert world.rule.time_steps is None and world.rule.ring_text == "1"
    window._undo.click()
    assert world.rule.time_steps == 320 and world.rule.ring_text == "1"
    window._redo.click()
    window._redo.click()
    assert world.rule.ring_text == "1/1" and world.rule.time_steps is None
    assert world.generation == 1 and world.state.tobytes() == field


@pytest.mark.parametrize("family", ["lenia-asymptotic", "lenia-flow"])
def test_reseed_preserves_scalar_time_authority_and_unit_band(
    window: MainWindow, family: str
) -> None:
    from heaton_life.lenia import LeniaBase

    window.select_family(family, {"ring_text": "1/1"})
    assert window._form is not None
    values = window._form.values() | {"dt": 0.005, "time_steps": 200.0}
    window._on_params_edited(values)
    window._bridge.sig_reseed.emit(111)
    world = window._engine._sim
    assert isinstance(world, LeniaBase)
    assert world.params.seed == 111 and world.rule.time_steps == 200.0
    assert world.rule.ring_text == "1/1"


def test_threaded_experiment_reply_cannot_replace_a_newer_family(
    app: QApplication, tmp_path: Path
) -> None:
    from PyQt6.QtCore import QEventLoop, QTimer

    from heaton_life.lenia import FlowLenia, write_lenia_experiment

    path = tmp_path / "flow.hlenia"
    path.write_bytes(write_lenia_experiment(FlowLenia()))
    window = MainWindow(threaded=True)
    loop = QEventLoop()
    timeout = QTimer()
    timeout.setSingleShot(True)
    timeout.timeout.connect(loop.quit)
    window._engine.frame_ready.connect(lambda _rgb, gen: loop.quit() if gen == 1 else None)
    try:
        window.select_family("lenia-classic")
        window._bridge.sig_open_experiment.emit(str(path))
        window.select_family("lenia-asymptotic")
        window._bridge.sig_step.emit()
        timeout.start(10000)
        loop.exec()
        assert timeout.isActive()
        assert window._family is not None and window._family.key == "lenia-asymptotic"
        assert window._family is window._engine._family
        assert window._form is not None and "theta" not in window._form.values()
    finally:
        timeout.stop()
        window.close()
    assert window._thread is not None and window._thread.isFinished()


def test_pending_edit_cannot_replace_slow_experiment_open(
    app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from time import sleep

    from PyQt6.QtCore import QEventLoop, QTimer

    from heaton_life.lenia import read_lenia_experiment, write_lenia_experiment
    from heaton_life.playground import engine as engine_module

    def slow_read(data: bytes):
        sleep(0.32)  # longer than the 150 ms form debounce
        return read_lenia_experiment(data)

    world = LeniaCatalog.builtin().get("chan-5eee3cb8e158551d").create_world()
    world.set_state(world.state, 200, keep_start=True)
    path = tmp_path / "orbium.hlenia"
    path.write_bytes(write_lenia_experiment(world))
    monkeypatch.setattr(engine_module, "read_lenia_experiment", slow_read)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    window = MainWindow(threaded=True)
    loop = QEventLoop()
    timeout = QTimer()
    timeout.setSingleShot(True)
    timeout.timeout.connect(loop.quit)
    window._engine.experiment_opened.connect(lambda *_: window._bridge.sig_step.emit())
    window._engine.frame_ready.connect(lambda _rgb, gen: loop.quit() if gen == 201 else None)
    try:
        window.select_family("lenia-classic")
        assert window._form is not None
        sigma = window._form._widgets["sigma"]
        assert isinstance(sigma, QLineEdit)
        sigma.setText("0.03")
        sigma.textEdited.emit(sigma.text())
        assert window._form._debounce.isActive()
        window._open_experiment()
        assert not window._form._debounce.isActive()
        timeout.start(10000)
        loop.exec()
        assert timeout.isActive()
        opened = window._engine._sim
        assert isinstance(opened, ClassicLenia) and opened.rule == world.rule
        assert opened.generation == 201 and opened.state.shape == (256, 256)
        assert window._form.isEnabled() and window._form.values()["width"] == 256
    finally:
        timeout.stop()
        window.close()
