"""Show the live oneM2M containers used by the road-safety simulation."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json

from ai_vision_publisher import Mobius, utc_now


CONTAINERS = ("control", "vision", "feedback")


def read_container(mobius, name):
    try:
        attributes = mobius.request(f"/{mobius.ae}/{name}")["m2m:cnt"]
        return {"resource_id": attributes.get("ri"), "count": attributes.get("cni"),
                "latest": mobius.latest(name)}
    except (OSError, KeyError, ValueError) as error:
        return {"error": str(error)}


def render(mobius):
    with ThreadPoolExecutor(max_workers=3) as pool:
        values = list(pool.map(lambda name: read_container(mobius, name), CONTAINERS))
    cards = []
    for name, value in zip(CONTAINERS, values):
        record = value.get("latest")
        content = ("아직 저장된 CIN이 없습니다." if record is None and "error" not in value else
                   json.dumps(value.get("error", record), ensure_ascii=False, indent=2))
        metadata = f"RI {value.get('resource_id') or '–'} · CIN {value.get('count', '–')}"
        cards.append(f"<section><h2>{name}</h2><p>{escape(metadata)}</p>"
                     f"<pre>{escape(content)}</pre></section>")
    return f"""<!doctype html>
<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="refresh" content="2">
<title>Mobius 리소스브라우저</title>
<style>
body {{margin:2rem auto;padding:0 1rem;max-width:78rem;background:#f4f7fa;color:#142337;font:1rem system-ui}}
h1 {{margin-bottom:0.5rem}} main {{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,22rem),1fr));gap:1rem}}
section {{background:white;border:1px solid #c7d2dd;border-radius:0.5rem;padding:1rem;min-width:0}}
h2 {{margin:0}} pre {{white-space:pre-wrap;overflow-wrap:anywhere;font-size:0.875rem}}
</style>
<h1>Mobius 리소스브라우저</h1><p>{escape(mobius.url)}/{escape(mobius.ae)} · {utc_now()}</p>
<main>{''.join(cards)}</main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8088)
    args = parser.parse_args()
    mobius = Mobius()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/":
                self.send_error(404)
                return
            page = render(mobius).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"http://127.0.0.1:{args.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
