"""Runtime dependencies imported by push2-python's local source checkout.

The app loads push2-python through ``sys.path`` rather than installing it as a package, so
its requirements do not trigger package-manager dependency resolution. Keep its imported
USB and simulator stack in the project lock to prevent hardware startup failures.
"""

import importlib.util
import unittest


class TestPush2RuntimeDependencies(unittest.TestCase):
    def test_pyusb_and_push2_simulator_imports_are_locked(self):
        import usb.core

        self.assertIsNotNone(usb.core)
        for module in ("flask", "flask_socketio", "eventlet"):
            with self.subTest(module=module):
                self.assertIsNotNone(importlib.util.find_spec(module))


if __name__ == "__main__":
    unittest.main()
