"""Pretend robot, so the whole UI can be used on any laptop."""
import math
import threading
import time


class SimRobot:
    def __init__(self, cfg, store):
        self.store = store
        self.speed = float(cfg["sim"]["speed"])
        self.scan_seconds = float(cfg["sim"]["scan_seconds"])
        self.lock_ = threading.RLock()
        self.x, self.y = store.nest
        self.th = -math.pi / 2
        self.path, self.loop = [], False
        self.nav, self.target, self.progress = "idle", "none", 0.0
        self.scan_start = None
        self.last = time.monotonic()
        self.walk = False            # demo: someone is pushing us to the exit

    def manual(self):
        self.stop()

    def lock(self):
        self.stop()

    def locate(self):
        self.stop()

    def demo_walk(self, goal):
        """Pretend that the shopper takes the trolley to `goal`, whatever is there."""
        with self.lock_:
            self._advance()
            self.path = self.store.path((self.x, self.y), goal) + [tuple(goal)]
            self.loop, self.walk, self.nav = False, True, "moving"

    def scan(self):
        with self.lock_:
            self.stop()
            self.target, self.scan_start = "scanning", time.monotonic()

    def follow(self):
        """The imaginary shopper wanders past every section; the trolley reverses after them."""
        with self.lock_:
            self._advance()
            here, path = (self.x, self.y), []
            for s in self.store.sections:
                path += self.store.path(here, s["stop"])
                here = s["stop"]
            self.path, self.loop, self.nav = path, True, "moving"

    def goto(self, path, mode):
        with self.lock_:
            self._advance()
            self.path, self.loop, self.walk, self.nav = list(path), False, False, "moving"

    def stop(self):
        with self.lock_:
            self._advance()
            self.path, self.loop, self.walk, self.nav = [], False, False, "idle"
            self.target, self.progress, self.scan_start = "none", 0.0, None

    def _advance(self):
        now = time.monotonic()
        speed = self.speed
        if self.walk and self.store.edge(self.x, self.y)[0] < self.store.map["warn_distance"]:
            speed *= 0.4             # slow enough to read the warning
        step, self.last = speed * min(now - self.last, 0.5), now
        if self.scan_start is not None:
            self.progress = min(1.0, (now - self.scan_start) / self.scan_seconds)
            if self.progress >= 1:
                self.target, self.scan_start = "locked", None
        while self.path and step > 0:
            tx, ty = self.path[0]
            d = math.hypot(tx - self.x, ty - self.y)
            if d > 1e-6:
                self.th = math.atan2(ty - self.y, tx - self.x) + (math.pi if self.loop else 0)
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
        with self.lock_:
            self._advance()
            dist = 1.0 + 0.15 * math.sin(time.monotonic()) if self.target == "locked" else None
            return {"pose": (self.x, self.y, self.th), "nav": self.nav, "target": self.target,
                    "progress": self.progress, "distance": dist, "battery": None, "boundary": False}

    def close(self):
        pass
