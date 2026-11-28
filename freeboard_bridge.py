"""Collect Mobius samples and expose key metrics to a local Freeboard dashboard."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import csv
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import sqlite3
from threading import Event, Thread
import time
from urllib.parse import urlsplit, unquote

from ai_vision_publisher import Mobius, MODES, utc_now
from minecraft_dt_subscriber import sample_age


class Store:
    def __init__(self, path):
        self.path = str(path)
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY, fingerprint TEXT UNIQUE, container TEXT,
                mode TEXT, request_id TEXT, collected_at TEXT, payload TEXT)""")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            with db:
                yield db
        finally:
            db.close()

    def add(self, container, record):
        if not isinstance(record, dict) or record.get("mode") not in MODES:
            return
        if not isinstance(record.get("request_id"), str):
            return
        content = json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False)
        fingerprint = hashlib.sha256((container + content).encode()).hexdigest()
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO records VALUES (NULL,?,?,?,?,?,?)",
                       (fingerprint, container, record["mode"], record["request_id"], utc_now(), content))

    def latest(self, container, mode=None, request_id=None):
        sql, values = "SELECT payload FROM records WHERE container=?", [container]
        for field, value in (("mode", mode), ("request_id", request_id)):
            if value is not None:
                sql += f" AND {field}=?"
                values.append(value)
        with self.connect() as db:
            row = db.execute(sql + " ORDER BY id DESC LIMIT 1", values).fetchone()
        return json.loads(row[0]) if row else None

    def export_csv(self):
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(("container", "mode", "request_id", "collected_at", "payload_json"))
        with self.connect() as db:
            for row in db.execute("SELECT container,mode,request_id,collected_at,payload FROM records ORDER BY id"):
                writer.writerow(row)
        return output.getvalue().encode("utf-8-sig")


def collect_once(mobius, store):
    def read(name):
        try:
            record = mobius.latest(name)
            store.add(name, record)
            return name, None
        except (OSError, ValueError, KeyError, TypeError) as error:
            return name, str(error)
    with ThreadPoolExecutor(max_workers=3) as pool:
        return {name: error for name, error in pool.map(read, ("control", "vision", "feedback")) if error}


def snapshot(store, errors=None, now=None):
    now = time.time() if now is None else now
    control = store.latest("control") or {}
    result = {"updated_at": utc_now(), "active_mode": control.get("mode", "선택 대기"),
              "request_id": control.get("request_id", "—"), "errors": errors or {}}
    for mode in MODES:
        vision = store.latest("vision", mode) or {}
        feedback = store.latest("feedback", mode, vision.get("request_id")) if vision else None
        feedback = feedback or {}
        data = vision.get("measurements") or {}
        try:
            age = sample_age(vision, now)
            live = -0.5 <= age < 2 and not result["errors"].get("vision")
        except (KeyError, TypeError, ValueError):
            live = False
        current = bool(vision and control.get("request_id") == vision.get("request_id"))
        status = ("수신 중" if live and current else "지난 측정값") if vision else "데이터 없음"
        if current and live and vision.get("status") != "ok":
            status = vision.get("status", "추적 확인 필요")
        values_ok = vision.get("status") == "ok"
        metrics = {
            "data_status": status, "observed_at": vision.get("observed_at", "—"),
            "request_id": vision.get("request_id", "—"),
            "vehicle_state": feedback.get("state", "제어 응답 대기"),
            "feedback_at": feedback.get("applied_at", "—"),
            "feedback_seq": feedback.get("seq"), "vision_seq": vision.get("seq"),
            "mission": data.get("mission", "—") if values_ok else "—",
            "elapsed_ms": data.get("elapsed_ms") if values_ok else None,
            "iris_range": data.get("iris_range") if values_ok else None,
            "ear": data.get("ear") if values_ok else None,
            "eyes_closed_ms": data.get("eyes_closed_ms") if values_ok else None,
            "drowsy": ("졸음 경고" if data.get("drowsy") else "정상") if values_ok else "확인 불가",
            "road_occupied": ("차도 진입" if data.get("road_occupied") is True else
                              "차도 밖" if data.get("road_occupied") is False else "확인 불가"),
            "distance_zone": data.get("distance_zone", "—"),
            "head_pitch_deg": data.get("head_pitch_deg") if values_ok else None,
            "distance_blocks": feedback.get("pedestrian_distance_blocks"),
            "speed_percent": round(feedback["speed_ratio"] * 100, 1) if feedback.get("speed_ratio") is not None else None,
            "aeb": "긴급 제동" if feedback.get("state") == "AEB" else "해당 없음" if feedback else "확인 불가",
        }
        result[mode] = metrics
    result["connection"] = "Mobius 조회 실패: " + "; ".join(result["errors"].values()) if result["errors"] else "Mobius 조회 정상"
    return result


def make_handler(store, health, freeboard_dir=None):
    root = Path(freeboard_dir).resolve() if freeboard_dir else None
    config = Path(__file__).with_name("freeboard_dashboard.json")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            if path == "/api/dashboard":
                self.reply(json.dumps(snapshot(store, health.copy()), ensure_ascii=False, allow_nan=False).encode(), "application/json; charset=utf-8")
            elif path == "/api/records.csv":
                self.reply(store.export_csv(), "text/csv; charset=utf-8", "roadsafety-records.csv")
            elif path == "/freeboard_dashboard.json":
                self.reply(config.read_bytes(), "application/json; charset=utf-8")
            elif root and path.startswith("/freeboard/"):
                target = (root / (path[len("/freeboard/"):] or "index.html")).resolve()
                if not target.is_relative_to(root) or not target.is_file():
                    self.send_error(404)
                    return
                import mimetypes
                self.reply(target.read_bytes(), mimetypes.guess_type(str(target))[0] or "application/octet-stream")
            elif path == "/":
                self.reply(('''<!doctype html><html lang="ko"><meta charset="utf-8"><title>Road Safety Freeboard</title>
<style>body{font:18px system-ui;max-width:850px;margin:60px auto;padding:20px;background:#111827;color:#eee}a{color:#67e8f9}li{margin:18px 0}</style>
<h1>교통안전 Freeboard</h1><p>Mobius의 실제 관측값과 차량 제어 결과를 수집합니다.</p><ol>
<li><a href="/freeboard/index.html#source=/freeboard_dashboard.json">Freeboard 열기</a> (서버 실행 시 --freeboard-dir 필요)</li>
<li>자동으로 열리지 않으면 Freeboard의 <b>Load Freeboard</b>에서 <a href="/freeboard_dashboard.json" download>대시보드 설정 JSON</a>을 불러오세요.</li>
<li><a href="/api/records.csv">수집 기록 CSV 다운로드</a> · <a href="/api/dashboard">핵심 값 JSON 확인</a></li></ol>
<p>지난 값은 각 패널의 측정 시각·수신 상태와 함께 확인하세요. 수집기는 0.5초마다 최신 CIN을 조회하므로 모든 영상 프레임을 저장하지는 않습니다.</p></html>''').encode(), "text/html; charset=utf-8")
            else:
                self.send_error(404)

        def reply(self, content, content_type, download=None):
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            if download:
                self.send_header("Content-Disposition", f'attachment; filename="{download}"')
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8089)
    parser.add_argument("--database", type=Path, default=Path(__file__).with_name("freeboard_data.sqlite3"))
    parser.add_argument("--freeboard-dir", type=Path, help="path to an existing Freeboard checkout")
    args = parser.parse_args()
    if args.freeboard_dir and not (args.freeboard_dir / "index.html").is_file():
        parser.error("--freeboard-dir must contain Freeboard index.html")
    store, mobius, stop, health = Store(args.database), Mobius(), Event(), {}

    def collect():
        while not stop.is_set():
            errors = collect_once(mobius, store)
            health.clear()
            health.update(errors)
            stop.wait(.5)

    health["startup"] = "최초 조회 대기"
    thread = Thread(target=collect, daemon=True)
    thread.start()
    try:
        with ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(store, health, args.freeboard_dir)) as server:
            print(f"Freeboard: http://127.0.0.1:{args.port}/", flush=True)
            print(f"Mobius: {mobius.url}/{mobius.ae}; database: {args.database}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    finally:
        stop.set()
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
