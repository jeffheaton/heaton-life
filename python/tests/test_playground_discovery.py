"""Exercise the detached search, review and promotion workflow offscreen."""

import os
import time
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PyQt6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QFileDialog

from heaton_life.lenia import LeniaCatalog, read_lenia_search, write_lenia_experiment
from heaton_life.playground.app import MainWindow
from heaton_life.playground.lenia_discovery import DiscoveryDialog


def test_detached_discovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = QApplication.instance() or QApplication([])
    start = LeniaCatalog.builtin().get("chan-d6475252fc81b1c0").create_world((64, 64))
    d = DiscoveryDialog(write_lenia_experiment(start), zoo=tmp_path / "collection")

    def wait() -> None:
        deadline = time.monotonic() + 30
        while d._job is not None or d._preview is not None:
            assert time.monotonic() < deadline, d.status.text()
            app.processEvents()
            time.sleep(0.01)

    path = tmp_path / "sample.hsearch"
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))
    try:
        d.show()
        d.horizon.setValue(8)
        d.warmup.setValue(0)
        d.rounds.setValue(1)
        d.run.click()
        wait()
        assert d.search and d.search.completed == 13, d.status.text()
        assert d.search.elites and d._clips
        item = d.search.elites[0]
        col, y = divmod(d.search.bin_for(item), d.map.rowCount())
        d.map.cellClicked.emit(d.map.rowCount() - 1 - y, col)
        assert d.selected is item
        d.save.click()
        assert read_lenia_search(path.read_bytes()).completed == 13
        d.load.click()
        wait()
        d.cards[0].click()
        d.tabs.setCurrentIndex(2)
        d.horizons.setText("8,16")
        d.verify.click()
        wait()
        assert d.report and d.trials.rowCount() == 14, d.status.text()
        path = tmp_path / "trials.csv"
        d.export.click()
        assert path.read_text() == d.report.to_csv().replace("\r\n", "\n")
        path = tmp_path / "sample.hsearch"
        d.prior.click()
        wait()
        assert d.reference and not d.export.isEnabled()
        d._add_zoo()
        d._open_zoo()
        assert d.opened == write_lenia_experiment(d.selected.create_world())
        assert np.array_equal(d.source.state, start.state)
    finally:
        d.close()


def test_main_window_captures_current_world(monkeypatch: pytest.MonkeyPatch) -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow(threaded=False)
    seen = []

    def select(dialog: DiscoveryDialog) -> int:
        seen.append(dialog.source.state.copy())
        dialog.reject()
        return dialog.result()

    monkeypatch.setattr(DiscoveryDialog, "exec", select)
    try:
        window.select_family("lenia-classic")
        window._discover.click()
        app.processEvents()
        assert window._engine._sim is not None
        assert len(seen) == 1 and np.array_equal(seen[0], window._engine._sim.state)
        assert window._discover.isEnabled()
    finally:
        window.close()
