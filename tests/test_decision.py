import unittest
from waste_sorter.decision import Item, Decision, Gate, Voter, assess, merge_same_bin

class PolicyTests(unittest.TestCase):
    def test_examples(self):
        paper = Item('cardboard', .95, 'paper')
        plastic = Item('plastic', .95, 'recycling')
        can = Item('can', .95, 'recycling')
        unknown = Item('unknown', .42)
        cases = [([plastic], 'READY', 'recycling'),
                 ([paper, paper], 'READY', 'paper'),
                 ([plastic, can], 'READY', 'recycling'),
                 ([paper, plastic], 'ERROR_MIXED_WASTE', None),
                 ([unknown], 'UNSURE', 'general'),
                 ([plastic, unknown], 'UNSURE', 'general'),
                 ([paper, plastic, unknown], 'ERROR_MIXED_WASTE', None)]
        for items, status, category in cases:
            with self.subTest(status=status, items=items):
                result = assess(items, True, False, .8)
                self.assertEqual((result.status, result.category), (status, category))

    def test_detection_and_special_streams(self):
        self.assertEqual(assess([], True, True, .8).status, 'EMPTY')
        self.assertEqual(assess([], False, False, .8).status, 'WARNING_DETECTION')
        self.assertEqual(assess([Item('battery', .95, unsupported=True)], True, False, .8).status, 'ERROR_UNSUPPORTED')
        self.assertEqual(assess([Item('unknown', .4)], False, False, .8).status, 'WARNING_DETECTION')

    def test_threshold_is_configurable(self):
        obj = [Item('paper', .75, 'paper')]
        self.assertEqual(assess(obj, True, False, .8).status, 'UNSURE')
        self.assertEqual(assess(obj, True, False, .7).status, 'READY')

class TemporalTests(unittest.TestCase):
    def setUp(self):
        self.g = Gate(dict(stable_frames=2, stable_seconds=.5,
                           max_gap_seconds=2, empty_reset_seconds=1))

    def test_fresh_recheck_latch_and_empty_reset(self):
        d = Decision('UNSURE', 'general')
        self.assertIsNone(self.g.update(d, 'batch', 0)[1])
        self.assertIsNone(self.g.update(d, 'batch', .6)[1])
        self.assertEqual(self.g.update(d, 'batch', .8)[1], 'general')
        self.assertIsNone(self.g.update(d, 'batch', 1)[1])
        self.g.update(Decision('EMPTY'), (), 1.1)
        self.g.update(Decision('EMPTY'), (), 2.2)
        self.assertFalse(self.g.latched)

    def test_change_or_veto_cancels_pending_event(self):
        d = Decision('READY', 'paper')
        self.g.update(d, 'batch', 0)
        self.g.update(d, 'batch', .6)
        self.assertIsNone(self.g.update(d, 'changed', .8)[1])
        self.g.update(Decision('ERROR_MIXED_WASTE'), 'changed', 1)
        self.assertIsNone(self.g.update(d, 'changed', 1.2)[1])

    def test_fault_requires_clearance(self):
        self.g.fault()
        for t in [0, .6, .8]:
            self.assertIsNone(self.g.update(Decision('READY', 'paper'), 'batch', t)[1])

class VoterTest(unittest.TestCase):
    def test_majority_label_is_locked_until_motion(self):
        v = Voter(4)
        box = (10, 10, 50, 50)
        frames = [[(box, 'plastic_bottle', .8)], [(box, 'glass_bottle', .6)],
                  [(box, 'plastic_bottle', .7)], [((11, 10, 51, 50), 'plastic_bottle', .9)]]
        for f in frames[:3]:
            self.assertFalse(v.update(f, False)[1])
        out, locked = v.update(frames[3], False)
        self.assertTrue(locked)
        self.assertEqual([o[1] for o in out], ['plastic_bottle'])
        self.assertEqual(v.update([(box, 'glass_bottle', .99)], False)[0], out)
        self.assertFalse(v.update([(box, 'glass_bottle', .99)], True)[1])

    def test_rare_flicker_box_is_dropped(self):
        v = Voter(4)
        a, b = (10, 10, 50, 50), (200, 200, 260, 260)
        for f in [[(a, 'paper', .9), (b, 'film_wrapper', .2)], [(a, 'paper', .9)], [(a, 'paper', .9)]]:
            v.update(f, False)
        out, _ = v.update([(a, 'paper', .9)], False)
        self.assertEqual([o[1] for o in out], ['paper'])

class MergeTest(unittest.TestCase):
    RULES = {'metal_can': 'recycling', 'glass_bottle': 'recycling', 'paper': 'paper'}

    def test_same_bin_scores_combine_other_bin_is_dropped(self):
        box = (10, 10, 50, 50)
        out = merge_same_bin([(box, 'glass_bottle', .2), (box, 'metal_can', .7), (box, 'paper', .3)],
                             self.RULES.get)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0][1], 'metal_can')
        self.assertAlmostEqual(out[0][2], 1 - .3 * .8)

    def test_separate_objects_stay_separate(self):
        out = merge_same_bin([((0, 0, 10, 10), 'paper', .9), ((50, 50, 60, 60), 'paper', .8)], self.RULES.get)
        self.assertEqual(len(out), 2)

if __name__ == '__main__':
    unittest.main()
