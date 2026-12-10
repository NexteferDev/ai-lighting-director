import unittest
from app.scene_engine import Scene, Cue
from app.transition_engine import curve, sample, CURVES

class TransitionTests(unittest.TestCase):
    def test_curves(self):
        for mode in CURVES:
            self.assertEqual(curve(1,mode),1)
            points=[curve(i/100,mode) for i in range(101)]
            self.assertEqual(points,sorted(points))
    def test_fade_then_hold(self):
        a=Scene("a",{"hunter-01":{1:10,2:0,3:0}})
        b=Scene("b",{"hunter-01":{1:70,2:105,3:200}})
        cue=Cue(b,3,2)
        self.assertEqual(sample(a,cue,.5,"linear")["fixtures"]["hunter-01"],{1:10,2:0,3:50})
        self.assertEqual(sample(a,cue,2)["fixtures"]["hunter-01"],b.fixtures["hunter-01"])
        self.assertFalse(sample(a,cue,2)["complete"])
        self.assertTrue(sample(a,cue,5)["complete"])
