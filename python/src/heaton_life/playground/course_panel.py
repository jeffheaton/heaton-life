"""Paired replays, fitting and held-out review of Flow-Lenia courses."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from pathlib import Path
from threading import Event

import numpy as np
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap, QResizeEvent
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from heaton_life.lenia import (
    MAX_COURSE_BYTES,
    FlowCourse,
    FlowCourseCase,
    FlowCourseResult,
    FlowLenia,
    FlowScore,
    LeniaCourse,
    write_lenia_experiment,
)
from heaton_life.playground.course_setup import CourseSetupDialog
from heaton_life.playground.lenia_discovery import _load, _put

_ERRORS = (OSError, RuntimeError, ArithmeticError, MemoryError, ValueError, TypeError)


def _image(world: FlowLenia, case: FlowCourseCase) -> QImage:
    # Keep the published cyan/magenta colors. Pool additional channels for display only.
    channels = world.state.reshape(world.channels, case.height, case.width)
    other = np.sqrt(channels[1:].sum(axis=0)).clip(0, 1)
    rgb = np.stack(
        (
            7 + 232 * other,
            17 + 216 * np.sqrt(channels[0]).clip(0, 1),
            31 + 212 * np.sqrt(channels.sum(axis=0)).clip(0, 1),
        ),
        axis=-1,
    ).astype(np.uint8)
    rgb[world.walls] = (170, 186, 192)
    x, y = case.target_x, case.target_y
    rgb[max(0, y - 1) : y + 2, x] = (255, 204, 88)
    rgb[y, max(0, x - 1) : x + 2] = (255, 204, 88)
    return QImage(
        rgb.tobytes(), case.width, case.height, 3 * case.width, QImage.Format.Format_RGB888
    ).copy()


class CourseDialog(QDialog):
    """Replay and train on independent worlds. Only explicit promotion changes the editor."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Learned course · Flow-Lenia")
        self.resize(790, 675)
        self._pool = ThreadPoolExecutor(max_workers=1)
        self._stop = Event()
        self._score_stop = Event()
        self._job: Future[FlowCourseResult] | None = None
        self._score: Future[tuple[float, float]] | None = None
        self._progress = 0
        self._playing = False
        self.opened_planar: bytes | None = None
        self.fit: FlowCourseResult | None = None
        self.worlds: tuple[FlowLenia, ...] = ()
        layout = QVBoxLayout(self)
        self.toolbar = QWidget()
        tools = QHBoxLayout(self.toolbar)
        tools.setContentsMargins(0, 0, 0, 0)
        self.new = QPushButton("New course…")
        self.edit = QPushButton("Edit…")
        self.load = QPushButton("Open…")
        self.save_course = QPushButton("Save course…")
        self.save_course.setToolTip("Save layouts and settings. Train again after reopening.")
        self.demo = QPushButton("Published demo")
        self.new.clicked.connect(lambda: self._setup(None))
        self.edit.clicked.connect(lambda: self._setup(self.course))
        self.load.clicked.connect(self._load_course)
        self.save_course.clicked.connect(
            lambda: self._save("Save course", "hcourse", self.course.write)
        )
        self.demo.clicked.connect(self._demo)
        for button in (self.new, self.edit, self.load, self.save_course, self.demo):
            tools.addWidget(button)
        layout.addWidget(self.toolbar)

        self.tabs = QTabWidget()
        self.tabs.setMinimumHeight(332)
        replay = QWidget()
        page = QVBoxLayout(replay)
        self.case = QComboBox()
        self.case.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.case.currentIndexChanged.connect(self._reset)
        page.addWidget(self.case)
        views = QHBoxLayout()
        page.addLayout(views, 1)
        self.pictures = []
        self.labels = []
        for name in ("Baseline", "Fitted"):
            pane = QVBoxLayout()
            views.addLayout(pane, 1)
            title = QLabel(f"<b>{name}</b>")
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pane.addWidget(title)
            picture = QLabel()
            picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
            picture.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
            picture.setMinimumSize(132, 76)
            picture.setWordWrap(True)
            pane.addWidget(picture, 1)
            self.pictures.append(picture)
            text = QLabel()
            text.setAlignment(Qt.AlignmentFlag.AlignCenter)
            text.setMinimumHeight(text.fontMetrics().lineSpacing() * 2 + 4)
            text.setWordWrap(True)
            pane.addWidget(text)
            self.labels.append(text)
        self.status = QLabel()
        self.status.setWordWrap(True)
        page.addWidget(self.status)
        actions = QHBoxLayout()
        page.addLayout(actions)
        self.play = QPushButton("Play")
        self.step = QPushButton("Step")
        self.reset = QPushButton("Reset")
        self.save = QPushButton("Save fitted start…")
        self.promote = QPushButton("Open fitted start")
        for button in (self.play, self.step, self.reset, self.save, self.promote):
            actions.addWidget(button)
        self.play.clicked.connect(self._toggle)
        self.step.clicked.connect(self._one)
        self.reset.clicked.connect(self._reset)
        self.save.clicked.connect(lambda: self._save("Save fitted start", "hlenia", self._start))
        self.promote.clicked.connect(self._promote)
        self.description = QLabel()
        self.description.setWordWrap(True)
        page.addWidget(self.description)
        self.tabs.addTab(replay, "Replay")
        review = QWidget()
        details = QVBoxLayout(review)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        details.addWidget(self.summary)
        self.trials = QTableWidget(0, 6)
        self.trials.setHorizontalHeaderLabels(
            ["Split", "Baseline", "Fitted", "Change", "Added", "Removed"]
        )
        self.trials.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.trials.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.trials.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        if header := self.trials.horizontalHeader():
            header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            header.setMinimumSectionSize(90)
        self.trials.cellDoubleClicked.connect(self._visit)
        details.addWidget(self.trials, 1)
        hint = QLabel(
            "Added and removed show the fitted trial’s mass transfers. Double-click a layout "
            "to replay it. The CSV includes every training trial and both final evaluations."
        )
        hint.setWordWrap(True)
        details.addWidget(hint)
        self.export = QPushButton("Export CSV…")
        self.export.clicked.connect(self._export)
        details.addWidget(self.export)
        self.tabs.addTab(review, "Review")
        self.tabs.currentChanged.connect(self._pause)
        layout.addWidget(self.tabs, 1)
        runner = QHBoxLayout()
        self.train = QPushButton()
        self.train.clicked.connect(self._train)
        self.report = QLabel()
        self.report.setTextFormat(Qt.TextFormat.PlainText)
        self.report.setWordWrap(True)
        runner.addWidget(self.train)
        runner.addWidget(self.report, 1)
        layout.addLayout(runner)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.finished.connect(self._close)
        self._demo()
        self.timer.start(100)

    def _close(self) -> None:
        self.timer.stop()
        self._stop.set()
        self._score_stop.set()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _demo(self) -> None:
        self._install(FlowCourse.standard(), published=True)

    def _setup(self, initial: FlowCourse | None) -> None:
        self._pause()
        draft = CourseSetupDialog(self, initial)
        if draft.exec() and draft.course is not None:
            self._install(draft.course)
        draft.deleteLater()

    def _load_course(self) -> None:
        self._pause()
        name, _ = QFileDialog.getOpenFileName(self, "Open course", "", "Flow course (*.hcourse)")
        if name:
            try:
                self._install(FlowCourse.read(_load(Path(name), MAX_COURSE_BYTES)))
            except _ERRORS as error:
                self.report.setText(str(error))

    def _install(self, course: FlowCourse, *, published: bool = False) -> None:
        self.course = course
        self._published = published
        self.fit = None
        self.demo.setEnabled(not published)
        self.tabs.setCurrentIndex(0)
        self.tabs.setTabEnabled(1, False)
        self.trials.setRowCount(0)
        self._button_text = (
            "Train 1 rule"
            if course.candidate_count == 1
            else f"Train {course.candidate_count} rules"
        )
        self.train.setText(self._button_text)
        self.case.blockSignals(True)
        self.case.clear()
        for i, item in enumerate(course.cases):
            info = f"{item.width} × {item.height}   ·   Target ({item.target_x}, {item.target_y})"
            if published:
                original = LeniaCourse.cases[i]
                info = f"Seed {original.seed}   ·   Gap at y = {original.gap}"
            self.case.addItem(f"{i + 1} / {len(course.cases)}    {item.split.title()}   ·   {info}")
        self.case.setCurrentIndex(course.first_held_out)
        self.case.blockSignals(False)
        self.report.setText(
            "Published fit on 3 layouts. Three more are held out. Try the stress case."
            if published
            else f"Custom course   ·   {course.trial_count:,} trials   ·   {course.steps * course.trial_count:,} updates per arm"
        )
        self._reset()

    def _stop_scores(self) -> None:
        self._score_stop.set()
        if self._score is not None:
            self._score.cancel()
            self._score = None

    def _value(self, score: FlowScore) -> float:
        return float(getattr(score, self.course.objective))

    def _reset(self) -> None:
        self._playing = False
        self._stop_scores()
        self._scores: tuple[float, float] | None = None
        index = self.case.currentIndex()
        layout = self.course.cases[index]
        self.worlds = ()
        try:
            if self.fit is not None:
                self.worlds = (self.fit.create(index, fitted=False), self.fit.create(index))
                self._scores = (
                    self._value(self.fit.baseline[index]),
                    self._value(self.fit.fitted[index]),
                )
            elif self._published:
                rule = LeniaCourse.published()
                self.worlds = (layout.create(), LeniaCourse.create(rule, index))
                self._score_stop = Event()
                stop = self._score_stop

                def evaluate() -> tuple[float, float]:
                    return LeniaCourse.score(
                        LeniaCourse.rule(), index, cancel=stop
                    ), LeniaCourse.score(rule, index, cancel=stop)

                self._score = self._pool.submit(evaluate)
            else:
                self.worlds = (layout.create(),)
        except _ERRORS as error:
            self.report.setText(str(error))
        for action in self.save, self.promote:
            action.setEnabled(len(self.worlds) == 2)
        self.play.setEnabled(bool(self.worlds))
        self.step.setEnabled(bool(self.worlds))
        if len(self.worlds) < 2:
            self.pictures[1].setText("Train to compare the fitted rule")
            self.labels[1].clear()
        if not self.worlds:
            self.pictures[0].clear()
            self.labels[0].clear()
            self.status.clear()
            return
        self.description.setText(
            f"Score measures progress toward the gold target ({layout.target_x}, {layout.target_y}) "
            "in board diagonals. Crossing is the current fraction of mass beyond the wall."
            if self._published
            else "Gold marks the target. Cyan shows channel 0, magenta the other channels combined. "
            "Scores use the full horizon. The current generation is shown above."
        )
        self._draw()

    def _pause(self) -> None:
        if self._playing:
            self._playing = False
            self._draw()

    def _toggle(self) -> None:
        if self.worlds[0].generation == self._end:
            self._reset()
        self._playing = bool(self.worlds) and not self._playing
        self._draw()

    @property
    def _end(self) -> int:
        return self.course.cases[self.case.currentIndex()].generation + self.course.steps

    def _one(self) -> None:
        self._playing = False
        self._advance()

    def _advance(self) -> None:
        try:
            if self.worlds[0].generation < self._end:
                for world in self.worlds:
                    world.step()
        except _ERRORS as error:
            self._reset()
            self.report.setText(str(error))
            return
        if self.worlds[0].generation == self._end:
            self._playing = False
        self._draw()

    def resizeEvent(self, event: QResizeEvent | None) -> None:
        super().resizeEvent(event)
        self._draw()

    def _draw(self) -> None:
        if not self.worlds:
            return
        g = self.worlds[0].generation
        layout = self.course.cases[self.case.currentIndex()]
        self.play.setText("Pause" if self._playing else "Replay" if g == self._end else "Play")
        self.step.setEnabled(g < self._end)
        index = self.course.interaction
        self.status.setText(
            f"Generation {g} / {self._end}   ·   {self.course.objective.capitalize()}   ·   "
            f"Interaction #{index}   ·   {self.worlds[0].transport.boundary}   ·   "
            f"Scheduled events {len(self.worlds[0].events)}"
        )
        for i, world in enumerate(self.worlds):
            label = self.pictures[i]
            label.setPixmap(
                QPixmap.fromImage(_image(world, layout)).scaled(
                    label.size(), Qt.AspectRatioMode.KeepAspectRatio
                )
            )
            score = (
                ("…" if self._published else "—")
                if self._scores is None
                else f"{self._scores[i]:.5f}"
            )
            edge = world.rule.interactions[index]
            mass = world.mass
            extra = f"Mass {mass:.2f}"
            if self._published and mass:
                extra += f"   ·   Crossing {world.state[:, :, 33:].sum() / mass:.1%}"
            self.labels[i].setText(f"μ {edge.mu:g}   σ {edge.sigma:g}   ·   Score {score}\n{extra}")

    def _train(self) -> None:
        if self._job is not None:
            self._stop.set()
            self._job.cancel()
            return
        self._pause()
        self._stop_scores()
        # Release both replay workspaces before running paired training trials.
        self.worlds = ()
        self._stop = Event()
        self._progress = 0
        self.train.setText("Cancel training")
        self.tabs.setEnabled(False)
        self.toolbar.setEnabled(False)

        def progress(done: int, total: int) -> None:
            self._progress = done

        self._job = self._pool.submit(self.course.train, cancel=self._stop, progress=progress)

    def _tick(self) -> None:
        if self._score is not None and self._score.done():
            score, self._score = self._score, None
            try:
                self._scores = score.result()
            except CancelledError:
                pass
            except _ERRORS as error:
                self.report.setText(str(error))
            self._draw()
        if self._job is not None:
            count = self.course.candidate_count
            self.report.setText(
                f"Rules evaluated {self._progress} of {count}"
                if self._progress < count
                else "Checking the selected rule on every layout…"
            )
            if self._job.done():
                job, self._job = self._job, None
                self.train.setText(self._button_text)
                self.tabs.setEnabled(True)
                self.toolbar.setEnabled(True)
                try:
                    if self._stop.is_set():
                        raise CancelledError
                    self.fit = job.result()
                except CancelledError:
                    self.report.setText("Training canceled. The course is unchanged.")
                except _ERRORS as error:
                    self.report.setText(str(error))
                else:
                    self._review(self.fit)
                self._reset()
        if self._playing:
            self._advance()

    def _review(self, result: FlowCourseResult) -> None:
        self.tabs.setTabEnabled(1, True)
        self.trials.setRowCount(len(self.course.cases))
        fitted, baseline = [], []
        for i, case in enumerate(self.course.cases):
            trial = result.fitted[i]
            before, after = self._value(result.baseline[i]), self._value(trial)
            if case.split == "held out":
                fitted.append(after)
                baseline.append(before)
            row = (
                case.split,
                f"{before:.6f}",
                f"{after:.6f}",
                f"{after - before:+.6f}",
                f"{trial.injected:.4g}",
                f"{trial.removed:.4g}",
            )
            for j, value in enumerate(row):
                self.trials.setItem(i, j, QTableWidgetItem(value))
        edge = result.winner.interactions[self.course.interaction]
        self.summary.setText(
            f"{self.course.objective.capitalize()}   ·   Rule #{result.winner_index}   ·   "
            f"μ {edge.mu:g}   σ {edge.sigma:g}   ·   {self.course.steps} updates"
        )
        self.report.setText(
            f"Training {result.training[result.winner_index]:.5f}   ·   "
            f"Held out {np.mean(fitted):.5f}   ·   Baseline {np.mean(baseline):.5f}"
        )
        self.tabs.setCurrentIndex(1)

    def _visit(self, row: int, column: int) -> None:
        self.tabs.setCurrentIndex(0)
        self.case.setCurrentIndex(row)

    def _start(self) -> bytes:
        index = self.case.currentIndex()
        if self.fit is not None:
            return self.fit.export(index)
        if not self._published:
            raise ValueError("Train this course before opening a fitted start.")
        return write_lenia_experiment(LeniaCourse.create(LeniaCourse.published(), index))

    def _promote(self) -> None:
        try:
            self.opened_planar = self._start()
        except _ERRORS as error:
            self.report.setText(str(error))
            return
        self.accept()

    def _export(self) -> None:
        if self.fit is not None:
            result = self.fit
            self._save("Export trials", "csv", lambda: result.to_csv().encode("utf-8"))

    def _save(self, title: str, extension: str, data: Callable[[], bytes]) -> None:
        self._pause()
        path, _ = QFileDialog.getSaveFileName(
            self, title, f"course.{extension}", f"{title} (*.{extension})"
        )
        if not path:
            return
        if not path.lower().endswith("." + extension):
            path += "." + extension
            if (
                Path(path).exists()
                and QMessageBox.question(self, "Replace file?", path)
                != QMessageBox.StandardButton.Yes
            ):
                return
        try:
            _put(Path(path), data())
        except _ERRORS as error:
            self.report.setText(str(error))
        else:
            self.report.setText(f"Saved {path}")
