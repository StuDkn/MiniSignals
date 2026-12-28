"""Signals that respond to traffic, for the simulation in sim.py: detectors, and the controllers that act on them.

A controller knows only what its detectors and push buttons tell it, never where the vehicles really are. It decides
when to change stage; the intergreens, least greens and phase delays are those of the junction's plan. What it did is
kept as one long list of greens, so that whatever plays the traffic can show it as it does a fixed-time plan.

A junction's settings for it are kept in its item, inside "anim":
  ctrl  "va" for vehicle actuation, "plan" for signals that look ahead; left out for the fixed times of its plan
  det   {"*": [{"k": "loop", "at": 12, "long": 2, "ext": 1.5}, ...], "A1.1": [...]} the detectors of every lane, or of
        one lane in place of those: at is metres from the stop line to the near end, long how far it reaches back from there,
        and ext the seconds of green that a vehicle on it asks for, counted from when it leaves
  max   {"0": [30, 20, 6]} the longest green of each stage in a stream, counted from when another stage is wanted
  look  {"det": {...}, "wait": 90, "walk": 1} for signals that look ahead: their own detectors, kept as in det; the longest wait in
        seconds for anyone who has asked; and how many vehicles one waiting walker counts for
  fault {"*": {"k": "on", "w": "far"}, "A1.1": {...}} detectors that go wrong when the animation starts: stuck on, off (dead), or
        miss (some vehicles); of the nearest (near), the furthest (far) or all in the lane. The controllers are not told.
  watch 0 for controllers that do not check their detectors; left out, they do
"""
import itertools
import math
import random

import signals as G

KINDS = {"loop": ("Loop", 2.0, 1.5), "mag": ("Magnetometer", 0.5, 1.5),      # name, how far it reaches in metres, seconds of green
         "radar": ("Radar", 39.0, 0.5), "video": ("Video", 39.0, 0.5), "track": ("Tracking", 39.0, 0.5)}
ZONES = ("radar", "video", "track")                              # those that cover a length of road
FAULTS = {"on": "Stuck on", "off": "Dead", "miss": "Misses some"}
WHICH = {"near": "Nearest", "far": "Furthest", "all": "All"}
MISSED = 0.3                       # the share of vehicles that a detector that misses some does not see
TRACK = 149                        # metres that tracking radar looks up the road for signals that look ahead
MOVING = 4 / 3.6                   # m/s below which radar does not see a vehicle
SETS = {"loop": [("loop", 12), ("loop", 25), ("loop", 39)], "mag": [("mag", 12), ("mag", 25), ("mag", 39)],      # the usual places at 30 mph
        "radar": [("radar", 1)], "video": [("video", 1)], "track": [("track", 1)]}
AHEAD = 100                        # metres back that signals which look ahead have their first detector; the other is at the stop line
MOST, FURTHEST = 4, 200            # detectors in a lane, and metres from the stop line
CALL = 3.0                         # seconds a vehicle stands on a detector before it asks for its lane's arrow as well
STUCK = 60.0                       # seconds of green a detector may stay on without a break before it is not believed
NEAR = 15.0                        # a lane with a good detector this near the stop line is not overlooked, whatever the others do
LOST = 60.0                        # seconds a vehicle waits unseen at a red before it is let go all the same
ROW_TIME = 0.6                     # seconds between two walkers, one behind the other
ROOM = 1.3                         # the longest green, over the plan's own, when none is typed in
NAMES = {"fixed": "Fixed time", "va": "Vehicle actuated", "plan": "Look-ahead"}
WAIT, WALK = 90, 1                 # the usual longest wait, and vehicles that a walker counts for in heavy traffic
PATIENCE = 20.0                    # after this many seconds: less before, and more after
FREE = 2.0                         # how much more a walker counts for while queues clear in their greens; none more once half of them do not
CRUISE = 0.9                       # how fast vehicles are taken to drive up, as a share of the lane's speed
STOP = 6.0                         # seconds of delay that a stop counts for
LINE = 5.0                         # a detector this near the stop line, in metres, sees vehicles leave


def make(k, at): return {"k": k, "at": at, "long": KINDS[k][1], "ext": KINDS[k][2]}
def usual(k="loop", mode="va"):
    """A lane's detectors in their usual places."""
    if mode == "plan" and k == "track":                          # one follows them all the way
        return [{**make(k, 1), "long": TRACK}]
    if mode == "plan":                                           # short ones, so that vehicles can be counted
        return [{**make(k, at), "long": min(KINDS[k][1], 2.0)} for at in (1, AHEAD)]
    return [make(*q) for q in SETS[k]]


def looks(j):
    """The settings of a junction for signals that look ahead."""
    return {"det": {}, "wait": WAIT, "walk": WALK, **j.get("anim", {}).get("look", {})}


def detectors(j, ref, mode="va"):
    """The detectors of a lane, as set for the junction."""
    d = looks(j)["det"] if mode == "plan" else j.get("anim", {}).get("det", {})
    return d[ref] if ref in d else d["*"] if "*" in d else usual(mode=mode)


def fault(an, ref):
    """What goes wrong with a lane's detectors, or None."""
    q = an.get("fault", {})
    f = q.get(ref, q.get("*"))
    return f if f and f.get("k") in FAULTS else None


def fit(ds, an, seed=0):
    """Give the detectors of one lane the fault set for it."""
    f = ds and fault(an, ds[0].ref)
    by = sorted(ds, key=lambda d: d.near)
    for d in {"near": by[:1], "far": by[-1:]}.get(f["w"], by) if f else []:
        d.fault = f["k"]
    for i, d in enumerate(by):
        d.rnd = random.Random("%s %s %d" % (seed, d.ref, i))
    return ds


def reach(net, ref, start=1e9):
    """How far back from its stop line a lane goes: a short lane to where it leaves the long one."""
    x = net.lanes[ref]
    l, arm = x["l"], x["arm"]
    return min(start, l["short"] + 4.0 if x.get("feeder") else G.M.length(G.M.clean(arm["pts"])) / net.m.S - l["back"])


def longest(net, jid, i=0):
    """The longest green of each stage in a stream: those typed in, or some more than the plan's own."""
    s, kept = G.streams(net.plan(jid))[i], net.m.get(jid).get("anim", {}).get("max", {}).get(str(i), [])
    if len(kept) == len(s["stages"]):
        return list(kept)
    return [max(int(round(g * ROOM)), l) for g, l in zip(s["green"], net.least(jid, i))]


class Detector:
    """One detector in one lane."""

    def __init__(self, ref, d, far):
        self.ref, self.kind, self.ext = ref, d["k"], d["ext"]
        self.near = min(d["at"], max(far - 1.0, 0.0))            # none beyond the start of the lane
        self.far = min(self.near + max(d["long"], 0.1), far)
        self.since, self.log = None, []                          # on since when; every time it was on
        self.fault, self.rnd, self.there, self.skip = None, random.Random(ref), False, False      # what is wrong with it, which nobody is told
        self.n, self.last, self.tracks, self.missed = 0, None, [], {}      # vehicles it saw, or times it came on; when it last changed; [(who, front, speed)]
        self.known, self.still, self.drop = {}, {}, set()        # tracking radar: where each one was; who was behind one that stands still, and when they drove through it; those that cannot be vehicles

    def look(self, cars, t, who=()):
        """See who is on it. cars: [(front, back, speed)] of those in its lane. who: the names tracking radar gives them."""
        on = any(x > -self.far and b < -self.near and (self.kind != "radar" or v > MOVING) for x, b, v in cars)
        bad = self.fault if t >= 0 else None
        if self.kind == "track":
            new = self.follow(cars, who, bad, t)
            self.n += new
            on = bool(self.tracks)
            if new:
                self.last = t
        elif bad == "miss":
            if on and not self.there:
                self.skip = self.rnd.random() < MISSED
            self.there, on = on, on and not self.skip
        if self.kind != "track":
            on = bad == "on" or on and bad != "off"
        if on != (self.since is not None):
            self.last, self.n = t, self.n + (on and self.kind != "track")
        if on and self.since is None:
            self.since = t
        elif not on and self.since is not None:
            self.log.append((self.since, t))
            self.since = None
        return on

    def follow(self, cars, who, bad, t):
        """Tracking radar: where each vehicle is and how fast it goes, a little out each time. Returns how many are new."""
        self.tracks = [("echo", -self.near - 0.5, 0.0)] if bad == "on" else []      # one that is not there, and never goes away
        if bad != "off":
            for n, (x, b, v) in zip(who, cars):
                if x > -self.far and b < -self.near:
                    if bad and self.missed.setdefault(n, self.rnd.random() < MISSED):
                        continue
                    self.tracks.append((n, x + self.rnd.gauss(0, 0.7), max(v * self.rnd.gauss(1, 0.03), 0.0)))
        now = {n: x for n, x, _ in self.tracks}
        for n, x, v in self.tracks:                              # a vehicle that others keep driving through, green after green, is none
            if v > 0.5:
                self.still.pop(n, None)
                continue
            behind, past = self.still.setdefault(n, (set(), []))
            past += [t for y in behind if y not in now and self.known.get(y, -1e9) > x]
            behind.update(y for y, z in now.items() if z < x - 6)
            behind &= set(now)
        new = sum(n not in self.known for n in now)
        self.known, self.still = now, {n: q for n, q in self.still.items() if n in now}
        self.tracks = [q for q in self.tracks if q[0] not in self.drop]
        return new


class Actuated:
    """Vehicle actuation of one stage stream. A stage is held while vehicles keep coming, until a gap or its longest green,
    and only stages that somebody has asked for are run."""

    def __init__(self, sim, jid, i, detectors, buttons):
        net = self.net = sim.net
        self.sim, self.jid, p = sim, jid, net.plan(jid)
        self.ph, self.ig, s = net.phases(jid), net.intergreens(jid), G.streams(p)[i]
        self.stages = [[x for x in q if x in self.ph and G.stream_of(p, x) == i] for q in s["stages"]]
        self.late = [G.late(s, k) for k in range(len(self.stages))]
        self.min = {x: net.minimum(jid, x, self.ph) for x in self.ph}
        self.max = longest(net, jid, i)
        self.walk = {x for x in self.ph if self.ph[x]["type"] == "ped"}
        mine = {x for q in self.stages for x in q}
        self.lanes = {r: [x for x in (net.lanes[r]["l"]["ph"], net.lanes[r]["l"].get("ar")) if x in mine] for r in sim.lanes if net.lanes[r]["j"] == jid}
        self.lanes = {r: q for r, q in self.lanes.items() if q}
        self.det = [d for d in detectors if d.ref in self.lanes]
        self.buttons = {w: [ph, list(q), 0, abreast] for w, (ph, q, abreast) in buttons.items() if ph in mine}      # crossing: its phase, when people reach it, how many have, and how many can stand side by side
        t = -sim.warm
        self.cur, self.since, self.next, self.wanted = 0, t, None, None      # wanted: since when another stage has been
        self.green, self.ended, self.start, self.stop = {x: t for x in self.stages[0]}, {}, {}, {}
        self.asked = mine - set(self.green)                      # as a controller does when it is switched on
        self.ext, self.held, self.stuck = {x: t for x in mine}, {r: 0.0 for r in self.lanes}, {}
        self.watch, self.t0, self.greens = sim.own[jid].get("watch", 1), t, s["green"]
        self.bad, self.held_on, self.odd, self.found = {}, {}, {}, []      # detectors not to be believed; seconds on in a green, and seconds that make no sense; every fault noticed
        self.by = {r: sorted((d for d in self.det if d.ref == r), key=lambda d: d.near) for r in self.lanes}
        self.on, self.ran, self.lost, self.maxed = {x: [] for x in mine}, [], 0, 0

    # -- what it is told
    def sense(self, t):
        """Read the detectors and the push buttons."""
        seen = {}
        for d in self.det:
            on = d.look(self.sim.on_lane(d.ref), t, self.sim.names(d.ref) if d.kind == "track" else ())
            if on and d not in self.bad:
                seen[d.ref] = max(seen.get(d.ref, 0.0), t - d.since)
                for x in self.lanes[d.ref]:
                    if x in self.green:
                        self.ext[x] = max(self.ext[x], t + d.ext)
        for r, q in self.lanes.items():
            go = [x for x in q if x in self.green]
            if r in seen and not go:
                self.asked.add(q[0])
            if len(q) > 1 and q[1] not in self.green:            # an arrow, for those still standing there
                if seen.get(r, 0.0) >= CALL:
                    self.asked.add(q[1])
                elif go:
                    self.asked.discard(q[1])
        for b in self.buttons.values():
            while b[2] < len(b[1]) and b[1][b[2]] <= t:
                b[2] += 1
                if b[0] not in self.green:
                    self.asked.add(b[0])
        if self.watch:
            if not t * 2 % 1:
                self.check(t)
            self.manage(t)
        self.unseen(t)

    def check(self, t):
        """Look for detectors that cannot be right, twice a second, from nothing but what they and the others in the lane say.
        One that changes again is believed again."""
        for r, ds in self.by.items():
            start = min([self.green[x] for x in self.lanes[r] if x in self.green], default=None)
            for d in ds:
                for n in [n for n, (_, q) in d.still.items() if len(q) >= 3 and q[-1] - q[0] >= 60 and n not in d.drop]:
                    d.drop.add(n)                                # the rest of what it says still holds
                    self.found.append((t, d.ref, d.near, "echo"))
                if d.last is not None and d.last > self.bad.get(d, (1e9, ""))[0]:
                    del self.bad[d]
                if d.last is None or d.last > t - 0.5:
                    self.held_on[d] = self.odd[d] = 0.0
                if d in self.bad:
                    continue
                if d.since is not None and start is not None:
                    self.held_on[d] = self.held_on.get(d, 0.0) + 0.5
                    # a queue that reaches back to here cannot leave the road in front of it empty, once it is moving
                    clear = any(o.near < d.near - 5 and o not in self.bad and o.since is None and start < (o.last or -1e9) < t - 4 for o in ds)
                    self.odd[d] = self.odd.get(d, 0.0) + 0.5 * clear
                    if self.odd[d] >= 8 or self.held_on[d] >= (STUCK if d.kind not in ZONES else 3 * STUCK):
                        self.doubt(d, "on", t)
                elif d.since is None and d.n >= 3:
                    quiet = t - d.last
                    if quiet >= max(120, 10 * (d.last - self.t0) / d.n):
                        self.doubt(d, "off", t)
                    elif quiet >= 30:                            # the others in the lane keep seeing vehicles
                        for o in ds:
                            if o is not d and o not in self.bad and o.n >= 10 and o.kind not in ZONES and sum(a > d.last for a, _ in o.log[-60:]) * min(d.n / o.n, 1) >= 10:
                                self.doubt(d, "off", t)
                                break

    def doubt(self, d, how, t):
        self.bad[d] = t, how
        self.found.append((t, d.ref, d.near, how))

    def blind(self, r):
        """Whether none of a lane's detectors can be believed."""
        return bool(self.by[r]) and all(d in self.bad for d in self.by[r])

    def manage(self, t):
        """Do without the detectors that are not believed: a lane that could be overlooked is asked for every time, and one with
        none left has the green of the plan."""
        for r in {d.ref for d in self.bad}:
            q, ds = self.lanes[r], [d for d in self.by[r] if d not in self.bad]
            if ds and ds[0].near <= NEAR:
                continue
            go = [x for x in q if x in self.green]
            if not go:
                self.asked.update(q[:1] if ds else q)
            if not ds:
                for x in go:
                    self.ext[x] = max(self.ext[x], self.green[x] + self.greens[self.cur])

    def unseen(self, t):
        """Someone waiting at a red that no detector saw would wait for ever: let them go, and count them."""
        still = {}
        for r, q in self.lanes.items():
            if any(x in self.green or x in self.asked for x in q):
                continue
            if any(-15 < x < 0.5 and v < 0.3 for x, _, v in self.sim.on_lane(r)):
                still[r] = self.stuck.get(r, t)
                if t - still[r] >= LOST:
                    self.asked.add(q[0])
                    self.lost += t >= 0
        self.stuck = still

    # -- what it does
    def tick(self, t):
        self.sense(t)
        if self.next is not None:
            for x in [x for x, at in self.stop.items() if t >= at]:
                del self.stop[x]
                self.close(x, t)
            for x in [x for x, at in self.start.items() if t >= at]:
                del self.start[x]
                self.open(x, t)
            if t < self.ready:
                return
            self.cur, self.since, self.next, self.wanted = self.next, t, None, None
        order = [(self.cur + n) % len(self.stages) for n in range(1, len(self.stages))]
        here = self.stages[self.cur]
        others = [k for k in order if any(x in self.asked and x not in here for x in self.stages[k])]
        if others and self.wanted is None:
            self.wanted = t
        if not others:
            self.wanted = None
        left = 1e9 if self.wanted is None else self.max[self.cur] - (t - max(self.wanted, self.since))
        for x in here:                                           # walkers who share a running stage join it, if there is time left
            if x in self.asked and x not in self.green and left >= self.min[x] and t >= self.clear(x, self.ended):
                self.open(x, t)
        if others:                                               # or nobody else is waiting: rest here
            self.decide(others, left, t)

    def going(self, to):
        """The phases that stop when this stage gives way to another."""
        return [x for x in self.stages[self.cur] if x in self.green and x not in self.stages[to]]

    def may(self, to, t):
        """Whether everything that would stop has had its least green."""
        return t - self.since >= 1 and all(t - self.green[x] >= self.min[x] for x in self.going(to))

    def decide(self, others, left, t):
        """Leave this stage if it is time to. others: the stages asked for, in order; left: seconds of its longest green."""
        to = others[0]
        if not self.may(to, t):
            return
        coming = [x for x in self.going(to) if x not in self.walk and self.ext[x] > t]
        if coming and left > 0:
            return
        self.maxed += bool(coming) and t >= 0
        self.change(to, t, coming)

    def clear(self, y, ended):
        """When a phase may start, after those that conflict with it have ended."""
        return max([ended[x] + v for (x, z), v in self.ig.items() if z == y and x in ended], default=-1e9)

    def change(self, to, t, cut=()):
        """Leave this stage for another. cut: the phases stopped with vehicles still coming, which ask to come back."""
        a, b = self.stages[self.cur], self.stages[to]
        late = self.late[self.cur] if to == (self.cur + 1) % len(self.stages) else {}
        self.ran.append((self.since, t, self.cur))
        self.stop = {x: t + late.get(x, 0) for x in a if x not in b and x in self.green}
        over = {**self.ended, **self.stop}
        self.start = {y: max(t, self.clear(y, over)) + late.get(y, 0)
                      for y in b if y not in self.green and (y not in self.walk or y in self.asked)}
        self.next, self.ready = to, max([t, *self.stop.values(), *self.start.values()])
        self.asked.update(cut)
        for x in [x for x, at in self.stop.items() if t >= at]:
            del self.stop[x]
            self.close(x, t)

    def open(self, x, t):
        self.green[x], self.ext[x] = t, t
        self.asked.discard(x)

    def close(self, x, t):
        self.on[x].append((self.green.pop(x), t))
        if x in self.walk:                                       # those too late, or too far back in a crowd, to step out press again
            for ph, q, n, abreast in self.buttons.values():
                rows = sum(k > self.ended.get(x, -1e9) for k in q[:n]) / (2 * abreast)
                if ph == x and n and q[n - 1] > t - 3 - ROW_TIME * rows:
                    self.asked.add(x)
        self.ended[x] = t

    def finish(self, t):
        """The end of the run: close what is still open."""
        for x, a in self.green.items():
            self.on[x].append((a, t))
        if self.next is None:
            self.ran.append((self.since, t, self.cur))
        for d in self.det:
            if d.since is not None:
                d.log.append((d.since, t))
                d.since = None

    def cycle(self, T):
        """The average time between two starts of the stage that runs most often, once the traffic is settled."""
        by = {}
        for a, _, k in self.ran:
            if a >= 0:
                by.setdefault(k, []).append(a)
        q = max(by.values(), key=len, default=[])
        return (q[-1] - q[0]) / (len(q) - 1) if len(q) > 1 else float(T)


class Lane:
    """What signals that look ahead believe about one lane: when each vehicle in it would be at the stop line."""

    def __init__(self, dets, headway, speed, t):
        by = sorted(dets, key=lambda d: d.near)
        self.track = next((d for d in by if d.kind == "track"), None)
        rest = [d for d in by if d is not self.track] or by
        self.up, self.line = rest[-1], rest[0] if len(rest) > 1 and rest[0].near <= LINE else None
        if self.track:
            self.line = next((d for d in rest if d is not self.track and d.near <= LINE), None)
        self.h, self.v, self.q, self.out, self.count, self.was = headway, speed, [], t, 0, {}
        self.due, self.more, self.t0, self.rate0 = {}, 0.0, t, None      # who tracking radar follows, and when they would arrive; part of a vehicle reckoned

    def rate(self, t):
        """Vehicles a second: as counted, or as it was before the detector went wrong."""
        return self.count / max(t - self.t0 + 20, 60) if self.rate0 is None else self.rate0

    def follow(self, t):
        """Take the vehicles from tracking radar: each one's time is settled while it drives freely, and kept once it is held up."""
        now = {}
        for n, x, v in self.track.tracks:
            if n not in self.due:
                self.count += 1
            if n not in self.due or v > 0.6 * self.v and x < -5:
                now[n] = t + max(-x, 0.0) / max(v, 0.6 * self.v)
                if n in self.due and self.due[n] < t:
                    now[n] = self.due[n]
            else:
                now[n] = self.due[n]
        if any(n not in now for n in self.due):
            self.out = t
        self.due, self.q = now, sorted(now.values())

    def guess(self, t, gone):
        """Nothing sees them come: add them at the usual rate, some more if nothing sees them leave either."""
        self.more += self.rate(t) * 0.25 * (1.2 if gone else 1.0)
        while self.more >= 1:
            self.more -= 1
            self.q.append(t + self.up.far / self.v)

    def edge(self, d):
        """+1 when a detector has just come on, -1 when it has just gone off."""
        a, b = self.was.get(d, False), d.since is not None
        self.was[d] = b
        return b - a

    def pace(self, t):
        """Seconds between vehicles leaving: longer than usual when the first one is held up, for as long again as it has been."""
        return max(self.h, t - self.out) if self.q and self.q[0] < t and t - self.out > 2 * self.h + 1 else self.h


class Planner(Actuated):
    """Signals that look ahead. Every half second they play forward what would happen if this stage ended now, or after each
    vehicle that is on its way, with the other stages in each order, and take the one with the least delay, stops and
    waiting on foot. A green is only ever held for a vehicle that has been seen, not for one that might come."""

    def __init__(self, sim, jid, i, detectors, buttons):
        super().__init__(sim, jid, i, detectors, buttons)
        look = looks({"anim": sim.own[jid]})
        self.max = [1e6] * len(self.stages)                      # the longest wait does that work here
        self.most = look["wait"]
        self.weight, self.full = look["walk"], 0.0      # full: how often of late a queue did not clear in its green
        self.book = {}
        for r in self.lanes:
            mine = [d for d in self.det if d.ref == r]
            if mine:
                self.book[r] = Lane(mine, G.HOUR / (self.net.lanes[r]["s"] or 1900.0), G.M.SPEED * 0.44704 * CRUISE, self.t0)
        self.feeds = {r: self.net.lanes[r].get("feeder") for r in self.book}
        self.where = [[r for r, q in self.lanes.items() if r in self.book and set(q) & set(s)] for s in self.stages]      # the lanes each stage serves
        self.feet = [[x for x in s if x in self.walk] for s in self.stages]
        self.least = [max([self.min[x] for x in s] or [1]) for s in self.stages]
        self.cap = [max(g * 1.5, 10.0) for g in G.streams(self.net.plan(jid))[i]["green"]]
        self.gaps = {(a, b): max([self.ig.get((x, y), 0) for x in self.stages[a] if x not in self.stages[b] for y in self.stages[b] if y not in self.stages[a]] + [1])
                     for a in range(len(self.stages)) for b in range(len(self.stages))}
        self.red = {x: self.t0 for x in self.asked}              # since when each phase that is asked for has been waiting

    def sense(self, t):
        super().sense(t)
        for r, b in self.book.items():
            at = max([self.green[x] for x in self.lanes[r] if x in self.green], default=None)
            if b.track and b.track not in self.bad:
                b.rate0 = None
                b.follow(t)
                long = self.book.get(self.feeds[r])
                if long and long.track:                          # those that turned out of the long lane are no longer in it
                    for n in b.due:
                        if long.due.pop(n, None) is not None:
                            long.q = sorted(long.due.values())
                if at is not None:
                    b.out = max(b.out, at + G.START - b.h)
                elif b.q:
                    self.asked.add(self.lanes[r][0])
                continue
            seer = b.track if b.up is b.track or b.up is b.line else b.up
            lost = seer is not None and seer in self.bad
            if lost and b.rate0 is None:                         # it has just been found out: forget what it said
                b.rate0, b.q, b.due = max(b.count / max(seer.last - self.t0 + 20, 60), 0.01), [], {}
            elif not lost:
                b.rate0 = None
            line = b.line if b.line not in self.bad else None
            come = b.edge(b.up) if b.up is not b.line and not lost else 0
            if lost:
                b.guess(t, line is None)
            if come > 0:                                         # one more on its way
                due = t + b.up.far / b.v
                b.q.append(due)
                b.count += 1
                long = self.book.get(self.feeds[r])
                if long and long.q and long.up.far > b.up.far:   # it was counted in the long lane before it turned out of it
                    long.q.remove(min(long.q, key=lambda a: abs(a - due)))
            if b.up.since is not None and not lost and b.up not in self.bad and t - b.up.since > CALL and at is None:       # the queue stands back to there
                b.q = [t - 1.0] * max(int(b.up.near / G.M.PCU) - len(b.q), 0) + b.q
            if line:
                gone = b.edge(line)
                if gone > 0 and not b.q:                         # nobody saw it come
                    b.q.append(t)
                if gone < 0:
                    b.q[:1], b.out = [], t
            elif at is not None and b.q and t >= max(b.q[0], b.out + b.h, at + G.START):      # nothing sees them leave, so reckon it
                b.q[:1], b.out = [], t
            if at is not None:
                b.out = max(b.out, at + G.START - b.h)
                if t - max(b.out, at + G.START) > (3 if lost else 6) and not (line and line.since is not None):
                    b.q = [a for a in b.q if a > t - 4]          # the count had drifted: there is no queue left
            elif b.q:
                self.asked.add(self.lanes[r][0])
        for x in self.asked:
            self.red.setdefault(x, t)
        for x in [x for x in self.red if x not in self.asked]:
            del self.red[x]

    def ahead(self, t):
        """{lane: when each vehicle would reach the stop line}: those seen, then more at the lane's usual rate."""
        out = {}
        for r, b in self.book.items():
            a = sorted(b.q)
            rate = b.rate(t)
            if rate > 0:
                u = t + b.up.far / b.v + 0.5 / rate
                while u < t + 50:
                    a.append(u)
                    u += 1 / rate
            out[r] = a
        return out

    def foot(self, w):
        """What a wait on foot counts for, in seconds of vehicle delay: more for each second the longer it has been."""
        return self.weight * (1 + FREE * max(1 - 2 * self.full, 0.0)) * w * w / (2 * PATIENCE)

    def cost(self, t, e, order, come, pace, best):
        """The delay, stops and waiting on foot if this stage ends e seconds from now and the others follow in order."""
        at, total, now, k = {r: 0 for r in come}, 0.0, t, self.cur
        last = {r: self.book[r].out for r in come}
        feet = {x: self.red[x] for x in self.red if x in self.walk}
        left, before, end = sum(map(len, come.values())), set(self.where[k]), t + e
        for turn in range(14):
            lanes = self.where[k]
            if turn:                                             # long enough to clear what is waiting
                for x in self.feet[k]:
                    if x in feet:
                        total += self.foot(now - feet.pop(x))
                end = now + self.least[k]
                for r in lanes:
                    a, j, h = come[r], at[r], pace[r]
                    d = max(last[r], now + G.START - h if r not in before else 0)
                    while j < len(a) and a[j] <= d + h:
                        d = max(a[j], d + h)
                        j += 1
                    end = max(end, min(d, now + self.cap[k]))
                for r in lanes:
                    if r not in before:
                        last[r] = max(last[r], now + G.START - pace[r])
            for r in lanes:
                a, j, d, h = come[r], at[r], last[r], pace[r]
                while j < len(a):
                    x = max(a[j], d + h)
                    if x > end:
                        break
                    w = x - a[j]
                    total += w + (STOP if w > 1.5 else 0.0)
                    d, j, left = x, j + 1, left - 1
                at[r], last[r] = j, d
            if total > best or not left and not feet:
                return total
            wants = lambda q, by: any(x in feet for x in self.feet[q]) or any(at[r] < len(come[r]) and come[r][at[r]] <= by for r in self.where[q])
            to = None if turn else order[0]
            while to is None:                                    # the next that somebody is waiting for, or soon will be
                to = next((q for q in order if wants(q, end + 3)), None)
                if to is None:
                    end = min(come[r][at[r]] for r in come if at[r] < len(come[r]))
            order = order[order.index(to) + 1:] + order[:order.index(to) + 1]
            before = set(lanes) & set(self.where[to])
            now, k = end + (self.gaps[k, to] if to != k else 0), to
        return total + sum(max(end - a, 0) + 20 for r in come for a in come[r][at[r]:]) + sum(self.foot(end - a + 20) for a in feet.values())

    def decide(self, others, left, t):
        if t * 2 % 1:
            return                                               # twice a second is enough
        free = [k for k in others if self.may(k, t)]
        if not free:
            return
        long = {k: max(t - self.red[x] for x in self.stages[k] if x in self.red) for k in free if any(x in self.red and x not in self.green for x in self.stages[k])}
        late = max(long, key=long.get, default=None)
        if late is not None and long[late] >= self.most:         # nobody waits longer than this
            self.maxed += t >= 0
            return self.change(late, t, self.cut(late, t))
        come, lanes = self.ahead(t), self.where[self.cur]
        pace = {r: self.book[r].pace(t) if r in lanes else self.book[r].h for r in come}
        ends = {0.0}
        for r in lanes:                                          # only as long as takes a vehicle that has been seen
            d = self.book[r].out
            for a in sorted(self.book[r].q):
                d = max(a, d + pace[r], t)
                ends.add(math.ceil((d - t + 0.3) * 2) / 2)
        ends = sorted(e for e in ends if e <= 30)
        ends = ends if len(ends) < 10 else ends[:3] + ends[3::max(1, len(ends) // 6)]
        rest = [k for k in range(len(self.stages)) if k != self.cur and k not in others]
        ways = itertools.permutations(others) if len(others) < 4 else [others[n:] + others[:n] for n in range(len(others))]
        best, pick = 1e18, None
        for o in ways:
            order = [*o, self.cur, *rest]
            for e in ends:
                if e or o[0] in free:
                    c = self.cost(t, e, order, come, pace, best)
                    if c < best - 1e-6:
                        best, pick = c, (e, o[0])
        if pick and not pick[0]:
            self.change(pick[1], t, self.cut(pick[1], t))

    def cut(self, to, t):
        """The phases that stop with vehicles still in their lanes."""
        gone = set(self.going(to))
        for r in self.where[self.cur]:
            if self.lanes[r][0] in gone:
                self.full += 0.15 * ((sum(a < t - 5 for a in self.book[r].q) >= 2) - self.full)
        return [q[0] for r, q in self.lanes.items() if q[0] in gone and r in self.book and self.book[r].q]


RUNS = {"va": Actuated, "plan": Planner}
