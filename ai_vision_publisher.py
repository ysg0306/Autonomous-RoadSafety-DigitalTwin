"""Publish observations from webcams or deterministic road-safety scenarios."""

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


EAR_LIMIT = 0.20
EYES_CLOSED_SECONDS = 1.5
MISSION_SECONDS = 4.0
PITCH_LIMIT = 35.0
MODES = ("alcohol", "pedestrian", "drowsy")
TARGETS = ((0.30, 0.65), (0.70, 0.65))
TARGET_RADIUS = 0.085


class Mobius:
    def __init__(self):
        self.host = os.getenv("MOBIUS_HOST", "127.0.0.1")
        self.cse = os.getenv("MOBIUS_CSE", "Mobius")
        self.ae = os.getenv("MOBIUS_AE", "RoadSafetyTwin")
        self.origin = os.getenv("MOBIUS_ORIGIN", "S" + self.ae)
        self.url = f"http://{self.host}:{os.getenv('MOBIUS_PORT', '7579')}/{self.cse}"

    def request(self, path, resource=None, resource_type=None):
        headers = {
            "Accept": "application/json",
            "X-M2M-Origin": self.origin,
            "X-M2M-RI": uuid4().hex,
        }
        body = None
        if resource is not None:
            headers["Content-Type"] = f"application/json; ty={resource_type}"
            body = json.dumps(resource, allow_nan=False).encode()
        request = Request(self.url + path, data=body, headers=headers)
        try:
            with urlopen(request, timeout=1.0) as response:
                return json.load(response)
        except HTTPError as error:
            detail = error.read().decode(errors="replace")
            raise HTTPError(
                error.url, error.code, f"{error.reason}: {detail}", error.headers, None
            ) from None

    def publish(self, container, content):
        return self.request(
            f"/{self.ae}/{container}",
            {"m2m:cin": {"con": json.dumps(content, allow_nan=False)}},
            4,
        )


    def latest(self, container):
        try:
            record = self.request(f"/{self.ae}/{container}/la")["m2m:cin"]["con"]
        except HTTPError as error:
            if error.code == 404:
                return None
            raise
        return json.loads(record) if isinstance(record, str) else record


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Mission:
    def __init__(self, seconds=MISSION_SECONDS):
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("mission seconds must be finite and positive")
        self.seconds = seconds
        self.status = "waiting"
        self.target = 0
        self.deadline = 0.0
        self.pinched = False
        self.elapsed_ms = 0

    def start(self, now):
        self.status = "running"
        self.target = 0
        self.deadline = now + self.seconds
        self.pinched = False
        self.elapsed_ms = 0

    def update(self, now, cursor, pinched, looking):
        if self.status != "running":
            return
        self.elapsed_ms = int(min(self.seconds, max(0, now - self.deadline + self.seconds)) * 1000)
        if now > self.deadline:
            self.status = "failed"
            return
        if looking and pinched and not self.pinched:
            x, y = TARGETS[self.target]
            if math.dist(cursor, (x, y)) < TARGET_RADIUS:
                self.target += 1
                if self.target == len(TARGETS):
                    self.status = "passed"
        self.pinched = pinched


class EyeClosure:
    def __init__(self):
        self.since = None
        self.last = None

    def update(self, ear, now):
        if ear is None or ear >= EAR_LIMIT:
            self.since = self.last = None
            return False
        if self.last is None or now - self.last > 0.45:
            self.since = now
        self.last = now
        return now - self.since >= EYES_CLOSED_SECONDS


def face_reading(landmarks, width, height):
    def point(i):
        return landmarks[i].x * width, landmarks[i].y * height

    def eye_measure(indices):
        a, b, c, d, e, f = map(point, indices)
        horizontal = math.dist(a, d)
        if horizontal < 1:
            return None
        return (math.dist(b, f) + math.dist(c, e)) / (2 * horizontal)

    left = eye_measure((33, 160, 158, 133, 153, 144))
    right = eye_measure((362, 385, 387, 263, 373, 380))
    if left is None or right is None:
        return None, False, None
    ear = (left + right) / 2
    if len(landmarks) < 478:
        return ear, False, None
    ratios = []
    for outer, inner, pupil in ((33, 133, 468), (362, 263, 473)):
        lo, hi = sorted((landmarks[outer].x, landmarks[inner].x))
        ratios.append((landmarks[pupil].x - lo) / max(hi - lo, 0.0001))
    iris = sum(ratios) / 2 if all(0 <= ratio <= 1 for ratio in ratios) else None
    return ear, ear >= EAR_LIMIT and all(0.15 <= ratio <= 0.85 for ratio in ratios), iris


def hand_reading(landmarks, width, height):
    thumb, index, wrist, middle = (landmarks[i] for i in (4, 8, 0, 9))
    gap = math.hypot((thumb.x - index.x) * width, (thumb.y - index.y) * height)
    palm = math.hypot((wrist.x - middle.x) * width, (wrist.y - middle.y) * height)
    return ((thumb.x + index.x) / 2, (thumb.y + index.y) / 2), (
        palm > 10 and gap / palm < 0.35
    )


def in_polygon(point, polygon):
    x, y = point
    inside = False
    x1, y1 = polygon[-1]
    for x2, y2 in polygon:
        cross = (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)
        if abs(cross) < 1e-9 and min(x1, x2) <= x <= max(x1, x2) and min(y1, y2) <= y <= max(y1, y2):
            return True
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
        x1, y1 = x2, y2
    return inside


def pose_reading(landmarks, world, road, nearby):
    feet = [(lm.x, lm.y) for lm in (landmarks[27], landmarks[28])
            if lm.visibility >= 0.6 and 0 <= lm.x <= 1 and 0 <= lm.y <= 1]
    occupied = True if any(in_polygon(foot, road) for foot in feet) else (
        False if len(feet) == 2 else None
    )
    distance = "near" if any(in_polygon(foot, nearby) for foot in feet) else (
        "far" if len(feet) == 2 else "unknown"
    )
    if any(landmarks[index].visibility < 0.6 for index in (0, 7, 8)):
        return occupied, distance, None
    nose, left, right = (world[i] for i in (0, 7, 8))
    dx = nose.x - (left.x + right.x) / 2
    dy = nose.y - (left.y + right.y) / 2
    dz = nose.z - (left.z + right.z) / 2
    return occupied, distance, math.degrees(math.atan2(dy, math.hypot(dx, dz)))


class PedestrianOccupancy:
    """Allow an initially empty demo scene; latch unresolved pedestrian hazards."""
    def __init__(self):
        self.unresolved = False

    def update(self, person_detected, occupied):
        if occupied is not None:
            self.unresolved = bool(occupied)
            return occupied
        if person_detected:
            # A visible person with hidden feet is not a confirmed clear road.
            self.unresolved = True
        return None if self.unresolved else False


DEFAULT_ZONES = {
    "road": [[0.42, 0.3], [0.58, 0.3], [0.58, 1], [0.42, 1]],
    "near": [[0, 0.77], [1, 0.77], [1, 1], [0, 1]],
}


class ActiveMode:
    def __init__(self, mobius):
        self.mobius = mobius
        self.request = None
        self.seq = 0
        self.next_poll = self.next_publish = 0.0
        self.last_state = None

    def poll(self, now):
        if now < self.next_poll:
            return False
        self.next_poll = now + 0.5
        try:
            request = self.mobius.latest("control")
            if request is None or request == self.request:
                return False
            if request["schema_version"] != 1 or request["mode"] not in MODES:
                raise ValueError("invalid control mode or schema")
            if not isinstance(request["request_id"], str) or not request["request_id"]:
                raise ValueError("missing control request ID")
        except (OSError, KeyError, TypeError, ValueError) as error:
            print(f"[CONTROL] {error}", flush=True)
            return False
        if self.request and request["request_id"] == self.request["request_id"]:
            return False
        self.request = request
        self.seq = 0
        self.next_publish = 0
        self.last_state = None
        return True

    def publish(self, status, measurements, observed_at, now):
        state = (status, measurements.get("mission"), measurements.get("drowsy"),
                 measurements.get("road_occupied"), measurements.get("distance_zone"),
                 (measurements.get("head_pitch_deg") or 0) > PITCH_LIMIT)
        if now < self.next_publish and state == self.last_state:
            return
        self.next_publish = now + 0.25
        self.seq += 1
        payload = {
            **{key: self.request[key] for key in ("schema_version", "request_id", "mode")},
            "seq": self.seq,
            "observed_at": observed_at,
            "status": status,
            "measurements": measurements,
        }
        try:
            self.mobius.publish("vision", payload)
        except OSError as error:
            print(f"[VISION] {error}", flush=True)
            return
        if state != self.last_state:
            print(f"[VISION] {payload}", flush=True)
        self.last_state = state


def demo_pedestrian(elapsed):
    # Keep the crossing occupied long enough for the 61-block road approach,
    # both slowdown bands and a visible stop before clearing the hazard.
    return dict(distance_zone="near" if 2 <= elapsed < 25 else "far",
                road_occupied=4 <= elapsed < 24,
                head_pitch_deg=40.0 if 2 <= elapsed < 4 else 0.0)


def run_demo(mobius, alcohol_result, mission_seconds=MISSION_SECONDS):
    active = ActiveMode(mobius)
    started = time.monotonic()
    while True:
        now = time.monotonic()
        if active.poll(now):
            started = time.monotonic()
            now = started
        if active.request is not None:
            elapsed = now - started
            mode = active.request["mode"]
            if mode == "alcohol":
                data = dict(mission="running" if elapsed < mission_seconds else alcohol_result,
                            elapsed_ms=min(int(elapsed * 1000), int(mission_seconds * 1000)), iris_range=0.06)
            elif mode == "drowsy":
                closed = 2 <= elapsed < 6
                closed_ms = int((elapsed - 2) * 1000) if closed else 0
                data = dict(ear=0.12 if closed else 0.30, eyes_closed_ms=closed_ms,
                            drowsy=closed_ms >= 1500)
            else:
                data = demo_pedestrian(elapsed)
            active.publish("ok", data, utc_now(), now)
        time.sleep(0.05)


def run_camera(mobius, args):
    import cv2
    import mediapipe as mp
    import numpy as np

    vision = mp.tasks.vision
    active = ActiveMode(mobius)
    zones = json.loads(args.zones.read_text(encoding="utf-8")) if args.zones else DEFAULT_ZONES
    for key in ("road", "near"):
        polygon = zones[key]
        if len(polygon) < 3 or any(len(point) != 2 or any(not 0 <= v <= 1 for v in point)
                                   for point in polygon):
            raise ValueError(f"invalid polygon: {key}")
    mission, eyes = Mission(args.mission_seconds), EyeClosure()
    pedestrian = PedestrianOccupancy()
    iris_bounds = None
    pitch_baseline = None
    timestamp = 0
    key = -1
    detectors = {}
    with ExitStack() as stack:
        if args.camera_backend == "picamera2":
            from picamera2 import Picamera2

            camera = Picamera2()
            stack.callback(camera.close)
            camera.configure(camera.create_preview_configuration(
                main={"format": "RGB888", "size": (640, 480)}))
            camera.start()
            capture = lambda: (True, camera.capture_array())
        else:
            camera = cv2.VideoCapture(args.camera)
            stack.callback(camera.release)
            if not camera.isOpened():
                raise RuntimeError(f"Cannot open camera {args.camera}")
            capture = camera.read
        stack.callback(cv2.destroyAllWindows)

        def load(name, landmarker, options, filename):
            if name not in detectors:
                path = args.models / filename
                if not path.is_file():
                    raise RuntimeError(f"Missing MediaPipe model: {path}")
                detectors[name] = stack.enter_context(landmarker.create_from_options(options(
                    base_options=mp.tasks.BaseOptions(model_asset_path=str(path)),
                    running_mode=vision.RunningMode.VIDEO,
                )))
            return detectors[name]

        while True:
            if active.poll(time.monotonic()):
                mission, eyes = Mission(args.mission_seconds), EyeClosure()
                iris_bounds = pitch_baseline = None
                pedestrian = PedestrianOccupancy()
            mode = active.request["mode"] if active.request else None
            try:
                ok, frame = capture()
            except (OSError, RuntimeError):
                ok, frame = False, None
            now = time.monotonic()
            observed_at = utc_now()
            if not ok or frame is None:
                eyes.update(None, now)
                mission.update(now, None, False, False)
                if mode == "pedestrian":
                    pedestrian.unresolved = True
                if mode:
                    active.publish("camera_lost", {}, observed_at, now)
                time.sleep(0.1)
                continue

            if args.swap_red_blue:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            if mode != "pedestrian":
                frame = cv2.flip(frame, 1)
            height, width = frame.shape[:2]
            timestamp = max(timestamp + 1, int(now * 1000))
            status = "ok"
            if mode:
                image = mp.Image(image_format=mp.ImageFormat.SRGB,
                                 data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            if mode in ("alcohol", "drowsy"):
                face = load("face", vision.FaceLandmarker, vision.FaceLandmarkerOptions,
                            "face_landmarker.task")
                faces = face.detect_for_video(image, timestamp).face_landmarks
                ear, looking, iris = face_reading(faces[0], width, height) if faces else (None, False, None)
            if mode == "alcohol":
                if mission.status in ("waiting", "running"):
                    hand = load("hand", vision.HandLandmarker, vision.HandLandmarkerOptions,
                                "hand_landmarker.task")
                    hands = hand.detect_for_video(image, timestamp).hand_landmarks
                    cursor, pinched = hand_reading(hands[0], width, height) if hands else (None, False)
                    if mission.status == "waiting" and ear is not None and hands:
                        mission.start(now)
                    if mission.status == "running":
                        if iris is not None:
                            lo, hi, count = iris_bounds or (iris, iris, 0)
                            iris_bounds = min(lo, iris), max(hi, iris), count + 1
                        mission.update(now, cursor, pinched, looking)
                        if mission.status == "running":
                            x, y = TARGETS[mission.target]
                            cv2.ellipse(frame, (int(x * width), int(y * height)),
                                        (int(TARGET_RADIUS * width), int(TARGET_RADIUS * height)),
                                        0, 0, 360, (0, 220, 255), 3)
                            if cursor:
                                cv2.circle(frame, (int(cursor[0] * width), int(cursor[1] * height)),
                                           6, (40, 240, 70) if pinched else (200, 200, 200), -1)
                data = dict(mission=mission.status, elapsed_ms=mission.elapsed_ms,
                            iris_range=iris_bounds[1] - iris_bounds[0] if iris_bounds and iris_bounds[2] > 1 else None)
                detail = f"{mission.status} {mission.elapsed_ms / 1000:.1f}/{mission.seconds:g} s"
            elif mode == "drowsy":
                drowsy = eyes.update(ear, now)
                elapsed = int((now - eyes.since) * 1000) if eyes.since is not None else 0
                status = "tracking_lost" if ear is None else "ok"
                data = dict(ear=ear, eyes_closed_ms=elapsed, drowsy=drowsy)
                detail = f"EAR {ear if ear is not None else '--'} / {elapsed} ms"
            elif mode == "pedestrian":
                pose = load("pose", vision.PoseLandmarker, vision.PoseLandmarkerOptions,
                            "pose_landmarker_lite.task")
                result = pose.detect_for_video(image, timestamp)
                occupied, distance, raw_pitch = None, "unknown", None
                if result.pose_landmarks and result.pose_world_landmarks:
                    occupied, distance, raw_pitch = pose_reading(
                        result.pose_landmarks[0], result.pose_world_landmarks[0],
                        zones["road"], zones["near"],
                    )
                person_detected = bool(result.pose_landmarks)
                occupied = pedestrian.update(person_detected, occupied)
                if not person_detected and occupied is False:
                    distance = "far"
                if key == ord("c") and raw_pitch is not None:
                    pitch_baseline = raw_pitch
                pitch = raw_pitch - pitch_baseline if raw_pitch is not None and pitch_baseline is not None else None
                status = "tracking_lost" if occupied is None else "ok"
                data = dict(distance_zone=distance, road_occupied=occupied, head_pitch_deg=pitch,
                            person_detected=person_detected)
                detail = f"person {person_detected}, road {occupied} | C: calibrate head"
                for zone, color in (("road", (0, 0, 255)), ("near", (0, 220, 255))):
                    points = np.array([(x * width, y * height) for x, y in zones[zone]], dtype=np.int32)
                    cv2.polylines(frame, [points], True, color, 2)
            else:
                detail = "Waiting for Minecraft !mode"

            if mode:
                active.publish(status, data, observed_at, now)
            cv2.putText(frame, f"{mode or 'idle'} | {detail}", (10, 28),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.61, (40, 240, 250), 2)
            cv2.imshow("Road Safety AIoT", frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (27, ord("q")):
                return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mission-seconds", type=float, default=MISSION_SECONDS,
                        help="alcohol mission time limit (default: 4 seconds)")
    parser.add_argument("--demo", action="store_true", help="send scripted observations for the active mode")
    parser.add_argument("--demo-alcohol", choices=("passed", "failed"), default="failed")
    parser.add_argument("--swap-red-blue", action="store_true",
                        help="swap red/blue channels when camera colors are reversed")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--camera-backend", choices=("opencv", "picamera2"), default="opencv")
    parser.add_argument("--models", type=Path, default=Path(__file__).parent / "models")
    parser.add_argument("--zones", type=Path, help="JSON with normalized road and near polygons")
    args = parser.parse_args()
    if not math.isfinite(args.mission_seconds) or args.mission_seconds <= 0:
        parser.error("--mission-seconds must be finite and positive")
    try:
        if args.demo:
            run_demo(Mobius(), args.demo_alcohol, args.mission_seconds)
        else:
            run_camera(Mobius(), args)
    except KeyboardInterrupt:
        return
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()

