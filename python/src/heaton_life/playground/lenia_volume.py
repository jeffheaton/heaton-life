"""A 3D Classic workspace with linked slices. The underlying 2D world stays paused."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PyQt6.QtCore import QIODevice, QRectF, QSaveFile, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPaintEvent, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from heaton_life.lenia import (
    MAX_EXPERIMENT_BYTES,
    LeniaVolume,
    LeniaVolumeCatalog,
    read_lenia_volume,
    read_volume_specimen,
    write_lenia_volume,
    write_volume_specimen,
)
from heaton_life.playground.lenia_discovery import DiscoveryDialog
from heaton_life.render import apply_colormap

_XYZ = tuple[int, int, int]
_PLANES = {"XY": (0, 1, 2), "XZ": (0, 2, 1), "YZ": (1, 2, 0)}
# Reserve separate headroom for display, undo snapshots and opening a replacement.
_WORKSPACE = 192 << 20
_HISTORY = 64 << 20
_ERRORS = (OSError, ValueError, TypeError, OverflowError, MemoryError)


class _Plane(QWidget):
    """Draw a plane without changing the aspect ratio of rectangular voxels."""

    picked = pyqtSignal(str, int, int)

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(178, 155)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.image = QImage()
        self.plane = "XY"
        self.position: _XYZ = (0, 0, 0)
        self.anchor: _XYZ | None = None
        self.mode = ""

    def display(
        self,
        world: LeniaVolume,
        plane: str,
        pos: _XYZ,
        anchor: _XYZ | None,
        *,
        mode: str = "",
    ) -> None:
        self.plane, self.position, self.anchor, self.mode = plane, pos, anchor, mode
        index = pos[_PLANES[plane][2]]
        if mode == "Volume":
            values = world.render_volume(plane)
        elif mode == "Maximum":
            values = world.projection(plane)
        else:
            values = world.slice(plane, index)
        rgb = apply_colormap(values, "ice")
        h, w = values.shape
        self.image = QImage(rgb.tobytes(), w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        self.update()

    def _area(self) -> QRectF:
        width, height = self.image.width(), self.image.height()
        scale = min((self.width() - 16) / width, (self.height() - 36) / height)
        w, h = width * scale, height * scale
        return QRectF((self.width() - w) / 2, (self.height() + 20 - h) / 2, w, h)

    def mousePressEvent(self, event: QMouseEvent | None) -> None:
        if not event or self.image.isNull() or not self._area().contains(event.position()):
            return
        area = self._area()
        x = int((event.position().x() - area.left()) * self.image.width() / area.width())
        y = int((event.position().y() - area.top()) * self.image.height() / area.height())
        self.picked.emit(
            self.plane, min(x, self.image.width() - 1), min(y, self.image.height() - 1)
        )

    def paintEvent(self, event: QPaintEvent | None) -> None:
        if self.image.isNull():
            return
        area = self._area()
        a, b, c = _PLANES[self.plane]
        dx, dy = area.width() / self.image.width(), area.height() / self.image.height()
        left, top = area.left(), area.top()
        u, v = self.position[a], self.position[b]
        x, y = left + (u + 0.5) * dx, top + (v + 0.5) * dy
        with QPainter(self) as p:
            p.fillRect(self.rect(), QColor("#101923"))
            p.drawImage(area, self.image)
            p.setPen(QColor("#dceafa"))
            label = self.mode or f"{'XYZ'[c]} = {self.position[c]}"
            p.drawText(10, 19, f"{self.plane}    {label}")
            p.setPen(QPen(QColor(102, 219, 238, 170), 1))
            p.drawLine(int(x), int(top), int(x), int(area.bottom()))
            p.drawLine(int(left), int(y), int(area.right()), int(y))
            if self.anchor is not None:
                i, j = self.anchor[a], self.anchor[b]
                p.setPen(QPen(QColor("#ffbe55"), 2))
                p.drawRect(
                    QRectF(
                        left + min(i, u) * dx,
                        top + min(j, v) * dy,
                        (abs(i - u) + 1) * dx,
                        (abs(j - v) + 1) * dy,
                    )
                )


class VolumeDialog(QDialog):
    """Independent volumetric experiment. One in-flight preview owns its FFT scratch."""

    def __init__(
        self, parent: QWidget | None = None, *, initial: LeniaVolume | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("3D Classic Lenia")
        self.resize(1024, 760)
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lenia-volume")
        self._future: Future[NDArray[np.float64]] | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._poll)
        self.finished.connect(self._finish)
        self._undo: list[bytes] = []
        self._redo: list[bytes] = []
        self._anchor: _XYZ | None = None
        self._locked: list[QWidget] = []
        self._catalog = LeniaVolumeCatalog.builtin()
        layout = QVBoxLayout(self)
        files = QHBoxLayout()
        layout.addLayout(files)
        self.catalog = QComboBox()
        for item in self._catalog.entries:
            self.catalog.addItem(f"{item.name or item.code or 'Unnamed'} · {item.id}")
        self.catalog.setMinimumContentsLength(16)
        self.catalog.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        files.addWidget(self.catalog, 1)
        self.dimensions = tuple(QSpinBox() for _ in range(3))
        for spin, name in zip(self.dimensions, ("Width", "Height", "Depth"), strict=True):
            spin.setRange(1, 4096)
            spin.setValue(64)
            spin.setPrefix(name[0] + " ")
            spin.setToolTip(f"{name} for the next catalog or JSON world")
            spin.setAccessibleName(name)
            files.addWidget(spin)
        self.load = self._button(files, "Load", self._load)
        self._button(files, "Open…", self._open)
        self._button(files, "Save…", self._save)
        self._button(files, "Export JSON…", lambda: self._save(export=True))
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.info)

        viewers = QGridLayout()
        layout.addLayout(viewers, 1)
        self.planes = tuple(_Plane() for _ in range(4))
        for i, view in enumerate(self.planes):
            view.picked.connect(self._pick)
            viewers.addWidget(view, *divmod(i, 2))
        linked = QHBoxLayout()
        layout.addLayout(linked)
        self.probe = tuple(QSpinBox() for _ in range(3))
        for axis, spin in zip("XYZ", self.probe, strict=True):
            spin.setPrefix(f"{axis}  ")
            spin.setAccessibleName(f"Probe {axis}")
            spin.valueChanged.connect(self._refresh)
            linked.addWidget(spin)
        self.voxel = QLabel()
        linked.addWidget(self.voxel, 1)
        self.projection = QComboBox()
        self.projection.addItems(list(_PLANES))
        self.projection.currentTextChanged.connect(self._refresh)
        self.mode = QComboBox()
        self.mode.addItems(["Maximum", "Volume"])
        self.mode.setAccessibleName("Projection method")
        self.projection.setAccessibleName("Projection plane")
        self.mode.currentTextChanged.connect(self._refresh)
        linked.addWidget(self.mode)
        linked.addWidget(self.projection)

        edits = QHBoxLayout()
        layout.addLayout(edits)
        self.corner = self._button(edits, "Mark corner", self._mark)
        self.value = QDoubleSpinBox()
        self.value.setRange(0, 1)
        self.value.setSingleStep(0.05)
        self.value.setValue(1)
        self.value.setAccessibleName("Fill density")
        edits.addWidget(self.value)
        self.fill = self._button(
            edits,
            "Fill",
            lambda: self._edit(lambda: self.world.fill(*self.selection, self.value.value())),
        )
        self._button(
            edits, "Clear", lambda: self._edit(lambda: self.world.fill(*self.selection, 0))
        )
        self.copy = self._button(edits, "Copy 3D", self._copy)
        self.paste = self._button(edits, "Paste here", self._paste)
        self.undo = self._button(edits, "Undo", lambda: self._restore(self._undo, self._redo))
        self.redo = self._button(edits, "Redo", lambda: self._restore(self._redo, self._undo))
        transport = QHBoxLayout()
        layout.addLayout(transport)
        self.play = QPushButton("Play")
        self.play.setCheckable(True)
        self.play.toggled.connect(self._toggle)
        transport.addWidget(self.play)
        self.step = self._button(transport, "Step", self._advance)
        self._button(transport, "Set start", lambda: self._edit(self.world.set_start))
        self._button(transport, "Reset", lambda: self._edit(self.world.reset))
        self.opened_planar: bytes | None = None
        self.discover = self._button(transport, "Discover from here…", self._discover)
        self.clock = QLabel()
        transport.addWidget(self.clock, 1)
        done = QPushButton("Done")
        done.clicked.connect(self.accept)
        transport.addWidget(done)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        if initial is None:
            self._load()
        else:
            self._replace(initial)

    def _discover(self) -> None:
        if self._future is not None:
            return
        self.play.setChecked(False)
        try:
            dialog = DiscoveryDialog(write_lenia_volume(self.world), self)
        except _ERRORS as exc:
            self.status.setText(str(exc))
            return
        dialog.exec()
        if dialog.opened_volume is not None:
            self._replace(dialog.opened_volume)
        elif dialog.opened is not None:
            self.opened_planar = dialog.opened
            self.accept()
        dialog.deleteLater()

    def _button(self, row: QHBoxLayout, text: str, action: Callable[[], None]) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(action)
        row.addWidget(button)
        self._locked.append(button)
        return button

    @property
    def position(self) -> _XYZ:
        return self.probe[0].value(), self.probe[1].value(), self.probe[2].value()

    @property
    def selection(self) -> tuple[_XYZ, _XYZ]:
        return self._anchor or self.position, self.position

    @property
    def _size(self) -> _XYZ:
        return self.dimensions[0].value(), self.dimensions[1].value(), self.dimensions[2].value()

    def _pick(self, plane: str, x: int, y: int) -> None:
        a, b, _ = _PLANES[plane]
        self.probe[a].setValue(x)
        self.probe[b].setValue(y)

    def _mark(self) -> None:
        self._anchor = None if self._anchor else self.position
        self.corner.setText("Mark corner" if self._anchor is None else "Unmark")
        self.status.setText(
            "Move the probe to the opposite corner." if self._anchor else "Selection cleared."
        )
        self._refresh()

    def _refresh(self) -> None:
        pos = self.position
        for name, pane in zip(_PLANES, self.planes[:3], strict=True):
            pane.display(self.world, name, pos, self._anchor)
        self.planes[3].display(
            self.world,
            self.projection.currentText(),
            pos,
            self._anchor,
            mode=self.mode.currentText(),
        )
        size = " × ".join(str(abs(i - j) + 1) for i, j in zip(*self.selection, strict=True))
        self.voxel.setText(f"Density {self.world.state[pos[::-1]]:.6f}   ·   Box {size}")
        self.clock.setText(
            f"Generation {self.world.generation:,}   ·   Reset {self.world.start_generation:,}"
        )
        ready = self._future is None
        for control in self._locked:
            control.setEnabled(ready)
        self.undo.setEnabled(ready and bool(self._undo))
        self.redo.setEnabled(ready and bool(self._redo))
        self.play.setEnabled(ready or self.play.isChecked())

    def _replace(self, world: LeniaVolume) -> None:
        self.world = world
        self._anchor = None
        self.corner.setText("Mark corner")
        self._undo.clear()
        self._redo.clear()
        for spin, n in zip(self.probe, world.size, strict=True):
            spin.blockSignals(True)
            spin.setRange(0, n - 1)
            spin.setValue(n // 2)
            spin.blockSignals(False)
        r = world.rule
        dimensions = " × ".join(map(str, world.size))
        self.info.setText(
            f"{world.source_id or 'Imported volume'}   ·   {dimensions}   ·   R {r.radius}   ·   μ {r.mu:g}   ·   σ {r.sigma:g}   ·   dt {r.dt:g}   ·   Rings {r.weight_text}"
        )
        self.status.setText(
            "Click a plane to move the linked probe. Mark a corner and move the probe to select a box. Save before closing or loading another world."
        )
        self._refresh()

    def _load(self) -> None:
        try:
            item = self._catalog.entries[self.catalog.currentIndex()]
            self._replace(item.create_world(self._size, memory_bytes=_WORKSPACE))
        except _ERRORS as exc:
            self.status.setText(str(exc))

    def _remember(self, raw: bytes) -> None:
        self._undo.append(raw)
        self._redo.clear()
        while len(self._undo) > 32 or sum(map(len, self._undo)) > _HISTORY:
            self._undo.pop(0)

    def _edit(self, operation: Callable[[], None]) -> None:
        raw = write_lenia_volume(self.world)
        operation()
        self._remember(raw)
        self._refresh()

    def _restore(self, stack: list[bytes], other: list[bytes]) -> None:
        restored = read_lenia_volume(stack[-1], memory_bytes=_WORKSPACE)
        other.append(write_lenia_volume(self.world))
        stack.pop()
        self.world = restored
        self._refresh()

    def _toggle(self, playing: bool) -> None:
        self.play.setText("Pause" if playing else "Play")
        if playing:
            self._advance()
        else:
            self._refresh()

    def _advance(self) -> None:
        if self.world.generation == 2_147_483_647:
            self.play.setChecked(False)
            self.status.setText("Generation limit reached.")
            return
        self._remember(write_lenia_volume(self.world))
        self._queue()

    def _queue(self) -> None:
        self._future = self._pool.submit(self.world.preview_step)
        self._timer.start()
        self._refresh()

    def _poll(self) -> None:
        if self._future is None or not self._future.done():
            return
        future, self._future = self._future, None
        self._timer.stop()
        try:
            self.world.set_state(future.result(), self.world.generation + 1)
        except _ERRORS as exc:
            self.play.setChecked(False)
            self.status.setText(str(exc))
        if self.world.generation == 2_147_483_647:
            self.play.setChecked(False)
            self.status.setText("Generation limit reached.")
        if self.play.isChecked():
            self._queue()
        else:
            self._refresh()

    def _finish(self) -> None:
        self._timer.stop()
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._future = None

    def _copy(self) -> None:
        try:
            text = write_volume_specimen(self.world, selection=self.selection)
            clipboard = QApplication.clipboard()
            if clipboard is not None:
                clipboard.setText(text)
                self.status.setText(
                    "Copied 3D Chan JSON at 8-bit precision. Move the probe to the new minimum corner."
                )
        except _ERRORS as exc:
            self.status.setText(str(exc))

    def _paste(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return
        try:
            item = read_volume_specimen(clipboard.text())
            cells = item.decode().astype(np.float64) / 255
            self._edit(lambda: self.world.paste(cells, self.position))
            self.status.setText(
                "Pasted 3D cells from a different rule. The current rule stays active."
                if item.rule != self.world.rule
                else "Pasted 3D cells at the probe."
            )
        except _ERRORS as exc:
            self.status.setText(str(exc))

    def _open(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open 3D world", "", "3D Lenia (*.hlenia *.json)"
        )
        if not path:
            return
        try:
            native = path.lower().endswith(".hlenia")
            limit = MAX_EXPERIMENT_BYTES if native else 4 << 20
            with Path(path).open("rb") as f:
                raw = f.read(limit + 1)
            world = (
                read_lenia_volume(raw, memory_bytes=_WORKSPACE)
                if native
                else read_volume_specimen(raw).create_world(self._size, memory_bytes=_WORKSPACE)
            )
            self._replace(world)
        except _ERRORS as exc:
            self.status.setText(str(exc))

    def _save(self, *, export: bool = False) -> None:
        ext = ".json" if export else ".hlenia"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export 3D Chan JSON" if export else "Save 3D experiment",
            "volume" + ext,
            f"3D Lenia (*{ext})",
        )
        if not path:
            return
        if not path.lower().endswith(ext):
            path += ext
        try:
            data = (
                write_volume_specimen(self.world).encode()
                if export
                else write_lenia_volume(self.world)
            )
            file = QSaveFile(path)
            if (
                not file.open(QIODevice.OpenModeFlag.WriteOnly)
                or file.write(data) != len(data)
                or not file.commit()
            ):
                raise OSError(file.errorString())
            self.status.setText(
                "Exported 8-bit cells and rule."
                if export
                else "Saved exact cells, rule and reset point."
            )
        except _ERRORS as exc:
            self.status.setText(str(exc))
