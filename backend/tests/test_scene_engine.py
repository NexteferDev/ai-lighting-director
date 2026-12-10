import unittest
from app.scene_engine import Scene, Cue, interpolate

class SceneTests(unittest.TestCase):
    def test_blocked_channels(self):
        for channel in (15, 16, 17):
            with self.assertRaises(ValueError):
                Scene("unsafe", {"hunter-01": {channel: 255}})

    def test_incomplete_position(self):
        with self.assertRaises(ValueError):
            Scene("partial", {"hunter-01": {10: 12}})

    def test_fade(self):
        a = Scene("a", {"hunter-01": {10: 0, 11: 255, 3: 0, 1: 10}})
        b = Scene("b", {"hunter-01": {10: 1, 11: 1, 3: 200, 1: 70}})
        self.assertEqual(interpolate(a,b,.5)["hunter-01"], {10: 1, 11: 0, 3: 100, 1: 70})

    def test_invalid_duration(self):
        s = Scene("a", {"hunter-01": {3: 0}})
        for hold in (-1, float("nan"), 301):
            with self.assertRaises(ValueError):
                Cue(s, hold, 1)

if __name__ == "__main__":
    unittest.main()
