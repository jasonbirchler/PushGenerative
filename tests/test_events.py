import threading
import unittest

from pushgen.core.events import (
    ButtonPressed,
    PadPressed,
    drain_into,
    make_queue,
)


class TestQueue(unittest.TestCase):
    def test_fifo_order(self):
        q = make_queue()
        q.put(PadPressed(0, 1, 100))
        q.put(ButtonPressed("Play"))
        q.put(PadPressed(1, 2, 7))
        seen = []
        drain_into(q, seen.append)
        self.assertEqual(
            seen,
            [PadPressed(0, 1, 100), ButtonPressed("Play"), PadPressed(1, 2, 7)],
        )

    def test_drain_returns_count_and_empties(self):
        q = make_queue()
        for i in range(3):
            q.put(PadPressed(0, 0, i))
        self.assertEqual(drain_into(q, lambda e: None), 3)
        self.assertEqual(drain_into(q, lambda e: None), 0)

    def test_cross_thread_enqueue(self):
        q = make_queue()
        seen = []

        def producer():
            for i in range(50):
                q.put(PadPressed(i, 0, 0))

        t = threading.Thread(target=producer)
        t.start()
        t.join()
        drain_into(q, seen.append)
        self.assertEqual([e.i for e in seen], list(range(50)))


if __name__ == "__main__":
    unittest.main()
