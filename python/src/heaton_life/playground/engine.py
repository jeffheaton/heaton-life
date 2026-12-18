"""Simulation engine. Lives on a worker QThread; the GUI talks to it via queued signals.

Backpressure: at most two unacknowledged frames are in flight; if the GUI falls behind,
the engine keeps stepping but skips emitting until the canvas acks (`frame_shown`).

Canvas gestures (a live view's moves, cell edits) come before steps. The GUI counts each
one as it sends it (`gesture_sent`, a direct call like `interrupt`), which also cuts a
running step short; no step starts while one is on its way, and the frame goes out when
the last has landed. A HashLife step keeps the work it had done in its caches (until
memory nears the budget), so the step that follows picks up where it stopped: on a giant
pattern a generation takes seconds in Python, and a zoom waiting behind it would show
only the stretched old frame.

Generations travel as Python ints (``object`` signals): HashLife's pass 2^63, where an
``int`` signal would silently wrap.
"""

from __future__ import annotations

import dataclasses
import time
from concurrent.futures import CancelledError
from pathlib import Path
from threading import Event

from PyQt6.QtCore import QIODevice, QObject, QSaveFile, QTimer, pyqtSignal

from heaton_life.core.params import Params
from heaton_life.core.protocols import Simulation
from heaton_life.lenia import (
    MAX_EXPERIMENT_BYTES,
    ClassicLenia,
    FlowEvent,
    FlowLenia,
    FlowScenario,
    LeniaBase,
    LeniaParams,
    LeniaRule,
    LeniaSpecimen,
    read_lenia_experiment,
    write_lenia_experiment,
    write_lenia_world,
)
from heaton_life.playground.flow_panel import FlowRequest, flow_info, flow_rgb, paint_flow
from heaton_life.playground.lenia_history import LeniaHistory
from heaton_life.playground.lenia_study import Compare, Export, Inspect, Notice, Settings, Study
from heaton_life.playground.registry import FAMILIES, Family, _paint_lenia, reconfigure_lenia
from heaton_life.render import apply_colormap, get_colormap

MAX_PENDING = 2
GUI_FPS_CAP = 60


class SimEngine(QObject):
    frame_ready = pyqtSignal(object, object)  # rgb HxWx3 uint8, generation (int)
    stats = pyqtSignal(object, float)  # generation (int), achieved steps/sec
    error = pyqtSignal(str)
    message = pyqtSignal(str)  # a status-bar notice that is not an error
    params_updated = pyqtSignal(object)  # engine-side param change (e.g. click-zoom)
    overlay_ready = pyqtSignal(object)  # point-cloud overlay payload, or None
    frame_view_ready = pyqtSignal(object)  # the LifeView of the next frame, or None
    readout_ready = pyqtSignal(str)  # the sim's status readout, or "" when it has none
    halted = pyqtSignal()  # play stopped on the engine's side (a step failed)
    stamp_settled = pyqtSignal()
    stamp_mismatch = pyqtSignal(object)  # specimen needing confirmation
    experiment_opened = pyqtSignal(str, object, object)
    discovery_ready = pyqtSignal(object, object)
    experiment_failed = pyqtSignal(object, object)
    history_changed = pyqtSignal(int, int, bool, bool, bool)
    flow_updated = pyqtSignal(object, object)
    flow_report = pyqtSignal(str, bool)
    creature_opened = pyqtSignal(str, object)
    study_ready = pyqtSignal(object, object)  # dialog token and detached observation
    pattern_save_offered = pyqtSignal(str)  # suggested file name for Save pattern
    # A family's advice that params belong in another family, in place of building them:
    # the Redirect, the Params asked for, and the Params still showing (None: another
    # family's).
    redirect_offered = pyqtSignal(object, object, object)

    def __init__(self) -> None:
        super().__init__()
        self._timer: QTimer | None = None
        self._family: Family | None = None
        self._params: Params | None = None
        self._sim: Simulation | None = None
        self._channel = 0
        self._flow = FlowRequest()
        self._winner: FlowLenia | None = None
        self._composite = True
        self._scales: tuple[float, ...] | None = None
        self._history: LeniaHistory | None = None
        self._study: Study | None = None
        self._drawing = self._painted = False
        self._revision = 0
        self._selection: object | None = None
        self._lut = get_colormap("gray")
        self._running = False
        self._speed = 60  # target steps/second
        self._pending = 0
        self._dropped_frame = False
        self._stat_steps = 0
        self._stat_t0 = time.perf_counter()
        self._gestures_sent = 0  # counted on the GUI thread (gesture_sent)
        self._gestures_taken = 0  # ...and landed here (set_view_params, paint)
        self._gesture_frame_due = False  # a landed gesture changed what the frame shows
        self._interrupt_playback = Event()
        self._steps_owed = 0  # Step presses whose step hasn't completed yet
        self._go_aheads: set[str] = set()  # Redirect keys the user said to build here anyway

    # -- lifecycle (must run in the engine's own thread) -------------------------------

    def start(self) -> None:
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._apply_speed()

    def shutdown(self) -> None:
        if self._timer is not None:
            self._timer.stop()

    # -- slots driven by the GUI (queued when threaded) ---------------------------------

    def load(
        self, family_key: str, params: Params, cmap: str, selection: object | None = None
    ) -> None:
        self._selection = selection
        self._flow = FlowRequest()
        self._winner = None
        family = FAMILIES[family_key]
        sim = self._build(family, params)
        fell_back = sim is None
        if sim is None:
            # The GUI is showing this family whatever happens (a pattern handed over from
            # another family may not load): its defaults, so the form and the engine agree.
            params = family.params_cls()
            sim = self._build(family, params)
            if sim is None:
                return
        self._family, self._params, self._sim = family, params, sim
        self._new_history()
        self._lut = get_colormap(cmap)
        self._pending = 0
        self._steps_owed = 0  # they were the last family's
        self._sync_params_from_sim()
        if fell_back:
            self.params_updated.emit(self._params)
        self._reset_stats()
        self._publish(force=True)

    def open_creature(self, item: LeniaSpecimen, size: tuple[int, int]) -> None:
        """Install an explicit start on the engine thread only after the whole build succeeds."""
        if self._family is None or not self._family.creature_catalog:
            return
        try:
            sim = item.create_world(size)
        except (ValueError, TypeError, MemoryError) as exc:
            self.error.emit(str(exc))
            return
        self._sim, self._params = sim, sim.params
        self._reset_channels()
        self._new_history()
        self._steps_owed = 0
        self._reset_stats()
        self.creature_opened.emit(item.name or item.code or "Imported creature", sim.params)
        self._publish(force=True)

    def set_channel(self, channel: int, composite: bool, scales: tuple[float, ...]) -> None:
        """Apply a display setting without changing the world or timeline."""
        if (
            not isinstance(self._sim, ClassicLenia)
            or len(scales) != self._sim.channels
            or not 0 <= channel < len(scales)
        ):
            return
        self._channel, self._composite, self._scales = channel, composite, scales
        self._publish(force=True)

    def _reset_channels(self) -> None:
        self._channel, self._composite, self._scales = 0, True, None

    def _new_history(self) -> None:
        self._drawing = self._painted = False
        if (
            not isinstance(self._sim, ClassicLenia)
            or self._scales is None
            or len(self._scales) != self._sim.channels
        ):
            self._reset_channels()
        self._history = LeniaHistory(self._sim) if isinstance(self._sim, LeniaBase) else None

    def flow_command(self, request: FlowRequest) -> None:
        """Serialize environment edits and detached comparison runs with ordinary batches."""
        world = self._sim
        if not isinstance(world, FlowLenia):
            return
        action = request.action
        try:
            if action in ("example", "apply"):
                selected = FlowLenia.example() if action == "example" else self._winner
                if selected is None:
                    raise ValueError("Run a search first.")
                self._sim = selected
                self._winner = None
                self._flow = FlowRequest()
                self.flow_updated.emit(self._selection, None)
                self._steps_owed = 0
                self._new_history()
                self._show_lenia_params()
                self._reset_stats()
            elif not world.is_extended or not 0 <= request.channel < world.channels:
                return
            elif action == "view":
                self._flow = request
            elif action in ("noise", "clear"):
                if action == "noise":
                    world.schedule(
                        FlowEvent(
                            world.generation + request.delay,
                            "noise",
                            0,
                            0,
                            0.002,
                            request.seed,
                            request.channel,
                        )
                    )
                else:
                    world.clear_events()
                if self._history is not None:
                    self._history.record(edit=True)
                self._restart_trace()
            elif action in ("trial", "search"):
                self._winner = None
                args = world, request.steps, request.x, request.y
                heading = f"From gen {world.generation}, {request.steps} steps"
                if action == "trial":
                    score = FlowScenario.run(*args, request.layout, cancel=request.cancel)
                    self.flow_report.emit(
                        f"{heading} · {request.layout}\n"
                        f"Robustness {score.robustness:.5g} · recovery {score.recovery:.5g} · progress {score.progress:.5g}\n"
                        f"Mass {score.mass:.7g} · added {score.injected:.5g} · removed {score.removed:.5g} · residual {score.residual:.2g}",
                        False,
                    )
                else:
                    result = FlowScenario.search(*args, request.objective, cancel=request.cancel)
                    self._winner = result.world
                    self.flow_report.emit(
                        f"{heading} · {request.objective}\n"
                        f"Diffusion {result.diffusion:g} · training {result.training:.5g} · held out {result.held_out:.5g}",
                        True,
                    )
                return
            else:
                return
            self._publish(force=True)
        except CancelledError:
            self.flow_report.emit("Run canceled. The source world is unchanged.", False)
        except (ValueError, TypeError, ArithmeticError, MemoryError) as exc:
            self.flow_report.emit(str(exc) or "Not enough memory.", False)

    def study_command(self, token: object, request: object) -> None:
        """Serialize analysis, clone creation, and result export with live steps."""
        if not isinstance(self._sim, LeniaBase):
            return
        try:
            if isinstance(request, Settings):
                if self._study is None or self._study.token is not token:
                    self._study = Study(token, self._sim, request)
                else:
                    self._study.restart(self._sim, request)
                self.study_ready.emit(token, self._study.reading())
                return
            if self._study is None or self._study.token is not token:
                return
            if request is None:
                self._study = None
            elif isinstance(request, Export):
                data = self._study.export(request.pair).encode("utf-8")
                file = QSaveFile(request.path)
                if not file.open(QIODevice.OpenModeFlag.WriteOnly):
                    raise OSError(file.errorString())
                if file.write(data) != len(data) or not file.commit():
                    raise OSError(file.errorString())
                self.study_ready.emit(token, Notice(f"Saved {Path(request.path).name}"))
            elif isinstance(request, Inspect):
                self.study_ready.emit(token, self._study.inspect(request))
            elif request == "inspect":
                self.study_ready.emit(token, self._study.inspect())
            elif isinstance(request, (str, Compare)):
                self.study_ready.emit(token, self._study.compare(request))
        except (ValueError, TypeError, OSError, ArithmeticError, MemoryError) as exc:
            self.study_ready.emit(token, Notice(str(exc) or "Not enough memory.", error=True))

    def _restart_trace(self) -> None:
        """A jump or manual change to cells breaks the time series. Rule edits keep it."""
        if self._study is not None and isinstance(self._sim, LeniaBase):
            try:
                self._study.restart(self._sim, self._study.settings)
            except (ValueError, ArithmeticError, MemoryError) as exc:
                self.study_ready.emit(self._study.token, Notice(str(exc), error=True))
                self._study = None

    def _show_lenia_params(self) -> None:
        if isinstance(self._sim, LeniaBase):
            self._params = self._sim.params
            self.params_updated.emit(self._params)

    def stamp_creature(self, item: LeniaSpecimen, allow_mismatch: bool = False) -> None:
        """Stamp at native scale with the world's rule, optionally after confirmation."""
        self._stamp(item, allow_mismatch=allow_mismatch, adopt=False)

    def adopt_creature(self, item: LeniaSpecimen) -> None:
        self._stamp(item, allow_mismatch=True, adopt=True)

    def _stamp(self, item: LeniaSpecimen, *, allow_mismatch: bool, adopt: bool) -> None:
        if not isinstance(self._sim, ClassicLenia) or self._history is None:
            self.stamp_settled.emit()
            return
        world = self._sim
        if world.channels != item.rule.channels:
            self.error.emit(
                "Stamping requires matching channel counts. Open this creature as a new world."
            )
            self.stamp_settled.emit()
            return
        if world.rule != item.rule and not allow_mismatch:
            self.stamp_mismatch.emit(item)
            return
        left = (world.params.width - item.width) // 2
        top = (world.params.height - item.height) // 2
        try:
            item.stamp(
                world,
                left,
                top,
                allow_mismatch=allow_mismatch and not adopt,
                adopt_rule=adopt,
            )
        except (ValueError, TypeError, MemoryError) as exc:
            self.error.emit(str(exc))
            self.stamp_settled.emit()
            return
        if adopt:
            self._show_lenia_params()
        self._history.record(edit=True)
        self._restart_trace()
        self._publish(force=True)
        rule = "the specimen rule" if adopt else "the current rule"
        self.message.emit(f"Stamped at the center with {rule}.")
        self.stamp_settled.emit()

    def set_start(self) -> None:
        if not isinstance(self._sim, LeniaBase):
            return
        try:
            self._sim.set_start()
        except (ValueError, MemoryError) as exc:
            self.error.emit(str(exc))
            return
        self._new_history()
        self._show_lenia_params()
        self._publish(force=True)
        self.message.emit(f"Reset now returns to generation {self.generation:,}.")

    def reseed(self, seed: int) -> None:
        if not isinstance(self._sim, LeniaBase) or self._family is None:
            return
        p = self._sim.params
        init = self._family.params_cls().to_dict()["init"] if p.init == "array" else p.init
        self.set_params(p.replace(seed=seed, init=init))

    def reopen_original(self) -> None:
        if self._history is not None and self._history.original is not None:
            p = self._history.world.params
            self.open_creature(self._history.original, (p.width, p.height))

    def restore_frame(self, index: int) -> None:
        """Undo (-1), redo (-2) or seek. Executed between complete worker batches."""
        if self._history is None:
            return
        try:
            if index < 0:
                self._history.revert(redo=index == -2)
            else:
                self._history.seek(index)
        except (ValueError, MemoryError) as exc:
            self.error.emit(str(exc))
            return
        self._show_lenia_params()
        self._restart_trace()
        self._reset_stats()
        self._publish(force=True)

    def capture_discovery(self) -> None:
        """Snapshot on the simulation thread after earlier rules and edits settle."""
        raw = None
        if isinstance(self._sim, LeniaBase):
            self.set_running(False)
            try:
                raw = write_lenia_experiment(self._sim)
            except (ValueError, TypeError, MemoryError) as exc:
                self.error.emit(str(exc))
        self.discovery_ready.emit(raw, self._selection)

    def open_experiment(self, path: str | bytes) -> None:
        """Read at most one bounded experiment and install only a validated world."""
        try:
            if isinstance(path, bytes):
                sim = read_lenia_experiment(path)
                name = "discovery"
            else:
                with Path(path).open("rb") as file:
                    sim = read_lenia_experiment(file.read(MAX_EXPERIMENT_BYTES + 1))
                name = Path(path).name
            history = LeniaHistory(sim)
        except (ValueError, TypeError, OSError, MemoryError) as exc:
            self.experiment_failed.emit(self._params, self._selection)
            self.error.emit(f"Open experiment failed: {exc}")
            return
        key = (
            "lenia-classic"
            if isinstance(sim, ClassicLenia)
            else ("lenia-flow" if isinstance(sim, FlowLenia) else "lenia-asymptotic")
        )
        family = FAMILIES[key]
        self._family, self._sim, self._params = family, sim, sim.params
        self._lut = get_colormap(family.default_cmap)
        self._drawing = self._painted = False
        self._history = history
        self._flow = FlowRequest()
        self._winner = None
        self._reset_channels()
        self._pending = self._steps_owed = 0
        self._dropped_frame = False
        self.set_running(False)
        self.experiment_opened.emit(key, self._params, self._selection)
        self._publish(force=True)
        self.message.emit(f"Opened {name} at generation {sim.generation:,}.")

    def save_experiment(self, path: str) -> None:
        if not isinstance(self._sim, LeniaBase):
            return
        if not path.lower().endswith(".hlenia"):
            path += ".hlenia"
        try:
            data = write_lenia_experiment(self._sim)
            file = QSaveFile(path)
            if not file.open(QIODevice.OpenModeFlag.WriteOnly):
                raise OSError(file.errorString())
            if file.write(data) != len(data) or not file.commit():
                raise OSError(file.errorString())
        except (ValueError, TypeError, OSError, MemoryError) as exc:
            self.error.emit(f"Save experiment failed: {exc}")
            return
        self.message.emit(f"Saved generation {self.generation:,} and its reset point to {path}.")

    def next_edit(self) -> int:
        """Direct GUI call. Superseded kernels must never reach the live field."""
        self._revision += 1
        return self._revision

    def edit_lenia(self, params: LeniaParams, revision: int) -> None:
        if (
            revision == self._revision
            and isinstance(self._sim, LeniaBase)
            and self._family is not None
            # The form classes share a base. A queued edit belongs to its exact family.
            and type(params) is self._family.params_cls
        ):
            self.set_params(params, revision=revision)

    def set_params(self, params: Params, *, revision: int | None = None) -> None:
        """Hot-apply if only hot fields changed (state survives); otherwise rebuild."""
        family, old = self._family, self._params
        if family is None or self._sim is None or old is None:
            return
        if (
            isinstance(params, LeniaParams)
            and isinstance(old, LeniaParams)
            and not family.creature_catalog
            and params.ring_text is None
        ):
            # The scalar editors have no control for the unit band's spelling.
            params = params.replace(ring_text=old.ring_text)
        changed = {
            f.name
            for f in dataclasses.fields(params)
            if getattr(params, f.name) != getattr(old, f.name)
            and (self._history is None or f.compare)
        }
        # The network dialog edits the entire edge list in one transaction.
        # Only individual form controls belong in the registry's hot fields.
        hot = (changed - {"edges"} if family.creature_catalog else changed) <= family.hot_fields
        if hot:
            try:
                if self._history is None:
                    self._sim = family.hot_apply(self._sim, params)
                else:
                    assert isinstance(params, LeniaParams)
                    world = self._history.world
                    # Physical equality ignores T vs dt and fractions such as 1/1.
                    # These still change the saved experiment and must be undoable.
                    if (
                        not changed
                        and world.rule.to_metadata() == LeniaRule.from_params(params).to_metadata()
                    ):
                        return
                    reconfigure_lenia(
                        self._sim,
                        params,
                        is_current=lambda: revision is None or revision == self._revision,
                    )
                    self._history.record(edit=True, rule_only=True)
                    if self._study is not None:
                        self._study.dirty = True
            except CancelledError:
                return
            except (ValueError, TypeError, MemoryError) as exc:
                if revision is not None and revision != self._revision:
                    return
                self._show_lenia_params()
                self.error.emit(str(exc))
                return
        else:
            sim = self._build(family, params)
            if sim is None:
                self._show_lenia_params()
                return
            if revision is not None and revision != self._revision:
                return
            self._sim = sim
            self._new_history()
        self._params = params
        if hot and "edges" in changed:
            self._show_lenia_params()
        if not hot:
            self._show_lenia_params()
            self._steps_owed = 0  # they were the old state's
            self._sync_params_from_sim()  # a build may settle fields (HashLife fits its view)
        self._publish(force=True)

    def set_view_params(self, params: Params) -> None:
        """A live view's move from a canvas gesture. Only its view fields are taken; the
        rest stay the engine's own, so a form edit still on its way isn't overtaken. The
        frame goes out once the last gesture on its way has landed: a drag queued behind
        a step arrives as many of these, and only the last view needs one."""
        self._take_gesture()
        try:
            self._move_view(params)
        finally:
            self._gesture_landed()

    def _move_view(self, params: Params) -> None:
        family, current = self._family, self._params
        if (
            family is None
            or self._sim is None
            or current is None
            or family.view_of is None
            or family.frame_size is None
            or family.with_view is None
            or not isinstance(params, family.params_cls)
        ):
            return  # a view meant for the family loaded before this one
        try:
            moved = family.with_view(current, family.view_of(params), family.frame_size(params))
            if moved == current:
                return  # already showing (the GUI sends its view again after a build)
            self._sim = family.hot_apply(self._sim, moved)
        except (ValueError, TypeError) as exc:
            self.error.emit(str(exc))
            return
        self._params = moved
        self._gesture_frame_due = True

    def set_params_reset(self, params: Params) -> None:
        """Apply params with a fresh grid (preset selection): always a cold rebuild."""
        family = self._family
        if family is None:
            return
        sim = self._build(family, params)
        if sim is None:
            return
        self._sim = sim
        self._flow = FlowRequest()
        self._winner = None
        self._new_history()
        self._params = params
        self._steps_owed = 0  # they were the old grid's
        self._sync_params_from_sim()
        self._reset_stats()
        self._publish(force=True)

    def reset(self) -> None:
        """Rebuild from current params — same seed, same run (determinism on display). A
        reset_in_place family's sim resets itself (HashLife: its starting snapshot)."""
        if self._family is None or self._params is None:
            return
        self._steps_owed = 0  # a Step pressed before Reset doesn't outlive it
        if self._family.reset_in_place and self._sim is not None:
            self._sim.reset()
            if self._history is not None:
                self._history.record(edit=True)
                self._restart_trace()
        else:
            sim = self._build(self._family, self._params)
            if sim is None:
                return
            self._sim = sim
            self._sync_params_from_sim()
        self._reset_stats()
        self._publish(force=True)

    def go_ahead(self, key: str) -> None:
        """The user's answer to a Redirect that wasn't required: build here anyway. Kept,
        so a rebuild of the same thing (Reset, a new width) doesn't ask again."""
        self._go_aheads.add(key)

    def set_running(self, running: bool) -> None:
        self._running = running
        self._reset_stats()
        self._apply_speed()
        if not running and self._history is not None and self._dropped_frame:
            # After Pause there is no next tick to bring the canvas and timeline
            # up to the same generation that Undo or Save will capture.
            self._publish(force=True)

    def single_step(self) -> None:
        """One step, owed until it completes: a gesture may cut it short so the gesture's
        frame comes first, and it is taken up again once that has landed."""
        self._steps_owed += 1
        self._take_owed_steps()

    def interrupt(self) -> None:
        """Cut a running step short (a sim with ``cancel()``: HashLife). Called directly
        from the GUI thread — a queued call would wait for the very step it means to stop —
        so it only sets the sim's thread-safe cancel flag."""
        self._interrupt_playback.set()
        cancel = getattr(self._sim, "cancel", None)
        if callable(cancel):
            cancel()

    def gesture_sent(self) -> None:
        """The GUI is about to send a canvas gesture (``set_view_params`` or ``paint``).
        Called directly from the GUI thread, like ``interrupt``: it counts the gesture, so
        no step starts before it lands, and cuts a step of play or Step short, so its
        frame comes now instead of after that step (which then runs again, from where it
        stopped)."""
        self._gestures_sent += 1
        if self._running or self._steps_owed:
            self.interrupt()

    def set_speed(self, steps_per_sec: int) -> None:
        self._speed = max(1, steps_per_sec)
        self._apply_speed()

    def set_cmap(self, name: str) -> None:
        self._lut = get_colormap(name)
        if self._sim is not None:
            self._publish(force=True)

    def stroke(self, active: bool) -> None:
        self._drawing = active
        self._painted = False

    def paint(self, x: int, y: int, button: int) -> None:
        """A canvas gesture: draw, erase, or (click-zoom families) move the view. The
        frame goes out once the last gesture on its way has landed."""
        self._take_gesture()
        try:
            self._paint(x, y, button)
        finally:
            self._gesture_landed()

    def _paint(self, x: int, y: int, button: int) -> None:
        family = self._family
        if family is None or self._sim is None or family.paint is None:
            return
        if button in (4, 5) and not family.wheel_zoom:
            return
        try:
            if isinstance(self._sim, FlowLenia) and self._sim.is_extended:
                paint_flow(self._sim, self._flow, x, y, button)
                replacement = None
            elif isinstance(self._sim, ClassicLenia):
                _paint_lenia(self._sim, x, y, button, channel=self._channel)
                replacement = None
            else:
                replacement = family.paint(self._sim, x, y, button)
        except IndexError:
            return
        except ValueError as exc:  # e.g. HashLife's editing box: say why nothing happened
            self.error.emit(str(exc))
            return
        if self._history is not None:
            self._history.record(edit=not self._painted)
            self._painted = self._drawing
            self._restart_trace()
        if replacement is not None:
            self._sim = replacement
            self._params = replacement.params  # type: ignore[attr-defined]
            self.params_updated.emit(self._params)
        self._gesture_frame_due = True

    def frame_shown(self) -> None:
        self._pending = max(0, self._pending - 1)

    def offer_pattern_save(self) -> None:
        """Answer Save pattern with a suggested file name (HashLife picks the format)."""
        if isinstance(self._sim, ClassicLenia):
            self.pattern_save_offered.emit(f"classic-lenia-gen{self.generation}.json")
            return
        name = getattr(self._sim, "pattern_file_name", None)
        if callable(name):
            self.pattern_save_offered.emit(name())

    def save_pattern(self, path: str) -> None:
        if isinstance(self._sim, ClassicLenia):
            target = Path(path)
            if not target.suffix:
                target = target.with_suffix(".json")
            source = self._sim.source_metadata
            try:
                text = write_lenia_world(
                    self._sim,
                    crop=self._sim.source_crop(),
                    code=source.code if source else "",
                    name=source.name if source else "Classic",
                    cname=source.cname if source else "",
                    source=self._history.original if self._history else None,
                )
                target.write_text(text, encoding="utf-8")
            except (ValueError, OSError) as exc:
                self.error.emit(f"Save pattern failed: {exc}")
                return
            self.message.emit(f"Saved 8-bit Classic Lenia cells to {target}")
            return
        save = getattr(self._sim, "save_pattern", None)
        if not callable(save):
            return
        try:
            written = save(path)
        except (OSError, ValueError) as exc:
            self.error.emit(f"Save pattern failed: {exc}")
            return
        self.message.emit(f"Saved {written}")

    # -- internals ----------------------------------------------------------------------

    def _build(self, family: Family, params: Params) -> Simulation | None:
        """The family's sim for the params, or None with the reason sent out: an error,
        or the family's advice that another family should build them. The caller leaves
        everything as it was; the GUI answers a Redirect by loading the other family, by
        ``go_ahead`` and the params again, or not at all."""
        try:
            redirect = family.advise(params) if family.advise is not None else None
            if redirect is None or (not redirect.required and redirect.key in self._go_aheads):
                return family.build(params)
        except (ValueError, TypeError, MemoryError) as exc:  # HashLife's budget is one
            self.error.emit(str(exc))
            return None
        showing = self._params if self._family is family else None
        self.redirect_offered.emit(redirect, params, showing)
        return None

    @property
    def generation(self) -> int:
        return int(getattr(self._sim, "generation", 0)) if self._sim is not None else 0

    def _apply_speed(self) -> None:
        if self._timer is None:
            return
        fps = min(self._speed, GUI_FPS_CAP)
        self._timer.setInterval(max(1, round(1000 / fps)))
        if self._running:
            self._timer.start()
        else:
            self._timer.stop()

    def _tick(self) -> None:
        if not self._running or self._sim is None or self._timer is None:
            return
        if self._gestures_waiting():
            return  # a gesture lands, and its frame goes out, before the next step
        steps = max(1, round(self._speed * self._timer.interval() / 1000))
        before = self.generation
        if not self._advance(steps):
            return
        if self._history is not None:
            steps = self.generation - before
        if self._cut_short():
            return  # a gesture or Pause stopped it, with nothing new to show
        self._sync_params_from_sim()
        self._stat_steps += steps
        self._publish()
        now = time.perf_counter()
        elapsed = now - self._stat_t0
        if elapsed >= 0.5:
            self.stats.emit(self.generation, self._stat_steps / elapsed)
            self._stat_steps = 0
            self._stat_t0 = now

    def _advance(self, steps: int) -> bool:
        """Step the sim. A step that fails (HashLife's memory budget) stops play and
        reports instead of escaping the slot, which would abort the app."""
        assert self._sim is not None
        try:
            self._interrupt_playback.clear()
            study = self._study
            if study is None and self._history is None:
                self._sim.step(steps)
            else:
                # Measure after each generation, even when frames are dropped. Never
                # step past an extinction or coverage stop within a transport batch.
                for index in range(steps):
                    # A direct GUI interrupt can stop a long Lenia batch at a
                    # complete generation without dropping explicit Step calls.
                    if index and self._interrupt_playback.is_set():
                        break
                    self._sim.step()
                    if study is None:
                        continue
                    try:
                        reason = study.observe()
                    except (ValueError, ArithmeticError, MemoryError) as exc:
                        self.study_ready.emit(study.token, Notice(str(exc), error=True))
                        self._study = None
                        reason = "Recording stopped. Start a new trace to resume."
                    if reason:
                        if self._study is not None:
                            self.study_ready.emit(self._study.token, Notice(reason))
                        if self._history is not None:
                            self._history.record()
                        self._running = False
                        self._apply_speed()
                        self.halted.emit()
                        self.message.emit(reason)
                        self._publish(force=True)
                        return False
            if self._history is not None:
                self._history.record()
        except (ValueError, MemoryError) as exc:
            self._running = False
            self._apply_speed()
            self.halted.emit()
            self.error.emit(str(exc))
            self._publish(force=True)
            return False
        return True

    def _cut_short(self) -> bool:
        """Whether the last step stopped before it was done (HashLife's ``cut_short``)."""
        return bool(getattr(self._sim, "cut_short", False))

    def _take_owed_steps(self) -> None:
        """The steps Step asked for, one at a time. A gesture on its way holds them back,
        or cuts one short, so its frame comes first; they're taken up when it lands."""
        while self._steps_owed and self._sim is not None:
            if self._gestures_waiting():
                return  # _gesture_landed takes them up
            if not self._advance(1):
                self._steps_owed = 0
                return
            if self._cut_short():
                if not self._gestures_waiting():
                    # Stopped by Reset or a family switch (which drop what's owed when
                    # they land, before this timer fires) or by Pause: try again.
                    QTimer.singleShot(0, self._take_owed_steps)
                return
            self._steps_owed -= 1
            self._sync_params_from_sim()
            self._publish(force=True)

    def _take_gesture(self) -> None:
        # Clamped, so a gesture the GUI didn't count (a test calling the slot directly)
        # can't make one that is still on its way look landed later on.
        self._gestures_taken = min(self._gestures_taken + 1, self._gestures_sent)

    def _gestures_waiting(self) -> bool:
        return self._gestures_taken < self._gestures_sent

    def _gesture_landed(self) -> None:
        """Once the last gesture on its way has landed: send the frame they changed, then
        take up the steps Step asked for, after anything queued behind the gestures."""
        if self._gestures_waiting():
            return
        if self._gesture_frame_due:
            self._gesture_frame_due = False
            self._publish(force=True)
        if self._steps_owed:
            QTimer.singleShot(0, self._take_owed_steps)

    def _sync_params_from_sim(self) -> None:
        """Sims that advance their own params (fractal autozoom) get echoed to the form."""
        if self._history is not None:
            return  # Lenia has no advancing parameters. Its form can be a Params subclass.
        sim_params = getattr(self._sim, "params", None)
        if sim_params is not None and sim_params != self._params:
            self._params = sim_params
            self.params_updated.emit(sim_params)

    def _reset_stats(self) -> None:
        self._stat_steps = 0
        self._stat_t0 = time.perf_counter()

    def _publish(self, force: bool = False) -> None:
        if self._sim is None:
            return
        if not force and self._pending >= MAX_PENDING:
            self._dropped_frame = True
            return
        self._dropped_frame = False
        if self._study is not None and self._study.world is not self._sim:
            if isinstance(self._sim, LeniaBase):
                self._restart_trace()
            else:
                self._study = None
        if self._study is not None and self._study.dirty:
            self.study_ready.emit(self._study.token, self._study.reading())
        if isinstance(self._sim, FlowLenia) and self._sim.is_extended:
            rgb = flow_rgb(self._sim, self._flow, self._lut)
        elif isinstance(self._sim, ClassicLenia) and self._sim.channels > 1:
            if self._composite:
                rgb = self._sim.composite(self._scales)
            else:
                scale = self._scales[self._channel] if self._scales else 1.0
                rgb = apply_colormap(self._sim.frame(self._channel) / scale, self._lut)
        else:
            rgb = apply_colormap(self._sim.frame(), self._lut)
        overlay_fn = getattr(self._sim, "overlay", None)
        overlay = overlay_fn() if callable(overlay_fn) else None
        readout_fn = getattr(self._sim, "readout", None)
        readout = readout_fn() if callable(readout_fn) else ""
        if isinstance(self._sim, FlowLenia):
            world = self._sim
            self.flow_updated.emit(self._selection, flow_info(world) if world.is_extended else None)
            if world.is_extended and self._flow.view != "Density":
                readout = self._flow.view
            else:
                readout = f"Flow display 0 to {max(1.0, float(world.channel(self._flow.channel).max())):.5g}"
        view_fn = getattr(self._sim, "frame_view", None)
        view = view_fn() if callable(view_fn) else None
        # Emitted back to back, so the GUI never shows a frame beside another's readout.
        self._pending += 1
        self.frame_view_ready.emit(view)
        self.frame_ready.emit(rgb, self.generation)
        self.overlay_ready.emit(overlay)
        self.readout_ready.emit(readout)
        if self._history is not None:
            self.history_changed.emit(*self._history.position, self._history.original is not None)
