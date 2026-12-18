"""Auto-generated parameter form: one widget per FieldSpec, no per-family code.

A label sits beside its field, right-aligned against it. A field whose text is long (a
file, or a text field whose default is longer than WIDE_TEXT_CHARS) takes a row of its
own under its label, the form's full width, and is at least wide enough to show that
default. A text field too narrow for its value shows the start of it (a file: the end,
its name) and the whole of it as a tooltip.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QPalette, QStandardItemModel
from PyQt6.QtWidgets import (
    QAbstractScrollArea,
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from heaton_life.lenia import LeniaRule
from heaton_life.playground.model import FieldSpec

DEBOUNCE_MS = 150
_ERROR_STYLE = "border: 1px solid #cc4444;"
WIDE_TEXT_CHARS = 16  # a text field whose default is longer takes the form's full width
FILE_FIELD_CHARS = 24  # a file field is at least this many average characters wide
LABEL_GAP = 4  # between a full-width control and the label above it


def scroll_bar_width(area: QAbstractScrollArea) -> int:
    """The width a vertical scroll bar takes from what the area shows: none where the
    platform draws it over the contents (macOS, unless set to always show them)."""
    bar, style = area.verticalScrollBar(), area.style()
    if bar is None or style is None:
        return 0
    if style.styleHint(QStyle.StyleHint.SH_ScrollBar_Transient, None, bar):
        return 0
    return bar.sizeHint().width()


def labeled_above(label: str, widget: QWidget) -> QWidget:
    """A control under its label, close enough to read as one: a full-width row."""
    block = QWidget()
    box = QVBoxLayout(block)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(LABEL_GAP)
    box.addWidget(QLabel(label))
    box.addWidget(widget)
    return block


class TextField(QLineEdit):
    """A line edit that shows the whole of a value too long for it as a tooltip."""

    def text_width(self, text: str) -> int:
        """The width this field needs to show ``text`` whole."""
        metrics = self.fontMetrics()
        chrome = self.minimumSizeHint().width() - metrics.maxWidth()  # frame and margins
        return metrics.horizontalAdvance(text) + chrome + 2  # and the cursor

    def event(self, event: QEvent | None) -> bool:
        if event is not None and event.type() == QEvent.Type.ToolTip:
            self.setToolTip(self.text() if self.text_width(self.text()) > self.width() else "")
        return super().event(event)


class FormScrollArea(QScrollArea):
    """Scrolls a form down, never sideways: it is never narrower than the form needs. A
    floor (``set_floor``) keeps it one width across forms that need less."""

    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._floor = 0

    def set_floor(self, width: int) -> None:
        self._floor = width
        self.fit_width()

    def fit_width(self) -> None:
        """Take the form's minimum width as this area's own (a scroll area doesn't ask
        for it, and would clip the form instead)."""
        form = self.widget()
        if form is None:
            return
        needed = max(self._floor, form.minimumSizeHint().width())
        self.setMinimumWidth(needed + scroll_bar_width(self) + 2 * self.frameWidth())

    def event(self, event: QEvent | None) -> bool:
        if event is not None and event.type() == QEvent.Type.LayoutRequest:
            self.fit_width()  # the form's layout changed: a new form, or one just shown
        return super().event(event)


class ParamForm(QWidget):
    edit_started = pyqtSignal()
    edited = pyqtSignal(dict)  # current values, debounced
    invalid = pyqtSignal(str)

    def __init__(self, specs: list[FieldSpec], values: dict[str, Any]) -> None:
        super().__init__()
        self._specs = specs
        self._by_name = {spec.name: spec for spec in specs}
        self._period: QLineEdit | None = None
        self._use_period = False
        self._widgets: dict[str, QWidget] = {}
        self._file_fields = {spec.name for spec in specs if spec.role == "file"}
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(DEBOUNCE_MS)
        self._debounce.timeout.connect(self._emit)

        layout = QFormLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)  # the panel's margins are the form's
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        for spec in specs:
            widget = self._make_widget(spec, values.get(spec.name, spec.default))
            self._widgets[spec.name] = widget
            if spec.role == "readonly":
                self._make_read_only(widget)
            field = widget
            if spec.role in ("seed", "seed32"):
                dice = QPushButton("🎲")
                dice.setToolTip("Randomize seed")
                # Small, so the row is no taller than the others and the seed keeps its room.
                dice.setAttribute(Qt.WidgetAttribute.WA_MacSmallSize)
                dice.setFixedWidth(dice.sizeHint().height() * 3 // 2)
                dice.clicked.connect(self._randomize_seed(spec.name, spec.maximum))
                field = self._with_button(widget, dice)
                self._seed_button = dice
            elif spec.role == "file":
                browse = QPushButton("Browse…")
                browse.setToolTip("Choose a file")
                browse.clicked.connect(self._browse_file(spec))
                field = self._with_button(widget, browse)
            if spec.role == "interval":
                assert isinstance(widget, QLineEdit)
                self._period = TextField()
                self._period.setObjectName("timeSteps")
                layout.addRow("Steps T", self._period)
                widget.textEdited.connect(self._interval_edited)
                self._period.textEdited.connect(self._period_edited)
            if self._is_wide(spec):
                layout.addRow(labeled_above(spec.label, field))
            else:
                layout.addRow(spec.label, field)
        if self._period is not None:
            self.set_values(values)

    def _period_edited(self, text: str) -> None:
        self._use_period = True
        widget = self._widgets["dt"]
        assert isinstance(widget, QLineEdit)
        widget.setText(self._reciprocal(text))
        self._touch()

    def _interval_edited(self, text: str) -> None:
        self._use_period = False
        assert self._period is not None
        self._period.setText(self._reciprocal(text))

    @staticmethod
    def _reciprocal(text: str) -> str:
        try:
            value = float(text)
        except ValueError:
            return ""
        if not math.isfinite(value) or value <= 0:
            return ""
        return str(1 / value)

    # -- construction -------------------------------------------------------------------

    def _make_widget(self, spec: FieldSpec, value: Any) -> QWidget:
        if spec.kind == "function":
            combo = QComboBox()
            for code, label in enumerate(spec.choices, 1):
                combo.addItem(f"{code} · {label}", code)
            combo.setCurrentIndex(int(value) - 1)
            combo.currentIndexChanged.connect(self._touch)
            return combo
        if spec.kind == "choice":
            combo = QComboBox()
            combo.addItems(list(spec.choices))
            if spec.role == "start":
                combo.addItem("Native cells")
                model = combo.model()
                assert isinstance(model, QStandardItemModel)
                native = model.item(2)
                assert native is not None
                native.setEnabled(False)
            combo.setCurrentText(str(value))
            if spec.role == "start":
                combo.currentIndexChanged.connect(self._start_changed)
            combo.currentTextChanged.connect(self._touch)
            return combo
        if spec.kind == "bool":
            check = QCheckBox()
            check.setChecked(bool(value))
            check.toggled.connect(self._touch)
            return check
        if spec.kind == "int" and spec.role != "seed32":
            spin = QSpinBox()
            spin.setRange(int(spec.minimum), int(min(spec.maximum, 2_147_483_647)))
            spin.setValue(int(value))
            spin.valueChanged.connect(self._touch)
            return spin
        if spec.kind == "float":
            dspin = QDoubleSpinBox()
            dspin.setRange(spec.minimum, spec.maximum)
            dspin.setSingleStep(spec.step)
            dspin.setDecimals(spec.decimals)
            dspin.setValue(float(value))
            dspin.valueChanged.connect(self._touch)
            return dspin
        if spec.kind == "weights":
            value = LeniaRule(weights=tuple(value)).weight_text
        edit = TextField(str(value))
        if spec.kind == "weights":
            edit.setMaxLength(4 * 1024 * 1024)
            edit.setPlaceholderText("1, 0, 1/2")
        if spec.role == "file":
            # A path longer than the row shows its end, the file's name.
            edit.setMinimumWidth(edit.fontMetrics().averageCharWidth() * FILE_FIELD_CHARS)
        else:
            edit.setCursorPosition(0)
            if self._is_wide(spec):
                edit.setMinimumWidth(edit.text_width(str(spec.default)))
        edit.textEdited.connect(self._edited(spec))
        return edit

    @staticmethod
    def _is_wide(spec: FieldSpec) -> bool:
        """Whether the field takes a row of its own, under its label."""
        long_text = spec.kind == "str" and len(str(spec.default)) > WIDE_TEXT_CHARS
        return spec.role == "file" or long_text or spec.kind == "weights"

    @staticmethod
    def _with_button(widget: QWidget, button: QPushButton) -> QWidget:
        """The field with its button to the right, as one row."""
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(widget, 1)
        box.addWidget(button)
        return row

    @staticmethod
    def _make_read_only(widget: QWidget) -> None:
        """A "readonly" field shows what the playground sets; it can be read and copied.
        Its text is dimmed, so it doesn't look like something to type into."""
        if isinstance(widget, QAbstractSpinBox):
            widget.setReadOnly(True)
            widget.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        elif isinstance(widget, QLineEdit):
            widget.setReadOnly(True)
        else:
            widget.setEnabled(False)
            return
        palette = widget.palette()
        dimmed = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text)
        palette.setColor(QPalette.ColorRole.Text, dimmed)
        widget.setPalette(palette)

    def _randomize_seed(self, name: str, maximum: float) -> Callable[[], None]:
        def apply() -> None:
            widget = self._widgets[name]
            if isinstance(widget, QLineEdit):
                widget.setText(str(random.randrange(int(maximum) + 1)))
                self._touch()
                return
            assert isinstance(widget, QSpinBox)
            widget.setValue(random.randrange(int(min(maximum, 2_147_483_647)) + 1))

        return apply

    def _browse_file(self, spec: FieldSpec) -> Callable[[], None]:
        edited = self._edited(spec)

        def browse() -> None:
            widget = self._widgets[spec.name]
            assert isinstance(widget, QLineEdit)
            current = Path(widget.text()).expanduser()
            start = str(current.parent) if current.is_absolute() else ""
            path, _ = QFileDialog.getOpenFileName(
                self, f"Choose {spec.label.lower()}", start, spec.file_filter
            )
            if path:
                widget.setText(path)
                edited()

        return browse

    def _edited(self, spec: FieldSpec) -> Callable[..., None]:
        """What an edit of the field by the user does: sets the fields it selects
        (FieldSpec.selects), then the debounced ``edited``."""
        if not spec.selects:
            return self._touch

        def edited(*_args: object) -> None:
            self.set_values(dict(spec.selects))
            self._touch()

        return edited

    # -- values -------------------------------------------------------------------------

    def _start_changed(self, index: int) -> None:
        # A native start lives outside parameter JSON. Only explicit loads may select it.
        self._seed_button.setEnabled(index != 2)
        for name in ("width", "height", "seed", "blobs", "density"):
            if name in self._widgets:
                self._widgets[name].setEnabled(index != 2)

    def values(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for spec in self._specs:
            widget = self._widgets[spec.name]
            if isinstance(widget, QComboBox):
                if spec.kind == "function":
                    out[spec.name] = widget.currentData()
                elif spec.role == "start" and widget.currentIndex() == 2:
                    out[spec.name] = "array"
                else:
                    out[spec.name] = widget.currentText()
            elif isinstance(widget, QCheckBox):
                out[spec.name] = widget.isChecked()
            elif isinstance(widget, QSpinBox):
                out[spec.name] = widget.value()
            elif isinstance(widget, QDoubleSpinBox):
                out[spec.name] = round(widget.value(), 6)
            elif isinstance(widget, QLineEdit):
                text = widget.text()
                if spec.role == "seed32":
                    if (
                        not text.isascii()
                        or not text.isdecimal()
                        or len(text) > 10
                        or int(text) > spec.maximum
                    ):
                        self.mark_error(spec.name)
                        raise ValueError("Enter a seed between 0 and 4294967295.")
                    out[spec.name] = int(text)
                elif spec.kind == "weights":
                    try:
                        out[spec.name] = LeniaRule.parse_weights(text)
                    except ValueError:
                        self.mark_error(spec.name)
                        raise
                    out["ring_text"] = text
                elif spec.kind == "precise":
                    try:
                        value = float(text)
                        if not math.isfinite(value) or (spec.name != "mu" and value <= 0):
                            raise ValueError
                    except ValueError:
                        self.mark_error(spec.name)
                        raise ValueError(f"Enter a valid {spec.label}.") from None
                    out[spec.name] = value
                    if spec.role == "interval" and self._use_period:
                        assert self._period is not None
                        out["time_steps"] = float(self._period.text())
                else:
                    out[spec.name] = text
        return out

    def set_values(self, values: dict[str, Any]) -> None:
        """Programmatic update (presets) without triggering edits."""
        if self._period is not None:
            self._debounce.stop()
        if self._period is not None and "dt" in values:
            self._use_period = values.get("time_steps") is not None
            self._period.setText(
                str(values["time_steps"])
                if self._use_period
                else self._reciprocal(str(values["dt"]))
            )
        for name, value in values.items():
            widget = self._widgets.get(name)
            if widget is None:
                continue
            widget.blockSignals(True)
            try:
                if isinstance(widget, QComboBox):
                    spec = self._by_name[name]
                    if spec.kind == "function":
                        widget.setCurrentIndex(int(value) - 1)
                    elif spec.role == "start":
                        if value == "array":
                            widget.setCurrentIndex(2)
                        else:
                            widget.setCurrentText(str(value))
                        self._start_changed(widget.currentIndex())
                    else:
                        widget.setCurrentText(str(value))
                elif isinstance(widget, QCheckBox):
                    widget.setChecked(bool(value))
                elif isinstance(widget, QSpinBox):
                    widget.setValue(int(value))
                elif isinstance(widget, QDoubleSpinBox):
                    widget.setValue(float(value))
                elif isinstance(widget, QLineEdit):
                    if self._by_name[name].kind == "weights":
                        value = (
                            values.get("ring_text") or LeniaRule(weights=tuple(value)).weight_text
                        )
                    widget.setText(str(value))
                    if name not in self._file_fields and not widget.hasFocus():
                        widget.setCursorPosition(0)  # too long for the field: its start
            finally:
                widget.blockSignals(False)

    # -- error highlighting ---------------------------------------------------------------

    def mark_error(self, name: str) -> None:
        widget = self._widgets.get(name)
        if widget is not None:
            widget.setStyleSheet(_ERROR_STYLE)

    def clear_errors(self) -> None:
        for widget in self._widgets.values():
            widget.setStyleSheet("")

    # -- internals ------------------------------------------------------------------------

    def _touch(self, *_args: object) -> None:
        self.edit_started.emit()
        self._debounce.start()

    def cancel_pending(self) -> None:
        """Discard any delayed edit before replacing the world or restoring a frame."""
        self._debounce.stop()

    def flush(self) -> None:
        """Finish a pending edit before a step, reset or save command."""
        if self._debounce.isActive():
            self._debounce.stop()
            self._emit()

    def _emit(self) -> None:
        try:
            self.edited.emit(self.values())
        except ValueError as exc:
            self.invalid.emit(str(exc))
