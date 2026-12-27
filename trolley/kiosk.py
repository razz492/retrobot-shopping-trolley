"""Developer options: leave full screen, go back to it, or close the screen.

run.sh owns the browser. It passes a mode file and its process id in the environment; we write
the wanted mode to the file and send SIGUSR1. Without run.sh (./run.sh --server) this is off.
"""
import hmac
import os
import signal
import threading
import time
from pathlib import Path

from .session import ActionError

TRIES, WAIT = 5, 30          # wrong PINs before a pause, and its length in seconds


class Kiosk:
    def __init__(self, pin, env=os.environ, clock=time.monotonic):
        self.pin, self.clock, self.lock = str(pin), clock, threading.Lock()
        self.file, self.pid = env.get("TROLLEY_KIOSK_FILE"), int(env.get("TROLLEY_KIOSK_PID") or 0)
        self.wrong, self.until = 0, 0.0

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
        if do not in ("full", "window", "close") or not self.mode():
            raise ActionError("That is not available here.")
        Path(self.file).write_text(do)
        threading.Timer(0.3, os.kill, (self.pid, signal.SIGUSR1)).start()     # let the reply go out first
