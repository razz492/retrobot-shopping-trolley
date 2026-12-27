"""The shopping session: which screen is showing and what the trolley is doing.

The browser only draws `state()` and `tick()` and sends actions back, so a page reload
never loses a shopper's place.
"""
import json
import logging
import math
import os
import secrets
import socket
import threading
import time
import urllib.error
import urllib.request

from . import store as st

log = logging.getLogger("trolley")
BACK = {"mode": "welcome", "auto": "mode", "shopper": "auto", "list": "shopper", "qr": "shopper",
        "scan": "auto"}
# Screens where the trolley is allowed to stand in a no-go area: it is locked or leaving.
LEAVING = ("restricted", "locating", "returning", "clear")
MOVING = ("scan", "following", "guiding", "returning")


class ActionError(Exception):
    """Shown to the shopper as is."""


def lan_address():
    """This machine's address on the local network (no packet is sent)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class Session:
    def __init__(self, cfg, store, robot):
        self.cfg, self.store, self.robot = cfg, store, robot
        self.lock = threading.RLock()
        self.rev = 0
        self.clients = 0
        self.ui_seen = time.monotonic()
        self.section, self._cand, self._cand_t = None, None, 0.0
        self.status = robot.status()
        self.place = self.edge = self.zone = self._zone_t = None
        self.reset()
        self.actions = {
            "start": (("welcome",), lambda a: self.show("mode")),
            "manual": (("mode",), self.do_manual),
            "auto": (("mode",), lambda a: self.show("auto")),
            "follow": (("auto",), self.do_scan),
            "guide": (("auto",), lambda a: self.show("shopper")),
            "new_user": (("shopper",), self.do_new),
            "existing_user": (("shopper",), self.do_existing),
            "demo_link": (("qr",), self.do_demo_link),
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
            "empty": (("clear", "restricted", "locating"), self.do_locate),
            "demo_walk": (("manual", "following"), self.do_demo_walk),
            "stop_return": (("returning",), self.do_stop_return),
            "back": (tuple(BACK), self.do_back),
        }

    def reset(self):
        self.shopper, self.items, self.legs, self.leg = None, {}, [], 0
        self.pair = self.old_pair = self.demo = None
        self.phase, self.target, self.along, self.notice = None, None, 0.0, None
        self.show("welcome")

    def show(self, screen):
        self.screen, self.since, self.demo = screen, time.monotonic(), None
        self.rev += 1

    # ---- actions -------------------------------------------------------------------

    def act(self, name, args):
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

    # ---- linking a phone: the trolley shows a one-time QR code, the phone scans it ---

    def do_existing(self, args):
        self.pair = self.old_pair = None
        self.new_pair()
        self.show("qr")
        if self.cfg["mobile_api"]["poll_url"]:
            threading.Thread(target=self.poll_api, args=(self.since,), daemon=True).start()

    def new_pair(self):
        token = secrets.token_urlsafe(16)
        api, demo = self.cfg["mobile_api"], self.cfg["phone_demo"]
        url = (api["open_url"].replace("{token}", token) if api["poll_url"] else
               "http://%s:%s/?t=%s" % (demo["public_host"] or lan_address(), demo["port"], token))
        self.old_pair = self.pair    # still good for someone who scanned just before the change
        self.pair = {"token": token, "url": url, "state": "waiting", "t": time.monotonic()}
        self.rev += 1

    def phone_hello(self, token):
        """A phone opened the link in the QR code."""
        with self.lock:
            pair = next((p for p in (self.pair, self.old_pair)
                         if p and secrets.compare_digest(p["token"].encode(), str(token).encode())), None)
            if self.screen != "qr" or not pair:
                raise ActionError("This code has expired. Scan the new one on the trolley.")
            if pair["state"] != "scanned":
                pair.update(state="scanned", t=time.monotonic())
                self.pair, self.old_pair = pair, None
                self.rev += 1

    def phone_link(self, token, data):
        """The phone sent its shopping list."""
        with self.lock:
            self.phone_hello(token)
            self.load_list(data)

    def do_demo_link(self, args):
        data = None if self.cfg["mobile_api"]["poll_url"] else st.load_json("shoppers.json").get(args.get("code"))
        if not data:
            raise ActionError("No shopping list found.")
        self.load_list(data)

    def load_list(self, data):
        rows = data.get("items") or []
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("unexpected list shape")
        items, missing = {}, []
        for row in rows:
            p = self.store.products.get(row.get("id")) or self.store.find_product(row.get("name", ""))
            if p:
                items[p["id"]] = {"id": p["id"], "qty": max(1, min(int(row.get("qty") or 1), 99)),
                                  "picked": False}
            else:
                missing.append(str(row.get("name") or row.get("id"))[:60])
        self.shopper, self.items = str(data.get("name") or "there")[:40], items
        self.notice = "Not sold here: " + ", ".join(missing[:5]) if missing else None
        self.pair = self.old_pair = None
        self.show("list")

    def poll_api(self, since):
        """Ask the mobile app's server whether a phone has used our code yet."""
        fails = 0
        while True:
            with self.lock:
                if self.screen != "qr" or self.since != since:
                    return
                tokens = [p["token"] for p in (self.pair, self.old_pair) if p]
            for token in tokens:
                try:
                    data = self.ask_api(token)
                    if data and data.get("status") == "linked":
                        self.phone_link(token, data)
                    elif data and data.get("status") == "scanned":
                        self.phone_hello(token)
                    fails = 0
                except ActionError:
                    pass             # that code has just expired
                except (OSError, ValueError, TypeError, AttributeError) as e:
                    fails += 1
                    log.warning("mobile API: %s", e)
                    if fails == 3:
                        with self.lock:
                            self.notice = "I can't reach the app right now. You can make a list here instead."
                            self.rev += 1
            time.sleep(1.5)

    def ask_api(self, token):
        api = self.cfg["mobile_api"]
        req = urllib.request.Request(api["poll_url"].replace("{token}", token),
                                     headers={"Accept": "application/json"})
        secret = os.environ.get(api["token_env"], "")
        if secret:
            req.add_header("Authorization", "Bearer " + secret)
        try:
            with urllib.request.urlopen(req, timeout=api["timeout"]) as r:
                return json.loads(r.read(1_000_000).decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:        # nobody has scanned it yet
                return None
            raise

    def on_qr(self, s, now):
        limit = self.cfg["pair_seconds"] * (1 if self.pair["state"] == "waiting" else 2)
        if now - self.pair["t"] > limit:
            self.new_pair()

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

    # ---- going home: find our position first, then drive -----------------------------

    def do_locate(self, args):
        if self.screen == "locating" and self.phase != "lost":
            return
        self.shopper, self.items, self.legs, self.leg = None, {}, [], 0
        self.robot.locate()
        self.phase, self.anchor, self.steady = "locating", None, 0.0
        self.show("locating")

    def on_locating(self, s, now):
        if self.phase == "locating":
            p = s["pose"]
            if not p or not self.anchor or math.dist(p[:2], self.anchor) > 0.15:
                self.anchor, self.steady = p and p[:2], now      # not known, or still settling
            elif now - self.steady >= self.cfg["locate_seconds"]:
                self.legs = [{"section": "front", "checkout": False,
                              "path": self.store.path(self.pose(), self.store.nest)}]
                self.phase, self.along, self.steady = "found", 0.0, now
                self.rev += 1
            if self.phase == "locating" and now - self.since > self.cfg["locate_timeout"]:
                self.phase = "lost"
                self.rev += 1
        elif self.phase == "found" and now - self.steady > 2:
            self.phase = "moving"
            self.robot.goto(self.legs[0]["path"], "return")
            self.show("returning")

    def do_stop_return(self, args):
        if self.zone:
            self.enter_restricted()
        else:
            self.robot.stop()
            self.show("clear")

    # ---- no-go areas ---------------------------------------------------------------

    def watch_area(self, s, now):
        """Warn near a no-go area such as the parking lot, and lock the wheels inside it."""
        dist, name = self.store.edge(*s["pose"][:2]) if s["pose"] else (math.inf, None)
        if s["boundary"]:
            zones = self.store.map.get("restricted", [])
            dist, name = 0, name or (zones[0]["name"] if zones else "area ahead")
        edge = name if dist <= self.store.map.get("warn_distance", 3) else None
        if edge != self.edge:
            self.edge = edge
            self.rev += 1
        zone = name if dist <= 0 else None
        if not zone:
            self.zone = self._zone_t = None
        elif self._zone_t is None:
            self._zone_t = now
        elif now - self._zone_t > 0.2:       # a single jumpy reading must not lock the wheels
            self.zone = zone
            if self.screen not in LEAVING:
                log.warning("entered no-go area: %s", zone)
                self.enter_restricted()

    def enter_restricted(self):
        self.robot.lock()
        self.pair = self.old_pair = None
        self.place = self.zone
        self.show("restricted")

    def do_demo_walk(self, args):
        """Simulator only: the shopper walks towards the first no-go area, or turns back."""
        if hasattr(self.robot, "demo_walk") and self.store.map.get("restricted"):
            x, y, w, h = self.store.map["restricted"][0]["zone"]
            self.demo = "back" if self.demo == "out" else "out"
            self.robot.demo_walk((x + w / 2, y + h / 2) if self.demo == "out" else self.store.checkout)

    # ---- 10 Hz loop ----------------------------------------------------------------

    def update(self):
        with self.lock:              # read and react together, so a tap can't land in between
            s = self.status = self.robot.status()
            now = time.monotonic()
            self.sense_section(now)
            self.watch_area(s, now)
            self.watch_ui(now)
            fn = getattr(self, "on_" + self.screen, None)
            if fn:
                fn(s, now)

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
        if s["pose"] and s["nav"] == "moving":
            self.along, _ = st.project(self.legs[0]["path"], s["pose"][0], s["pose"][1], self.along)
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
                    "phase": self.phase, "target": self.target, "notice": self.notice,
                    "edge": self.edge, "place": self.place, "demo": self.demo,
                    "pair": self.pair and {"url": self.pair["url"], "state": self.pair["state"]}}

    def tick(self):
        with self.lock:
            s = self.status
            t = {"rev": self.rev, "pose": s["pose"], "section": self.section, "progress": s["progress"],
                 "distance": s["distance"], "battery": s["battery"],
                 "hint": s.get("hint"), "visible": s.get("visible", True)}
            if self.screen == "returning":
                t["along"] = self.along
            if self.screen == "guiding" and self.legs:
                path = self.legs[self.leg]["path"]
                here = 0.0 if self.phase == "arrived" else max(0.0, st.length(path) - self.along)
                total = here + sum(st.length(g["path"]) for g in self.legs[self.leg + 1:])
                turn, dist = st.next_turn(path, self.along)
                t.update(along=self.along, turn=turn, turn_in=dist, to_stop=here, remaining=total,
                         minutes=total / self.cfg["walk_speed"] / 60)
            return t
