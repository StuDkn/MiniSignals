"""The traffic model: junctions, arms, lanes, connectors, zones and crossings.

Nothing here talks to CADCraft or to the window. Positions are in drawing units;
widths and lengths of lanes are in metres; S is drawing units per metre.

An arm is a one-way piece of road. Its line (pts) starts at the junction and runs
away from it, along the nearside edge as first drawn. o0 is the distance in metres
from that line to the nearside edge of lane 1, measured to the driver's right.
Lanes are numbered from the nearside. Traffic drives on the left.
"""
import copy
import functools
import math

PCU = 5.75                 # metres of queue for each PCU
SPEED = 30.0               # mph, for cruise times
INDICATE = 35.0                                                  # metres before the stop line that a driver starts to indicate
RING_SIDE, RING_TOP = 3.0, 20.0    # round a roundabout: m/s2 sideways that drivers put up with, and mph at the most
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
        if arm["dir"] == "out" and on:                           # an exit that leads on to another link: kept the way round of one that feeds
            arm["exit"] = arm["dir"] = "in"
            self.flip(arm)
            for z in self.kind("zone"):
                if z["out"] == aid:
                    z["out"] = ""
                    self.touch(z["id"], False)
        elif not on and arm.get("exit"):                         # and back to an exit
            if any(self.lane(c["b"])[0]["dir"] == "out" for c in self.conns(frm=aid)):
                raise ValueError("Arm %d leads on to an exit. Delete the connector between them first." % arm["no"])
            arm.pop("join", None)
            arm.pop("exit")
            arm["dir"] = "out"
            self.flip(arm)
            return self.touch(aid)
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

    def swap(self, aid, far=False):
        """An exit becomes an entry, or an entry an exit, on the same piece of road. Its traffic turns round; far: it runs the way it
        did, and the arm belongs to the junction at its other end. Returns how many connectors no longer fitted and were deleted."""
        arm = self.get(aid)
        if arm.get("join"):
            raise ValueError("Arm %d only joins lanes. Press Only joins to end that first." % arm["no"])
        if any(l["short"] for l in arm["lanes"]):
            raise ValueError("Arm %d has a short lane, which an exit cannot have. Make it long or delete it first." % arm["no"])
        into = arm["dir"] == "out"
        mine = self.conns(frm=aid) + self.conns(to=aid)
        # traffic that still runs the same way keeps its connectors, except from one exit to another
        drop = mine if not far else [] if into else [c for c in mine if self.lane(c["b" if c["a"].startswith(aid + ".") else "a"])[0]["dir"] == "out"]
        for c in drop:
            self.remove(c["id"])
        now, was = ("in", "out") if into else ("out", "in")
        for z in self.kind("zone"):
            if z[was] == aid:                                    # the zone stays at the outer end, unless its other half is taken
                z[was] = ""
                if not far and not z[now]:
                    z[now] = aid
                self.touch(z["id"], False)
        arm["dir"] = now
        arm.pop("pri", None)
        if far:
            self.flip(arm)
            from_ = {self.lane(c["a"])[0]["j"] for c in self.conns(to=aid)}
            others = [(min([dist(a["pts"][0], arm["pts"][0]) for a in self.kind("arm") if a["j"] == j["id"] and a is not arm] or
                           [dist(j["pos"], arm["pts"][0])]), j["id"]) for j in self.kind("junc")]
            arm["j"] = from_.pop() if not into and len(from_) == 1 else min(others)[1]
        else:                                                    # the same ground, counted from the nearside of the other direction
            arm["o0"] = round(-(arm["o0"] + sum(l["w"] for l in arm["lanes"])), 6)
            arm["lanes"].reverse()
            kerb = any(l["near"] for l in arm["lanes"])
            for i, l in enumerate(arm["lanes"]):
                l["near"], l["back"] = kerb and i == 0, 0.0
        beside = [l["sig"] for a in self.kind("arm") if a is not arm and a["j"] == arm["j"] and a["dir"] == "in" and not a.get("join") for l in a["lanes"]]
        sig = into and (any(beside) or not beside)               # signals, unless the junction has none
        for l in arm["lanes"]:
            l["sig"], l["sat"], l["ph"], l["ar"] = sig, "calc" if sig else "inf", "", ""
        if not into:                                             # nothing gives way on leaving an exit, or to what does
            left_ = {c["id"] for c in self.conns(frm=aid)}
            for c in self.kind("conn"):
                gw = [] if c["id"] in left_ else [o for o in c["gw"] if o not in left_]
                if gw != c["gw"]:
                    c["gw"] = gw
                    self.touch(c["id"])
        self.touch(aid)
        return len(drop)

    def split(self, aid, p, gap=20.0):
        """Cut an arm in two at a point, with room between for a junction. What led on to the arm still does, and what led on from it. The
        part traffic comes to first gets a stop line at the new junction, and each lane goes straight over to the rest of the arm, with
        its flow. The other side of the road, split beside it, shares that junction. Returns (the new arm, the junction, whether it was made)."""
        arm, S = self.get(aid), self.S
        axis = clean(arm["pts"])
        L, s = length(axis), near(axis, p)[1]
        def middle(j):                                           # of what goes over a junction
            q = [e for c in self.kind("conn") if self.lane(c["a"])[0]["j"] == j["id"] and self.lane(c["a"])[0]["dir"] == "in"
                 for e in (self.lane_end(c["a"], True)[0], self.lane_end(c["b"], False)[0])]
            return (sum(x for x, _ in q) / len(q), sum(y for _, y in q) / len(q)) if q else None
        by = [(dist(q, p), j["id"], q) for j in self.kind("junc") for q in [middle(j)] if q and dist(q, p) < 20 * S]
        jid, made = min(by)[1] if by else None, not by
        if by:
            s = near(axis, min(by)[2])[1]                        # in line with the side split before
        into, half = arm["dir"] == "in", gap * S / 2
        short = max([l["back"] + l["short"] + 5 * l["w"] for l in arm["lanes"] if l["short"]] or [0.0]) * S
        if L < 2 * half + 20 * S:
            raise ValueError("Arm %d is %.0f m long. A gap of %.0f m would leave less than 10 m at each end." % (arm["no"], L / S, gap))
        if s - half < 10 * S or L - s - half < 10 * S:
            raise ValueError("That is too close to the end of arm %d. Click where at least 10 m is left either side of the %.0f m gap." % (arm["no"], gap))
        if into and s - half < short:
            raise ValueError("The gap would cut through the short lane of arm %d. Click further from its stop line." % arm["no"])
        inner, outer = cut(axis, 0.0, s - half), cut(axis, s + half, L)
        new = copy.deepcopy(arm)
        for k in ("join", "exit", "pri"):
            new.pop(k, None)
        new.update(id=self.new_id("A"), no=self.next_no("arm"), dir="in")
        while new["lanes"][0]["short"]:                          # short lanes stay at their own stop line
            new["o0"] += new["lanes"].pop(0)["w"]
        new["lanes"] = [{**new_lane(l["id"], l["w"], False, l["near"]), "gr": l["gr"]} for l in new["lanes"] if not l["short"]]
        new["lanes"][0]["near"] = any(l["near"] for l in arm["lanes"])
        first, rest = (outer, inner) if into else (inner[::-1], outer)
        new["pts"], arm["pts"] = [list(q) for q in first], [list(q) for q in rest]
        jid = jid or self.add_junction(add(at(axis, s)[0], (18 * S, 14 * S)))["id"]
        new["j"] = jid
        if not into:
            arm["j"] = jid
        self.put(new)
        before = self.conns(to=aid)
        for c in before:
            c["b"] = new["id"] + "." + c["b"].split(".")[1]
            self.touch(c["id"])
        for z in self.kind("zone"):
            if into and z["in"] == aid:
                z["in"] = new["id"]
                self.touch(z["id"], False)
        for l in new["lanes"]:
            old = "%s.%d" % (aid, l["id"])
            i = self.lane(old)[2]
            feeds = [old] + ["%s.%d" % (aid, o["id"]) for k, o in enumerate(arm["lanes"]) if o["short"] and k + o["feed"] == i]
            some = [c for r in feeds for c in self.conns(frm=r)] if into else [c for c in before if c["b"] == "%s.%d" % (new["id"], l["id"])]
            c = self.add_conn("%s.%d" % (new["id"], l["id"]), old)
            c["mph"], c["flow"] = SPEED, sum(x["flow"] for x in some)
            flows = {n: sum(x.get("flows", {}).get(n, 0) for x in some) for n in {n for x in some for n in x.get("flows", {})}}
            if flows:
                c["flows"] = flows
        self.touch(aid)
        return new["id"], jid, made

    def move_end(self, ref, p):
        """Move an arm's stop line (or where an exit starts) forwards or back along the road, so that the lane clicked for ends beside p.
        Returns (metres forwards, how many hand drawn paths had to go back to automatic ones)."""
        arm, S = self.get(ref.split(".")[0]), self.S
        r, axis = self.lane(ref), clean(arm["pts"])
        s = near(axis, p)[1] - (r[1]["back"] * S if r and arm["dir"] == "in" else 0.0)
        left_ = length(axis) - s
        need = max([l["back"] + l["short"] + 5 * l["w"] for l in arm["lanes"] if l["short"]] or [10.0])
        if left_ < need * S:
            raise ValueError("That would leave arm %d only %.0f m long. It needs %.0f m." % (arm["no"], max(left_, 0.0) / S, need))
        cs = self.conns(frm=arm["id"]) if arm["dir"] == "in" else self.conns(to=arm["id"])
        def clear(c):                                            # metres ahead from one lane to the next, as each of them runs
            (a, u), (b, v) = self.lane_end(c["a"], True), self.lane_end(c["b"], False)
            return min(dot(sub(b, a), u), dot(sub(b, a), v)) / S
        was = {c["id"]: clear(c) for c in cs}
        old = arm["pts"]
        arm["pts"] = [list(q) for q in (cut(axis, s, length(axis)) if s >= 0 else [add(axis[0], unit(sub(axis[1], axis[0])), s)] + axis[1:])]
        for c in cs:
            if clear(c) < min(was[c["id"]], 1.0) - 1e-6:
                arm["pts"] = old
                raise ValueError("That is too far forward: %s would have no room left. Click further back." % self.label(c["id"]))
        return -s / S, self.settle(arm)

    def redraw_arm(self, aid, pts):
        """Give an arm a new line, from its stop line (or where an exit starts) along the nearside of its full length lanes. Everything else
        about it stays. Returns how many hand drawn paths had to go back to automatic ones."""
        arm, pts = self.get(aid), clean(pts)
        need = max([l["back"] + l["short"] + 5 * l["w"] for l in arm["lanes"] if l["short"]] or [10.0])
        if len(pts) < 2 or length(pts) < need * self.S:
            raise ValueError("Arm %d needs to be at least %.0f m long. Click further along the road." % (arm["no"], need))
        into = arm["dir"] == "in"
        ends = [self.lane_end(c["b"], False)[0] if into else self.lane_end(c["a"], True)[0] for c in (self.conns(frm=aid) if into else self.conns(to=aid))]
        if ends and sum(dist(pts[0], e) for e in ends) > sum(dist(pts[-1], e) for e in ends):
            raise ValueError("Arm %d was drawn from its far end. Start at the junction, then click along the road away from it." % arm["no"])
        arm["pts"] = [list(p) for p in pts]
        arm["o0"] = 0.0
        for l in arm["lanes"]:                                   # a short lane on the nearside lies outside the line
            if not l["short"]:
                break
            arm["o0"] -= l["w"]
        return self.settle(arm)

    def settle(self, arm):
        """After an arm's ends move: hand drawn paths lose the points they have already passed, or go back to automatic if they no longer fit."""
        lost = 0
        for c in self.conns(frm=arm["id"]) + self.conns(to=arm["id"]):
            via = [tuple(p) for p in c.get("via") or ()]
            if not via:
                continue
            (a, u), (b, v) = self.lane_end(c["a"], True), self.lane_end(c["b"], False)
            while via and dot(sub(via[0], a), u) < self.S:
                via.pop(0)
            while via and dot(sub(b, via[-1]), v) < self.S:
                via.pop()
            try:
                self.set_via(c["id"], via)
            except ValueError:
                self.set_via(c["id"])
            lost += not c.get("via")
        self.touch(arm["id"])
        return lost

    @staticmethod
    def flip(arm):
        """An arm's line starts at the stop line of an entry, and at the junction it leaves for an exit."""
        arm["pts"] = [list(p) for p in arm["pts"][::-1]]
        for l in arm["lanes"]:
            l["back"] = 0.0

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
            raise ValueError("Both lanes are exits. If traffic goes straight on from lane %s to the next link, click it and press Only joins, then connect them." % self.label(a))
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

    def lane_way(self, ref):
        """The middle of a lane from end to end, the way traffic runs along it; a short lane's starts in the long one that feeds it."""
        arm, l, i = self.lane(ref)
        S, axis = self.S, clean(arm["pts"])
        def mid(i): return offset(axis, sum(self.band(arm, i)) / 2 * self.side(arm))
        way = mid(i)
        L = length(way)
        if l["short"] and 0 <= i + l["feed"] < len(arm["lanes"]):                # along the long lane, then across into the short one
            f = mid(i + l["feed"])
            s1 = min((l["back"] + l["short"]) * S, L * 0.98)
            s2 = min(s1 + 5 * l["w"] * S, length(f) * 0.99)
            way = cut(way, l["back"] * S, s1) + cut(f, s2, length(f))
        elif arm["dir"] == "in":
            way = cut(way, l["back"] * S, L)
        return clean(way[::-1] if arm["dir"] == "in" else way)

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
        a = self.bend(c)
        return "A" if abs(a) < 35 else "U" if abs(a) > 155 else "L" if a > 0 else "R"

    def bend(self, c):
        """Degrees a connector turns through, to the left if more than 0."""
        u, v = self.lane_end(c["a"], True)[1], self.lane_end(c["b"], False)[1]
        return math.degrees(math.atan2(cross(u, v), dot(u, v)))

    def indicates(self, c):
        """When a driver making this movement indicates: [(1 left or -1 right, metres from the stop line, to metres)]. A road that only
        bends needs none, nor does going ahead, unless it leaves the way that is more nearly straight on."""
        L, t, arm = self.cruise(c)[0], self.turn(c), self.lane(c["a"])[0]
        off = max(L - 18.0, L / 2)                               # past the exit before, at a roundabout
        if self.round(c) or self.circling(c):
            return [(1, -INDICATE, L + 2)] if t == "L" else [(1, off, L + 2)] if t == "A" else [(-1, -INDICATE, off), (1, off, L + 2)]
        to = lambda o: o["b"].split(".")[0]
        others = [o for o in self.conns(frm=arm["id"]) if to(o) != to(c)]
        if t == "A":
            a, rest = self.bend(c), [abs(self.bend(o)) for o in others if self.turn(o) == "A"]
            if not rest or abs(a) < min(rest) + 12:
                return []
            return [(1 if a > 0 else -1, -INDICATE, L + 2)]
        return [] if arm.get("join") and not others else [(1 if t == "L" else -1, -INDICATE, L + 2)]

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
                    ring = any(self.circling(c) for c in out_)
                    say(1, ref, n + (" joins a roundabout and is signalled, but has no phase. If it only gives way, set its Control to None" if ring else " is signalled but has no phase"))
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
            if t == "R" and not c["gw"] and not self.circling(c) and self.lane(c["a"])[1]["sig"] and self.opposers(c):
                say(0, c["id"], "%s turns right across %s: use Give Way unless its phase runs alone" %
                    (self.label(c["a"]), ", ".join(self.label(o["a"]) for o in self.opposers(c))))
            if rest := self.owing(c):
                say(1, c["id"], "%s %s without giving way to %s" % (self.label(c["id"]), "joins a roundabout" if self.circling(c) else "crosses or joins others",
                                                                    ", ".join(self.label(o["id"]) for o in rest)))
            if not c["flow"]:
                say(0, c["id"], "Connector " + self.label(c["id"]) + " has no flow")
        for c, o in self.undecided():
            say(1, c["id"], "%s and %s meet and neither gives way: click the side road's lane and press Side road" % (self.label(c["id"]), self.label(o["id"])))
        for p in self.kind("ped"):
            if not p["ph"]:
                say(1, p["id"], "Crossing P%d has no phase" % p["no"])
        for z in self.kind("zone"):
            if not z["in"] and not z["out"]:
                say(2, z["id"], "Zone %s is not joined to an arm" % z["letter"])
        return sorted(out, key=lambda r: -r[0])

    def round(self, c):
        """Whether a connector goes round a roundabout: it bears left as it goes in, then bends back to the right."""
        return self.lane(c["a"])[0]["dir"] == "in" and swings(tuple(self.path(c)[0]))

    def circling(self, c):
        """At the entry to a roundabout: the movements going round in front of this one, for it to give way to."""
        arm, j = c["a"].split(".")[0], self.lane(c["a"])[0]["j"]
        if self.lane(c["a"])[0]["dir"] != "in" or self.lane(c["a"])[0].get("join"):
            return []
        out = []
        for o in self.kind("conn"):
            a = self.lane(o["a"])[0]
            if a["id"] != arm and a["j"] == j and self.round(o):
                k = first_touch(tuple(self.path(c)[0]), tuple(self.path(o)[0]), TOUCH * self.S)
                if k and k[1] > k[0]:                            # it has come further: this one is still coming in
                    out.append(o)
        return out

    def give_ways(self, jid):
        """Every entry to a junction's roundabout gives way to what goes round in front of it. One with signals but no phase
        becomes an entry without them. Returns (movements that give way, lanes that lost their signals)."""
        n, dark = 0, []
        for c in self.order():
            arm, l, _ = self.lane(c["a"])
            ring = self.circling(c) if arm["j"] == jid and not l["ph"] else ()
            if ring:
                if l["sig"]:
                    l["sig"], l["sat"] = False, "typed" if l["sat"] == "typed" else "inf"
                    dark.append(c["a"])
                    self.touch(arm["id"])
                n += 1
                c["gw"] += [o["id"] for o in ring if o["id"] not in c["gw"]]
                self.touch(c["id"])
        return n, dark

    def ring_speed(self, c):
        """m/s at which a vehicle drives a movement at a roundabout: what its bends allow, each judged over a few car lengths and
        averaged over the way round. Drivers smooth out the kinks, and do not go all round at the speed of its tightest metre."""
        p = tuple(self.path(c)[0])
        L, secs = length(p) / self.S, 0.0
        n = max(int(L / 2), 1)
        for i in range(n):
            a, b = max((i + 0.5) * L / n - 6, 0.0), min((i + 0.5) * L / n + 6, L)
            us = [at(p, (a + (b - a) * k / 12) * self.S)[1] for k in range(13)]
            turn = abs(sum(math.atan2(cross(u, v), dot(u, v)) for u, v in zip(us, us[1:])))
            secs += L / n / min(math.sqrt(RING_SIDE * (b - a) / max(turn, 1e-6)), RING_TOP * 0.44704)
        return L / secs

    def ring_left(self, jid):
        """Whether give_ways() would change anything."""
        return any(self.lane(c["a"])[1]["sig"] or any(o["id"] not in c["gw"] for o in self.circling(c)) for c in self.kind("conn")
                   if self.lane(c["a"])[0]["j"] == jid and not self.lane(c["a"])[1]["ph"] and self.circling(c))

    # -- junctions without signals, where a side road gives way
    def touching(self, c):
        """The movements from other arms of the same junction that meet or cross this one."""
        arm, mine = self.lane(c["a"])[0], tuple(self.path(c)[0])
        return [o for o in self.kind("conn") for a in [self.lane(o["a"])[0]] if a is not arm and a["dir"] == "in" and a["j"] == arm["j"] and
                (o["b"] == c["b"] or first_touch(mine, tuple(self.path(o)[0]), TOUCH * self.S))]

    def crossroads(self, aid):
        """The arms whose movements meet, starting from one of them: {arm: its movements}. Empty at a roundabout, or if it meets no other."""
        arms, new = {}, [aid]
        while new:
            a = new.pop()
            if a not in arms and self.get(a)["dir"] == "in" and not self.get(a).get("join"):
                arms[a] = self.conns(frm=a)
                if any(self.round(c) for c in arms[a]):
                    return {}
                new += [o["a"].split(".")[0] for c in arms[a] for o in self.touching(c)]
        return arms if len(arms) > 1 else {}

    def side_roads(self, aid):
        """Which arms are side roads where this one is, going by "pri" where someone has chosen ("main" or "side"; the road opposite
        is the same), or else those with no way straight on when another arm has one. At a crossroads it is for someone to choose."""
        arms = self.crossroads(aid)
        set_ = {a: self.get(a)["pri"] for a in arms if self.get(a).get("pri")}
        way = {a: self.lane_end(cs[0]["a"], True)[1] for a, cs in arms.items() if cs}
        for a in way:
            set_.setdefault(a, next((self.get(o)["pri"] for o in way if self.get(o).get("pri") and dot(way[a], way[o]) < -0.7), None))
        least = {a: min(abs(self.bend(c)) for c in arms[a]) for a in way}
        best = min(least.values(), default=0)
        return {a for a in way if (set_[a] or ("side" if least[a] > best + 30 else "main")) == "side"}

    def owing(self, c):
        """For a movement without signals: those it should give way to but does not."""
        a, l, _ = self.lane(c["a"])
        return [] if l["sig"] or a["dir"] != "in" or a.get("join") else [o for o in self.opposers(c) if o["id"] not in c["gw"] and not self.waited_for(c, o)]

    def head_on(self, c, o):
        """Whether two movements from opposite ways each cross the other, as where one goes out round street works: only one of them gives way.
        At a roundabout both may, each to what is going round."""
        return not self.circling(c) and not self.circling(o) and o in self.opposers(c) and c in self.opposers(o)

    def waited_for(self, c, o):
        """Whether the other of two movements head on gives way already, so that this one need not."""
        return c["id"] in o["gw"] and self.head_on(c, o)

    def swerve(self, c):
        """How much further a movement goes than the straight line between its ends."""
        pts = self.path(c)[0]
        return length(pts) / max(dist(pts[0], pts[-1]), 1e-9)

    def beside(self, a, b):
        """Whether an arm in and an arm out are the two directions of one road."""
        (p, u), (q, v) = self.lane_end("%s.%d" % (a, self.get(a)["lanes"][0]["id"]), True), self.lane_end("%s.%d" % (b, self.get(b)["lanes"][0]["id"]), False)
        return dot(u, v) < -0.7 and dist(p, q) < 15 * self.S

    def undecided(self):
        """[(movement, another)] that cross without signals, and neither gives way: nobody has said which is the main road. One for each pair of arms."""
        out, dark = {}, [c for c in self.order() if not self.lane(c["a"])[1]["sig"] and self.lane(c["a"])[0]["dir"] == "in" and not self.lane(c["a"])[0].get("join")]
        for c in dark:
            for o in self.touching(c) if not self.round(c) else ():
                k = frozenset(x["a"].split(".")[0] for x in (c, o))
                if o in dark and not self.round(o) and k not in out and o["id"] not in c["gw"] and c["id"] not in o["gw"] and not self.owing(c) and not self.owing(o):
                    out[k] = c, o
        return list(out.values())

    def priority(self, aid):
        """Whether this arm is at a junction that could be worked by give way lines: other arms meet it there, and none has a phase."""
        arms = self.crossroads(aid)
        return bool(arms) and not any(l["ph"] for a in arms for l in self.get(a)["lanes"])

    def set_priority(self, aid, pri=None):
        """Work an arm's junction by give way lines: the side roads give way to the main road, and right turns to what they cross.
        pri: "main" or "side", to say which this arm is; then the give ways there are made afresh. Returns (movements that give way, lanes that lost their signals)."""
        arms, n, dark = self.crossroads(aid), 0, []
        if pri:
            self.get(aid)["pri"] = pri
            u, side, other = self.lane_end(aid + ".%d" % self.get(aid)["lanes"][0]["id"], True)[1], self.side_roads(aid), "main" if pri == "side" else "side"
            if len(side) in (0, len(arms)):                      # there has to be some of each: the roads across it are the other kind
                for a in arms:
                    if a != aid and abs(dot(u, self.lane_end(a + ".%d" % self.get(a)["lanes"][0]["id"], True)[1])) < 0.7:
                        self.get(a)["pri"] = other
        for a in arms:
            for i, l in enumerate(self.get(a)["lanes"]):
                if l["sig"] and not l["ph"]:
                    l["sig"], l["sat"] = False, "typed" if l["sat"] == "typed" else "inf"
                    dark.append("%s.%d" % (a, l["id"]))
            self.touch(a)
        here = {c["id"] for cs in arms.values() for c in cs}
        was = {c["id"]: list(c["gw"]) for c in self.kind("conn")}

        def waits(c, o):                                         # of two head on, the one already chosen, or else the one that swings out more
            a, b = o["id"] in was[c["id"]], c["id"] in was[o["id"]]
            return not self.head_on(c, o) or (a if a != b else (self.swerve(c), c["id"]) > (self.swerve(o), o["id"]))
        for cs in arms.values():
            for c in cs:
                want = [o["id"] for o in self.opposers(c) if waits(c, o)]
                c["gw"] = [i for i in c["gw"] if not pri or i not in here] + [i for i in want if pri or i not in c["gw"]]
                n += bool(c["gw"])
                self.touch(c["id"])
        return n, dark

    def meets(self, c):
        """The movements from other arms that come together with this one or cross it, and any it gives way to already."""
        mine, (arm, _, _) = tuple(self.path(c)[0]), self.lane(c["a"])
        return [o for o in self.order() if o["id"] in c["gw"] or self.lane(o["a"])[0]["dir"] == "in" and self.lane(o["a"])[0]["j"] == arm["j"] and
                self.lane(o["a"])[0] is not arm and first_touch(mine, tuple(self.path(o)[0]), TOUCH * self.S)]

    def order(self):
        """The connectors in the order of their arms and lanes, each lane's from left to right."""
        def key(c):
            a, _, i = self.lane(c["a"])
            b, _, k = self.lane(c["b"])
            return a["no"], i, "LARU".index(self.turn(c)), b["no"], k
        return sorted((c for c in self.kind("conn") if self.lane(c["a"]) and self.lane(c["b"])), key=key)

    def opposers(self, c):
        """Movements this one would give way to: from the opposite direction, crossing it, or going round a roundabout as it comes in.
        Without signals, also the main road's from a side road, and any with signals."""
        ring = self.circling(c)
        arm = c["a"].split(".")[0]
        if ring or self.round(c) and any(o["a"].split(".")[0] != arm and self.round(o) for o in self.kind("conn") if self.lane(o["a"])[0]["j"] == self.lane(c["a"])[0]["j"]):
            return ring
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
        if not self.lane(c["a"])[1]["sig"] and self.lane(c["a"])[0]["dir"] == "in" and not self.lane(c["a"])[0].get("join"):
            near = self.touching(c)
            side = self.side_roads(arm) if near else ()
            of = lambda o: o["a"].split(".")[0]
            if arm not in side:
                out = [o for o in out if of(o) not in side]
            off = lambda o: any(self.beside(a, o["b"].split(".")[0]) for a in side)      # it leaves the main road
            out += [o for o in near if o not in out and (self.lane(o["a"])[1]["sig"] or arm in side and of(o) not in side or
                    side and arm not in side and of(o) not in side and self.turn(c) == "R" and off(c) and not (off(o) and self.turn(o) == "R"))]      # where the main road bends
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


TOUCH = 1.5                         # metres between two paths that come together


@functools.lru_cache(4096)
def swings(pts):
    """Whether a path turns at least 15 degrees left, then 30 back to the right."""
    L = length(pts)
    n = max(int(len(pts) / 2), 12)
    us = [at(pts, L * (i + 0.5) / n)[1] for i in range(n)]
    way = top = 0.0
    for a, b in zip(us, us[1:]):
        way += math.degrees(math.atan2(cross(a, b), dot(a, b)))
        top = max(top, way)
        if top >= 15 and way <= top - 30:
            return True
    return False


@functools.lru_cache(8192)
def first_touch(a, b, gap):
    """(distance along a, distance along b) where path a first comes within gap of path b, or None."""
    L = length(a)
    n = max(int(L / gap * 2), 1)
    for i in range(n + 1):
        d, s, _ = near(b, at(a, L * i / n)[0])
        if d < gap:
            return L * i / n, min(max(s, 0.0), length(b))
    return None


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
