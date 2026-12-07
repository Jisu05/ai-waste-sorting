import unittest

from arduino.camera_bridge import indicator_for_scene, route_for_event


class CameraBridgeTests(unittest.TestCase):
    def test_multiple_items_block_display_and_motor_route(self):
        event = {"status": "UNSURE", "command": "general", "complete": True,
                 "empty": False, "detected_count": 2, "foreground_count": 2,
                 "observed_at": 9.0}
        self.assertEqual(indicator_for_scene(event), "T")
        self.assertIsNone(route_for_event(event, now=10.0))

    def test_second_foreground_region_blocks_under_detected_scene(self):
        event = {"status": "UNSURE", "command": "general", "complete": True,
                 "empty": False, "detected_count": 1, "foreground_count": 2,
                 "observed_at": 9.0}
        self.assertEqual(indicator_for_scene(event), "T")
        self.assertIsNone(route_for_event(event, now=10.0))

    def test_single_stable_unsure_item_uses_general_fallback(self):
        event = {"status": "UNSURE", "command": "general", "complete": True,
                 "empty": False, "detected_count": 1, "foreground_count": 1,
                 "observed_at": 9.0}
        self.assertEqual(indicator_for_scene(event), "Y")
        self.assertEqual(route_for_event(event, now=10.0), "G")
        event["complete"] = False
        self.assertIsNone(route_for_event(event, now=10.0))
        event["complete"] = True
        self.assertIsNone(route_for_event(event, now=12.1))

    def test_empty_and_errors_do_not_sort(self):
        self.assertEqual(indicator_for_scene({"empty": True}), "I")
        event = {"status": "ERROR_UNSUPPORTED", "command": "general", "complete": True,
                 "empty": False, "detected_count": 1, "foreground_count": 1,
                 "observed_at": 9.0}
        self.assertEqual(indicator_for_scene(event), "E")
        self.assertIsNone(route_for_event(event, now=10.0))

    def test_verified_single_item_route_stays_available(self):
        event = {"status": "READY", "command": "paper", "complete": True,
                 "empty": False, "detected_count": 1, "foreground_count": 1,
                 "observed_at": 9.0}
        self.assertEqual(route_for_event(event, now=10.0), "P")


if __name__ == "__main__":
    unittest.main()


class LevelControllerTests(unittest.TestCase):
    def test_learns_direction_then_levels_and_sets_zero(self):
        from arduino.camera_bridge import LevelController
        c = LevelController(tolerance_px=2.0, settle_seconds=0.8, samples=1)
        # '+' happens to move the edge down by 3 px (sign -1); flap is 6 px high.
        self.assertEqual(c.decide(6.0, 0, observed_at=10), "+")
        c.motion_done(11)
        self.assertIsNone(c.decide(9.0, 10, observed_at=11.5))  # not settled yet
        self.assertEqual(c.decide(9.0, 10, observed_at=12), "-")  # learned: '+' raised it
        c.motion_done(13)
        self.assertEqual(c.decide(6.0, 0, observed_at=14), "-")
        c.motion_done(15)
        self.assertEqual(c.decide(3.0, -10, observed_at=16), "-")
        c.motion_done(17)
        self.assertEqual(c.decide(0.2, -20, observed_at=18), "Z")
        self.assertIsNone(c.decide(0.2, 0, observed_at=19))

    def test_stops_after_overshooting_zero(self):
        from arduino.camera_bridge import LevelController
        c = LevelController(tolerance_px=2.0, settle_seconds=0.8, samples=1)
        self.assertEqual(c.decide(12.0, 0, observed_at=10), "+")  # '+' lowers the edge (sign -1)
        c.motion_done(11)
        self.assertEqual(c.decide(4.0, 10, observed_at=12), "+")
        c.motion_done(13)
        self.assertEqual(c.decide(-4.0, 20, observed_at=14), "Z")  # crossed zero: accept, no hunting

    def test_gives_up_when_nothing_changes(self):
        from arduino.camera_bridge import LevelController
        c = LevelController(tolerance_px=2.0, max_nudges=3, settle_seconds=0.8, samples=1)
        out = []
        for k in range(6):
            out.append(c.decide(5.0, 0, observed_at=10 + 2 * k))
            c.motion_done(11 + 2 * k)
        self.assertEqual(out, ["+", "+", "+", None, None, None])
        self.assertTrue(c.gave_up)


    def test_median_ignores_one_bumped_reading(self):
        from arduino.camera_bridge import LevelController
        c = LevelController(samples=3)
        self.assertIsNone(c.decide(0.2, 10, observed_at=10))
        self.assertIsNone(c.decide(7.0, 10, observed_at=10.5))  # desk bumped
        self.assertEqual(c.decide(0.4, 10, observed_at=11), "Z")
