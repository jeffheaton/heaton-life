"""Channel display and ordered interaction editing for Classic and Expanded Lenia."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from heaton_life.lenia import LeniaInteraction, LeniaParams, LeniaRule


class NetworkPanel(QWidget):
    """Tabs select the paint target in either display mode. Scales are display-only."""

    view = pyqtSignal(int, bool, object)

    def __init__(self) -> None:
        super().__init__()
        self.params: LeniaParams | None = None
        self.scales: list[float] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.edit = QPushButton("Kernels and channels…")
        self.summary = QLabel()
        self.tabs = QTabBar()
        self.tabs.setToolTip("Choose a channel to paint. Turn off Composite to view it alone.")
        self.color = QCheckBox("Composite")
        self.scale = QDoubleSpinBox()
        self.scale.setDecimals(3)
        self.scale.setRange(0.001, 1000)
        self.scale.setSingleStep(0.1)
        self.scale.setPrefix("Max ")
        self.scale.setToolTip("Display maximum for the selected channel")
        layout.addWidget(self.edit)
        layout.addWidget(self.summary)
        layout.addWidget(self.tabs)
        row = QHBoxLayout()
        row.addWidget(self.color)
        row.addWidget(self.scale)
        layout.addLayout(row)
        self.tabs.currentChanged.connect(self._select)
        self.color.toggled.connect(self._update)
        self.scale.valueChanged.connect(self._update)

    def sync(self, params: LeniaParams, *, reset: bool = False) -> None:
        self.params = params
        n = params.channels
        self.summary.setText(
            f"{n} channel{'s' if n > 1 else ''}  ·  {len(params.edges)} kernel{'s' if len(params.edges) != 1 else ''}"
        )
        self.summary.setVisible(bool(params.edges))
        for widget in (self.tabs, self.color, self.scale):
            widget.setVisible(n > 1)
        if not reset and n == len(self.scales):
            return
        self.scales = [1.0] * n
        self.tabs.blockSignals(True)
        self.color.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        for c in range(n):
            self.tabs.addTab(str(c))
        self.tabs.blockSignals(False)
        self.color.setChecked(True)
        self.color.blockSignals(False)
        self.scale.blockSignals(True)
        self.scale.setValue(1)
        self.scale.blockSignals(False)

    def _select(self, index: int) -> None:
        if 0 <= index < len(self.scales):
            self.scale.blockSignals(True)
            self.scale.setValue(self.scales[index])
            self.scale.blockSignals(False)
            self._update()

    def _update(self) -> None:
        channel = self.tabs.currentIndex()
        if 0 <= channel < len(self.scales):
            self.scales[channel] = self.scale.value()
            self.view.emit(channel, self.color.isChecked(), tuple(self.scales))


class NetworkDialog(QDialog):
    """Validate the entire grid without touching the live worker until Apply."""

    def __init__(self, params: LeniaParams, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Lenia  ·  Kernels and channels")
        self.resize(920, 600)
        self.params = params
        original = LeniaRule.from_params(params)
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        self.radius = QLineEdit(str(params.radius))
        self.dt = QLineEdit(str(params.dt))
        self.growth = QComboBox()
        self.growth.addItems(["Polynomial", "Gaussian", "Step"])
        self.growth.setCurrentIndex(params.growth_id - 1)
        for name, widget in (
            ("Radius", self.radius),
            ("Time step", self.dt),
            ("Growth", self.growth),
        ):
            header.addWidget(QLabel(name))
            header.addWidget(widget)
        layout.addLayout(header)
        n = params.channels
        self.matrix = QTableWidget(n, n)
        labels = [str(i) for i in range(n)]
        self.matrix.setHorizontalHeaderLabels(labels)
        self.matrix.setVerticalHeaderLabels(labels)
        for header_view in (self.matrix.horizontalHeader(), self.matrix.verticalHeader()):
            assert header_view is not None
            header_view.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.matrix.setFixedHeight(34 + 30 * n)
        self.matrix.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.matrix.cellClicked.connect(self._show_pair)
        layout.addWidget(
            QLabel(
                "Kernel count by source (row) and destination (column)   ·   Select a pair to find its kernels"
            )
        )
        layout.addWidget(self.matrix)
        self.grid = QTableWidget(0, 8)
        self.grid.setHorizontalHeaderLabels(
            ["From", "To", "Profile", "Radius ×", "Strength", "Mean", "Width", "Rings"]
        )
        for i, w in enumerate((70, 70, 150, 95, 100, 100, 100)):
            self.grid.setColumnWidth(i, w)
        columns = self.grid.horizontalHeader()
        assert columns is not None
        columns.setStretchLastSection(True)
        self.grid.setMinimumHeight(124)
        layout.addWidget(self.grid)
        for edge in original.interactions:
            self._append(edge)
        self.grid.selectRow(0)
        row = QHBoxLayout()
        for label, action in (("Duplicate kernel", self._duplicate), ("Remove", self._remove)):
            button = QPushButton(label)
            button.clicked.connect(action)
            row.addWidget(button)
        row.addStretch()
        self.memory = QLabel()
        row.addWidget(self.memory)
        layout.addLayout(row)
        self.feedback = QLabel()
        self.feedback.setWordWrap(True)
        self.feedback.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.feedback)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        apply = buttons.button(QDialogButtonBox.StandardButton.Ok)
        assert apply is not None
        apply.setText("Apply network")
        buttons.accepted.connect(self._apply)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.grid.cellChanged.connect(self._refresh)
        self.radius.textChanged.connect(self._refresh)
        self.dt.textChanged.connect(self._refresh)
        self.growth.currentIndexChanged.connect(self._refresh)
        self._refresh()

    def _append(self, edge: LeniaInteraction) -> None:
        i = self.grid.rowCount()
        self.grid.blockSignals(True)
        self.grid.insertRow(i)
        labels = [str(c) for c in range(self.params.channels)]
        profiles = ["Polynomial", "Exponential", "Step", "Staircase"]
        for j, index in enumerate((edge.source, edge.destination, edge.kernel_id - 1)):
            field = QComboBox()
            field.addItems(labels if j < 2 else profiles)
            field.setCurrentIndex(index)
            self.grid.setCellWidget(i, j, field)
            field.currentIndexChanged.connect(self._refresh)
        for j, value in enumerate(
            (edge.radius_scale, edge.strength, edge.mu, edge.sigma, edge.weight_text), 3
        ):
            self.grid.setItem(i, j, QTableWidgetItem(str(value)))
        self.grid.blockSignals(False)

    def _index(self, i: int, j: int) -> int:
        widget = self.grid.cellWidget(i, j)
        assert isinstance(widget, QComboBox)
        return widget.currentIndex()

    def _edge(self, i: int) -> LeniaInteraction:
        fields = []
        for j in range(3, 8):
            item = self.grid.item(i, j)
            assert item is not None
            fields.append(item.text())
        r, h, m, s, b = fields
        try:
            return LeniaInteraction(
                source=self._index(i, 0),
                destination=self._index(i, 1),
                kernel_id=self._index(i, 2) + 1,
                growth_id=self.growth.currentIndex() + 1,
                radius_scale=float(r),
                strength=float(h),
                mu=float(m),
                sigma=float(s),
                weights=LeniaRule.parse_weights(b),
                ring_text=b,
            )
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Kernel {i} · {exc}") from exc

    def _duplicate(self) -> None:
        if self.grid.rowCount() >= 64:
            self.feedback.setText("A network can contain up to 64 kernels.")
            return
        try:
            self._append(self._edge(max(0, self.grid.currentRow())))
        except ValueError as exc:
            self.feedback.setText(str(exc))
            return
        self.grid.selectRow(self.grid.rowCount() - 1)
        self._refresh()

    def _remove(self) -> None:
        if self.grid.rowCount() > 1:
            self.grid.removeRow(self.grid.currentRow())
            self._refresh()

    def _show_pair(self, source: int, destination: int) -> None:
        matches = [
            i
            for i in range(self.grid.rowCount())
            if (self._index(i, 0), self._index(i, 1)) == (source, destination)
        ]
        if matches:
            self.grid.selectRow(
                next((i for i in matches if i > self.grid.currentRow()), matches[0])
            )

    def _read(self) -> LeniaRule:
        dt = float(self.dt.text())
        edges = [self._edge(i) for i in range(self.grid.rowCount())]
        rule = LeniaRule.network(
            int(self.radius.text()),
            dt,
            self.params.channels,
            edges,
            time_steps=self.params.time_steps if dt == self.params.dt else None,
        )
        rule.to_params(size=(self.params.width, self.params.height))
        return rule

    def _refresh(self) -> None:
        n = self.params.channels
        self.grid.setVerticalHeaderLabels([str(i) for i in range(self.grid.rowCount())])
        counts = [[0] * n for _ in range(n)]
        for i in range(self.grid.rowCount()):
            counts[self._index(i, 0)][self._index(i, 1)] += 1
        for i, row in enumerate(counts):
            for j, count in enumerate(row):
                item = QTableWidgetItem(str(count) if count else "–")
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.matrix.setItem(i, j, item)
        try:
            rule = self._read()
        except (ValueError, TypeError, OverflowError) as exc:
            self.memory.clear()
            self.feedback.setText(str(exc))
            return
        self.feedback.setText(
            "All kernels read the previous frame. A channel without positive input holds its values."
        )
        size = self.params.width, self.params.height
        self.memory.setText(
            f"{size[0]} × {size[1]}   ·   Estimated memory {rule.estimate_bytes(size) / 2**20:.1f} MiB"
        )

    def _apply(self) -> None:
        try:
            self.rule = self._read()
        except (ValueError, TypeError, OverflowError) as exc:
            self.feedback.setText(str(exc))
            return
        self.accept()
