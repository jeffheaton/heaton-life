"""Inspect, resume and compare Lenia searches on copies of the paused world."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from pathlib import Path
from threading import Event
from typing import Any, cast

import numpy as np
from PyQt6.QtCore import QIODevice, QSaveFile, QStandardPaths, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QImage, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from heaton_life.lenia import (
    MAX_EXPERIMENT_BYTES,
    MAX_SEARCH_BYTES,
    FlowLenia,
    LeniaBase,
    LeniaResult,
    LeniaSearch,
    LeniaSearchOptions,
    LeniaSearchRecipe,
    LeniaVolume,
    find_lenia_matches,
    find_lenia_near_tie,
    read_lenia_experiment,
    read_lenia_search,
    read_lenia_volume,
    write_lenia_experiment,
    write_lenia_search,
    write_lenia_volume,
)
from heaton_life.lenia.experiment import _unpack_manifest
from heaton_life.lenia.optimization import DESCRIPTORS, METHODS
from heaton_life.lenia.search import Objective
from heaton_life.lenia.validation import LeniaValidationReport, validate_candidate

_ERRORS = (OSError, ArithmeticError, ValueError, TypeError, RuntimeError, MemoryError)
_BUDGET = 384 * 1024**2


def _spin(low: int, high: int, value: int) -> QSpinBox:
    s = QSpinBox()
    s.setRange(low, high)
    s.setValue(value)
    return s


def _choices(*texts: str) -> QComboBox:
    c = QComboBox()
    c.addItems(texts)
    return c


def _put(path: Path, raw: bytes) -> None:
    file = QSaveFile(str(path))
    if (
        not file.open(QIODevice.OpenModeFlag.WriteOnly)
        or file.write(raw) != len(raw)
        or not file.commit()
    ):
        raise OSError(file.errorString())


def _load(path: Path, limit: int) -> bytes:
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("File exceeds the size limit.")
    return raw


def _read_start(raw: bytes) -> LeniaBase | LeniaVolume:
    if _unpack_manifest(raw)[0].get("version") == 4:
        return read_lenia_volume(raw, memory_bytes=_BUDGET // 2)
    return read_lenia_experiment(raw)


def _write_start(item: LeniaResult) -> bytes:
    if item.candidate.recipe.is_volume:
        return write_lenia_volume(item.create_volume())
    return write_lenia_experiment(item.create_world())


def _clip(
    item: LeniaResult, stop: Event, paired: bool, projection: str = "XY"
) -> list[list[QImage]]:
    # Only a bounded set of display pixels is transferred back to the GUI thread.
    channel = item.candidate.recipe.channel
    worlds: tuple[LeniaBase | LeniaVolume, ...]
    if item.candidate.recipe.is_volume:
        worlds = (
            (item.create_control_volume(), item.create_volume())
            if paired
            else (item.create_volume(),)
        )
    elif paired:
        ab = item.compare()
        worlds = (ab.a, ab.b)
    else:
        worlds = (item.create_world(),)
    horizon = item.candidate.recipe.horizon
    last = min(horizon, 256 if paired else 32)
    stride = max(1, (last + 63) // 64) if paired else 2
    frames = []
    # One viewport per clip keeps motion visible and preserves relative scale.
    x0, y0 = item.candidate.recipe.width, item.candidate.recipe.height
    if item.candidate.recipe.is_volume and projection != "XY":
        x0, y0 = (x0 if projection == "XZ" else y0), item.candidate.recipe.depth
    x1 = y1 = 0
    height, width = y0, x0
    for step in range(last + 1):
        if stop.is_set():
            raise CancelledError
        if step:
            for world in worlds:
                world.step()
        if step % stride and step != last:
            continue
        images = []
        for w in worlds:
            values = w.projection(projection) if isinstance(w, LeniaVolume) else w.channel(channel)
            a = np.sqrt(np.clip(values, 0, 1))
            rgb = np.stack((12 + 198 * a, 23 + 223 * a, 38 + 202 * np.sqrt(a)), axis=2).astype(
                np.uint8
            )
            if isinstance(w, FlowLenia) and w.is_extended:
                rgb[w.walls] = (114, 93, 73)
            h, width = a.shape
            img = QImage(rgb.tobytes(), width, h, 3 * width, QImage.Format.Format_RGB888).copy()
            if not paired:
                ys, xs = np.nonzero(a > 0.1)
                if len(ys):
                    x0, y0 = min(x0, int(xs.min())), min(y0, int(ys.min()))
                    x1, y1 = max(x1, int(xs.max()) + 1), max(y1, int(ys.max()) + 1)
            px = 448 if paired else min(512, max(height, width))
            images.append(img.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio))
        frames.append(images)
    if not paired and x1 > x0 and y1 > y0:
        margin = max(2, max(x1 - x0, y1 - y0) // 6)
        for frame in frames:
            img = frame[0]
            sx, sy = img.width() / width, img.height() / height
            left, top = max(0, int((x0 - margin) * sx)), max(0, int((y0 - margin) * sy))
            right, bottom = (
                min(img.width(), int((x1 + margin) * sx) + 1),
                min(img.height(), int((y1 + margin) * sy) + 1),
            )
            frame[0] = img.copy(left, top, right - left, bottom - top).scaled(
                112, 112, Qt.AspectRatioMode.KeepAspectRatio
            )
    return frames


class DiscoveryDialog(QDialog):
    """One serialized worker owns search, animation capture and challenge jobs."""

    def __init__(
        self, raw: bytes, parent: QWidget | None = None, *, zoo: Path | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Discover Lenia")
        self.resize(960, 735)
        self.source = _read_start(raw)
        self.opened_volume: LeniaVolume | None = None
        self.opened: bytes | None = None
        self.search: LeniaSearch | None = None
        self.reference: LeniaSearch | None = None
        self.selected: LeniaResult | None = None
        self.report: LeniaValidationReport | None = None
        self._pool = ThreadPoolExecutor(max_workers=1)
        self._stop = Event()
        self._job: Future[Any] | None = None
        self._finish: Callable[[Any], None] | None = None
        self._preview: Future[Any] | None = None
        self._stop_preview = Event()
        self._clips: list[list[list[QImage]]] = []
        self._frame = 0
        self._page = 0
        self._shown: list[LeniaResult] = []
        self._zoo = (
            zoo
            or Path(
                QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
            )
            / "Lenia Zoo"
        )
        self._zfiles: list[Path] = []
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        layout.addLayout(toolbar)
        self.load = QPushButton("Open search…")
        self.load.clicked.connect(self._open)
        self.save = QPushButton("Save search…")
        self.save.clicked.connect(lambda: self._save("hsearch"))
        self.resume = QPushButton("Resume")
        self.resume.clicked.connect(self._resume)
        self.cancel = QPushButton("Cancel")
        self.cancel.clicked.connect(lambda: self._stop.set())
        self.bar = QProgressBar()
        for w in (self.load, self.save, self.resume, self.bar, self.cancel):
            toolbar.addWidget(w)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.status = QLabel("Set a search budget or open an existing .hsearch checkpoint.")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        self._setup()
        self._gallery()
        self._challenge()
        self._collection()
        self.tabs.currentChanged.connect(self._animate)
        self._available()
        self.clock = QTimer(self)
        self.clock.timeout.connect(self._tick)
        self.clock.start(110)
        self.finished.connect(self._close)

    def _close(self) -> None:
        self.clock.stop()
        self._stop.set()
        self._stop_preview.set()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _page_layout(self, name: str) -> QVBoxLayout:
        page = QWidget()
        self.tabs.addTab(page, name)
        return QVBoxLayout(page)

    def _setup(self) -> None:
        panel = self._page_layout("Search")
        w = self.source
        volume = isinstance(w, LeniaVolume)
        channels = w.rule.channels
        if isinstance(w, LeniaVolume):
            info_text = f"3D Classic   ·   {w.source_id or 'Volume'}   ·   {w.width} × {w.height} × {w.depth}"
        else:
            info_text = f"{w.params.width} × {w.params.height}   ·   {channels} channel(s)"
            if isinstance(w, FlowLenia) and w.is_extended:
                info_text += f"   ·   Flow   ·   {w.transport.profile}   ·   {w.transport.boundary}   ·   {len(w.events)} scheduled events"
        details = QLabel(f"Paused start   ·   {info_text}   ·   Generation {w.generation}")
        details.setTextFormat(Qt.TextFormat.PlainText)
        details.setWordWrap(True)
        panel.addWidget(details)
        grid = QGridLayout()
        panel.addLayout(grid)
        self.method = _choices("MAP-Elites", "CMA-ME", "Original grid and mutation")
        self.x_axis = _choices(*DESCRIPTORS)
        self.y_axis = _choices(*DESCRIPTORS)
        self.y_axis.setCurrentIndex(1)
        self.bins = _spin(2, 32, 8)
        self.adapt = QCheckBox("Adaptive bins")
        self.adapt.setChecked(True)
        self.grid_size = _spin(1, 41, 3)
        self.grid_size.setSingleStep(2)
        self.rounds = _spin(0, 10000, 2)
        self.batch = _spin(1, 256, 4)
        self.horizon = _spin(1, 1000000, 16 if volume else 64)
        self.warmup = _spin(0, 999999, 4 if volume else 16)
        self.interval = _spin(1, 1000000, 4)
        self.seed = QLineEdit("42")
        self.seeds = QLineEdit("17")
        self.mutate = QCheckBox("Mutate starting cells")
        self.objective = _choices("mover", "oscillator", "replicator")
        self.weights = [_spin(0, 1000, 0) for _ in range(3)]
        self.channel = _spin(0, channels - 1, 0)
        self.edge = _spin(0, len(w.rule.interactions) - 1, 0)
        self.workers = _spin(1, 8, 2)
        self.bounds = [QLineEdit() for _ in range(4)]

        def refresh() -> None:
            e = w.rule.interactions[self.edge.value()]
            for text, n in zip(
                self.bounds, (e.mu - 0.01, e.mu + 0.01, e.sigma * 0.75, e.sigma * 1.25), strict=True
            ):
                text.setText(repr(n))

        self.edge.valueChanged.connect(refresh)
        refresh()
        settings: list[tuple[str, QWidget]] = [
            ("Search method", self.method),
            ("Grid side (odd)", self.grid_size),
            ("Evolution rounds", self.rounds),
            ("Horizontal trait", self.x_axis),
            ("Vertical trait", self.y_axis),
            ("Bins per axis", self.bins),
            ("Interaction", self.edge),
            ("Score channel", self.channel),
            ("Offspring per round", self.batch),
            ("μ minimum", self.bounds[0]),
            ("μ maximum", self.bounds[1]),
            ("Search seed", self.seed),
            ("σ minimum", self.bounds[2]),
            ("σ maximum", self.bounds[3]),
            ("Selection seeds", self.seeds),
            ("Steps", self.horizon),
            ("Warm-up", self.warmup),
            ("Sample every", self.interval),
            ("Objective", self.objective),
            ("Workers", self.workers),
            ("", self.adapt),
            ("Mover weight", self.weights[0]),
            ("Oscillator weight", self.weights[1]),
            ("Replicator weight", self.weights[2]),
        ]
        for i, (name, control) in enumerate(settings):
            row, col = divmod(i, 3)
            grid.addWidget(QLabel(name), row, col * 2)
            grid.addWidget(control, row, col * 2 + 1)
        for j in (1, 3, 5):
            grid.setColumnStretch(j, 1)
        panel.addWidget(self.mutate)

        def method_changed() -> None:
            adjustable: list[QWidget] = [
                self.x_axis,
                self.y_axis,
                self.bins,
                self.adapt,
                *self.weights,
            ]
            for child in adjustable:
                child.setEnabled(self.method.currentIndex() != 2)
            self.objective.setEnabled(
                self.method.currentIndex() == 2 or not any(t.value() for t in self.weights)
            )

        self.method.currentIndexChanged.connect(method_changed)
        for weight in self.weights:
            weight.valueChanged.connect(method_changed)
        info = QLabel(
            "Use zero weights for a single objective. Otherwise the three weights combine the worst scores across selection trials. Reserve different seeds for Challenges. The grid varies μ and σ before evolution."
        )
        info.setWordWrap(True)
        panel.addWidget(info)
        self.cost = QLabel()

        def budget() -> None:
            count = self.grid_size.value() ** 2 + self.rounds.value() * self.batch.value()
            cases = count * (1 + len(self.seeds.text().replace(",", " ").split()))
            self.cost.setText(
                f"{count:,} candidates   ·   {cases:,} simulations   ·   {cases * self.horizon.value():,} updates"
            )

        for spin in (self.grid_size, self.rounds, self.batch, self.horizon):
            spin.valueChanged.connect(budget)
        self.seeds.textChanged.connect(budget)
        budget()
        panel.addWidget(self.cost)
        self.run = QPushButton("Start new search")
        self.run.clicked.connect(self._new)
        self.run.setMinimumHeight(40)
        panel.addWidget(self.run)
        if volume:
            self.channel.setEnabled(False)
            self.edge.setEnabled(False)
            self.mutate.setText("Mutate starting voxels")
            info.setText(
                info.text() + " Motion and bodies use all three axes. Area counts occupied voxels."
            )
        elif isinstance(w, FlowLenia) and w.is_extended:
            info.setText(
                info.text()
                + " All candidates inherit the environment, clock, local strengths and scheduled events."
            )
        panel.addStretch()

    def _gallery(self) -> None:
        panel = self._page_layout("Discoveries")
        strip = QHBoxLayout()
        panel.addLayout(strip)
        self.outcome = _choices(
            "All candidates",
            "Bin winners",
            "Moving",
            "Stationary",
            "Extinct",
            "Expanded",
            "Descendants",
        )
        self.sort = _choices("Highest score", "Fastest", "Largest area", "Newest")
        self.back = QPushButton("Previous")
        self.forward = QPushButton("Next")
        self.count = QLabel()
        for widget in (self.outcome, self.sort, self.back, self.count, self.forward):
            strip.addWidget(widget)
        self.back.clicked.connect(lambda: self._show_page(self._page - 1))
        self.forward.clicked.connect(lambda: self._show_page(self._page + 1))
        self.outcome.activated.connect(self._filter)
        self.sort.activated.connect(self._filter)
        view = QHBoxLayout()
        panel.addLayout(view, 1)
        left = QVBoxLayout()
        view.addLayout(left, 1)
        self.axes = QLabel()
        left.addWidget(self.axes)
        self.map = QTableWidget()
        for heading in (self.map.horizontalHeader(), self.map.verticalHeader()):
            assert heading is not None
            heading.hide()
            heading.setMinimumSectionSize(34)
            heading.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.map.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.map.cellClicked.connect(self._map_click)
        left.addWidget(self.map, 1)
        left.addWidget(QLabel("Select a bin to inspect its highest-scoring result."))
        cards = QGridLayout()
        view.addLayout(cards, 1)
        self.cards = []
        for i in range(6):
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setMinimumSize(150, 97)
            btn.setStyleSheet(
                "QPushButton:checked { border: 2px solid #277976; border-radius: 6px; }"
            )
            btn.clicked.connect(lambda checked=False, index=i: self._choose(self._shown[index]))
            cards.addWidget(btn, i // 2, i % 2)
            self.cards.append(btn)
        self.line = QLabel()
        self.line.setWordWrap(True)
        self.line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        panel.addWidget(self.line)
        row = QHBoxLayout()
        panel.addLayout(row)
        for name, fn in [
            ("Parent", self._parent),
            ("Descendants", self._children),
            ("Compare and verify", lambda: self.tabs.setCurrentIndex(2)),
            ("Open as world", self._promote),
            ("Save start…", lambda: self._save("hlenia")),
            ("Add to Zoo", self._add_zoo),
        ]:
            b = QPushButton(name)
            b.clicked.connect(fn)
            row.addWidget(b)

    def _challenge(self) -> None:
        panel = self._page_layout("Challenges")
        self.compare_label = QLabel()
        self.compare_label.setWordWrap(True)
        panel.addWidget(self.compare_label)
        pair = QHBoxLayout()
        panel.addLayout(pair, 1)
        self.views = [QLabel(), QLabel()]
        for picture in self.views:
            picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
            picture.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
            picture.setMinimumSize(125, 122)
            pair.addWidget(picture)
        self.play = QPushButton("Pause previews")
        self.play.setCheckable(True)
        self.play.toggled.connect(
            lambda paused: self.play.setText("Resume previews" if paused else "Pause previews")
        )
        self.prior = QPushButton("Compare with archive…")
        self.prior.clicked.connect(lambda: self._open(reference=True))
        self.projection = _choices("XY", "XZ", "YZ")
        self.projection.setToolTip("Maximum projection for both 3D previews")
        self.projection.currentIndexChanged.connect(self._animate)
        self.projection.hide()
        self.horizons = QLineEdit("128, 512")
        self.unseen = QLineEdit()
        self.unseen.setPlaceholderText("Automatic")
        row = QHBoxLayout()
        panel.addLayout(row)
        for widget in [
            self.play,
            self.projection,
            self.prior,
            QLabel("Horizons"),
            self.horizons,
            QLabel("Unseen seeds"),
            self.unseen,
        ]:
            row.addWidget(widget)
        self.findings = QLabel("Choose a candidate to challenge.")
        self.findings.setWordWrap(True)
        self.findings.setTextFormat(Qt.TextFormat.PlainText)
        self.findings.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        panel.addWidget(self.findings)
        self.trials = QTableWidget(0, 10)
        self.trials.setHorizontalHeaderLabels(
            [
                "Trial",
                "Steps",
                "Survived",
                "Speed",
                "Directness",
                "Localized",
                "Stability",
                "Period",
                "Daughters",
                "Score",
            ]
        )
        header = self.trials.horizontalHeader()
        assert header is not None
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.trials.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        panel.addWidget(self.trials, 1)
        actions = QHBoxLayout()
        panel.addLayout(actions)
        self.verify = QPushButton("Run independent challenges")
        self.verify.clicked.connect(self._validate)
        self.export = QPushButton("Export report…")
        self.export.clicked.connect(lambda: self._save("csv"))
        actions.addWidget(self.verify)
        actions.addWidget(self.export)

    def _collection(self) -> None:
        panel = self._page_layout("Zoo")
        panel.addWidget(
            QLabel(
                "Saved starts keep all channels, environments and 3D slices. Double-click to open."
            )
        )
        self.zitems = QListWidget()
        self.zitems.itemDoubleClicked.connect(self._open_zoo)
        panel.addWidget(self.zitems, 1)
        self.location = QLabel(str(self._zoo))
        self.location.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.location.setWordWrap(True)
        panel.addWidget(self.location)
        self._list_zoo()

    def _list_zoo(self) -> None:
        self.zitems.clear()
        self._zfiles = sorted(self._zoo.glob("*.hlenia"))
        self.zitems.addItems([p.stem for p in self._zfiles])

    def _open_zoo(self) -> None:
        i = self.zitems.currentRow()
        if i >= 0:
            try:
                raw = _load(self._zfiles[i], MAX_EXPERIMENT_BYTES)
                chosen = _read_start(raw)
                self.opened_volume = chosen if isinstance(chosen, LeniaVolume) else None
            except _ERRORS as e:
                self.status.setText(str(e))
                return
            self.opened = raw
            self.accept()

    def _promote(self) -> None:
        if self.selected is not None:
            try:
                self.opened = _write_start(self.selected)
                if self.selected.candidate.recipe.is_volume:
                    self.opened_volume = read_lenia_volume(self.opened, memory_bytes=_BUDGET // 2)
            except _ERRORS as e:
                self.status.setText(str(e))
                return
            self.accept()

    def _add_zoo(self) -> None:
        if self.selected is None:
            return
        try:
            raw = _write_start(self.selected)
            self._zoo.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256(raw).hexdigest()[:16]
            p = self._zoo / f"Candidate {self.selected.id} • {digest}.hlenia"
            if not p.exists():
                _put(p, raw)
            self._list_zoo()
            self.zitems.setCurrentRow(self._zfiles.index(p))
            self.tabs.setCurrentIndex(3)
            self.status.setText(f"Saved {p.name} to the local Zoo.")
        except _ERRORS as e:
            self.status.setText(str(e))

    def _save(self, kind: str) -> None:
        name = (
            "discovery"
            if kind == "hsearch" or self.selected is None
            else f"candidate-{self.selected.id}"
        )
        path, _ = QFileDialog.getSaveFileName(
            self, "Save discovery", name + "." + kind, f"Lenia (*.{kind})"
        )
        if not path:
            return
        if not path.lower().endswith("." + kind):
            path += "." + kind
            if (
                Path(path).exists()
                and QMessageBox.question(self, "Replace file?", path)
                != QMessageBox.StandardButton.Yes
            ):
                return
        try:
            if kind == "hsearch" and self.search:
                data = write_lenia_search(self.search)
            elif kind == "csv" and self.report:
                data = self.report.to_csv().encode("utf-8")
            elif kind == "hlenia" and self.selected:
                data = _write_start(self.selected)
            else:
                return
            _put(Path(path), data)
            self.status.setText(f"Saved {path}")
        except _ERRORS as e:
            self.status.setText(str(e))

    def _available(self) -> None:
        s = self.search
        ready = self._job is None
        self.tabs.setEnabled(ready)
        self.tabs.setTabEnabled(1, s is not None and s.completed > 0)
        self.tabs.setTabEnabled(2, self.selected is not None)
        self.load.setEnabled(ready)
        self.resume.setEnabled(ready and s is not None and not s.complete)
        self.save.setEnabled(ready and s is not None)
        self.cancel.setEnabled(not ready)
        self.export.setEnabled(self.report is not None)
        self.bar.setRange(0, s.recipe.total if s else 1)
        self.bar.setValue(s.completed if s else 0)

    def _submit(
        self, label: str, task: Callable[[Event], Any], finish: Callable[[Any], None]
    ) -> None:
        if self._job is not None:
            return
        self._stop_preview.set()
        self._stop = Event()
        self._finish = finish
        self._job = self._pool.submit(task, self._stop)
        self.status.setText(label)
        self._available()

    def _open(self, checked: bool = False, *, reference: bool = False) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open discovery", "", "Lenia search (*.hsearch)"
        )
        if not path:
            return

        def accept(s: LeniaSearch) -> None:
            if reference:
                self.reference = s
                self.report = None
                self.trials.setRowCount(0)
                self.prior.setText(f"Reference · {s.completed} results…")
                self.prior.setToolTip(path)
                self.findings.setText("Rerun challenges to compare against this archive.")
                self.status.setText(f"Comparing with {Path(path).name}")
            else:
                self._install(s)

        def read(stop: Event) -> LeniaSearch:
            s = read_lenia_search(_load(Path(path), MAX_SEARCH_BYTES))
            s.recipe.worker_limit(1, _BUDGET)
            if stop.is_set():
                raise CancelledError
            return s

        self._submit("Checking checkpoint and ancestry…", read, accept)

    def _new(self) -> None:
        try:
            opts = None
            if self.method.currentIndex() != 2:
                a, b, c = (t.value() for t in self.weights)
                opts = LeniaSearchOptions(
                    METHODS[self.method.currentIndex()],
                    self.x_axis.currentText(),
                    self.y_axis.currentText(),
                    self.bins.value(),
                    self.adapt.isChecked(),
                    (a, b, c),
                )
            m0, m1, s0, s1 = (float(x.text()) for x in self.bounds)
            r = LeniaSearchRecipe(
                self.source,
                self.grid_size.value(),
                self.horizon.value(),
                self.warmup.value(),
                self.interval.value(),
                cast(Objective, self.objective.currentText()),
                self.rounds.value(),
                self.batch.value(),
                int(self.seed.text()),
                self.mutate.isChecked(),
                m0,
                m1,
                s0,
                s1,
                tuple(map(int, self.seeds.text().replace(",", " ").split())),
                channel=self.channel.value(),
                interaction=self.edge.value(),
                options=opts,
            )
            s = LeniaSearch(r, memory_bytes=_BUDGET)
        except _ERRORS as e:
            self.status.setText(str(e))
            return
        if (
            self.search is not None
            and QMessageBox.question(
                self,
                "New search",
                "Replace this session’s results? Save a checkpoint first to keep them.",
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.search = s
        self._resume()

    def _resume(self) -> None:
        s = self.search
        if s is None:
            return
        count = s.recipe.worker_limit(self.workers.value(), _BUDGET)
        self._submit(
            f"Evaluating {s.recipe.total} candidates. Cancel keeps committed batches.",
            lambda stop: s.run(workers=count, cancel=stop),
            self._install,
        )

    def _install(self, s: LeniaSearch) -> None:
        self.search = s
        self.selected = None
        self.projection.setVisible(s.recipe.is_volume)
        self.projection.setCurrentIndex(0)
        self.horizons.setText(
            "8, 16"
            if s.recipe.is_volume
            else "32, 128"
            if s.recipe.is_extended_flow
            else "128, 512"
        )
        self.reference = None
        self.report = None
        self.prior.setText("Compare with archive…")
        self.prior.setToolTip("")
        self.outcome.setCurrentIndex(0)
        self.sort.setCurrentIndex(0)
        self._available()
        self.status.setText(
            f"{s.completed:,} / {s.recipe.total:,} committed   ·   {len(s.elites)} occupied bins   ·   {s.software_version}"
        )
        if not s.completed:
            self.tabs.setCurrentIndex(0)
            return
        self.tabs.setCurrentIndex(1)
        opts = s.recipe.options
        n = opts.bins if opts else 8
        self.map.clearContents()
        self.map.setRowCount(n)
        self.map.setColumnCount(n)
        geometry = (
            "3D · XY   " if s.recipe.is_volume else "Flow   " if s.recipe.is_extended_flow else ""
        )
        self.axes.setText(
            f"{geometry}→ {opts.x if opts else 'speed'}     ↑ {opts.y if opts else 'area'}   ·   {n} × {n}   ·   "
            + ("adaptive" if opts and opts.adaptive else "fixed")
        )
        for item in s.elites:
            x, y = divmod(s.bin_for(item), n)
            cell = QTableWidgetItem(f"#{item.id}")
            cell.setData(Qt.ItemDataRole.UserRole, item.id)
            cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.setBackground(QColor.fromHsvF(0.48, 0.68, 0.26 + 0.29 * min(1.0, item.score)))
            cell.setForeground(QColor("white"))
            cell.setToolTip(
                f"Score {item.score:.6f}   ·   Speed {item.speed:.4f}   ·   Area {item.mean_area:.1f}"
            )
            self.map.setItem(n - 1 - y, x, cell)
        self._filter()

    def _map_click(self, row: int, col: int) -> None:
        cell = self.map.item(row, col)
        if self.search and cell:
            self._focus(self.search.results[cell.data(Qt.ItemDataRole.UserRole)])

    def _focus(self, item: LeniaResult) -> None:
        self.outcome.setCurrentIndex(0)
        self._filter(target=item)

    def _parent(self) -> None:
        if self.selected and self.search and self.selected.candidate.parent_id >= 0:
            self._focus(self.search.results[self.selected.candidate.parent_id])
        else:
            self.status.setText("This is a root candidate.")

    def _children(self) -> None:
        self.outcome.setCurrentText("Descendants")
        self._filter()

    def _filter(self, index: int = 0, *, target: LeniaResult | None = None) -> None:
        s = self.search
        if not s:
            return
        key = self.outcome.currentText()
        rows = list(s.elites if key == "Bin winners" else s.results)
        if key == "Descendants" and self.selected:
            family = {self.selected.id}
            for item in rows:
                if item.candidate.parent_id in family:
                    family.add(item.id)
            rows = [r for r in rows if r.id in family and r.id != self.selected.id]
        elif self.outcome.currentIndex() in range(2, 6):
            rows = [r for r in rows if r.outcome() == key.lower()]
        order = self.sort.currentIndex()
        rows.sort(key=lambda r: (-int(r.score * 1e9 + 0.5), -r.speed, -r.mean_area, -r.id)[order])
        if not rows:
            self.status.setText(f"No matches for {key.lower()}. Showing all results.")
            self.outcome.setCurrentIndex(0)
            self._filter()
            return
        self._rows = rows
        page = next((i // 6 for i, r in enumerate(rows) if r is target), 0)
        self._show_page(page)
        if target:
            self._choose(target)

    def _show_page(self, page: int) -> None:
        self._page = page
        self._shown = self._rows[page * 6 : (page + 1) * 6]
        self.back.setEnabled(page > 0)
        self.forward.setEnabled((page + 1) * 6 < len(self._rows))
        self.count.setText(f"{page * 6 + 1}–{page * 6 + len(self._shown)} of {len(self._rows)}")
        for j, b in enumerate(self.cards):
            b.setVisible(j < len(self._shown))
            b.setIcon(QIcon())
            if j < len(self._shown):
                r = self._shown[j]
                b.setText(f"#{r.id}\n{r.score:.5f}")
                b.setToolTip(f"{r.outcome()}   ·   μ {r.target.mu:.6g}   σ {r.target.sigma:.6g}")
        self._choose(self._shown[0])
        self._animate()

    def _choose(self, item: LeniaResult) -> None:
        if not self.search:
            return
        self.selected = item
        self.report = None
        self.trials.setRowCount(0)
        self.export.setEnabled(False)
        self.tabs.setTabEnabled(2, True)
        self.findings.setText(
            "Run independent tests to check survival, stability and the nearest known starting pattern."
        )
        chain = self.search.lineage(item.id)
        ancestry = " → ".join(f"#{j}" for j in chain[-10:])
        if len(chain) > 10:
            ancestry = "… → " + ancestry
        tie = find_lenia_near_tie(item, self.search)
        close = f"    ·    Score within 0.001 of #{tie.id}" if tie is not None else ""
        recipe = self.search.recipe
        self.line.setText(
            f"#{item.id}    ·    Score {item.score:.6f}{close}    ·    {recipe.horizon} steps    ·    Warmup {recipe.warmup}    ·    Interval {recipe.interval}    ·    Selection seeds {', '.join(map(str, recipe.validation_seeds)) or 'none'}\n"
            f"Lineage   {ancestry}    ·    {item.outcome()}    ·    Speed {item.speed:.3f}    ·    Mean {'voxels' if recipe.is_volume else 'area'} {item.mean_area:.2f}\n"
            f"μ {item.target.mu:.6g}    σ {item.target.sigma:.6g}    R {item.rule.radius}    dt {item.rule.dt:.5g}    ·    Mover, oscillator, replicator    "
            + ", ".join(f"{s:.4f}" for s in item.objective_scores)
        )
        for b, r in zip(self.cards, self._shown, strict=False):
            b.setChecked(r is item)
        self.compare_label.setText(
            f"Control rule     /     Candidate #{item.id}     ·     {'Same voxels, maximum projection' if recipe.is_volume else 'Identical starting cells'}     ·     First {min(256, self.search.recipe.horizon)} steps"
        )

    def _animate(self) -> None:
        self._stop_preview.set()
        if self._preview:
            self._preview.cancel()
            self._preview = None
        self._clips = []
        self._frame = 0
        paired = self.tabs.currentIndex() == 2
        if self._job or self.tabs.currentIndex() not in (1, 2) or self.selected is None:
            return
        group = [self.selected] if paired else self._shown
        if not group:
            return
        if paired:
            for view in self.views:
                view.setText("Preparing replay…")
        self._stop_preview = Event()
        stop = self._stop_preview
        # Each replay has at most two working worlds live at a time.
        if paired and group[0].candidate.recipe.worker_bytes * 2 > _BUDGET:
            for view in self.views:
                view.setText("Pair exceeds memory budget")
            return
        plane = self.projection.currentText() if paired else "XY"
        self._preview = self._pool.submit(lambda: [_clip(r, stop, paired, plane) for r in group])

    def _validate(self) -> None:
        item = self.selected
        if item is None:
            return
        try:
            steps = tuple(map(int, self.horizons.text().replace(",", " ").split()))
            seeds = tuple(map(int, self.unseen.text().replace(",", " ").split()))
        except ValueError:
            self.status.setText("Use comma-separated integers for horizons and unseen seeds.")
            return
        self.report = None
        self.trials.setRowCount(0)
        self.findings.setText("Checking this candidate against fresh challenges…")
        source = self.reference or self.search

        def work(stop: Event) -> tuple[LeniaValidationReport, str]:
            result = validate_candidate(item, horizons=steps, seeds=seeds or None, cancel=stop)
            matches = find_lenia_matches(item, source, cancel=stop)
            return result, "\n".join(str(m) for m in matches) or "No comparable starts."

        def display(pair: tuple[LeniaValidationReport, str]) -> None:
            report, matches = pair
            self.report = report
            self.findings.setText(report.summary + f" · Worst {report.worst_score:.3f}\n" + matches)
            self.trials.setRowCount(len(report.trials))
            for row, t in enumerate(report.trials):
                values = [
                    t.arm if t.seed is None else f"{t.arm} {t.seed}",
                    str(t.horizon),
                    "Yes" if t.survived else "No",
                    f"{t.speed:.3f}",
                    f"{t.directionality:.3f}",
                    f"{t.localization:.3f}",
                    f"{t.stability:.3f}",
                    str(t.shape_period or "—"),
                    "Yes" if t.replicated else "No",
                    f"{t.score:.4f}",
                ]
                for j, value in enumerate(values):
                    cell = QTableWidgetItem(value)
                    cell.setToolTip(
                        f"Recovery {t.recovery:.3f} · Area {t.final_area} · Bodies {t.bodies} · Localization {t.localization:.3f}"
                    )
                    self.trials.setItem(row, j, cell)
            self.status.setText(
                "Challenges completed. The original selection scores are unchanged."
            )

        self._submit(
            "Checking independent trials and comparing cropped starting patterns…", work, display
        )

    def _tick(self) -> None:
        if self._job is not None:
            if self.search:
                self.bar.setValue(self.search.completed)
            if not self._job.done():
                return
            task, self._job = self._job, None
            finish, self._finish = self._finish, None
            try:
                assert finish is not None
                finish(task.result())
            except CancelledError:
                self.status.setText("Canceled.")
                if self.tabs.currentIndex() == 2:
                    self.findings.setText("Challenge canceled.")
            except _ERRORS as e:
                self.status.setText(str(e))
                if self.tabs.currentIndex() == 2 and self.report is None:
                    self.findings.setText("No challenge report.")
            self._available()
            self._animate()
        if self._preview is not None and self._preview.done():
            preview, self._preview = self._preview, None
            try:
                self._clips = preview.result()
            except CancelledError:
                pass
            except _ERRORS as e:
                self.status.setText(str(e))
        if not self._clips:
            return
        if self.tabs.currentIndex() == 2:
            frames = self._clips[0]
            for lbl, pic in zip(self.views, frames[self._frame % len(frames)], strict=True):
                lbl.setPixmap(
                    QPixmap.fromImage(pic).scaled(lbl.size(), Qt.AspectRatioMode.KeepAspectRatio)
                )
            if self.play.isChecked():
                return
        elif self.tabs.currentIndex() == 1:
            for btn, clip in zip(self.cards, self._clips, strict=False):
                image = clip[self._frame % len(clip)][0]
                btn.setIconSize(image.size().boundedTo(btn.size() * 0.82))
                btn.setIcon(QIcon(QPixmap.fromImage(image)))
        self._frame += 1
