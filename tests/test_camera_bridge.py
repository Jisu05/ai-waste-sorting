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
