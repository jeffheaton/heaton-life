"""Lenia measurements, read-only step inspection and independent controlled runs."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QPointF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from heaton_life.lenia import LeniaDiagnostics, LeniaRule, LeniaSample
from heaton_life.playground.canvas import Canvas
from heaton_life.playground.lenia_study import (
    Compare,
    Export,
    Field,
    Inspect,
    Inspection,
    Notice,
    Pair,
    Reading,
    Settings,
    parameter,
)
from heaton_life.render import apply_colormap, list_colormaps

_METRICS = {
    "mass": "Mass",
    "area": "Area (cells)",
    "peak": "Peak",
    "speed": "Speed (cells / time)",
    "displacement_x": "Displacement X (cells)",
    "displacement_y": "Displacement Y (cells)",
    "heading": "Heading (rad)",
    "orientation": "Orientation (rad)",
    "angular_speed": "Angular speed (rad / time)",
    "period": "Mass period (time)",
    "confidence": "Period confidence",
}
_FIELDS = {
    "state": "Input density",
    "potential": "Potential",
    "response": "Interaction response",
    "contribution": "Interaction change before clipping",
    "growth": "Proposed growth",
    "change": "Applied change",
    "next_state": "Next density",
    "kernel": "Normalized kernel",
    "velocity_x": "Velocity X",
    "velocity_y": "Velocity Y",
    "transported": "Incoming mass",
}
# Blue for negative, red for positive, and a neutral center at zero.
_SIGNED = np.vstack(
    (
        np.linspace((67, 161, 255), (21, 24, 33), 128),
        np.linspace((21, 24, 33), (255, 123, 84), 128),
    )
).astype(np.uint8)


def _value(x: float | None) -> str:
    return "—" if x is None else f"{x:.6g}"


def _row(*items: QWidget | str) -> QHBoxLayout:
    layout = QHBoxLayout()
    for item in items:
        layout.addWidget(QLabel(item) if isinstance(item, str) else item)
    return layout


def _label() -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def _metric_picker() -> QComboBox:
    picker = QComboBox()
    for key, label in _METRICS.items():
        picker.addItem(label, key)
    return picker


def _selection(rule: LeniaRule, channel: QComboBox, interaction: QComboBox | None = None) -> None:
    """Reflect the live topology without triggering edits or recursive worker requests."""

    def options(picker: QComboBox, labels: list[str], visible: bool) -> None:
        index = picker.currentIndex()
        picker.blockSignals(True)
        picker.clear()
        picker.addItems(labels)
        picker.setCurrentIndex(index if 0 <= index < len(labels) else 0)
        picker.setVisible(visible)
        picker.blockSignals(False)

    options(channel, [f"Channel {i}" for i in range(rule.channels)], rule.channels > 1)
    if interaction is not None:
        options(
            interaction,
            [
                f"Interaction {i}  ·  {row.source} → {row.destination}"
                for i, row in enumerate(rule.interactions)
            ],
            not rule.is_simple,
        )


def _picker() -> QComboBox:
    picker = QComboBox()
    picker.setVisible(False)
    return picker


def _canvas() -> Canvas:
    canvas = Canvas()
    canvas.setMinimumSize(160, 160)
    return canvas


def _clock(sample: LeniaSample) -> str:
    channel = f"   ·   Channel {sample.channel}" if sample.channels > 1 else ""
    return f"Gen {sample.generation:,}   ·   t {_value(sample.elapsed)}{channel}"


def _measures(sample: LeniaSample) -> str:
    return (
        f"Mass {_value(sample.mass)}    Area {sample.area:,}    Peak {_value(sample.peak)}\n"
        f"Speed {_value(sample.speed)} cells / time    Heading {_value(sample.heading)} rad"
    )


def _shift(frame: Field, sample: LeniaSample, follow: bool) -> tuple[int, int]:
    if not follow or sample.x is None or sample.y is None:
        return 0, 0
    height, width = frame.shape
    return height // 2 - round(sample.y), width // 2 - round(sample.x)


def _center(frame: Field, shift: tuple[int, int]) -> Field:
    return np.roll(frame, shift, (0, 1)) if shift != (0, 0) else frame


class Plot(QWidget):
    """Raw measurements against actual elapsed time, with gaps where data is unknown."""

    def __init__(self) -> None:
        super().__init__()
        self._points: list[tuple[float, float | None]] = []
        self._title = ""
        self._range: tuple[float, float] | None = None
        self.setMinimumSize(235, 106)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def curve(self, title: str, x: Field, y: Field) -> None:
        self._title = title
        self._points = list(zip(x.tolist(), y.tolist(), strict=True))
        self.update()

    def trace(
        self,
        key: str,
        samples: tuple[LeniaSample, ...],
        other: tuple[LeniaSample, ...] = (),
    ) -> None:
        self._title = _METRICS[key] + "  /  simulated time"
        self._points = [(s.elapsed, getattr(s, key)) for s in samples]
        values = [getattr(s, key) for s in samples + other if getattr(s, key) is not None]
        self._range = (min(values), max(values)) if values else None
        self.update()

    def paintEvent(self, event: QPaintEvent | None) -> None:
        paint = QPainter(self)
        paint.fillRect(self.rect(), QColor("#171d28"))
        paint.setPen(QColor("#e6f2ff"))
        paint.drawText(10, 19, self._title)
        values = [y for _, y in self._points if y is not None and math.isfinite(y)]
        if not values:
            paint.drawText(10, 50, "No estimate yet")
            return
        xmin, xmax = self._points[0][0], self._points[-1][0]
        low, high = self._range or (min(values), max(values))
        if not all(math.isfinite(v) for v in (xmin, xmax, low, high)):
            return
        left = 16 + max(paint.fontMetrics().horizontalAdvance(f"{v:.4g}") for v in (low, high))
        right, top, bottom = self.width() - 13, 33, self.height() - 25
        if low == high:
            paint.drawText(8, (top + bottom) // 2 + 4, f"{low:.4g}")
        else:
            paint.drawText(8, top + 4, f"{high:.4g}")
            paint.drawText(8, bottom + 4, f"{low:.4g}")
        paint.drawText(left, self.height() - 7, f"{xmin:.4g}")
        if xmax != xmin:
            label = f"{xmax:.4g}"
            paint.drawText(
                right - paint.fontMetrics().horizontalAdvance(label), self.height() - 7, label
            )
        paint.setPen(QColor("#344152"))
        paint.drawLine(left, top, left, bottom)
        paint.drawLine(left, bottom, right, bottom)
        if low < 0 < high:
            zero = int(top + (bottom - top) * (high / (high - low)))
            paint.drawLine(left, zero, right, zero)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        previous: QPointF | None = None
        for t, value in self._points:
            if value is None or not math.isfinite(value):
                previous = None
                continue
            x = left if xmin == xmax else left + (right - left) * ((t - xmin) / (xmax - xmin))
            y = (
                (top + bottom) / 2
                if low == high
                else top + (bottom - top) * ((high - value) / (high - low))
            )
            point = QPointF(x, y)
            paint.setPen(QPen(QColor("#56dbc3"), 2.0 if previous is not None else 4.0))
            if previous is not None:
                paint.drawLine(previous, point)
            else:
                paint.drawPoint(point)
            previous = point


class Behavior(QWidget):
    """The live world's samples. Following moves only the rendered copy."""

    start = pyqtSignal(object)
    save = pyqtSignal()
    step = pyqtSignal()
    play = pyqtSignal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.reading: Reading | None = None
        self.channel = _picker()
        self.channel.setToolTip("Changing channel starts a new trace on that plane.")
        self.channel.currentIndexChanged.connect(lambda: self.start.emit(self.settings()))
        self.cadence = QSpinBox()
        self.cadence.setRange(1, 10000)
        self.cadence.setSuffix(" gen")
        self.threshold = QDoubleSpinBox()
        self.threshold.setDecimals(6)
        self.threshold.setRange(0, 1e9)
        self.threshold.setSingleStep(0.01)
        self.threshold.setValue(0.05)
        self.coverage = QDoubleSpinBox()
        self.coverage.setRange(0.01, 100)
        self.coverage.setSuffix("%")
        self.coverage.setValue(80)
        self.extinction = QCheckBox("Pause if empty")
        self.runaway = QCheckBox("Pause at coverage")
        self.play_button = QPushButton("Play live")
        self.play_button.setCheckable(True)
        self.play_button.toggled.connect(self.play.emit)
        self.step_button = QPushButton("Step live")
        self.step_button.clicked.connect(self.step.emit)
        self.restart = QPushButton("Start new trace")
        self.restart.clicked.connect(lambda: self.start.emit(self.settings()))
        self.export = QPushButton("Export CSV…")
        self.export.clicked.connect(self.save.emit)
        self.canvas = _canvas()
        self.metric_picker = _metric_picker()
        self.plot = Plot()
        self.stats, self.count = _label(), _label()
        layout = QVBoxLayout(self)
        layout.addLayout(
            _row("Sample every", self.cadence, "Occupied above", self.threshold, self.extinction)
        )
        layout.addLayout(_row(self.channel, self.runaway, self.coverage, self.restart, self.export))
        details = QVBoxLayout()
        details.addWidget(self.stats)
        details.addWidget(self.metric_picker)
        details.addWidget(self.plot, 1)
        views = QHBoxLayout()
        views.addWidget(self.canvas, 6)
        views.addLayout(details, 5)
        layout.addLayout(views, 1)
        layout.addWidget(self.count)
        layout.addLayout(_row(self.play_button, self.step_button))
        self.setToolTip("Start a new trace to apply cadence, threshold and pause settings.")
        for control in (self.cadence, self.threshold, self.coverage):
            control.valueChanged.connect(self._pending)
        for check in (self.extinction, self.runaway):
            check.toggled.connect(self._pending)

    def _pending(self) -> None:
        self.restart.setText("Apply and restart trace")

    def settings(self) -> Settings:
        self.restart.setText("Start new trace")
        return Settings(
            self.cadence.value(),
            self.threshold.value(),
            self.coverage.value() / 100,
            self.extinction.isChecked(),
            self.runaway.isChecked(),
            max(0, self.channel.currentIndex()),
        )

    def display(self, reading: Reading, palette: str, follow: bool) -> None:
        self.reading = reading
        sample = reading.samples[-1]
        frame, limit = LeniaDiagnostics.normalize(reading.cells)
        centered = _center(frame, _shift(frame, sample, follow))
        self.canvas.show_frame(apply_colormap(centered, palette), sample.generation)
        bodies = ", ".join(f"#{c.id} ({c.area})" for c in sample.components[:4])
        event = reading.latest_event
        if len(event) > 80:
            event = event[:80] + "…"
        self.stats.setText(
            f"{_clock(sample)}   ·   rule {sample.revision}\n"
            f"{_measures(sample)}\n"
            f"Center ({_value(sample.x)}, {_value(sample.y)})\n"
            f"Travel ({_value(sample.displacement_x)}, {_value(sample.displacement_y)}) cells\n"
            f"Orientation {_value(sample.orientation)} rad    Turn {_value(sample.angular_speed)} rad / time\n"
            f"Period estimate {_value(sample.period)}    Confidence {_value(sample.confidence)}\n"
            f"Bodies {len(sample.components):,}    {bodies}\n"
            f"Latest event    {event or '—'}"
        )
        self.plot.trace(self.metric_picker.currentData(), reading.samples)
        dropped = f" · {reading.discarded:,} earlier discarded" if reading.discarded else ""
        self.count.setText(
            f"Display 0 to {_value(limit)}    ·    Plot {len(reading.samples)} samples    ·    "
            f"CSV {reading.count:,} samples{dropped}    ·    — unavailable"
        )


class Inspector(QWidget):
    """A pinned read-only preview, with cell values in original array coordinates."""

    capture = pyqtSignal()
    advance = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.snapshot: Inspection | None = None
        self.cell: tuple[int, int] | None = None
        self.shift = (0, 0)
        self.channel, self.interaction = _picker(), _picker()
        self.channel.setToolTip(
            "Choose the channel for density, aggregate growth and applied change."
        )
        self.interaction.setToolTip(
            "Choose the source → destination for kernel, potential, response and contribution."
        )
        self.channel.currentIndexChanged.connect(lambda: self.capture.emit())
        self.interaction.currentIndexChanged.connect(lambda: self.capture.emit())
        self.field = QComboBox()
        self.refresh = QPushButton("Inspect live generation")
        self.refresh.clicked.connect(self.capture.emit)
        self.step = QPushButton("Step live and inspect")
        self.step.clicked.connect(self.advance.emit)
        self.clock, self.legend, self.probe = _label(), _label(), _label()
        self.canvas = _canvas()
        self.canvas.cell_pressed.connect(self._sample)
        self.radial, self.response = Plot(), Plot()
        layout = QVBoxLayout(self)
        layout.addLayout(_row(self.channel, self.interaction))
        layout.addLayout(_row("Field", self.field, self.refresh, self.step))
        layout.addWidget(self.clock)
        views = QHBoxLayout()
        views.addWidget(self.canvas, 6)
        right = QVBoxLayout()
        right.addWidget(self.probe)
        right.addWidget(self.radial, 1)
        right.addWidget(self.response, 1)
        views.addLayout(right, 5)
        layout.addLayout(views, 1)
        layout.addWidget(self.legend)

    def receive(self, snapshot: Inspection) -> None:
        self.snapshot = snapshot
        d = snapshot.diagnostic
        old = self.field.currentData()
        self.field.blockSignals(True)
        self.field.clear()
        for key, name in _FIELDS.items():
            if snapshot.plane(key) is not None:
                if key == "growth" and not snapshot.rule.is_simple:
                    name = "Channel growth"
                self.field.addItem(name, key)
        self.field.setCurrentIndex(max(0, self.field.findData(old)))
        self.field.blockSignals(False)
        detail = "Click or drag over the field to sample cells."
        if not snapshot.rule.is_simple:
            row = snapshot.rule.interactions[d.interaction]
            detail = (
                f"Channel {snapshot.center.channel}  ·  Interaction {d.interaction}  "
                f"({row.source} → {row.destination})  ·  strength {_value(row.strength)}"
            )
        self.clock.setText(
            f"Pinned input {d.input_generation:,}  →  preview {d.input_generation + 1:,}    ·    "
            + detail
        )
        self.response.curve("Proposed growth  /  potential", snapshot.domain, snapshot.response)
        # Off-axis samples matter when narrow rings fall between integer radii.
        self.radial.curve("Kernel weight  /  radius (cells)", snapshot.radii, snapshot.weights)
        h, w = d.state.shape[-2:]
        if self.cell is None or self.cell[0] >= w or self.cell[1] >= h:
            self.cell = (w // 2, h // 2)
        self._probe(*self.cell)

    def display(self, palette: str, follow: bool) -> None:
        if self.snapshot is None:
            return
        d = self.snapshot.diagnostic
        key = self.field.currentData()
        values = self.snapshot.plane(key)
        assert values is not None
        signed = key in ("growth", "change", "response", "contribution", "velocity_x", "velocity_y")
        frame, scale = LeniaDiagnostics.normalize(
            values,
            signed=signed,
            fit=key in ("kernel", "change", "contribution", "velocity_x", "velocity_y"),
        )
        if key == "kernel":
            self.shift = (0, 0)
            frame = np.fft.fftshift(frame)
        else:
            self.shift = _shift(frame, self.snapshot.center, follow)
            frame = _center(frame, self.shift)
        self.canvas.show_frame(
            apply_colormap(frame, _SIGNED if signed else palette), d.input_generation
        )
        if signed:
            self.legend.setText(
                f"Blue −{_value(scale)}    ·    neutral 0    ·    red +{_value(scale)}"
            )
        else:
            self.legend.setText(f"Display 0 to {_value(scale)}    ·    raw cell values at right")

    def _sample(self, x: int, y: int, code: int) -> None:
        if self.snapshot is None or code != 1:
            return
        h, w = self.snapshot.diagnostic.state.shape[-2:]
        dy, dx = self.shift
        self._probe((x - dx) % w, (y - dy) % h)

    def _probe(self, x: int, y: int) -> None:
        assert self.snapshot is not None
        self.cell = (x, y)
        d = self.snapshot.diagnostic
        h, w = d.state.shape[-2:]
        lines = [f"Cell ({x}, {y})"]
        for key, label in _FIELDS.items():
            field = self.snapshot.plane(key)
            if field is None:
                continue
            if key == "kernel":
                # Kernel display is centered. All other fields are in world coordinates.
                dx, dy = x - w // 2, y - h // 2
                lines.append(f"Kernel at offset ({dx}, {dy})    {field[dy, dx]:.9g}")
            else:
                lines.append(f"{label}    {field[y, x]:.9g}")
        self.probe.setText("\n".join(lines))


class Comparison(QWidget):
    """One paired step in flight at most. Pausing never leaves a queue of old ticks."""

    request = pyqtSignal(object)
    save = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.pair: Pair | None = None
        self._control: Reading | None = None
        self._busy = False
        self._remaining = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._next)
        self.channel, self.interaction = _picker(), _picker()
        self.channel.setToolTip("Choose the channel to measure in both runs.")
        self.interaction.setToolTip("Choose one interaction to change in B.")
        self.interaction.currentIndexChanged.connect(self._parameter)
        self.variable = QComboBox()
        self.variable.currentIndexChanged.connect(self._parameter)
        self.current = _label()
        self.value = QLineEdit()
        self.variants = QComboBox()
        self.alignment = QComboBox()
        self.alignment.addItems(["By generation", "By simulated time"])
        self.alignment.setToolTip(
            "By time, B advances to the first step at or after A’s elapsed time."
        )
        self.create_pair = QPushButton("Start A/B from live")
        self.create_pair.setEnabled(False)
        self.create_pair.clicked.connect(self._build)
        self.play = QPushButton("Play A/B")
        self.play.setCheckable(True)
        self.play.toggled.connect(self._play)
        self.steps = QSpinBox()
        self.steps.setRange(1, 10000)
        self.steps.setPrefix("A steps  ")
        self.advance = QPushButton("Advance")
        self.advance.clicked.connect(self._advance)
        self.reset = QPushButton("Reset both")
        self.reset.clicked.connect(lambda: self._send("reset"))
        self.export = QPushButton("Export A/B CSV…")
        self.export.clicked.connect(self.save.emit)
        self.metric_picker = _metric_picker()
        self.note, self.summary = _label(), _label()
        self.summary.setText(
            "Both copies start with the same cells. Playback leaves the live world unchanged."
        )
        self.views = (_canvas(), _canvas())
        self.labels = (_label(), _label())
        self.plots = (Plot(), Plot())
        layout = QVBoxLayout(self)
        layout.addLayout(
            _row(
                "Vary", self.variable, self.current, "B", self.value, self.variants, self.alignment
            )
        )
        layout.addLayout(_row(self.channel, self.interaction, self.note, self.create_pair))
        layout.addWidget(self.summary)
        views = QHBoxLayout()
        for label, canvas, plot in zip(self.labels, self.views, self.plots, strict=True):
            side = QVBoxLayout()
            side.addWidget(label)
            side.addWidget(canvas, 3)
            side.addWidget(plot, 1)
            views.addLayout(side, 1)
        layout.addLayout(views, 1)
        layout.addLayout(
            _row(self.play, self.steps, self.advance, self.reset, self.metric_picker, self.export)
        )
        self._enable()

    def configure(self, reading: Reading) -> None:
        previous = self._control
        self._control = reading
        if previous is None or previous.rule != reading.rule:
            _selection(reading.rule, self.channel, self.interaction)
        if (
            previous is None
            or previous.family != reading.family
            or previous.rule.is_simple != reading.rule.is_simple
        ):
            self.variable.blockSignals(True)
            self.variable.clear()
            keys = {"sigma": "Width σ", "mu": "Mean μ", "dt": "Time step", "radius": "Radius"}
            if reading.family == "lenia-classic":
                keys.update(weights="Ring weights", kernel_id="Kernel ID", growth_id="Growth ID")
            if reading.theta is not None:
                keys["theta"] = "Threshold θ"
            if reading.rule.is_simple:
                keys["family"] = "Variant"
            else:
                keys.update(strength="Strength", radius_scale="Radius multiplier")
            for key, title in keys.items():
                self.variable.addItem(title, key)
            self.variable.blockSignals(False)
            self.variants.clear()
            for key in ("lenia-classic", "lenia-asymptotic", "lenia-flow"):
                if key != reading.family:
                    self.variants.addItem(key.removeprefix("lenia-").title(), key)
            self._parameter()
        elif previous.rule != reading.rule or previous.theta != reading.theta:
            self._parameter()
        self._enable()

    def _parameter(self) -> None:
        if self._control is None:
            return
        key = self.variable.currentData()
        cross = key == "family"
        self.value.setVisible(not cross)
        self.variants.setVisible(cross)
        if cross:
            self.current.setText("A  " + self._control.family.removeprefix("lenia-").title())
            self.note.setText(
                "Use live densities in [0, 1] as a shared numeric field at generation 0. Both use the same test rule."
            )
        else:
            original = parameter(
                self._control.rule, self._control.theta, key, self.interaction.currentIndex()
            )
            self.current.setText("A  " + original)
            self.value.setText(original)
            self.note.setText(
                "Choose a kernel from 1 to 4."
                if key == "kernel_id" and not self._control.rule.is_simple
                else "Choose an ID from 1 to 3."
                if key.endswith("_id")
                else "Enter B’s value or leave it unchanged to compare identical runs."
            )
        self._enable()

    def _enable(self) -> None:
        ready = not self._busy and not self.play.isChecked()
        self.create_pair.setEnabled(ready and self._control is not None)
        for control in (self.advance, self.reset, self.export, self.steps):
            control.setEnabled(ready and self.pair is not None)
        self.play.setEnabled(self.pair is not None and (not self._busy or self.play.isChecked()))
        for option in (self.variable, self.value, self.variants, self.alignment, self.channel):
            option.setEnabled(ready)
        self.interaction.setEnabled(
            ready and self.variable.currentData() not in ("dt", "radius", "growth_id", "family")
        )

    def _build(self) -> None:
        key = self.variable.currentData()
        value = self.variants.currentData() if key == "family" else self.value.text().strip()
        self._send(
            Compare(
                key,
                value,
                self.alignment.currentIndex() == 1,
                self.channel.currentIndex(),
                self.interaction.currentIndex(),
            )
        )

    def _send(self, action: Compare | str) -> None:
        if self._busy:
            return
        self._busy = True
        self._enable()
        self.request.emit(action)

    def _play(self, playing: bool) -> None:
        self.play.setText("Pause A/B" if playing else "Play A/B")
        if playing:
            self._next()
        else:
            self._remaining = 0
            self._timer.stop()
        self._enable()

    def _advance(self) -> None:
        self._remaining = self.steps.value()
        self.play.setChecked(True)

    def _next(self) -> None:
        if self.play.isChecked():
            self._send("step")

    def fail(self) -> None:
        self._busy = False
        self.play.setChecked(False)
        self._enable()

    def receive(self, pair: Pair) -> None:
        self.pair = pair
        self._busy = False
        if self._remaining:
            self._remaining -= 1
            if not self._remaining:
                self.play.setChecked(False)
        if self.play.isChecked():
            self._timer.start(25)
        self._enable()

    def display(self, palette: str, follow: bool) -> None:
        if self.pair is None:
            return
        a, b = self.pair.a, self.pair.b
        # A common density scale makes brightness comparable even for Flow mass > 1.
        scale = max(1.0, a.samples[-1].peak, b.samples[-1].peak)
        self.summary.setText(f"{self.pair.start}   ·   density 0 to {_value(scale)}")
        # Follow A in both views, preserving B's displacement relative to the control.
        shift = _shift(a.cells, a.samples[-1], follow)
        for i, (side, other) in enumerate(((a, b), (b, a))):
            sample = side.samples[-1]
            self.labels[i].setText(
                f"{'AB'[i]}   {side.label}   ·   {_clock(sample)}\n{_measures(sample)}"
            )
            self.views[i].show_frame(
                apply_colormap(_center(side.cells / scale, shift), palette), sample.generation
            )
            self.plots[i].trace(self.metric_picker.currentData(), side.samples, other.samples)


class LeniaLab(QDialog):
    """Modeless. The main window stays available for edits to the live rule."""

    command = pyqtSignal(object, object)
    pause = pyqtSignal()
    step = pyqtSignal()
    play = pyqtSignal(bool)
    flush = pyqtSignal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.token = object()
        self.setWindowTitle("Lenia · Measure and compare")
        self.resize(960, 680)
        self.follow = QCheckBox("Follow center")
        self.follow.setToolTip("Center on the measured body. Both A/B views follow A.")
        self.palette_picker = QComboBox()
        self.palette_picker.addItems(list_colormaps())
        self.palette_picker.setCurrentText("gray")
        self.zoom = QComboBox()
        self.zoom.addItem("Fit", 0)
        for scale in (1, 2, 4, 8, 16, 32):
            self.zoom.addItem(f"{scale} px", scale)
        self.zoom.setToolTip("Pixels per cell. A fixed scale crops at the edges.")
        self.zoom.currentIndexChanged.connect(self._zoom)
        self.tabs = QTabWidget()
        self.behavior = Behavior()
        self.inspector = Inspector()
        self.comparison = Comparison()
        self.tabs.addTab(self.behavior, "Live behavior")
        self.tabs.addTab(self.inspector, "Inspect one step")
        self.tabs.addTab(self.comparison, "Compare A/B")
        self.tabs.currentChanged.connect(self._tab)
        self.status = _label()
        self.status.setText(
            "A jump, reset or paint stroke starts a new trace. Live rule edits keep it."
        )
        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)
        footer = _row(self.status, self.follow, "Colors", self.palette_picker, "Cell", self.zoom)
        footer.setStretch(0, 1)
        layout.addLayout(footer)
        self.behavior.play.connect(self.play.emit)
        self.behavior.step.connect(self._step)
        self.behavior.start.connect(self._request)
        self.behavior.save.connect(lambda: self._save(False))
        self.follow.toggled.connect(self._render)
        self.behavior.metric_picker.currentIndexChanged.connect(self._render)
        self.inspector.capture.connect(self._capture)
        self.inspector.advance.connect(self._inspect_next)
        self.inspector.field.currentIndexChanged.connect(self._render)
        self.palette_picker.currentTextChanged.connect(self._render)
        self.comparison.metric_picker.currentIndexChanged.connect(self._render)
        self.comparison.request.connect(self._request)
        self.comparison.save.connect(lambda: self._save(True))
        self.finished.connect(self._stop)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

    def _zoom(self) -> None:
        for canvas in (self.behavior.canvas, self.inspector.canvas, *self.comparison.views):
            canvas.set_display_scale(self.zoom.currentData())

    def begin(self) -> None:
        self.show()
        self._request(self.behavior.settings())

    def _stop(self) -> None:
        self.comparison.play.setChecked(False)
        self.command.emit(self.token, None)

    def _request(self, action: object) -> None:
        if isinstance(action, (Settings, Compare)):
            self.pause.emit()
            self.flush.emit()
        if isinstance(action, Settings):
            self.status.setText(
                "Jumping, resetting or painting starts a new trace. Rule edits keep it."
            )
        elif isinstance(action, Compare):
            self.status.setText("Both runs use the same starting cells. Reset both to replay them.")
        elif isinstance(action, Inspect):
            self.status.setText("The preview leaves the live world unchanged.")
        self.command.emit(self.token, action)

    def _tab(self) -> None:
        self.comparison.play.setChecked(False)
        if self.tabs.currentWidget() is self.inspector:
            self._capture()
        elif self.tabs.currentWidget() is self.comparison:
            self.pause.emit()
            self.flush.emit()
        if self.tabs.currentWidget() is not self.inspector:
            self.status.setText("Live edits leave the A/B copies unchanged.")
        self._render()

    def _step(self) -> None:
        self.pause.emit()
        self.flush.emit()
        self.step.emit()

    def _selection(self) -> Inspect:
        return Inspect(
            max(0, self.inspector.channel.currentIndex()),
            max(0, self.inspector.interaction.currentIndex()),
        )

    def _capture(self) -> None:
        self.pause.emit()
        self.flush.emit()
        self._request(self._selection())

    def _inspect_next(self) -> None:
        self._step()
        self._request(self._selection())

    def sync_play(self, playing: bool) -> None:
        button = self.behavior.play_button
        button.blockSignals(True)
        button.setChecked(playing)
        button.setText("Pause live" if playing else "Play live")
        button.blockSignals(False)

    def receive(self, token: object, data: object) -> None:
        if token is not self.token:
            return
        if isinstance(data, Notice):
            self.status.setText(data.message)
            if data.error:
                self.comparison.fail()
            return
        if isinstance(data, Reading):
            previous = self.behavior.reading
            if previous is None or previous.rule != data.rule:
                _selection(data.rule, self.behavior.channel)
                _selection(data.rule, self.inspector.channel, self.inspector.interaction)
            self.behavior.reading = data
            self.comparison.configure(data)
            if self.tabs.currentWidget() is not self.behavior:
                return
        elif isinstance(data, Inspection):
            self.inspector.receive(data)
        elif isinstance(data, Pair):
            self.comparison.receive(data)
        self._render()

    def _render(self) -> None:
        view = self.tabs.currentWidget()
        palette = self.palette_picker.currentText()
        if view is self.behavior and self.behavior.reading is not None:
            self.behavior.display(self.behavior.reading, palette, self.follow.isChecked())
        elif view is self.inspector:
            self.inspector.display(palette, self.follow.isChecked())
        elif view is self.comparison:
            self.comparison.display(palette, self.follow.isChecked())

    def _save(self, pair: bool) -> None:
        self.pause.emit()
        self.comparison.play.setChecked(False)
        suggested = "lenia-comparison.csv" if pair else "lenia-behavior.csv"
        path, _ = QFileDialog.getSaveFileName(self, "Save measurements", suggested, "CSV (*.csv)")
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
            if (
                Path(path).exists()
                and QMessageBox.question(
                    self,
                    "Replace measurements?",
                    f"Replace {Path(path).name}?",
                    defaultButton=QMessageBox.StandardButton.No,
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
        self._request(Export(path, pair))
