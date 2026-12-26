"""Pretend robot, so the whole UI can be used on any laptop."""
import math
import threading
import time


class SimRobot:
    def __init__(self, cfg, store):
        self.store = store
        self.speed = float(cfg["sim"]["speed"])
        self.scan_seconds = float(cfg["sim"]["scan_seconds"])
        self.lock = threading.RLock()
        self.x, self.y = store.nest
        self.th = -math.pi / 2
        self.path, self.loop = [], False
        self.nav, self.target, self.progress = "idle", "none", 0.0
        self.scan_start = None
        self.last = time.monotonic()

    def manual(self):
        self.stop()

    def scan(self):
        with self.lock:
            self.stop()
            self.target, self.scan_start = "scanning", time.monotonic()

    def follow(self):
        """The imaginary shopper wanders past every section."""
        with self.lock:
            self._advance()
            here, path = (self.x, self.y), []
            for s in self.store.sections:
                path += self.store.path(here, s["stop"])
                here = s["stop"]
            self.path, self.loop, self.nav = path, True, "moving"

    def goto(self, path, mode):
        with self.lock:
            self._advance()
            self.path, self.loop, self.nav = list(path), False, "moving"

    def stop(self):
        with self.lock:
            self._advance()
            self.path, self.loop, self.nav = [], False, "idle"
            self.target, self.progress, self.scan_start = "none", 0.0, None

    def _advance(self):
        now = time.monotonic()
        step, self.last = self.speed * min(now - self.last, 0.5), now
        if self.scan_start is not None:
            self.progress = min(1.0, (now - self.scan_start) / self.scan_seconds)
            if self.progress >= 1:
                self.target, self.scan_start = "locked", None
        while self.path and step > 0:
            tx, ty = self.path[0]
            d = math.hypot(tx - self.x, ty - self.y)
            if d > 1e-6:
                self.th = math.atan2(ty - self.y, tx - self.x)
            if d <= step:
                self.x, self.y, step = tx, ty, step - d
                self.path.pop(0)
            else:
                self.x += (tx - self.x) * step / d
                self.y += (ty - self.y) * step / d
                step = 0
        if self.nav == "moving" and not self.path:
            if self.loop:
                self.follow()
            else:
                self.nav = "arrived"

    def status(self):
        with self.lock:
            self._advance()
            dist = 1.0 + 0.15 * math.sin(time.monotonic()) if self.target == "locked" else None
            return {"pose": (self.x, self.y, self.th), "nav": self.nav, "target": self.target,
                    "progress": self.progress, "distance": dist, "battery": 82, "qr": None}

    def close(self):
        pass
