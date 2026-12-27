"""Camera process for the person lock. The app starts it, so a camera fault can never stop the screen.

Only this computer can reach it (127.0.0.1): GET /status, GET /stream (live picture), POST /mode.
The camera is on only while scanning or following (mode "scan"), and off in mode "idle". Nothing is saved.
"""
import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

from .lock import PersonLock
from .models import People


RATE = 12                           # pictures checked per second; leaves the processor free for navigation


class RealSense:
    def __init__(self):
        import pyrealsense2 as rs
        self.pipe, cfg = rs.pipeline(), rs.config()
        cfg.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, 30)
        cfg.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, 30)
        prof = self.pipe.start(cfg)
        self.unit = prof.get_device().first_depth_sensor().get_depth_scale()
        k = prof.get_stream(rs.stream.color).as_video_stream_profile().get_intrinsics()
        self.fx, self.cx, self.align = k.fx, k.ppx, rs.align(rs.stream.color)

    def read(self):
        import numpy as np
        f = self.align.process(self.pipe.wait_for_frames(2000))
        return np.asanyarray(f.get_color_frame().get_data()), np.asanyarray(f.get_depth_frame().get_data())

    def close(self):
        self.pipe.stop()


class VideoFile:
    """For testing: a recording, with a pretend distance of 1.5 m."""
    unit, fx, cx = 0.001, 600.0, 320.0

    def __init__(self, path):
        self.v = cv2.VideoCapture(path)
        self.gap, self.next = 1 / (self.v.get(cv2.CAP_PROP_FPS) or 30), time.monotonic()

    def read(self):
        import numpy as np
        time.sleep(max(0, self.next - time.monotonic()))
        self.next = max(self.next + self.gap, time.monotonic() - 0.2)
        ok, img = self.v.read()
        if not ok:
            raise RuntimeError("end of the recording")
        return img, np.full(img.shape[:2], 1500, np.uint16)

    def close(self):
        self.v.release()


class Worker:
    def __init__(self, video, log=""):
        self.log = open(log, "w", buffering=1) if log else None
        self.video, self.lock = video, PersonLock()
        self.mode, self.seq, self.changed = "idle", 0, threading.Condition()
        self.out, self.jpeg, self.n = {"state": "none", "seq": 0}, None, 0

    def set_mode(self, mode, seq):
        if mode not in ("idle", "scan"):
            raise ValueError(mode)
        with self.changed:
            self.mode, self.seq = mode, int(seq)
            self.changed.notify_all()

    def run(self):
        people, cam, done, due = People(), None, None, 0.0
        while True:
            with self.changed:
                if self.mode == "idle" and cam is None:
                    self.out = {"state": "none", "seq": self.seq}
                    self.changed.wait_for(lambda: self.mode != "idle")
                mode, seq = self.mode, self.seq
            if (mode, seq) != done:
                if mode == "scan":
                    self.lock.scan()
                elif mode == "idle":
                    self.lock.idle()
                done = mode, seq
            if mode == "idle":
                if cam:
                    cam.close()
                cam, self.jpeg = None, None
                continue
            try:
                cam = cam or (VideoFile(self.video) if self.video else RealSense())
                img, depth = cam.read()
            except RuntimeError as e:               # unplugged, or another program has the camera
                print("camera:", e, flush=True)
                self.lock.state = "lost" if self.lock.state in ("locked", "lost") else self.lock.state
                self.out = {**self.lock.status(0), "hint": "camera", "seq": seq, "t": time.monotonic()}
                try:
                    cam and cam.close()
                except RuntimeError:
                    pass
                cam, self.jpeg = None, None
                time.sleep(1)
                continue
            t = time.monotonic()
            if t < due:
                continue
            due = max(due + 1 / RATE, t)
            found = people(img, depth, cam.unit)
            i = self.lock.update(found, t)
            out = {**self.lock.status(t), "seq": seq, "people": len(found), "t": t}
            if i is not None and found[i]["dist"]:
                p = found[i]
                out["x"] = p["dist"]                # metres ahead of the camera, and to its left
                out["y"] = round(-((p["px"][0] + p["px"][2]) / 2 - cam.cx) / cam.fx * p["dist"], 2)
            self.out = out
            if self.log and self.log.tell() < 50_000_000:
                self.log.write(json.dumps({**out, "target": i, "seen": [
                    {"box": [round(v, 3) for v in p["box"]], "dist": p["dist"], "emb": [round(float(v), 3) for v in p["emb"]]}
                    for p in found]}) + "\n")
            self.draw(img, found, i)

    def draw(self, img, found, target):
        """A mirror picture: a frame around the chosen person, everyone else dimmed."""
        view = img.copy()
        for i, p in enumerate(found):
            if i != target:
                x1, y1, x2, y2 = p["px"]
                view[y1:y2, x1:x2] = view[y1:y2, x1:x2] // 3
        if target is not None:
            x1, y1, x2, y2 = found[target]["px"]
            view[y1:y2, x1:x2] = img[y1:y2, x1:x2]
            view, w = cv2.flip(view, 1), img.shape[1]
            x1, x2, n = w - x2, w - x1, max(14, min(x2 - x1, y2 - y1) // 5)
            color = (77, 216, 255) if self.lock.state == "scanning" else (110, 220, 110)
            for x, dx in ((x1, 1), (x2, -1)):
                for y, dy in ((y1, 1), (y2, -1)):
                    cv2.line(view, (x, y), (x + dx * n, y), color, 7)
                    cv2.line(view, (x, y), (x, y + dy * n), color, 7)
        else:
            view = cv2.flip(view, 1)
        self.jpeg = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
        self.n += 1


def handler(worker):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, body):
            body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/status":
                return self.reply(200, worker.out)
            if path != "/stream":
                return self.reply(404, {})
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=f")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            n = -1
            try:
                while True:
                    jpg = worker.jpeg
                    if jpg and worker.n != n:
                        n = worker.n
                        self.wfile.write(b"--f\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpg) + jpg + b"\r\n")
                    time.sleep(0.04)
            except OSError:
                pass

        def do_POST(self):
            if self.path != "/mode" or self.headers.get_content_type() != "application/json":
                return self.reply(404, {})
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 1000)))
                worker.set_mode(body["mode"], body["seq"])
                self.reply(200, {"ok": True})
            except (ValueError, KeyError, TypeError):
                self.reply(400, {})

        def log_message(self, *args):
            pass
    return Handler


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--port", type=int, default=8092)
    a.add_argument("--video", default="")
    a.add_argument("--log", default="")
    a = a.parse_args()
    if not sys.stdin.isatty():
        def follow_parent():
            sys.stdin.buffer.read()              # ends when the app that started us is gone
            os._exit(0)
        threading.Thread(target=follow_parent, daemon=True).start()
    worker = Worker(a.video, a.log)
    server = ThreadingHTTPServer(("127.0.0.1", a.port), handler(worker))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    worker.run()


if __name__ == "__main__":
    main()
