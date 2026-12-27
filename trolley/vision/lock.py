"""Lock on to one person and keep hold of only that person. Plain logic: no camera, no models.

Every frame is a list of people: {"box": (x1, y1, x2, y2) as 0..1 of the picture, "dist": metres or None,
"emb": unit vector describing how they look}. When unsure, this loses the person rather than switching to another.
"""
import numpy as np

NEAR, FAR, APART = 0.8, 2.8, 0.6    # metres: where to stand while being scanned, and how far behind others must be
HOLD, MIN_LOOKS = 1.5, 12           # seconds of standing still, and the pictures needed, to learn their front
TURN = 4.5                          # seconds to turn around, to learn their sides and back
SAME, KEEP, MARGIN = 0.65, 0.58, 0.10   # looks: surely the same person / good enough while in plain sight / lead over others
BACK = 0.75                         # looks: needed to pick someone up again after they were out of sight
HIDDEN, LOST = 0.4, 3.0             # seconds out of sight before the trolley waits / gives up
BLINK = 0.7                         # seconds a problem may last before the scan starts over
FLOW, FLOW_LOOK = 0.5, 0.65           # overlap and likeness between two pictures in a row: never left our sight
KNOWN, DOUBT = 0.45, 4.0            # how long someone may stay in sight without looking a bit like the scan
CONFIRM = 3                         # pictures in a row needed to recognise someone who comes back


def iou(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - w * h)


def middle(box):
    return (box[0] + box[2]) / 2


class PersonLock:
    def __init__(self):
        self.idle()

    def idle(self):
        self.state, self.hint, self.progress = "none", None, 0.0
        self.box = self.dist = self.seen = self.start = self.last = None
        self.looks, self.anchors, self.recent = [], None, []
        self.speed, self.streak, self.streak_box, self.target = 0.0, 0, None, None
        self.sure, self.front = 0.0, 0  # when they last looked like the scan; pictures of their front
        self.before = None              # the locked person in the previous picture, if there was no doubt

    def scan(self):
        self.idle()
        self.state, self.hint = "scanning", "nobody"

    def update(self, people, t):
        """Returns the index of the locked (or scanned) person in this frame, or None."""
        self.target = None
        if self.state == "scanning":
            self.target = self._scan(people, t)
        elif self.state == "locked":
            self.target = self._follow(people, t)
        return self.target

    def status(self, t):
        gap = t - self.seen if self.state == "locked" else 0
        return {"state": self.state, "progress": round(self.progress, 2), "hint": self.hint,
                "visible": self.state == "locked" and gap <= HIDDEN,
                "distance": self.dist if self.state == "locked" and gap <= HIDDEN else None}

    # ---- scanning ------------------------------------------------------------------

    def _restart(self, hint):
        self.hint, self.start, self.looks, self.box, self.progress, self.last = hint, None, [], None, 0.0, None
        self.front, self.before = 0, None

    def _scan(self, people, t):
        def dist(i):
            return people[i]["dist"] or 0.0         # no reading: right in front of the camera
        close = [i for i, p in enumerate(people) if p["dist"] is not None and p["dist"] <= FAR
                 or p["dist"] is None and p["box"][3] - p["box"][1] > 0.6]
        blink = self.last is not None and t - self.last < BLINK
        if not close:
            if not blink:                           # the detector may miss a picture or two
                self._restart("far" if people else "nobody")
            return None
        who = min(close, key=dist)
        if self.box is not None:                    # stay with the one already being scanned
            same = max(close, key=lambda i: iou(self.box, people[i]["box"]))
            who = same if iou(self.box, people[same]["box"]) > 0.3 else who
        p, problem = people[who], None
        if any(dist(i) < dist(who) + APART for i in close if i != who):
            problem = "crowd"                       # people further back do not matter
        elif dist(who) < NEAR:
            problem = "near"
        elif not 0.15 < middle(p["box"]) < 0.85:
            problem = "side"
        elif self.box is not None and iou(self.box, p["box"]) < 0.4:
            problem = "still"
        elif self.front and float(p["emb"] @ self.before["emb"]) < 0.5:
            problem = "still"                       # too sudden for someone turning around
        elif not self.front and len(self.looks) >= 3 and max(float(p["emb"] @ e) for e in self.looks) < 0.45:
            problem = "still"                       # someone else stepped in
        if problem:
            if self.start is None or not blink:     # a short wobble only pauses the scan
                self._restart(problem)
            return who
        if self.start is None:
            self.start = t
        self.last, self.box, self.dist, self.before = t, p["box"], p["dist"], p
        self.hint = "turn" if self.front else "ok"
        self.looks.append(p["emb"])
        if not self.front:
            done = min(1.0, (t - self.start) / HOLD, len(self.looks) / MIN_LOOKS)
            self.progress = 0.3 * done
            if done >= 1:
                self.front, self.start, self.hint = len(self.looks), t, "turn"
            return who
        done = min(1.0, (t - self.start) / TURN, (len(self.looks) - self.front) / MIN_LOOKS)
        self.progress = 0.3 + 0.7 * done
        if done >= 1:
            turn = self.looks[self.front:]
            pick = [self.looks[i] for i in np.linspace(0, self.front - 1, 6).astype(int)]
            pick += [turn[i] for i in np.linspace(0, len(turn) - 1, 18).astype(int)]
            self.anchors = np.array(pick)
            self.state, self.seen, self.sure, self.hint = "locked", t, t, None
        return who

    # ---- following -----------------------------------------------------------------

    def looks_like(self, emb):
        """Average of the three best matches. The pictures from the scan always count the most."""
        def top(e):
            return float(np.sort(e @ emb)[-3:].mean())
        first = top(self.anchors)
        return max(first, min(top(np.array(self.recent)), first + 0.15)) if len(self.recent) >= 3 else first

    def _follow(self, people, t):
        gap = t - self.seen
        if gap > LOST:
            self.state, self.hint, self.dist = "lost", None, None
            return None
        before, self.before = self.before, None
        like = [self.looks_like(p["emb"]) for p in people]
        width = self.box[2] - self.box[0]
        reach = max(0.6 * width, 0.06) + 0.5 * gap          # how far they can have moved in the picture
        guess = middle(self.box) + self.speed * min(gap, 0.5)
        near = [i for i, p in enumerate(people) if abs(middle(p["box"]) - guess) < reach
                and (p["dist"] is None or self.dist is None or abs(p["dist"] - self.dist) < 0.5 + 1.5 * gap)]
        best = max(range(len(people)), key=like.__getitem__, default=None)
        if gap <= HIDDEN:
            i = self._flow(people, like, before)
            if i is not None and like[i] < KNOWN and t - self.sure > DOUBT:
                return None            # still there, but it may have become someone or something else
            if i is not None:
                others = max((like[j] for j in range(len(people)) if j != i), default=-1)
                self._take(people[i], like[i], t, clean=others < SAME - MARGIN)
                return i
            if not near:
                return None
            i = max(near, key=like.__getitem__)
            rival = max((like[j] for j in range(len(people)) if j != i), default=-1)
            crossing = any(iou(people[i]["box"], people[j]["box"]) > 0.15 for j in range(len(people)) if j != i)
            if like[i] < (SAME if crossing else KEEP) or rival > like[i] + (0 if crossing else MARGIN):
                return None
            self._take(people[i], like[i], t, clean=not crossing and rival < SAME - MARGIN)
            return i
        # Out of sight for a moment: only a clear, repeated match counts, wherever they come back.
        if best is None or like[best] < BACK or any(like[j] > like[best] - MARGIN for j in range(len(people)) if j != best):
            self.streak = 0
            return None
        same = self.streak_box is not None and iou(self.streak_box, people[best]["box"]) > 0.3
        self.streak, self.streak_box = self.streak + 1 if same else 1, people[best]["box"]
        if self.streak < CONFIRM:
            return None
        self.speed = 0.0
        self._take(people[best], like[best], t, clean=False)
        return best

    def _flow(self, people, like, before):
        """The person who was locked one picture ago and has hardly moved since, with nobody touching them.

        Up close or bending down they stop looking like their scan, but they are still the same person."""
        if before is None:
            return None
        i = max(range(len(people)), key=lambda j: iou(before["box"], people[j]["box"]), default=None)
        if i is None or iou(before["box"], people[i]["box"]) < FLOW or float(before["emb"] @ people[i]["emb"]) < FLOW_LOOK:
            return None
        if before["dist"] and people[i]["dist"] and abs(before["dist"] - people[i]["dist"]) > 0.4:
            return None
        if any(iou(people[i]["box"], p["box"]) > 0.02 or like[j] > like[i] + MARGIN
               for j, p in enumerate(people) if j != i):
            return None
        return i

    def _take(self, p, like, t, clean):
        dt = t - self.seen
        if like >= KNOWN:
            self.sure = t
        if 0 < dt < 0.5:
            v = (middle(p["box"]) - middle(self.box)) / dt
            self.speed = 0.7 * self.speed + 0.3 * max(-1.0, min(1.0, v))
        self.box, self.seen, self.streak, self.streak_box, self.before = p["box"], t, 0, None, p
        if p["dist"] is not None:
            self.dist = p["dist"]
        # Learn new angles (their back, for example), only when nobody could be mixed up with them.
        if clean and like > SAME - 0.05 and float(self.anchors.dot(p["emb"]).max()) > KEEP:
            if not self.recent or float(np.array(self.recent).dot(p["emb"]).max()) < 0.93:
                self.recent = (self.recent + [p["emb"]])[-24:]
