"""The shopping session: which screen is showing and what the trolley is doing.

The browser only draws `state()` and `tick()` and sends actions back, so a page reload
never loses a shopper's place.
"""
import json
import logging
import os
import re
import threading
import time
import urllib.parse
import urllib.request

from . import store as st

log = logging.getLogger("trolley")
BACK = {"mode": "welcome", "auto": "mode", "shopper": "auto", "list": "shopper", "qr": "shopper",
        "scan": "auto"}
MOVING = ("scan", "following", "guiding", "returning")


class ActionError(Exception):
    """Shown to the shopper as is."""


class Session:
    def __init__(self, cfg, store, robot):
        self.cfg, self.store, self.robot = cfg, store, robot
        self.lock = threading.RLock()
        self.rev = 0
        self.clients = 0
        self.ui_seen = time.monotonic()
        self.section, self._cand, self._cand_t = None, None, 0.0
        self.status = robot.status()
        self.reset()
        self.actions = {
            "start": (("welcome",), lambda a: self.show("mode")),
            "manual": (("mode",), self.do_manual),
            "auto": (("mode",), lambda a: self.show("auto")),
            "follow": (("auto",), self.do_scan),
            "guide": (("auto",), lambda a: self.show("shopper")),
            "new_user": (("shopper",), self.do_new),
            "existing_user": (("shopper",), lambda a: self.show("qr")),
            "set_item": (("list",), self.do_set_item),
            "plan": (("list",), self.do_plan),
            "pick": (("guiding",), self.do_pick),
            "next": (("guiding",), self.do_next),
            "pause": (("guiding",), self.do_pause),
            "resume": (("guiding",), self.do_resume),
            "rescan": (("following", "scan"), self.do_scan),
            "stop": (("manual", "following", "guiding"), self.do_stop),
            "keep": (("finish",), self.do_keep),
            "done": (("finish",), lambda a: self.show("clear")),
            "empty": (("clear",), self.do_return),
            "stop_return": (("returning",), self.do_stop_return),
            "back": (tuple(BACK), self.do_back),
        }

    def reset(self):
        self.shopper, self.items, self.legs, self.leg = None, {}, [], 0
        self.phase, self.target, self.along, self.notice = None, None, 0.0, None
        self.show("welcome")

    def show(self, screen):
        self.screen, self.since = screen, time.monotonic()
        self.rev += 1

    # ---- actions -------------------------------------------------------------------

    def act(self, name, args):
        if name == "qr":
            return self.do_qr(str(args.get("code", "")))
        if name not in self.actions:
            raise ActionError("Unknown action.")
        screens, fn = self.actions[name]
        with self.lock:
            if self.screen not in screens:
                return           # a late or double tap: the screen has already moved on
            self.notice = None
            fn(args)
            self.rev += 1

    def do_back(self, args):
        if self.screen == "scan":
            self.robot.stop()
        self.show(BACK[self.screen])

    def do_manual(self, args):
        self.robot.manual()
        self.show("manual")

    def do_scan(self, args):
        self.robot.scan()
        self.target = "scanning"
        self.show("scan")

    def do_new(self, args):
        if self.shopper:
            self.shopper, self.items = None, {}
        self.show("list")

    def do_set_item(self, args):
        p = self.store.products.get(args.get("id"))
        qty = args.get("qty")
        if not p or type(qty) is not int:
            raise ActionError("That item is not in this store.")
        if qty <= 0:
            self.items.pop(p["id"], None)
        else:
            self.items[p["id"]] = {"id": p["id"], "qty": min(qty, 99), "picked": False}

    def do_qr(self, text):
        with self.lock:
            if self.screen != "qr":
                return
        code = text.strip()
        if code.startswith("trolley:"):
            code = code[8:]
        if not re.fullmatch(r"[A-Za-z0-9._-]{3,200}", code):
            raise ActionError("That is not a shopping list code. Open the list in your app and try again.")
        data = self.fetch_list(code)
        items, missing = {}, []
        for row in data.get("items") or []:
            p = self.store.products.get(row.get("id")) or self.store.find_product(row.get("name", ""))
            if p:
                items[p["id"]] = {"id": p["id"], "qty": max(1, min(int(row.get("qty") or 1), 99)),
                                  "picked": False}
            else:
                missing.append(str(row.get("name") or row.get("id"))[:60])
        with self.lock:
            if self.screen != "qr":
                return
            self.shopper, self.items = str(data.get("name") or "there")[:40], items
            self.notice = "Not sold here: " + ", ".join(missing[:5]) if missing else None
            self.show("list")

    def fetch_list(self, code):
        api = self.cfg["mobile_api"]
        if not api["url"]:
            data = st.load_json("shoppers.json").get(code)
            if not data:
                raise ActionError("No shopping list found for that code.")
            return data
        req = urllib.request.Request(api["url"].replace("{code}", urllib.parse.quote(code, safe="")),
                                     headers={"Accept": "application/json"})
        token = os.environ.get(api["token_env"], "")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(req, timeout=api["timeout"]) as r:
                data = json.loads(r.read(1_000_000).decode("utf-8"))
            if not isinstance(data, dict) or not all(isinstance(i, dict) for i in data.get("items") or []):
                raise ValueError("unexpected reply shape")
            return data
        except (OSError, ValueError) as e:
            log.warning("mobile API: %s", e)
            raise ActionError("I couldn't fetch your list. Try again, or make a new list here.")

    def do_plan(self, args):
        if not self.items:
            raise ActionError("Add at least one item first.")
        for i in self.items.values():
            i["picked"] = False
        self.legs, self.leg = [], 0
        self.show("routing")
        threading.Thread(target=self.compute_route, args=(self.pose(),), daemon=True).start()

    def pose(self):
        p = self.status["pose"]
        return (p[0], p[1]) if p else self.store.nest

    def compute_route(self, start):
        ids = {self.store.products[i]["section"] for i in self.items}
        stops = {s["id"]: tuple(s["stop"]) for s in self.store.sections if s["id"] in ids}
        try:
            plan = self.store.plan(start, stops, self.store.checkout)
        except ValueError as e:
            log.error("route: %s", e)
            with self.lock:
                self.notice = "I couldn't find a route. Please ask a staff member."
                self.show("list")
            return
        with self.lock:
            if self.screen != "routing":
                return
            self.legs = [{"section": k or "front", "checkout": k is None, "path": p} for k, p in plan]
            self.rev += 1

    def start_leg(self):
        # Plan again from where the trolley really is (it may have been paused or moved).
        leg = self.legs[self.leg]
        leg["path"] = self.store.path(self.pose(), leg["path"][-1])
        self.phase, self.along = "moving", 0.0
        self.robot.goto(leg["path"], "guide")

    def do_pick(self, args):
        item = self.items.get(args.get("id"))
        if item:
            item["picked"] = not item["picked"]

    def do_next(self, args):
        """Leave this stop, or skip the one we are driving to."""
        if self.leg + 1 >= len(self.legs):
            if self.phase == "arrived":
                self.finish()
            return
        self.leg += 1
        self.start_leg()

    def do_pause(self, args):
        if self.phase == "moving":
            self.robot.stop()
            self.phase = "paused"

    def do_resume(self, args):
        if self.phase in ("paused", "blocked"):
            self.start_leg()

    def do_stop(self, args):
        self.finish()

    def finish(self):
        self.robot.stop()
        self.items = {k: v for k, v in self.items.items() if not v["picked"]}
        self.show("finish")

    def do_keep(self, args):
        self.show("mode")

    def do_return(self, args):
        self.shopper, self.items = None, {}
        self.phase = "moving"
        self.robot.goto(self.store.path(self.pose(), self.store.nest), "return")
        self.show("returning")

    def do_stop_return(self, args):
        self.robot.stop()
        self.show("clear")

    # ---- 10 Hz loop ----------------------------------------------------------------

    def update(self):
        with self.lock:              # read and react together, so a tap can't land in between
            s = self.status = self.robot.status()
            now = time.monotonic()
            self.sense_section(now)
            self.watch_ui(now)
            fn = getattr(self, "on_" + self.screen, None)
            if fn:
                fn(s, now)
        if s["qr"]:
            try:
                self.do_qr(s["qr"])
            except ActionError as e:
                with self.lock:
                    self.notice = str(e)
                    self.rev += 1

    def sense_section(self, now):
        p = self.status["pose"]
        sec = self.store.section_at(p[0], p[1]) if p else None
        if sec != self._cand:
            self._cand, self._cand_t = sec, now
        if sec != self.section and (self.section is None or now - self._cand_t > 0.8):
            self.section = sec       # settled, so ads don't flicker at the edge of an aisle

    def watch_ui(self, now):
        """No screen means no stop button, so never keep driving without one."""
        if self.clients:
            self.ui_seen = now
        elif self.screen in MOVING and now - self.ui_seen > self.cfg["ui_lost_stop_seconds"]:
            log.warning("screen disconnected: stopping the trolley")
            self.ui_seen = now
            if self.screen == "guiding":
                self.do_pause({})
                self.rev += 1
            elif self.screen == "returning":
                self.do_stop_return({})
            elif self.target != "lost":
                self.robot.stop()
                self.set_target("lost")
                self.show("following")

    def set_target(self, value):
        if self.target != value:
            self.target = value
            self.rev += 1

    def on_scan(self, s, now):
        if self.target != "scanning":
            return
        if s["target"] == "locked":
            self.target = "locked"
            self.robot.follow()
            self.show("following")
        elif now - self.since > self.cfg["scan_timeout"]:
            self.robot.stop()
            self.set_target("timeout")

    def on_following(self, s, now):
        if self.target == "locked" and s["target"] == "lost":
            self.robot.stop()
            self.set_target("lost")

    def on_routing(self, s, now):
        if self.legs and now - self.since > 4:
            self.show("guiding")
            self.start_leg()

    def on_guiding(self, s, now):
        if self.phase != "moving":
            return
        if s["nav"] == "arrived":
            self.phase = "arrived"
            self.rev += 1
        elif s["nav"] == "failed":
            self.phase = "blocked"
            self.rev += 1
        elif s["pose"]:
            leg = self.legs[self.leg]
            self.along, off = st.project(leg["path"], s["pose"][0], s["pose"][1], self.along)
            if off > 2.5:            # Nav2 took another way: redraw from here
                leg["path"], self.along = self.store.path(self.pose(), leg["path"][-1]), 0.0
                self.rev += 1

    def on_returning(self, s, now):
        if s["nav"] == "arrived":
            self.robot.stop()
            self.reset()
        elif s["nav"] == "failed" and self.phase != "blocked":
            self.phase = "blocked"
            self.rev += 1

    # ---- what the browser sees -----------------------------------------------------

    def state(self):
        with self.lock:
            return {"rev": self.rev, "screen": self.screen, "shopper": self.shopper,
                    "items": list(self.items.values()), "legs": self.legs, "leg": self.leg,
                    "phase": self.phase, "target": self.target, "notice": self.notice}

    def tick(self):
        with self.lock:
            s = self.status
            t = {"rev": self.rev, "pose": s["pose"], "section": self.section, "progress": s["progress"],
                 "distance": s["distance"], "battery": s["battery"]}
            if self.screen == "guiding" and self.legs:
                path = self.legs[self.leg]["path"]
                here = 0.0 if self.phase == "arrived" else max(0.0, st.length(path) - self.along)
                total = here + sum(st.length(g["path"]) for g in self.legs[self.leg + 1:])
                turn, dist = st.next_turn(path, self.along)
                t.update(along=self.along, turn=turn, turn_in=dist, to_stop=here, remaining=total,
                         minutes=total / self.cfg["walk_speed"] / 60)
            return t
