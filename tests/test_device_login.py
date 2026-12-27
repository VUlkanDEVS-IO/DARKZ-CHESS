import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "client" / "r36s"))

from darkz_login import LoginController
from darkz_device_auth import DeviceLoginFlow


class FakeFlow:
    def __init__(self):
        self.started = 0
        self.events = []
        self.stopped = False

    def start(self):
        self.started += 1

    def shutdown(self):
        self.stopped = True

    def poll_event(self):
        return self.events.pop(0) if self.events else None


class DeviceLoginControllerTests(unittest.TestCase):
    def test_handheld_login_has_no_username_password_or_keyboard(self):
        flow = FakeFlow()
        controller = LoginController(flow=flow)
        self.assertFalse(hasattr(controller, "username"))
        self.assertFalse(hasattr(controller, "password"))
        self.assertFalse(hasattr(controller, "keyboard_rows"))
        self.assertEqual(flow.started, 1)

    def test_physical_b_restarts_device_authorization(self):
        flow = FakeFlow()
        controller = LoginController(flow=flow)
        action = controller.handle_event(SimpleNamespace(
            type=0x651, button=SimpleNamespace(button=1)
        ))
        self.assertEqual(action, "device_restart")
        self.assertEqual(flow.started, 2)

    def test_physical_a_does_not_open_a_virtual_keyboard(self):
        flow = FakeFlow()
        controller = LoginController(flow=flow)
        action = controller.handle_event(SimpleNamespace(
            type=0x651, button=SimpleNamespace(button=0)
        ))
        self.assertIsNone(action)
        self.assertEqual(flow.started, 1)

    def test_device_challenge_generates_square_qr_matrix(self):
        flow = FakeFlow()
        controller = LoginController(flow=flow)
        flow.events.append({
            "type": "challenge",
            "challenge": {
                "user_code": "ABCD-EFGH",
                "verification_uri_complete": "https://darkz-chess-api.enzolas140.workers.dev/device?code=ABCD-EFGH"
            }
        })
        self.assertIsNone(controller.poll())
        matrix = controller.qr_matrix
        self.assertGreaterEqual(len(matrix), 21)
        self.assertTrue(all(len(row) == len(matrix) for row in matrix))
        self.assertTrue(any(value for row in matrix for value in row))
        self.assertTrue(all(not value for row in matrix[:4] for value in row))
        self.assertIn("AGUARDANDO", controller.status)

    def test_authorized_event_is_forwarded_to_the_application(self):
        flow = FakeFlow()
        controller = LoginController(flow=flow)
        authorized = {"type": "authorized", "token": "a" * 43, "user": {"username": "DarkUser"}}
        flow.events.append(authorized)
        self.assertEqual(controller.poll(), authorized)


class QuietThread:
    def __init__(self, *args, **kwargs):
        self.started = False
    def start(self):
        self.started = True


class DeviceLoginFlowRestartTests(unittest.TestCase):
    def test_start_discards_queued_events_from_an_old_qr_challenge(self):
        with patch("darkz_device_auth.threading.Thread", QuietThread):
            flow = DeviceLoginFlow()
            flow._events.put({"type": "challenge", "challenge": {"user_code": "OLDCODE1"}})
            old_generation = flow._generation
            flow.start()
            self.assertGreater(flow._generation, old_generation)
            self.assertIsNone(flow.poll_event())
            flow.shutdown()


if __name__ == "__main__":
    unittest.main(verbosity=2)
