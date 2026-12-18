"""Expanded Lenia browser, channel selection and independent interaction inspection."""

from __future__ import annotations

import csv
import gzip
import os
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PyQt6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QFileDialog

from heaton_life.lenia import (
    ClassicLenia,
    expanded_example,
    read_expanded_specimen,
    write_lenia_experiment,
)
from heaton_life.playground.app import MainWindow
from heaton_life.playground.lenia_browser import LeniaBrowser
from heaton_life.playground.lenia_lab import LeniaLab


@pytest.fixture
def study(tmp_path: Path) -> Iterator[tuple[LeniaLab, ClassicLenia]]:
    instance = QApplication.instance() or QApplication([])
    assert isinstance(instance, QApplication)
    window = MainWindow(threaded=False)
    try:
        window.select_family("lenia-classic")
        path = tmp_path / "network.hlenia"
        path.write_bytes(write_lenia_experiment(expanded_example(3, size=(128, 128))))
        window._bridge.sig_open_experiment.emit(str(path))
        world = window._engine._sim
        assert isinstance(world, ClassicLenia) and world.channels == 3
        window._measure.click()
        assert window._lab is not None
        yield window._lab, world
    finally:
        window.close()


def test_lab_selects_plane_and_interaction_and_samples_weighted_response(
    study: tuple[LeniaLab, ClassicLenia], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab, world = study
    behavior = lab.behavior
    behavior.channel.setCurrentIndex(2)
    assert behavior.reading is not None
    assert behavior.reading.samples[-1].channel == 2
    np.testing.assert_array_equal(behavior.reading.cells, world.channel(2))
    behavior.step_button.click()
    assert behavior.reading.samples[-1].mass == world.channel(2).sum()
    output = tmp_path / "trace.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(output), ""))
    behavior.export.click()
    with output.open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 2 and all(row["channels"] == "3" and row["channel"] == "2" for row in rows)

    frozen = world.snapshot()
    lab.tabs.setCurrentWidget(lab.inspector)
    page = lab.inspector
    assert page.interaction.count() == 9 and page.channel.count() == 3
    page.channel.setCurrentIndex(1)
    page.interaction.setCurrentIndex(7)
    snapshot = page.snapshot
    assert snapshot is not None and snapshot.center.channel == 1
    expected = world.preview_step(7)
    assert snapshot.diagnostic.interaction == 7
    np.testing.assert_array_equal(snapshot.plane("growth"), expected.growth[1])
    np.testing.assert_array_equal(snapshot.plane("contribution"), expected.contribution)
    np.testing.assert_array_equal(snapshot.response, world.growth_response(snapshot.domain, 7))
    for key in (
        "state",
        "kernel",
        "potential",
        "response",
        "contribution",
        "growth",
        "change",
        "next_state",
    ):
        index = page.field.findData(key)
        assert index >= 0
        page.field.setCurrentIndex(index)
        assert page.canvas.last_rgb is not None and page.canvas.last_rgb.shape == (128, 128, 3)
    page.canvas.cell_pressed.emit(63, 64, 1)
    assert "Interaction response" in page.probe.text()
    assert f"{expected.growth[1, 64, 63]:.9g}" in page.probe.text()
    assert world.snapshot() == frozen
    page.step.click()
    np.testing.assert_array_equal(world.state, expected.next_state)


def test_lab_compares_selected_edge_on_one_channel_and_exports_both_arms(
    study: tuple[LeniaLab, ClassicLenia], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab, world = study
    frozen = world.snapshot()
    lab.tabs.setCurrentWidget(lab.comparison)
    page = lab.comparison
    assert page.variable.findData("family") == -1
    page.channel.setCurrentIndex(2)
    page.interaction.setCurrentIndex(2)
    page.variable.setCurrentIndex(page.variable.findData("strength"))
    edge = world.rule.interactions[2]
    assert float(page.value.text()) == edge.strength
    page.value.setText("0")
    page.create_pair.click()
    before = page.pair
    assert before is not None and before.b.samples[0].channel == 2
    np.testing.assert_array_equal(before.b.cells, world.channel(2))
    page.advance.click()
    other = world.with_rule(world.rule.with_interaction(2, edge.replace(strength=0)))
    other.step()
    assert page.pair is not None
    np.testing.assert_array_equal(page.pair.b.cells, other.channel(2))
    output = tmp_path / "pair.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(output), ""))
    page.export.click()
    with output.open() as stream:
        rows = list(csv.DictReader(stream))
    assert [(r["arm"], r["channel"]) for r in rows] == [("A", "2")] * 2 + [("B", "2")] * 2
    assert float(rows[-1]["mass"]) == other.channel(2).sum()
    page.reset.click()
    np.testing.assert_array_equal(page.pair.b.cells, world.channel(2))
    assert world.snapshot() == frozen


def test_browser_all_expanded_examples_preserve_source_and_preview() -> None:
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    browser = LeniaBrowser()
    try:
        assert browser.model.rowCount() == 530
        browser._expanded_button.click()
        assert browser.model.rowCount() == 4
        browser.animate.setChecked(False)
        for index, (channels, edges) in enumerate(((1, 2), (2, 4), (3, 9), (3, 15))):
            browser.list.setCurrentIndex(browser.model.index(index, 0))
            item = browser.current
            assert item is not None
            assert item.rule.channels == channels and len(item.rule.interactions) == edges
            assert f"{edges} interactions" in browser.details.text()
            assert "0 → 0" in browser.details.text()
            assert not browser.model.thumbnail(item).isNull()
            frozen = item.decode()
            browser._advance()
            assert browser._preview is not None and browser._preview.generation == 1
            assert not browser.image.pixmap().isNull()
            np.testing.assert_array_equal(item.decode(), frozen)
        browser.search.setText("expanded-231")
        assert browser.model.rowCount() == 1
        browser._open_button.click()
        assert browser.chosen is not None and browser.chosen.rule.channels == 3
        assert browser.chosen.create_world().generation == 0
    finally:
        browser.close()


def test_browser_expanded_preview_clipboard_and_compressed_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    clipboard = app.clipboard()
    assert clipboard is not None
    before = clipboard.text()
    browser = LeniaBrowser()
    try:
        browser._expanded_button.click()
        browser.search.setText("expanded-233p")
        original = browser.current
        assert original is not None
        browser._advance()
        browser._copy_button.click()
        text = clipboard.text()
        copied = read_expanded_specimen(text)
        np.testing.assert_array_equal(copied.decode(), original.decode())
        assert copied.rule == original.rule
        browser._paste_button.click()
        assert browser._future is not None
        browser._future.result(timeout=10)
        browser._read_done()
        assert browser._source.currentIndex() == 1 and browser.model.rowCount() == 1
        assert browser.current is not None and browser.current.rule == original.rule
        out = tmp_path / "selected.json"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(out), ""))
        browser._export_button.click()
        assert read_expanded_specimen(out.read_bytes()).rule == original.rule
        path = tmp_path / "selected.json.gz"
        path.write_bytes(gzip.compress(out.read_bytes()))
        browser._source.setCurrentIndex(0)
        assert browser.model.rowCount() == 530
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(path), ""))
        browser._import_button.click()
        assert browser._future is not None
        browser._future.result(timeout=10)
        browser._read_done()
        assert browser.current is not None and browser.current.rule == original.rule
        browser._expanded_button.click()
        assert browser.model.rowCount() == 4
        browser._source.setCurrentIndex(1)
        assert browser.current is not None and browser.current.rule == original.rule
    finally:
        clipboard.setText(before)
        browser.reject()
