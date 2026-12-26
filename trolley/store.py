"""Floor plan, products, ads and route planning."""
import heapq
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CELL = 0.5          # planning grid, metres
CLEARANCE = 0.4     # keep the trolley centre this far from shelves
DIRS = ((1, 0), (0, 1), (-1, 0), (0, -1))


def load_json(name):
    with open(ROOT / "config" / name, encoding="utf-8") as f:
        data = json.load(f)
    data.pop("_help", None)
    return data


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def rect_gap(rect, x, y):
    rx, ry, w, h = rect
    return math.hypot(max(rx - x, 0, x - rx - w), max(ry - y, 0, y - ry - h))


class Store:
    def __init__(self):
        self.map = load_json("store.json")
        self.sections = self.map["sections"]
        self.by_id = {s["id"]: s for s in self.sections}
        self.nest, self.checkout = tuple(self.map["nest"]), tuple(self.map["checkout"])
        self.ads = load_json("ads.json")
        self.products = {}
        for section, rows in load_json("products.json").items():
            for name, price, words in rows:
                pid = slug(name)
                self.products[pid] = {"id": pid, "name": name, "price": price,
                                      "words": words, "section": section}
        self.nx = int(self.map["width"] / CELL) + 1
        self.ny = int(self.map["height"] / CELL) + 1
        self.cost = {}
        for i in range(self.nx):
            for j in range(self.ny):
                d = self._gap(i * CELL, j * CELL)
                if d >= CLEARANCE and self.edge(i * CELL, j * CELL)[0] > CLEARANCE:
                    self.cost[i, j] = 1.0 if d >= 1.0 else 1.5   # prefer the middle of aisles

    def _gap(self, x, y):
        """Distance from a point to the nearest shelf or wall."""
        d = min(x, y, self.map["width"] - x, self.map["height"] - y)
        for r in self.map["shelves"]:
            d = min(d, rect_gap(r, x, y))
        return d

    def edge(self, x, y):
        """(metres to the nearest no-go area, its name); 0 metres means inside it."""
        return min(((rect_gap(z["zone"], x, y), z["name"]) for z in self.map.get("restricted", [])),
                   default=(math.inf, None))

    def section_at(self, x, y):
        for s in self.sections:
            zx, zy, w, h = s["zone"]
            if zx <= x < zx + w and zy <= y < zy + h:
                return s["id"]
        return None

    def find_product(self, text):
        """Match an item sent by the mobile app, by id or name."""
        return self.products.get(slug(str(text)))

    def _node(self, p):
        return min(self.cost, key=lambda n: (n[0] * CELL - p[0]) ** 2 + (n[1] * CELL - p[1]) ** 2)

    def _search(self, start):
        """Dijkstra over (cell, direction), so that routes with few turns win."""
        src = self._node(start)
        best, parent, heap = {}, {}, [(0.0, src, -1, None)]
        while heap:
            d, node, k, prev = heapq.heappop(heap)
            if (node, k) in best:
                continue
            best[node, k], parent[node, k] = d, prev
            for k2, (dx, dy) in enumerate(DIRS):
                if k >= 0 and (k2 - k) % 4 == 2:
                    continue
                n2 = (node[0] + dx, node[1] + dy)
                c = self.cost.get(n2)
                if c is not None and (n2, k2) not in best:
                    turn = 2.0 if k >= 0 and k2 != k else 0.0
                    heapq.heappush(heap, (d + c * CELL + turn, n2, k2, (node, k)))
        return best, parent

    def _trace(self, search, start, goal):
        best, parent = search
        g = self._node(goal)
        ends = [(best[g, k], (g, k)) for k in range(-1, 4) if (g, k) in best]
        if not ends:
            raise ValueError("no way through the store to %s" % (goal,))
        cost, state = min(ends)
        pts = [tuple(goal)]
        while state is not None:
            pts.append((state[0][0] * CELL, state[0][1] * CELL))
            state = parent[state]
        pts.append(tuple(start))
        return cost, simplify(pts[::-1])

    def path(self, start, goal):
        return self._trace(self._search(start), start, goal)[1]

    def plan(self, start, stops, end):
        """Shortest visiting order (Held-Karp), then the path of every leg.

        stops: {key: point}. Returns [(key or None for the end, path)].
        """
        keys = list(stops)
        search = {None: self._search(start)}
        for k in keys:
            search[k] = self._search(stops[k])
        pt = dict(stops)

        def leg(a, b):
            return self._trace(search[a], pt[a] if a is not None else start,
                               pt[b] if b is not None else end)

        legs = {(a, b): leg(a, b) for a in [None] + keys for b in keys + [None]
                if a != b and not (a is None and b is None)}
        if not keys:
            return [(None, self.path(start, end))]
        n = len(keys)
        table = {(1 << i, i): (legs[None, keys[i]][0], None) for i in range(n)}
        for mask in range(1, 1 << n):
            for i in range(n):
                if (mask, i) not in table:
                    continue
                d = table[mask, i][0]
                for j in range(n):
                    if mask >> j & 1:
                        continue
                    key, nd = (mask | 1 << j, j), d + legs[keys[i], keys[j]][0]
                    if key not in table or nd < table[key][0]:
                        table[key] = (nd, i)
        mask = (1 << n) - 1
        i = min(range(n), key=lambda q: table[mask, q][0] + legs[keys[q], None][0])
        order = []
        while i is not None:
            order.append(keys[i])
            mask, i = mask & ~(1 << i), table[mask, i][1]
        order.reverse()
        return [(b, legs[a, b][1]) for a, b in zip([None] + order, order + [None])]


def simplify(pts):
    """Drop repeated points and points on a straight line."""
    out = []
    for p in pts:
        if out and math.dist(out[-1], p) < 1e-6:
            continue
        if len(out) > 1:
            a, b = out[-2], out[-1]
            u, v = (b[0] - a[0], b[1] - a[1]), (p[0] - b[0], p[1] - b[1])
            if abs(u[0] * v[1] - u[1] * v[0]) < 1e-9 and u[0] * v[0] + u[1] * v[1] > 0:
                out.pop()
        out.append(p)
    return out if len(out) > 1 else out * 2


def length(path):
    return sum(math.dist(a, b) for a, b in zip(path, path[1:]))


def project(path, x, y, near=None):
    """(distance along path, offset) of the closest point; `near` breaks ties on loops."""
    best, s = None, 0.0
    for a, b in zip(path, path[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        d2 = dx * dx + dy * dy
        t = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / d2)) if d2 else 0.0
        off = math.hypot(a[0] + t * dx - x, a[1] + t * dy - y)
        along = s + t * math.sqrt(d2)
        score = off + (0.05 * abs(along - near) if near is not None else 0)
        if best is None or score < best[0]:
            best = (score, along, off)
        s += math.sqrt(d2)
    return best[1], best[2]


def next_turn(path, along):
    """Next corner ahead: ("left" | "right" | "straight", metres). straight = until the end."""
    s = 0.0
    for a, b, c in zip(path, path[1:], path[2:]):
        s += math.dist(a, b)
        cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if s > along + 0.3 and abs(cross) > 1e-6 and math.dist(b, c) > 0.6:
            return ("right" if cross > 0 else "left"), s - along
    return "straight", max(0.0, length(path) - along)
