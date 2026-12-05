"""Push 2 transport. Wraps push2-python behind a small interface.

NullTransport is used for dry-run / tests (no hardware). PushTransport owns the
official USB display + MIDI interface via push2-python and forwards pad/button/
encoder events to callbacks. Callbacks run on push2-python's rtmidi callback
thread: they must only enqueue, never touch app state or the Push.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable

from .config import LOCAL_PUSH2_PATH, to_push_color

log = logging.getLogger(__name__)


class DisplayPump:
    """Single-slot display sender: the owner thread queues the latest frame, one worker sends it.

    The Push 2 USB frame write costs about 17 ms on a Pi 4, which would overrun the owner tick
    when it shares the tick with rendering. Only the newest frame is kept, so a slow send
    coalesces intermediate frames instead of building a backlog. Frames passed to ``put`` must
    not be mutated afterwards; the renderer returns a fresh array per frame.
    """

    def __init__(self, send: Callable, name: str = "pushgen-display") -> None:
        self._send = send
        self._condition = threading.Condition()
        self._frame = None
        self._pending = False
        self._closed = False
        self._sent = 0
        self._coalesced = 0
        self._errors = 0
        self._send_ms: list[float] = []
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)
        self._thread.start()

    def put(self, frame) -> None:
        with self._condition:
            if self._closed:
                return
            if self._pending:
                self._coalesced += 1
            self._frame = frame
            self._pending = True
            self._condition.notify()

    def _run(self) -> None:
        while True:
            with self._condition:
                while not self._closed and not self._pending:
                    self._condition.wait()
                if self._closed:
                    return
                frame = self._frame
                self._frame = None
                self._pending = False
            started = time.perf_counter()
            try:
                self._send(frame)
            except Exception as exc:  # a display failure must not kill the worker
                self._errors += 1
                log.warning("display push failed: %s", exc)
            finally:
                with self._condition:
                    self._send_ms.append((time.perf_counter() - started) * 1000.0)
                    self._sent += 1

    def metrics(self) -> dict:
        with self._condition:
            return {
                "sent": self._sent,
                "coalesced": self._coalesced,
                "errors": self._errors,
                "send_ms": list(self._send_ms),
            }

    def close(self, timeout: float = 2.0) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify()
        self._thread.join(timeout)


class _Callbacks:
    """Input callback registry shared by NullTransport and PushTransport.

    Callbacks are invoked on the transport's input thread, so they must only enqueue.
    """

    _pad_cb: Callable | None = None
    _pad_released_cb: Callable | None = None
    _btn_cb: Callable | None = None
    _btn_released_cb: Callable | None = None
    _enc_cb: Callable | None = None

    def on_pad(self, cb: Callable) -> None:
        self._pad_cb = cb

    def on_pad_released(self, cb: Callable) -> None:
        self._pad_released_cb = cb

    def on_button(self, cb: Callable) -> None:
        self._btn_cb = cb

    def on_button_released(self, cb: Callable) -> None:
        self._btn_released_cb = cb

    def on_encoder(self, cb: Callable) -> None:
        self._enc_cb = cb


class NullTransport(_Callbacks):
    """No hardware. Records nothing; safe for tests and dry-run."""

    def set_pad_color(self, i: int, j: int, color: str) -> None: pass
    def set_button_color(self, name: str, color: str) -> None: pass
    def set_all_black(self) -> None: pass
    def display(self, frame) -> None: pass
    def poll(self) -> bool: return False
    def close(self) -> None: pass


def _patch_simulator() -> None:
    """Make push2-python's dev simulator work with current Flask-SocketIO.

    push2-python calls ``SocketIO.run(app, port=port)`` on a worker thread. Flask-SocketIO
    5.3+ rejects the Werkzeug server unless ``allow_unsafe_werkzeug=True`` is passed, which
    kills the mirror thread before it can serve the browser UI.
    """
    import flask_socketio

    original_run = flask_socketio.SocketIO.run
    if getattr(original_run, "_pushgen_simulator_run", False):
        return

    def run(self, app, *args, **kwargs):
        kwargs.setdefault("allow_unsafe_werkzeug", True)
        return original_run(self, app, *args, **kwargs)

    run._pushgen_simulator_run = True
    flask_socketio.SocketIO.run = run


def _daemonize_simulator() -> None:
    """Run the simulator's Flask thread as a daemon so Ctrl-C/SIGTERM can exit."""
    from push2_python.simulator import simulator as push2_simulator

    if getattr(push2_simulator.Thread, "_pushgen_simulator_daemon", False):
        return

    class SimulatorThread(threading.Thread):
        _pushgen_simulator_daemon = True

        def __init__(self, *args, **kwargs):
            kwargs.setdefault("daemon", True)
            super().__init__(*args, **kwargs)

    push2_simulator.Thread = SimulatorThread


def _import_push2():
    try:
        import push2_python  # noqa: F401
        return push2_python
    except Exception:
        if LOCAL_PUSH2_PATH not in sys.path:
            sys.path.insert(0, LOCAL_PUSH2_PATH)
        import push2_python

        return push2_python


class PushTransport(_Callbacks):
    def __init__(self, use_user_midi_port: bool = False, run_simulator: bool = False) -> None:
        if run_simulator:
            _patch_simulator()
        push2_python = _import_push2()
        self._p2p = push2_python
        if run_simulator:
            _daemonize_simulator()
        self.push = push2_python.Push2(
            use_user_midi_port=use_user_midi_port, run_simulator=run_simulator
        )
        try:
            # The first configure_midi() call in Push2.__init__ may be rate-limited;
            # open MIDI out directly so the initial LED batch is not silently dropped.
            self.push.configure_midi_out()
        except push2_python.Push2MIDIeviceNotFound:
            log.debug("Push 2 MIDI output is unavailable during startup")
        self._display_endpoint_drops = 0
        self._display_endpoint_reconnects = 0
        self._push_midi_disconnected = False
        self._push_midi_retry_at = 0.0
        self._push_midi_reconnects = 0
        self._display_pump = DisplayPump(self._send_display)
        self._register(push2_python)

    def _register(self, p2p) -> None:
        @p2p.on_pad_pressed()
        def _pad(push, pad_n, pad_ij, velocity):
            if self._pad_cb:
                self._pad_cb(pad_ij, velocity)

        @p2p.on_pad_released()
        def _pad_released(push, pad_n, pad_ij, velocity):
            if self._pad_released_cb:
                self._pad_released_cb(pad_ij)

        @p2p.on_button_pressed()
        def _btn(push, button_name):
            if self._btn_cb:
                self._btn_cb(button_name)

        @p2p.on_button_released()
        def _btn_released(push, button_name):
            if self._btn_released_cb:
                self._btn_released_cb(button_name)

        @p2p.on_encoder_rotated()
        def _enc(push, encoder_name, increment):
            if self._enc_cb:
                self._enc_cb(encoder_name, increment)

        @p2p.on_midi_disconnected()
        def _midi_disconnected(push):
            # Only raise a flag here; poll() reconnects on the owner thread.
            self._push_midi_disconnected = True

        @p2p.on_midi_connected()
        def _midi_connected(push):
            self._push_midi_disconnected = False

    def set_pad_color(self, i: int, j: int, color: str) -> None:
        self.push.pads.set_pad_color((i, j), color=to_push_color(color))

    def set_button_color(self, name: str, color: str) -> None:
        self.push.buttons.set_button_color(name, color=to_push_color(color))

    def set_all_black(self) -> None:
        self.push.pads.set_all_pads_to_black()

    def display(self, frame) -> None:
        self._display_pump.put(frame)

    def _send_display(self, frame) -> None:
        display = self.push.display
        was_up = display.usb_endpoint is not None
        display.display_frame(frame, input_format=self._p2p.constants.FRAME_FORMAT_BGR565)
        is_up = display.usb_endpoint is not None
        if was_up and not is_up:
            self._display_endpoint_drops += 1
            log.warning("Push display USB endpoint dropped; will reconnect")
        elif not was_up and is_up:
            self._display_endpoint_reconnects += 1
            log.info("Push display USB endpoint reconnected")

    def display_metrics(self) -> dict:
        metrics = self._display_pump.metrics()
        metrics["endpoint_drops"] = self._display_endpoint_drops
        metrics["endpoint_reconnects"] = self._display_endpoint_reconnects
        metrics["push_midi_reconnects"] = self._push_midi_reconnects
        return metrics

    def poll(self) -> bool:
        """Owner-thread maintenance; reconnect Push MIDI after a USB disturbance."""
        if not self._push_midi_disconnected:
            return False
        now = time.monotonic()
        if now < self._push_midi_retry_at:
            return False
        self._push_midi_retry_at = now + 1.0
        for attribute in ("midi_in_port", "midi_out_port"):
            port = getattr(self.push, attribute, None)
            if port is not None:
                try:
                    port.close()
                except Exception:
                    pass
                setattr(self.push, attribute, None)
        ok = True
        for configure in (self.push.configure_midi_in, self.push.configure_midi_out):
            try:
                configure()
            except Exception as exc:
                ok = False
                log.warning("Push MIDI reconnect failed: %s", exc)
        if ok:
            self._push_midi_reconnects += 1
            self._push_midi_disconnected = False
        return ok

    def close(self) -> None:
        self._display_pump.close()
        try:
            self.push.stop_active_sensing_thread()
        except Exception:
            pass
        # Release the Push MIDI out handle too, so a restart in the same process can reopen it.
        port = getattr(self.push, "midi_out_port", None)
        if port is not None:
            try:
                port.close()
            except Exception:
                pass
            self.push.midi_out_port = None
