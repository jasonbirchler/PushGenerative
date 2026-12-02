import threading
import time
import unittest

from fakes import wait_until

from pushgen.transport import DisplayPump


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


if __name__ == "__main__":
    unittest.main()
