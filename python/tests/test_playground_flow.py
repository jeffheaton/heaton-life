"""Exercise the PyQt worker path, including history, restart and search."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PyQt6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from heaton_life.lenia import (
    FlowLenia,
    FlowTransport,
    LeniaInteraction,
    LeniaRule,
    write_lenia_experiment,
)
from heaton_life.playground.app import MainWindow


@pytest.fixture
def window() -> Iterator[MainWindow]:
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    window = MainWindow(threaded=False)
    try:
        window.select_family("lenia-flow")
        yield window
    finally:
        window.close()


def test_flow_controls_restore_fields_and_search_on_copies(
    window: MainWindow, tmp_path: Path
) -> None:
    panel = window._flow
    engine = window._engine
    assert panel.tools.isHidden()
    panel.example.click()
    world = engine._sim
    assert isinstance(world, FlowLenia) and world.is_extended
    assert not panel.tools.isHidden() and not window._reseed_action.isEnabled()
    assert window._form is not None and window._form.isHidden()
    original = write_lenia_experiment(world)
    for name in ("Identity", "Velocity", "Mass change", "Density"):
        panel.view.setCurrentText(name)
        assert engine._flow.view == name
    assert write_lenia_experiment(world) == original
    engine.paint(26, 32, 1)
    assert world.walls[32, 26] and world.removed == 0.6
    window._undo.click()
    assert write_lenia_experiment(world) == original
    window._redo.click()
    assert world.walls[32, 26]
    panel.brush.setCurrentText("Source")
    engine.paint(25, 31, 1)
    panel.noise.click()
    assert len(world.events) == 1
    window._undo.click()
    assert not world.events
    window._redo.click()
    engine.set_start()
    start = write_lenia_experiment(world)
    engine.single_step()
    future = write_lenia_experiment(world)
    assert world.injected > 0
    engine.restore_frame(0)
    assert write_lenia_experiment(world) == start
    engine.single_step()
    assert write_lenia_experiment(world) == future
    engine.reset()
    assert write_lenia_experiment(world) == start
    panel.steps.setValue(3)
    panel.layout_box.setCurrentText("upper")
    panel.trial.click()
    assert "residual" in panel.results.text()
    panel.search.click()
    assert "held out" in panel.results.text() and not panel.apply_best.isHidden()
    assert write_lenia_experiment(world) == start
    panel.apply_best.click()
    assert engine._sim is not world and isinstance(engine._sim, FlowLenia)
    assert engine._sim.events == world.events
    out = tmp_path / "winner.hlenia"
    engine.save_experiment(str(out))
    engine.open_experiment(str(out))
    assert isinstance(engine._sim, FlowLenia)
    assert write_lenia_experiment(engine._sim) == out.read_bytes()
    window._presets.activated.emit(1)
    assert isinstance(engine._sim, FlowLenia) and not engine._sim.is_extended
    assert panel.tools.isHidden() and not window._form.isHidden()


def test_channel_selection_targets_multichannel_experiments(
    window: MainWindow, tmp_path: Path
) -> None:
    rule = LeniaRule.network(
        4,
        0.2,
        2,
        [LeniaInteraction(source=0, destination=1), LeniaInteraction(source=1, destination=0)],
    )
    world = FlowLenia.from_rule(
        rule, size=(48, 32), init=np.zeros((2, 32, 48)), transport=FlowTransport()
    )
    source = tmp_path / "coupled.hlenia"
    source.write_bytes(write_lenia_experiment(world))
    engine = window._engine
    engine.open_experiment(str(source))
    panel = window._flow
    assert panel.channel.maximum() == 1 and panel.view.findText("Identity") == -1
    panel.channel.setValue(1)
    panel.brush.setCurrentText("Matter")
    engine.paint(1, 2, 1)
    panel.view.setCurrentText("Velocity")
    panel.view.setCurrentText("Mass change")
    panel.noise.click()
    engine.single_step()
    current = engine._sim
    assert isinstance(current, FlowLenia)
    assert current.events[0].channel == 1
    assert current.channel(0).sum() == 0 and current.channel(1).sum() > 0.6
    panel.example.click()
    assert panel.channel.maximum() == 0


def test_cancel_before_worker_receives_search(window: MainWindow) -> None:
    panel = window._flow
    panel.example.click()
    world = window._engine._sim
    assert isinstance(world, FlowLenia)
    original = write_lenia_experiment(world)
    # A cancel can reach the GUI before the queued worker call runs.
    panel.command.disconnect(window._flow_command)
    requests = []
    panel.command.connect(requests.append)
    panel.search.click()
    assert not panel.cancel_button.isHidden()
    panel.cancel_button.click()
    window._engine.flow_command(requests.pop())
    assert "canceled" in panel.results.text()
    assert panel.cancel_button.isHidden()
    assert panel.tools.isEnabled() and panel.apply_best.isHidden()
    assert write_lenia_experiment(world) == original


def test_interrupt_stops_playback_at_complete_generation(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    window._flow.example.click()
    engine = window._engine
    w = engine._sim
    assert isinstance(w, FlowLenia)
    original = w.step

    def interrupted(n: int = 1) -> None:
        original(n)
        engine.interrupt()

    monkeypatch.setattr(w, "step", interrupted)
    assert engine._advance(12)
    assert w.generation == 1
    monkeypatch.setattr(w, "step", original)
    assert engine._advance(3)
    assert w.generation == 4
