"""Apply Mobius vision notifications to a Minecraft road-safety digital twin."""

import argparse
from datetime import datetime
import json
import math
import os
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event
import time
from urllib.error import HTTPError
from uuid import uuid4

from ai_vision_publisher import MODES, PITCH_LIMIT, Mobius, utc_now


MAX_SAMPLE_AGE = 2.0
WOOL = 35
COLORS = {
    "WAITING": 8, "LOCKED": 14, "NORMAL": 5, "DROWSY": 4,
    "PEDESTRIAN_ALERT": 1, "AEB": 14, "TRACKING_LOST": 4, "SIGNAL_LOST": 8,
}
MOVE_INTERVAL = {"NORMAL": 0.28, "PEDESTRIAN_ALERT": 0.28, "DROWSY": 0.85}


def play_warning():
    """Play a nonblocking warning on the controller PC."""
    if os.name == "nt":
        import winsound
        winsound.PlaySound(str(Path(__file__).with_name("drowsy_warning.wav")),
                           winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    else:
        print("\a", end="", flush=True)


class DrowsinessAlarm:
    def __init__(self, play=play_warning):
        self.play = play
        self.next_warning = None
        self.available = True

    def update(self, state, now):
        if state != "DROWSY":
            self.next_warning = None
            return
        if self.available and (self.next_warning is None or now >= self.next_warning):
            try:
                self.play()
            except (OSError, RuntimeError) as error:
                print(f"[AUDIO] Warning unavailable: {error}", flush=True)
                self.available = False
            self.next_warning = now + 1.5


def choose_state(observation, red_signal=True, distance_blocks=None):
    if observation["mode"] == "pedestrian" and observation["status"] == "tracking_lost":
        return "NORMAL"
    if observation["status"] != "ok":
        return "TRACKING_LOST"
    mode = observation["mode"]
    data = observation["measurements"]
    if mode == "alcohol":
        return {"failed": "LOCKED", "passed": "NORMAL"}.get(data["mission"], "WAITING")
    if mode == "drowsy":
        if data["ear"] is None:
            return "TRACKING_LOST"
        return "DROWSY" if data["drowsy"] else "NORMAL"
    if data["road_occupied"] is None:
        return "NORMAL"
    if data["road_occupied"] and distance_blocks is not None:
        if distance_blocks < 0:
            return "NORMAL"
        return "AEB" if distance_blocks <= 3 else (
            "PEDESTRIAN_ALERT" if distance_blocks <= 10 else "NORMAL")
    if data["road_occupied"]:
        # The road controller resolves the actual distance before moving.
        return "PEDESTRIAN_ALERT"
    if data["distance_zone"] == "near" or (data["head_pitch_deg"] or 0) > PITCH_LIMIT:
        return "PEDESTRIAN_ALERT"
    return "NORMAL"


def mode_from_chat(message):
    parts = message.strip().split()
    return parts[1] if len(parts) == 2 and parts[0] == "!mode" and parts[1] in MODES else None


def sample_age(sample, wall_time):
    observed = datetime.fromisoformat(sample["observed_at"].replace("Z", "+00:00"))
    if observed.utcoffset() is None:
        raise ValueError("timestamp requires UTC offset")
    return wall_time - observed.timestamp()


def valid_sample(sample, active, last_seq, wall_time):
    return (active is not None and sample["request_id"] == active["request_id"]
            and sample["mode"] == active["mode"] and sample["seq"] > last_seq
            and -0.5 <= sample_age(sample, wall_time) < MAX_SAMPLE_AGE)


def decode_notification(payload):
    root = json.loads(payload)
    request = root.get("m2m:rqp", root)
    signal = request["pc"]["m2m:sgn"]
    if signal.get("vrq") or signal.get("sud"):
        return request, None
    content = signal["nev"]["rep"]["m2m:cin"]["con"]
    sample = json.loads(content) if isinstance(content, str) else content
    if sample["schema_version"] != 1 or sample["mode"] not in MODES:
        raise ValueError("unsupported vision sample")
    if not isinstance(sample["request_id"], str) or not sample["request_id"]:
        raise ValueError("missing request ID")
    if type(sample["seq"]) is not int or sample["seq"] < 1:
        raise ValueError("invalid sequence")
    sample_age(sample, time.time())
    status, mode, data = sample["status"], sample["mode"], sample["measurements"]
    if status not in ("ok", "tracking_lost", "camera_lost") or not isinstance(data, dict):
        raise ValueError("invalid observation status")
    if status == "ok":
        if mode == "alcohol" and data["mission"] not in ("waiting", "running", "passed", "failed"):
            raise ValueError("invalid mission")
        if mode == "drowsy":
            ear = data["ear"]
            if type(data["drowsy"]) is not bool or (
                ear is not None and (type(ear) not in (int, float) or not math.isfinite(ear) or ear < 0)
            ):
                raise ValueError("invalid drowsiness measurement")
        if mode == "pedestrian":
            pitch, occupied = data["head_pitch_deg"], data["road_occupied"]
            if (data["distance_zone"] not in ("near", "far", "unknown")
                    or (occupied is not None and type(occupied) is not bool)
                    or (pitch is not None and (type(pitch) not in (int, float) or not math.isfinite(pitch)))):
                raise ValueError("invalid pedestrian measurement")
    return request, sample


def ensure_subscription(mobius, name, target):
    container = f"/{mobius.ae}/vision"
    resource = {"rn": name, "nu": [target], "enc": {"net": [3]}, "nct": 2}
    try:
        mobius.request(container, {"m2m:sub": resource}, 23)
    except HTTPError as error:
        if error.code != 409:
            raise
        actual = mobius.request(f"{container}/{name}")["m2m:sub"]
        if actual.get("nu") != [target] or list(map(int, actual["enc"]["net"])) != [3] \
                or int(actual["nct"]) != 2:
            raise RuntimeError(f"Subscription {name} uses different settings. Choose --subscription.")


ROAD_LENGTH = 61
ROAD_HALF_WIDTH = 4
CROSSING = 36
CAR_LENGTH = 4


def distance_speed(distance):
    """Speed cap for the remaining whole-block gap to a pedestrian."""
    if distance < 0:
        return 1.0
    if distance <= 3:
        return 0.0
    if distance < 7:
        return 0.3
    if distance <= 10:
        return 0.7
    return 1.0


class MinecraftRoad:
    def __init__(self, mc, origin):
        self.mc = mc
        self.x, self.y, self.z = origin
        self.car = 0
        self.drawn_car = None
        self.state = None
        self.pedestrian_in_road = None
        self.drive = None
        self.last_move = time.monotonic()
        self.speed_ratio = 0.0
        self.move_credit = 0.0
        self.target_speed_ratio = 0.0

        x, y, z = origin
        mc.setBlocks(x, y - 1, z - 6, x + ROAD_LENGTH - 1, y - 1, z + 6, WOOL, 8)
        mc.setBlocks(x, y - 1, z - ROAD_HALF_WIDTH, x + ROAD_LENGTH - 1, y - 1, z + ROAD_HALF_WIDTH, WOOL, 15)
        mc.setBlocks(x, y, z - 6, x + ROAD_LENGTH - 1, y + 2, z + 6, 0)
        for lane in (-4, 4):
            mc.setBlocks(x, y - 1, z + lane, x + ROAD_LENGTH - 1, y - 1, z + lane, WOOL, 0)
        for lane in range(-3, 4, 2):
            mc.setBlocks(x + CROSSING, y - 1, z + lane, x + CROSSING + 2, y - 1, z + lane, WOOL, 0)
        mc.setBlocks(x + CROSSING, y, z + 6, x + CROSSING, y + 2, z + 6, 42)
        mc.setBlock(x + CROSSING, y + 3, z + 6, WOOL, 14)

    def pedestrian_distance(self):
        # Signed longitudinal gap: negative means the vehicle front has passed the pedestrian.
        return CROSSING + 1 - (self.car + CAR_LENGTH - 1)

    def update(self, state, request_id, occupied, now):
        x, y, z = self.x, self.y, self.z
        if request_id and self.drive != request_id:
            self.drive = request_id
            self.car = 0
            self.speed_ratio = self.move_credit = 0.0
            self.last_move = now
        dt = min(0.25, max(0.0, now - self.last_move))
        self.last_move = now
        if occupied is None:
            occupied = bool(self.pedestrian_in_road) if state in ("AEB", "TRACKING_LOST", "SIGNAL_LOST") else False
        if occupied and state in ("NORMAL", "PEDESTRIAN_ALERT", "AEB"):
            cap = distance_speed(self.pedestrian_distance())
            state = "AEB" if cap == 0 else ("PEDESTRIAN_ALERT" if cap < 1 else "NORMAL")
        else:
            cap = 1.0
        target = min(cap, MOVE_INTERVAL["NORMAL"] / MOVE_INTERVAL[state]) if state in MOVE_INTERVAL else 0.0
        self.target_speed_ratio = target
        # Braking is immediate; recovery ramps from zero to full speed in two seconds.
        self.speed_ratio = min(target, self.speed_ratio + 0.5 * dt)
        if target == 0:
            self.move_credit = 0.0
        else:
            self.move_credit += dt * self.speed_ratio / MOVE_INTERVAL["NORMAL"]
            if self.move_credit >= 1:
                self.car = (self.car + 1) % (ROAD_LENGTH - CAR_LENGTH + 1)
                self.move_credit -= 1
                if occupied:
                    cap = distance_speed(self.pedestrian_distance())
                    self.speed_ratio = min(self.speed_ratio, cap)
                    self.target_speed_ratio = min(target, cap)
                    state = "AEB" if cap == 0 else ("PEDESTRIAN_ALERT" if cap < 1 else "NORMAL")
                    if cap == 0:
                        self.move_credit = 0.0

        if occupied != self.pedestrian_in_road:
            self.mc.setBlocks(x + CROSSING + 1, y, z + 2, x + CROSSING + 1, y + 1, z + 2, WOOL if occupied else 0, 1 if occupied else 0)
            self.mc.setBlocks(x + CROSSING + 1, y, z + 5, x + CROSSING + 1, y + 1, z + 5, 0 if occupied else WOOL, 0 if occupied else 1)
            self.pedestrian_in_road = occupied
        if self.drawn_car != self.car:
            if self.drawn_car is not None:
                self.mc.setBlocks(x + self.drawn_car, y, z - 1, x + self.drawn_car + CAR_LENGTH - 1, y + 1, z + 1, 0)
            self.drawn_car = self.car
            self.mc.setBlocks(x + self.car, y, z - 1, x + self.car + CAR_LENGTH - 2, y, z + 1, WOOL, 11)
            self.mc.setBlocks(x + self.car + CAR_LENGTH - 1, y, z - 1, x + self.car + CAR_LENGTH - 1, y, z + 1, WOOL, 3)
            self.mc.setBlocks(x + self.car + 1, y + 1, z - 1, x + self.car + 2, y + 1, z + 1, WOOL, 3)
        changed = self.state != state
        if changed:
            self.mc.setBlock(x, y, z - 5, WOOL, COLORS[state])
            self.mc.postToChat(f"[Road Safety] {state}")
            self.state = state
        return changed

    def feedback(self, active, sample):
        lamp = self.mc.getBlockWithData(self.x, self.y, self.z - 5)
        car_x = self.x + self.car
        front = self.mc.getBlockWithData(car_x + CAR_LENGTH - 1, self.y, self.z)
        verified = (lamp.id, lamp.data, front.id, front.data) == (
            WOOL, COLORS[self.state], WOOL, 3,
        )
        return {
            **{key: active[key] for key in ("schema_version", "request_id", "mode")},
            "seq": sample["seq"] if sample else None,
            "state": self.state,
            "vehicle_x": car_x,
            "speed_ratio": round(self.speed_ratio, 3),
            "target_speed_ratio": self.target_speed_ratio,
            "pedestrian_distance_blocks": self.pedestrian_distance() if self.pedestrian_in_road else None,
            "minecraft_verified": verified,
            "applied_at": utc_now(),
        }


def run(args):
    from mcpi.minecraft import Minecraft
    import paho.mqtt.client as mqtt

    mobius = Mobius()
    cse_id = os.getenv("MOBIUS_CSE_ID") or mobius.request("")["m2m:cb"]["csi"]
    cse_id = cse_id.lstrip("/")
    mqtt_host = os.getenv("MQTT_HOST", mobius.host)
    mqtt_port = int(os.getenv("MQTT_PORT", "1883"))
    receiver = mobius.origin.lstrip("/")
    topic = f"/oneM2M/req/{cse_id}/{receiver}/json"
    response_topic = f"/oneM2M/resp/{cse_id}/{receiver}/json"
    target = f"mqtt://{mqtt_host}:{mqtt_port}/{receiver}?ct=json"
    samples = SimpleQueue()
    ready = Event()

    def on_connect(client, _userdata, _flags, reason_code, _properties):
        if reason_code.is_failure:
            print(f"[MQTT] {reason_code}", flush=True)
        else:
            client.subscribe(topic, qos=0)

    def on_subscribe(_client, _userdata, _mid, reason_codes, _properties):
        if any(code.is_failure for code in reason_codes):
            print(f"[MQTT] Subscription refused: {reason_codes}", flush=True)
        else:
            ready.set()
            print(f"[MQTT] Ready: {topic}", flush=True)

    def on_message(client, _userdata, message):
        if message.retain:
            return
        try:
            request, sample = decode_notification(message.payload)
            if request.get("rqi"):
                client.publish(response_topic, json.dumps({
                    "rsc": 2000, "rqi": request["rqi"], "pc": "",
                }))
            if sample is not None:
                samples.put(sample)
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            print(f"[MQTT] Ignored malformed notification: {error}", flush=True)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id=f"road-twin-{uuid4().hex[:10]}")
    username = os.getenv("MQTT_USERNAME")
    if username:
        client.username_pw_set(username, os.getenv("MQTT_PASSWORD"))
    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_message = on_message
    client.connect(mqtt_host, mqtt_port, keepalive=30)
    client.loop_start()

    mc = None
    try:
        if not ready.wait(timeout=5):
            raise RuntimeError(f"MQTT subscription timeout: {topic}")
        ensure_subscription(mobius, args.subscription, target)
        mc = Minecraft.create(args.mc_host, args.mc_port)
        mc.conn.socket.settimeout(2)
        road = MinecraftRoad(mc, args.origin)
        print(f"[MC] Road ready at {tuple(args.origin)}", flush=True)

        active = current = None
        last_seq = 0
        received_at = activated_at = 0.0
        next_chat = 0.0
        next_feedback = 0.0
        alarm = DrowsinessAlarm()
        while True:
            now = time.monotonic()
            if now >= next_chat:
                next_chat = now + 0.25
                for event in mc.events.pollChatPosts():
                    mode = mode_from_chat(event.message)
                    if mode is None:
                        continue
                    command = {"schema_version": 1, "mode": mode,
                               "request_id": uuid4().hex, "issued_at": utc_now()}
                    try:
                        try:
                            mobius.publish("control", command)
                        except OSError:
                            if mobius.latest("control") != command:
                                raise
                    except OSError as error:
                        print(f"[CONTROL] {error}", flush=True)
                        mc.postToChat("[Road Safety] Mode change failed")
                        continue
                    active, current = command, None
                    last_seq = 0
                    activated_at = time.monotonic()
                    next_feedback = 0.0
                    road.update("WAITING", active["request_id"], False, activated_at)
                    mc.postToChat(f"[Road Safety] Mode: {mode}")
            now = time.monotonic()
            wall_time = time.time()
            try:
                while True:
                    candidate = samples.get_nowait()
                    if valid_sample(candidate, active, last_seq, wall_time):
                        last_seq = candidate["seq"]
                        current = candidate
                        received_at = now
            except Empty:
                pass
            fresh = current if (current and now - received_at < MAX_SAMPLE_AGE
                                and sample_age(current, wall_time) < MAX_SAMPLE_AGE) else None
            if fresh:
                state = choose_state(fresh, distance_blocks=road.pedestrian_distance())
            else:
                state = ("WAITING" if active is None or now - activated_at < MAX_SAMPLE_AGE
                         else "SIGNAL_LOST")
            occupied = fresh["measurements"].get("road_occupied") if fresh else None
            if fresh and fresh["mode"] == "pedestrian" and fresh["status"] == "tracking_lost":
                occupied = False
            changed = road.update(state, active["request_id"] if active else None, occupied, now)
            alarm.update(road.state, now)
            if active and (changed or now >= next_feedback):
                feedback = road.feedback(active, fresh)
                if changed:
                    print(f"[TWIN] {feedback}", flush=True)
                try:
                    mobius.publish("feedback", feedback)
                except OSError as error:
                    print(f"[FEEDBACK] {error}", flush=True)
                next_feedback = now + 1.0
            time.sleep(0.05)
    finally:
        client.disconnect()
        client.loop_stop()
        if mc is not None:
            mc.conn.socket.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", type=int, nargs=3, required=True, metavar=("X", "Y", "Z"),
                        help="road start in an empty Minecraft test area")
    parser.add_argument("--mc-host", default=os.getenv("MC_HOST", "127.0.0.1"))
    parser.add_argument("--mc-port", type=int, default=os.getenv("MC_PORT", "4711"))
    parser.add_argument("--subscription", default="sub_road_twin")
    try:
        run(parser.parse_args())
    except KeyboardInterrupt:
        return
    except (OSError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
