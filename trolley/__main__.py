"""Web server for the trolley screen. Python standard library only."""
import json
import logging
import mimetypes
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

from .kiosk import Kiosk
from .robots import make_robot
from .session import ActionError, Session
from .store import ROOT, Store, load_json

log = logging.getLogger("trolley")
UI = ROOT / "ui"
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("text/javascript", ".js")


def merge(base, extra):
    for k, v in extra.items():
        base[k] = merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return base


def load_config():
    cfg = load_json("config.json")
    if (ROOT / "config" / "local.json").exists():
        merge(cfg, load_json("local.json"))
    return cfg


def make_handler(cfg, store, session, kiosk):
    info = {"map": store.map, "products": list(store.products.values()), "ads": store.ads,
            "brand": cfg["brand"], "currency": cfg["currency"], "sim": cfg["robot"] == "sim",
            "scan_stream_url": cfg["scan_stream_url"], "vision": cfg["vision"]["enabled"], "stand": cfg["vision"]["stand"],
            "demo_codes": {k: v["name"] for k, v in load_json("shoppers.json").items()}
            if not cfg["mobile_api"]["poll_url"] else {}}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, body, kind="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            if path == "/api/info":
                return self.reply(200, {**info, "kiosk": kiosk.mode(), "sensor_test": bool(cfg["sensor_test"])})
            if path == "/api/camera":
                jpg = session.robot.frame() if cfg["vision"]["enabled"] else None
                return self.reply(200, jpg, "image/jpeg") if jpg else self.reply(404, {})
            if path == "/api/events":
                return self.events()
            path = "/index.html" if path == "/" else path
            f = (UI / path.lstrip("/")).resolve()
            if UI not in f.parents or not f.is_file():
                return self.reply(404, {"error": "not found"})
            self.reply(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")

        def do_POST(self):
            # JSON only: a web page elsewhere cannot send this without a CORS preflight.
            if self.path not in ("/api/action", "/api/dev") or self.headers.get_content_type() != "application/json":
                return self.reply(404, {"error": "not found"})
            try:
                n = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(min(n, 65536)))
                if self.path == "/api/dev":
                    if session.screen != "welcome":
                        raise ActionError("Go back to the welcome screen first.")
                    kiosk.act(body["pin"], body["do"])
                    return self.reply(200, {"ok": True})
                session.act(body.pop("action"), body)
                self.reply(200, session.state())
            except ActionError as e:
                self.reply(400, {"error": str(e)})
            except (ValueError, KeyError, TypeError, AttributeError):
                log.exception("bad action")
                self.reply(400, {"error": "Something went wrong. Please try again."})

        def events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.connection.settimeout(3)
            with session.lock:
                session.clients += 1
            rev = None
            try:
                while True:
                    state = session.state()
                    if state["rev"] != rev:
                        rev = state["rev"]
                        self.wfile.write(b"event: state\ndata: " + json.dumps(state).encode() + b"\n\n")
                    self.wfile.write(b"event: tick\ndata: " + json.dumps(session.tick()).encode() + b"\n\n")
                    time.sleep(0.1)
            except OSError:
                pass
            finally:
                with session.lock:
                    session.clients -= 1

        def log_message(self, *args):
            pass

    return Handler


def make_phone_handler(session):
    """Demo stand-in for the mobile app. Phones on the network can reach only this page:
    it can link a list with the code on the screen, and cannot drive the trolley."""
    files = {"/": ("phone.html", "text/html"),
             "/fonts/rubik-latin-wght-normal.woff2": ("fonts/rubik-latin-wght-normal.woff2", "font/woff2")}

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def reply(self, code, body, kind="application/json"):
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/lists":
                return self.reply(200, load_json("shoppers.json"))
            if path not in files:
                return self.reply(404, {"error": "not found"})
            self.reply(200, (UI / files[path][0]).read_bytes(), files[path][1])

        def do_POST(self):
            if self.path not in ("/hello", "/link") or self.headers.get_content_type() != "application/json":
                return self.reply(404, {"error": "not found"})
            try:
                body = json.loads(self.rfile.read(min(max(int(self.headers.get("Content-Length", 0)), 0), 4096)))
                if self.path == "/hello":
                    session.phone_hello(body["token"])
                else:
                    session.phone_link(body["token"], load_json("shoppers.json")[body["code"]])
                self.reply(200, {"ok": True})
            except ActionError as e:
                self.reply(400, {"error": str(e)})
            except (ValueError, KeyError, TypeError, AttributeError):
                self.reply(400, {"error": "Something went wrong. Please try again."})

        def log_message(self, *args):
            pass

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True


def run_loop(session, stop):
    while not stop.wait(0.1):
        try:
            session.update()
        except Exception:
            log.exception("update failed")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    store = Store()
    robot = make_robot(cfg, store)
    if cfg["vision"]["enabled"]:
        from .vision.client import VisionRobot
        robot = VisionRobot(robot, cfg)
    session = Session(cfg, store, robot)
    stop = threading.Event()
    threading.Thread(target=run_loop, args=(session, stop), daemon=True).start()
    kiosk = Kiosk(cfg["dev_pin"], cfg["sensor_test"])
    server = Server((cfg["host"], cfg["port"]), make_handler(cfg, store, session, kiosk))

    if not cfg["mobile_api"]["poll_url"]:
        try:
            phone = Server(("0.0.0.0", cfg["phone_demo"]["port"]), make_phone_handler(session))
            threading.Thread(target=phone.serve_forever, daemon=True).start()
        except OSError as e:
            log.warning("demo phone page is off: %s", e)

    def quit_(*_):
        stop.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, quit_)
    signal.signal(signal.SIGINT, quit_)
    log.info("robot=%s  screen: http://localhost:%s", cfg["robot"], cfg["port"])
    try:
        server.serve_forever()
    finally:
        robot.stop()
        robot.close()
        kiosk.close()


if __name__ == "__main__":
    main()
