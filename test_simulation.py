import json
import time
import unittest
from unittest.mock import Mock

from ai_vision_publisher import EyeClosure, Mission, pedestrian_measurements, TARGETS, demo_pedestrian, in_polygon, utc_now
from minecraft_dt_subscriber import DrowsinessAlarm, MinecraftRoad, distance_speed, choose_state, decode_notification, mode_from_chat, valid_sample


class FakeMinecraft:
    def __init__(self):
        self.blocks = {}

    def setBlocks(self, *args):
        pass

    def setBlock(self, *args):
        pass

    def postToChat(self, message):
        pass


class SimulationTests(unittest.TestCase):
    def test_drowsiness_alarm_repeats_and_resets(self):
        sound = Mock()
        alarm = DrowsinessAlarm(sound)
        alarm.update("NORMAL", 0)
        sound.assert_not_called()
        alarm.update("DROWSY", 1)
        alarm.update("DROWSY", 2)
        self.assertEqual(sound.call_count, 1)
        alarm.update("DROWSY", 2.5)
        self.assertEqual(sound.call_count, 2)
        alarm.update("NORMAL", 2.6)
        alarm.update("DROWSY", 2.7)
        self.assertEqual(sound.call_count, 3)
        alarm.update("TRACKING_LOST", 5)
        alarm.update("SIGNAL_LOST", 7)
        self.assertEqual(sound.call_count, 3)

    def test_drowsy_vehicle_continues_slowly(self):
        road = MinecraftRoad(FakeMinecraft(), (0, 64, 0))
        road.update("DROWSY", "drowsy", False, 0)
        for tick in range(1, 101):
            road.update("DROWSY", "drowsy", False, tick * .05)
        self.assertGreater(road.car, 0)
        self.assertEqual(road.state, "DROWSY")
        self.assertAlmostEqual(road.speed_ratio, .28 / .85)
        road.update("NORMAL", "drowsy", False, 5.05)
        self.assertGreater(road.speed_ratio, .28 / .85)
        self.assertLess(road.speed_ratio, 1)

    def test_demo_keeps_pedestrian_until_visible_stop(self):
        road = MinecraftRoad(FakeMinecraft(), (0, 64, 0))
        road.update("NORMAL", "demo", False, 0)
        stopped_ticks = 0
        caps = set()
        for tick in range(1, 561):
            now = tick * .05
            occupied = demo_pedestrian(now)["road_occupied"]
            road.update("NORMAL", "demo", occupied, now)
            if occupied:
                caps.add(road.target_speed_ratio)
                if road.state == "AEB":
                    stopped_ticks += 1
            if tick == 479:
                self.assertEqual(road.pedestrian_distance(), 3)
            if tick == 480:
                self.assertGreater(road.speed_ratio, 0)
                self.assertLess(road.speed_ratio, .1)
        self.assertEqual(caps, {1, .7, .3, 0})
        self.assertGreaterEqual(stopped_ticks * .05, 5)
        self.assertAlmostEqual(road.speed_ratio, 1)
        self.assertFalse(demo_pedestrian(24)["road_occupied"])

    def test_pedestrian_behind_vehicle_does_not_trigger_aeb(self):
        road = MinecraftRoad(FakeMinecraft(), (0, 64, 0))
        road.update("NORMAL", "passed", False, 0)
        road.car = 35  # front=38, pedestrian=37: already behind the front
        road.speed_ratio = 1
        sample = dict(mode="pedestrian", status="ok", measurements=dict(
            road_occupied=True, distance_zone="near", head_pitch_deg=0))
        self.assertEqual(road.pedestrian_distance(), -1)
        state = choose_state(sample, distance_blocks=road.pedestrian_distance())
        self.assertEqual(state, "NORMAL")
        road.update(state, "passed", True, .05)
        self.assertEqual(road.state, "NORMAL")
        self.assertEqual(road.speed_ratio, 1)
        for tick in range(2, 22):
            road.update("NORMAL", "passed", True, tick * .05)
        self.assertGreater(road.car, 35)

    def test_distance_boundaries(self):
        for distance, expected in ((-5, 1), (0, 0), (3, 0), (4, .3), (6, .3),
                                   (7, .7), (10, .7), (11, 1)):
            self.assertEqual(distance_speed(distance), expected)

    def test_approach_stops_and_recovers_gradually(self):
        road = MinecraftRoad(FakeMinecraft(), (100, 64, 100))
        road.update("NORMAL", "drive", True, 0)
        seen = set()
        for tick in range(1, 2001):
            road.update("NORMAL", "drive", True, tick * .05)
            seen.add(road.target_speed_ratio)
        self.assertEqual(seen, {1, .7, .3, 0})
        self.assertEqual(road.pedestrian_distance(), 3)
        stopped = road.car
        self.assertEqual(road.state, "AEB")
        road.update("NORMAL", "drive", False, 100.05)
        self.assertGreater(road.speed_ratio, 0)
        self.assertLess(road.speed_ratio, .1)
        for tick in range(2, 42):
            road.update("NORMAL", "drive", False, 100 + tick * .05)
        self.assertAlmostEqual(road.speed_ratio, 1)
        self.assertGreater(road.car, stopped)

    def test_emergency_and_lost_signal_stop_immediately(self):
        road = MinecraftRoad(FakeMinecraft(), (0, 64, 0))
        road.update("NORMAL", "drive", False, 0)
        road.car = 31  # front=34, pedestrian=37: three-block clearance
        road.speed_ratio = 1
        road.move_credit = .99
        road.update("NORMAL", "drive", True, .05)
        self.assertEqual((road.car, road.speed_ratio, road.move_credit), (31, 0, 0))
        road.update("TRACKING_LOST", "drive", None, .1)
        self.assertEqual(road.speed_ratio, 0)
        self.assertTrue(road.pedestrian_in_road)
        road.update("SIGNAL_LOST", "drive", None, .15)
        self.assertEqual(road.car, 31)

    def test_new_request_resets_motion(self):
        road = MinecraftRoad(FakeMinecraft(), (0, 0, 0))
        road.update("NORMAL", "old", False, 0)
        road.car, road.speed_ratio, road.move_credit = 20, 1, .9
        road.update("WAITING", "new", False, 1)
        self.assertEqual((road.car, road.speed_ratio, road.move_credit), (0, 0, 0))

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

    def test_pedestrian_tracking_loss_drives_normally(self):
        for person in (False, True):
            data = pedestrian_measurements(None, "near", 50, person)
            self.assertFalse(data["road_occupied"])
            sample = dict(mode="pedestrian", status="ok", measurements=data)
            self.assertEqual(choose_state(sample), "NORMAL")
            self.assertEqual(choose_state({**sample, "status": "tracking_lost"}), "NORMAL")
            self.assertEqual(choose_state({**sample, "status": "camera_lost"}), "TRACKING_LOST")
        occupied = pedestrian_measurements(True, "near", 10, True)
        sample = dict(mode="pedestrian", status="ok", measurements=occupied)
        self.assertEqual(choose_state(sample, distance_blocks=3), "AEB")
        road = MinecraftRoad(FakeMinecraft(), (0, 64, 0))
        road.update("AEB", "request", True, 0)
        for tick in range(1, 61):
            road.update("NORMAL", "request", False, tick * .05)
        self.assertGreater(road.car, 0)
        self.assertEqual(road.state, "NORMAL")

    def test_mission_custom_duration(self):
        mission = Mission(3.5)
        mission.start(10)
        mission.update(13.51, None, False, False)
        self.assertEqual(mission.status, "failed")
        for seconds in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                Mission(seconds)

    def test_mission_times_out(self):
        mission = Mission()
        mission.start(3)
        mission.update(7, TARGETS[1], False, True)
        self.assertEqual(mission.status, "running")
        mission.update(7.01, TARGETS[0], True, True)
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
        self.assertEqual(choose_state(sample), "PEDESTRIAN_ALERT")
        self.assertEqual(choose_state(sample, distance_blocks=3), "AEB")
        self.assertEqual(choose_state(sample, distance_blocks=11), "NORMAL")
        self.assertEqual(choose_state(sample, red_signal=False), "PEDESTRIAN_ALERT")
        self.assertEqual(choose_state({**sample, "status": "camera_lost"}), "TRACKING_LOST")

    def test_polygon_boundary(self):
        polygon = ((0.4, 0.3), (0.6, 0.3), (0.6, 1), (0.4, 1))
        self.assertTrue(in_polygon((0.4, 0.5), polygon))
        self.assertTrue(in_polygon((0.5, 0.6), polygon))
        self.assertFalse(in_polygon((0.39, 0.5), polygon))


if __name__ == "__main__":
    unittest.main()
