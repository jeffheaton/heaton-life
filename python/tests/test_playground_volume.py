"""Offscreen checks for 3D Classic and the 2D/3D boundary in the Playground."""

import os
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PyQt6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFileDialog

from heaton_life.lenia import (
    ClassicLenia,
    LeniaCatalog,
    LeniaVolumeCatalog,
    read_lenia_volume,
    read_volume_specimen,
    write_lenia_specimen,
    write_lenia_volume,
    write_volume_specimen,
)
from heaton_life.playground.app import MainWindow
from heaton_life.playground.lenia_volume import VolumeDialog


@pytest.fixture(scope="module")
def app() -> QApplication:
    instance = QApplication.instance()
    assert instance is None or isinstance(instance, QApplication)
    return instance or QApplication([])


@pytest.fixture
def dialog(app: QApplication) -> Iterator[VolumeDialog]:
    view = VolumeDialog()
    view.show()
    app.processEvents()
    yield view
    view.reject()


def test_launch_and_close_during_update(app: QApplication, monkeypatch: pytest.MonkeyPatch) -> None:
    window = MainWindow(threaded=False)
    try:
        window.select_family("lenia-classic")
        assert not window._volume.isHidden()
        current = window._engine._sim
        assert isinstance(current, ClassicLenia)
        before = current.state.copy()

        def open_and_step(view: VolumeDialog) -> int:
            assert view.catalog.count() == 36
            assert view.world.source_id == "chan3d-003"
            view.play.click()
            assert view._future is not None and not view.step.isEnabled()
            pending = view._future
            view.reject()
            assert not view._timer.isActive()
            if not pending.cancelled():
                pending.result(timeout=10)
            assert view.world.generation == 0
            return view.result()

        monkeypatch.setattr(VolumeDialog, "exec", open_and_step)
        window._volume.click()
        np.testing.assert_array_equal(current.state, before)
        assert window._engine._sim is current
        window.select_family("lenia-flow")
        assert window._volume.isHidden()
    finally:
        window.close()


def test_linked_planes_and_depth_edits(dialog: VolumeDialog) -> None:
    for spin, n in zip(dialog.dimensions, (31, 32, 33), strict=True):
        spin.setValue(n)
    dialog.load.click()
    expected = LeniaVolumeCatalog.builtin().entries[0].create_world((31, 32, 33))
    np.testing.assert_array_equal(dialog.world.state, expected.state)
    dialog._pick("XZ", 4, 6)
    dialog._pick("YZ", 5, 7)
    assert dialog.position == (4, 5, 7)
    for pane in dialog.planes:
        assert pane.position == dialog.position
    xy = dialog.planes[0]
    QTest.mouseClick(  # type: ignore[call-overload]  # QtTest stub omits @staticmethod
        xy, Qt.MouseButton.LeftButton, pos=xy._area().center().toPoint()
    )
    assert dialog.position == (15, 16, 7)
    dialog.projection.setCurrentText("YZ")
    dialog.mode.setCurrentText("Volume")
    assert dialog.planes[3].mode == "Volume"
    image = dialog.planes[3].image
    assert (image.width(), image.height()) == (32, 33)
    dialog._pick("XY", 4, 5)
    dialog.corner.click()
    dialog._pick("XZ", 5, 8)
    dialog._pick("YZ", 6, 9)
    dialog.fill.click()
    expected.fill((4, 5, 7), (5, 6, 9), 1.0)
    np.testing.assert_array_equal(dialog.world.state, expected.state)
    dialog.undo.click()
    assert not dialog.world.state[7:10, 5:7, 4:6].any()
    dialog.redo.click()
    np.testing.assert_array_equal(dialog.world.state, expected.state)
    dialog.step.click()
    expected.step()
    assert dialog._future is not None
    dialog._future.result(timeout=10)
    dialog._poll()
    np.testing.assert_array_equal(dialog.world.state, expected.state)
    assert dialog.world.generation == 1
    dialog.undo.click()
    assert dialog.world.generation == 0
    dialog.play.click()
    dialog.play.click()
    assert not dialog.play.isEnabled()
    assert dialog._future is not None
    dialog._future.result(timeout=10)
    dialog._poll()
    assert dialog.play.isEnabled()
    np.testing.assert_array_equal(dialog.world.state, expected.state)


def test_volume_clipboard_is_dimension_aware(
    dialog: VolumeDialog, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Clipboard:
        raw = ""

        def text(self) -> str:
            return self.raw

        def setText(self, value: str) -> None:
            self.raw = value

    clip = Clipboard()
    monkeypatch.setattr(QApplication, "clipboard", lambda: clip)
    initial = dialog.world.state.copy()
    clip.setText(write_lenia_specimen(LeniaCatalog.builtin().entries[0]))
    dialog.paste.click()
    assert "3D" in dialog.status.text()
    assert not dialog.undo.isEnabled()
    np.testing.assert_array_equal(dialog.world.state, initial)
    dialog.corner.click()
    dialog._pick("XZ", 33, 34)
    dialog.copy.click()
    crop = read_volume_specimen(clip.text())
    assert crop.size == (2, 1, 3)
    dialog._pick("XY", 2, 4)
    dialog._pick("XZ", 2, 6)
    dialog.paste.click()
    np.testing.assert_array_equal(dialog.world.extract((2, 4, 6), (3, 4, 8)), crop.decode() / 255.0)
    dialog.undo.click()
    np.testing.assert_array_equal(dialog.world.state, initial)
    rule = dialog.world.rule
    clip.setText(write_volume_specimen(LeniaVolumeCatalog.builtin().entries[1]))
    dialog.paste.click()
    assert dialog.world.rule == rule and "different rule" in dialog.status.text()


def test_volume_reload_and_failed_import(
    dialog: VolumeDialog, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "volume.hlenia"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(path), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), ""))
    dialog.world.step()
    dialog.world.set_start()
    dialog.world.step()
    exact = write_lenia_volume(dialog.world)
    dialog._save()
    assert path.read_bytes() == exact
    dialog.catalog.setCurrentIndex(2)
    dialog.load.click()
    assert dialog.world.generation == 0
    dialog._open()
    assert write_lenia_volume(dialog.world) == exact
    assert dialog.world.start_generation == 1
    path.write_bytes(exact[:-1])
    dialog._open()
    assert "length" in dialog.status.text()
    assert write_lenia_volume(dialog.world) == exact
    dialog.dimensions[0].setValue(2048)
    dialog.load.click()
    assert write_lenia_volume(dialog.world) == exact
    path = tmp_path / "volume.json"
    dialog._save(export=True)
    crop = read_volume_specimen(path.read_bytes())
    assert crop.rule == dialog.world.rule
    np.testing.assert_array_equal(crop.decode(), np.rint(255 * read_lenia_volume(exact).state))
