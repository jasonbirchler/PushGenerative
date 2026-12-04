import threading
import time
import unittest

from fakes import wait_until

from pushgen.transport import DisplayPump, PushTransport


class FakePort:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class FakePush:
    def __init__(self):
        self.midi_in_port = FakePort()
        self.midi_out_port = FakePort()
        self.in_calls = 0
        self.out_calls = 0

    def configure_midi_in(self):
        self.in_calls += 1

    def configure_midi_out(self):
        self.out_calls += 1


def make_transport(push):
    transport = PushTransport.__new__(PushTransport)
    transport.push = push
    transport._push_midi_disconnected = True
    transport._push_midi_retry_at = 0.0
    transport._push_midi_reconnects = 0
    return transport


class TestDisplayPump(unittest.TestCase):
    def test_sends_latest_frame_and_coalesces_backlog(self):
        sent = []
        first = threading.Event()
        release = threading.Event()

        def send(frame):
            sent.append(frame)
            first.set()
            release.wait(1.0)

        pump = DisplayPump(send)
        try:
            pump.put("a")
            self.assertTrue(first.wait(2.0))
            pump.put("b")
            pump.put("c")
            release.set()
            wait_until(lambda: pump.metrics()["sent"] == 2)
            self.assertEqual(pump.metrics()["sent"], 2)
            self.assertEqual(sent, ["a", "c"])
            self.assertGreaterEqual(pump.metrics()["coalesced"], 1)
        finally:
            release.set()
            pump.close()

    def test_send_failure_does_not_kill_worker(self):
        sent = []
        fail = threading.Event()
        fail.set()

        def send(frame):
            if fail.is_set():
                fail.clear()
                raise OSError("usb gone")
            sent.append(frame)

        pump = DisplayPump(send)
        try:
            pump.put("a")
            wait_until(lambda: pump.metrics()["errors"] == 1)
            pump.put("b")
            wait_until(lambda: sent == ["b"])
            self.assertEqual(pump.metrics()["sent"], 2)
        finally:
            pump.close()

    def test_close_stops_thread_and_ignores_late_frames(self):
        pump = DisplayPump(lambda frame: None)
        pump.put("a")
        wait_until(lambda: pump.metrics()["sent"] == 1)
        pump.close()
        pump.put("b")
        time.sleep(0.05)
        self.assertFalse(pump._thread.is_alive())
        self.assertEqual(pump.metrics()["sent"], 1)


class TestPushReconnect(unittest.TestCase):
    def test_poll_reopens_both_ports_after_disconnect(self):
        push = FakePush()
        old_in, old_out = push.midi_in_port, push.midi_out_port
        transport = make_transport(push)
        self.assertTrue(transport.poll())
        self.assertTrue(old_in.closed)
        self.assertTrue(old_out.closed)
        self.assertIsNone(push.midi_in_port)
        self.assertIsNone(push.midi_out_port)
        self.assertEqual((push.in_calls, push.out_calls), (1, 1))
        self.assertEqual(transport._push_midi_reconnects, 1)
        self.assertFalse(transport._push_midi_disconnected)

    def test_poll_retries_after_failed_reconnect(self):
        push = FakePush()
        push.configure_midi_in = lambda: (_ for _ in ()).throw(OSError("gone"))
        transport = make_transport(push)
        self.assertFalse(transport.poll())
        self.assertTrue(transport._push_midi_disconnected)
        self.assertEqual(transport._push_midi_reconnects, 0)

    def test_poll_is_noop_when_connected(self):
        push = FakePush()
        transport = make_transport(push)
        transport._push_midi_disconnected = False
        self.assertFalse(transport.poll())
        self.assertEqual(push.in_calls, 0)


if __name__ == "__main__":
    unittest.main()
