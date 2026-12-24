"""Traffic driving through one junction, for the Animate window: arrivals, queues, signals and gaps.

An illustration beside the calculation in signals.py, not a second one: arrivals are random, so its queues and
delays differ from the report's. It is run as a process of its own (see run()) so that the window stays free.

Each car follows the one in front: it is where that one was a moment ago, a car's length back. The moment is set
for each lane so that a queue leaves at the lane's saturation flow. Distances are metres along a car's route from
its stop line, negative before it. Cars that give way wait in the junction for a gap in the traffic they cross.
People are added afterwards, when it is known where every vehicle will be: they step out on their green, or in a gap
where a crossing has no signals, and never in front of a vehicle.

A junction's settings for it are kept in its item as "anim":
  mix    {"van": 10, "bus": 2, "hgv": 5} percent of the vehicles; the rest are cars. Flows stay in PCU.
  ramp   [60, 10] start at 60% of the flows and build up evenly to all of them over 10 minutes
  layers ["KERBS"] layers of the drawing shown with it
  every  {"D": 3} the stage that lets crossing phase D run comes up in one cycle out of 3
"""
import bisect
import json
import math
import os
import random
import subprocess
import sys

import model as M
import signals as G

DT, KEEP = 0.25, 2                 # seconds in a step, and steps between the positions that are kept
BRAKE, SIDE = 2.5, 2.2            # m/s2: stopping, and sideways in a bend
HARD = 4.5                         # the hardest a car brakes, unless it would touch the one in front
KINDS = {"car": (4.4, 1.8, 1.0, 2.3), "van": (5.6, 2.0, 1.0, 2.0),           # length and width in metres, PCU,
         "bus": (12.0, 2.55, 2.0, 1.4), "hgv": (16.5, 2.55, 2.3, 1.2)}        # and m/s2 when moving off
ACC = KINDS["car"][3]
SPARE = M.PCU - KINDS["car"][0]    # metres between vehicles in a queue
NEAR = 100.0                       # cars start at least this far back
FAR = 250.0                        # and no further than this
WALK, FEW = 1.3, 60                # m/s that people walk; people an hour on a crossing with no flow typed in
COLUMN, ROW, ASIDE = 0.6, 0.7, 4.0  # metres between people side by side and one behind another, and that they are seen for off the road
AMBER, CLEAR = 3, 1.0              # seconds of amber; metres to spare past a point where paths cross


class Route:
    """One movement: the lane it arrives in, its connector and the lane it leaves by."""

    def __init__(self, net, cid):
        m, x = net.m, net.conns[cid]
        S, c = m.S, x["c"]
        self.id, self.ref, self.exit = cid, c["a"], c["b"]
        lane = net.lanes[self.ref]
        arm, l, i = m.lane(self.ref)
        self.feed = lane.get("feeder") or self.ref
        mid = lambda i: M.offset(M.clean(arm["pts"]), sum(m.band(arm, i)) / 2 * m.side(arm))
        way = mid(i)
        L = M.length(way)
        if lane.get("feeder"):                                   # along the long lane, then across into the short one
            f = mid(i + l["feed"])
            s1 = min((l["back"] + l["short"]) * S, L * 0.98)
            s2 = min(s1 + 5 * l["w"] * S, M.length(f) * 0.99)
            way = M.cut(way, l["back"] * S, s1) + M.cut(f, s2, M.length(f))
        else:
            way = M.cut(way, l["back"] * S, L)
        self.join = -(l["short"] + 4.0) if lane.get("feeder") else 0.0      # the lanes are one before this
        way = M.clean(way[::-1])
        self.before = M.length(way) / S
        barm, _, bi = m.lane(c["b"])
        out = M.offset(M.clean(barm["pts"]), sum(m.band(barm, bi)) / 2 * m.side(barm))
        if barm["dir"] == "in":
            out = out[::-1]
        self.path = x["path"]
        self.len = M.length(self.path) / S
        self.pts = M.clean(way + self.path + out)
        self.after = self.len + max(min(M.length(out) / S, FAR), 25.0)
        self.start = -min(max(self.before, NEAR), FAR)
        r = m.path(c)[1]
        self.fast = M.SPEED * 0.44704
        self.slow = min(self.fast, max(math.sqrt(SIDE * r), 3.0)) if r else self.fast
        self.sig, self.gives = lane["sig"], [o for o in c["gw"] if o in net.conns]
        self.wait, self.room, self.free = 0.0, 0, 0
        self.q = c["flow"] * m.grow()

    def limit(self, x):
        """The speed a car would like at x: slower round the bend, braking in time for it."""
        if self.slow >= self.fast or x >= self.len:
            return self.fast
        return self.slow if x >= 0 else min(self.fast, math.sqrt(self.slow ** 2 - 2 * 1.8 * x))


class Car:
    """A vehicle of any kind."""
    __slots__ = ("kind", "len", "space", "pcu", "acc", "n", "r", "x", "v", "past", "go", "held", "aside", "late", "born", "first", "kept", "stopped")

    def __init__(self, n, r, x, v, born, kind="car"):
        self.kind, (self.len, _, self.pcu, self.acc) = kind, KINDS[kind]
        self.space = self.len + SPARE                            # what it takes up in a queue
        self.n, self.r, self.x, self.v, self.born = n, r, x, v, born
        self.past, self.kept, self.first = [x], [], v
        self.go = not r.gives                                    # free to cross the traffic it gives way to
        self.held = self.aside = self.stopped = False            # waiting for a gap; out of the others' way; stuck behind one
        self.late = 0.0

    def ago(self, k):
        """Where it was k steps ago (k need not be whole)."""
        i = len(self.past) - 1 - k
        if i <= 0:
            return self.past[0] + i * DT * self.first                # before it was there: as if it had been driving
        a = int(i)
        return self.past[a] + (i - a) * (self.past[min(a + 1, len(self.past) - 1)] - self.past[a])


def reach(d, v, top, acc=ACC):
    """Seconds to cover d metres from speed v, speeding up to top."""
    if d <= 0:
        return 0.0
    run = (top * top - v * v) / (2 * acc)
    if run >= d:
        return (math.sqrt(v * v + 2 * acc * d) - v) / acc
    return (top - v) / acc + (d - max(run, 0.0)) / top if v < top else d / v


class Sim:
    def __init__(self, m, jid, minutes=15, seed=1, flows=None, anim=None):
        """flows: {connector: PCU/hr} to use in place of the model's own; anim: the same for the junction's settings."""
        net = self.net = G.Net(m)
        self.m, self.jid, self.T, self.seed = m, jid, int(minutes * 60), seed
        plan = net.timeline(jid)
        sig = any(x["sig"] for x in net.lanes.values() if x["j"] == jid)
        if sig and not plan:
            raise ValueError("There are no stages yet. Open Signals and press Suggest.")
        anim = anim if anim is not None else m.get(jid).get("anim", {})
        self.mix, self.every = anim.get("mix", {}), anim.get("every", {})
        self.low, self.rise = anim.get("ramp") or (100, 0)
        base = plan["cycle"] if plan else 60
        self.warm = min(3 * base, 360)                           # so that the queues are there when it starts
        if plan:
            plan = skipping(net, jid, plan, self.every, -(-(self.warm + self.T) // base) + 1)
        self.C, self.periods, self.stages = (plan["cycle"], plan["periods"], plan["shown"]) if plan else (base, {}, [])
        self.base = base
        self.routes = {i: Route(net, i) for i, x in net.conns.items() if net.lanes[x["c"]["a"]]["j"] == jid and net.lanes[x["c"]["a"]]["arm"]["dir"] == "in"}
        R = self.routes
        for i, q in (flows or {}).items():
            R[i].q = q
        if not any(r.q for r in R.values()):
            raise ValueError("There is no traffic to show. Press Flows and type some in.")
        for r in R.values():
            r.gives = [o for o in r.gives if o in R]
        self.lanes = sorted({r.ref for r in R.values()})
        self.on = {ref: self.lights(ref) for ref in self.lanes}
        self.meet = {}                                           # (a, b): how far along a, and along b, their paths cross
        for a in R.values():
            for b in R.values():
                if a is b or a.ref.split(".")[0] == b.ref.split(".")[0]:
                    continue
                k = G.crossings(a.path, b.path)
                if k:
                    self.meet[a.id, b.id] = (k[0][1] / m.S, k[0][2] / m.S)
                elif a.exit == b.exit:
                    self.meet[a.id, b.id] = (a.len, b.len)
        self.cross = {i: [(R[b], *v) for (a, b), v in self.meet.items() if a == i] for i in R}
        self.gap, self.lag, self.react = {}, {}, {}
        for r in R.values():
            l = net.lanes[r.ref]["l"]
            if r.gives:
                f0, a1 = m.giveway(net.conns[r.id]["c"])
                tf = 3600.0 / f0                                 # the gap and follow-on times that give the same line
                self.gap[r.id] = (tf * (a1 + 0.5) - 0.5, tf)     # less the time a car takes to pass by
                at = [min(self.beside(r, R[o]), self.meet[r.id, o][0]) for o in r.gives if (r.id, o) in self.meet]
                if r.sig and at:
                    r.wait = max(min(at) - 0.5, 0.0)
                    r.room = min(int(round(l.get("store", G.STORE))), int(r.wait / M.PCU + 0.8) or 1)
                    r.free = min(r.room, int(round(l.get("free", l.get("store", G.STORE)))))
        for ref in self.lanes:
            rs = [r for r in R.values() if r.ref == ref]
            tot = sum(r.q for r in rs)
            w = [(r, r.q / tot if tot else 1.0 / len(rs)) for r in rs]
            h = 3600.0 / (net.lanes[ref]["s"] or 1900.0)
            v = 1 / sum(k / r.slow for r, k in w)
            if h - M.PCU / v < 0.5:                              # the bend would hold them below the saturation flow
                v = M.PCU / max(h - 0.5, 0.1)
                for r in rs:
                    r.slow = min(max(r.slow, v), r.fast)
            # behind each kind of vehicle: its PCU at the saturation flow, less the time to cover its own length
            self.lag[ref] = {k: max(h * pcu - (long + SPARE) / v, DT) / DT for k, (long, _, pcu, _) in KINDS.items()}
            self.react[ref] = min(max(G.START + h / 2 - v / (2 * ACC), 0.0), 2.0)
        rnd = random.Random(seed)
        share = {k: self.mix.get(k, 0) for k in ("van", "bus", "hgv")}
        share["car"] = max(100 - sum(share.values()), 0)
        whole = sum(share.values())
        each = sum(n * KINDS[k][2] for k, n in share.items()) / whole      # PCU in an average vehicle
        self.come = []
        for r in R.values():                                     # exactly the hour's share of the flow, at random times
            for a, b in ((-self.warm, 0), (0, self.T)):
                q = r.q / each * self.level_sum(a, b) / G.HOUR
                n = int(q) + (rnd.random() < q - int(q))
                self.come += [(self.moment(a, b, rnd.random()), r.id) for _ in range(n)]
        self.come.sort()
        deck, kinds = [], []                                     # dealt like cards, so that the shares come out right
        for _ in self.come:
            if not deck:
                deck = [k for k, n in share.items() for _ in range(int(round(100 * n / whole)))]
                rnd.shuffle(deck)
            kinds.append(deck.pop())
        self.come = [(t, i, k) for (t, i), k in zip(self.come, kinds)]

    # -- traffic that builds up
    def level(self, t):
        """The share of the full flows arriving at t."""
        return 1.0 if not self.rise or t >= self.rise * 60 else (self.low + (100 - self.low) * max(t, 0) / (self.rise * 60)) / 100.0

    def level_sum(self, a, b):
        """level() added up from a to b, in seconds of full flow."""
        end = self.rise * 60
        k = [a] + [x for x in (0, end) if a < x < b] + [b]
        return sum((y - x) * self.level((x + y) / 2.0) for x, y in zip(k, k[1:]))

    def moment(self, a, b, p):
        """When a share p of the traffic between a and b has arrived."""
        want, lo, hi = p * self.level_sum(a, b), a, b
        if not self.rise or b <= 0 or a >= self.rise * 60:
            return a + p * (b - a)
        for _ in range(24):
            mid = (lo + hi) / 2.0
            lo, hi = (mid, hi) if self.level_sum(a, mid) < want else (lo, mid)
        return lo

    def beside(self, a, b):
        """How far along a its cars would first be in the way of those on b."""
        S, n = self.m.S, int(a.len * 2)
        for i in range(n + 1):
            p = M.at(a.path, i * a.len / n * S)[0]
            for u, v in zip(b.path, b.path[1:]):
                w = M.sub(v, u)
                k = min(max(M.dot(M.sub(p, u), w) / max(M.dot(w, w), 1e-12), 0.0), 1.0)
                if M.dist(p, M.add(u, w, k)) < (KINDS["car"][1] + 0.4) * S:
                    return i * a.len / n
        return a.len

    def lights(self, ref):
        """When a lane may go: [(start, end)] in the cycle, or None without signals."""
        if not self.net.lanes[ref]["sig"]:
            return None
        l = self.net.lanes[ref]["l"]
        return self.periods.get(l["ph"], []) + (self.periods.get(l["ar"], []) if l["ar"] else [])

    def light(self, ref, t):
        """(state, seconds in it): G, A or R."""
        ws = self.on[ref]
        if ws is None:
            return "G", 1e9
        ended = None
        for a, b in ws:
            if b - a >= self.C:
                return "G", 1e9
            k = (t - a) % self.C
            if k < b - a:
                return "G", k
            if k - (b - a) < AMBER:
                ended = k - (b - a)
        return ("R", 0.0) if ended is None else ("A", ended)

    # -- one step ----------------------------------------------------------------
    def leader(self, c, line):
        """The nearest car in front, in the same lane, that this one cannot pass. line: the cars of its lane in order."""
        r, best = c.r, None
        for o in line:
            q = o.r
            if o.x < c.x or o is c or best and o.x >= best.x:
                continue
            if q is r or (not o.aside and (o.held or o.x - o.space < 1.5) if q.ref == r.ref else
                          c.x < max(r.join, q.join) and o.x - o.space < min(r.join, q.join) + 1):   # both still in the long lane
                best = o
        return best

    def gap_ok(self, c, t):
        """Whether a waiting car may cross now."""
        r = c.r
        need, follow = self.gap[r.id]
        need += (c.len - KINDS["car"][0]) / 5.0                   # a long one takes longer to get across
        follow *= c.pcu
        busy = False
        for o in r.gives:
            if (r.id, o) not in self.meet:
                continue
            mine, at = self.meet[r.id, o]
            q = self.routes[o]
            state = self.light(q.ref, t)
            busy = busy or state[0] == "G"
            for v in self.moving[o]:
                if v.x - v.len > at + CLEAR or v.stopped or not v.go:
                    continue
                if v.x < 0 and (state[0] == "R" or state[0] == "A" and -v.x > v.v * (AMBER - state[1])):
                    continue
                if reach(at + CLEAR + v.len - v.x, v.v, q.slow, v.acc) < reach(mine - c.x, c.v, r.slow, c.acc) - 0.3:
                    continue                                     # past before this one gets there
                if reach(at - v.x, v.v, q.fast, v.acc) < need:
                    return False
        return not busy or t - self.went.get(r.id, -99) >= follow

    def blocked(self, c):
        """Whether a car still crossing in front would be in the way when this one got there."""
        r = c.r
        for q, mine, at in self.cross[r.id]:
            for v in self.moving[q.id]:
                if v.x <= 0 or not v.go or v.x - v.len > at + CLEAR:
                    continue
                if q.id in r.gives:
                    continue                                     # looked at already, for a gap
                if reach(at + CLEAR + v.len - v.x, v.v, q.slow, v.acc) > reach(mine - c.x, c.v, r.slow, c.acc) - 0.5:
                    return True
        return False

    def step(self, t):
        new = []
        merge = {}
        for c in self.cars:
            if c.x > c.r.len - 7 and c.go:
                merge.setdefault(c.r.exit, []).append((c.x - c.r.len, c))
        for feed, line in self.lines.items():
            waiting = {}
            for c in line:
                r = c.r
                state, since = self.light(r.ref, t)
                room = r.limit(c.x)
                v = min(c.v + c.acc * DT, room)
                stop = None
                c.held = c.aside = False
                if c.x < 0:
                    if (state == "R" or state == "A" and -c.x > max(c.v, 0.1) * (AMBER - since)) and c.v * c.v < -c.x * 2 * HARD:
                        stop = 0.0
                    elif state == "G" and since < self.react[r.ref] and c.v < 0.5:
                        stop = c.x                               # not moved off yet
                    elif -30 < c.x < -c.v * c.v / 9 and self.blocked(c):       # while it can still stop
                        stop = 0.0
                if not c.go:
                    k, back = waiting.get(r.id, (0, 0.0))        # PCU waiting in front of it, and the metres they take
                    first = k == 0
                    waiting[r.id] = k + c.pcu, back + c.space
                    if stop is None and first and c.x > r.wait - 6 - 1.5 * c.v and self.gap_ok(c, t):
                        c.go, self.went[r.id] = True, t
                        waiting[r.id] = 0, 0.0
                    else:
                        p = r.wait if r.sig and k < r.room else 0.0
                        stop = p if stop is None else min(p, stop)
                        c.held = c.x > stop - 8 and state != "R" or c.x > 0
                        c.aside = k < r.free and c.x > max(min(3.0, r.wait - back - 1.0), 0.0) and (c.kind == "car" or c.x - c.len > -3.5)
                if stop is not None:
                    d = max(stop - 0.3 - c.x - c.v * DT / 2, 0.0)
                    v = min(v, max(min(math.sqrt(2 * BRAKE * d), d / DT), c.v - HARD * DT))
                x = c.x + v * DT
                o = self.leader(c, line) if c.x < r.len else None
                lag = self.lag[r.ref]
                if o:
                    gap = max(o.x - o.space - c.x - c.v * DT, 0.0)            # braking in time for one that is slower
                    x = min(x, o.ago(lag[o.kind] - 1) - o.space, c.x + DT * math.sqrt(o.v * o.v + 2 * BRAKE * gap))
                c.stopped = c.held or bool(o and o.stopped and c.v < 1.0)
                far = o.x - o.space + 0.5 if o else 1e9
                z = c.x - r.len
                if z > -7 and c.go:                                       # joining the others in the lane it leaves by
                    for y, o in merge.get(r.exit, ()):
                        if o is not c and (y, o.n) > (z, c.n) and o.r is not r:
                            x = min(x, o.ago(lag[o.kind] - 1) - o.r.len + r.len - o.space)
                x = max(x, min(c.x + max(c.v - HARD * DT, 0.0) * DT, far))
                new.append((c, max(x, c.x), room))
        for c, x, room in new:
            c.v = (x - c.x) / DT
            c.late += DT * max(1 - c.v / room, 0.0)
            r = c.r
            if t >= 0 and c.x < r.wait + 0.01 <= x:              # a turner has gone when it leaves its waiting place
                self.passed[r.ref].append(round(t + DT, 2))
            if t >= 0 and c.x < r.len <= x:
                self.delays.append(c.late)
            c.x = x
            c.past.append(x)
            if len(c.past) > 48:
                del c.past[:16]

    # -- people
    def busy(self, a, b, shown):
        """When vehicles are on a crossing from a to b: [(from, to, metres along it)], in order."""
        S, out, L = self.m.S, [], M.dist(a, b)
        u = M.unit(M.sub(b, a))
        for r in self.routes.values():
            hits, at = [], 0.0
            for p, q in zip(r.pts, r.pts[1:]):
                d, v = M.dist(p, q), M.sub(q, p)
                z = M.cross(v, u)
                if abs(z) > 1e-9 * max(d, 1e-9):
                    k, y = M.cross(M.sub(a, p), u) / z, M.cross(M.sub(a, p), v) / z
                    if 0 <= k < 1 and 0 <= y <= L:
                        hits.append(((at + k * d) / S - r.before, y / S))
                at += d
            for x, y in hits:
                for c in shown:
                    if c.r is r and c.kept[-1] > x - 2.5 and c.kept[0] < x + 2 + c.len:
                        i, j = bisect.bisect_left(c.kept, x - 2.5), bisect.bisect_right(c.kept, x + 2 + c.len)
                        out.append((c.born + (i - 1) * DT * KEEP, c.born + j * DT * KEEP, y))
        return sorted(out)

    def people(self, shown, seed):
        """Who walks over each crossing: ({crossing: about it}, [[crossing, number, when they come, when they step onto the
        road, [[from when, metres they stand back from it, metres to the left of its middle]], whether they start from its far end]])."""
        S, about, out, rnd = self.m.S, {}, [], random.Random(seed * 1000 + 7)      # its own numbers: the traffic stays as it was
        for w in self.m.kind("ped"):
            a, b = (tuple(p) for p in w["pts"])
            L = M.dist(a, b) / S
            if w["j"] != self.jid or L < 1:
                continue
            q = w.get("flow", 0) or FEW
            about[w["id"]] = {"pts": [a, b], "flow": q, "typed": bool(w.get("flow", 0))}
            green = self.periods.get(w["ph"], []) if w["ph"] and self.periods else None
            busy, columns = self.busy(a, b, shown), max(1, int((w["w"] / 2 - 0.2) / COLUMN))
            longest = max([e - s for s, e, _ in busy], default=0)
            lead = min(self.C, 360) if self.periods else 60      # so that some are waiting when it starts
            come = []
            for s, e in ((-lead, 0), (0, self.T)):
                n = q * self.level_sum(s, e) / G.HOUR
                come += [self.moment(s, e, rnd.random()) for _ in range(int(n) + (rnd.random() < n - int(n)))]
            stand, last = [], {}                                 # who holds each place, until when; steps already taken in each column
            for born in sorted(come):
                far, now, spots = rnd.random() < 0.5, born, []
                while True:
                    held, place = {p for p, side, off in stand if side == far and off > now}, 0
                    while place in held:
                        place += 1
                    col, back = place % columns, 0.5 + ROW * (place // columns)
                    aside = 0.35 + COLUMN * col
                    there = now + (math.hypot(spots[-1][1] - back, spots[-1][2] - aside) if spots else ASIDE) / WALK
                    spots.append([round(now, 2), round(back, 2), round(aside, 2)])
                    before = last.setdefault((far, col), [])
                    k, again = self.step_out(there + back / WALK, back, L, far, green, busy, longest, before, rnd.uniform(0.2, 1.2))
                    if again is None:
                        break
                    stand.append((place, far, again))            # too far back for this green: move up when it ends
                    now = again
                stand.append((place, far, k - back / WALK))
                before.append(k)
                if k + (L + ASIDE) / WALK > 0:
                    out.append([w["id"], len(out), round(born, 2), round(k, 2), spots, far])
        return about, out

    def step_out(self, k, back, L, far, green, busy, longest, before, slow):
        """(the first moment from k on when someone can step onto the road, or after the end if there is none; None, or
        when the green ends that they are too far back for)."""
        never = self.T + 1e4
        while k < self.T + 60:
            was = k
            if green is not None:
                wait = []
                for s, e in green:
                    on = (k - s) % self.C
                    if e - s >= self.C or on < e - s - 0.2 and on >= min(slow + back / WALK, e - s - 0.5):
                        wait = [0]
                        break
                    if slow + back / WALK < e - s - 0.2:
                        wait.append((s + slow + back / WALK - k) % self.C)
                if not wait:                                     # too far back to reach the road while it is green
                    if not green or back <= 0.5:
                        return never, None
                    return never, k + min((e - k) % self.C for _, e in green) + 0.5
                k += min(wait)
            for o in before:                                     # not on the heels of the one in front
                if abs(k - o) < ROW / WALK:
                    k = o + ROW / WALK + 1e-6
            i = bisect.bisect_left(busy, (k - longest - 1,))
            while i < len(busy) and busy[i][0] < k + L / WALK + 2:
                s, e, y = busy[i]
                y = L - y if far else y
                if k + (y - 1.6) / WALK < e and k + (y + 1.6) / WALK > s:      # a vehicle would be there at the same time
                    k = e - (y - 1.6) / WALK + 0.01
                i += 1
            if k == was:
                return k, None
        return never, None

    def run(self):
        """Work it all out. Returns what the window needs to play it."""
        self.cars, self.lines, self.moving = [], {r.feed: [] for r in self.routes.values()}, {i: [] for i in self.routes}
        self.passed, self.delays, self.went = {x: [] for x in self.lanes}, [], {}
        outside = {f: [] for f in self.lines}
        shown, queues, i, n = [], {x: [] for x in self.lanes}, 0, 0
        steps = int((self.warm + self.T) / DT)
        for s in range(steps + 1):
            t = -self.warm + s * DT
            while i < len(self.come) and self.come[i][0] <= t:
                r = self.routes[self.come[i][1]]
                outside[r.feed].append((self.come[i][0], r, self.come[i][2]))
                i += 1
            for f, q in outside.items():
                while q:
                    line, (born, r, kind) = self.lines[f], q[0]
                    last = line[-1] if line else None
                    gap = last.x - r.start - last.space if last else 1e9
                    lag = self.lag[r.ref][last.kind if last else "car"]
                    if gap < 0.5 or last and last.ago(lag) - last.space < r.start:
                        break
                    v = r.fast if gap > 40 else min(r.fast, gap / (lag * DT), math.sqrt(last.v ** 2 + 2 * BRAKE * gap))
                    c = Car(n, r, r.start, v, t, kind)
                    c.late = t - born
                    n += 1
                    q.pop(0)
                    self.cars.append(c)
                    line.append(c)
                    self.moving[r.id].append(c)
            if t >= 0:
                if s % KEEP == 0:
                    for c in self.cars:
                        if not c.kept:
                            shown.append(c)
                            c.born = t
                        c.kept.append(round(c.x, 2))
                if t % 1 == 0:
                    for x in self.lanes:
                        queues[x].append(sum(1 for c in self.lines[self.net.lanes[x].get("feeder") or x] if c.r.ref == x and c.x < c.r.wait + 1 and c.v < 2)
                                         + sum(1 for _, r, _k in outside[self.net.lanes[x].get("feeder") or x] if r.ref == x))
            self.step(t)
            if any(c.x - c.len > c.r.after - 4.4 for c in self.cars):
                self.cars = [c for c in self.cars if c.x - c.len <= c.r.after - 4.4]
                for d, key in ((self.lines, lambda c: c.r.feed), (self.moving, lambda c: c.r.id)):
                    for k in d:
                        d[k] = [c for c in d[k] if c.x - c.len <= c.r.after - 4.4]
        walks, people = self.people(shown, self.seed)
        return {"walks": walks, "people": people, "T": self.T, "C": self.C, "base": self.base, "stages": self.stages, "ramp": [self.low, self.rise], "dt": DT * KEEP, "lanes": self.lanes, "queues": queues, "passed": self.passed,
                "delay": sum(self.delays) / len(self.delays) if self.delays else 0.0,
                "periods": self.periods, "on": self.on,
                "routes": {i: {"pts": r.pts, "zero": r.before} for i, r in self.routes.items()},
                "cars": [[c.n, c.r.id, c.born, c.kept, c.kind] for c in shown]}


def light(on, C, t):
    """G, A, R or RA (red with amber, before green) for the window; on as in "on"."""
    if on is None:
        return "G"
    out = "R"
    for a, b in on:
        k = (t - a) % C
        if b - a >= C or k < b - a:
            return "G"
        if k - (b - a) < AMBER:
            out = "A"
        elif C - k <= 2 and out == "R":
            out = "RA"
    return out


def crossings_in(net, jid):
    """The stages with crossings in them: [(stream, stage, their letters, whether anything else runs in it)]."""
    ph, p, out = net.phases(jid), net.plan(jid), []
    for i, s in enumerate(G.streams(p)):
        for k, q in enumerate(s["stages"]):
            q = [x for x in q if x in ph and G.stream_of(p, x) == i]
            walk = [x for x in q if ph[x]["type"] == "ped"]
            if walk:
                out.append((i, k, "".join(sorted(walk)), len(walk) < len(q)))
    return out


def skipping(net, jid, plan, every, cycles):
    """The junction's timeline again, over several cycles, with crossing stages left out of some of them. The cycle time
    stays the same: the time saved goes to the stage before. Where traffic shares the stage it still runs, without
    the walkers. "shown" is [(start, seconds, stage number)] when there is one stream."""
    p, info = net.plan(jid), (net.phases(jid), net.intergreens(jid))
    rare = {(i, k): int(every.get(w, 1)) for i, k, w, _ in crossings_in(net, jid) if int(every.get(w, 1)) > 1}
    streams = [s for s in plan["streams"]]
    if not rare:
        r = streams[0]
        shown = [(a, d, k + 1) for k, (a, d) in enumerate(r["stages"])] if r and len(streams) == 1 else []
        return {"cycle": plan["cycle"], "periods": plan["periods"], "shown": shown}
    n = min(math.lcm(*rare.values()), cycles)
    C = plan["cycle"]
    periods, shown = {x: [] for x in info[0]}, []
    for i, (s, r) in enumerate(zip(G.streams(p), streams)):
        if not r:
            continue
        ph = [x for x in info[0] if G.stream_of(p, x) == i]
        walk = {x for x in ph if info[0][x]["type"] == "ped"}
        turns = max(1, int(round(C / r["cycle"])))                 # two when the stream runs twice in the cycle
        S = len(s["stages"])
        when = lambda c, k: c * r["cycle"] + r["stages"][k][0]
        keep = []                                                # (cycle, stage, the phases that run)
        for c in range(n * turns):
            for k in range(S):
                q = [x for x in s["stages"][k] if x in ph]
                if c % rare.get((i, k), 1):
                    q = [x for x in q if x not in walk]
                    if not q:
                        continue
                keep.append((c, k, q))
        new = {"stages": [q for _, _, q in keep], "green": [r["stages"][k][1] for _, k, _ in keep], "late": [G.late(s, k) for _, k, _ in keep]}
        for _ in range(2):                                       # the second time only checks the first
            t = net.run(new, ph, info[1])
            at = [a for a, _ in t["stages"]] + [t["cycle"]]
            want = [when(c, k) for c, k, _ in keep] + [n * turns * r["cycle"] + when(keep[0][0], keep[0][1])]
            at = [a + want[0] for a in at]
            for z in range(len(keep)):
                short = (want[z + 1] - want[z]) - (at[z + 1] - at[z])
                new["green"][z] = max(1, new["green"][z] + short)
        t = net.run(new, ph, info[1])
        L, off = n * C, (s.get("off", 0) if i else 0) + want[0]
        for x, ws in t["periods"].items():
            periods[x] = [(0, L)] if any(b - a >= t["cycle"] for a, b in ws) else sorted(((a + off) % L, (a + off) % L + b - a) for a, b in ws)
        if len(streams) == 1:
            shown = [((a + off) % L, d, k + 1) for (a, d), (_, k, _) in zip(t["stages"], keep)]
    return {"cycle": n * C, "periods": periods, "shown": sorted(shown)}


class Track:
    """A route as the window needs it: the corners of a car whose front is x metres past the stop line."""

    def __init__(self, pts, zero, S):
        self.p, self.zero, self.S, self.at = [tuple(q) for q in pts], zero, S, [0.0]
        for a, b in zip(self.p, self.p[1:]):
            self.at.append(self.at[-1] + M.dist(a, b) / S)

    def point(self, x):
        s = x + self.zero
        i = min(max(bisect.bisect_right(self.at, s) - 1, 0), len(self.p) - 2)
        a, b, k = self.p[i], self.p[i + 1], (s - self.at[i]) / max(self.at[i + 1] - self.at[i], 1e-9)
        return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k

    def part(self, x, long, fore, aft):
        """The front of a body whose front is at x, and the way it points, following the line at both its axles."""
        f, b = self.point(x - fore), self.point(x - long + aft)
        u = M.unit(M.sub(f, b))
        return M.add(f, u, fore * self.S), u

    def bodies(self, x, kind):
        """[(what, front, way it points, length, width)]: one, or a cab and its trailer."""
        long, wide = KINDS[kind][:2]
        if kind == "hgv":
            return [("cab", *self.part(x, 5.8, 1.4, 1.2), 5.8, 2.5), ("trailer", *self.part(x - 3.0, 13.5, 1.5, 4.0), 13.5, wide)]
        return [(kind, *self.part(x, long, long * 0.2, long * 0.22), long, wide)]


def passed_by(times, t): return bisect.bisect_right(times, t)


def run(m, jid, minutes, seed=1):
    """As Sim(...).run(), in a process of its own."""
    try:
        p = subprocess.run([sys.executable, os.path.abspath(__file__)], capture_output=True, text=True, encoding="utf-8",
                           input=json.dumps({"scale": m.S, "items": m.items, "jid": jid, "minutes": minutes, "seed": seed}),
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        d = json.loads(p.stdout)
    except (OSError, ValueError):                                # no helper to be had: here instead
        return Sim(m, jid, minutes, seed).run()
    if "error" in d:
        raise ValueError(d["error"])
    return d


if __name__ == "__main__":
    d_ = json.loads(sys.stdin.read())
    m_ = M.Model(d_["scale"])
    m_.items = d_["items"]
    try:
        print(json.dumps(Sim(m_, d_["jid"], d_["minutes"], d_["seed"]).run()))
    except ValueError as e_:
        print(json.dumps({"error": str(e_)}))
