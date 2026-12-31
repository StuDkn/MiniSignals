"""Traffic driving through a junction, and on through those linked to it, for the Animate window: arrivals, queues, signals and gaps.

An illustration beside the calculation in signals.py, not a second one: arrivals are random, so its queues and
delays differ from the report's. It is run as a process of its own (see run()) so that the window stays free.

Each car follows the one in front: it is where that one was a moment ago, a car's length back. The moment is set
for each lane so that a queue leaves at the lane's saturation flow. It keeps behind one that turns off until their paths
are far enough apart to pass, and stops for one that is still across its way. Distances are metres along a car's route from
its stop line, negative before it. Cars that give way wait in the junction for a gap in the traffic they cross.
People are added afterwards, when it is known where every vehicle will be: they step out on their green, or in a gap
where a crossing has no signals, and never in front of a vehicle.

Each junction a vehicle goes through is a leg of its trip, with distances of its own; at the end of a link it is moved on
to its next leg. Positions are kept in metres from the first stop line, so that a trip is drawn as one line.

A junction's settings for it are kept in its item as "anim"; linked ones share the first one's, but for "every":
  mix    {"van": 10, "bus": 2, "hgv": 5} percent of the vehicles; the rest are cars. Flows stay in PCU.
  ramp   [60, 10] start at 60% of the flows and build up evenly to all of them over 10 minutes
  layers ["KERBS"] layers of the drawing shown with it
  every  {"D": 3} the stage that lets crossing phase D run comes up in one cycle out of 3
  ctrl, det, max, look, fault, watch: signals that respond to the traffic, as in control.py
"""
import bisect
import itertools
import json
import math
import os
import random
import subprocess
import sys

import control
import model as M
import signals as G

DT, KEEP = 0.25, 2                 # seconds in a step, and steps between the positions that are kept
BRAKE, SIDE = 2.5, 2.2            # m/s2: stopping, and sideways in a bend
HARD = 4.5                         # the hardest a car brakes, unless it would touch the one in front
KINDS = {"car": (4.4, 1.8, 1.0, 2.3), "van": (5.6, 2.0, 1.0, 2.0),           # length and width in metres, PCU,
         "bus": (12.0, 2.55, 2.0, 1.4), "hgv": (16.5, 2.55, 2.3, 1.2)}        # and m/s2 when moving off
ACC = KINDS["car"][3]
EASE = 1.0                        # m/s2 that one going round a roundabout will slow by for one coming in ahead of it
SPARE = M.PCU - KINDS["car"][0]    # metres between vehicles in a queue
NEAR = 100.0                       # cars start at least this far back
FAR = 250.0                        # and no further than this
WALK, FEW = 1.3, 60                # m/s that people walk; people an hour on a crossing with no flow typed in
COLUMN, ROW, ASIDE = 0.6, 0.7, 4.0  # metres between people side by side and one behind another, and that they are seen for off the road
WIDE, SQUEEZE = 2.4, 2.0           # metres between the middles of two paths for vehicles to pass on them, and to pass one that waits
AMBER, CLEAR = 3, 1.0              # seconds of amber; metres to spare past a point where paths cross


class Route:
    """One movement: the lane it arrives in, its connector and the lane it leaves by."""

    def __init__(self, net, cid):
        m, x = net.m, net.conns[cid]
        S, c = m.S, x["c"]
        self.id, self.ref, self.exit = cid, c["a"], c["b"]
        lane = net.lanes[self.ref]
        arm, l, _ = m.lane(self.ref)
        self.feed = lane.get("feeder") or self.ref
        way = m.lane_way(self.ref)
        self.join = -(l["short"] + 4.0) if lane.get("feeder") else 0.0      # the lanes are one before this
        self.before = M.length(way) / S
        barm, _, bi = m.lane(c["b"])
        out = M.offset(M.clean(barm["pts"]), sum(m.band(barm, bi)) / 2 * m.side(barm))
        if barm["dir"] == "in":
            out = out[::-1]
        self.path = x["path"]
        self.len = M.length(self.path) / S
        self.way, self.out, self.inner = way, out, barm["dir"] == "in"      # inner: straight into another stop line's lane
        self.pts, self.j = M.clean(way + self.path + out), lane["j"]
        self.after = self.len + max(min(M.length(out) / S, FAR), 25.0)
        self.start = -min(max(self.before, NEAR), FAR)
        r = m.path(c)[1]
        self.fast = M.SPEED * 0.44704
        self.slow = min(self.fast, max(math.sqrt(SIDE * r), 3.0)) if r else self.fast
        self.ring = m.round(c) or bool(m.circling(c))            # at a roundabout
        if self.ring:
            self.slow = min(self.fast, max(m.ring_speed(c), 3.0))
        self.join_only = bool(arm.get("join"))                   # no stop line: a queue ahead reaches straight back past its end
        self.sig, self.gives = lane["sig"], [o for o in c["gw"] if o in net.conns]
        self.wait, self.room, self.free, self.nose = 0.0, 0, 0, 0.0
        self.q = c["flow"] * m.grow()

    def limit(self, x):
        """The speed a car would like at x: slower round the bend, braking in time for it."""
        if self.slow >= self.fast or x >= self.len:
            return self.fast
        return self.slow if x >= 0 else min(self.fast, math.sqrt(self.slow ** 2 - 2 * 1.8 * x))


class Car:
    """A vehicle of any kind."""
    __slots__ = ("kind", "len", "space", "pcu", "acc", "n", "r", "x", "v", "past", "go", "held", "aside", "late", "born", "first", "kept", "stopped",
                 "nx", "end", "off", "jump", "top", "at", "trip", "tails", "part", "still", "tour")

    def __init__(self, n, r, x, v, born, kind="car"):
        self.kind, (self.len, _, self.pcu, self.acc) = kind, KINDS[kind]
        self.space = self.len + SPARE                            # what it takes up in a queue
        self.n, self.r, self.x, self.v, self.born = n, r, x, v, born
        self.past, self.kept, self.first = [x], [], v
        self.go = not r.gives                                    # free to cross the traffic it gives way to
        self.held = self.aside = self.stopped = self.still = False            # waiting for a gap; out of the others' way; stuck behind one
        self.late, self.at, self.trip, self.tails = 0.0, 0.0, [r.id], []       # at: where this leg's stop line is along the trip
        self.tour = []                                           # the connectors it must still take, if that is not left to chance
        self.nx, self.end, self.off, self.jump, self.top, self.part = None, 1e9, 1e9, 1e9, r.fast, 1e9

    def ago(self, k):
        """Where it was k steps ago (k need not be whole)."""
        i = len(self.past) - 1 - k
        if i <= 0:
            return self.past[0] + i * DT * self.first                # before it was there: as if it had been driving
        a = int(i)
        return self.past[a] + (i - a) * (self.past[min(a + 1, len(self.past) - 1)] - self.past[a])


class Tail:
    """The back of a vehicle that has gone on to its next leg but may still be in the way in the junction behind."""
    go = True

    def __init__(self, c, shift): self.c, self.shift, self.len, self.acc = c, shift, c.len, c.acc
    x = property(lambda self: self.c.x + self.shift)
    v = property(lambda self: self.c.v)
    n = property(lambda self: self.c.n)
    space = property(lambda self: self.c.space)
    stopped = property(lambda self: self.c.stopped)


def group(net, jid):
    """The junctions that traffic runs between with this one, itself among them. Those with signals but no stages are left out."""
    js = [j["id"] for j in net.m.kind("junc")]
    ok = {j for j in js if j == jid or net.timeline(j) or not any(x["sig"] for x in net.lanes.values() if x["j"] == j)}
    near = {j: set() for j in js}
    for x in net.conns.values():
        a, b = net.lanes[x["c"]["a"]]["j"], net.lanes[x["c"]["b"]]["j"]
        if a != b and {a, b} <= ok:
            near[a].add(b)
            near[b].add(a)
    out, todo = {jid}, [jid]
    while todo:
        new = near[todo.pop()] - out
        out |= new
        todo += new
    return [j for j in js if j in out]


def reach(d, v, top, acc=ACC):
    """Seconds to cover d metres from speed v, speeding up to top."""
    if d <= 0:
        return 0.0
    run = (top * top - v * v) / (2 * acc)
    if run >= d:
        return (math.sqrt(v * v + 2 * acc * d) - v) / acc
    return (top - v) / acc + (d - max(run, 0.0)) / top if v < top else d / v


class Sim:
    def __init__(self, m, jid, minutes=15, seed=1, flows=None, anim=None, ctrl=None, level=1.0, tour=()):
        """flows: {connector: PCU/hr} to use in place of the model's own; anim: the same for the junction's settings;
        ctrl: how all the junctions are controlled, "fixed", "va" or "plan", whatever is set; level: the share of the flows to use;
        tour: ways, as lists of connectors, to send one car along each, besides the flows."""
        net = self.net = G.Net(m)
        self.m, self.T, self.seed = m, int(minutes * 60), seed
        self.js = js = group(net, jid)
        own = anim if anim is not None else m.get(js[0]).get("anim", {})
        self.mix = own.get("mix", {})
        self.wide = max([KINDS[k][1] for k, n in self.mix.items() if n] + [KINDS["car"][1]])      # the widest there is
        self.low, self.rise = own.get("ramp") or (100, 0)
        plans = {j: net.timeline(j) for j in js}
        for j in js:
            if not plans[j] and any(x["sig"] for x in net.lanes.values() if x["j"] == j):
                raise ValueError("There are no stages yet. Open Signals and press Suggest.")
        self.warm = min(3 * max(q["cycle"] if q else 60 for q in plans.values()), 360) + 60 * min(len(js) - 1, 3)      # so that the queues are there when it starts
        self.J, zero = {}, net.plan(js[0])["off"]
        for j, plan in plans.items():
            d = self.J[j] = {"no": m.get(j)["no"], "base": plan["cycle"] if plan else 60, "C": plan["cycle"] if plan else 60, "periods": {}, "stages": []}
            if plan:
                mine = own if anim is not None and j == js[0] else m.get(j).get("anim", {})
                if (ctrl or mine.get("ctrl", "fixed")) != "fixed":
                    d["live"] = ctrl or mine["ctrl"]             # the plan's own times stand in until it has run
                every = {} if "live" in d else own.get("every", {}) if anim is not None and j == js[0] else m.get(j).get("anim", {}).get("every", {})
                q = skipping(net, j, plan, every, -(-(self.warm + self.T) // d["base"]) + 1)
                C, late = q["cycle"], net.plan(j)["off"] - zero
                d["C"] = C
                d["periods"] = {x: [(a, b) if b - a >= C else ((a + late) % C, (a + late) % C + b - a) for a, b in ws] for x, ws in q["periods"].items()}
                d["stages"] = [((a + late) % C, k, n) for a, k, n in q["shown"]]
        self.routes = {i: Route(net, i) for i, x in net.conns.items() if net.lanes[x["c"]["a"]]["j"] in js and net.lanes[x["c"]["a"]]["arm"]["dir"] == "in"}
        R = self.routes
        for i, q in (flows or {}).items():
            R[i].q = q
        for r in R.values():
            r.q *= level
        if not any(r.q for r in R.values()):
            raise ValueError("There is no traffic to show. Press Flows and type some in.")
        for r in R.values():
            r.gives = [o for o in r.gives if o in R]
        self.lanes = sorted({r.ref for r in R.values()}, key=lambda x: (int(x[1:].split(".")[0]), x))
        self.on = {ref: self.lights(ref) for ref in self.lanes}
        self.cyc = {ref: self.J[net.lanes[ref]["j"]]["C"] for ref in self.lanes}
        for r in R.values():                                     # a right turn gives way to all it meets from opposite, not only those picked
            c = net.conns[r.id]["c"]
            if m.turn(c) == "R" and (r.sig or r.gives):
                r.gives += [o["id"] for o in m.opposers(c) if o["id"] in R and o["id"] not in r.gives and (r.gives or self.together(r.ref, o["a"]))]
        self.meet = {}                                           # (a, b): how far along a, and along b, their paths cross
        for a in R.values():
            for b in R.values():
                if a is b or a.j != b.j or a.ref.split(".")[0] == b.ref.split(".")[0]:
                    continue
                k = G.crossings(a.path, b.path)
                if b.id in a.gives and not a.sig or a.id in b.gives and not b.sig:           # side by side round a roundabout, they may never quite cross
                    p = M.first_touch(tuple(a.path), tuple(b.path), M.TOUCH * m.S)
                    if p and (not k or k[0][1] > p[0] + 3 * m.S):
                        k = [(None, *p)]
                if k:
                    self.meet[a.id, b.id] = (k[0][1] / m.S, k[0][2] / m.S)
                elif a.exit == b.exit:
                    self.meet[a.id, b.id] = (a.len, b.len)
        self.along = {}                                          # a: [(b, where each metre of b is along a)], where they go round together
        circles = [r for r in R.values() if m.round(net.conns[r.id]["c"])]
        self.prior = {r.id for r in R.values() if not r.sig and r.gives and r not in circles and not any(R[o] in circles for o in r.gives)}
        for a in circles and R.values():
            for b in R.values():
                if a.j == b.j and a.ref.split(".")[0] != b.ref.split(".")[0] and (a in circles or b in circles) and (a.id, b.id) in self.meet:
                    q = self.together_on(a, b)
                    if q:
                        self.along.setdefault(a.id, []).append((b, q))
        self.near = {}                                           # the same, but where a would first touch something on b
        for (a, b), (x, y) in self.meet.items():
            p = min(self.beside(R[a], R[b]), x)
            q = M.at(R[a].path, p * m.S)[0]
            n = int(R[b].len * 2)
            self.near[a, b] = p, max(min(range(n + 1), key=lambda i: M.dist(q, M.at(R[b].path, i * R[b].len / n * m.S)[0])) * R[b].len / n, y)
        self.cross = {i: [(R[b], *v) for (a, b), v in self.meet.items() if a == i] for i in R}
        pairs = [(a, b) for a in R.values() for b in R.values() if a is not b and a.ref == b.ref]
        self.apart = {(a.id, b.id): self.parting(a, b, WIDE) for a, b in pairs}
        self.past_it = {(a.id, b.id): self.parting(a, b, SQUEEZE) for a, b in pairs}
        self.gap, self.lag, self.react = {}, {}, {}
        for r in R.values():
            l = net.lanes[r.ref]["l"]
            if r.gives:
                f0, a1 = m.giveway(net.conns[r.id]["c"])
                tf = 3600.0 / f0                                 # the gap and follow-on times that give the same line
                self.gap[r.id] = (tf * (a1 + 0.5) - 0.5, tf)     # less the time a car takes to pass by
                at = [min(self.beside(r, R[o]), self.meet[r.id, o][0]) for o in r.gives if (r.id, o) in self.meet]
                r.nose = min(at, default=0.0)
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
        self.link_up(net)
        self.live, self.arrive, self.own = {}, {}, {}                          # junction: its controllers; crossing: when people come to it
        for w in m.kind("ped"):
            if "live" in self.J.get(w["j"], ()):                 # known beforehand, as they press the button
                self.arrive[w["id"]] = self.walkers(w, self.warm, random.Random("%d %s" % (seed, w["id"])))
        for j in js:
            if "live" in self.J[j]:
                item = {**m.get(j), "anim": own} if j == js[0] else m.get(j)
                det = [d for r in self.lanes if net.lanes[r]["j"] == j and self.on[r] is not None for d in control.fit(
                    [control.Detector(r, d, control.reach(net, r, min(-x.start for x in R.values() if x.ref == r))) for d in control.detectors(item, r, self.J[j]["live"])],
                    item.get("anim", {}), seed)]
                press = {w["id"]: (w["ph"], [t + ASIDE / WALK for t in self.arrive[w["id"]]], self.abreast(w)) for w in m.kind("ped") if w["j"] == j and w["ph"]}
                self.own[j] = item.get("anim", {})
                self.live[j] = [control.RUNS[self.J[j]["live"]](self, j, i, det, press) for i, s in enumerate(G.streams(net.plan(j))) if s["stages"]]
        self.lit = {ref: (self.net.lanes[ref]["l"]["ph"], self.net.lanes[ref]["l"].get("ar")) for ref in self.lanes if self.net.lanes[ref]["j"] in self.live and self.on[ref] is not None}
        rnd = random.Random(seed)
        share = {k: self.mix.get(k, 0) for k in ("van", "bus", "hgv")}
        share["car"] = max(100 - sum(share.values()), 0)
        whole = sum(share.values())
        each = sum(n * KINDS[k][2] for k, n in share.items()) / whole      # PCU in an average vehicle
        self.come = []
        for r in R.values():                                     # exactly the hour's share of the flow, at random times
            for a, b in ((-self.warm, 0), (0, self.T)):
                q = r.q * self.extra.get(r.feed, 1.0) / each * self.level_sum(a, b) / G.HOUR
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
        self.tour, gap = {}, min(20.0, 0.5 * self.T / max(len(tour), 1))
        for k, way in enumerate(tour):
            self.tour[20.0 + k * gap, way[0]] = list(way)
            self.come.append((20.0 + k * gap, way[0], "car"))
        self.come.sort(key=lambda x: x[0])

    # -- from one junction to the next
    def link_up(self, net):
        """Where each lane that leaves a junction goes on to, and how much of its traffic each next lane still needs."""
        S, R = self.m.S, self.routes
        by = {}
        for r in R.values():
            by.setdefault(r.feed, []).append(r)
        self.onward, self.decks, self.choice = {}, {}, random.Random(self.seed * 1000 + 3)
        for r in R.values():
            if r.exit in self.onward:
                continue
            ways = self.onward[r.exit] = []                      # (next route, its share, metres of this lane, metres to the next one, points, speed)
            for x in ([None] if r.inner else [net.conns[c["id"]] for c in net.lanes[r.exit]["out"]]):
                to = r.exit if r.inner else x["c"]["b"]
                nxt = by.get(net.lanes[to].get("feeder") or to, []) if net.lanes[to]["j"] in self.js else []
                tot = sum(n.q for n in nxt)
                for n in nxt:
                    pts = [] if r.inner else r.out + x["path"]
                    out = 0.0 if r.inner else M.length(r.out) / S
                    far = M.length(M.clean([r.path[-1]] + pts + [n.way[0]])) / S
                    ways.append((n, (n.q / tot if tot else 1.0 / len(nxt)) * (1.0 if r.inner else max(x["c"]["flow"], 1e-3)), out, max(far, out), pts,
                                 r.fast if r.inner else max(x["c"]["mph"] * 0.44704, 3.0)))
        for ways in self.onward.values():                        # where the ways on from a lane are far enough apart to pass
            for i, w in enumerate(ways):
                part = 0.0
                for v in ways:
                    if v[0].feed != w[0].feed:
                        a, b, k = w[4] + w[0].way, v[4] + v[0].way, 0.0
                        while k < w[3] + w[0].before - 1 and M.dist(M.at(a, k * S)[0], M.at(b, k * S)[0]) < 2.4 * S:
                            k += 1.0
                        part = max(part, k)
                ways[i] = (*w, max(part, w[2]))
        come = {}
        for r in R.values():
            tot = sum(w[1] for w in self.onward[r.exit])
            for n, k, *_ in self.onward[r.exit]:
                come[n.feed] = come.get(n.feed, 0.0) + r.q * k / tot
        self.extra = {}                                          # {lane fed from upstream: the share of its flow that is not}
        for f, q in come.items():
            need = sum(r.q for r in by[f])
            k = 1 - q / need if need else 0.0
            self.extra[f] = k if k > 0.03 else 0.0
            for r in by[f]:
                r.start = -r.before

    def plan_ahead(self, c):
        """Choose where a vehicle goes after the leg it is on, in the shares of the flows there."""
        ways = self.onward[c.r.exit]
        if not ways:
            c.nx, c.end, c.off, c.jump, c.top = None, 1e9, 1e9, 1e9, c.r.fast
            return
        deck = self.decks.setdefault(c.r.exit, [])
        if not deck:
            tot = sum(w[1] for w in ways)
            deck += [i for i, w in enumerate(ways) for _ in range(int(round(40 * w[1] / tot)))] or [max(range(len(ways)), key=lambda i: ways[i][1])]
            self.choice.shuffle(deck)
        k = next((i for i, w in enumerate(ways) if c.tour and w[0].id == c.tour[0]), None)
        n, _, out, far, _, top, part = ways[deck.pop() if k is None else k]
        c.tour = c.tour[1:]
        c.nx, c.off, c.end, c.jump, c.top, c.part = n, c.r.len + out, c.r.len + far, c.r.len + far + n.before, top, c.r.len + part

    def move_on(self, c):
        """Put a vehicle on its next leg."""
        r, n, d = c.r, c.nx, c.jump
        for k in (self.lines[r.feed], self.moving[r.id]):
            k.remove(c)
        for q in c.tails:
            q.shift += d
        c.tails.append(Tail(c, d))
        self.moving[r.id].append(c.tails[-1])
        c.x, c.at, c.r = c.x - d, c.at + d, n
        c.past = [x - d for x in c.past]
        c.go, c.held, c.aside = not n.gives, False, False
        c.trip.append(n.id)
        self.lines[n.feed].append(c)
        self.moving[n.id].append(c)
        self.plan_ahead(c)

    def unused(self, shown):
        """The ways from an arm where traffic comes in to one where it leaves that none of these cars went, each as its connectors:
        the ways through here that have no flow."""
        ends = lambda way: (self.routes[way[0]].ref.split(".")[0], self.routes[way[-1]].exit.split(".")[0])
        done, fed = {ends(c.trip) for c in shown if not c.nx}, {w[0].feed for ways in self.onward.values() for w in ways}
        out, new = {}, [[r.id] for r in self.routes.values() if r.feed not in fed]
        while new:                                               # the ways with fewest legs first
            way = new.pop(0)
            on = self.onward[self.routes[way[-1]].exit]
            if on:
                new += [way + [w[0].id] for w in on if w[0].id not in way] if len(way) < 6 and len(new) < 5000 else []
            elif ends(way) not in done and ends(way)[0] != ends(way)[1]:
                out.setdefault(ends(way), way)
        return list(out.values())[:40]

    def trips(self, cars):
        """{trip: (its points, metres before its first stop line)} for the ways these cars went."""
        out, self.turns = {}, {}
        def mark(k, r, pts):                                     # where on its way a vehicle indicates, for the 3D drive
            x, q = M.length(pts) / self.net.m.S - self.routes[k.split(">")[0]].before, self.turns.setdefault(k, [])
            for side, a, b in self.net.m.indicates(self.net.conns[r.id]["c"]):
                q.append([side, round(max(x + a, q[-1][2] if q else -1e9), 1), round(x + b, 1)])
        for c in cars:
            k = ">".join(c.trip)
            if k not in out:
                rs = [self.routes[i] for i in c.trip]
                pts = list(rs[0].way)
                for r, n in zip(rs, rs[1:] + [c.nx]):
                    mark(k, r, pts)
                    pts += r.path
                    if n is None:
                        pts += r.out
                    else:                                        # on to the next one, even if the time is up before it gets there
                        pts += next(w[4] for w in self.onward[r.exit] if w[0] is n) + n.way
                if c.nx:
                    mark(k, c.nx, pts)
                    pts += c.nx.path + c.nx.out
                out[k] = (M.clean(pts), rs[0].before)
        return out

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

    def together_on(self, a, b):
        """[(metres along b, metres along a)] over the stretch where the two run along the same way, or None."""
        S, out = self.m.S, []
        for i in range(int(b.len) + 1):
            p, u = M.at(b.path, i * S)
            d, s, _ = M.near(a.path, p)
            if d < M.TOUCH * S and M.dot(u, M.at(a.path, min(max(s, 0.0), a.len * S))[1]) > 0.7:
                out.append((float(i), s / S))
            elif out:
                break
        return out if len(out) > 3 else None

    @staticmethod
    def ahead_on(q, v):
        """Where a vehicle on another path is along this one, or None while no part of it is on the stretch they share."""
        y, (y0, x0), (y1, x1) = v.x, q[0], q[-1]
        if y < y0 or y - v.len > y1:
            return None
        return x1 + y - y1 if y >= y1 else q[int(y - y0)][1] + (y - y0) % 1.0

    def beside(self, a, b):
        """How far along a its cars would first be in the way of those on b."""
        S, n = self.m.S, int(a.len * 2)
        for i in range(n + 1):
            p = M.at(a.path, i * a.len / n * S)[0]
            for u, v in zip(b.path, b.path[1:]):
                w = M.sub(v, u)
                k = min(max(M.dot(M.sub(p, u), w) / max(M.dot(w, w), 1e-12), 0.0), 1.0)
                if M.dist(p, M.add(u, w, k)) < (KINDS["car"][1] / 2 + self.wide / 2 + 0.4) * S:
                    return i * a.len / n
        return a.len

    def parting(self, a, b, wide):
        """How far past the stop line two ways out of one lane stay too close for a vehicle on b to pass one on a."""
        S, n = self.m.S, max(int(a.len * 2), 1)
        way, last = b.path + b.out, 0.0
        for i in range(n + 1):
            p = M.at(a.path, i * a.len / n * S)[0]
            if min(M.dist(p, M.add(u, M.sub(v, u), min(max(M.dot(M.sub(p, u), M.sub(v, u)) / max(M.dot(M.sub(v, u), M.sub(v, u)), 1e-12), 0.0), 1.0)))
                   for u, v in zip(way, way[1:])) < wide * S:
                last = i * a.len / n
        return last

    def lights(self, ref):
        """When a lane may go: [(start, end)] in the cycle, or None without signals."""
        if not self.net.lanes[ref]["sig"]:
            return None
        l, on = self.net.lanes[ref]["l"], self.J[self.net.lanes[ref]["j"]]["periods"]
        return on.get(l["ph"], []) + (on.get(l["ar"], []) if l["ar"] else [])

    def together(self, a, b):
        """Whether two lanes are ever green at the same time."""
        if self.on[a] is None or self.on[b] is None:
            return True
        C = self.cyc[a]
        return any((p - s) % C < e - s or (s - p) % C < q - p for s, e in self.on[a] for p, q in self.on[b])

    def light(self, ref, t):
        """(state, seconds in it): G, A or R."""
        if ref in self.lit:
            return self.light_now(ref, t)
        ws, C = self.on[ref], self.cyc[ref]
        if ws is None:
            return "G", 1e9
        ended = None
        for a, b in ws:
            if b - a >= C:
                return "G", 1e9
            k = (t - a) % C
            if k < b - a:
                return "G", k
            if k - (b - a) < AMBER:
                ended = k - (b - a)
        return ("R", 0.0) if ended is None else ("A", ended)

    def light_now(self, ref, t):
        """light() for signals that respond to traffic."""
        q = [(c, x) for c in self.live[self.net.lanes[ref]["j"]] for x in self.lit[ref] if x in c.on]
        on = [c.green[x] for c, x in q if x in c.green]
        if on:
            return "G", t - min(on)
        ended = min([t - c.ended[x] for c, x in q if x in c.ended], default=AMBER)
        return ("A", ended) if ended < AMBER else ("R", 0.0)

    def on_lane(self, ref):
        """[(front, back, speed)] of the vehicles on a lane, short lanes from where they leave the long one."""
        feed = self.net.lanes[ref].get("feeder") or ref
        return [(c.x, c.x - c.len, c.v) for c in self.lines[feed] if c.x - c.len < 0 and (c.r.ref == ref or ref == feed and c.x < c.r.join)]

    def names(self, ref):
        """Which vehicle each of on_lane()'s is."""
        feed = self.net.lanes[ref].get("feeder") or ref
        return [c.n for c in self.lines[feed] if c.x - c.len < 0 and (c.r.ref == ref or ref == feed and c.x < c.r.join)]

    # -- one step ----------------------------------------------------------------
    def leader(self, c, line):
        """The nearest car in front, in the same lane, that this one cannot pass. line: the cars of its lane in order."""
        r, best = c.r, None
        for o in line:
            q = o.r
            if o.x < c.x or o is c or best and o.x >= best.x:
                continue
            if q is r and c.nx and o.nx and o.nx.feed != c.nx.feed and o.x - o.space > c.part:
                continue                                         # it has gone the other way at the end of the lane
            if q is r or (o.x - o.len < (self.past_it if o.aside else self.apart)[q.id, r.id] if q.ref == r.ref else
                          c.x < max(r.join, q.join) and o.x - o.space < min(r.join, q.join) + 1):   # both still in the long lane
                best = o
        return best

    def gap_ok(self, c, t, again=False):
        """Whether a waiting car may cross now; again: whether one that has just set off still may."""
        r = c.r
        need, follow = self.gap[r.id]
        need += (c.len - KINDS["car"][0]) / 5.0                   # a long one takes longer to get across
        follow *= c.pcu
        busy = False
        for o in r.gives:
            if (r.id, o) not in self.meet:
                continue
            mine, at = self.meet[r.id, o]
            touch, clear = self.near[r.id, o]
            q = self.routes[o]
            state = self.light(q.ref, t)
            busy = busy or state[0] == "G"
            line = r.id in self.prior and q.ref != r.ref and not q.sig      # give way lines, where each waits for those above it
            for v in self.moving[o]:
                if line and (not v.go and -30 < v.x < q.len or -2 < v.x < 0 and v.v < 1.5) and not any(v.x < u.x < 0 for u in self.lines[q.feed]):
                    return False                                 # it is waiting for a gap too, or just setting off, and goes first
                if v.x - v.len > clear + CLEAR or v.stopped or not v.go:
                    continue
                if v.x < 0 and (state[0] == "R" or state[0] == "A" and -v.x > v.v * (AMBER - state[1])):
                    continue
                if line and (clear + CLEAR + v.len - v.x) / max(min(v.v, q.slow), 0.1) + (1.0 if q.exit == r.exit else 0.5) > reach(touch - c.x, c.v, r.slow, c.acc):
                    pass                                         # it may not speed up
                elif reach(clear + v.len - v.x, v.v, q.slow, v.acc) + (0.5 if r.ring and q.ring else 0.0) < reach(touch - c.x, c.v, r.slow, c.acc):
                    continue                                     # past before this one gets there
                if reach(at - v.x, v.v, q.fast, v.acc) < need + (reach(-c.x, c.v, r.slow, c.acc) if line and c.x < -1 else 0.0):
                    return False
                if r.ring and q.ring and v.x < at:               # by the time it is up to speed, one coming round must still be behind it
                    up = max(r.slow - c.v, 0.0) / c.acc
                    on = c.x - mine + (c.v + r.slow) / 2 * up - c.len - SPARE / 2
                    if v.x - at + max(v.v, q.slow) * up - EASE * up * up / 2 > on:
                        return False
                joins = q.exit == r.exit
                if (joins or c.x < r.wait - 1) and reach(self.near[o, r.id][0] - v.x, min(v.v, q.slow) if joins else v.v, q.slow if joins else q.fast, v.acc) < reach(
                        mine + c.len + 0.5 - c.x, min(c.v, r.slow), r.slow, c.acc):
                    return False                                 # it would be held up: by one with further to go, or going out ahead of it
        return again or not busy or t - self.went.get(r.id, -99) >= follow

    def holding(self, v, r):
        """Whether a vehicle waits just over its give way line, short of all it gives way to, those on r among them."""
        if v.__class__ is Tail:
            return False
        q = v.r
        return q.id in self.prior and r.id in q.gives and v.x < q.nose and v.v < 0.5

    def blocked(self, c):
        """Whether a car still crossing in front would be in the way when this one got there."""
        r = c.r
        for q, mine, at in self.cross[r.id]:
            for v in self.moving[q.id]:
                if v.x <= 0 or not v.go or v.x - v.len > at + CLEAR or self.holding(v, r):
                    continue
                if q.id in r.gives:
                    continue                                     # looked at already, for a gap
                if reach(at + CLEAR + v.len - v.x, v.v, q.slow, v.acc) > reach(mine - c.x, c.v, r.slow, c.acc) - 0.5:
                    return True
        return False

    def across(self, c):
        """Where a vehicle in the junction has to stop for one that is across its path and will not be gone in time, or None."""
        r, stop = c.r, None
        for q, _, _ in self.cross[r.id]:
            touch, clear = self.near[r.id, q.id]
            d = touch - 0.5 - c.x
            if d < 0 or d > 30 or c.v * c.v > 2 * HARD * d + 0.1:
                continue                                         # there already, or too close to stop
            for v in self.moving[q.id]:
                if v.go and not self.holding(v, r) and v.x > self.near[q.id, r.id][0] and v.x - v.len < clear + CLEAR and (
                        v.stopped or v.v < 0.5 or reach(clear + CLEAR + v.len - v.x, v.v, q.slow, v.acc) > reach(d, c.v, r.slow, c.acc)):
                    stop = touch - 0.2 if stop is None else min(stop, touch - 0.2)
        return stop

    def full(self, c, merge):
        """Whether the road past the junction is too full for this one to get out of the junction."""
        r, room = c.r, 1e9
        for z, o in merge.get(r.exit, ()):
            if z > 0 and o.v < 1.5:
                room = min(room, z - o.space)
        line = self.lines[c.nx.feed]
        if line and line[-1].v < 1.5:
            room = min(room, c.jump + line[-1].x - line[-1].space - r.len)
        if room > 200:
            return False
        for q in self.routes.values():
            if q.exit == r.exit:
                room -= sum(o.space for o in self.moving[q.id] if 0 < o.x <= q.len and o is not c and o.__class__ is Car)
        return room < c.len + 0.5

    def step(self, t):
        for q in self.live.values():
            for c in q:
                c.tick(t)
        new = []
        merge, joins = {}, {}
        for c in self.cars:
            if c.x > 0 and c.go:
                merge.setdefault(c.r.exit, []).append((c.x - c.r.len, c))
            if c.nx and c.end - c.x < 25:
                joins.setdefault(c.nx.feed, []).append((c.end - c.x, c))
        for feed, line in self.lines.items():
            waiting = {}
            for c in line:
                r = c.r
                state, since = self.light(r.ref, t)
                room, nx = r.limit(c.x), c.nx
                if nx:
                    room = min(room, nx.limit(c.x - c.jump), c.top if c.x > c.off else room)
                v = min(c.v + c.acc * DT, room)
                stop = None
                c.held = c.aside = False
                if c.x < 0:
                    if (state == "R" or state == "A" and -c.x > max(c.v, 0.1) * (AMBER - since)) and c.v * c.v < -c.x * 2 * HARD:
                        stop = 0.0
                    elif state == "G" and since < self.react[r.ref] and c.v < 0.5:
                        stop = c.x                               # not moved off yet
                    elif -30 < c.x < -c.v * c.v / 9 and (self.blocked(c) or nx and not r.join_only and self.full(c, merge)):       # while it can still stop
                        stop = 0.0
                elif nx and nx.before < 45 and c.jump - c.x < 60:         # a short way to the next stop line: look ahead to it
                    q, since = self.light(nx.ref, t)
                    if (q == "R" or q == "A" and c.jump - c.x > max(c.v, 0.1) * (AMBER - since) or nx.gives and not nx.sig) and c.v * c.v < (c.jump - c.x) * 2 * HARD:
                        stop = c.jump
                if c.go and r.gives and (c.x < r.wait - 0.5 and c.v * c.v < 2 * BRAKE * (r.wait - 0.5 - c.x) or not r.sig and c.x < 0 and c.v < 0.3) and not self.gap_ok(c, t, True):
                    c.go = False                                 # something has come since: it can still stop
                if not c.go:
                    k, back = waiting.get(r.id, (0, 0.0))        # PCU waiting in front of it, and the metres they take
                    first = k == 0
                    waiting[r.id] = k + c.pcu, back + c.space
                    near = -3 - 0.5 * c.v if r.id in self.prior else r.wait - 6 - 1.5 * c.v      # at a give way line, slow down and look first
                    if stop is None and first and c.x > near and self.gap_ok(c, t) and not (r.id in self.prior and self.blocked(c)):
                        c.go, self.went[r.id] = True, t
                        waiting[r.id] = 0, 0.0
                    else:
                        p = r.wait if r.sig and k < r.room else 0.0
                        stop = p if stop is None else min(p, stop)
                        c.held = c.x > stop - 8 and state != "R" or c.x > 0
                        c.aside = k < r.free and c.x > max(min(3.0, r.wait - back - 1.0), 0.0) and (c.kind == "car" or c.x - c.len > -3.5)
                if c.go and stop is None and -30 < c.x < r.len:
                    p = self.across(c)
                    if p is not None:                            # at the stop line, if it still can
                        stop = 0.0 if c.x < 0 and c.v * c.v < -c.x * 2 * HARD else p
                if c.go and r.gives and not r.sig and 0 <= c.x < r.nose and c.v < 0.3 and not self.gap_ok(c, t, True):
                    stop = c.x                                   # stopped just over the line for one: wait for the next as well
                elif c.go and r.ring and r.gives and not r.sig and 0 <= c.x and c.x + c.v * c.v / (2 * HARD) < r.nose - 0.4 and not self.gap_ok(c, t, True):
                    p = r.nose - 0.2                             # edging out behind another, and one has come round since
                    stop = p if stop is None else min(p, stop)
                if stop is not None:
                    d = max(stop - 0.3 - c.x - c.v * DT / 2, 0.0)
                    v = min(v, max(min(math.sqrt(2 * BRAKE * d), d / DT), c.v - HARD * DT))
                x = c.x + v * DT
                o = self.leader(c, line)
                lag = self.lag[r.ref]
                if o:
                    gap = max(o.x - o.space - c.x - c.v * DT, 0.0)            # braking in time for one that is slower
                    x = min(x, o.ago(lag[o.kind] - 1) - o.space, c.x + DT * math.sqrt(o.v * o.v + 2 * BRAKE * gap))
                z = c.x - r.len
                c.stopped = c.held or bool(o and o.stopped and c.v < 1.0)
                far = o.x - o.space + 0.5 if o else 1e9
                if nx and self.lines[nx.feed]:                            # the last one in the lane it is going to
                    o, d, lag = self.lines[nx.feed][-1], c.jump, self.lag[nx.ref]
                    gap = max(o.x + d - o.space - c.x - c.v * DT, 0.0)
                    x = min(x, o.ago(lag[o.kind] - 1) + d - o.space, c.x + DT * math.sqrt(o.v * o.v + 2 * BRAKE * gap))
                    far = min(far, o.x + d - o.space + 0.5)
                    c.stopped = c.stopped or o.stopped and c.v < 1.0
                if c.go and z > -40 and (c.x > 0 or stop is None):          # those already in the lane it leaves by
                    lag = self.lag[r.ref]
                    for y, o in merge.get(r.exit, ()):
                        out = y > 0 or o.r.id in self.prior and r.id in o.r.gives and (o.r.id, r.id) in self.near and o.x > self.near[o.r.id, r.id][0]
                        if out and y > z and o.r is not r and not (nx and o.nx and o.nx.feed != nx.feed and o.x - o.space > o.part):
                            d = r.len - o.r.len
                            gap = max(o.x + d - o.space - c.x - c.v * DT, 0.0)
                            x = min(x, c.x + DT * math.sqrt(o.v * o.v + 2 * BRAKE * gap))
                            if o.x + d - o.len > c.x:
                                far = min(far, o.x + d - o.space + 0.5)
                if c.go and c.x > 0:                                      # those ahead of it round a roundabout, from other entries
                    for q, stretch in self.along.get(r.id, ()):
                        for o in self.moving[q.id]:
                            at = self.ahead_on(stretch, o) if o.go and o.x > 0 else None
                            if at is not None and (at, o.n) > (c.x, c.n):
                                gap = at - o.space - c.x - c.v * DT       # less than nothing: it drops back until there is one
                                x = min(x, c.x + DT * math.sqrt(max(o.v * o.v + 2 * BRAKE * gap, 0.0)))
                                if at - o.len > c.x:
                                    far = min(far, at - o.space + 0.5)
                if nx and c.end - c.x < 25:                               # others coming to that lane from another one
                    for y, o in joins[nx.feed]:
                        if o.r.exit != r.exit and (y, o.n) < (c.end - c.x, c.n):
                            x = min(x, c.end - o.end + o.ago(self.lag[nx.ref][o.kind] - 1) - o.space)
                lag = self.lag[r.ref]
                if c.x > 0 and c.go:                                      # joining the others in the lane it leaves by
                    for y, o in merge.get(r.exit, ()):
                        if o is not c and (y, o.n) > (z, c.n) and o.r is not r and not (0 < o.x < o.r.nose and not o.r.sig and r.id in o.r.gives) and (z > -7 or c.x > self.near.get((r.id, o.r.id), (1e9,))[0] - 4) and not (nx and o.nx and o.nx.feed != nx.feed and o.x - o.space > o.part):
                            x = min(x, o.ago(lag[o.kind] - 1) - o.r.len + r.len - o.space)
                x = max(x, min(c.x + max(c.v - HARD * DT, 0.0) * DT, far))
                new.append((c, max(x, c.x), room))
        for c, x, room in new:
            c.v = (x - c.x) / DT
            c.late += DT * max(1 - c.v / room, 0.0)
            if c.v < 0.5 and not c.still and t >= 0:
                self.halts += 1
            c.still = c.v < 0.5 or c.still and c.v < 3.0         # creeping forward in a queue is all one stop
            r = c.r
            if t >= 0 and c.x < r.wait + 0.01 <= x:              # a turner has gone when it leaves its waiting place
                self.passed[r.ref].append(round(t + DT, 2))
            if t >= 0 and c.x < r.len <= x:
                self.delays[r.j].append(c.late)
            if c.x < r.len <= x:
                c.late = 0.0
            c.x = x
            c.past.append(x)
            if len(c.past) > 48:
                del c.past[:16]
        for c, _, _ in new:
            while c.nx and c.x >= c.end:
                self.move_on(c)

    # -- people
    def busy(self, a, b, shown):
        """When vehicles are on a crossing from a to b: [(from, to, metres along it)], in order."""
        S, out, L = self.m.S, [], M.dist(a, b)
        u = M.unit(M.sub(b, a))
        for way, (pts, before) in self.ways.items():
            hits, at = [], 0.0
            for p, q in zip(pts, pts[1:]):
                d, v = M.dist(p, q), M.sub(q, p)
                z = M.cross(v, u)
                if abs(z) > 1e-9 * max(d, 1e-9):
                    k, y = M.cross(M.sub(a, p), u) / z, M.cross(M.sub(a, p), v) / z
                    if 0 <= k < 1 and 0 <= y <= L:
                        hits.append(((at + k * d) / S - before, y / S))
                at += d
            for x, y in hits:
                for c in shown[way]:
                    if c.kept[-1] > x - 2.5 and c.kept[0] < x + 2 + c.len:
                        i, j = bisect.bisect_left(c.kept, x - 2.5), bisect.bisect_right(c.kept, x + 2 + c.len)
                        out.append((c.born + (i - 1) * DT * KEEP, c.born + j * DT * KEEP, y))
        return sorted(out)

    def abreast(self, w): return max(1, int((w["w"] / 2 - 0.2) / COLUMN))

    def walkers(self, w, lead, rnd):
        """When people come to a crossing, from lead seconds before the start."""
        come = []
        for s, e in ((-lead, 0), (0, self.T)):
            n = (w.get("flow", 0) or FEW) * self.level_sum(s, e) / G.HOUR
            come += [self.moment(s, e, rnd.random()) for _ in range(int(n) + (rnd.random() < n - int(n)))]
        return sorted(come)

    def people(self, shown, seed):
        """Who walks over each crossing: ({crossing: about it}, [[crossing, number, when they come, when they step onto the
        road, [[from when, metres they stand back from it, metres to the left of its middle]], whether they start from its far end]])."""
        S, about, out, rnd = self.m.S, {}, [], random.Random(seed * 1000 + 7)      # its own numbers: the traffic stays as it was
        for w in self.m.kind("ped"):
            a, b = (tuple(p) for p in w["pts"])
            L = M.dist(a, b) / S
            if w["j"] not in self.js or L < 1:
                continue
            q = w.get("flow", 0) or FEW
            about[w["id"]] = {"j": w["j"], "pts": [a, b], "flow": q, "typed": bool(w.get("flow", 0))}
            C, periods = self.J[w["j"]]["C"], self.J[w["j"]]["periods"]
            green = periods.get(w["ph"], []) if w["ph"] and periods else None
            busy, columns = self.busy(a, b, shown), self.abreast(w)
            longest = max([e - s for s, e, _ in busy], default=0)
            lead = min(C, 360) if periods else 60      # so that some are waiting when it starts
            come = self.arrive[w["id"]] if w["id"] in self.arrive else self.walkers(w, lead, rnd)
            stand, last = [], {}                                 # who holds each place, until when; steps already taken in each column
            for born in come:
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
                    k, again = self.step_out(there + back / WALK, back, L, far, green, C, busy, longest, before, rnd.uniform(0.2, 1.2))
                    if again is None:
                        break
                    stand.append((place, far, again))            # too far back for this green: move up when it ends
                    now = again
                stand.append((place, far, k - back / WALK))
                before.append(k)
                if k + (L + ASIDE) / WALK > 0:
                    out.append([w["id"], len(out), round(born, 2), round(k, 2), spots, far])
        return about, out

    def step_out(self, k, back, L, far, green, C, busy, longest, before, slow):
        """(the first moment from k on when someone can step onto the road, or after the end if there is none; None, or
        when the green ends that they are too far back for)."""
        never = self.T + 1e4
        while k < self.T + 60:
            was = k
            if green is not None:
                wait = []
                for s, e in green:
                    on = (k - s) % C
                    if e - s >= C or on < e - s - 0.2 and on >= min(slow + back / WALK, e - s - 0.5):
                        wait = [0]
                        break
                    if slow + back / WALK < e - s - 0.2:
                        wait.append((s + slow + back / WALK - k) % C)
                if not wait:                                     # too far back to reach the road while it is green
                    if not green or back <= 0.5:
                        return never, None
                    return never, k + min((e - k) % C for _, e in green) + 0.5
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

    def record(self):
        """Write down what signals that respond to traffic did, as one cycle as long as the whole run."""
        end = self.T + DT
        for j, q in self.live.items():
            C, d = self.warm + self.T + 200, self.J[j]           # with some time over, so that its end does not meet its start
            d["C"], d["periods"], d["stages"], d["base"] = C, {}, [], round(max(c.cycle(self.T) for c in q))
            d["maxed"] = sum(c.maxed for c in q)
            for c in q:
                c.finish(end)
                for x, ws in c.on.items():
                    d["periods"][x] = [(a % C, a % C + b - a) for a, b in ws]
            if len(q) == 1:
                d["stages"] = [(a % C, b - a, k + 1) for a, b, k in q[0].ran]
        for ref in self.lit:
            self.on[ref], self.cyc[ref] = self.lights(ref), self.J[self.net.lanes[ref]["j"]]["C"]

    def run(self):
        """Work it all out. Returns what the window needs to play it."""
        self.cars, self.lines, self.moving = [], {r.feed: [] for r in self.routes.values()}, {i: [] for i in self.routes}
        self.passed, self.delays, self.went = {x: [] for x in self.lanes}, {j: [] for j in self.js}, {}
        self.halts = 0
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
                    c.late, c.tour = t - born, self.tour.get((born, r.id), [])[1:]
                    self.plan_ahead(c)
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
                        c.kept.append(round(c.x + c.at, 2))
                if t % 1 == 0:
                    back = {}                                    # those queuing back past the start of the lane they are going to
                    for c in self.cars:
                        if c.nx and c.x > c.r.len and c.v < 2:
                            back[c.nx.ref] = back.get(c.nx.ref, 0) + 1
                    for x in self.lanes:
                        queues[x].append(sum(1 for c in self.lines[self.net.lanes[x].get("feeder") or x] if c.r.ref == x and c.x < c.r.wait + 1 and c.v < 2) + back.get(x, 0)
                                         + sum(1 for _, r, _k in outside[self.net.lanes[x].get("feeder") or x] if r.ref == x))
            self.step(t)
            gone = lambda c: c.__class__ is Car and not c.nx and c.x - c.len > c.r.after - 4.4
            if any(gone(c) for c in self.cars):
                self.cars = [c for c in self.cars if not gone(c)]
                for d, key in ((self.lines, lambda c: c.r.feed), (self.moving, lambda c: c.r.id)):
                    for k in d:
                        d[k] = [c for c in d[k] if not gone(c)]
            if s % 8 == 0:
                for rid, k in self.moving.items():
                    if any(c.__class__ is Tail for c in k):
                        self.moving[rid] = [c for c in k if c.__class__ is Car or c.x - c.len < self.routes[rid].len + 5]
        self.record()
        self.ways, by = self.trips(shown), {}
        for c in shown:
            by.setdefault(">".join(c.trip), []).append(c)
        walks, people = self.people(by, self.seed)
        mean = lambda q: sum(q) / len(q) if q else 0.0
        waits = [max(q[3] - q[2] - ASIDE / WALK, 0.0) for q in people if q[2] >= 0 and q[3] < self.T + 60]
        gone = sum(map(len, self.delays.values()))
        return {"stops": self.halts / gone if gone else 0.0, "walk_wait": mean(waits), "walked": len(waits), "lost": sum(c.lost for q in self.live.values() for c in q),
                "found": [[round(t, 1), *q] for v in self.live.values() for c in v for t, *q in c.found if t >= 0],
                "det": [[d.ref, d.kind, d.near, d.far, [(round(a, 2), round(b, 2)) for a, b in d.log if b > 0]] for q in self.live.values() for c in q for d in c.det],
                "walks": walks, "people": people, "T": self.T, "ramp": [self.low, self.rise], "dt": DT * KEEP,
                "J": {j: {**d, "delay": mean(self.delays[j]), "lanes": [x for x in self.lanes if self.net.lanes[x]["j"] == j]} for j, d in self.J.items()},
                "unused": self.unused(shown),
                "delay": mean([x for q in self.delays.values() for x in q]), "lanes": self.lanes, "queues": queues, "passed": self.passed,
                "on": self.on, "cyc": self.cyc, "extra": [f for f, k in self.extra.items() if k],
                "routes": {i: {"pts": pts, "zero": zero, "turns": self.turns[i]} for i, (pts, zero) in self.ways.items()},
                "cars": [[c.n, ">".join(c.trip), c.born, c.kept, c.kind] for c in shown]}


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


STEP, SPAN = 0.25, 8           # a track is a point every STEP metres, each the average of SPAN to either side, three times over


class Track:
    """A route as the window needs it: the corners of a car whose front is x metres past the stop line. The bends in the
    line it is drawn with are eased, so that vehicles turn smoothly; the distance along it stays as it was."""

    def __init__(self, pts, zero, S):
        self.p, self.zero, self.S, self.at = [tuple(q) for q in pts], zero, S, [0.0]
        for a, b in zip(self.p, self.p[1:]):
            self.at.append(self.at[-1] + M.dist(a, b) / S)
        n, more, wide = int(self.at[-1] / STEP) + 1, 3 * SPAN, 2 * SPAN + 1
        q = [self.point(i * STEP - zero) for i in range(-more, n + 1 + more)]
        for _ in range(3):
            x, y = (list(itertools.accumulate(v, initial=0.0)) for v in zip(*q))
            q = [((x[i + wide] - x[i]) / wide, (y[i + wide] - y[i]) / wide) for i in range(len(q) - wide + 1)]
        self.p, self.at = q, [i * STEP for i in range(n + 1)]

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


def brief(r):
    """Only the totals of a run, for comparing one with another."""
    return {"delay": r["delay"], "stops": r["stops"], "queue": max((max(q) for q in r["queues"].values()), default=0), "through": sum(map(len, r["passed"].values())),
            "wait": r["walk_wait"], "walked": r["walked"], "lost": r["lost"], "found": r["found"], "cycle": {j: d["base"] for j, d in r["J"].items()}}


def run(m, jid, minutes, seed=1, ctrl=None, level=1.0, short=False, tour=()):
    """As Sim(...).run(), in a process of its own. short: only the totals."""
    try:
        p = subprocess.run([sys.executable, os.path.abspath(__file__)], capture_output=True, text=True, encoding="utf-8",
                           input=json.dumps({"scale": m.S, "items": m.items, "jid": jid, "minutes": minutes, "seed": seed, "ctrl": ctrl, "level": level, "short": short, "tour": tour}),
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        d = json.loads(p.stdout)
    except (OSError, ValueError):                                # no helper to be had: here instead
        r = Sim(m, jid, minutes, seed, ctrl=ctrl, level=level, tour=tour).run()
        return brief(r) if short else r
    if "error" in d:
        raise ValueError(d["error"])
    return d


if __name__ == "__main__":
    d_ = json.loads(sys.stdin.read())
    m_ = M.Model(d_["scale"])
    m_.items = d_["items"]
    try:
        r_ = Sim(m_, d_["jid"], d_["minutes"], d_["seed"], ctrl=d_["ctrl"], level=d_["level"], tour=d_["tour"]).run()
        print(json.dumps(brief(r_) if d_["short"] else r_))
    except ValueError as e_:
        print(json.dumps({"error": str(e_)}))
