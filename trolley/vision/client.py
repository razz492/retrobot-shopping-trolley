"""Joins the camera process to a robot adapter: the camera decides who is followed, the adapter drives."""
import json
import logging
import subprocess
import threading
import time
import urllib.request

from ..store import ROOT

log = logging.getLogger("trolley.vision")
FRESH, GIVE_UP = 1.0, 3.0           # seconds without news before the trolley waits / gives up


class VisionRobot:
    """Same surface as the adapter it wraps (see robots/__init__.py)."""

    def __init__(self, robot, cfg, start=True):
        self.robot, self.cfg = robot, cfg["vision"]
        self.url = "http://127.0.0.1:%d" % self.cfg["port"]
        self.want, self.seq = "idle", 0
        self.target, self.following, self.driving = "none", False, False
        self.news, self.news_t, self.proc = {}, 0.0, None
        self.quit = threading.Event()
        if start:
            self.thread = threading.Thread(target=self._watch, daemon=True)
            self.thread.start()

    def __getattr__(self, name):        # demo_walk, for example
        return getattr(self.__dict__["robot"], name)

    # ---- talking to the camera process, never from the caller's thread ----------------

    def _start(self):
        python = ROOT / self.cfg["python"]
        cmd = [str(python), "-m", "trolley.vision.worker", "--port", str(self.cfg["port"])]
        if self.cfg["video"]:
            cmd += ["--video", self.cfg["video"]]
        if self.cfg["log"]:
            cmd += ["--log", self.cfg["log"]]
        # The worker quits when this pipe closes, so it can't outlive the app.
        self.proc = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.PIPE)

    def _watch(self):
        while not self.quit.wait(0.07):
            if self.proc is None or self.proc.poll() is not None:
                try:
                    self._start()
                except OSError as e:
                    log.error("the camera process can't start (run ./install.sh --camera): %s", e)
                    self.quit.wait(10)
                    continue
                self.quit.wait(2)
            try:
                want, seq = self.want, self.seq
                with urllib.request.urlopen(self.url + "/status", timeout=1) as r:
                    news = json.load(r)
                # After a restart it has forgotten the person: only a scan may be asked for again.
                if news.get("seq") != seq and self.target != "locked":
                    body = json.dumps({"mode": want, "seq": seq}).encode()
                    urllib.request.urlopen(urllib.request.Request(
                        self.url + "/mode", body, {"Content-Type": "application/json"}), timeout=1).close()
                self.hear(news, time.monotonic())
            except (OSError, ValueError):
                pass

    def hear(self, news, now):
        if news.get("seq") == self.seq and now - news.get("t", 0) < FRESH:
            self.news, self.news_t = news, news["t"]

    def frame(self):
        """The latest camera picture (JPEG), or None while the camera is off."""
        try:
            with urllib.request.urlopen(self.url + "/frame", timeout=1) as r:
                return r.read()
        except OSError:
            return None

    # ---- the adapter surface -----------------------------------------------------------

    def _camera(self, want):
        self.want, self.seq = want, self.seq + 1
        self.news, self.news_t = {}, time.monotonic()
        self.following = self.driving = False
        self.target = "scanning" if want == "scan" else "none"

    def _then(self, name, *args):
        self._camera("idle")
        getattr(self.robot, name)(*args)

    def manual(self):
        self._then("manual")

    def lock(self):
        self._then("lock")

    def locate(self):
        self._then("locate")

    def stop(self):
        self._then("stop")

    def goto(self, path, mode):
        self._then("goto", path, mode)

    def scan(self):
        self.robot.stop()
        self._camera("scan")

    def follow(self):
        self.following = self.driving = True
        self.robot.follow()

    def status(self):
        s, news = self.robot.status(), self.news
        quiet = time.monotonic() - self.news_t
        if self.target == "scanning" and news.get("state") == "locked":
            self.target = "locked"
        elif self.target == "locked" and (news.get("state") == "lost" or quiet > GIVE_UP):
            self.target = "lost"
        seen = self.target == "locked" and quiet < FRESH and bool(news.get("visible"))
        if self.following and seen != self.driving:     # stand still while they are out of sight
            self.driving = seen
            self.robot.follow() if seen else self.robot.stop()
        return {**s, "target": self.target, "progress": news.get("progress", 0.0), "visible": seen,
                "distance": news.get("distance") if seen else None, "hint": news.get("hint")}

    def close(self):
        self.quit.set()
        self.thread.join(timeout=4)
        if self.proc:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.robot.close()
