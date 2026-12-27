import copy
import math
import signal
import tempfile
import time
import unittest
from unittest import mock

from trolley import store as st
from trolley.__main__ import load_json
from trolley.kiosk import Kiosk
from trolley.robots.sim import SimRobot
from trolley.vision.client import VisionRobot
from trolley.session import ActionError, Session

try:
    import numpy as np
    from trolley.vision.lock import PersonLock
except ImportError:
    np = None

STORE = st.Store()


def make(**over):
    cfg = copy.deepcopy(load_json("config.json"))
    cfg["sim"] = {"speed": 400, "scan_seconds": 0.05}
    cfg["locate_seconds"] = 0.1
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


class PersonFollowing(unittest.TestCase):
    """The camera says who; the adapter drives only while that person is in sight."""

    def setUp(self):
        self.s = make()
        self.v = self.s.robot = VisionRobot(self.s.robot, load_json("config.json"), start=False)
        do(self.s, "start", "auto", "follow")

    def news(self, **kw):
        self.v.hear({"seq": self.v.seq, "t": time.monotonic(), **kw}, time.monotonic())
        self.s.update()

    def test_locks_waits_and_gives_up(self):
        self.news(state="scanning", progress=0.4, hint="ok")
        self.assertEqual((self.s.screen, self.s.tick()["progress"]), ("scan", 0.4))
        self.news(state="locked", visible=True, distance=1.4)
        self.news(state="locked", visible=True, distance=1.4)
        self.assertEqual((self.s.screen, self.s.status["nav"]), ("following", "moving"))
        self.news(state="locked", visible=False)
        self.s.update()
        self.assertEqual((self.s.target, self.s.status["nav"], self.s.tick()["visible"]), ("locked", "idle", False))
        self.news(state="locked", visible=True, distance=1.5)
        self.s.update()
        self.assertEqual(self.s.status["nav"], "moving")
        self.news(state="lost")
        self.s.update()
        self.assertEqual((self.s.target, self.s.status["nav"], self.v.want), ("lost", "idle", "idle"))

    def test_stops_when_the_camera_process_goes_quiet(self):
        self.news(state="locked", visible=True)
        self.news(state="locked", visible=True)
        self.v.news_t -= 1.5
        self.s.update()
        self.s.update()
        self.assertEqual((self.s.target, self.s.status["nav"]), ("locked", "idle"))
        self.v.news_t -= 2
        self.s.update()
        self.assertEqual(self.s.target, "lost")

    def test_ignores_news_about_an_earlier_scan(self):
        self.v.hear({"seq": self.v.seq - 1, "t": time.monotonic(), "state": "locked"}, time.monotonic())
        self.s.update()
        self.assertEqual(self.s.screen, "scan")


@unittest.skipUnless(np, "needs numpy")
class OnePerson(unittest.TestCase):
    ANNA, BEN = (np.eye(8)[0], np.eye(8)[1]) if np else (None, None)

    def setUp(self):
        self.lock, self.t = PersonLock(), 0.0
        self.lock.scan()

    def see(self, seconds, *people):
        for _ in range(round(seconds * 10)):
            self.t += 0.1
            i = self.lock.update([{"box": (x - .15, .1, x + .15, .9), "dist": d, "emb": e} for x, d, e in people], self.t)
        return i, self.lock.status(self.t)

    def test_scan_wants_one_person_close_and_still(self):
        self.assertEqual(self.see(4)[1]["hint"], "nobody")
        self.assertEqual(self.see(4, (.5, 4.0, self.ANNA))[1]["hint"], "far")
        self.assertEqual(self.see(4, (.5, 0.4, self.ANNA))[1]["hint"], "near")
        self.assertEqual(self.see(4, (.1, 1.5, self.ANNA))[1]["hint"], "side")
        self.assertEqual(self.see(4, (.3, 1.5, self.ANNA), (.7, 1.5, self.BEN))[1]["hint"], "crowd")
        self.assertEqual(self.see(1, (.5, 1.5, self.ANNA))[1]["state"], "scanning")
        self.assertEqual(self.see(6, (.5, 1.5, self.ANNA), (.8, 2.3, self.BEN))[1]["state"], "locked")

    def test_a_missed_picture_does_not_restart_the_scan(self):
        self.see(.8, (.5, 1.5, self.ANNA))
        self.see(.2)
        self.see(.3, (.5, 1.5, self.ANNA), (.8, 1.6, self.BEN))      # someone squeezes past
        self.assertEqual(self.see(.5, (.5, 1.5, self.ANNA))[1]["hint"], "turn")
        self.assertEqual(self.see(5, (.5, 1.5, self.ANNA))[1]["state"], "locked")

    def test_someone_swapping_in_restarts_the_scan(self):
        self.see(1, (.5, 1.5, self.ANNA))
        self.assertEqual(self.see(1, (.5, 1.5, self.BEN))[1]["state"], "scanning")

    def locked(self):
        self.see(6.5, (.5, 1.5, self.ANNA))
        self.assertEqual(self.lock.state, "locked")

    def test_never_takes_a_stranger(self):
        self.locked()
        self.assertEqual(self.see(1, (.5, 1.5, self.ANNA), (.8, 1.2, self.BEN))[0], 0)
        i, s = self.see(2, (.5, 1.5, self.BEN))      # Ben stands exactly where Anna was
        self.assertEqual((i, s["state"], s["visible"], s["distance"]), (None, "locked", False, None))
        self.assertEqual(self.see(2, (.5, 1.5, self.BEN))[1]["state"], "lost")

    def test_keeps_someone_who_never_left_the_picture(self):
        self.locked()
        turn = lambda a: np.cos(a) * self.ANNA + np.sin(a) * np.eye(8)[2]
        for a in np.linspace(0, 1.3, 14):            # ends up looking nothing like the scan
            i, s = self.see(.1, (.5, 1.0, turn(a)))
        self.assertEqual((i, s["visible"]), (0, True))
        self.assertEqual(self.see(1, (.5, 1.0, turn(1.3)))[0], 0)
        self.assertIsNone(self.see(4, (.5, 1.0, turn(1.3)))[0])       # but not for ever

    def test_learns_the_back_while_they_turn(self):
        back = np.eye(8)[2]
        self.see(1.6, (.5, 1.5, self.ANNA))
        for a in np.linspace(0, np.pi / 2, 50):
            self.see(.1, (.5, 1.5, np.cos(a) * self.ANNA + np.sin(a) * back))
        self.assertEqual(self.lock.state, "locked")
        self.see(1.5)
        self.assertEqual(self.see(.5, (.4, 1.8, back))[0], 0)

    def test_picks_the_same_person_up_again(self):
        self.locked()
        self.see(1.5)
        i, s = self.see(.6, (.3, 1.5, self.BEN), (.7, 2.0, self.ANNA))
        self.assertEqual((i, s["visible"]), (1, True))

    def test_two_people_dressed_the_same_means_wait(self):
        self.locked()
        self.see(1)
        self.assertIsNone(self.see(1, (.3, 1.5, self.ANNA), (.7, 1.5, self.ANNA))[0])


class Data(unittest.TestCase):
    def test_config_is_consistent(self):
        ids = {s["id"] for s in STORE.sections}
        self.assertEqual(ids, set(STORE.ads))
        for p in STORE.products.values():
            self.assertIn(p["section"], ids)
        for section, ads in STORE.ads.items():
            self.assertTrue(any(ad.get("big") for ad in ads), section)
            self.assertGreaterEqual(len({ad["brand"] for ad in ads}), 3, section)
            for ad in ads:
                self.assertTrue((st.ROOT / "ui/ads" / ad["image"]).is_file(), ad["image"])
        for s in STORE.sections:
            self.assertGreaterEqual(STORE._gap(*s["stop"]), st.CLEARANCE, s["id"])
            self.assertEqual(STORE.section_at(*s["stop"]), s["id"])
            self.assertGreater(STORE.edge(*s["stop"])[0], STORE.map["warn_distance"])


class Developer(unittest.TestCase):
    def test_pin_guards_the_kiosk_and_pauses_after_wrong_tries(self):
        now = [0.0]
        with tempfile.NamedTemporaryFile("w+") as f, mock.patch("trolley.kiosk.os.kill") as kill:
            f.write("full"); f.flush()
            k = Kiosk("4321", "", {"TROLLEY_KIOSK_FILE": f.name, "TROLLEY_KIOSK_PID": "99"}, lambda: now[0])
            for _ in range(5):
                self.assertRaisesRegex(ActionError, "Wrong", k.act, "0000", "window")
            self.assertRaisesRegex(ActionError, "Too many", k.act, "4321", "window")
            self.assertEqual(k.mode(), "full")
            now[0] = 31
            k.act("4321", "unlock")
            self.assertRaises(ActionError, k.act, "4321", "reboot")
            k.act("4321", "window")
            self.assertEqual(k.mode(), "window")
            time.sleep(0.5)
            kill.assert_called_once_with(99, signal.SIGUSR1)

    def test_off_without_run_sh(self):
        k = Kiosk("4321", env={})
        self.assertIsNone(k.mode())
        self.assertRaises(ActionError, k.act, "4321", "close")

    def test_sensor_test_opens_once_and_reports_a_failed_start(self):
        k = Kiosk("4321", "sleep 30", {})
        self.assertRaises(ActionError, k.act, "0000", "sensors")
        k.act("4321", "sensors")
        self.assertRaisesRegex(ActionError, "already", k.act, "4321", "sensors")
        k.close()
        self.assertIsNotNone(k.child.poll())
        self.assertRaisesRegex(ActionError, "did not start", Kiosk("4321", "false", {}).act, "4321", "sensors")
        self.assertRaisesRegex(ActionError, "not available", Kiosk("4321", "", {}).act, "4321", "sensors")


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
        token = s.pair["token"]
        self.assertIn(token, s.state()["pair"]["url"])
        aina = load_json("shoppers.json")["AINA-2041"]
        for bad in ("nope", "", None, "\u00e9"):
            with self.assertRaises(ActionError):
                s.phone_link(bad, aina)
        s.phone_hello(token)
        self.assertEqual(s.state()["pair"]["state"], "scanned")
        s.phone_link(token, aina)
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
        with self.assertRaises(ActionError):      # a used code is dead
            s.phone_link(token, aina)

    def test_qr_code_renews_itself(self):
        s = make(pair_seconds=0.1)
        do(s, "start", "auto", "guide", "existing_user")
        first = s.pair["token"]
        until(s, lambda: s.pair["token"] != first)
        s.phone_hello(first)                      # scanned just before it changed: still fine
        self.assertEqual(s.pair["token"], first)
        until(s, lambda: s.pair["token"] != first)
        do(s, "back")
        with self.assertRaises(ActionError):
            s.phone_hello(s.pair["token"])

    def test_mobile_api(self):
        replies = [None, {"status": "scanned"}, OSError("down"),
                   {"status": "linked", "name": "Mei", "items": [{"name": "Fresh milk", "qty": 2}, {"name": "Moon dust"}]}]
        cfg = {"open_url": "https://app.example/l/{token}", "poll_url": "https://api.example/{token}",
               "token_env": "X", "timeout": 1}
        s = make(mobile_api=cfg)

        def ask(token):
            r = replies.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        s.ask_api = ask
        do(s, "start", "auto", "guide", "existing_user")
        self.assertTrue(s.pair["url"].startswith("https://app.example/l/"))
        until(s, lambda: s.screen == "list")
        self.assertEqual((s.shopper, list(s.items)), ("Mei", ["fresh-milk"]))
        self.assertIn("Moon dust", s.notice)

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

    def test_no_go_area_warns_then_locks_then_goes_home(self):
        for start in (["manual"], ["auto", "follow"]):
            s = make(sim={"speed": 40, "scan_seconds": 0.05})
            seen = []
            lock = s.robot.lock
            s.robot.lock = lambda: (seen.append("lock"), lock())
            do(s, "start", *start)
            until(s, lambda: s.screen in ("manual", "following"))
            do(s, "demo_walk")
            until(s, lambda: s.edge == "parking lot")
            self.assertIn(s.screen, ("manual", "following"))      # warned, not locked yet
            until(s, lambda: s.screen == "restricted")
            self.assertEqual((seen, s.robot.nav, s.place), (["lock"], "idle", "parking lot"))
            do(s, "stop", "keep", "start")                         # nothing else gets it moving
            self.assertEqual(s.screen, "restricted")
            do(s, "empty")
            self.assertEqual(s.robot.nav, "idle")                  # finds itself before it drives
            until(s, lambda: s.screen == "returning")
            until(s, lambda: s.screen == "welcome")
            self.assertLess(math.dist(s.pose(), STORE.nest), 0.1)

    def test_turning_back_clears_the_warning(self):
        s = make(sim={"speed": 40, "scan_seconds": 0.05})
        do(s, "start", "manual", "demo_walk")
        until(s, lambda: s.edge)
        do(s, "demo_walk")
        until(s, lambda: not s.edge)
        self.assertEqual(s.screen, "manual")

    def test_floor_sensor_and_stop_while_leaving(self):
        s = make(sim={"speed": 2, "scan_seconds": 1})
        do(s, "start", "manual")
        status = s.robot.status
        s.robot.status = lambda: dict(status(), pose=None, boundary=True)   # sensor only, no position
        until(s, lambda: s.screen == "restricted")
        s.robot.status = status
        s.robot.x, s.robot.y = 18, 26
        do(s, "empty")
        until(s, lambda: s.screen == "returning")
        do(s, "stop_return")
        self.assertEqual(s.screen, "restricted")

    def test_unknown_position_never_drives(self):
        s = make(locate_timeout=0.3)
        do(s, "start", "manual", "stop", "done")
        status = s.robot.status
        s.robot.status = lambda: dict(status(), pose=None)
        do(s, "empty")
        until(s, lambda: s.phase == "lost")
        self.assertEqual((s.screen, s.robot.nav), ("locating", "idle"))
        s.robot.status = status
        do(s, "empty")
        until(s, lambda: s.screen == "returning")

    def test_late_taps_are_ignored(self):
        s = make()
        do(s, "start", "empty", "next", "stop")
        self.assertEqual(s.screen, "mode")


if __name__ == "__main__":
    unittest.main()
