"""Build an editable Flow course without changing the active course or simulation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from heaton_life.lenia import (
    MAX_COURSE_BYTES,
    MAX_EXPERIMENT_BYTES,
    FlowCourse,
    FlowCourseCase,
    FlowLenia,
    LeniaCourse,
    read_lenia_experiment,
)
from heaton_life.playground.lenia_discovery import _load

_ERRORS = (ValueError, TypeError, OSError, RuntimeError, ArithmeticError, MemoryError)


def _spin(low: int, high: int, value: int) -> QSpinBox:
    box = QSpinBox()
    box.setRange(low, high)
    box.setValue(value)
    return box


def _numbers(text: str) -> tuple[float, ...]:
    try:
        return tuple(float(item) for item in text.split(","))
    except ValueError:
        raise ValueError("Enter comma-separated numbers for μ and σ.") from None


@dataclass
class _Row:
    original: FlowCourseCase
    split: QComboBox
    x: QSpinBox
    y: QSpinBox

    def capture(self) -> FlowCourseCase:
        old = self.original
        split, x, y = self.split.currentText(), self.x.value(), self.y.value()
        if (split, x, y) == (old.split, old.target_x, old.target_y):
            return old
        return FlowCourseCase(old.create(), split, x, y)


class CourseSetupDialog(QDialog):
    """Draft a course from complete experiments. Validate all rows before replacing it."""

    def __init__(self, parent: QWidget, initial: FlowCourse | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Set up a Flow course")
        self.resize(760, 540)
        self.course: FlowCourse | None = None
        self.rows: list[_Row] = []
        layout = QVBoxLayout(self)
        hint = QLabel(
            "Add at least two different extended Flow worlds with the same rule. Each trial "
            "starts at the saved generation. Only training layouts select the winner. "
            "Reserve a held-out layout and optionally add a stress test."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        buttons = QHBoxLayout()
        self.add = QPushButton("Add worlds…")
        self.add.clicked.connect(self._add)
        self.remove = QPushButton("Remove selected")
        self.remove.clicked.connect(self._remove)
        self.remove.setEnabled(False)
        buttons.addWidget(self.add)
        buttons.addWidget(self.remove)
        buttons.addStretch()
        layout.addLayout(buttons)

        self.layouts = QTableWidget(0, 4)
        self.layouts.setHorizontalHeaderLabels(["Starting world", "Split", "Target X", "Target Y"])
        self.layouts.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.layouts.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.layouts.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.layouts.itemSelectionChanged.connect(
            lambda: self.remove.setEnabled(bool(self.layouts.selectedItems()))
        )
        if header := self.layouts.horizontalHeader():
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            header.setMinimumSectionSize(80)
            header.resizeSection(1, 120)
        layout.addWidget(self.layouts, 1)
        inputs = QFormLayout()
        self.objective = QComboBox()
        self.objective.addItems(["progress", "recovery", "robustness"])
        self.objective.setCurrentText(initial.objective if initial else "progress")
        self.steps = _spin(1, 4096, initial.steps if initial else LeniaCourse.steps)
        self.edge = QComboBox()
        self.edge.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.edge.setMinimumContentsLength(14)
        self.means = QLineEdit(", ".join(map(str, initial.means if initial else LeniaCourse.means)))
        self.widths = QLineEdit(
            ", ".join(map(str, initial.widths if initial else LeniaCourse.widths))
        )
        for line in self.means, self.widths:
            line.setMaxLength(8192)
        score = QHBoxLayout()
        score.addWidget(self.objective)
        score.addWidget(QLabel("Updates"))
        score.addWidget(self.steps)
        inputs.addRow("Objective", score)
        inputs.addRow("Interaction", self.edge)
        inputs.addRow("Means (μ)", self.means)
        inputs.addRow("Widths (σ)", self.widths)
        layout.addLayout(inputs)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.confirm = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.confirm.accepted.connect(self._apply)
        self.confirm.rejected.connect(self.reject)
        layout.addWidget(self.confirm)
        if initial:
            for case in initial.cases:
                self._append(case)
            self.edge.setCurrentIndex(initial.interaction)
        self.objective.currentTextChanged.connect(self._estimate)
        self.means.textChanged.connect(self._estimate)
        self.widths.textChanged.connect(self._estimate)
        self.steps.valueChanged.connect(self._estimate)
        self._estimate()

    def _estimate(self) -> None:
        objective = self.objective.currentText()
        explanation = {
            "progress": "Distance gained toward the target in board diagonals.",
            "recovery": "Final similarity to the same layout without scheduled events.",
            "robustness": "Average similarity to the same layout without scheduled events.",
        }
        guidance = (
            "Try up to 256 μ and σ pairs."
            if objective == "progress"
            else "Schedule disturbances in the start files to distinguish rules."
        )
        self.note.setText(f"{explanation[objective]} {guidance}")
        count = (self.means.text().count(",") + 1) * (self.widths.text().count(",") + 1)
        training = sum(row.split.currentText() == "train" for row in self.rows)
        updates = self.steps.value() * (count * training + 2 * len(self.rows))
        self.message.setText(
            f"Rules {count:,}   ·   Training layouts {training}   ·   Updates per arm {updates:,}"
        )

    def _append(self, case: FlowCourseCase, name: str = "") -> None:
        if not self.rows:
            for index, edge in enumerate(case.rule.interactions):
                self.edge.addItem(
                    f"#{index}   Ch {edge.source} → {edge.destination}   ·   μ {edge.mu:g}   σ {edge.sigma:g}"
                )
        split = QComboBox()
        split.addItems(["train", "held out", "stress"])
        split.setCurrentText(case.split)
        split.currentTextChanged.connect(self._estimate)
        row = _Row(
            case,
            split,
            _spin(0, case.width - 1, case.target_x),
            _spin(0, case.height - 1, case.target_y),
        )
        i = len(self.rows)
        self.rows.append(row)
        self.layouts.insertRow(i)
        desc = f"{case.width} × {case.height}  ·  Gen {case.generation}"
        item = QTableWidgetItem(f"{name}  ·  {desc}" if name else desc)
        item.setToolTip(item.text())
        self.layouts.setItem(i, 0, item)
        self.layouts.setCellWidget(i, 1, row.split)
        self.layouts.setCellWidget(i, 2, row.x)
        self.layouts.setCellWidget(i, 3, row.y)
        self.layouts.selectRow(i)

    def _remove(self) -> None:
        index = self.layouts.currentRow()
        if index >= 0:
            self.rows.pop(index)
            self.layouts.removeRow(index)
            if not self.rows:
                self.edge.clear()
            self._estimate()

    def _add(self) -> None:
        names, _ = QFileDialog.getOpenFileNames(
            self, "Add Flow experiments", "", "Lenia experiment (*.hlenia)"
        )
        if not names:
            return
        try:
            if len(names) + len(self.rows) > 32:
                raise ValueError("Choose at most 32 layouts.")
            # Stage a multi-file selection so a failed import never changes the draft.
            additions: list[tuple[FlowCourseCase, str]] = []
            used = sum(len(row.original.experiment) for row in self.rows)
            rule = self.rows[0].original.rule if self.rows else None
            for name in names:
                data = _load(Path(name), MAX_EXPERIMENT_BYTES)
                world = read_lenia_experiment(data, memory_bytes=96 << 20)
                if not isinstance(world, FlowLenia) or not world.is_extended:
                    raise ValueError("Choose a saved extended Flow experiment.")
                if rule is not None and rule != world.rule:
                    raise ValueError("All layouts must use the same starting rule.")
                rule = world.rule
                split = "held out" if len(self.rows) + len(additions) == 1 else "train"
                case = FlowCourseCase(
                    world, split, 3 * world.params.width // 4, world.params.height // 2
                )
                used += len(case.experiment)
                if used > MAX_COURSE_BYTES:
                    raise ValueError("The starts exceed the 64 MiB course limit.")
                additions.append((case, Path(name).name))
            for case, title in additions:
                self._append(case, title)
            self._estimate()
        except _ERRORS as error:
            self.message.setText(str(error))

    def _apply(self) -> None:
        try:
            self.course = FlowCourse(
                tuple(row.capture() for row in self.rows),
                steps=self.steps.value(),
                interaction=self.edge.currentIndex(),
                objective=self.objective.currentText(),
                means=_numbers(self.means.text()),
                widths=_numbers(self.widths.text()),
            )
        except _ERRORS as error:
            self.message.setText(str(error))
            return
        self.accept()
