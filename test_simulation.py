import json
import time
import unittest

from ai_vision_publisher import EyeClosure, Mission, TARGETS, in_polygon, utc_now
from minecraft_dt_subscriber import choose_state, decode_notification, mode_from_chat, valid_sample


class SimulationTests(unittest.TestCase):
    def test_mission_requires_release_and_order(self):
        mission = Mission()
        mission.start(10)
        mission.update(10.5, TARGETS[1], True, True)
        self.assertEqual(mission.target, 0)
        mission.update(10.8, TARGETS[1], False, True)
        mission.update(11, TARGETS[0], True, True)
        mission.update(11.5, TARGETS[1], True, True)
        self.assertEqual(mission.target, 1)
        mission.update(12, TARGETS[1], False, True)
        mission.update(13, TARGETS[1], True, True)
        self.assertEqual(mission.status, "passed")

    def test_mission_times_out(self):
        mission = Mission()
        mission.start(3)
        mission.update(6.01, TARGETS[0], True, True)
        self.assertEqual(mission.status, "failed")

    def test_ear_boundary_and_tracking_loss(self):
        eyes = EyeClosure()
        for ticks in range(6):
            self.assertFalse(eyes.update(0.19, ticks * 0.25))
        self.assertTrue(eyes.update(0.19, 1.5))
        self.assertFalse(eyes.update(0.20, 1.75))
        self.assertFalse(eyes.update(0.19, 2.0))
        self.assertFalse(eyes.update(None, 2.25))
        self.assertFalse(eyes.update(0.19, 4.0))
        self.assertFalse(eyes.update(0.19, 6.0))

    def test_mode_parsing_and_mqtt_ordering(self):
        self.assertEqual(mode_from_chat("!mode pedestrian"), "pedestrian")
        for invalid in ("/mode pedestrian", "!mode", "!mode other", "!mode drowsy extra"):
            self.assertIsNone(mode_from_chat(invalid))
        sample = {"schema_version": 1, "request_id": "current", "mode": "pedestrian",
                  "seq": 2, "observed_at": utc_now(), "status": "ok",
                  "measurements": {"road_occupied": True, "head_pitch_deg": 40, "distance_zone": "far"}}
        request = {"pc": {"m2m:sgn": {"nev": {"rep": {"m2m:cin": {"con": json.dumps(sample)}}}}}}
        self.assertEqual(decode_notification(json.dumps({"m2m:rqp": request}))[1], sample)
        now = time.time()
        self.assertTrue(valid_sample(sample, sample, 1, now))
        self.assertFalse(valid_sample(sample, sample, 2, now))
        self.assertFalse(valid_sample(sample, sample, 1, now + 3))
        self.assertFalse(valid_sample({**sample, "request_id": "old"}, sample, 1, now))
        self.assertEqual(choose_state(sample), "AEB")
        self.assertEqual(choose_state(sample, red_signal=False), "PEDESTRIAN_ALERT")
        self.assertEqual(choose_state({**sample, "status": "camera_lost"}), "TRACKING_LOST")

    def test_polygon_boundary(self):
        polygon = ((0.4, 0.3), (0.6, 0.3), (0.6, 1), (0.4, 1))
        self.assertTrue(in_polygon((0.4, 0.5), polygon))
        self.assertTrue(in_polygon((0.5, 0.6), polygon))
        self.assertFalse(in_polygon((0.39, 0.5), polygon))


if __name__ == "__main__":
    unittest.main()
