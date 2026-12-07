"""Motion Planner regression tests; never starts a real sACN sender."""
import unittest
import threading
import time

from app.motion_engine import MotionPlanner, encode16
from app.sacn_service import SacnOutput, SacnSettings


def hunter_fixture():
    return {
        "id": "hunter-01", "name": "Hunter 300", "profile": "Hunter 300",
        "mode_channels": 16, "universe": 1, "start_address": 130,
        "channel_map_status": "verified", "patch_status": "verified",
    }


class FakeSender:
    def __init__(self):
        self.activated = []
        self.outputs = {}

    def start(self):
        pass

    def stop(self):
        pass

    def activate_output(self, universe):
        self.activated.append(universe)
        self.outputs[universe] = FakeUniverse()

    def deactivate_output(self, universe):
        self.outputs.pop(universe, None)

    def __getitem__(self, universe):
        return self.outputs[universe]


class FakeUniverse:
    def __init__(self):
        self.multicast = False
        self.dmx_data = tuple([0] * 512)


class MotionPlannerTests(unittest.TestCase):
    def test_encode16_boundaries(self):
        self.assertEqual(encode16(0xABCD), (0xAB, 0xCD))
        self.assertEqual(encode16(0), (0, 0))
        self.assertEqual(encode16(65535), (255, 255))
        for value in (-1, 65536, True):
            with self.assertRaises(ValueError):
                encode16(value)

    def test_direct_mode_has_no_interpolation(self):
        planner = MotionPlanner()
        planner.configure(mode="direct")
        planner.target(12345, 45678)
        self.assertTrue(planner.advance(.025))
        self.assertEqual(planner.snapshot()["commanded_pan"], 12345)
        self.assertEqual(planner.snapshot()["commanded_tilt"], 45678)

    def test_smooth_accelerates_and_brakes(self):
        planner = MotionPlanner()
        planner.target(58000, 8000)
        previous = planner.snapshot()["commanded_pan"]
        velocities = []
        for _ in range(700):
            planner.advance(.025)
            current = planner.snapshot()["commanded_pan"]
            self.assertGreaterEqual(current, previous)
            self.assertLessEqual(current, 58000)
            previous = current
            velocities.append(planner.pan.velocity)
        self.assertEqual(previous, 58000)
        self.assertEqual(planner.snapshot()["commanded_tilt"], 8000)
        self.assertGreater(max(velocities), velocities[0])
        self.assertAlmostEqual(velocities[-1], 0)

    def test_latest_target_wins_without_queue(self):
        planner = MotionPlanner()
        planner.target(65535)
        planner.advance(.025)
        planner.target(20000)
        for _ in range(800):
            planner.advance(.025)
        self.assertEqual(planner.snapshot()["commanded_pan"], 20000)

    def test_cancel_stops_without_sending_old_target(self):
        planner = MotionPlanner()
        planner.target(65535)
        planner.advance(.025)
        planner.cancel()
        position = planner.snapshot()["commanded_pan"]
        for _ in range(10):
            planner.advance(.025)
        self.assertEqual(position, planner.snapshot()["commanded_pan"])

    def test_cinematic_slower_than_smooth(self):
        fast, slow = MotionPlanner(), MotionPlanner()
        slow.configure(mode="cinematic")
        fast.target(65535)
        slow.target(65535)
        for _ in range(20):
            fast.advance(.025)
            slow.advance(.025)
        self.assertGreater(fast.snapshot()["commanded_pan"], slow.snapshot()["commanded_pan"])

    def test_configuration_and_mode_switch_preserve_commanded_position(self):
        planner = MotionPlanner()
        planner.target(50000)
        planner.advance(.025)
        before = planner.snapshot()["commanded_pan"]
        planner.configure(mode="cinematic", speed=25, acceleration=20, smoothness=95)
        self.assertEqual(planner.snapshot()["commanded_pan"], before)
        planner.advance(.025)
        self.assertLess(abs(planner.snapshot()["commanded_pan"] - before), 2000)
        for invalid in (-1, 101, 5.5, True):
            with self.assertRaises(ValueError):
                planner.configure(speed=invalid)
        with self.assertRaises(ValueError):
            planner.configure(mode="unknown")

    def test_monotonic_clock_metric_not_physical_telemetry(self):
        now = [1.0]
        planner = MotionPlanner(clock=lambda: now[0])
        planner.target(65000)
        now[0] = 1.025
        planner.advance(.025, now=now[0])
        snapshot = planner.snapshot()
        self.assertEqual(snapshot["position_is_measured"], False)
        self.assertAlmostEqual(snapshot["internal_target_to_first_step_ms"], 25.0)


class MotionIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.sender = FakeSender()
        self.service = SacnOutput(
            [hunter_fixture()],
            SacnSettings(fps=40, safe_interval=0),
            sender_factory=lambda **_: self.sender,
        )
        # Do not start the sender or any real networking thread in unit tests.

    def test_position_updates_without_output_remain_safe(self):
        self.service.update_position("hunter-01", 0x1234, 0xABCD)
        slots = self.service.universe_buffer(1)["channels"]
        self.assertEqual(slots[138:142], [0x12, 0x34, 0xAB, 0xCD])
        self.assertFalse(self.service.status()["output_enabled"])
        self.assertEqual(self.sender.activated, [])

    def test_motion_configuration_is_independent_of_optical_channels(self):
        self.service.update_channels("hunter-01", {1: 85, 4: 127, 5: 62})
        before = self.service.universe_buffer(1)["channels"][:]
        changed = self.service.configure_motion("hunter-01", mode="cinematic", speed=25)
        after = self.service.universe_buffer(1)["channels"]
        self.assertEqual(before, after)
        self.assertEqual(changed["mode"], "cinematic")
        self.assertEqual(changed["speed"], 25)
        self.assertEqual(changed["output_enabled"], False)

    def test_blackout_cancels_pending_motion_targets(self):
        self.service.update_position("hunter-01", 65535, 65535)
        self.service.blackout()
        snapshot = self.service.motion_status("hunter-01")
        self.assertEqual(snapshot["target_pan"], snapshot["commanded_pan"])
        self.assertEqual(snapshot["target_tilt"], snapshot["commanded_tilt"])

    def test_disable_does_not_activate_universe(self):
        self.service.disable()
        self.assertFalse(self.service.status()["output_enabled"])
        self.assertEqual(self.sender.activated, [])


class ActiveMotionWorkerTests(unittest.TestCase):
    """Tests the real planner thread using an in-memory sender, never network IO."""

    def setUp(self):
        self.fake = FakeSender()
        self.service = SacnOutput(
            [hunter_fixture()],
            SacnSettings(fps=40, safe_interval=0),
            sender_factory=lambda **_: self.fake,
        )
        self.service.start()
        self.service.enable()

    def tearDown(self):
        self.service.close()

    def wait_for(self, condition, timeout=1.5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if condition():
                return True
            time.sleep(.01)
        return False

    def test_worker_reaches_target_and_preserves_optical_channels(self):
        self.service.configure_motion("hunter-01", mode="direct")
        self.service.update_channels("hunter-01", {1: 87, 4: 43, 5: 22})
        self.service.update_position("hunter-01", 0x1234, 0x5678)
        self.assertTrue(self.wait_for(lambda:
            self.service.motion_status("hunter-01")["commanded_pan"] == 0x1234
        ))
        buffer = self.service.universe_buffer(1)["channels"]
        self.assertEqual(buffer[138:142], [0x12, 0x34, 0x56, 0x78])
        self.assertEqual([buffer[129], buffer[132], buffer[133]], [87, 43, 22])
        self.assertGreater(self.service.motion_status("hunter-01")["ticks"], 0)

    def test_disable_cancels_pending_motion_and_stops_new_frames(self):
        self.service.configure_motion("hunter-01", mode="cinematic")
        self.service.update_position("hunter-01", 65535, 0)
        self.assertTrue(self.wait_for(lambda:
            self.service.motion_status("hunter-01")["ticks"] >= 2
        ))
        self.service.disable()
        before = self.service.universe_buffer(1)["channels"][138:142]
        self.assertFalse(self.service.motion_status("hunter-01")["output_enabled"])
        time.sleep(.12)
        after = self.service.universe_buffer(1)["channels"][138:142]
        self.assertEqual(before, after)
        self.assertEqual(self.fake.outputs, {})

    def test_concurrent_targets_replace_outdated_positions(self):
        self.service.configure_motion("hunter-01", mode="direct")
        workers = [threading.Thread(target=self.service.update_position,
                    args=("hunter-01", value, 5000)) for value in range(10000, 20000, 500)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        self.service.update_position("hunter-01", 0xABCD, 0x1234)
        self.assertTrue(self.wait_for(lambda:
            self.service.motion_status("hunter-01")["commanded_pan"] == 0xABCD
        ))
        self.assertEqual(self.service.universe_buffer(1)["channels"][138:142],
                         [0xAB, 0xCD, 0x12, 0x34])



if __name__ == "__main__":
    unittest.main()
