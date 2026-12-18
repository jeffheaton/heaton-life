"""A private course replay never edits the active simulation."""

import os
import time

import pytest

pytest.importorskip("PyQt6.QtWidgets")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from heaton_life.playground.course_panel import CourseDialog


def test_course_play_and_cancel() -> None:
    app = QApplication.instance() or QApplication([])
    view = CourseDialog()
    view.show()
    try:
        assert view.case.currentIndex() == 3
        view.resize(500, 390)
        app.processEvents()
        for panel in view.pictures:
            image = panel.pixmap()
            assert image is not None and image.height() <= panel.height()
            assert image.width() <= panel.width()
        view.step.click()
        assert [w.generation for w in view.worlds] == [1, 1]
        view.reset.click()
        assert all(w.generation == 0 for w in view.worlds)
        view.case.setCurrentIndex(6)
        view.train.click()
        view.train.click()
        start = time.monotonic()
        while (view._job is not None or view._score is not None) and time.monotonic() - start < 10:
            app.processEvents()
            time.sleep(0.02)
        assert "canceled" in view.report.text()
        assert view._scores is not None and view._scores[1] > view._scores[0]
        assert view.case.isEnabled() and view.pictures[0].pixmap() is not None
    finally:
        view.reject()
