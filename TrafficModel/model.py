"""The traffic model: junctions, arms, lanes, connectors, zones and crossings.

Nothing here talks to CADCraft or to the window. Positions are in drawing units;
widths and lengths of lanes are in metres; S is drawing units per metre.

An arm is a one-way piece of road. Its line (pts) starts at the junction and runs
away from it, along the nearside edge as first drawn. o0 is the distance in metres
from that line to the nearside edge of lane 1, measured to the driver's right.
Lanes are numbered from the nearside. Traffic drives on the left.
"""
import copy
import math

PCU = 5.75                 # metres of queue for each PCU
SPEED = 30.0               # mph, for cruise times
WALK = 1.2                 # m/s, for crossing times
YELLOW, BLUE, GREEN = (255, 214, 0), (70, 150, 240), (60, 190, 80)
GREY, EXITGREY, JOINGREY, DARK, WHITE = (205, 208, 212), (178, 196, 184), (176, 192, 212), (20, 22, 26), (255, 255, 255)
ORANGE, PEDCOL, ZONECOL = (240, 130, 30), (235, 235, 235), (120, 90, 200)
LANES, CONNS, ZONES, JUNCS, PEDS = ("MS_Model_Lanes", "MS_Model_Connectors", "MS_Model_Zones",
                                   "MS_Model_Junctions", "MS_Model_Crossings")


# ---- plane geometry ---------------------------------------------------------
def sub(a, b): return (a[0] - b[0], a[1] - b[1])
def add(a, b, k=1.0): return (a[0] + b[0] * k, a[1] + b[1] * k)
def left(u): return (-u[1], u[0])
def neg(u): return (-u[0], -u[1])
def dist(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])
def dot(a, b): return a[0] * b[0] + a[1] * b[1]
def cross(a, b): return a[0] * b[1] - a[1] * b[0]


def unit(v):
    n = math.hypot(*v)
    return (v[0] / n, v[1] / n) if n > 1e-12 else (1.0, 0.0)


def clean(pts):
    """The points as tuples, without repeats."""
    out = []
    for p in pts:
        p = (float(p[0]), float(p[1]))
        if not out or dist(out[-1], p) > 1e-6:
            out.append(p)
    return out


def length(pts):
    return sum(dist(a, b) for a, b in zip(pts, pts[1:]))


def at(pts, s):
    """Point and direction at distance s along pts (carried on straight past either end)."""
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        d = dist(a, b)
        if s <= d or i == len(pts) - 2:
            u = unit(sub(b, a))
            return add(a, u, s), u
        s -= d


def cut(pts, s0, s1):
    """The part of pts from s0 to s1."""
    out, s = [at(pts, s0)[0]], 0.0
    for a, b in zip(pts, pts[1:]):
        s += dist(a, b)
        if s0 + 1e-6 < s < s1 - 1e-6:
            out.append(b)
    return out + [at(pts, s1)[0]]


def offset(pts, d):
    """pts moved d to its left, with mitred corners."""
    us = [unit(sub(b, a)) for a, b in zip(pts, pts[1:])]
    out = []
    for i, p in enumerate(pts):
        n0, n1 = left(us[max(i - 1, 0)]), left(us[min(i, len(us) - 1)])
        k = max(1 + dot(n0, n1), 0.4)
        out.append(add(p, ((n0[0] + n1[0]) / k, (n0[1] + n1[1]) / k), d))
    return out


def drawn_path(p, u, via, q, v, S=1.0):
    """A smooth path from p heading u, through the points of via, to q heading v. Returns (points, tightest radius or None when straight)."""
    ps = clean([p] + list(via) + [q])
    ds = [dist(a, b) for a, b in zip(ps, ps[1:])]
    ws = [unit(sub(b, a)) for a, b in zip(ps, ps[1:])]
    ts = [u] + [unit((ws[i][0] * ds[i + 1] + ws[i + 1][0] * ds[i], ws[i][1] * ds[i + 1] + ws[i + 1][1] * ds[i]))
                for i in range(len(ws) - 1)] + [v]                  # the way it heads at each point: more like the nearer side's
    out = [ps[0]]
    for a, b, d, t0, t1 in zip(ps, ps[1:], ds, ts, ts[1:]):
        h = d / 1.5 / (1 + math.sqrt(max((1 + dot(t0, t1)) / 2, 0.0)))      # what makes a round arc round
        b0, b1 = add(a, t0, h), add(b, t1, -h)
        n = max(4, min(40, int(d / S)))
        for i in range(1, n + 1):
            k = i / n
            w = ((1 - k) ** 3, 3 * k * (1 - k) ** 2, 3 * k * k * (1 - k), k ** 3)
            out.append(tuple(w[0] * a[j] + w[1] * b0[j] + w[2] * b1[j] + w[3] * b[j] for j in (0, 1)))
    out, r = clean(out), None
    L = length(out)
    n = max(2, int(L / S / 3))                                      # the bend over 6 m or so, not that of one shaky click
    even = [at(out, L * i / n)[0] for i in range(n + 1)]
    for x, y, z in zip(even, even[1:], even[2:]):
        ar = abs(cross(sub(y, x), sub(z, x)))
        if ar > 1e-9:
            k = dist(x, y) * dist(y, z) * dist(z, x) / (2 * ar)
            r = k if r is None else min(r, k)
    return out, r if r and r < 1000 * S else None


def turn_path(p, u, q, v):
    """A path leaving p heading u and reaching q heading v: straight, arc, straight where one
    fits, else a smooth curve. Returns (points, tightest radius or None when straight)."""
    a = math.atan2(cross(u, v), dot(u, v))
    if abs(a) < math.radians(3) and abs(cross(u, unit(sub(q, p)))) < 0.02:
        return [p, q], None
    if math.radians(12) < abs(a) < math.radians(165):
        w = sub(q, p)
        t1, t2 = cross(w, v) / cross(u, v), cross(w, u) / cross(u, v)   # p + t1 u = q + t2 v
        t2 = -t2
        if t1 > 1e-6 and t2 > 1e-6:
            t = min(t1, t2)
            r = t / math.tan(abs(a) / 2)
            s, sg = add(p, u, t1 - t), 1 if a > 0 else -1
            c = add(s, left(u), sg * r)
            n = max(4, int(abs(a) / math.radians(7)))
            arc = []
            for i in range(n + 1):
                b = a * i / n
                e = sub(s, c)
                arc.append((c[0] + e[0] * math.cos(b) - e[1] * math.sin(b),
                            c[1] + e[0] * math.sin(b) + e[1] * math.cos(b)))
            return clean([p] + arc + [q]), r
    h = dist(p, q) * (0.4 if abs(a) < math.radians(120) else 0.75)
    b, c = add(p, u, h), add(q, v, -h)
    pts = []
    for i in range(21):
        t = i / 20.0
        k = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
        pts.append(tuple(k[0] * p[j] + k[1] * b[j] + k[2] * c[j] + k[3] * q[j] for j in (0, 1)))
    r = None
    for x, y, z in zip(pts, pts[1:], pts[2:]):
        ar = abs(cross(sub(y, x), sub(z, x)))
        if ar > 1e-9:
            k = dist(x, y) * dist(y, z) * dist(z, x) / (2 * ar)
            r = k if r is None else min(r, k)
    return pts, r


# ---- the model --------------------------------------------------------------
def new_lane(i, w=3.25, sig=True, near=False):
    return {"id": i, "w": round(w, 3), "sig": sig, "ph": "", "ar": "", "short": 0.0, "feed": 0,
            "back": 0.0, "sat": "calc" if sig else "inf", "s": 1900, "gr": 0.0, "near": near}


class Model:
    def __init__(self, scale=1.0):
        self.S = scale
        self.items = {}
        self.dirty, self.gone = set(), set()

    # -- looking things up
    def kind(self, k):
        return sorted((i for i in self.items.values() if i["k"] == k), key=lambda i: (i.get("no", 0), i["id"]))

    def get(self, iid): return self.items.get(iid)

    def lane(self, ref):
        """'A3.2' -> (arm, lane, position from the nearside) or None."""
        aid, _, n = (ref or "").partition(".")
        arm = self.items.get(aid)
        for i, l in enumerate(arm.get("lanes", ()) if arm else ()):
            if str(l["id"]) == n:
                return arm, l, i
        return None

    def new_id(self, letter):
        n = 1
        while letter + str(n) in self.items or letter + str(n) in self.gone:
            n += 1
        return letter + str(n)

    def next_no(self, k):
        return max([i["no"] for i in self.kind(k)] or [0]) + 1

    def conns(self, frm=None, to=None):
        """Connectors from / to a lane ('A3.2') or a whole arm ('A3')."""
        def hit(ref, want): return want is None or ref == want or ref.split(".")[0] == want
        return [c for c in self.kind("conn") if hit(c["a"], frm) and hit(c["b"], to)]

    def label(self, iid):
        """What an item is called on the drawing: 1/2, P1, A ..."""
        r = self.lane(iid)
        if r:
            j = self.items.get(r[0]["j"])
            many = len(self.kind("junc")) > 1
            return ("J%d:" % j["no"] if j and many else "") + "%d/%d" % (r[0]["no"], r[2] + 1)
        i = self.items.get(iid)
        if not i:
            return "?"
        if i["k"] == "conn":
            return self.label(i["a"]) + " to " + self.label(i["b"])
        if i["k"] == "zone":
            return "Zone " + i["letter"]
        return {"arm": "Arm %d", "junc": "Junction %d", "ped": "Crossing P%d"}[i["k"]] % i["no"]

    # -- changing things: every change marks what has to be drawn again
    def touch(self, iid, spread=True):
        i = self.items.get(iid)
        if not i:
            return
        self.dirty.add(iid)
        if not spread:
            return
        if i["k"] == "arm":
            for c in self.conns(frm=iid) + self.conns(to=iid):
                self.dirty.add(c["id"])
            for z in self.kind("zone"):
                if iid in (z["in"], z["out"]):
                    self.dirty.add(z["id"])
        elif i["k"] == "conn":
            self.dirty.add(i["a"].split(".")[0])
        elif i["k"] == "junc":
            for a in self.kind("arm") + self.kind("ped"):
                if a["j"] == iid:
                    self.touch(a["id"])

    def put(self, item):
        self.items[item["id"]] = item
        self.touch(item["id"])
        return item

    def remove(self, iid):
        i = self.items.get(iid)
        if not i:
            return
        if i["k"] == "arm":
            for c in self.conns(frm=iid) + self.conns(to=iid):
                self.remove(c["id"])
            for z in self.kind("zone"):
                for e in ("in", "out"):
                    if z[e] == iid:
                        z[e] = ""
                        self.dirty.add(z["id"])
        if i["k"] == "conn":
            self.touch(iid)
            for c in self.kind("conn"):
                if iid in c["gw"]:
                    c["gw"].remove(iid)
                    self.touch(c["id"])
        if i["k"] == "junc":
            for a in self.kind("arm") + self.kind("ped"):
                if a["j"] == iid:
                    self.remove(a["id"])
        if i["k"] == "zone":
            for z in self.kind("zone"):
                if any(row.pop(iid, None) is not None for row in z.get("od", {}).values()):
                    self.dirty.add(z["id"])
        del self.items[iid]
        self.dirty.discard(iid)
        self.gone.add(iid)
        for n, o in enumerate(self.kind(i["k"]) if "no" in i else (), 1):   # numbers have no gaps
            if o["no"] != n:
                o["no"] = n
                self.touch(o["id"])

    def junction(self, near):
        """The junction nearest to a point, made if there is none."""
        js = self.kind("junc")
        if js:
            def d(j):
                ps = [a["pts"][0] for a in self.kind("arm") if a["j"] == j["id"]] or [j["pos"]]
                return min(dist(p, near) for p in ps)
            return min(js, key=d)["id"]
        return self.add_junction(add(near, (18 * self.S, 14 * self.S)))["id"]

    def add_junction(self, pos):
        n = self.next_no("junc")
        for a in self.kind("arm"):            # lane names gain their junction number
            self.dirty.add(a["id"])
        return self.put({"k": "junc", "id": self.new_id("J"), "no": n, "name": "Junction %d" % n,
                         "pos": list(pos)})

    def add_arm(self, pts, way, widths, backs=None, junc=None, o0=0.0, name=""):
        """pts from the junction outwards along the nearside edge; way 'in' or 'out'."""
        lanes = [new_lane(i + 1, w, way == "in", i == 0) for i, w in enumerate(widths)]
        for l, b in zip(lanes, backs or ()):
            l["back"] = round(max(b, 0.0), 3)
        return self.put({"k": "arm", "id": self.new_id("A"), "no": self.next_no("arm"),
                         "j": junc or self.junction(pts[0]), "name": name, "dir": way,
                         "pts": [list(p) for p in clean(pts)], "o0": o0, "lanes": lanes})

    def add_lane(self, ref, side, short=0.0):
        """A lane beside ref, on its 'L' or 'R' as the driver sees it."""
        arm, l, i = self.lane(ref)
        n = new_lane(max(x["id"] for x in arm["lanes"]) + 1, l["w"], l["sig"], False)
        n["ph"], n["back"] = l["ph"], l["back"]
        if short:
            if arm.get("join"):
                raise ValueError("Arm %d only joins lanes, so it has no stop line for a short lane." % arm["no"])
            if l["short"]:
                raise ValueError("A short lane has to be beside a long lane. Pick the long lane first.")
            n["short"], n["feed"] = short, 1 if side == "L" else -1
        if side == "L":
            if i > 0 and arm["lanes"][i - 1]["short"] and arm["lanes"][i - 1]["feed"] == 1:
                raise ValueError("There is already a short lane on that side.")
            if i == 0:
                n["near"], l["near"] = l["near"], False
            arm["lanes"].insert(i, n)
            arm["o0"] -= n["w"]
        else:
            if i + 1 < len(arm["lanes"]) and arm["lanes"][i + 1]["short"] and arm["lanes"][i + 1]["feed"] == -1:
                raise ValueError("There is already a short lane on that side.")
            arm["lanes"].insert(i + 1, n)
        self.touch(arm["id"])
        return "%s.%d" % (arm["id"], n["id"])

    def remove_lane(self, ref):
        arm, l, i = self.lane(ref)
        if len(arm["lanes"]) == 1:
            return self.remove(arm["id"])
        for d in (-1, 1):
            if 0 <= i + d < len(arm["lanes"]):
                o = arm["lanes"][i + d]
                if o["short"] and o["feed"] == -d:
                    raise ValueError("Delete the short lane beside this one first.")
        for c in self.conns(frm=ref) + self.conns(to=ref):
            self.remove(c["id"])
        if i == 0:
            arm["o0"] += l["w"]
            arm["lanes"][1]["near"] = l["near"]
        arm["lanes"].pop(i)
        self.touch(arm["id"])

    def set_join(self, aid, on=True):
        """An arm that only joins lanes: no signal, stop line or limit, so traffic runs straight on from it."""
        arm = self.get(aid)
        if arm["dir"] != "in":
            raise ValueError("Traffic already leaves by arm %d without a signal." % arm["no"])
        if on and any(l["short"] for l in arm["lanes"]):
            raise ValueError("Arm %d has a short lane, which needs a stop line. Make it long or delete it first." % arm["no"])
        arm.pop("join", None)
        for l in arm["lanes"]:
            l["sig"], l["sat"] = not on, "inf" if on else "calc"
            if on:
                l["ph"] = l["ar"] = ""
        if on:
            arm["join"] = True
            for c in self.conns(frm=aid):
                c["gw"] = []
            self.follow(arm)
        self.touch(aid)

    def follow(self, arm):
        """An arm that only joins lanes belongs to the junction it leads to, so that it shares its cycle."""
        to = {self.lane(c["b"])[0]["j"] for c in self.conns(frm=arm["id"])}
        if len(to) == 1 and to != {arm["j"]}:
            arm["j"] = to.pop()
            self.touch(arm["id"])

    def set_short(self, ref, metres):
        arm, l, i = self.lane(ref)
        if metres and arm.get("join"):
            raise ValueError("Arm %d only joins lanes, so it has no stop line for a short lane." % arm["no"])
        if metres:
            ls = arm["lanes"]
            if not l["short"]:
                if i + 1 < len(ls) and not ls[i + 1]["short"]:
                    l["feed"] = 1
                elif i > 0 and not ls[i - 1]["short"]:
                    l["feed"] = -1
                else:
                    raise ValueError("A short lane needs a long lane beside it.")
                for c in self.conns(to=ref):
                    self.remove(c["id"])
        l["short"] = float(metres)
        self.touch(arm["id"])

    def add_conn(self, a, b):
        ra, rb = self.lane(a), self.lane(b)
        if not ra or not rb:
            raise ValueError("A connector joins two lanes.")
        if ra[0] is rb[0]:
            raise ValueError("Both ends are on the same arm. Pick a lane on another arm.")
        if rb[1]["short"]:
            raise ValueError("A short lane is fed by the long lane beside it, so connect to that one.")
        inner = ra[0]["dir"] == rb[0]["dir"] == "in"          # on to the next stop line, as round a signalled roundabout
        if inner:
            p = self.lane_end(a, True)[0]
            if dist(p, self.lane_end(b, False)[0]) >= dist(p, self.lane_end(b, True)[0]):   # it would be joined at its far end
                raise ValueError("Lane %s comes towards this stop line, so traffic cannot join it here. Connect to an exit lane, "
                                 "or to a lane that leads on to the next stop line." % self.label(b))
        if ra[0]["dir"] == "out" and rb[0]["dir"] == "out":
            raise ValueError("Both lanes lead away from the junction. Start from an entry lane.")
        if self.conns(a, b):
            raise ValueError("Those lanes are already connected.")
        c = self.put({"k": "conn", "id": self.new_id("C"), "a": a, "b": b, "flow": 0, "gw": [],
                      "weave": False, "mph": SPEED if inner or ra[0]["dir"] == "out" else 15.0})
        if ra[0].get("join") and len(self.conns(frm=ra[0]["id"])) == 1:
            self.follow(ra[0])
        return c

    def free_letter(self):
        used = {z["letter"] for z in self.kind("zone")}
        return next(c for c in [chr(65 + i) for i in range(26)] +
                      [chr(65 + i) + chr(65 + j) for i in range(26) for j in range(26)] if c not in used)

    def add_zone(self, pos):
        z = {"k": "zone", "id": self.new_id("Z"), "letter": self.free_letter(), "pos": list(pos), "in": "", "out": ""}
        for end, way in (("in", "in"), ("out", "out")):       # the outer end of the nearest free arms
            taken = {o[end] for o in self.kind("zone")}
            free = [a for a in self.kind("arm") if a["dir"] == way and a["id"] not in taken and
                    not (self.conns(to=a["id"]) if way == "in" else self.conns(frm=a["id"]))]
            if free:
                best = min(free, key=lambda a: dist(a["pts"][-1], pos))
                if dist(best["pts"][-1], pos) < 60 * self.S:
                    z[end] = best["id"]
        return self.put(z)

    def add_ped(self, p, q, w=3.0):
        return self.put({"k": "ped", "id": self.new_id("P"), "no": self.next_no("ped"), "j": self.junction(p),
                         "pts": [list(p), list(q)], "w": w, "ph": "", "flow": 0})

    # -- measuring
    def band(self, arm, i):
        """Metres from the arm's line to each edge of lane i, to the driver's right."""
        o = arm["o0"] + sum(l["w"] for l in arm["lanes"][:i])
        return o, o + arm["lanes"][i]["w"]

    def side(self, arm): return self.S if arm["dir"] == "in" else -self.S

    def lane_end(self, ref, down):
        """Middle of a lane at its downstream (or upstream) end, and the way traffic heads there."""
        arm, l, i = self.lane(ref)
        a, b = self.band(arm, i)
        mid = offset(clean(arm["pts"]), (a + b) / 2 * self.side(arm))
        if arm["dir"] == "in":
            p, u = at(mid, l["back"] * self.S if down else length(mid))
            return p, neg(u)
        return at(mid, length(mid) if down else 0.0)

    def hit(self, p, kinds=("junc", "zone", "conn", "lane", "ped")):
        """What is at a point: an item id, or a lane such as A3.2."""
        S = self.S
        for j in self.kind("junc") if "junc" in kinds else ():
            w = max(12.0, 4.5 + 1.15 * len("J%d  %s" % (j["no"], j["name"])))
            if 0 <= p[0] - j["pos"][0] <= w * S and 0 <= p[1] - j["pos"][1] <= 4.4 * S:
                return j["id"]
        for z in self.kind("zone") if "zone" in kinds else ():
            if 0 <= p[0] - z["pos"][0] <= 4 * S and 0 <= p[1] - z["pos"][1] <= 3.5 * S:
                return z["id"]
        best = None
        for c in self.kind("conn") if "conn" in kinds else ():
            d = near(self.path(c)[0], p)[0]
            if d < 1.2 * S and (best is None or d < best[0]):
                best = (d, c["id"])
        if best:
            return best[1]
        for a in self.kind("arm") if "lane" in kinds else ():
            axis = clean(a["pts"])
            _, s, o = near(axis, p)
            o, L = o / self.side(a), length(axis)
            for i, l in enumerate(a["lanes"]):
                o0, o1 = self.band(a, i)
                s0 = l["back"] * S
                s1 = s0 + l["short"] * S if l["short"] else L
                lo, hi = (s0 - 1.2 * l["w"] * S, s1) if a["dir"] == "in" else (s0, s1 + 1.2 * l["w"] * S)
                if o0 <= o <= o1 and lo <= s <= hi:
                    return "%s.%d" % (a["id"], l["id"])
        for x in self.kind("ped") if "ped" in kinds else ():
            if near(clean(x["pts"]), p)[0] <= x["w"] / 2 * S:
                return x["id"]
        return None

    def trace(self, edges, back, way):
        """An arm from clicks on each lane edge across the stop line, then back along the road."""
        S, e0 = self.S, edges[0]
        axis = clean([e0] + list(back))
        if len(axis) < 2:
            raise ValueError("Click at least one point along the road, away from the junction.")
        u, k = unit(sub(axis[1], axis[0])), S if way == "in" else -S
        es = sorted((dot(sub(e, e0), left(u)) / k, dot(sub(e, e0), u) / S) for e in edges)
        widths = [b[0] - a[0] for a, b in zip(es, es[1:])]
        if min(widths) < 1.0:
            raise ValueError("Two of the lane edges are less than 1 m apart. Click each lane edge once, across the stop line.")
        backs = [(a[1] + b[1]) / 2 for a, b in zip(es, es[1:])]
        low = min(backs)
        axis[0] = add(e0, u, low * S)
        return self.add_arm(axis, way, widths, [b - low for b in backs] if way == "in" else None, o0=es[0][0])

    def lane_len(self, ref):
        arm, l, i = self.lane(ref)
        if l["short"]:
            return l["short"]
        a, b = self.band(arm, i)
        return length(offset(clean(arm["pts"]), (a + b) / 2 * self.side(arm))) / self.S - l["back"]

    def set_via(self, cid, pts=()):
        """Give a connector a path drawn by hand, through these points; none for the automatic one."""
        c = self.get(cid)
        pts = [tuple(p) for p in clean(pts)]
        while pts and self.hit(pts[0], ("lane",)) == c["a"]:             # clicks on the lanes themselves say nothing new
            pts.pop(0)
        while pts and self.hit(pts[-1], ("lane",)) == c["b"]:
            pts.pop()
        way = clean([self.lane_end(c["a"], True)[0]] + pts + [self.lane_end(c["b"], False)[0]])
        us = [self.lane_end(c["a"], True)[1]] + [unit(sub(b, a)) for a, b in zip(way, way[1:])] + [self.lane_end(c["b"], False)[1]]
        if pts and any(dot(a, b) < -0.5 for a, b in zip(us, us[1:])):
            raise ValueError("That path doubles back on itself. Click its points in order, from the stop line to the lane it goes to.")
        c.pop("via", None)
        c.pop("at", None)
        if pts:
            c["via"] = [[round(v, 4) for v in p] for p in pts]
        self.touch(cid)

    def path(self, c):
        p, u = self.lane_end(c["a"], True)
        q, v = self.lane_end(c["b"], False)
        pts, r = drawn_path(p, u, c["via"], q, v, self.S) if c.get("via") else turn_path(p, u, q, v)
        return pts, (r / self.S if r else None)

    def turn(self, c):
        """'L', 'A', 'R' or 'U', from the way the lanes point."""
        u, v = self.lane_end(c["a"], True)[1], self.lane_end(c["b"], False)[1]
        a = math.degrees(math.atan2(cross(u, v), dot(u, v)))
        return "A" if abs(a) < 35 else "U" if abs(a) > 155 else "L" if a > 0 else "R"

    def cruise(self, c):
        """Length of a connector in metres and the time to drive it in seconds."""
        m = length(self.path(c)[0]) / self.S
        return m, m / (c["mph"] * 0.44704)

    def drive(self, c):
        """Metres and seconds from stop line to stop line, for a connector that leads on to one: the lanes at its ends as well.
        An exit lane counts from where it starts; the connector into it has its own time."""
        m = self.cruise(c)[0] + self.lane_len(c["b"]) + (self.lane_len(c["a"]) if self.lane(c["a"])[0]["dir"] == "out" else 0.0)
        return m, m / (c["mph"] * 0.44704)

    def grow(self):
        """The growth factor of the period being shown."""
        js = self.kind("junc")
        name = next((j["set"] for j in js if j.get("set")), "AM")
        return next((j["grow"].get(name, 1.0) for j in js if "grow" in j), 1.0)

    def flow(self, ref):
        """PCU/hr using a lane, with growth: what leaves it, or what arrives when it has no way out."""
        return sum(c["flow"] for c in (self.conns(frm=ref) or self.conns(to=ref))) * self.grow()

    def satflow(self, ref):
        """(PCU/hr or None for unlimited, how it was worked out)."""
        arm, l, i = self.lane(ref)
        if l["sat"] == "inf":
            return None, "No limit"
        if l["sat"] == "typed":
            return float(l["s"]), "Typed in"
        s0 = 2080 - (140 if l["near"] else 0) - 42 * max(l["gr"], 0.0) + 100 * (l["w"] - 3.25)
        cs = self.conns(frm=ref)
        tot = sum(c["flow"] for c in cs)
        k = 0.0
        for c in cs:
            r = self.path(c)[1]
            if r and self.turn(c) != "A":
                k += (c["flow"] / tot if tot else 1.0 / len(cs)) / max(r, 1.0)
        return s0 / (1 + 1.5 * k), "RR67" + (", turns shared equally until flows are set" if k and not tot and len(cs) > 1 else "")

    def control(self, ref):
        """'sig', 'siggw', 'gw' or 'free'."""
        gw = any(c["gw"] for c in self.conns(frm=ref))
        return ("siggw" if gw else "sig") if self.lane(ref)[1]["sig"] else ("gw" if gw else "free")

    def giveway(self, c):
        """Starting intercept and slope for a movement that gives way."""
        return (1439, 1.09) if self.lane(c["a"])[1]["sig"] else (715, 0.22)

    # -- checking
    def check(self):
        out = []
        def say(level, iid, text): out.append((level, iid, text))
        if not self.kind("arm"):
            say(1, "", "There are no arms yet. Start with Trace Arm or Entry Arm.")
        for a in self.kind("arm"):
            for i, l in enumerate(a["lanes"]):
                ref = "%s.%d" % (a["id"], l["id"])
                n = "Lane " + self.label(ref)
                out_, in_ = self.conns(frm=ref), self.conns(to=ref)
                if a["dir"] == "in" and not out_:
                    say(2, ref, n + " has no connector, so its traffic has nowhere to go")
                if a["dir"] == "out" and not in_:
                    say(1, ref, n + " has nothing connected to it")
                if l["sig"] and not l["ph"]:
                    say(1, ref, n + " is signalled but has no phase")
                if not 2.0 <= l["w"] <= 5.5:
                    say(1, ref, n + " is %.2f m wide: check the width" % l["w"])
                if not l["short"]:
                    near = [a["lanes"][i + d] for d in (-1, 1) if 0 <= i + d < len(a["lanes"])
                            and a["lanes"][i + d]["short"] and a["lanes"][i + d]["feed"] == -d]
                    if len(near) > 1:
                        say(1, ref, n + " feeds a short lane on both sides: Mini Signals allows one, so simplify one of them")
                elif l["short"] > length(a["pts"]) / self.S:
                    say(1, ref, n + " is a short lane longer than its arm")
            if not any(a["id"] in (z["in"], z["out"]) for z in self.kind("zone")):
                if not (self.conns(to=a["id"]) if a["dir"] == "in" else self.conns(frm=a["id"])):
                    say(1, a["id"], "Arm %d has no zone at its outer end" % a["no"])
        for c in self.kind("conn"):
            t = self.turn(c)
            if t == "R" and not c["gw"] and self.lane(c["a"])[1]["sig"] and self.opposers(c):
                say(0, c["id"], "%s turns right across %s: use Give Way unless its phase runs alone" %
                    (self.label(c["a"]), ", ".join(self.label(o["a"]) for o in self.opposers(c))))
            if not c["flow"]:
                say(0, c["id"], "Connector " + self.label(c["id"]) + " has no flow")
        for p in self.kind("ped"):
            if not p["ph"]:
                say(1, p["id"], "Crossing P%d has no phase" % p["no"])
        for z in self.kind("zone"):
            if not z["in"] and not z["out"]:
                say(2, z["id"], "Zone %s is not joined to an arm" % z["letter"])
        return sorted(out, key=lambda r: -r[0])

    def opposers(self, c):
        """Movements from the opposite direction whose paths cross this one."""
        u, mine = self.lane_end(c["a"], True)[1], self.path(c)[0]
        out = []
        for o in self.kind("conn"):
            if o["a"].split(".")[0] == c["a"].split(".")[0] or self.lane(o["a"])[0]["dir"] != "in":
                continue
            if self.lane(o["a"])[0]["j"] != self.lane(c["a"])[0]["j"]:
                continue
            if dot(u, self.lane_end(o["a"], True)[1]) < -0.7 and self.turn(o) != "R" and \
                    (o["b"] == c["b"] or crosses(mine, self.path(o)[0])):
                out.append(o)
        return out

    # -- reading it back from the drawing
    def load(self, found):
        """found: [(item, points now on the drawing)]. Returns the ids that were moved, copied or orphaned."""
        self.items, self.dirty, self.gone = {}, set(), set()
        moved, copies = set(), []
        tol = 1e-4 * self.S
        for item, pts in found:
            if item["id"] in self.items:
                copies.append((item, pts))
                continue
            self.items[item["id"]] = item
            if self._place(item, pts, tol):
                moved.add(item["id"])
        for item, pts in copies:                 # copied with CADCraft: a new item of its own
            if item["k"] == "conn":
                continue
            item = copy.deepcopy(item)
            item["id"] = self.new_id(item["id"][0])
            if "no" in item:
                item["no"] = self.next_no(item["k"])
            if item["k"] == "zone":
                item.update({"in": "", "out": "", "letter": self.free_letter()})
                item.pop("od", None)
            self.items[item["id"]] = item
            self._place(item, pts, tol)
            moved.add(item["id"])
        for c in self.kind("conn"):
            if not self.lane(c["a"]) or not self.lane(c["b"]):
                moved.add(c["id"])
        for i in self.kind("arm") + self.kind("ped"):
            if i["j"] not in self.items:
                moved.add(i["id"])
        for z in self.kind("zone"):
            if any(z[e] and z[e] not in self.items for e in ("in", "out")):
                moved.add(z["id"])
            for row in z.get("od", {}).values():             # zones erased with CADCraft's own commands
                for o in [o for o in row if o not in self.items]:
                    del row[o]
        self.dirty.clear()
        return moved

    def _place(self, item, pts, tol):
        if item["k"] == "conn":                              # a path drawn by hand goes with its connector when that is moved
            was = item.get("at")
            if not item.get("via") or not was or len(pts) < 2 or max(dist(pts[0], was[0]), dist(pts[-1], was[1])) <= tol:
                return False
            a, b = unit(sub(was[1], was[0])), unit(sub(pts[-1], pts[0]))
            co, si = dot(a, b), cross(a, b)
            item["via"] = [[round(pts[0][0] + co * x - si * y, 4), round(pts[0][1] + si * x + co * y, 4)]
                           for x, y in (sub(p, was[0]) for p in item["via"])]
            return True
        if not pts:
            return False
        if item["k"] in ("junc", "zone"):
            new = [list(pts[0])]
            old = [item["pos"]]
        else:
            new, old = [list(p) for p in pts], item["pts"]
        if len(new) == len(old) and all(dist(a, b) <= tol for a, b in zip(new, old)):
            return False
        if item["k"] in ("junc", "zone"):
            item["pos"] = new[0]
        else:
            item["pts"] = new
        return True

    def tidy(self, moved):
        """Mark everything the moved items affect to be drawn again, and drop broken connectors."""
        for c in self.kind("conn"):
            if not self.lane(c["a"]) or not self.lane(c["b"]):
                self.remove(c["id"])
        for z in self.kind("zone"):
            for e in ("in", "out"):
                if z[e] and z[e] not in self.items:
                    z[e] = ""
        for i in self.kind("arm") + self.kind("ped"):
            if i["j"] not in self.items:
                i["j"] = self.junction(i["pts"][0])
        for iid in moved:
            self.touch(iid)

    # -- drawing: each item becomes a list of simple shapes. The first carries the item's data.
    def shapes(self, iid):
        i = self.items[iid]
        return getattr(self, "_draw_" + i["k"])(i)

    def _draw_arm(self, a):
        S, sd = self.S, self.side(a)
        axis = clean(a["pts"])
        L = length(axis)
        out = [line(LANES, a["id"], axis, (130, 134, 140))]
        far = {}
        for i, l in enumerate(a["lanes"]):
            ref = "%s.%d" % (a["id"], l["id"])
            o0, o1 = self.band(a, i)
            s0 = min(l["back"] * S, L * 0.9)
            s1 = min(s0 + l["short"] * S, L) if l["short"] else L
            part = cut(axis, s0, s1)
            e0, e1 = offset(part, o0 * sd), offset(part, o1 * sd)
            col = JOINGREY if a.get("join") else GREY if a["dir"] == "in" else EXITGREY
            for j in range(len(part) - 1):
                out.append(fill(LANES, ref, [e0[j], e0[j + 1], e1[j + 1], e1[j]], col, 0.75))
            edge = e0 + e1[::-1]
            if l["short"] and s1 < L - 1e-6:                     # taper back to the long lane
                t = cut(axis, s1, min(s1 + 5 * l["w"] * S, L))
                inner, outer = (o1, o0) if l["feed"] == 1 else (o0, o1)
                tip = offset(t, inner * sd)[-1]
                out.append(fill(LANES, ref, [offset(t, outer * sd)[0], tip, offset(t, inner * sd)[0]], col, 0.75))
                edge = (e0 + [tip] + e1[::-1])
            out.append(line(LANES, ref, edge, (90, 94, 100), closed=True))
            u = unit(sub(part[1], part[0]))                      # away from the junction
            w = l["w"]
            def loc(s, o):                                       # metres back from the stop line, across
                p, d = at(axis, s0 + s * S)
                return add(p, left(d), o * sd)
            om = (o0 + o1) / 2
            ctl = self.control(ref)
            if a["dir"] == "in":
                c = loc(-0.65 * w, om)
                if not a.get("join"):
                    out.append(line(LANES, ref, [loc(0.15, o0 + 0.05), loc(0.15, o1 - 0.05)],
                                    (250, 250, 250) if l["sig"] else (170, 205, 250), 0.3 * S))
                    out += self._arrow(ref, sorted({self.turn(x) for x in self.conns(frm=ref)}),
                                       lambda s, o: loc(s, om + o))
                tp = loc(min(11.0, max((s1 - s0) / S - 2.5, 1.0)), om)
            else:
                c = add(at(axis, L + 0.65 * w * S)[0], left(at(axis, L)[1]), om * sd)
                tp = loc(min(6.0, L / S / 2), om)
            cols = {"sig": (YELLOW, None), "siggw": (YELLOW, BLUE), "gw": (BLUE, None), "free": (GREEN, None)}[ctl]
            out.append(disc(LANES, ref, c, 0.36 * w * S, cols[0], cols[1]))
            rot = math.atan2(u[1], u[0])
            out.append(text(LANES, ref, c, 0.34 * w * S, 0.0, str(i + 1), DARK))
            s = self.label(ref) + (" " + l["ph"] if l["ph"] else "") + ("+" + l["ar"] if l["ar"] else "")
            out.append(text(LANES, ref, tp, 0.26 * w * S, upright(rot), s, DARK))
        p, d = at(axis, min(L * 0.5, 22 * S))
        s = "Arm %d%s" % (a["no"], " - " + a["name"] if a["name"] else "")
        out.append(text(LANES, a["id"], add(p, left(d), (a["o0"] - 1.4) * sd), 1.3 * S,
                        upright(math.atan2(d[1], d[0])), s, None))
        return out

    def _arrow(self, ref, turns, loc):
        """A carriageway arrow, 4 m long, starting 3 m behind the stop line."""
        if not turns:
            return []
        out, wd = [], 0.15 * self.S
        def tri(*p): return fill(LANES, ref, [loc(*q) for q in p], WHITE, 1.0)
        top = 3.0 if "A" in turns else 4.2
        out.append(line(LANES, ref, [loc(7.0, 0), loc(top + 0.8, 0)], WHITE, wd))
        if "A" in turns:
            out.append(tri((3.0, 0), (4.1, -0.3), (4.1, 0.3)))
        for t, k in (("L", -1), ("R", 1), ("U", 1)):
            if t in turns:
                out.append(line(LANES, ref, [loc(5.4, 0), loc(4.9, 0.35 * k), loc(4.9, 0.55 * k)], WHITE, wd))
                out.append(tri((4.9, 1.15 * k), (4.55, 0.5 * k), (5.25, 0.5 * k)))
        return out

    def _draw_conn(self, c):
        S = self.S
        pts = self.path(c)[0]
        arm, lane, _ = self.lane(c["a"])          # shown from the front of the lane number circle
        pts = cut(pts, min(1.05 * lane["w"] * S, length(pts) * 0.4), length(pts))
        L = length(pts)
        if c.get("via"):
            c["at"] = [[round(v, 4) for v in p] for p in (pts[0], pts[-1])]        # where it is drawn, to know if it has been moved
        col = (150, 110, 220) if c["weave"] else ORANGE if c["gw"] else (40, 170, 170)
        out = [line(CONNS, c["id"], pts, col, 0.0 if (c["gw"] or c["weave"]) else 0.25 * S)]
        if c["gw"] or c["weave"]:
            on, gap = (1.6 * S, 1.0 * S) if c["gw"] else (0.6 * S, 0.8 * S)
            s = 0.0
            while s < L and len(out) < 80:
                out.append(line(CONNS, c["id"], cut(pts, s, min(s + on, L)), col, 0.25 * S))
                s += on + gap
        p, u = at(pts, L * 0.55)
        n = left(u)
        out.append(fill(CONNS, c["id"], [add(p, u, 1.1 * S), add(add(p, u, -0.7 * S), n, 0.7 * S),
                                         add(add(p, u, -0.7 * S), n, -0.7 * S)], col, 1.0))
        if c["flow"]:
            p, u = at(pts, L * 0.3)
            out.append(text(CONNS, c["id"], add(p, left(u), 1.1 * S), 1.0 * S,
                            upright(math.atan2(u[1], u[0])), "%g" % round(c["flow"] * self.grow(), 1 if self.grow() == 1 else 0), None))
        return out

    def _draw_zone(self, z):
        S, p = self.S, tuple(z["pos"])
        t = [p, add(p, (4 * S, 0)), add(p, (2 * S, 3.5 * S))]
        mid = add(p, (2 * S, 1.2 * S))
        out = [line(ZONES, z["id"], t, ZONECOL, 0.2 * S, closed=True), fill(ZONES, z["id"], t, WHITE, 0.6),
               text(ZONES, z["id"], mid, 1.5 * S, 0.0, z["letter"], DARK)]
        for end in ("in", "out"):
            a = self.items.get(z[end])
            if a:
                q = at(clean(a["pts"]), length(clean(a["pts"])))
                w = a["o0"] + sum(l["w"] for l in a["lanes"]) / 2
                q = add(q[0], left(q[1]), w * self.side(a))
                L, s = dist(mid, q), 2.6 * S
                u = unit(sub(q, mid))
                while s < L:
                    out.append(line(ZONES, z["id"], [add(mid, u, s), add(mid, u, min(s + 0.8 * S, L))], ZONECOL, 0.12 * S))
                    s += max(1.6 * S, L / 40)
        return out

    def _draw_junc(self, j):
        S, p = self.S, tuple(j["pos"])
        s = "J%d  %s" % (j["no"], j["name"])
        w = max(12.0, 4.5 + 1.15 * len(s))
        box = [p, add(p, (w * S, 0)), add(p, (w * S, 4.4 * S)), add(p, (0, 4.4 * S))]
        out = [line(JUNCS, j["id"], box, (200, 60, 50), 0.15 * S, closed=True), fill(JUNCS, j["id"], box, (255, 250, 220), 0.9)]
        b = [add(p, (x * S, y * S)) for x, y in ((0.7, 0.4), (2.1, 0.4), (2.1, 4.0), (0.7, 4.0))]
        out.append(fill(JUNCS, j["id"], b, DARK, 1.0))
        for y, col in ((3.4, (230, 50, 40)), (2.2, (255, 170, 0)), (1.0, (50, 190, 80))):
            out.append(disc(JUNCS, j["id"], add(p, (1.4 * S, y * S)), 0.45 * S, col))
        out.append(text(JUNCS, j["id"], add(p, ((w + 2.4) / 2 * S, 2.2 * S)), 1.3 * S, 0.0, s, DARK))
        return out

    def _draw_ped(self, x):
        S, (p, q) = self.S, clean(x["pts"])
        u, L, h = unit(sub(q, p)), dist(p, q), x["w"] / 2 * S
        n = left(u)
        out = [line(PEDS, x["id"], [p, q], (230, 90, 60))]
        for k in (-1, 1):                                        # studs along both sides, about 0.6 m apart
            m = max(2, int(L / (0.6 * S)))
            for i in range(m + 1):
                c = add(add(p, u, L * i / m), n, k * h)
                out.append(line(PEDS, x["id"], [add(c, u, -0.05 * S), add(c, u, 0.05 * S)], PEDCOL, 0.1 * S))
        for e, k in ((p, 1), (q, -1)):
            out.append(fill(PEDS, x["id"], [add(add(e, u, 1.2 * S * k), n, 0), add(e, n, 0.7 * S), add(e, n, -0.7 * S)],
                            (230, 90, 60), 1.0))
        s = "P%d%s%s" % (x["no"], " " + x["ph"] if x["ph"] else "", "  %g/h" % x["flow"] if x.get("flow") else "")
        out.append(text(PEDS, x["id"], add(add(p, u, L / 2), n, 0.9 * S), 1.1 * S, upright(math.atan2(u[1], u[0])), s, None))
        return out


def near(pts, p):
    """(distance, distance along, distance to the left) of p from a line; past the ends counts too."""
    best, s = None, 0.0
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        L, u = dist(a, b), unit(sub(b, a))
        t = dot(sub(p, a), u)
        c = min(max(t, 0.0), L)
        d = dist(p, add(a, u, c))
        if best is None or d < best[0]:
            t = t if (t < 0 and i == 0) or (t > L and i == len(pts) - 2) else c
            best = (d, s + t, cross(u, sub(p, a)))
        s += L
    return best


def crosses(a, b):
    for p, q in zip(a, a[1:]):
        for r, s in zip(b, b[1:]):
            d1, d2 = cross(sub(q, p), sub(r, p)), cross(sub(q, p), sub(s, p))
            d3, d4 = cross(sub(s, r), sub(p, r)), cross(sub(s, r), sub(q, r))
            if d1 * d2 < 0 and d3 * d4 < 0:
                return True
    return False


def upright(a):
    """An angle that reads from the bottom or the right."""
    a = math.atan2(math.sin(a), math.cos(a))
    return a - math.pi if a > math.radians(95) else a + math.pi if a <= math.radians(-85) else a


def line(layer, tag, pts, rgb, width=0.0, closed=False):
    return {"t": "line", "layer": layer, "tag": tag, "pts": list(pts), "rgb": rgb, "w": width, "closed": closed}


def fill(layer, tag, pts, rgb, alpha=1.0):
    return {"t": "fill", "layer": layer, "tag": tag, "pts": list(pts), "rgb": rgb, "alpha": alpha}


def disc(layer, tag, c, r, rgb, rgb2=None):
    return {"t": "disc", "layer": layer, "tag": tag, "c": c, "r": r, "rgb": rgb, "rgb2": rgb2}


def text(layer, tag, p, h, rot, s, rgb):
    return {"t": "text", "layer": layer, "tag": tag, "p": p, "h": h, "rot": rot, "s": s, "rgb": rgb}
