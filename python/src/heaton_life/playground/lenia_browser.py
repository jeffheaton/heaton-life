"""Browse Chan catalogs without replacing the active world until the user chooses."""

from __future__ import annotations

import gzip
import hashlib
import math
import zlib
from collections.abc import Callable
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from dataclasses import replace
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from threading import Event

import numpy as np
from numpy.typing import NDArray
from PyQt6.QtCore import QAbstractListModel, QModelIndex, QSize, Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from heaton_life.lenia import (
    ClassicLenia,
    LeniaCatalog,
    LeniaRule,
    LeniaSpecimen,
    read_expanded_specimen,
    read_lenia_catalog,
    write_lenia_specimen,
)
from heaton_life.render import apply_colormap, get_colormap

_ICE = get_colormap("ice")
_JSON_LIMIT = 4 * 1024 * 1024


def _picture(field: NDArray[np.float64], size: int) -> QPixmap:
    # Virtualis and some other creatures stay close to zero even at their brightest.
    # Contrast and zoom apply only to the preview, never the specimen or live world.
    if field.ndim == 3:
        rgb = ClassicLenia.composite_rgb(field)
    else:
        peak = float(field.max())
        rgb = apply_colormap(field / peak if peak > 0 else field, _ICE)
    h, w = field.shape[-2:]
    image = QImage(rgb.tobytes(), w, h, 3 * w, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(image.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio))


def _minimum_side(rule: LeniaRule) -> int:
    """Include scaled radii, even when the first interaction uses a smaller kernel."""
    scale = max(1.0, max(edge.radius_scale for edge in rule.interactions))
    # Cap before rounding to handle even a finite scale whose product overflows.
    return math.ceil(min(4097.0, 2.0 * rule.radius * scale + 1))


def _network(item: LeniaSpecimen) -> str:
    count = item.rule.channels
    return (
        f"{count} channel{'s' if count > 1 else ''}  ·  {len(item.rule.interactions)} interactions"
    )


@lru_cache(maxsize=1)
def _expanded_examples() -> LeniaCatalog:
    folder = files("heaton_life.lenia").joinpath("data")
    samples = []
    digest = hashlib.sha256()
    for key in ("212", "221", "231", "233p"):
        data = folder.joinpath(f"sample{key}.json").read_bytes()
        digest.update(data)
        item = read_expanded_specimen(data)
        samples.append(replace(item, id=f"expanded-{key}", taxonomy=(_network(item),)))
    return LeniaCatalog("", digest.hexdigest(), tuple(samples))


def _thumbnail(item: LeniaSpecimen) -> QPixmap:
    return _picture(item.decode().astype(np.float64) / 255.0, 56)


class _Creatures(QAbstractListModel):
    """Qt requests the visible rows only. Cache the static crops, never a running world."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.rows: tuple[LeniaSpecimen, ...] = ()
        self.thumbnail = lru_cache(maxsize=64)(_thumbnail)

    def show_rows(self, rows: tuple[LeniaSpecimen, ...]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        item = self.rows[index.row()]
        if role == Qt.ItemDataRole.DecorationRole:
            return self.thumbnail(item)
        if role == Qt.ItemDataRole.SizeHintRole:
            return QSize(272, 72)
        if role == Qt.ItemDataRole.DisplayRole:
            title = "   ".join(filter(None, (item.code, item.name))) or "Unnamed creature"
            category = (
                item.taxonomy[-1]
                if item.taxonomy
                else ("Unclassified" if item.rule.is_simple else _network(item))
            )
            return f"{title}\n{category}  ·  {item.width} × {item.height}  ·  T {item.time_steps:g}\n{item.id}"
        return None


def _read(path: Path | None, text: str | None, canceled: Callable[[], bool]) -> LeniaCatalog:
    data: str | bytes
    if path is not None:
        with gzip.open(path, "rb") if path.suffix.lower() == ".gz" else path.open("rb") as stream:
            data = stream.read(_JSON_LIMIT + 1)
    elif text is not None:
        data = text
    else:
        return LeniaCatalog.builtin()
    try:
        return read_lenia_catalog(data, canceled=canceled)
    except ValueError as catalog_error:
        # The Classic catalog reader accepts arrays. Expanded JSON is one creature.
        if canceled():
            raise CancelledError from catalog_error
        try:
            item = read_expanded_specimen(data)
        except ValueError as exc:
            raise ValueError(f"{catalog_error} / {exc}") from exc
        if canceled():
            raise CancelledError from catalog_error
        digest = hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else data).hexdigest()
        return LeniaCatalog("", digest, (replace(item, id=f"local-{digest[:16]}"),))


class LeniaBrowser(QDialog):
    """Select, inspect, load or stamp a record. Only the selected preview evolves."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Classic Lenia creatures")
        self.resize(840, 610)
        self.catalog = LeniaCatalog.builtin()
        self.chosen: LeniaSpecimen | None = None
        self.stamping = False
        self.world_size = (256, 256)
        self._preview: ClassicLenia | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._advance)
        self._pool = ThreadPoolExecutor(max_workers=1)
        self._future: Future[LeniaCatalog] | None = None
        self._canceled = Event()
        self._poll = QTimer(self)
        self._poll.setInterval(30)
        self._poll.timeout.connect(self._read_done)

        outer = QVBoxLayout(self)
        actions = QHBoxLayout()
        outer.addLayout(actions)
        self._source = QComboBox()
        self._source.addItem("Built-in catalog")
        self._source.addItem("Expanded examples", "expanded")
        self._source.currentIndexChanged.connect(self._select_source)
        self._imported: LeniaCatalog | None = None
        actions.addWidget(self._source, 1)
        self._expanded_button = self._button(actions, "Expanded", self._show_expanded)
        self._expanded_button.setToolTip(
            "Show four Chan examples with multiple kernels or channels."
        )
        self._import_button = self._button(actions, "Import file…", self._import)
        self._paste_button = self._button(actions, "Paste JSON", self._paste)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by catalog ID, code, name or taxonomy")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.category = QComboBox()
        self.category.currentIndexChanged.connect(self._filter)
        filters = QHBoxLayout()
        outer.addLayout(filters)
        filters.addWidget(self.search, 1)
        filters.addWidget(self.category)
        body = QHBoxLayout()
        outer.addLayout(body, 1)
        self.list = QListView()
        self.list.setUniformItemSizes(True)
        self.list.setIconSize(QSize(56, 56))
        self.model = _Creatures(self)
        self.list.setModel(self.model)
        selection = self.list.selectionModel()
        assert selection is not None
        selection.currentChanged.connect(self._select)
        self.list.doubleClicked.connect(self._open)
        body.addWidget(self.list, 1)
        panel = QVBoxLayout()
        body.addLayout(panel)
        self.image = QLabel()
        self.image.setToolTip(
            "Preview with automatic zoom and contrast. The original cells stay unchanged."
        )
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setFixedSize(256, 256)
        panel.addWidget(self.image)
        self.animate = QCheckBox("Play preview")
        self.animate.setChecked(True)
        self.animate.toggled.connect(self._play)
        panel.addWidget(self.animate)
        self.details = QLabel()
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.details.setWordWrap(True)
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop)
        description = QScrollArea()
        description.setWidgetResizable(True)
        description.setFrameShape(QFrame.Shape.NoFrame)
        description.setWidget(self.details)
        description.setFixedWidth(256)
        panel.addWidget(description, 1)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        commands = QHBoxLayout()
        outer.addLayout(commands)
        self._copy_button = self._button(commands, "Copy JSON", self._copy)
        self._export_button = self._button(commands, "Export selected…", self._export)
        commands.addStretch()
        self._button(commands, "Cancel", self.reject)
        self._stamp_button = self._button(commands, "Stamp at center", self._stamp)
        self._open_button = self._button(commands, "Open new world", self._open)
        self._open_button.setDefault(True)
        self._select_source()
        self.search.setFocus()

    @staticmethod
    def _button(row: QHBoxLayout, text: str, callback: Callable[[], None]) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(callback)
        button.setAutoDefault(False)
        row.addWidget(button)
        return button

    def _show_expanded(self) -> None:
        if self._source.currentData() == "expanded":
            self._select_source()
        else:
            self._source.setCurrentIndex(self._source.findData("expanded"))

    def _select_source(self) -> None:
        if self._source.currentData() == "expanded":
            self.catalog = _expanded_examples()
        elif self._source.currentIndex() == 1 and self._imported is not None:
            self.catalog = self._imported
        else:
            self.catalog = LeniaCatalog.builtin()
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem("All categories")
        groups = {row.taxonomy[0] for row in self.catalog.entries if row.taxonomy}
        self.category.addItems(sorted(groups))
        self.category.blockSignals(False)
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._filter()

    def _filter(self) -> None:
        rows: tuple[LeniaSpecimen, ...]
        query = self.search.text().strip()
        try:
            rows = (self.catalog.get(query),)
        except KeyError:
            rows = self.catalog.search(query)
        if self.category.currentIndex() > 0:
            rows = tuple(
                row
                for row in rows
                if row.taxonomy and row.taxonomy[0] == self.category.currentText()
            )
        self.model.show_rows(rows)
        self.list.setCurrentIndex(self.model.index(0, 0))
        if not rows:
            self._select()
        count = f"{len(rows)} of {len(self.catalog.entries)} creatures"
        if self.catalog is self._imported and self.catalog.skipped_count:
            count += f" · {self.catalog.skipped_count} non-Classic records skipped"
        self.status.setText(count)

    @property
    def current(self) -> LeniaSpecimen | None:
        row = self.list.currentIndex().row()
        return self.model.rows[row] if 0 <= row < len(self.model.rows) else None

    def _select(self) -> None:
        self._timer.stop()
        self._preview = None
        self.image.clear()
        self.details.clear()
        item = self.current
        for button in (
            self._open_button,
            self._stamp_button,
            self._export_button,
            self._copy_button,
        ):
            button.setEnabled(item is not None and self._future is None)
        self.animate.setEnabled(False)
        if item is None:
            return
        r = item.rule
        category = " / ".join(item.taxonomy)
        kernels = ("Polynomial", "Exponential", "Step", "Staircase")
        kernel = kernels[r.kernel_id - 1]
        growth = ("Polynomial", "Gaussian", "Step")[r.growth_id - 1]
        profile = [
            f"μ {r.mu}  ·  σ {r.sigma}",
            f"b {item.ring_text}",
            f"{kernel} kernel  ·  {growth} growth",
        ]
        if not r.is_simple:
            category = _network(item)
            profile = [
                f"{growth} growth",
                *(
                    f"{i}   {e.source} → {e.destination}  ·  {kernels[e.kernel_id - 1]}\n"
                    f"μ {e.mu:g}   σ {e.sigma:g}   h {e.strength:g}\n"
                    f"r {e.radius_scale:g}   b {e.weight_text}"
                    for i, e in enumerate(r.interactions)
                ),
            ]
        self.details.setText(
            "\n".join(
                filter(
                    None,
                    (
                        item.name or item.code,
                        item.cname,
                        item.id,
                        category,
                        f"{item.width} × {item.height}  ·  R {r.radius}",
                        f"T {item.time_steps}  ·  dt {r.dt}",
                        *profile,
                    ),
                )
            )
        )
        too_large = r.estimate_bytes((256, 256)) > 32 * 1024**2
        if max(item.width, item.height, _minimum_side(r)) > 256 or too_large:
            if too_large:
                self.details.setText(
                    self.details.text() + "\nStatic preview · open to simulate the full network."
                )
            self.image.setPixmap(_picture(item.decode().astype(np.float64) / 255.0, 256))
            return
        try:
            self._preview = item.create_world()
        except ValueError as exc:
            self.image.setText(str(exc))
            self._open_button.setEnabled(False)
            return
        self._show_preview()
        self.animate.setEnabled(True)
        self._play()

    def _show_preview(self) -> None:
        assert self._preview is not None
        field = self._preview.state
        occupied = np.any(field > 0, axis=0) if field.ndim == 3 else field > 0
        rows = np.flatnonzero(occupied.any(axis=1))
        cols = np.flatnonzero(occupied.any(axis=0))
        if len(rows):
            cy, cx = (
                (int(rows.min()) + int(rows.max())) // 2,
                (int(cols.min()) + int(cols.max())) // 2,
            )
            half = min(
                128, max(12, (int(np.ptp(rows)) + 1) * 2 // 3, (int(np.ptp(cols)) + 1) * 2 // 3)
            )
            y, x = min(max(cy - half, 0), 256 - 2 * half), min(max(cx - half, 0), 256 - 2 * half)
            field = field[..., y : y + 2 * half, x : x + 2 * half]
        self.image.setPixmap(_picture(field, 256))

    def _play(self) -> None:
        if self.animate.isChecked() and self._preview is not None:
            self._timer.start()
        else:
            self._timer.stop()

    def _advance(self) -> None:
        if self._preview is None:
            return
        self._preview.step()
        self._show_preview()

    def _open(self) -> None:
        item = self.current
        if not item or self._future is not None or not self._open_button.isEnabled():
            return
        side = max(256, _minimum_side(item.rule))
        width, height = max(side, item.width), max(side, item.height)
        if max(width, height) > 4096 or width * height * item.rule.channels > 4_194_304:
            self.status.setText("The native crop and rule exceed the maximum Classic world size.")
            return
        try:
            item.rule.to_params(size=(width, height))
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        if (width, height) != (256, 256) and QMessageBox.question(
            self,
            "Use a larger world?",
            f"Open at {width} × {height} to keep the original scale?",
            defaultButton=QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        self.world_size = (width, height)
        self.chosen = item
        self.accept()

    def _stamp(self) -> None:
        if self.current is not None and self._future is None:
            self.chosen = self.current
            self.stamping = True
            self.accept()

    def _copy(self) -> None:
        clipboard = QApplication.clipboard()
        if self.current and clipboard is not None:
            try:
                clipboard.setText(write_lenia_specimen(self.current))
                self.status.setText("Copied the original creature and its rule.")
            except ValueError as exc:
                self.status.setText(str(exc))

    def _export(self) -> None:
        item = self.current
        if item is not None:
            path, _ = QFileDialog.getSaveFileName(
                self, "Export creature", f"{item.id}.json", "Chan JSON (*.json)"
            )
            if path:
                try:
                    Path(path).write_text(write_lenia_specimen(item), encoding="utf-8")
                    self.status.setText("Exported the original creature and its rule.")
                except (ValueError, OSError) as exc:
                    self.status.setText(str(exc))

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open creature or catalog", "", "Chan JSON (*.json *.json.gz);;All files (*)"
        )
        if path:
            self._read_catalog(path=Path(path))

    def _paste(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            self._read_catalog(text=clipboard.text())

    def _busy(self, reading: bool) -> None:
        for widget in (
            self._source,
            self.search,
            self.category,
            self._expanded_button,
            self._import_button,
            self._paste_button,
            self.list,
        ):
            widget.setEnabled(not reading)
        self._select()

    def _read_catalog(self, *, path: Path | None = None, text: str | None = None) -> None:
        self._future = self._pool.submit(_read, path, text, self._canceled.is_set)
        self._busy(True)
        self.status.setText("Reading the complete catalog…")
        self._poll.start()

    def _read_done(self) -> None:
        future = self._future
        if future is None or not future.done():
            return
        self._poll.stop()
        self._future = None
        self._busy(False)
        try:
            self._imported = future.result()
        except (OSError, ValueError, EOFError, CancelledError, zlib.error) as exc:
            self.status.setText(f"Cannot import this catalog. {exc}")
            return
        if self._source.findData("imported") == -1:
            self._source.insertItem(1, "Imported catalog", "imported")
        if self._source.currentIndex() == 1:
            self._select_source()
        else:
            self._source.setCurrentIndex(1)

    def done(self, result: int) -> None:
        self._timer.stop()
        self._poll.stop()
        self._canceled.set()
        self._pool.shutdown(wait=False, cancel_futures=True)
        super().done(result)
