import copy
import math
import time
import unittest

from trolley import store as st
from trolley.__main__ import load_json
from trolley.robots.sim import SimRobot
from trolley.session import ActionError, Session

STORE = st.Store()


def make(**over):
    cfg = copy.deepcopy(load_json("config.json"))
    cfg["sim"] = {"speed": 400, "scan_seconds": 0.05}
    cfg.update(over)
    s = Session(cfg, STORE, SimRobot(cfg, STORE))
    s.clients = 1
    return s


def until(s, cond, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        s.update()
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError("timed out on %s/%s" % (s.screen, s.phase))


def do(s, *names):
    for n in names:
        s.act(n, {})


class Data(unittest.TestCase):
    def test_config_is_consistent(self):
        ids = {s["id"] for s in STORE.sections}
        self.assertEqual(ids, set(STORE.ads))
        for p in STORE.products.values():
            self.assertIn(p["section"], ids)
        for ads in STORE.ads.values():
            for ad in ads:
                self.assertTrue((st.ROOT / "ui/ads" / ad["image"]).is_file(), ad["image"])
        for s in STORE.sections:
            self.assertGreaterEqual(STORE._gap(*s["stop"]), st.CLEARANCE, s["id"])
            self.assertEqual(STORE.section_at(*s["stop"]), s["id"])


class Routing(unittest.TestCase):
    def test_paths_never_cross_shelves(self):
        pts = [s["stop"] for s in STORE.sections] + [STORE.nest]
        for a in pts:
            for b in pts:
                path = STORE.path(a, b)
                for p, q in zip(path, path[1:]):
                    for i in range(21):
                        x, y = p[0] + (q[0] - p[0]) * i / 20, p[1] + (q[1] - p[1]) * i / 20
                        self.assertGreater(STORE._gap(x, y), 0.3)

    def test_plan_visits_everything_and_ends_at_checkout(self):
        stops = {s["id"]: tuple(s["stop"]) for s in STORE.sections if s["id"] != "front"}
        legs = STORE.plan(STORE.nest, stops, STORE.checkout)
        self.assertEqual({k for k, _ in legs}, set(stops) | {None})
        self.assertEqual(legs[-1][1][-1], STORE.checkout)
        for (_, a), (_, b) in zip(legs, legs[1:]):
            self.assertEqual(a[-1], b[0])

    def test_turns(self):
        right = [(0, 0), (5, 0), (5, 5)]          # east, then south on a y-down plan
        self.assertEqual(st.next_turn(right, 1), ("right", 4))
        self.assertEqual(st.next_turn([(0, 0), (5, 0), (5, -5)], 1)[0], "left")
        self.assertEqual(st.next_turn(right, 6), ("straight", 4))


class Flow(unittest.TestCase):
    def test_manual_then_return_to_nest(self):
        s = make()
        do(s, "start", "manual", "stop")
        self.assertEqual(s.screen, "finish")
        do(s, "keep")
        self.assertEqual(s.screen, "mode")
        do(s, "manual", "stop", "done", "empty")
        until(s, lambda: s.screen == "welcome")
        self.assertLess(math.dist(s.pose(), STORE.nest), 0.1)

    def test_follow_and_stop(self):
        s = make()
        do(s, "start", "auto", "follow")
        until(s, lambda: s.screen == "following")
        do(s, "stop")
        self.assertEqual((s.screen, s.robot.nav), ("finish", "idle"))

    def test_scan_timeout_and_lost_target(self):
        s = make(scan_timeout=0, sim={"speed": 1, "scan_seconds": 60})
        do(s, "start", "auto", "follow")
        until(s, lambda: s.target == "timeout")
        s = make()
        do(s, "start", "auto", "follow")
        until(s, lambda: s.screen == "following")
        s.robot.target = "lost"
        until(s, lambda: s.target == "lost")
        self.assertEqual(s.robot.nav, "idle")
        do(s, "rescan")
        until(s, lambda: s.screen == "following" and s.target == "locked")

    def test_guide_with_qr(self):
        s = make()
        do(s, "start", "auto", "guide", "existing_user")
        for bad in ("nope-1", "https://x.y/?a=b", ""):
            with self.assertRaises(ActionError):
                s.act("qr", {"code": bad})
        s.act("qr", {"code": "trolley:AINA-2041"})
        self.assertEqual((s.screen, s.shopper, len(s.items)), ("list", "Aina", 5))
        do(s, "plan")
        until(s, lambda: s.screen == "guiding")
        for leg in list(s.legs):
            until(s, lambda: s.phase == "arrived")
            for i in list(s.items.values()):
                if STORE.products[i["id"]]["section"] == leg["section"]:
                    s.act("pick", {"id": i["id"]})
            do(s, "next")
        self.assertEqual((s.screen, s.items), ("finish", {}))

    def test_pause_resume_and_unpicked_items_stay(self):
        s = make(sim={"speed": 1, "scan_seconds": 1})
        do(s, "start", "auto", "guide", "new_user")
        with self.assertRaises(ActionError):
            do(s, "plan")
        s.act("set_item", {"id": "bananas", "qty": 2})
        do(s, "plan")
        until(s, lambda: s.screen == "guiding")
        do(s, "pause")
        self.assertEqual(s.robot.nav, "idle")
        do(s, "resume")
        self.assertEqual(s.robot.nav, "moving")
        do(s, "stop", "keep", "auto", "guide", "new_user")
        self.assertIn("bananas", s.items)

    def test_trolley_stops_when_the_screen_disappears(self):
        s = make(ui_lost_stop_seconds=0.1)
        do(s, "start", "auto", "follow")
        until(s, lambda: s.screen == "following")
        s.clients = 0
        until(s, lambda: s.target == "lost")
        self.assertEqual(s.robot.nav, "idle")

    def test_late_taps_are_ignored(self):
        s = make()
        do(s, "start", "empty", "next", "stop")
        self.assertEqual(s.screen, "mode")


if __name__ == "__main__":
    unittest.main()
