"""Main window: taxonomy sidebar, canvas, transport, auto-generated params dock."""

from __future__ import annotations

import secrets
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from PIL import Image
from PyQt6.QtCore import QObject, QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QKeySequence
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSlider,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from heaton_life.ca.hashlife import LifeView
from heaton_life.core.params import Params
from heaton_life.lenia import LeniaParams, LeniaSpecimen
from heaton_life.playground.canvas import Canvas
from heaton_life.playground.course_panel import CourseDialog
from heaton_life.playground.engine import SimEngine
from heaton_life.playground.flow_panel import FlowInfo, FlowPanel, FlowRequest
from heaton_life.playground.hashlife_sim import save_filter_for
from heaton_life.playground.lenia_browser import LeniaBrowser
from heaton_life.playground.lenia_discovery import DiscoveryDialog
from heaton_life.playground.lenia_lab import LeniaLab
from heaton_life.playground.lenia_network import NetworkDialog, NetworkPanel
from heaton_life.playground.lenia_volume import VolumeDialog
from heaton_life.playground.model import field_specs
from heaton_life.playground.param_form import (
    LABEL_GAP,
    FormScrollArea,
    ParamForm,
    scroll_bar_width,
)
from heaton_life.playground.registry import FAMILIES, ClassicFormParams, Family, Redirect
from heaton_life.playground.transport import Transport


class EngineBridge(QObject):
    """GUI-side signal bundle; queued connections carry these into the engine thread."""

    sig_load = pyqtSignal(str, object, str, object)  # family key, Params, cmap, selection token
    sig_params = pyqtSignal(object)  # Params (hot/cold logic applies)
    sig_params_reset = pyqtSignal(object)  # Params, always with a fresh grid (presets)
    sig_run = pyqtSignal(bool)
    sig_step = pyqtSignal()
    sig_reset = pyqtSignal()
    sig_speed = pyqtSignal(int)
    sig_cmap = pyqtSignal(str)
    sig_paint = pyqtSignal(int, int, int)
    sig_view = pyqtSignal(object)  # Params whose view fields a canvas gesture moved
    sig_offer_save = pyqtSignal()  # ask the engine to suggest a pattern file name
    sig_save_pattern = pyqtSignal(str)  # path
    sig_go_ahead = pyqtSignal(str)  # a Redirect's key: build it here anyway
    sig_open_creature = pyqtSignal(object, object)
    sig_edit_lenia = pyqtSignal(object, int)
    sig_adopt = pyqtSignal(object)
    sig_stroke = pyqtSignal(bool)
    sig_start = pyqtSignal()
    sig_reseed = pyqtSignal(object)  # unsigned 32-bit seed
    sig_original = pyqtSignal()
    sig_flow = pyqtSignal(object)
    sig_restore = pyqtSignal(int)
    sig_open_experiment = pyqtSignal(str)
    sig_discovery = pyqtSignal()
    sig_open_result = pyqtSignal(object)
    sig_save_experiment = pyqtSignal(str)
    sig_stamp_creature = pyqtSignal(object, bool)
    sig_shutdown = pyqtSignal()


PANEL_MARGINS = (12, 10, 12, 12)  # the Parameters panel's: left, top, right, bottom
SECTION_GAP = 10  # above and below the line between the preset picker and the form
TREE_PADDING = 12  # clear of the family tree's longest name


class FamilyTree(QTreeWidget):
    """The family tree, as wide as its names: a tree view's own hint is a fixed 256."""

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        names = self.sizeHintForColumn(0)
        if names <= 0:
            return hint
        width = names + scroll_bar_width(self) + 2 * self.frameWidth() + TREE_PADDING
        return QSize(width, hint.height())


def _widest_form() -> int:
    """The widest minimum any family's form has."""
    width = 0
    for family in FAMILIES.values():
        form = ParamForm(field_specs(family.params_cls), family.params_cls().to_dict())
        width = max(width, form.minimumSizeHint().width())
        form.deleteLater()
    return width


class MainWindow(QMainWindow):
    def __init__(self, *, threaded: bool = True) -> None:
        super().__init__()
        self.setWindowTitle("heaton-life playground")
        self.resize(1180, 800)

        self._family: Family | None = None
        self._form: ParamForm | None = None
        self._lab: LeniaLab | None = None

        # Engine + optional worker thread
        self._bridge = EngineBridge(self)
        self._engine = SimEngine()
        self._thread: QThread | None = None
        if threaded:
            self._thread = QThread(self)
            self._engine.moveToThread(self._thread)
            self._thread.started.connect(self._engine.start)
            self._thread.finished.connect(self._engine.shutdown)
            self._thread.start()
        else:
            self._engine.start()
        self._bridge.sig_load.connect(self._engine.load)
        self._bridge.sig_params.connect(self._engine.set_params)
        self._bridge.sig_params_reset.connect(self._engine.set_params_reset)
        self._bridge.sig_run.connect(self._engine.set_running)
        self._bridge.sig_step.connect(self._engine.single_step)
        self._bridge.sig_reset.connect(self._engine.reset)
        self._bridge.sig_speed.connect(self._engine.set_speed)
        self._bridge.sig_cmap.connect(self._engine.set_cmap)
        self._bridge.sig_paint.connect(self._engine.paint)
        self._bridge.sig_view.connect(self._engine.set_view_params)
        self._bridge.sig_offer_save.connect(self._engine.offer_pattern_save)
        self._bridge.sig_save_pattern.connect(self._engine.save_pattern)
        self._bridge.sig_go_ahead.connect(self._engine.go_ahead)
        self._bridge.sig_shutdown.connect(self._engine.shutdown)
        self._bridge.sig_open_creature.connect(self._cancel_lenia_edits)
        self._bridge.sig_open_creature.connect(self._engine.open_creature)
        self._bridge.sig_stamp_creature.connect(self._engine.stamp_creature)
        self._bridge.sig_adopt.connect(self._engine.adopt_creature)
        self._bridge.sig_edit_lenia.connect(self._engine.edit_lenia)
        self._bridge.sig_stroke.connect(self._engine.stroke)
        self._bridge.sig_start.connect(self._engine.set_start)
        self._bridge.sig_reseed.connect(self._engine.reseed)
        self._bridge.sig_original.connect(self._cancel_lenia_edits)
        self._bridge.sig_original.connect(self._engine.reopen_original)
        self._bridge.sig_flow.connect(self._engine.flow_command)
        self._bridge.sig_restore.connect(self._cancel_lenia_edits)
        self._bridge.sig_restore.connect(self._engine.restore_frame)
        self._bridge.sig_open_experiment.connect(self._begin_open_experiment)
        self._bridge.sig_open_experiment.connect(self._engine.open_experiment)
        self._bridge.sig_discovery.connect(self._engine.capture_discovery)
        self._engine.discovery_ready.connect(self._browse_search)
        self._bridge.sig_open_result.connect(self._begin_open_experiment)
        self._bridge.sig_open_result.connect(self._engine.open_experiment)
        self._bridge.sig_save_experiment.connect(self._engine.save_experiment)
        self._engine.history_changed.connect(self._history_changed)
        self._engine.experiment_opened.connect(self._experiment_opened)
        self._engine.experiment_failed.connect(self._experiment_failed)
        self._resume_stamp = False
        self._engine.stamp_settled.connect(self._stamp_settled)
        self._engine.stamp_mismatch.connect(self._confirm_stamp)
        self._engine.creature_opened.connect(self._creature_opened)

        # Canvas (center)
        self.canvas = Canvas()
        self.setCentralWidget(self.canvas)
        self._engine.frame_view_ready.connect(self.canvas.show_frame_view)
        self._engine.frame_ready.connect(self.canvas.show_frame)
        self._engine.overlay_ready.connect(self.canvas.show_overlay)
        self.canvas.frame_shown.connect(self._engine.frame_shown)
        self.canvas.stroke.connect(self._bridge.sig_stroke.emit)
        self.canvas.cell_pressed.connect(self._on_cell_pressed)
        self.canvas.view_requested.connect(self._on_view_requested)
        self._engine.frame_ready.connect(self._on_frame)
        self._engine.stats.connect(self._on_stats)
        self._engine.error.connect(self._on_engine_message)
        self._engine.message.connect(self._on_engine_message)
        self._engine.params_updated.connect(self._on_engine_params)
        self._engine.pattern_save_offered.connect(self._save_pattern_dialog)
        self._engine.redirect_offered.connect(self._on_redirect_offered)

        # Transport (top)
        self.transport = Transport(self)
        self.addToolBar(self.transport)
        self.transport.play_toggled.connect(self._on_play)
        self.transport.step_clicked.connect(self._flush_lenia)
        self.transport.step_clicked.connect(self._bridge.sig_step.emit)
        self.transport.reset_clicked.connect(self._on_reset)
        self.transport.speed_changed.connect(self._bridge.sig_speed.emit)
        self.transport.cmap_changed.connect(self._bridge.sig_cmap.emit)
        self.transport.cell_scale_changed.connect(self.canvas.set_display_scale)
        self.transport.snapshot_clicked.connect(self._snapshot_dialog)
        self.transport.pattern_save_clicked.connect(self._on_pattern_save)
        self._engine.halted.connect(lambda: self.transport.set_playing(False))

        # Family tree (left dock)
        self._tree = FamilyTree()
        self._tree.setHeaderHidden(True)
        self._populate_tree()
        self._tree.itemSelectionChanged.connect(self._on_tree_selection)
        left = QDockWidget("Families", self)
        left.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        left.setWidget(self._tree)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, left)

        # Params dock (right): preset picker + auto form
        self._presets = QComboBox()
        # Its width is the panel's, not its longest name's (a MergeLife preset is a rule).
        self._presets.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self._presets.setMinimumContentsLength(12)
        self._presets.activated.connect(self._on_preset)
        # The picker sits in the panel's own layout, not a container of its own: a
        # macOS combo box overhangs its cell, and a box with no margin to take the
        # overhang would move it and its label in, off the form's left edge.
        self._form_host = QWidget()
        self._form_layout = QVBoxLayout(self._form_host)
        self._form_layout.setContentsMargins(*PANEL_MARGINS)
        self._form_layout.setSpacing(0)
        self._form_layout.addWidget(QLabel("Preset"))
        self._form_layout.addSpacing(LABEL_GAP)
        self._form_layout.addWidget(self._presets)
        self._creatures = QPushButton("Creatures…")
        self._creatures.clicked.connect(self._browse_creatures)
        self._form_layout.addWidget(self._creatures)
        # Experiment controls live in the scrollable dock so a small window never
        # overflows the transport. The timeline seeks once on release.
        self._experiment = QWidget()
        controls = QVBoxLayout(self._experiment)
        controls.setContentsMargins(0, 4, 0, 0)
        actions = QHBoxLayout()
        self._undo = QPushButton("Undo")
        self._redo = QPushButton("Redo")
        self._undo.clicked.connect(lambda: self._restore_frame(-1))
        self._redo.clicked.connect(lambda: self._restore_frame(-2))
        self._undo.setShortcut(QKeySequence(QKeySequence.StandardKey.Undo))
        self._redo.setShortcut(QKeySequence(QKeySequence.StandardKey.Redo))
        button = QPushButton("Experiment")
        self._menu = QMenu(button)
        button.setMenu(self._menu)
        self._menu.addAction("Open experiment…", self._open_experiment)
        self._menu.addAction("Save experiment as…", self._save_experiment)
        self._menu.addSeparator()
        self._menu.addAction("Set start", self._set_start)
        reseed = self._menu.addAction("Reseed", self._reseed)
        assert reseed is not None
        self._reseed_action = reseed
        original = self._menu.addAction("Reopen original", lambda: self._bridge.sig_original.emit())
        assert original is not None
        self._original = original
        for control in (self._undo, self._redo, button):
            actions.addWidget(control)
        controls.addLayout(actions)
        timeline = QHBoxLayout()
        self._timeline = QSlider(Qt.Orientation.Horizontal)
        self._timeline.setTracking(False)
        self._timeline.setToolTip("Pause and return to a recorded field, generation and rule.")
        self._timeline.sliderPressed.connect(lambda: self.transport.set_playing(False))
        self._timeline.valueChanged.connect(self._restore_frame)
        timeline.addWidget(QLabel("Timeline"))
        timeline.addWidget(self._timeline)
        self._clock = QLabel()
        timeline.addWidget(self._clock)
        controls.addLayout(timeline)
        self._stamp_rule = QComboBox()
        self._stamp_rule.addItems(
            ["Ask when rules differ", "Keep current rule", "Use specimen rule"]
        )
        self._stamp_rule.setToolTip("Which rule to apply when stamping a Classic creature.")
        stamp = QHBoxLayout()
        self._stamp_label = QLabel("Stamp")
        stamp.addWidget(self._stamp_label)
        stamp.addWidget(self._stamp_rule)
        controls.addLayout(stamp)
        self._measure = QPushButton("Measure and compare…")
        self._measure.clicked.connect(self._measure_lenia)
        self._network = NetworkPanel()
        self._network.edit.clicked.connect(self._edit_network)
        self._network.view.connect(self._engine.set_channel)
        controls.addWidget(self._network)
        self._course = QPushButton("Learned course…")
        self._course.clicked.connect(self._open_course)
        controls.addWidget(self._course)
        self._flow = FlowPanel()
        self._flow.command.connect(self._flow_command)
        self._engine.flow_updated.connect(self._flow_updated)
        self._engine.flow_report.connect(self._flow.report)
        controls.addWidget(self._flow)
        controls.addWidget(self._measure)
        self._discover = QPushButton("Discover Lenia…")
        self._discover.clicked.connect(self._discover_lenia)
        controls.addWidget(self._discover)
        self._volume = QPushButton("3D Lenia…")
        self._volume.clicked.connect(self._open_volume)
        controls.addWidget(self._volume)
        self._form_layout.addWidget(self._experiment)
        self._form_layout.addSpacing(SECTION_GAP)
        rule = QFrame()
        rule.setFrameShape(QFrame.Shape.HLine)
        rule.setFrameShadow(QFrame.Shadow.Sunken)
        self._form_layout.addWidget(rule)
        self._form_layout.addSpacing(SECTION_GAP)
        self._form_layout.addStretch(1)  # the form goes in above this
        scroll = self._form_scroll = FormScrollArea()
        scroll.setWidget(self._form_host)
        # One width for every family: the panel doesn't jump as the family changes.
        scroll.set_floor(
            max(_widest_form(), self._experiment.minimumSizeHint().width())
            + PANEL_MARGINS[0]
            + PANEL_MARGINS[2]
        )
        right = QDockWidget("Parameters", self)
        right.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        right.setWidget(scroll)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, right)

        # Status bar
        self._status_gen = QLabel("gen 0")
        self._status_readout = QLabel("")  # the sim's own readout (HashLife: pop, memory)
        self._status_sps = QLabel("")
        bar = self.statusBar()
        assert bar is not None
        bar.addPermanentWidget(self._status_sps)
        bar.addWidget(self._status_gen)
        bar.addWidget(self._status_readout)
        self._engine.readout_ready.connect(self._status_readout.setText)

        # Start on the first registered family
        first = next(iter(FAMILIES))
        self.select_family(first)

    # -- family / params ---------------------------------------------------------------

    def select_family(self, key: str, changes: Mapping[str, object] | None = None) -> None:
        """Show a family and load it: at its defaults, or with some params changed (a
        pattern handed over from another family)."""
        family = FAMILIES[key]
        self._engine.interrupt()  # a long step of the old family shouldn't hold up the new
        self._engine.next_edit()
        params = family.params_cls().replace(**(changes or {}))
        if family.view_of is not None and family.with_view is not None:
            # A live view's frames fill the canvas, so the first fit is to the canvas.
            params = family.with_view(params, family.view_of(params), self.canvas.fill_size())

        self._show_family(key, params)
        self._selection = object()
        self._bridge.sig_load.emit(key, params, family.default_cmap, self._selection)
        self._bridge.sig_speed.emit(self.transport.speed)

    def _show_family(self, key: str, params: Params) -> None:
        if self._lab is not None:
            self._lab.close()
        family = self._family = FAMILIES[key]
        self._resume_stamp = False
        self._creatures.setVisible(family.creature_catalog)
        self._experiment.setVisible(isinstance(params, LeniaParams))
        self._discover.setEnabled(True)
        self._discover.setVisible(isinstance(params, LeniaParams))
        self._stamp_rule.setVisible(family.creature_catalog)
        self._stamp_label.setVisible(family.creature_catalog)
        self._history_changed(0, 1, False, False, False)
        if self._form is not None:
            self._form.cancel_pending()
            self._form_layout.removeWidget(self._form)
            self._form.setParent(None)  # immediate: deleteLater alone leaves it painted
            self._form.deleteLater()
        self._form = ParamForm(field_specs(family.params_cls), params.to_dict())
        self._form.edited.connect(self._on_params_edited)
        if isinstance(params, LeniaParams):
            self._form.edit_started.connect(lambda: self._engine.next_edit())
        self._form.invalid.connect(self._on_engine_message)
        self._form_layout.insertWidget(self._form_layout.count() - 1, self._form)
        self._network.setVisible(family.creature_catalog)
        self._volume.setVisible(family.creature_catalog)
        self._course.setVisible(key == "lenia-flow")
        self._flow.setVisible(key == "lenia-flow")
        self._flow.sync(None)
        self._reseed_action.setEnabled(True)
        self._sync_network(params, reset=True)

        self._presets.blockSignals(True)
        self._presets.clear()
        self._presets.addItem("— preset —")
        self._presets.addItems(list(family.presets))
        self._presets.blockSignals(False)

        self._sync_live_view(params)
        self.transport.set_cmap(family.default_cmap)
        self.transport.set_pattern_files(family.pattern_files)

    def _on_params_edited(self, values: dict[str, Any]) -> None:
        family, form = self._family, self._form
        if family is None or form is None or not form.isEnabled():
            return
        bar = self.statusBar()
        try:
            params: Params = family.params_cls.from_dict(values)
        except (ValueError, TypeError) as exc:
            if bar is not None:
                bar.showMessage(str(exc), 4000)
            return
        problem = family.validate(params)
        if problem is not None:
            field, message = problem
            form.mark_error(field)
            if bar is not None:
                bar.showMessage(message, 4000)
            return
        form.clear_errors()
        self._sync_network(params)
        self._sync_live_view(params)
        if isinstance(params, LeniaParams):
            self._bridge.sig_edit_lenia.emit(params, self._engine.next_edit())
        else:
            self._bridge.sig_params.emit(params)

    def _on_preset(self, index: int) -> None:
        family, form = self._family, self._form
        if family is None or form is None or index == 0:
            return
        name = self._presets.itemText(index)
        overrides = family.presets.get(name)
        if overrides is None:
            return
        if issubclass(family.params_cls, LeniaParams):
            self._engine.next_edit()
            # A preset explicitly leaves the native array and restores its seeding controls.
            form.set_values(family.params_cls().to_dict())
        form.set_values(dict(overrides))
        merged = family.params_cls().to_dict() | form.values()
        params = family.params_cls.from_dict(merged)
        self._sync_network(params, reset=True)
        self._bridge.sig_params_reset.emit(params)  # presets always start a fresh grid

    def _open_volume(self) -> None:
        self._open_lenia_study(VolumeDialog)

    def _open_course(self) -> None:
        self._open_lenia_study(CourseDialog)

    def _open_lenia_study(self, dialog_type: type[VolumeDialog | CourseDialog]) -> None:
        self._flush_lenia()
        was_playing = self.transport.playing
        self.transport.set_playing(False)
        try:
            dialog = dialog_type(self)
            dialog.exec()
            if dialog.opened_planar is not None:
                was_playing = False
                self._bridge.sig_open_result.emit(dialog.opened_planar)
            dialog.deleteLater()
        finally:
            self.transport.set_playing(was_playing)

    def _browse_creatures(self) -> None:
        self._flush_lenia()
        was_playing = self.transport.playing
        self.transport.set_playing(False)
        browser = LeniaBrowser(self)
        if browser.exec() and browser.chosen is not None:
            if browser.stamping:
                self._resume_stamp = was_playing
                preference = self._stamp_rule.currentIndex()
                if preference == 2:
                    self._bridge.sig_adopt.emit(browser.chosen)
                else:
                    self._bridge.sig_stamp_creature.emit(browser.chosen, preference == 1)
            else:
                self._bridge.sig_open_creature.emit(browser.chosen, browser.world_size)
        else:
            self.transport.set_playing(was_playing)
        browser.deleteLater()

    def _stamp_settled(self) -> None:
        if self._resume_stamp:
            self._resume_stamp = False
            self.transport.set_playing(True)

    def _confirm_stamp(self, item: LeniaSpecimen) -> None:
        if self._family is None or not self._family.creature_catalog:
            return
        if (
            QMessageBox.question(
                self,
                "Keep this world's rule?",
                "The creature uses a different Classic rule. Stamp its cells with the current rule? "
                "Choose Use specimen rule under Stamp to apply its rule and cells together.",
                defaultButton=QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            self._bridge.sig_stamp_creature.emit(item, True)
        else:
            self._stamp_settled()

    def _creature_opened(self, name: str, params: LeniaParams) -> None:
        if self._family is not None and self._family.creature_catalog and self._form is not None:
            self._form.clear_errors()
            self._form.set_values(params.to_dict())
            self._sync_network(params, reset=True)
            self._presets.setCurrentIndex(0)
            self._on_engine_message(f"Opened {name} at generation zero.")

    # -- Lenia experiments --------------------------------------------------------------

    def _sync_network(self, params: Params, *, reset: bool = False) -> None:
        if self._family and self._family.creature_catalog and isinstance(params, LeniaParams):
            self._network.sync(params, reset=reset)
            if self._form is not None:
                if params.edges:
                    self._form.cancel_pending()
                self._form.setVisible(not params.edges)

    def _flow_command(self, request: FlowRequest) -> None:
        if request.action == "example":
            self._flow.cancel()
        if request.action != "view":
            self.transport.set_playing(False)
            self._cancel_lenia_edits()
        self._bridge.sig_flow.emit(request)

    def _flow_updated(self, selection: object, info: FlowInfo | None) -> None:
        if (
            selection is not self._selection
            or self._family is None
            or self._family.key != "lenia-flow"
        ):
            return
        self._flow.sync(info)
        self._reseed_action.setEnabled(info is None)
        if info is not None:
            self._presets.setCurrentIndex(0)
        if self._form is not None:
            self._form.setVisible(info is None)

    def _edit_network(self) -> None:
        self.transport.set_playing(False)
        self._flush_lenia()
        params = self._network.params
        if params is None:
            return
        dialog = NetworkDialog(params, self)
        if dialog.exec() and self._network.params is params:
            rule = dialog.rule
            updated = ClassicFormParams.from_dict(params.to_dict()).replace(
                radius=rule.radius,
                dt=rule.dt,
                time_steps=rule.time_steps,
                mu=rule.mu,
                sigma=rule.sigma,
                weights=rule.weights,
                ring_text=rule.ring_text,
                kernel_id=rule.kernel_id,
                growth_id=rule.growth_id,
                edges=rule.edges,
            )
            if self._form:
                self._form.set_values(updated.to_dict())
            self._sync_network(updated)
            self._bridge.sig_edit_lenia.emit(updated, self._engine.next_edit())
        dialog.deleteLater()

    def _discover_lenia(self) -> None:
        self._flush_lenia()
        self.transport.set_playing(False)
        self._discover.setEnabled(False)
        self._bridge.sig_discovery.emit()

    def _browse_search(self, raw: bytes | None, selection: object) -> None:
        self._discover.setEnabled(True)
        if selection is not self._selection or raw is None:
            return
        try:
            dialog = DiscoveryDialog(raw, self)
        except (ValueError, MemoryError, TypeError) as error:
            self._on_engine_message(str(error))
            return
        dialog.exec()
        if dialog.opened is not None and selection is self._selection:
            if dialog.opened_volume is None:
                self._bridge.sig_open_result.emit(dialog.opened)
            else:
                volume = VolumeDialog(self, initial=dialog.opened_volume)
                volume.exec()
                if volume.opened_planar is not None:
                    self._bridge.sig_open_result.emit(volume.opened_planar)
                volume.deleteLater()
        dialog.deleteLater()

    def _measure_lenia(self) -> None:
        if self._lab is not None:
            self._lab.showNormal()
            self._lab.raise_()
            self._lab.activateWindow()
            return
        lab = self._lab = LeniaLab(self)
        lab.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        lab.finished.connect(self._lab_closed)
        lab.pause.connect(lambda: self.transport.set_playing(False))
        lab.flush.connect(self._flush_lenia)
        lab.play.connect(self.transport.set_playing)
        lab.step.connect(self._bridge.sig_step.emit)
        self.transport.play_toggled.connect(lab.sync_play)
        lab.command.connect(self._engine.study_command)
        self._engine.study_ready.connect(lab.receive)
        lab.begin()

    def _lab_closed(self) -> None:
        self._lab = None

    def _history_changed(
        self, index: int, count: int, undo: bool, redo: bool, original: bool
    ) -> None:
        self._undo.setEnabled(undo)
        self._redo.setEnabled(redo)
        self._original.setEnabled(original)
        if not self._timeline.isSliderDown():
            self._timeline.blockSignals(True)
            self._timeline.setRange(0, count - 1)
            self._timeline.setValue(index)
            self._timeline.setEnabled(count > 1)
            self._timeline.blockSignals(False)

    def _restore_frame(self, index: int) -> None:
        self.transport.set_playing(False)
        self._bridge.sig_restore.emit(index)

    def _cancel_lenia_edits(self) -> None:
        self._engine.next_edit()
        if self._form is not None:
            self._form.cancel_pending()

    def _flush_lenia(self) -> None:
        if (
            self._form is not None
            and self._family is not None
            and issubclass(self._family.params_cls, LeniaParams)
        ):
            self._form.flush()

    def _set_start(self) -> None:
        self._flush_lenia()
        self._bridge.sig_start.emit()

    def _reseed(self) -> None:
        self._flush_lenia()
        self._bridge.sig_reseed.emit(secrets.randbits(32))

    def _open_experiment(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open experiment", "", "Lenia experiment (*.hlenia)"
        )
        if path:
            self._bridge.sig_open_experiment.emit(path)

    def _begin_open_experiment(self) -> None:
        self._cancel_lenia_edits()
        if self._form is not None:
            self._form.setEnabled(False)

    def _experiment_failed(self, params: Params, selection: object) -> None:
        if selection is self._selection and self._form is not None:
            self._form.setEnabled(True)
            self._form.set_values(params.to_dict())

    def _experiment_opened(self, key: str, params: LeniaParams, selection: object) -> None:
        # A later family choice already replaced the form while the worker was reading.
        if selection is not self._selection:
            return
        self.transport.set_playing(False)
        self._show_in_tree(key)
        self._show_family(key, params)

    def _save_experiment(self) -> None:
        self._flush_lenia()
        was_playing = self.transport.playing
        self.transport.set_playing(False)
        suggested = f"lenia-gen{self.canvas.generation}.hlenia"
        path, _ = QFileDialog.getSaveFileName(
            self, "Save experiment", suggested, "Lenia experiment (*.hlenia)"
        )
        if path and not path.lower().endswith(".hlenia"):
            path += ".hlenia"
            # The native dialog could only confirm the name it showed.
            if (
                Path(path).exists()
                and QMessageBox.question(
                    self,
                    "Replace experiment?",
                    f"Replace {Path(path).name}?",
                    defaultButton=QMessageBox.StandardButton.No,
                )
                != QMessageBox.StandardButton.Yes
            ):
                path = ""
        if path:
            self._bridge.sig_save_experiment.emit(path)
        self.transport.set_playing(was_playing)

    # -- transport -----------------------------------------------------------------------

    def _on_play(self, playing: bool) -> None:
        if playing:
            self._flush_lenia()
        else:
            self._engine.interrupt()  # pause now, not when a long step finishes
        self._bridge.sig_run.emit(playing)

    def _on_reset(self) -> None:
        self._flow.cancel()
        self._flush_lenia()
        self._engine.interrupt()
        self._bridge.sig_reset.emit()

    # -- engine feedback -----------------------------------------------------------------

    def _on_frame(self, _rgb: object, generation: int) -> None:
        if self._family is not None and issubclass(self._family.params_cls, LeniaParams):
            self._clock.setText(f"gen {generation:,}")
        self._status_gen.setText(f"gen {generation:,}")

    def _on_stats(self, generation: int, sps: float) -> None:
        self._status_gen.setText(f"gen {generation:,}")
        rate = f"{sps:,.0f}" if sps >= 10 else f"{sps:.2g}"  # HashLife's big steps run < 1/s
        self._status_sps.setText(f"{rate} steps/s")

    def _on_engine_message(self, message: str) -> None:
        bar = self.statusBar()
        if bar is not None:
            bar.showMessage(message, 5000)

    def _on_engine_params(self, params: object) -> None:
        """Engine-side param change (a build's fitted view, click/wheel zoom): sync the
        form silently, and the canvas's live view. That view goes back to the engine, so
        a gesture made against the view it replaced (queued behind the build) can't
        leave the engine showing something else."""
        if self._form is not None and isinstance(params, Params):
            self._form.set_values(params.to_dict())
            self._sync_network(params)
            self._sync_live_view(params)
            self.canvas.resend_view()

    # -- a pattern that belongs in another family -------------------------------------------

    def _on_redirect_offered(self, redirect: object, asked: object, showing: object) -> None:
        """The engine didn't build what was asked: the family advises another one for it
        (Life-like, for a pattern file too large for a grid, or better off in HashLife).
        Ask, then load it there, here after all, or not at all."""
        family, form = self._family, self._form
        if not isinstance(redirect, Redirect) or family is None or form is None:
            return
        choice = self._ask_redirect(redirect)
        if choice == "there":
            self.transport.set_playing(False)
            self._show_in_tree(redirect.family)
            self.select_family(redirect.family, redirect.changes)
        elif choice == "here" and isinstance(asked, Params):
            self._bridge.sig_go_ahead.emit(redirect.key)
            self._bridge.sig_params_reset.emit(asked)  # a pattern load: a fresh grid
        elif isinstance(showing, family.params_cls):
            form.set_values(showing.to_dict())  # not loaded: the form says what is

    def _ask_redirect(self, redirect: Redirect) -> str:
        """ "there" (the family it names), "here" (this one after all, where that can be),
        or "" (don't load)."""
        assert self._family is not None
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning if redirect.required else QMessageBox.Icon.Question)
        box.setWindowTitle("Load pattern")
        box.setText(redirect.title)
        box.setInformativeText(f"{redirect.text}\n\n{redirect.detail}")
        there = box.addButton(
            f"Load in {FAMILIES[redirect.family].label}", QMessageBox.ButtonRole.AcceptRole
        )
        here = None
        if not redirect.required:
            here = box.addButton(f"Load in {self._family.label}", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Don't Load", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(there)
        box.exec()
        clicked = box.clickedButton()
        if clicked is there:
            return "there"
        return "here" if here is not None and clicked is here else ""

    def _show_in_tree(self, key: str) -> None:
        """Select a family's row without the selection loading it (the caller does)."""
        for item in self._tree.findItems(
            "*", Qt.MatchFlag.MatchWildcard | Qt.MatchFlag.MatchRecursive
        ):
            if item.data(0, Qt.ItemDataRole.UserRole) == key:
                self._tree.blockSignals(True)
                self._tree.setCurrentItem(item)
                self._tree.blockSignals(False)
                return

    # -- live view -------------------------------------------------------------------------

    def _sync_live_view(self, params: Params) -> None:
        """Give a live-view family's view to the canvas, or take navigation back."""
        family = self._family
        if family is None or family.view_of is None or family.frame_size is None:
            self.canvas.set_live_view(None)
            return
        try:
            view = family.view_of(params)
        except ValueError:
            return  # an unparsable view field: validation marks it in the form
        self.canvas.set_live_view(view, family.frame_size(params))

    def _on_cell_pressed(self, x: int, y: int, code: int) -> None:
        """A draw, erase, or click-zoom on the canvas: it cuts a running step short, so it
        shows now rather than after the step."""
        self._engine.gesture_sent()
        self._bridge.sig_paint.emit(x, y, code)

    def _on_view_requested(self, view: object, size: object) -> None:
        """A canvas gesture or resize moved the view: echo it to the form and send it to
        the engine, which cuts a running step short to render it (the canvas previews it
        meanwhile)."""
        family, form = self._family, self._form
        if family is None or form is None or family.with_view is None:
            return
        if not isinstance(view, LifeView) or not isinstance(size, tuple):
            return
        try:
            current = family.params_cls.from_dict(family.params_cls().to_dict() | form.values())
        except (ValueError, TypeError):
            return
        params = family.with_view(current, view, size)
        before = current.to_dict()
        # Only the fields the view moved: a drag sends many of these, and a field being
        # typed into keeps its text and cursor.
        form.set_values({k: v for k, v in params.to_dict().items() if before[k] != v})
        self._engine.gesture_sent()
        self._bridge.sig_view.emit(params)

    # -- snapshot ------------------------------------------------------------------------

    def save_png(self, path: str | Path) -> bool:
        rgb = self.canvas.last_rgb
        if rgb is None:
            return False
        Image.fromarray(rgb, mode="RGB").save(Path(path))
        return True

    def _snapshot_dialog(self) -> None:
        if self.canvas.last_rgb is None:
            return
        suggested = f"heaton-life-gen{self.canvas.generation}.png"
        path, _ = QFileDialog.getSaveFileName(self, "Save snapshot", suggested, "PNG (*.png)")
        if path and not self.save_png(path):
            QMessageBox.warning(self, "Snapshot", "No frame to save yet.")

    # -- pattern files -------------------------------------------------------------------

    def _on_pattern_save(self) -> None:
        self.transport.set_playing(False)  # save the generation the dialog names
        self._bridge.sig_offer_save.emit()

    def _save_pattern_dialog(self, name: str) -> None:
        filters = self._family.save_filter if self._family is not None else ""
        path, _ = QFileDialog.getSaveFileName(
            self, "Save pattern", name, filters, save_filter_for(name)
        )
        if path:
            self._bridge.sig_save_pattern.emit(path)

    # -- plumbing --------------------------------------------------------------------------

    def _populate_tree(self) -> None:
        categories: dict[str, QTreeWidgetItem] = {}
        for family in FAMILIES.values():
            node = categories.get(family.category)
            if node is None:
                node = QTreeWidgetItem([family.category])
                node.setFlags(node.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                categories[family.category] = node
                self._tree.addTopLevelItem(node)
            leaf = QTreeWidgetItem([family.label])
            leaf.setData(0, Qt.ItemDataRole.UserRole, family.key)
            node.addChild(leaf)
        self._tree.expandAll()

    def _on_tree_selection(self) -> None:
        items = self._tree.selectedItems()
        if not items:
            return
        key = items[0].data(0, Qt.ItemDataRole.UserRole)
        if isinstance(key, str) and self._family is not None and key != self._family.key:
            self.transport.set_playing(False)
            self.select_family(key)

    def closeEvent(self, event: QCloseEvent | None) -> None:
        if self._lab is not None:
            self._lab.close()
        self._engine.next_edit()
        self._flow.cancel()
        self._engine.interrupt()
        self._bridge.sig_run.emit(False)
        self._bridge.sig_shutdown.emit()
        if self._thread is not None:
            self._thread.quit()
            # A large kernel build can outlast a fixed timeout. Never destroy a live thread.
            self._thread.wait()
        super().closeEvent(event)


def run(argv: list[str] | None = None) -> int:
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("heaton-life playground")
    window = MainWindow()
    window.show()
    return app.exec()
