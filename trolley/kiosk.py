"""Developer options: leave full screen, go back to it, or close the screen.

run.sh owns the browser. It passes a mode file and its process id in the environment; we write
the wanted mode to the file and send SIGUSR1. Without run.sh (./run.sh --server) this is off.
"""
import hmac
import os
import shlex
import signal
import subprocess
import threading
import time
from pathlib import Path

from .session import ActionError
from .store import ROOT

TRIES, WAIT = 5, 30          # wrong PINs before a pause, and its length in seconds


class Kiosk:
    def __init__(self, pin, sensor_test="", env=os.environ, clock=time.monotonic):
        self.pin, self.clock, self.lock = str(pin), clock, threading.Lock()
        self.file, self.pid = env.get("TROLLEY_KIOSK_FILE"), int(env.get("TROLLEY_KIOSK_PID") or 0)
        self.wrong, self.until = 0, 0.0
        self.sensor_test, self.child = shlex.split(sensor_test), None

    def mode(self):
        """'full', 'window', or None when there is no kiosk to control."""
        try:
            return Path(self.file).read_text().strip() if self.file and self.pid else None
        except OSError:
            return None

    def check(self, pin):
        with self.lock:
            if self.clock() < self.until:
                raise ActionError("Too many wrong PINs. Wait %d seconds." % (self.until - self.clock() + 1))
            if hmac.compare_digest(self.pin.encode(), str(pin).encode()):
                self.wrong = 0
                return
            self.wrong += 1
            if self.wrong >= TRIES:
                self.wrong, self.until = 0, self.clock() + WAIT
        raise ActionError("Wrong PIN.")

    def act(self, pin, do):
        self.check(pin)
        if do == "unlock":
            return
        if do == "sensors" and self.sensor_test:
            return self.open_sensors()
        if do not in ("full", "window", "close") or not self.mode():
            raise ActionError("That is not available here.")
        Path(self.file).write_text(do)
        threading.Timer(0.3, os.kill, (self.pid, signal.SIGUSR1)).start()     # let the reply go out first

    def open_sensors(self):
        """Open the live sensor view in its own window, over this screen."""
        with self.lock:
            if self.child and self.child.poll() is None:
                raise ActionError("The sensor test is already open.")
            try:
                self.child = subprocess.Popen(self.sensor_test, cwd=ROOT, start_new_session=True)
                self.child.wait(1.5)
            except subprocess.TimeoutExpired:
                return                      # still running, as it should be
            except OSError:
                pass
        raise ActionError("The sensor test did not start. Another program may be using the sensors.")

    def close(self):
        if self.child and self.child.poll() is None:
            self.child.terminate()
            try:
                self.child.wait(8)
            except subprocess.TimeoutExpired:
                self.child.kill()
