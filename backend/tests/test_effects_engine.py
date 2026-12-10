"""Effects Engine regression tests. All hardware transmission is simulated."""
import unittest
import time
from math import isfinite

from app.effects_engine import EffectConfig, EffectRunner, KINDS
from app.sacn_service import OutputServiceError, SacnOutput, SacnSettings


def fixture():
    return {"id": "hunter-01", "profile": "Hunter 300", "name": "Hunter 300",
            "mode_channels": 16, "universe": 1, "start_address": 130,
            "channel_map_status": "verified", "patch_status": "verified"}


class FakeOutput:
    multicast = True
    dmx_data = tuple([0] * 512)


class FakeSender:
    def __init__(self):
        self.outputs = {}

    def start(self):
        pass

    def stop(self):
        pass

    def activate_output(self, universe):
        self.outputs[universe] = FakeOutput()

    def deactivate_output(self, universe):
        self.outputs.pop(universe, None)

    def __getitem__(self, universe):
        return self.outputs[universe]


class EffectMathTests(unittest.TestCase):
    def test_circle_and_ellipse_within_bounds(self):
        for kind in ("circle", "ellipse", "figure8", "sweep"):
            config = EffectConfig(kind, 32768, 32768, 4000, 2000, 8)
            points = [config.point(i / 20) for i in range(161)]
            self.assertTrue(all(28768 <= p <= 36768 and 30768 <= t <= 34768
                                for p, t in points))
            self.assertEqual(points[0], points[-1])
            self.assertGreater(len(set(points)), 20)

    def test_all_patterns_repeat_and_stay_in_range(self):
        for kind in KINDS:
            config = EffectConfig(kind, 32768, 32768, 32767, 32767, 20)
            points = [config.point(i / 40) for i in range(801)]
            self.assertEqual(points[0], points[-1])
            self.assertTrue(all(0 <= p <= 65535 and 0 <= t <= 65535 for p,t in points))
            self.assertGreater(len(set(points)), 20)

    def test_shared_clock_and_mirror(self):
        a, b = EffectRunner(), EffectRunner()
        a.start(EffectConfig("circle", 32768, 32768), 10)
        b.start(EffectConfig("circle", 32768, 32768, invert_pan=True), 10)
        for now in (11, 12, 13):
            p, t = a.next_point(now)
            q, u = b.next_point(now)
            self.assertEqual(p + q, 65536)
            self.assertEqual(t, u)

    def test_sweep_tilt_remains_centered(self):
        config = EffectConfig("sweep", 30000, 31000, 1000, 1200, 4)
        self.assertTrue(all(config.point(i / 20)[1] == 31000 for i in range(80)))

    def test_edge_clamping(self):
        config = EffectConfig("ellipse", 65535, 0, 8192, 8192, 5)
        for i in range(100):
            pan, tilt = config.point(i / 20)
            self.assertTrue(0 <= pan <= 65535)
            self.assertTrue(0 <= tilt <= 65535)

    def test_invalid_parameters_are_rejected(self):
        for kwargs in (
            {"kind": "lamp"}, {"radius_pan": -1}, {"radius_tilt": 32768},
            {"period_seconds": 0}, {"period_seconds": float("nan")},
            {"center_pan": 70000}, {"radius_pan": True},
        ):
            options = dict(kind="circle", center_pan=32768, center_tilt=32768)
            options.update(kwargs)
            with self.assertRaises(ValueError):
                EffectConfig(**options)

    def test_runner_determinism_and_stop(self):
        current = [10.0]
        runner = EffectRunner(clock=lambda: current[0])
        self.assertIsNone(runner.next_point())
        runner.start(EffectConfig("figure8", 32768, 32768))
        initial = runner.next_point()
        self.assertIsNone(runner.next_point())
        current[0] += 1
        self.assertNotEqual(runner.next_point(), initial)
        runner.stop()
        self.assertIsNone(runner.next_point())
        self.assertFalse(runner.status()["active"])


class EffectIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.sender = FakeSender()
        self.service = SacnOutput(
            [fixture()], SacnSettings(fps=40, safe_interval=0),
            sender_factory=lambda **_: self.sender,
        )
        self.service.start()

    def tearDown(self):
        self.service.close()

    def test_cannot_start_without_explicit_output_enable(self):
        with self.assertRaises(OutputServiceError):
            self.service.start_effect("hunter-01", "circle", 800, 800, 10)
        self.assertFalse(self.service.effect_status("hunter-01")["active"])
        self.assertEqual(self.sender.outputs, {})

    def test_effect_only_changes_position_and_manual_preempts(self):
        self.service.enable()
        self.service.update_channels("hunter-01", {1: 70, 4: 22, 5: 17})
        before = self.service.universe_buffer(1)["channels"][:]
        self.service.start_effect("hunter-01", "ellipse", 400, 300, 2)
        time.sleep(.10)
        after = self.service.universe_buffer(1)["channels"]
        for index in range(512):
            if 138 <= index <= 141:
                continue
            self.assertEqual(before[index], after[index])
        self.assertTrue(self.service.effect_status("hunter-01")["active"])
        self.service.update_position("hunter-01", 40000, 30000)
        self.assertFalse(self.service.effect_status("hunter-01")["active"])

    def test_blackout_stops_effect_without_changing_position_slots(self):
        self.service.enable()
        self.service.start_effect("hunter-01", "sweep", 200, 100, 3)
        time.sleep(.05)
        self.service.blackout()
        self.assertFalse(self.service.effect_status("hunter-01")["active"])
        first = self.service.universe_buffer(1)["channels"][138:142]
        time.sleep(.10)
        self.assertEqual(first, self.service.universe_buffer(1)["channels"][138:142])
        values = self.service.fixture_values("hunter-01")["channels"]
        self.assertEqual(values[2], 0)
        self.assertEqual(values[3], 0)

    def test_disable_stops_and_does_not_resume_after_reenable(self):
        self.service.enable()
        self.service.start_effect("hunter-01", "figure8", 500, 500, 4)
        self.service.disable()
        self.assertFalse(self.service.effect_status("hunter-01")["active"])
        self.service.enable()
        self.assertFalse(self.service.effect_status("hunter-01")["active"])

    def test_effect_does_not_touch_reset_or_lamp(self):
        self.service.enable()
        self.service.start_effect("hunter-01", "circle", 300, 300, 5)
        time.sleep(.06)
        values = self.service.fixture_values("hunter-01")["channels"]
        self.assertEqual(values[15], 0)
        self.assertEqual(values[16], 0)


if __name__ == "__main__":
    unittest.main()
