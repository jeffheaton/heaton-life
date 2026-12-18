"""Flow experiment controls and detached views for the playground."""

from __future__ import annotations

from dataclasses import dataclass
from threading import Event

import numpy as np
from numpy.typing import NDArray
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from heaton_life.lenia import FlowLenia
from heaton_life.render import apply_colormap


@dataclass(frozen=True)
class FlowRequest:
    action: str = "view"
    view: str = "Density"
    brush: str = "Wall"
    channel: int = 0
    steps: int = 10
    x: int = 0
    y: int = 0
    layout: str = "open"
    objective: str = "robustness"
    seed: int = 42
    delay: int = 0
    cancel: Event | None = None


@dataclass(frozen=True)
class FlowInfo:
    width: int
    height: int
    channels: int
    embedded: bool
    ledger: str


def flow_info(world: FlowLenia) -> FlowInfo:
    p = world.params
    t = world.transport
    return FlowInfo(
        p.width,
        p.height,
        world.channels,
        world.parameters is not None,
        f"{t.profile} · {t.boundary} · diffusion {t.diffusion:g} · mixing {t.mixing}\n"
        f"Mass {world.mass:.7g} · added {world.injected:.6g} · removed {world.removed:.6g}\n"
        f"{len(world.events)} scheduled events",
    )


def paint_flow(world: FlowLenia, request: FlowRequest, x: int, y: int, button: int) -> None:
    """One cell of a stroke. Right click clears the selected layer."""
    brush = request.brush
    if brush in ("Wall", "Erase wall"):
        world.set_wall(x, y, button != 2 and brush == "Wall")
    elif brush in ("Source", "Sink", "Clear rate"):
        rate = {"Source": 0.02, "Sink": -0.02, "Clear rate": 0.0}[brush]
        world.set_resource(x, y, 0.0 if button == 2 else rate)
    elif button == 2 or brush == "Erase matter":
        world.set_cell(x, y, 0.0, request.channel)
    elif world.parameters is None:
        world.set_cell(x, y, float(world.channel(request.channel)[y, x]) + 0.6, request.channel)
    else:
        weights = np.full(len(world.rule.interactions), 0.1)
        weights[0 if brush == "Population A" else -1] = 1.0
        world.place_population(x, y, 0.6, weights, request.channel)


def flow_rgb(world: FlowLenia, request: FlowRequest, lut: NDArray[np.uint8]) -> NDArray[np.uint8]:
    """Views use the current density and raw force from a nonmutating preview."""
    rgb: NDArray[np.uint8]
    channel = request.channel
    shape = (world.channels, world.params.height, world.params.width)
    if request.view == "Velocity":
        preview = world.preview_step()
        assert preview.velocity_y is not None and preview.velocity_x is not None
        y = preview.velocity_y.reshape(shape)[channel]
        x = preview.velocity_x.reshape(shape)[channel]
        speed = np.hypot(y, x)
        angle = np.arctan2(y, x)
        colors = np.cos(angle[..., None] - np.array([0, 2, 4]) * np.pi / 3)
        rgb = ((colors + 1) * 127.5 * (speed / max(1e-12, float(speed.max())))[..., None]).astype(
            np.uint8
        )
    elif request.view == "Identity" and world.parameters is not None:
        identity = world.identity()
        mass = world.state.reshape(shape).sum(axis=0)
        colors = np.stack([identity, 1 - identity, 1 - identity], axis=-1)
        rgb = (colors * np.minimum(1, 2 * mass)[..., None] * 255).astype(np.uint8)
    elif request.view == "Mass change":
        delta = world.preview_step().change.reshape(shape)[channel]
        delta = delta / max(1e-12, float(np.abs(delta).max()))
        rgb = (
            np.stack([np.maximum(-delta, 0), np.maximum(delta, 0), np.zeros_like(delta)], axis=-1)
            * 255
        ).astype(np.uint8)
    else:
        rgb = apply_colormap(world.frame(channel), lut)
    rgb[world.resources > 0] = (255, 220, 0)
    rgb[world.resources < 0] = (204, 0, 255)
    rgb[world.walls] = (151, 151, 151)
    return rgb


def _spin(limit: int, default: int = 0) -> QSpinBox:
    box = QSpinBox()
    box.setRange(0, limit)
    box.setValue(default)
    return box


class FlowPanel(QWidget):
    """Worker messages contain values only. The GUI never reads a live world."""

    command = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.example = QPushButton("New two-population trial")
        self.example.clicked.connect(lambda: self.send("example"))
        outer.addWidget(self.example)
        self._cancel: Event | None = None
        self.cancel_button = QPushButton("Cancel run")
        self.cancel_button.clicked.connect(self.cancel)
        outer.addWidget(self.cancel_button)
        self.tools = QWidget()
        outer.addWidget(self.tools)
        panel = QVBoxLayout(self.tools)
        panel.setContentsMargins(0, 0, 0, 0)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        panel.addWidget(self.summary)
        form = QFormLayout()
        panel.addLayout(form)
        self.view = QComboBox()
        self.brush = QComboBox()
        self.channel = _spin(0)
        for label, control in (
            ("View", self.view),
            ("Channel", self.channel),
            ("Draw", self.brush),
        ):
            form.addRow(label, control)
        self.channel.valueChanged.connect(lambda: self.send("view"))
        self.view.currentIndexChanged.connect(lambda: self.send("view"))
        self.brush.currentIndexChanged.connect(lambda: self.send("view"))
        self.legend = QLabel()
        self.legend.setWordWrap(True)
        panel.addWidget(self.legend)
        hint = QLabel(
            "Gray walls · yellow source · purple sink on channel 0. Right-click to erase."
        )
        hint.setWordWrap(True)
        panel.addWidget(hint)
        self.seed = _spin(2**31 - 1, 42)
        self.delay = _spin(99999)
        events = QFormLayout()
        panel.addLayout(events)
        events.addRow("Noise seed", self.seed)
        events.addRow("Delay (steps)", self.delay)
        buttons = QHBoxLayout()
        panel.addLayout(buttons)
        self.noise = self._button("Add noise", "noise", buttons)
        self.noise.setToolTip("Schedule uniform noise up to 0.002 on the selected channel.")
        self._button("Clear events", "clear", buttons)
        self.steps = _spin(128, 10)
        self.steps.setMinimum(1)
        self.target_x = _spin(0)
        self.target_y = _spin(0)
        self.layout_box = QComboBox()
        self.layout_box.addItems(["open", "upper", "lower", "center"])
        self.objective = QComboBox()
        self.objective.addItems(["robustness", "recovery", "progress"])
        scenario = QFormLayout()
        panel.addLayout(scenario)
        scenario.addRow("Steps", self.steps)
        scenario.addRow("Target x", self.target_x)
        scenario.addRow("Target y", self.target_y)
        scenario.addRow("Trial gap", self.layout_box)
        scenario.addRow("Search for", self.objective)
        trials = QHBoxLayout()
        panel.addLayout(trials)
        self.trial = self._button("Run trial", "trial", trials)
        self.search = self._button("Search", "search", trials)
        self.search.setToolTip(
            "Rank diffusion on open and upper. Test the winner on lower and center."
        )
        self.results = QLabel()
        self.results.setWordWrap(True)
        panel.addWidget(self.results)
        self.apply_best = QPushButton("Open winning trial")
        self.apply_best.clicked.connect(lambda: self.send("apply"))
        panel.addWidget(self.apply_best)
        self._shape: tuple[int, int, int, bool] | None = None
        self.sync(None)

    def _button(self, text: str, action: str, row: QHBoxLayout) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(lambda: self.send(action))
        row.addWidget(button)
        return button

    def cancel(self) -> None:
        """Reach an active or queued run directly, even while the worker is busy."""
        if self._cancel is not None:
            self._cancel.set()
            self.cancel_button.setEnabled(False)

    def send(self, action: str) -> None:
        view = self.view.currentText()
        self.legend.setText(
            {
                "Density": "Relative density of the selected channel.",
                "Velocity": "Hue gives direction (red right, green down). Brightness gives speed.",
                "Identity": "First interaction share, from cyan (0) to red (1).",
                "Mass change": "Change next step, green gain and red loss.",
            }.get(view, "")
        )
        if action in ("search", "trial"):
            self._cancel = Event()
            self.cancel_button.setEnabled(True)
            self.cancel_button.show()
            self.results.setText("Running on copies…")
            self.apply_best.hide()
            self.tools.setEnabled(False)
        self.command.emit(
            FlowRequest(
                action,
                view,
                self.brush.currentText(),
                self.channel.value(),
                self.steps.value(),
                self.target_x.value(),
                self.target_y.value(),
                self.layout_box.currentText(),
                self.objective.currentText(),
                self.seed.value(),
                self.delay.value(),
                self._cancel,
            )
        )

    def report(self, text: str, winner: bool) -> None:
        self._cancel = None
        self.cancel_button.hide()
        self.results.setText(text)
        self.apply_best.setVisible(winner)
        self.tools.setEnabled(True)

    def sync(self, info: FlowInfo | None) -> None:
        self.tools.setVisible(info is not None)
        if info is None:
            self.cancel()
            self._shape = None
            self.report("", False)
            return
        self.summary.setText(info.ledger)
        shape = info.width, info.height, info.channels, info.embedded
        if self._shape == shape:
            return
        self._shape = shape
        self.report("", False)
        for box in (self.view, self.brush, self.channel):
            box.blockSignals(True)
        self.channel.setMaximum(info.channels - 1)
        self.channel.setValue(0)
        self.view.clear()
        self.view.addItems(["Density", "Velocity", "Mass change"])
        if info.embedded:
            self.view.addItem("Identity")
        self.legend.setText("Relative density of the selected channel.")
        self.brush.clear()
        self.brush.addItems(["Wall", "Erase wall", "Source", "Sink", "Clear rate", "Erase matter"])
        self.brush.addItems(["Population A", "Population B"] if info.embedded else ["Matter"])
        for box in (self.view, self.brush, self.channel):
            box.blockSignals(False)
        for coord, length in ((self.target_x, info.width), (self.target_y, info.height)):
            coord.setMaximum(length - 1)
            coord.setValue(length // 2)
