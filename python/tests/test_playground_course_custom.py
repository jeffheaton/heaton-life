"""Custom Flow course setup, transfer, held-out review and promotion."""

import os
import time
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PyQt6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QFileDialog

from heaton_life.lenia import (
    FlowCourse,
    FlowEvent,
    FlowLenia,
    LeniaCourse,
    read_lenia_experiment,
    write_lenia_experiment,
)
from heaton_life.playground.app import MainWindow
from heaton_life.playground.course_panel import CourseDialog
from heaton_life.playground.course_setup import CourseSetupDialog


def test_custom_course_workflow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = QApplication.instance() or QApplication([])
    view = CourseDialog()
    view.show()

    def wait() -> None:
        deadline = time.monotonic() + 20
        while view._job is not None or view._score is not None:
            assert time.monotonic() < deadline, view.report.text()
            app.processEvents()
            time.sleep(0.01)

    first = FlowLenia.example(size=(32, 40))
    held = FlowLenia.example(size=(40, 32))
    held.set_wall(0, 0)
    held.set_resource(1, 1, 0.2)
    held.step(2)
    held.schedule(FlowEvent(3, "inject", 7, 4, 0.2))
    paths = [str(tmp_path / name) for name in ("first.hlenia", "held.hlenia")]
    for path, world in zip(paths, (first, held), strict=True):
        Path(path).write_bytes(write_lenia_experiment(world))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: (paths, ""))
    saved = tmp_path / "course.hcourse"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(saved), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(saved), ""))

    def configure(draft: CourseSetupDialog) -> int:
        draft.add.click()
        draft.rows[1].x.setValue(0)
        draft.rows[1].y.setValue(31)
        draft.means.setText("0.12, 0.22")
        draft.widths.setText("0.04")
        draft.objective.setCurrentText("recovery")
        draft.edge.setCurrentIndex(1)
        draft.steps.setValue(4)
        draft._apply()
        return draft.result()

    monkeypatch.setattr(CourseSetupDialog, "exec", configure)
    try:
        view.new.click()
        assert view.case.currentIndex() == 1
        course = view.course
        assert course.interaction == 1 and course.objective == "recovery"
        assert course.cases[1].target_x == 0 and course.cases[1].target_y == 31
        assert not view.save.isEnabled() and not view.promote.isEnabled()
        assert view.worlds[0].same_environment(held)
        view.save_course.click()
        assert FlowCourse.read(saved.read_bytes()) == course
        view.demo.click()
        assert view.case.currentIndex() == 3
        view.load.click()
        assert view.course == course
        view.train.click()
        assert not view.load.isEnabled() and not view.tabs.isEnabled()
        wait()
        fit = view.fit
        assert fit is not None and fit == course.train()
        assert view.trials.rowCount() == 2 and view.tabs.currentIndex() == 1
        assert "Held out" in view.report.text()
        split = view.trials.item(1, 0)
        value = view.trials.item(1, 2)
        assert split is not None and split.text() == "held out"
        assert value is not None and value.text() == f"{fit.fitted[1].recovery:.6f}"
        saved = tmp_path / "report.csv"
        view.export.click()
        assert saved.read_text() == fit.to_csv()
        view._visit(1, 0)
        view.resize(500, 390)
        assert view.tabs.currentIndex() == 0 and view.case.currentIndex() == 1
        app.processEvents()
        for picture, label in zip(view.pictures, view.labels, strict=True):
            assert not picture.geometry().intersects(label.geometry())
        assert len(view.worlds) == 2
        for world in view.worlds:
            assert world.generation == world.start_generation == 2
            assert np.array_equal(world.state, held.state)
            assert world.same_environment(held)
        for _ in range(course.steps):
            view.step.click()
        assert all(w.generation == 6 for w in view.worlds)
        assert not view.step.isEnabled()
        assert view.worlds[1].mass == pytest.approx(fit.fitted[1].mass)
        saved = tmp_path / "winner.hlenia"
        view.save.click()
        assert saved.read_bytes() == fit.export(1)
        reopened = read_lenia_experiment(saved.read_bytes())
        assert isinstance(reopened, FlowLenia) and reopened.same_environment(held)
        assert reopened.generation == 2 and np.array_equal(reopened.state, held.state)
        view.load.click()  # A fitted start cannot replace a course.
        assert view.fit is fit
        view.train.click()
        view.train.click()
        wait()
        assert view.fit is fit and "canceled" in view.report.text()
        view.promote.click()
        assert view.opened_planar == saved.read_bytes()
    finally:
        view.close()


def test_setup_rejects_duplicates_and_partial_imports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    parent = CourseDialog()
    setup = CourseSetupDialog(parent)
    setup.show()
    path = tmp_path / "layout.hlenia"
    path.write_bytes(write_lenia_experiment(LeniaCourse.create(LeniaCourse.rule(), 0)))
    invalid = tmp_path / "bad.hlenia"
    invalid.write_bytes(b"bad")
    paths = [str(path), str(invalid)]
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: (paths, ""))
    try:
        setup.add.click()
        assert not setup.rows
        paths[1] = str(path)
        setup.add.click()
        app.processEvents()
        setup.rows[0].x.setValue(1)
        setup._apply()
        assert setup.course is None and "duplicate" in setup.message.text().lower()
        setup.layouts.selectRow(0)
        setup.remove.click()
        assert len(setup.rows) == 1
        setup.means.setText("bad")
        setup._apply()
        assert "numbers" in setup.message.text()
        setup.reject()
        assert parent.case.currentIndex() == 3
    finally:
        setup.close()
        parent.close()


def test_main_window_promotes_only_the_fitted_start(monkeypatch: pytest.MonkeyPatch) -> None:
    app = QApplication.instance() or QApplication([])
    window = MainWindow(threaded=False)

    def promote(dialog: CourseDialog) -> int:
        dialog.step.click()
        dialog.promote.click()
        return dialog.result()

    monkeypatch.setattr(CourseDialog, "exec", promote)
    try:
        window.select_family("lenia-flow")
        window._course.click()
        app.processEvents()
        opened = window._engine._sim
        expected = LeniaCourse.create(LeniaCourse.published())
        assert isinstance(opened, FlowLenia) and opened.rule == expected.rule
        assert np.array_equal(opened.state, expected.state)
        assert opened.generation == 0 and opened.same_environment(expected)
    finally:
        window.close()
