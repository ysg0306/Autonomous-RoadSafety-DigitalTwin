import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock

from ai_vision_publisher import utc_now
from freeboard_bridge import Store, collect_once, snapshot


class FreeboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / "records.sqlite3")

    def sample(self, mode="drowsy", request="one"):
        return dict(request_id=request, mode=mode, seq=1, observed_at=utc_now(),
                    status="ok", measurements=dict(ear=.18, eyes_closed_ms=1600, drowsy=True))

    def test_persists_deduplicates_and_exports(self):
        sample = self.sample()
        self.store.add("vision", sample)
        self.store.add("vision", sample)
        reopened = Store(self.store.path)
        self.assertEqual(reopened.latest("vision", "drowsy"), sample)
        with reopened.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM records").fetchone()[0], 1)
        self.assertIn("payload_json", reopened.export_csv().decode("utf-8-sig"))

    def test_preserves_modes_and_never_joins_other_request(self):
        self.store.add("control", dict(request_id="one", mode="drowsy"))
        self.store.add("vision", self.sample())
        self.store.add("feedback", dict(request_id="old", mode="drowsy", state="NORMAL"))
        result = snapshot(self.store)
        self.assertEqual(result["drowsy"]["ear"], .18)
        self.assertEqual(result["drowsy"]["vehicle_state"], "제어 응답 대기")
        self.assertEqual(result["drowsy"]["data_status"], "수신 중")
        self.store.add("vision", self.sample("alcohol", "two"))
        self.assertEqual(snapshot(self.store)["drowsy"]["ear"], .18)
        self.assertEqual(snapshot(self.store, now=time.time()+3)["drowsy"]["data_status"], "지난 측정값")

    def test_pedestrian_feedback_and_unknown_values(self):
        sample = self.sample("pedestrian")
        sample["measurements"] = dict(road_occupied=True, head_pitch_deg=None, distance_zone="near")
        self.store.add("vision", sample)
        self.store.add("feedback", dict(request_id="one", mode="pedestrian", state="AEB",
                                        speed_ratio=0, pedestrian_distance_blocks=3))
        result = snapshot(self.store)["pedestrian"]
        self.assertEqual((result["speed_percent"], result["distance_blocks"], result["aeb"]), (0,3,"긴급 제동"))
        self.assertIsNone(result["head_pitch_deg"])
        empty = snapshot(self.store)["alcohol"]
        self.assertEqual(empty["data_status"], "데이터 없음")
        self.assertIsNone(empty["elapsed_ms"])

    def test_unreachable_mobius_reported(self):
        mobius = Mock()
        mobius.latest.side_effect = OSError("connection refused")
        errors = collect_once(mobius, self.store)
        self.assertEqual(set(errors), {"control", "vision", "feedback"})
        self.assertIn("조회 실패", snapshot(self.store, errors)["connection"])

    def test_freeboard_config_uses_local_json_without_proxy(self):
        config = json.loads(Path(__file__).with_name("freeboard_dashboard.json").read_text(encoding="utf-8"))
        self.assertEqual(len(config["panes"]), 4)
        source = config["datasources"][0]
        self.assertEqual(source["type"], "JSON")
        self.assertEqual(source["settings"]["url"], "/api/dashboard")
        self.assertFalse(source["settings"]["use_thingproxy"])


if __name__ == "__main__":
    unittest.main()
