"""The PyQt worker edits, renders and stores the same planar world."""

import os
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PyQt6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QComboBox

from heaton_life.lenia import (
    ClassicLenia,
    expanded_example,
    read_expanded_specimen,
    write_expanded_lenia,
    write_lenia_catalog,
    write_lenia_specimen,
)
from heaton_life.playground.app import MainWindow
from heaton_life.playground.lenia_network import NetworkDialog


@pytest.fixture
def window() -> Iterator[MainWindow]:
    app = QApplication.instance() or QApplication([])
    assert app
    window = MainWindow(threaded=False)
    window.select_family("lenia-classic")
    yield window
    window.close()


def test_stamp_all_channels_and_reject_mismatch() -> None:
    w = expanded_example(3, size=(128, 128))
    source = w.source
    assert source is not None
    item = read_expanded_specimen(write_lenia_specimen(source))
    with pytest.raises(ValueError, match="individually"):
        write_lenia_catalog([item])
    original = w.state.copy()
    w.state.fill(0.0)
    item.stamp(w, (128 - item.width) // 2, (128 - item.height) // 2)
    np.testing.assert_array_equal(w.state, original)
    wrong = expanded_example(2)
    before = wrong.state.copy()
    with pytest.raises(ValueError, match="channel"):
        item.stamp(wrong, 0, 0, adopt_rule=True)
    np.testing.assert_array_equal(wrong.state, before)
    assert wrong.channels == 2


def test_planar_undo_and_reopen(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    engine = window._engine
    world = expanded_example(3, size=(128, 128))
    item = read_expanded_specimen(write_expanded_lenia(world))
    frames = []
    engine.frame_ready.connect(lambda rgb, g: frames.append(rgb))
    engine.open_creature(item, (128, 128))
    live = engine._sim
    assert isinstance(live, ClassicLenia)
    np.testing.assert_array_equal(frames[-1], world.composite())
    panel = window._network
    assert panel.tabs.count() == 3
    panel.tabs.setCurrentIndex(2)
    panel.scale.setValue(0.5)
    np.testing.assert_array_equal(frames[-1], world.composite([1.0, 1.0, 0.5]))
    panel.color.click()
    assert not engine._composite
    engine._paint(10, 10, 1)
    np.testing.assert_array_equal(live.state[:2], world.state[:2])
    assert live.channel(2)[10, 10] == 1.0
    painted = live.state.copy()
    engine.restore_frame(-1)
    np.testing.assert_array_equal(live.state, world.state)
    engine.restore_frame(-2)
    np.testing.assert_array_equal(live.state, painted)

    def edit(dialog: NetworkDialog) -> int:
        assert dialog.matrix.rowCount() == 3
        first = dialog.grid.verticalHeaderItem(0)
        assert first is not None and first.text() == "0"
        dialog._show_pair(0, 2)
        i = dialog.grid.currentRow()
        assert (dialog._index(i, 0), dialog._index(i, 1)) == (0, 2)
        strength = dialog.grid.item(i, 4)
        assert strength is not None
        strength.setText("-1")
        dialog._apply()
        assert not dialog.result()
        strength.setText("0")
        dialog._apply()
        return dialog.result()

    monkeypatch.setattr(NetworkDialog, "exec", edit)
    panel.edit.click()
    changed = live.rule
    assert changed != world.rule and len(changed.interactions) == 9
    assert any(
        e.strength == 0 and e.destination == 2 and e.source == 0 for e in changed.interactions
    )
    np.testing.assert_array_equal(live.state, painted)
    engine.restore_frame(-1)
    assert live.rule == world.rule
    engine.restore_frame(-2)
    assert live.rule == changed
    engine.single_step()
    path = str(tmp_path / "planes.hlenia")
    engine.save_experiment(path)
    engine.open_experiment(path)
    restored = engine._sim
    assert isinstance(restored, ClassicLenia) and restored.rule == changed
    assert restored.generation == 1 and panel.color.isChecked()
    np.testing.assert_array_equal(restored.state, live.state)
    restored.reset()
    np.testing.assert_array_equal(restored.state, world.state)


def test_add_kernel_and_restore_scalar_form(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    def edit(dialog: NetworkDialog) -> int:
        dialog._duplicate()
        kernel = dialog.grid.cellWidget(1, 2)
        assert isinstance(kernel, QComboBox)
        kernel.setCurrentIndex(3)
        dialog._apply()
        return dialog.result()

    monkeypatch.setattr(NetworkDialog, "exec", edit)
    live = window._engine._sim
    assert isinstance(live, ClassicLenia)
    start = live.state.copy()
    window._network.edit.click()
    assert len(live.rule.interactions) == 2 and live.rule.interactions[1].kernel_id == 4
    assert window._form is not None and window._form.isHidden()
    window._engine.restore_frame(-1)
    assert live.rule.is_simple and not window._form.isHidden()
    np.testing.assert_array_equal(live.state, start)
