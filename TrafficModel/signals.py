"""Signals and results: phases, intergreens, stages, timings, queues and delay.

Nothing here talks to CADCraft or to the window. Phases come from the lanes and crossings
they are given to; intergreens are measured from the movements' paths on the drawing, to
the same rules as Mini Signals (Traffic Signs Manual chapter 6, Table 6-1).

A junction's plan is kept in its item as "sig":
  stages  [["A", "B"], ["C"], ...] in running order      green  seconds each stage is shown
  ig      {"A>B": seconds} typed over the measured ones; -1 for no conflict
  min     {"A": seconds} typed over the usual minimum    off    offset in seconds
  show    whether the results are drawn                  sets   the other periods' stages, green, off, late and more
  late    [{"A": seconds}, ...] phase delays at the end of each stage: a phase that stops runs on that long,
          one that starts waits that much longer
  more    further stage streams, each with its own stages, green, late and off (from the first stream's start),
          and "twice" when it runs two cycles in each of the junction's
  of      {"E": 1} the phases that belong to a further stream    walk   PCU that a walker counts for in least delay
The junction's "set" is the period shown, and a connector's "flows" are its flows in the others.

Traffic is modelled with cyclic flow profiles: one typical cycle in one-second steps, with
the random and oversaturation part added by formula for a one hour period.
"""
import copy
import math
from collections import deque

import model as M

START, END = 2, 3                  # seconds lost at the start of green and gained after it
MIN_TRAFFIC, MIN_ARROW, INVITE = 7, 4, 6
TABLE = ((9, 5), (18, 6), (27, 7), (37, 8), (46, 9), (55, 10), (64, 11), (73, 12))   # Table 6-1
PRACTICAL = 0.90
STORE = 2.0                        # right turners that can wait in front of the stop line
HOUR = 3600.0
REACH = 2                          # seconds before opposing traffic, moving off, gets in the way of a turn
REACH_SHARED = 1                   # the same, where turners wait past the line in a lane they share


def plan(j):
    """A junction's plan, made with nothing in it the first time."""
    p = j.setdefault("sig", {})
    for k, v in (("stages", []), ("green", []), ("ig", {}), ("min", {}), ("off", 0), ("show", False), ("late", []),
                 ("more", []), ("of", {}), ("walk", 0)):
        p.setdefault(k, v)
    return p


def same(m):
    """Whether every junction is kept at one cycle time, as those round a roundabout are."""
    return any(j.get("same") for j in m.kind("junc"))


def set_same(m, on):
    for j in m.kind("junc"):
        j.pop("same", None)
        if on:
            j["same"] = True
        m.touch(j["id"], False)


def streams(p):
    """The plan's stage streams. The first is the plan itself."""
    return [p] + p.get("more", [])


def stream_of(p, x):
    k = p.get("of", {}).get(x, 0)
    return k if k <= len(p.get("more", ())) else 0


def late(s, k):
    """The phase delays at the end of stage k."""
    d = s.get("late", ())
    return d[k] if k < len(d) else {}


def set_late(s, k, x, v):
    s["late"] = [dict(late(s, i)) for i in range(len(s["stages"]))]
    s["late"][k][x] = v
    prune(s)


def every(p):
    """The plan as it is in every period, for changes to the controller itself."""
    return [p] + list(p.get("sets", {}).values())


def add_stream(p):
    for q in every(p):
        q.setdefault("more", []).append({"stages": [], "green": [], "late": [], "off": 0})
    return len(p["more"])


def move_phase(p, x, to):
    """Give a phase to another stream, with a stage of its own there. In every period."""
    was = stream_of(p, x)
    if was == to:
        return
    for q in every(p):
        ss = streams(q)
        for k, s in enumerate(ss[was]["stages"]):
            if x in s:
                s.remove(x)
        for d in ss[was].get("late", ()):
            d.pop(x, None)
        for k in reversed(range(len(ss[was]["stages"]))):    # a stage it had to itself goes with it
            if not ss[was]["stages"][k]:
                restage(ss[was], lambda s, k=k: (s["stages"].pop(k), s["green"].pop(k)))
        restage(ss[to], lambda s: (s["stages"].append([x]), s["green"].append(MIN_TRAFFIC)))
    if to:
        p["of"][x] = to
    else:
        p["of"].pop(x, None)


def drop_stream(p, i):
    """Take a further stream away; its phases go back to the first, with their stages."""
    for x in [x for x, k in p["of"].items() if k == i]:
        move_phase(p, x, 0)
    for q in every(p):
        if i <= len(q.get("more", ())):
            del q["more"][i - 1]
    p["of"] = {x: k - (k > i) for x, k in p["of"].items()}


def restage(s, fn):
    """Change a stream's stages with fn(stream), keeping the delays of the stage changes that are still there."""
    def pairs():
        st = s["stages"]
        return [(id(a), id(b)) for a, b in zip(st, st[1:] + st[:1])]
    keep = list(s["stages"])                                 # so that no list made meanwhile can have the same id
    old = {q: late(s, k) for k, q in enumerate(pairs())}
    fn(s)
    s["late"] = [old.get(q, {}) for q in pairs()]
    del keep


def prune(s):
    """Forget delays of phases that neither stop nor start at that stage change."""
    st = s["stages"]
    s["late"] = [{x: v for x, v in late(s, k).items() if v and (x in st[k]) != (x in st[(k + 1) % len(st)])} for k in range(len(st))]


PERIODS = (("AM", "AM peak"), ("PM", "PM peak"), ("OP", "Off peak"))


def period(m):
    """The period being shown: its flows and timings are the ones in use."""
    return next((j["set"] for j in m.kind("junc") if j.get("set")), "AM")


def flow_in(m, c, name):
    """A connector's PCU, or a crossing's people, an hour in a period, before any growth."""
    return c.get("flow", 0) if name == period(m) else c.get("flows", {}).get(name, 0)


def growth(m, name=None):
    """What a period's traffic flows are multiplied by."""
    return next((j["grow"].get(name or period(m), 1.0) for j in m.kind("junc") if "grow" in j), 1.0)


def set_growth(m, name, v):
    now = next((j["grow"] for j in m.kind("junc") if "grow" in j), {})
    for j in m.kind("junc"):
        j["grow"] = {**now, name: v}
        m.touch(j["id"], False)
    if name == period(m):
        for c in m.kind("conn"):
            m.touch(c["id"], False)


def set_flow(m, c, name, v):
    if name == period(m):
        c["flow"] = v
    else:
        c.setdefault("flows", {})[name] = v
    m.touch(c["id"])


def use(m, name):
    """Show another period. Each keeps its own flows, stages, greens and offset; intergreens and least
    greens are the junction's, so they are shared. A period used for the first time starts with the
    stages and timings of the one before it."""
    old = period(m)
    for j in m.kind("junc"):
        if name != old:
            p = plan(j)
            sets = p.setdefault("sets", {})
            now = {k: p[k] for k in ("stages", "green", "off", "late", "more")}
            sets[old] = copy.deepcopy(now)
            p.update({"late": [], "more": [], **copy.deepcopy(sets.pop(name, now))})
        j["set"] = name
        m.touch(j["id"], False)
    if name != old:
        for c in m.kind("conn") + m.kind("ped"):
            f = c.setdefault("flows", {})
            f[old] = c.get("flow", 0)
            c["flow"] = f.pop(name, 0)
            m.touch(c["id"], False)


def table(x):
    m = int(x + 0.5)
    return next((s for top, s in TABLE if m <= top), 12)


def crossings(a, b):
    """[(point, distance along a, distance along b)] where two paths cross."""
    out, sa = [], 0.0
    for p, q in zip(a, a[1:]):
        u, sb = M.sub(q, p), 0.0
        x0, x1, y0, y1 = min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1])
        for r, s in zip(b, b[1:]):
            v = M.sub(s, r)
            if not (max(r[0], s[0]) < x0 or min(r[0], s[0]) > x1 or max(r[1], s[1]) < y0 or min(r[1], s[1]) > y1):
                d = M.cross(u, v)
                if abs(d) > 1e-12:
                    t, k = M.cross(M.sub(r, p), v) / d, M.cross(M.sub(r, p), u) / d
                    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= k <= 1 + 1e-9:
                        out.append((M.add(p, u, t), sa + t * math.hypot(*u), sb + k * math.hypot(*v)))
            sb += math.hypot(*v)
        sa += math.hypot(*u)
    return out


class Net:
    """The model measured once, ready for working out timings as often as wanted."""

    def __init__(self, m):
        self.m = m
        self.lanes, self.conns = {}, {}
        g = m.grow()
        for c in m.kind("conn"):
            path, r = m.path(c)
            far = m.lane(c["b"])[0]
            ext = path + [M.add(path[-1], m.lane_end(c["b"], False)[1], 15 * m.S)] if far["dir"] == "out" else path
            self.conns[c["id"]] = {"c": c, "path": path, "ext": ext, "len": M.length(path), "time": m.cruise(c)[1],
                                    "drive": m.drive(c)[1] if far["dir"] == "in" else 0.0}
        for a in m.kind("arm"):
            for i, l in enumerate(a["lanes"]):
                ref = "%s.%d" % (a["id"], l["id"])
                out, q = m.conns(frm=ref), m.flow(ref)
                self.lanes[ref] = {"ref": ref, "arm": a, "l": l, "j": a["j"], "out": out, "in": m.conns(to=ref), "q": q,
                                   "s": m.satflow(ref)[0], "sig": l["sig"] and a["dir"] == "in",
                                   "share": {c["id"]: (c["flow"] * g / q if q else 1.0 / len(out)) for c in out}}
                if l["short"]:
                    self.lanes[ref]["feeder"] = "%s.%d" % (a["id"], a["lanes"][i + l["feed"]]["id"])
        for r, x in list(self.lanes.items()):
            f = x.get("feeder")
            if f:
                self.lanes[f]["pair"], x["pair"] = r, f
        self._ig, self._gaps = {}, {}                          # _gaps: phases that meet only where one waits for the other

    # -- phases and intergreens
    def phases(self, jid):
        """{letter: {"type": "veh" | "arrow" | "ped", "conns": [...], "peds": [...], "lanes": [...]}}"""
        out = {}
        def get(p, t): return out.setdefault(p, {"type": t, "conns": [], "peds": [], "lanes": []})
        for r, x in self.lanes.items():
            if x["j"] != jid or not x["sig"]:
                continue
            if x["l"]["ph"]:
                p = get(x["l"]["ph"], "veh")
                p["lanes"].append(r)
                p["conns"] += [c["id"] for c in x["out"]]
            if x["l"]["ar"] and x["l"]["ar"] != x["l"]["ph"]:
                p = get(x["l"]["ar"], "arrow")
                p["lanes"].append(r)
                p["conns"] += [c["id"] for c in x["out"] if c["gw"]] or [c["id"] for c in x["out"]]
        for w in self.m.kind("ped"):
            if w["j"] == jid and w["ph"]:
                get(w["ph"], "ped")["peds"].append(w["id"])
        return dict(sorted(out.items()))

    def measured(self, jid, apart=True):
        """{(losing, gaining): (seconds, where, how it was worked out)} from the drawing. Phases that meet only where
        one gives way to the other may share a stage. They are in it if the plan runs them in separate stages, or
        never with apart=False, to ask which phases may run together."""
        ig = self._measure(jid)
        return {k: v for k, v in ig.items() if k not in self._gaps[jid] or apart and self.separate(jid, *k)}

    def separate(self, jid, a, b):
        """Whether one stream runs both phases and never in the same stage."""
        for s in streams(self.plan(jid)):
            ks = [{k for k, q in enumerate(s["stages"]) if x in q} for x in (a, b)]
            if ks[0] and ks[1]:
                return not ks[0] & ks[1]
        return False

    def _measure(self, jid):
        if jid in self._ig:
            return self._ig[jid]
        S, ph, out, gaps = self.m.S, self.phases(jid), {}, set()
        def paths(p):
            return [(self.conns[c]["ext"], self.conns[c]["len"], self.conns[c]["c"]) for c in ph[p]["conns"]]
        for a in ph:
            for b in ph:
                if a == b or (ph[a]["type"] == "ped" and ph[b]["type"] == "ped"):
                    continue
                if set(ph[a]["lanes"]) & set(ph[b]["lanes"]):   # an arrow and the phase it belongs to
                    continue
                best, hard = None, False
                if ph[a]["type"] == "ped" or ph[b]["type"] == "ped":
                    p, v = (a, b) if ph[a]["type"] == "ped" else (b, a)
                    for w in ph[p]["peds"]:
                        w = self.m.get(w)
                        line = [tuple(q) for q in w["pts"]]
                        for path, _n, c in paths(v):
                            for pt, sv, _sp in crossings(path, line):
                                if p == a:                  # people first: time to finish crossing
                                    L = max(M.length(self.m.get(k)["pts"]) for k in ph[p]["peds"]) / S
                                    best = (int(math.ceil(L / M.WALK + 2 - 1e-6)), pt,
                                            "%.1f m to cross at %.1f m/s, and 2 s" % (L, M.WALK))
                                else:                       # traffic first: to the far line of studs
                                    d = sv / S + w["w"] / 2
                                    if not best or d > best[3]:
                                        best = (table(d), pt, "%.1f m to clear the crossing" % d, d)
                    hard = True
                else:
                    for p1, n1, c1 in paths(a):
                        for p2, n2, c2 in paths(b):
                            arrow = "arrow" in (ph[a]["type"], ph[b]["type"])
                            waits = not arrow and (c2["id"] in c1["gw"] or c1["id"] in c2["gw"])     # in gaps
                            pts = [(pt, x, y) for pt, x, y in crossings(p1, p2) if x > 0.5 * S and y > 0.5 * S]
                            if c1["b"] == c2["b"]:
                                pts.append((self.conns[c1["id"]]["path"][-1], n1, n2))
                            hard = hard or bool(pts) and not waits
                            for pt, x, y in pts:
                                d = (x - y) / S
                                if not best or d > best[3]:
                                    best = (table(d), pt, "%.1f m to clear, less %.1f m for the next to arrive: %.1f m"
                                            % (x / S, y / S, d), d)
                if best:
                    if len(best) > 3 and best[3] >= 73.5:
                        best = best[:2] + (best[2] + ". This is past the end of the table: check it.",)
                    out[(a, b)] = best[:3]
                    if not hard:
                        gaps.add((a, b))
        self._ig[jid], self._gaps[jid] = out, {k for k in gaps if (k[1], k[0]) not in out or (k[1], k[0]) in gaps}
        return out

    def intergreens(self, jid, apart=True):
        """{(losing, gaining): seconds}: the measured ones with any typed over them. apart: as in measured."""
        ph = self.phases(jid)
        ig = {k: v[0] for k, v in self.measured(jid, apart).items()}
        for k, v in self.plan(jid)["ig"].items():
            a, b = k.split(">")
            if a in ph and b in ph:
                ig.pop((a, b), None)
                if v >= 0:
                    ig[(a, b)] = v
        return ig

    def plan(self, jid): return plan(self.m.get(jid))

    def minimum(self, jid, p, ph=None):
        t = (ph or self.phases(jid))[p]["type"]
        return self.plan(jid)["min"].get(p, {"veh": MIN_TRAFFIC, "arrow": MIN_ARROW, "ped": INVITE}[t])

    @staticmethod
    def clash(ig, stage, p):
        """The phases in a stage that p cannot run with."""
        return [q for q in stage if q != p and ((p, q) in ig or (q, p) in ig)]

    def phases_in(self, jid, i, ph=None):
        """The phases of one stage stream."""
        p = self.plan(jid)
        return {x: v for x, v in (ph or self.phases(jid)).items() if stream_of(p, x) == i}

    def suggest(self, jid, i=0):
        """Stages that give every phase a turn: the busiest first, with everything that can run beside it."""
        ph, ig = self.phases_in(jid, i), self.intergreens(jid, False)
        def busy(p):
            return max([self.lanes[r]["q"] / (self.lanes[r]["s"] or 1e9) for r in ph[p]["lanes"]] or [0])
        order = sorted(ph, key=lambda p: (ph[p]["type"] == "arrow", -busy(p), p))
        left, out = list(order), []
        while left:
            s = [left[0]]
            for p in left[1:] + [q for q in order if q not in left]:
                if p not in s and not self.clash(ig, s, p) and not (ph[p]["type"] == "arrow" and p not in left):
                    s.append(p)
            out.append(sorted(s))
            left = [p for p in left if p not in s]
        return out

    # -- the cycle
    def timeline(self, jid, green=None, info=None):
        """{"cycle", "periods": {phase: [(on, off)]}, "stages", "inter", "streams"} or None with no stages.
        streams holds each stream's own {"cycle", "stages": [(start, seconds)], "inter": [(start, seconds)],
        "periods"}, timed from its own start; "stages" and "inter" are the first one's. green: the first stream's
        seconds, or {stream: seconds}. A stream that is shorter than the junction's cycle waits in its last stage."""
        p = self.plan(jid)
        ph, ig = info or (self.phases(jid), self.intergreens(jid))
        ss = streams(p)
        green = green if isinstance(green, dict) else {0: green}
        runs = [self.run(s, [x for x in ph if stream_of(p, x) == i], ig, green.get(i)) for i, s in enumerate(ss)]
        if len(ss) == 1:
            return runs[0] and {**runs[0], "streams": runs}
        if not any(runs):
            return None
        reps = [2 if s.get("twice") else 1 for s in ss]
        C = max(r["cycle"] * k for r, k in zip(runs, reps) if r)
        C += C % 2 if 2 in reps else 0
        periods = {x: [] for x in ph}
        for i, (s, r, k) in enumerate(zip(ss, runs, reps)):
            if not r:
                continue
            g = list(green.get(i) or s["green"])
            for _ in range(9):
                if r["cycle"] >= C // k:
                    break
                g[-1] += C // k - r["cycle"]
                r = self.run(s, [x for x in ph if stream_of(p, x) == i], ig, g)
            runs[i] = r
            off = s.get("off", 0) if i else 0                # the first stream's offset is the whole junction's
            for x, w in r["periods"].items():
                full = any(b - a >= r["cycle"] for a, b in w)
                periods[x] = [(0, C)] if full else sorted(((a + off + n * r["cycle"]) % C, (a + off + n * r["cycle"]) % C + b - a)
                                                          for a, b in w for n in range(k))
        first = runs[0] or {"stages": [], "inter": []}
        return {"cycle": C, "stages": first["stages"], "inter": first["inter"], "periods": periods, "streams": runs}

    @staticmethod
    def run(s, ph, ig, green=None):
        """One stage stream round its cycle."""
        st = [[x for x in q if x in ph] for q in s["stages"]]
        green = green or s["green"]
        n = len(st)
        if not n:
            return None
        ended, now = {}, 0
        for turn in range(3):                    # round until the last time each phase ended is known
            ss, ii, on, t0 = [], [], {x: [] for x in ph}, now
            for k in range(n):
                a, b, t, d = st[k], st[(k + 1) % n], now - t0, late(s, k)
                over = now + green[k]
                runs_on = {x: d.get(x, 0) for x in a if x not in b}
                ended.update({x: over + v for x, v in runs_on.items()})
                # each starting phase waits for every conflicting phase, however many stages ago it ended, then for its delay
                gain = {y: max([0] + [ended[x] + v - over for (x, z), v in ig.items() if z == y and x in ended]) + d.get(y, 0)
                        for y in b if y not in a}
                il = max(list(gain.values()) + list(runs_on.values()) or [0])
                ss.append((t, green[k]))
                ii.append((t + green[k], il))
                for x in a:
                    on[x].append((t, t + green[k] + (il if x in b else runs_on[x])))
                for y, g in gain.items():
                    if il > g:
                        on[y].append((t + green[k] + g, t + green[k] + il))
                now = over + il
        t = now - t0
        periods = {}
        for x, w in on.items():
            out = []
            for a, b in sorted(w):
                if out and a <= out[-1][1]:
                    out[-1] = (out[-1][0], max(b, out[-1][1]))
                else:
                    out.append((a, b))
            if len(out) > 1 and out[0][0] == 0 and out[-1][1] >= t:   # runs over the end of the cycle
                out[-1] = (out[-1][0], t + out[0][1])
                out.pop(0)
            periods[x] = out
        return {"cycle": t, "stages": ss, "inter": ii, "periods": periods}

    def changes(self, jid, i=0, t=None):
        """What happens at each stage change of a stream, in seconds from the end of the stage before it:
        [{"stops": [(phase, when, delay)], "starts": [(phase, when, delay)],
          "links": [(stopping phase, starting phase, when it stopped, when the other may start, whether that sets its start)]}]
        t: the stream's own timeline, when it is known already."""
        s = streams(self.plan(jid))[i]
        full = None if t else self.timeline(jid)
        t = t or full and full["streams"][i]
        if not t:
            return []
        ig, C, n, out = self.intergreens(jid), t["cycle"], len(s["stages"]), []
        st = [[x for x in q if x in t["periods"]] for q in s["stages"]]
        for k, (over, il) in enumerate(t["inter"]):
            a, b, d = st[k], st[(k + 1) % n], late(s, k)
            stops = [(x, d.get(x, 0), d.get(x, 0)) for x in a if x not in b]
            starts, links = [], []
            for y in b:
                if y in a:
                    continue
                on = min([v for v in ((u - over) % C for u, _ in t["periods"][y]) if v <= il] or [il])
                starts.append((y, on, d.get(y, 0)))
                mine = []
                for x in t["periods"]:
                    ends = [] if (x, y) not in ig or x in b and x in a else [v - over for _, v in t["periods"][x]]
                    ends = [e - C * m for e in ends for m in range(3) if e - C * m <= on]      # the last time it stopped before this
                    if ends and (x in a or max(ends) + ig[x, y] > 0):
                        mine.append((x, y, max(ends), max(ends) + ig[x, y]))
                top = max([q[3] for q in mine] or [0])
                links += [(*q, q[3] == top) for q in mine]
            out.append({"stops": stops, "starts": starts, "links": links})
        return out

    def lost(self, jid, i=0, t=None):
        """Green that phases could have for nothing: {(stage change, phase): seconds it could run on for beyond what it does},
        with no other phase starting or stopping at another time and the cycle no longer."""
        s = streams(self.plan(jid))[i]
        full = None if t else self.timeline(jid)
        t = t or full and full["streams"][i]
        if not t or len(s["stages"]) < 2:
            return {}
        ph, ig, green = list(t["periods"]), self.intergreens(jid), [d for _, d in t["stages"]]
        n, out = len(green), {}
        for k, (_, il) in enumerate(t["inter"]):
            for x in s["stages"][k]:
                if x not in t["periods"] or x in s["stages"][(k + 1) % n]:
                    continue
                now = late(s, k).get(x, 0)
                for v in range(il, now, -1):
                    d = [dict(late(s, m)) for m in range(n)]
                    d[k][x] = v
                    r = self.run({**s, "late": d}, ph, ig, green)
                    if r["inter"] == t["inter"] and all(r["periods"][y] == t["periods"][y] for y in ph if y != x):
                        out[k, x] = v - now
                        break
        return out

    def misled(self, jid, i, k, x, more):
        """Lanes whose right turns wait for gaps in phase x, and stop at the same change before x would with more seconds.
        Their drivers can take their own amber to mean that the oncoming traffic is stopping too."""
        s, ph = streams(self.plan(jid))[i], self.phases(jid)
        n, d = len(s["stages"]), late(s, k)
        mine = set(ph.get(x, {"conns": ()})["conns"])
        out = []
        for o in s["stages"][k]:
            if o != x and o in ph and o not in s["stages"][(k + 1) % n] and d.get(o, 0) < d.get(x, 0) + more:
                for c in ph[o]["conns"]:
                    if mine & set(self.m.get(c)["gw"]):
                        out.append(self.m.label(self.m.get(c)["a"]))
        return sorted(set(out))

    def faults(self, jid):
        """What stops a plan from working, in words."""
        p, ph, ig = self.plan(jid), self.phases(jid), self.intergreens(jid)
        out = []
        if not ph and not any(x["sig"] for x in self.lanes.values() if x["j"] == jid):
            return []                                # no signals here, so nothing to go wrong
        if not ph:
            return ["No lane or crossing at this junction has a phase yet."]
        ss = streams(p)
        if not any(s["stages"] for s in ss):
            return ["There are no stages yet."]
        for i, s in enumerate(ss):
            mine = [x for x in ph if stream_of(p, x) == i]
            name = "Stream %d: " % (i + 1) if len(ss) > 1 else ""
            if not s["stages"]:
                out.append(name + ("it has no stages yet." if mine else "it has no phases yet."))
                continue
            for k, q in enumerate(s["stages"], 1):
                q = [x for x in q if x in mine]
                for n, a in enumerate(q):
                    for b in q[n + 1:]:
                        if (a, b) in ig or (b, a) in ig:
                            out.append(name + "Stage %d runs phases %s and %s together, and they conflict." % (k, a, b))
            for x in mine:
                if not any(x in q for q in s["stages"]):
                    out.append("Phase %s is in no stage, so it never runs." % x)
        for a, b in sorted({tuple(sorted(q)) for q in ig}):
            if stream_of(p, a) != stream_of(p, b):
                out.append("Phases %s and %s conflict but are in different streams, so nothing keeps them apart." % (a, b))
        t = self.timeline(jid)
        for x, w in t["periods"].items():
            for a, b in w:
                if b - a < min(self.minimum(jid, x, ph), t["cycle"]):
                    out.append("Phase %s runs for %d s, less than its %d s minimum." % (x, b - a, self.minimum(jid, x, ph)))
        for x, y in ig:
            if (y, x) not in ig:
                out.append("There is an intergreen from %s to %s but none back." % (x, y))
        return out

    # -- traffic
    def greens(self, t, x, C):
        """Share of each second that a lane's green is effective, and when its phases run on their own."""
        def fill(ws):
            g = [0.0] * C
            for a, b in ws:
                if b - a >= C:
                    return [1.0] * C
                for s in range(a + START, b + END):
                    g[s % C] = 1.0
            return g
        full = fill(t["periods"].get(x["l"]["ph"], []))
        arrow = fill(t["periods"].get(x["l"]["ar"], [])) if x["l"]["ar"] else [0.0] * C
        return full, arrow

    def solve(self, greens=None, only=None, base=None):
        """The whole model, or one junction with the others as they were in base. greens: {junction: seconds}."""
        greens = greens or {}
        js = [j["id"] for j in self.m.kind("junc")]
        infos = getattr(self, "_infos", None) or {j: (self.phases(j), self.intergreens(j)) for j in js}
        self._infos = infos
        T = {j: self.timeline(j, greens.get(j), infos[j]) for j in js}
        common = next((T[j]["cycle"] for j in js if T[j]), 90)
        C = {j: T[j]["cycle"] if T[j] else common for j in js}
        off = {j: self.plan(j)["off"] for j in js}
        lanes = {r: x for r, x in self.lanes.items() if only in (None, x["j"])}
        leave = {r: v for r, v in base["leave"].items() if len(v) == C[self.lanes[r]["j"]]} if base else {}
        res, ctl = {}, {}
        for r, x in lanes.items():
            n = C[x["j"]]
            if x["sig"]:
                ctl[r] = self.greens(T[x["j"]], x, n) if T[x["j"]] else ([0.0] * n, [0.0] * n)
            else:
                ctl[r] = ([1.0] * n, [0.0] * n)
        linked = any(self.lanes[c["a"]]["arm"]["dir"] == "out" for x in lanes.values() for c in x["in"])
        needs, was = {}, {}
        for r, x in lanes.items():
            pair = [x] + ([lanes[x["pair"]]] if x.get("pair") else [])
            needs[r] = {self.conns[o]["c"]["a"] for y in pair for c in y["out"] for o in c["gw"] if o in self.conns} | \
                       {c["a"] for y in pair for c in y["in"]}
        inner = any(self.lanes[c["a"]]["arm"]["dir"] == x["arm"]["dir"] for x in lanes.values() for c in x["in"])   # one stop line feeding the next
        for turn in range(12 if inner else 5 if linked else 4):
            for r, x in lanes.items():
                n = C[x["j"]]
                if x.get("feeder"):
                    continue                                    # worked out with the lane that feeds it
                seen = {k: leave.get(k) for k in needs[r]}
                if r in was and was[r] == seen:
                    continue                                    # the same traffic to deal with as last time
                was[r] = seen
                got = {}
                for y in [x] + ([lanes[x["pair"]]] if x.get("pair") else []):
                    got[y["ref"]] = self.rates(y, ctl, leave, n) if T[x["j"]] or not y["sig"] else None   # no stages, no results
                arr = self.arrivals(x, n, C, off, leave)
                if x.get("pair") and None not in got.values():
                    y = lanes[x["pair"]]
                    new = self.group(x, y, arr, self.arrivals(y, n, C, off, leave), got[r], got[y["ref"]], n, ctl)
                else:
                    new = {k: self.queue(lanes[k], self.arrivals(lanes[k], n, C, off, leave), v, n, [max(p) for p in zip(*ctl[k])])
                           for k, v in got.items()}
                for k, v in new.items():
                    leave[k] = v.pop("leave")
                    res[k] = v
        total = {}
        for j in js:
            mine = [v for r, v in res.items() if self.lanes[r]["j"] == j and v["cap"] is not None and v["q"] > 0]
            worst = max([v["x"] for v in mine] or [0.0])
            total[j] = {"worst": worst, "prc": (PRACTICAL / worst - 1) * 100 if worst else None, "cycle": C[j],
                        "delay": sum(v["delay"] for v in mine), "time": T[j],
                        "ped": {p: self.wait(w, C[j]) for p, w in (T[j]["periods"].items() if T[j] else ())
                                if infos[j][0][p]["type"] == "ped" and w}}
            walk = {w["id"]: {"q": w.get("flow", 0), "wait": total[j]["ped"][w["ph"]]} for w in self.m.kind("ped")
                    if w["j"] == j and w["ph"] in total[j]["ped"]}
            total[j]["walk"] = walk
            total[j]["walkers"] = sum(w["q"] * w["wait"] for w in walk.values()) / HOUR           # person hours an hour
            total[j]["cost"] = total[j]["delay"] + self.plan(j)["walk"] * total[j]["walkers"]
        return {"lanes": res, "junctions": total, "leave": leave}

    @staticmethod
    def wait(w, C):
        """Average seconds that people arriving evenly wait for a phase to start. w: when it is on."""
        w = sorted(w)
        gaps = [max(0, w[(k + 1) % len(w)][0] + (C if k + 1 == len(w) else 0) - b) for k, (_, b) in enumerate(w)]
        return sum(g * g for g in gaps) / (2.0 * C)

    def arrivals(self, x, n, C, off, leave):
        """PCU arriving each second: even, or the shape sent by the junction upstream."""
        flat = [x["q"] / HOUR] * n
        src = self.lanes[x["feeder"]] if x.get("feeder") else x
        if not src["in"] or not x["q"]:
            return flat
        out = [0.0] * n
        for c in src["in"]:
            up = self.lanes[c["a"]]
            prof = leave.get(c["a"])
            if not prof or C[up["j"]] != n or len(prof) != n:      # another cycle time, or not worked out yet
                return flat
            link = src["arm"]["dir"] == "in"                    # on to a stop line, so along the lanes as well
            t = self.conns[c["id"]]["drive" if link else "time"]
            k = up["share"][c["id"]]
            lag = int(round((0.8 if link else 1.0) * t)) + (off[up["j"]] - off[x["j"]])
            f = 1 / (1 + 0.35 * 0.8 * t) if link else 1.0       # platoons spread out along a link
            v = 0.0
            for s in range(-3 * n, n):
                v = f * prof[(s - lag) % n] * k + (1 - f) * v
                if s >= 0:
                    out[s] += v
        tot = sum(out)
        want = x["q"] / HOUR * n
        return [v * want / tot for v in out] if tot > 1e-9 else flat

    def rates(self, x, ctl, leave, n):
        """PCU that could leave each second. Turners giving way first wait in front of the stop line, out of
        the way; when that room is full they hold up the lane, and go in gaps or as the lights change."""
        gws = [c for c in x["out"] if c["gw"]]
        if x["s"] is None and not gws:
            return None
        full, arrow = ctl[x["ref"]]
        s = (x["s"] or 1900.0) / HOUR
        G = sum(x["share"][c["id"]] for c in gws)
        if not G:
            return [s * max(f, a) for f, a in zip(full, arrow)]
        opp = {c["id"]: [self.conns[o]["c"] for o in c["gw"] if o in self.conns] for c in gws}
        room = x["l"].get("store", STORE) if x["sig"] else 0.0
        shared = room > 0 and G < 1 - 1e-9
        reach = REACH_SHARED if shared else REACH
        if shared:                                              # past this many, they hold up the rest of the lane
            free_room = min(room, x["l"].get("free", room))
        else:
            free_room = room
        green = [max(f, a) for f, a in zip(full, arrow)]
        begin = next((t for t in range(n) if green[t] and not green[t - 1]), 0)
        out, W = [0.0] * n, 0.0
        for i in range(n):
            t = (begin + i) % n
            if not green[t]:
                continue
            each = 0.0                                          # seconds for an average turner
            free = True
            for c in gws:
                r = s
                if not arrow[t]:
                    q, busy = 0.0, False
                    for o in opp[c["id"]]:
                        ol, og, lv = self.lanes[o["a"]], ctl.get(o["a"]), leave.get(o["a"])
                        def on(e): return og[0][e % len(og[0])] or og[1][e % len(og[1])]
                        if og is None or not ol["sig"] or on(t) and on(t - reach):
                            busy = True
                            q += (lv[t % len(lv)] if lv else ol["q"] / HOUR) * ol["share"][o["id"]] * HOUR
                    if busy:
                        f0, a1 = self.m.giveway(c)
                        r, free = min(s, max(f0 - a1 * q, 0.0) / HOUR), False
                k = x["share"][c["id"]] / G
                each += k / r if r > 1e-9 else float("inf") if k else 0.0
            if free:                                            # those waiting have a start on the rest
                out[t] += s + W / 2
                W = 0.0
            else:
                r = 1 / each if i >= round(room) else 0.0       # a second for each place, to move up to it
                come = s if W + s * G <= free_room else 1 / ((1 - G) / s + G / r) if r > 1e-9 else 0.0
                if come < s and W < free_room:                       # room for part of a second's traffic
                    come = max(come, min(s, (free_room - W) / G))
                gone = min(W + come * G, r)
                W = min(W + come * G - gone, free_room)
                out[t] += come * (1 - G) + gone
            if x["sig"] and not green[(t + 1) % n]:             # those still waiting go as the lights change; in a
                stuck = 1 - min(r / s, 1.0) if shared and not free else 1.0     # shared lane, only those with no gaps to go in
                out[(t + 1) % n] += W * stuck
                W = 0.0
        return out

    def result(self, x, q, F, uniform, rnd, mmq, metres, green, leave, share=1.0):
        room = x["l"]["short"] or self.m.lane_len(x["ref"])
        other = self.lanes[x["pair"]]["l"]["short"] if x.get("pair") else 0
        return {"q": q * share, "s": x["s"], "cap": F * share, "x": q / F if F > 0 else (99.0 if q else 0.0),
                "delay": uniform + rnd * share, "each": (uniform + rnd * share) * HOUR / (q * share) if q * share else 0.0,
                "mmq": mmq, "metres": metres, "green": int(sum(green)), "leave": leave, "over": metres > room + 0.01,
                "blocks": bool(other and metres > other)}

    def random(self, q, F):
        """The random and oversaturation part of the delay, over one hour."""
        return 0.25 * (math.sqrt((q - F) ** 2 + 4 * q) + (q - F)) if q else 0.0

    def queue(self, x, arr, rate, n, green):
        """One lane over a typical cycle, then the random and oversaturation part."""
        q = x["q"]
        if rate is None:
            return {"q": q, "s": None, "cap": None, "x": 0.0, "delay": 0.0, "each": 0.0, "mmq": 0.0, "metres": 0.0,
                    "green": n, "leave": list(arr), "over": False, "blocks": False}
        begin = next((t for t in range(n) if green[t] and not green[t - 1]), 0)
        turn = [(begin + i) % n for i in range(n)]
        def run(arr, cycles):
            Q = D = 0.0
            for _ in range(cycles):
                start = Q, D
                leave, area, back = [0.0] * n, 0.0, 0.0
                for t in turn:
                    have, r = Q + arr[t], rate[t]
                    go = have if have < r else r
                    Q = have - go
                    D = D + go if Q > 1e-9 and r > 0 else 0.0
                    leave[t] = go
                    area += Q
                    if Q + D > back:
                        back = Q + D
                if (Q, D) == start:                             # every cycle from here on is the same
                    break
            return leave, area / n, back
        cap, need = sum(rate), sum(arr)
        k = min(1.0, cap / need) if need > 0 else 0.0
        leave, uniform, back = run([a * k for a in arr], 4 if k < 1 or need > 0.8 * cap else 3)
        F = cap * HOUR / n
        rnd = self.random(q, F)
        return self.result(x, q, F, uniform, rnd, back + rnd, (back + rnd) * M.PCU, green, leave)

    def group(self, x, y, ax, ay, rx, ry, n, ctl):
        """A long lane and the short lane it feeds, worked out together: both take from one queue, in order,
        so when either is full back to where they part, nobody gets past. They share one capacity and degree
        of saturation, and the queue is the longer lane's. Traffic held behind the short lane reaches the stop
        line two seconds for each PCU of its length after there is room: one for the start of the queue to
        move back to it, one for it to drive up."""
        q = x["q"] + y["q"]
        k = (x["q"] / q, y["q"] / q) if q else (0.5, 0.5)
        L = y["l"]["short"] / M.PCU
        # no later than the lane runs dry; and less one, as room made in one second is seen in the next
        lag = max(0, int(L * min([2.0] + [HOUR / z["s"] for z in (x, y) if z["s"]])) - 1)
        rate = (rx or [1e9] * n, ry or [1e9] * n)
        feed = 1 / (sum(h / (z["s"] or 1900.0) for h, z in zip(k, (x, y))) * HOUR)
        green = [[max(p) for p in zip(*ctl[z["ref"]])] for z in (x, y)]
        begin = next((t for t in range(n) if green[0][t] and not green[0][t - 1]), 0)
        turn = [(begin + i) % n for i in range(n)]
        (k0, k1), (r0, r1) = k, rate
        def run(arr, cycles):                                   # the long lane is 0 and the short one 1; written out for speed
            F = Q0 = Q1 = W0 = W1 = D0 = D1 = 0.0               # held behind; waiting in each lane; on the way up it; gone since it began to move
            road = deque([0.0] * lag)                           # let in, by when they reach the stop line
            for _ in range(cycles):
                start = F, Q0, Q1, W0, W1, D0, D1, tuple(road)
                l0, l1, a0, a1, b0, b1 = [0.0] * n, [0.0] * n, 0.0, 0.0, 0.0, 0.0
                for t in turn:
                    held = F > 1e-9 or not arr
                    F = F + arr[t] if arr else 1e9
                    m = min(F, feed) if held else F
                    if k0:
                        m = min(m, max(L - Q0 - W0, 0.0) / k0)
                    if k1:
                        m = min(m, max(L - Q1 - W1, 0.0) / k1)
                    F -= m
                    if held:
                        road.append(m)
                        up = road.popleft()
                    else:
                        road.append(0.0)
                        up = road.popleft() + m
                    W0 += (m - up) * k0
                    W1 += (m - up) * k1
                    have, r = Q0 + up * k0, r0[t]
                    g0 = have if have < r else r
                    Q0 = have - g0
                    have, s = Q1 + up * k1, r1[t]
                    g1 = have if have < s else s
                    Q1 = have - g1
                    l0[t], l1[t] = g0, g1
                    if arr:
                        w0, w1 = Q0 + F * k0, Q1 + F * k1
                        D0 = D0 + g0 if w0 > 1e-9 and r > 0 else 0.0
                        D1 = D1 + g1 if w1 > 1e-9 and s > 0 else 0.0
                        w0 += W0
                        w1 += W1
                        a0 += w0
                        a1 += w1
                        if w0 + D0 > b0:
                            b0 = w0 + D0
                        if w1 + D1 > b1:
                            b1 = w1 + D1
                if (F, Q0, Q1, W0, W1, D0, D1, tuple(road)) == start:     # every cycle from here on is the same
                    break
            return (l0, l1), [a0 / n, a1 / n], [b0, b1]
        cap = sum(sum(v) for v in run(None, 5)[0])
        both = [a + b for a, b in zip(ax, ay)]
        need = sum(both)
        h = min(1.0, cap / need) if need > 0 else 0.0
        leave, uniform, back = run([a * h for a in both], 6 if need > 0.8 * cap else 4)
        F = cap * HOUR / n
        rnd = self.random(q, F)
        mmq = max(back) + rnd
        far = (mmq, min(back[1] + rnd * k[1], L))
        return {z["ref"]: self.result(z, q, F, uniform[i], rnd, mmq, far[i] * M.PCU, green[i], leave[i], k[i])
                for i, z in enumerate((x, y))}

    # -- finding good timings
    def least(self, jid, i=0):
        """The shortest green for each stage of a stream."""
        ph, s = self.phases_in(jid, i), streams(self.plan(jid))[i]
        st, out = s["stages"], []
        for k, q in enumerate(st):
            alone = [p for p in q if p in ph and (len(st) == 1 or (p not in st[k - 1] and p not in st[(k + 1) % len(st)]))]
            out.append(max([self.minimum(jid, p, ph) - late(s, k).get(p, 0) for p in alone] + [1]))
        return out

    def alone(self, jid, i, green):
        """One stream round its own cycle, whatever the others need."""
        return self.run(streams(self.plan(jid))[i], list(self.phases_in(jid, i)), self.intergreens(jid), green)

    def spread(self, jid, cycle, green=None, i=0):
        """Stage greens that add up to a cycle, in proportion to green, none below its least."""
        low = self.least(jid, i)
        t = self.alone(jid, i, low)
        room = cycle - sum(i for _, i in t["inter"]) - sum(low)
        if room < 0:
            return low
        extra = [max(g - l, 0) for g, l in zip(green or [l + 1 for l in low], low)]
        tot = sum(extra)
        extra = [room * e / tot for e in extra] if tot else [room / len(low)] * len(low)
        out = [l + int(e) for l, e in zip(low, extra)]
        for k in sorted(range(len(out)), key=lambda k: -(extra[k] - int(extra[k])))[:cycle - sum(i for _, i in t["inter"]) - sum(out)]:
            out[k] += 1
        return out

    def optimise(self, jid, cycle, best="prc", base=None, green=None, i=0, others=None):
        """(greens, results) for one stream: seconds moved between stages while it helps.
        best "prc": the lowest top degree of saturation. "delay": the least total delay, with walkers if they count.
        cycle is the stream's own; others: {stream: greens} of the rest."""
        base = base or self.solve()
        low = self.least(jid, i)
        ph = self.phases_in(jid, i)
        need = {p: self.minimum(jid, p, ph) for p in ph}
        many = len(streams(self.plan(jid))) > 1
        mine = {r for p in ph.values() for r in p["lanes"]}
        seen = {}
        def score(g):
            k = tuple(g)
            if k not in seen:
                r = self.solve({jid: {**(others or {}), i: list(g)}}, jid, base)
                t = r["junctions"][jid]
                short = sum(max(0, need[p] - (b - a)) for p in need for a, b in t["time"]["periods"][p])
                worst = max([r["lanes"][x]["x"] for x in mine if r["lanes"][x]["q"] > 0 and r["lanes"][x]["cap"] is not None] or [0.0]) if many else t["worst"]
                seen[k] = (short, worst if best == "prc" else t["cost"], t["cost"])
            return seen[k]
        g = self.spread(jid, cycle, green, i)
        top = score(g)
        step = max(1, cycle // 10)
        while step:
            moved = False
            for a in range(len(g)):
                for b in range(len(g)):
                    if a == b or g[a] - step < low[a]:
                        continue
                    h = list(g)
                    h[a] -= step
                    h[b] += step
                    s = score(h)
                    if s < (top[0], top[1] - 1e-6, top[2]) if s[0] == top[0] else s < top:
                        g, top, moved = h, s, True
            if not moved:
                step //= 2
        return g, top

    def tune(self, jid, cycle, best="prc", base=None, greens=None):
        """([greens of each stream], results) for the whole junction, at its cycle time."""
        ss = streams(self.plan(jid))
        greens = greens or [None] * len(ss)
        if len(ss) == 1:
            g, top = self.optimise(jid, cycle, best, base, greens[0])
            return [g], top
        base = base or self.solve()
        own = [cycle // 2 if s.get("twice") else cycle for s in ss]
        now = {i: self.spread(jid, own[i], greens[i], i) for i, s in enumerate(ss) if s["stages"]}
        short = 0
        for i in now:
            now[i], top = self.optimise(jid, own[i], best, base, now[i], i, now)
            short += top[0]
        t = self.solve({jid: now}, jid, base)["junctions"][jid]
        return [now.get(i, []) for i in range(len(ss))], (short, t["worst"] if best == "prc" else t["cost"], t["cost"])

    def shortest(self, jid):
        """The shortest cycle that fits every stream."""
        out = 0
        for i, s in enumerate(streams(self.plan(jid))):
            if s["stages"]:
                low = self.least(jid, i)
                out = max(out, (2 if s.get("twice") else 1) * (sum(low) + sum(v for _, v in self.alone(jid, i, low)["inter"])))
        return out + (out % 2 if any(s.get("twice") for s in streams(self.plan(jid))) else 0)

    def fit(self, jid, i=0):
        """After stream i has changed: bring every stream to the same cycle time, or half of it."""
        ss = streams(self.plan(jid))
        if len(ss) < 2:
            return
        k = [2 if s.get("twice") else 1 for s in ss]
        C = self.shortest(jid)
        if ss[i]["stages"]:
            C = max(C, self.alone(jid, i, ss[i]["green"])["cycle"] * k[i])
        C += C % 2 if 2 in k else 0
        for n, s in enumerate(ss):
            if s["stages"] and self.alone(jid, n, s["green"])["cycle"] != C // k[n]:
                s["green"] = self.spread(jid, C // k[n], s["green"], n)


    # -- every junction at one cycle time
    def timed(self): return [j["id"] for j in self.m.kind("junc") if any(s["stages"] for s in streams(self.plan(j["id"])))]

    def common(self, cycle=0):
        """The nearest cycle time to this one that every junction can run."""
        js = self.timed()
        C = max([int(cycle)] + [self.shortest(j) for j in js])
        return C + (C % 2 if any(s.get("twice") for j in js for s in streams(self.plan(j))) else 0)

    def stretch(self, jid, C):
        """Bring one junction to a cycle time, its greens in the proportions they have."""
        for i, s in enumerate(streams(self.plan(jid))):
            if s["stages"]:
                own = C // 2 if s.get("twice") else C
                s["green"] = self.spread(jid, own, s["green"], i)
                for _ in range(5):                               # an intergreen can depend on the greens beside it
                    d = own - self.alone(jid, i, s["green"])["cycle"]
                    if not d:
                        break
                    s["green"][-1] = max(s["green"][-1] + d, 1)
        self.plan(jid)["off"] %= C

    def level(self, lead=None, cycle=None):
        """Bring every junction to one cycle time: the one given, or the lead junction's, or the one most of them have."""
        js = self.timed()
        if not js:
            return 0
        now = {j: self.timeline(j)["cycle"] for j in js}
        C = self.common(cycle or now.get(lead) or max(now.values(), key=lambda c: (list(now.values()).count(c), c)))
        for j in js:
            if now[j] != C:
                self.stretch(j, C)
                self.m.touch(j, False)
        return C

    def keep(self): return {j: ([list(s["green"]) for s in streams(self.plan(j))], self.plan(j)["off"]) for j in self.timed()}

    def put(self, kept):
        """Go back to the greens and offsets that keep() gave."""
        for j, (greens, off) in kept.items():
            self.plan(j)["off"] = off
            for s, g in zip(streams(self.plan(j)), greens):
                s["green"] = list(g)

    def coordinate(self, best="delay", cycle=None, quick=False):
        """Share out the greens and set the offsets of every junction together, at one cycle time. best "delay": the least total
        delay; "prc": the most spare capacity at the junction with least. quick: greens only, for comparing cycle times."""
        js, C = self.timed(), self.level(cycle=cycle)
        def score():
            r = self.solve()["junctions"]
            cost = sum(r[j]["cost"] for j in js)
            return (max([r[j]["worst"] for j in js] or [0]), cost) if best == "prc" else (cost,)
        top, kept = score(), self.keep()
        for _ in range(1 if quick else 3):
            for j in js:
                got, _ = self.tune(j, C, best, self.solve(), [s["green"] for s in streams(self.plan(j))])
                for s, g in zip(streams(self.plan(j)), got):
                    if s["stages"]:
                        s["green"] = g
            for j in () if quick else js[1:]:                    # the first junction is what the others are set from
                p = self.plan(j)
                def total(o):
                    p["off"] = o % C
                    return sum(x["cost"] for x in self.solve()["junctions"].values())
                at = p["off"]
                least, step = total(at), max(1, C // 10)
                for o in range(0, C, step):
                    v = total(o)
                    if v < least - 1e-9:
                        least, at = v, o
                while step > 1:                                  # then closer and closer round the best of those
                    step = (step + 1) // 2
                    for o in (at - step, at + step):
                        v = total(o)
                        if v < least - 1e-9:
                            least, at = v, o % C
                p["off"] = at
            now = score()
            if now >= top:
                break
            little, top, kept = now[-1] > 0.995 * top[-1] and now[0] > 0.995 * top[0], now, self.keep()
            if little:
                break
        self.put(kept)
        for j in js:
            self.m.touch(j, False)
        return top


# ---- small pictures of a junction ---------------------------------------------
def mine(net, jid, used=False):
    """used: only the movements that have phases, and their arms, if any have. The connectors that leave the junction's own stop lines, and the arms its pictures show: its own, but not those that only
    join lanes, nor exits that only take traffic from another junction, as round a signalled roundabout."""
    m = net.m
    own = [a for a in m.kind("arm") if a["j"] == jid and not a.get("join")]
    lines = {a["id"] for a in own if a["dir"] == "in"}
    go = [x["c"] for x in net.conns.values() if x["c"]["a"].split(".")[0] in lines]
    fed = {c["b"].split(".")[0] for c in go}
    lit = [c for c in go if m.lane(c["a"])[1]["ph"]] if used else []
    if lit:
        arms = {r.split(".")[0] for c in lit for r in (c["a"], c["b"])}
        return lit, [a for a in own if a["id"] in arms and (a["dir"] == "out" or any(c["a"].startswith(a["id"] + ".") for c in lit))]
    return go, [a for a in own if a["dir"] == "in" or a["id"] in fed or not m.conns(to=a["id"])]


def view(net, jid, used=False):
    """The part of the drawing round a junction's stop lines, with the whole of every movement from them. used: as in mine()."""
    m, pts = net.m, []
    go, arms = mine(net, jid, used)
    for a in arms:
        ax = M.clean(a["pts"])
        pts += [M.at(M.offset(ax, o * m.side(a)), s * m.S)[0] for o in (m.band(a, 0)[0], m.band(a, len(a["lanes"]) - 1)[1]) for s in (0, 9)]
    for c in go:
        pts += track(net, c["id"])
    for w in m.kind("ped"):
        if w["j"] == jid and (w["ph"] or not used):
            pts += [tuple(p) for p in w["pts"]]
    pts = pts or [tuple(m.get(jid)["pos"])]
    pad = 2.5 * m.S
    return min(p[0] for p in pts) - pad, min(p[1] for p in pts) - pad, max(p[0] for p in pts) + pad, max(p[1] for p in pts) + pad


def outlines(net, jid, used=False):
    """The lanes in a junction's pictures: 10 m of each of its own, and of those its traffic goes on to."""
    m, (go, arms) = net.m, mine(net, jid, used)
    own = {a["id"] for a in arms}
    on = sorted({c["b"].split(".")[0] for c in go} - own)
    return [e for a in arms for e in stubs(m, a)] + [e for i in on for e in stubs(m, m.get(i), m.get(i)["dir"] == "in")]


def stubs(m, a, outer=False):
    """The outline of the first 10 m of each lane of an arm; outer: of the last 10 m, where traffic comes into it."""
    ax, out = M.clean(a["pts"]), []
    L = M.length(ax)
    for i, l in enumerate(a["lanes"]):
        s0, s1 = (max(L - 10 * m.S, 0), L) if outer else (l["back"] * m.S, (l["back"] + 10) * m.S)
        if outer and l["short"]:
            continue
        e = [M.offset(M.cut(ax, s0, s1), o * m.side(a)) for o in m.band(a, i)]
        out.append(e[0] + e[1][::-1])
    return out


def track(net, cid):
    """A connector's path with a little of the lanes at each end."""
    m, x = net.m, net.conns[cid]
    p, u = m.lane_end(x["c"]["a"], True)
    return [M.add(p, u, -6 * m.S)] + x["path"] + [M.add(x["path"][-1], m.lane_end(x["c"]["b"], False)[1], 3 * m.S)]


# ---- results on the drawing, to scale ---------------------------------------
LAYER = "MS_Model_Results"


def colour(x): return (60, 190, 80) if x < 0.8 else (255, 176, 0) if x <= PRACTICAL else (229, 60, 50)


def shapes(net, res):
    """Queues drawn at their real length on the lanes, with each lane's degree of saturation."""
    m, out = net.m, []
    S = m.S
    for r, v in res["lanes"].items():
        if v["cap"] is None or not v["q"]:
            continue
        tag = "RES." + r
        arm, l, i = m.lane(r)
        axis, sd = M.clean(arm["pts"]), m.side(arm)
        a, b = m.band(arm, i)
        o, s0 = (a + b) / 2, l["back"] * S
        L = M.length(axis)
        s1 = min(s0 + v["metres"] * S, L)
        rgb = colour(v["x"])
        if s1 - s0 > 0.1 * S:
            part = M.offset(M.cut(axis, s0, s1), (o + 0.3 * l["w"]) * sd)
            out.append(M.line(LAYER, tag, part, rgb, 0.22 * l["w"] * S))
            e, u = M.at(part, M.length(part))
            n = M.left(u)
            out.append(M.line(LAYER, tag, [M.add(e, n, -0.14 * l["w"] * S), M.add(e, n, 0.14 * l["w"] * S)], rgb, 0.3 * S))
        p, u = M.at(axis, s0 + min(17.0 * S * max(1.0, l["w"] / 3.65), max((L - s0) * 0.6, 1)))
        rot = M.upright(math.atan2(u[1], u[0]))
        t = "over" if v["x"] > 9 else "%.0f%%  %.0f m" % (100 * v["x"], v["metres"])
        out.append(M.text(LAYER, tag, M.add(p, M.left(u), (o - 0.12 * l["w"]) * sd), 0.26 * l["w"] * S, rot, t, (150, 20, 20) if v["x"] > PRACTICAL else M.DARK))
    for j in m.kind("junc"):
        t = res["junctions"][j["id"]]
        if t["prc"] is None:
            continue
        tag = "RES." + j["id"]
        g = growth(m)
        s = dict(PERIODS)[period(m)] + (" x%g" % round(g, 3) if g != 1 else "") + "   PRC %+.0f%%   delay %.1f pcuHr   cycle %d s" % (t["prc"], t["delay"], t["cycle"])
        w = 0.68 * len(s) + 2
        p = M.add(tuple(j["pos"]), (0, -2.6 * S))
        box = [p, M.add(p, (w * S, 0)), M.add(p, (w * S, 2.4 * S)), M.add(p, (0, 2.4 * S))]
        out += [M.line(LAYER, tag, box, colour(t["worst"]), 0.15 * S, closed=True), M.fill(LAYER, tag, box, (245, 247, 250), 0.9),
                M.text(LAYER, tag, M.add(p, (w / 2 * S, 1.2 * S)), 1.1 * S, 0.0, s, M.DARK)]
    return out


def drawn(m):
    """What to add to the drawing: nothing unless a junction's results are switched on."""
    on = {j["id"] for j in m.kind("junc") if j.get("sig", {}).get("show") and j["sig"].get("stages")}
    if not on:
        return []
    net = Net(m)
    return [s for s in shapes(net, net.solve()) if s["tag"][4:] in on or (net.lanes.get(s["tag"][4:]) or {}).get("j") in on]
