"""Push 2 transport. Wraps push2-python behind a small interface.

NullTransport is used for dry-run / tests (no hardware). PushTransport owns the
official USB display + MIDI interface via push2-python and forwards pad/button/
encoder events to callbacks. Callbacks run on push2-python's rtmidi callback
thread: they must only enqueue, never touch app state or the Push.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable

from .config import LOCAL_PUSH2_PATH, to_push_color

log = logging.getLogger(__name__)


class NullTransport:
    """No hardware. Records nothing; safe for tests and dry-run."""

    def on_pad(self, cb: Callable) -> None: self._pad_cb = cb
    def on_pad_released(self, cb: Callable) -> None: self._pad_released_cb = cb
    def on_button(self, cb: Callable) -> None: self._btn_cb = cb
    def on_button_released(self, cb: Callable) -> None: self._btn_released_cb = cb
    def on_encoder(self, cb: Callable) -> None: self._enc_cb = cb

    def set_pad_color(self, i: int, j: int, color: str) -> None: pass
    def set_button_color(self, name: str, color: str) -> None: pass
    def set_all_black(self) -> None: pass
    def display(self, frame) -> None: pass
    def close(self) -> None: pass

    _pad_cb: Callable | None = None
    _pad_released_cb: Callable | None = None
    _btn_cb: Callable | None = None
    _btn_released_cb: Callable | None = None
    _enc_cb: Callable | None = None


def _import_push2():
    try:
        import push2_python  # noqa: F401
        return push2_python
    except Exception:
        if LOCAL_PUSH2_PATH not in sys.path:
            sys.path.insert(0, LOCAL_PUSH2_PATH)
        import push2_python

        return push2_python


class PushTransport:
    def __init__(self, use_user_midi_port: bool = False, run_simulator: bool = False) -> None:
        push2_python = _import_push2()
        self._p2p = push2_python
        self.push = push2_python.Push2(
            use_user_midi_port=use_user_midi_port, run_simulator=run_simulator
        )
        try:
            # The first configure_midi() call in Push2.__init__ may be rate-limited;
            # open MIDI out directly so the initial LED batch is not silently dropped.
            self.push.configure_midi_out()
        except push2_python.Push2MIDIeviceNotFound:
            log.debug("Push 2 MIDI output is unavailable during startup")
        self._pad_cb: Callable | None = None
        self._pad_released_cb: Callable | None = None
        self._btn_cb: Callable | None = None
        self._btn_released_cb: Callable | None = None
        self._enc_cb: Callable | None = None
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

    def on_pad(self, cb: Callable) -> None: self._pad_cb = cb
    def on_pad_released(self, cb: Callable) -> None: self._pad_released_cb = cb
    def on_button(self, cb: Callable) -> None: self._btn_cb = cb
    def on_button_released(self, cb: Callable) -> None: self._btn_released_cb = cb
    def on_encoder(self, cb: Callable) -> None: self._enc_cb = cb

    def set_pad_color(self, i: int, j: int, color: str) -> None:
        self.push.pads.set_pad_color((i, j), color=to_push_color(color))

    def set_button_color(self, name: str, color: str) -> None:
        self.push.buttons.set_button_color(name, color=to_push_color(color))

    def set_all_black(self) -> None:
        self.push.pads.set_all_pads_to_black()

    def display(self, frame) -> None:
        self.push.display.display_frame(
            frame, input_format=self._p2p.constants.FRAME_FORMAT_BGR565
        )

    def close(self) -> None:
        try:
            self.push.stop_active_sensing_thread()
        except Exception:
            pass
