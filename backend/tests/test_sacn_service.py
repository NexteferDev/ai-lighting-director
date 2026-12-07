import unittest

from app.sacn_service import OutputServiceError, SacnOutput, SacnSettings


def hunter_fixture(fixture_id="hunter-01", start_address=130):
    return {
        "id": fixture_id,
        "name": "Hunter 300",
        "profile": "Hunter 300",
        "mode_channels": 16,
        "universe": 1,
        "start_address": start_address,
        "channel_map_status": "verified",
        "patch_status": "verified",
    }


class FakeUniverse:
    def __init__(self):
        self.multicast = False
        self.dmx_data = tuple([0] * 512)


class FakeSender:
    def __init__(self, **kwargs):
        self.options = kwargs
        self.outputs = {}
        self.activated = []
        self.deactivated = []
        self.events = []
        self.activation_returns = {}
        self.fail_activation = False
        self.started = False
        self.stopped = False

    def __getitem__(self, universe):
        self.events.append(("lookup", universe))
        return self.outputs.get(universe)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def activate_output(self, universe):
        self.events.append(("activate", universe))
        self.activated.append(universe)
        self.outputs[universe] = FakeUniverse()
        if self.fail_activation:
            raise RuntimeError("simulated failure after activation")
        self.activation_returns[universe] = None
        return None

    def deactivate_output(self, universe):
        self.events.append(("deactivate", universe))
        self.deactivated.append(universe)
        self.outputs.pop(universe, None)


class SacnOutputTests(unittest.TestCase):
    def setUp(self):
        self.senders = []

        def sender_factory(**kwargs):
            sender = FakeSender(**kwargs)
            self.senders.append(sender)
            return sender

        self.service = SacnOutput(
            [hunter_fixture()],
            SacnSettings(
                bind_address="127.0.0.1",
                universe=1,
                fps=40,
                multicast=True,
                pan_initial=0x3456,
                tilt_initial=0x789A,
                safe_interval=0,
            ),
            sender_factory=sender_factory,
        )
        self.service.start()

    def tearDown(self):
        self.service.close()

    def test_sender_starts_persistent_and_output_stays_disabled(self):
        self.assertEqual(len(self.senders), 1)
        self.assertTrue(self.senders[0].started)
        self.assertFalse(self.service.status()["output_enabled"])
        self.assertEqual(self.senders[0].activated, [])

    def test_relative_channel_maps_to_correct_zero_based_dmx_slot(self):
        values = self.service.update_channels("hunter-01", {1: 77, 2: 105, 10: 128})
        self.assertEqual(values["channels"][1], 77)
        self.assertEqual(values["channels"][2], 105)
        buffer = self.service.universe_buffer(1)["channels"]
        self.assertEqual(len(buffer), 512)
        self.assertEqual(buffer[129], 77)
        self.assertEqual(buffer[130], 105)
        self.assertEqual(buffer[138], 128)
        self.assertEqual(buffer[128], 0)

    def test_pan_tilt_are_encoded_as_coarse_and_fine_bytes(self):
        values = self.service.update_position("hunter-01", pan=0x1234, tilt=0xABCD)
        self.assertEqual(values["pan"], 0x1234)
        self.assertEqual(values["tilt"], 0xABCD)
        buffer = self.service.universe_buffer(1)["channels"]
        self.assertEqual(buffer[138:142], [0x12, 0x34, 0xAB, 0xCD])

    def test_enable_sets_safe_values_without_overwriting_other_channels(self):
        self.service.update_channels("hunter-01", {1: 92, 2: 105, 3: 200})
        status = self.service.enable()
        self.assertTrue(status["output_enabled"])
        self.assertEqual(status["active_universes"], [1])
        sender = self.senders[0]
        self.assertIsNone(sender.activation_returns[1])
        self.assertLess(sender.events.index(("activate", 1)), sender.events.index(("lookup", 1)))
        values = self.service.fixture_values("hunter-01")
        self.assertEqual(values["channels"][1], 92)
        self.assertEqual(values["channels"][2], 0)
        self.assertEqual(values["channels"][3], 0)
        self.assertEqual(values["pan"], 0x3456)
        self.assertEqual(values["tilt"], 0x789A)
        self.assertEqual(values["channels"][15], 0)
        self.assertEqual(values["channels"][16], 0)

    def test_failed_activation_rolls_back_universe_even_when_activate_raises(self):
        sender = FakeSender()
        sender.fail_activation = True
        service = SacnOutput(
            [hunter_fixture()],
            SacnSettings(safe_interval=0),
            sender_factory=lambda **_: sender,
        )
        service.start()
        try:
            with self.assertRaises(OutputServiceError):
                service.enable()
            status = service.status()
            self.assertFalse(status["output_enabled"])
            self.assertEqual(status["active_universes"], [])
            self.assertEqual(sender.deactivated, [1])
            self.assertEqual(sender.outputs, {})
        finally:
            service.close()

    def test_blackout_preserves_position_and_other_channels(self):
        self.service.update_channels("hunter-01", {1: 44, 2: 105, 3: 170, 9: 81, 10: 12})
        self.service.blackout()
        values = self.service.fixture_values("hunter-01")
        self.assertEqual(values["channels"][1], 44)
        self.assertEqual(values["channels"][2], 0)
        self.assertEqual(values["channels"][3], 0)
        self.assertEqual(values["channels"][9], 81)
        self.assertEqual(values["channels"][10], 12)

    def test_disable_transmits_safe_values_then_deactivates_output(self):
        self.service.enable()
        self.service.update_channels("hunter-01", {2: 105, 3: 120})
        status = self.service.disable()
        self.assertFalse(status["output_enabled"])
        self.assertEqual(self.senders[0].deactivated, [1])
        values = self.service.fixture_values("hunter-01")
        self.assertEqual(values["channels"][2], 0)
        self.assertEqual(values["channels"][3], 0)

    def test_reset_lamp_and_unverified_strobe_values_are_rejected(self):
        with self.assertRaises(ValueError):
            self.service.update_channels("hunter-01", {15: 1})
        with self.assertRaises(ValueError):
            self.service.update_channels("hunter-01", {16: 1})
        with self.assertRaises(ValueError):
            self.service.update_channels("hunter-01", {2: 50})

    def test_unverified_fixture_cannot_be_controlled(self):
        fixture = hunter_fixture("hunter-02", 146)
        fixture["patch_status"] = "planned"
        service = SacnOutput([fixture], sender_factory=lambda **_: FakeSender())
        with self.assertRaises(ValueError):
            service.fixture_values("hunter-02")

    def test_overlapping_fixture_patches_are_rejected(self):
        second = hunter_fixture("hunter-02", 145)
        with self.assertRaisesRegex(ValueError, "overlap"):
            SacnOutput([hunter_fixture(), second], sender_factory=lambda **_: FakeSender())

    def test_disable_blocks_concurrent_updates_while_safe_state_is_transmitted(self):
        self.service.enable()
        self.service._disabling = True
        try:
            with self.assertRaises(OutputServiceError):
                self.service.update_channels("hunter-01", {2: 105})
        finally:
            self.service._disabling = False


if __name__ == "__main__":
    unittest.main()
