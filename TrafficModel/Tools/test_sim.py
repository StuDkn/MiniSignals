"""Checks of the animation: cars get through at about the rate the calculation gives, stop at red, wait for gaps,
and never run into each other.   python3 Tools/test_sim.py"""
import contextlib, io, math, os, sys
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import model as M, signals as G, sim
from make_test import roundabout, sample, tee
from make_links import linked


def cases():
    """The sample crossroads, and the two LinSig 3 junctions."""
    m = sample(); m.get("C2")["gw"] = ["C3", "C4"]
    n = G.Net(m); p = n.plan("J1")
    p["stages"] = n.suggest("J1"); p["green"] = n.least("J1"); p["green"] = n.tune("J1", 100)[0][0]
    yield "sample", m
    with contextlib.redirect_stdout(io.StringIO()):
        import test_linsig3 as L
    for name, rows, (m, at, conn) in (("one", L.ONE, L.build(L.LANES1, ["ACHJ", "BD", "EFGI"], L.IG1, {"H": 0, "G": 1, "J": 2, "I": 3})),
                                      ("two", L.TWO, L.build(L.LANES2, ["AB", "AE", "CD"], L.IG2, {}))):
        od, green, lanes = rows[1]
        for (a, t), c in conn.items():
            c["flow"] = od[a][(a + L.TURN[t]) % 4]
        for k, (sat, _) in lanes.items():
            for z, s in zip(k.split("+"), sat):
                m.lane(at[z])[1]["s"] = s
        m.get("J1")["sig"]["green"] = list(green)
        yield name, m


def spine(track, x, S):
    """The front and back of a car."""
    (_, f, u, long, _), = track.bodies(x, "car")
    return f, M.add(f, u, -long * S)


def box(f, u, long, wide, S, side=0.2, end=0.15):
    """The corners of a body in metres, a little inside its paint."""
    f, l = (f[0] / S, f[1] / S), M.left(u)
    return [M.add(M.add(f, u, -k), l, s * (wide / 2 - side)) for k, s in ((end, 1), (end, -1), (long - end, -1), (long - end, 1))]


def deep(p, q):
    """How far two boxes are into each other, in metres."""
    best = 99.0
    for a in (p, q):
        for i in (0, 1):
            n = M.unit(M.sub(a[i + 1], a[i])); u, v = [M.dot(k, n) for k in p], [M.dot(k, n) for k in q]
            best = min(best, max(u) - min(v), max(v) - min(u))
    return max(best, 0.0)


def touching(r, S):
    """{(car, car): (metres into each other, when, one, the other)} for all vehicles, at every moment kept."""
    tr, now, hits = {i: sim.Track(x["pts"], x["zero"], S) for i, x in r["routes"].items()}, {}, {}
    for n, i, t0, k, kind in r["cars"]:
        for j, x in enumerate(k):
            now.setdefault(round((t0 + j * r["dt"]) * 2), []).append((n, i, x, kind))
    for t, cs in now.items():
        bs, near = [], {}
        for c in cs:
            for _, f, u, long, wide in tr[c[1]].bodies(c[2], c[3]):
                m = M.add(f, u, -long / 2 * S); g = int(m[0] / S // 18), int(m[1] / S // 18)
                for q in (q for a in (-1, 0, 1) for b in (-1, 0, 1) for q in near.get((g[0] + a, g[1] + b), ())):
                    if q[0][0] != c[0] and M.dist(q[2], m) / S < (q[3] + long) / 2 + 1.5:
                        d, k = deep(q[1], box(f, u, long, wide, S)), (min(c[0], q[0][0]), max(c[0], q[0][0]))
                        if d > hits.get(k, (0,))[0]:
                            hits[k] = d, t / 2, q[0], c
                bs.append((g, (c, box(f, u, long, wide, S), m, long)))
            while bs:
                g, b = bs.pop(); near.setdefault(g, []).append(b)
    return hits


def shared():
    """A crossroads where one lane on each arm has every way out, so that vehicles follow others that turn off."""
    m, c = M.Model(1.0), {}
    turn = lambda p, k: [(x, y), (-y, x), (-x, -y), (y, -x)][k] if (x := p[0], y := p[1]) else p
    for k in range(4):
        m.add_arm([turn(p, k) for p in ((-13, 3.7), (-90, 3.7))], "in", [3.6])
        m.add_arm([turn(p, k) for p in ((-13, -3.7), (-90, -3.7))], "out", [3.6])
    for k in range(4):
        for z in (1, 2, 3):
            c[k, z] = m.add_conn("A%d.1" % (2 * k + 1), "A%d.1" % (2 * ((k + z) % 4) + 2)); c[k, z]["flow"] = 90
    for k in range(4):
        c[k, 1]["gw"] = [c[(k + 2) % 4, 2]["id"], c[(k + 2) % 4, 3]["id"]]      # right turners wait for those opposite
        m.lane("A%d.1" % (2 * k + 1))[1]["ph"] = "AB"[k % 2]
    n = G.Net(m); p = n.plan("J1"); p["stages"] = n.suggest("J1"); p["green"] = n.least("J1"); p["green"] = n.tune("J1", 80)[0][0]
    return m


def solid(a):
    """No vehicle of any kind drives into another. A long one's trailer may just brush the lane beside it in a bend."""
    name, m, anim, seed = a
    r = sim.Sim(m, "J1", 15, seed, None, anim).run()
    h = [v for v in touching(r, m.S).values() if v[0] > (0.5 if anim else 0.3) and not (name == "sample" and {v[2][1], v[3][1]} == {"C3", "C4"})]
    return "%s, run %d%s: %d vehicles, %d in another's place" % (name, seed, " with long ones" if anim else "", len(r["cars"]), len(h)), not h and len(r["cars"]) > 100


def yielding(a):
    """Right turners wait for everyone opposite that they cross or join, also where only the ahead movement was picked."""
    seed, few = a
    m = shared(); turns = [c for c in m.kind("conn") if m.turn(c) == "R"]
    for c in turns:
        assert len(c["gw"]) == 2 == len(m.opposers(c))
        if few:
            c["gw"] = [o for o in c["gw"] if m.turn(m.get(o)) != "L"]; assert len(c["gw"]) == 1
    s = sim.Sim(m, "J1", 15, seed)
    held, far, step = set(), 0, s.step
    def watch(t):
        for c in turns:
            for x in s.moving[c["id"]]:
                if x.go and x.x > s.routes[c["id"]].wait + 1 and x.x - x.len < s.routes[c["id"]].len:
                    for o in (q["id"] for q in m.opposers(c)):
                        for v in s.moving[o]:
                            if v.go and 1 < v.x < s.meet[c["id"], o][1] and v.v < 1.5 and s.light(v.r.ref, t)[0] == "G":
                                b = s.leader(v, s.lines[v.r.feed])
                                if not (b and b.x - b.space - v.x < 4):              # not in a queue of its own
                                    held.add((x.n, v.n))
        step(t)
    s.step = watch; n = len(s.run()["cars"])
    return "giving way, run %d%s: %d vehicles, %d opposite stopped on their green by a turner" % (seed, ", only ahead picked" if few else "", n, len(held)), not held


def normal(a):
    """The model's own flows: what comes in goes out, smoothly, with no car in another's place or through a red light."""
    name, m = a
    s = sim.Sim(m, "J1", 30, 1); r = s.run()
    q = sum(x.q for x in s.routes.values()) / 2
    n = sum(map(len, r["passed"].values()))
    assert abs(n / q - 1) < 0.08, (name, n, q)
    brake = min((b - 2 * v + u) / r["dt"] ** 2 for *_, k, _ in r["cars"] for u, v, b in zip(k, k[1:], k[2:]))
    assert brake > -9, (name, brake)
    tr = {i: sim.Track(x["pts"], x["zero"], m.S) for i, x in r["routes"].items()}
    now, red = {}, 0
    for n_, i, t0, k, kind in r["cars"]:
        ref = s.routes[i].ref
        for j, x in enumerate(k):
            t = t0 + j * r["dt"]
            if x > -30:
                now.setdefault(t, []).append((n_, i, x))
            if j and k[j - 1] < 0 <= x:                               # one too close to stop may be up to a second late
                red += not {sim.light(r["on"][ref], r["cyc"][ref], t - e) for e in (0, 0.5, 1, 1.5)} & {"G", "A"}
    assert red == 0, (name, red, "through red")
    hits = {}
    for t, cs in now.items():
        ps = [(c, *spine(tr[c[1]], c[2], m.S)) for c in cs if c[2] < 45]
        for a_, (c, f, b) in enumerate(ps):
            for d, g, h in ps[a_ + 1:]:
                near = min(M.dist(M.add(f, M.sub(b, f), u), M.add(g, M.sub(h, g), v)) for u in (.15, .5, .85) for v in (.15, .5, .85))
                if near < 1.3 * m.S:
                    hits.setdefault((c[0], d[0]), (t, c[1:], d[1:], round(near, 2)))
    base = G.Net(m).solve()
    calc = base["junctions"]["J1"]["delay"] * 3600 / (2 * q)
    return "%s: %d cars of %d, hardest braking %.1f m/s2, delay %.0f s a car (calculated %.0f), %d touching" % (
        name, n, q, -brake, r["delay"], calc, len(hits)), name != "sample" or not hits          # the LinSig layouts are only sketches, with lanes and paths that overlap


def full(a):
    """A lane, with its short lane, given more than it can take: how many get through against its capacity."""
    name, m, ref, seed = a if len(a) > 3 else (*a, 0)
    if not seed:                                                  # one run is mostly luck where few get through
        es = [full((name, m, ref, s))[1] for s in (1, 2, 3)]
        return "%s, lane %s: %+.0f%% of its capacity" % (name, m.label(ref), 100 * sum(es) / 3), abs(sum(es) / 3) < (0.15 if name == "sample" else 0.30)
    net = G.Net(m); res = net.solve()["lanes"]
    refs = [ref] + ([net.lanes[ref]["pair"]] if net.lanes[ref].get("pair") else [])
    cap = sum(res[z]["cap"] for z in refs)
    k = 1.6 * cap / sum(res[z]["q"] for z in refs)
    r = sim.Sim(m, "J1", 40, seed, {c["id"]: c["flow"] * k for z in refs for c in net.lanes[z]["out"]}).run()
    e = sum(len(r["passed"][z]) for z in refs) * 1.5 / cap - 1
    return "", e


def side_road(a):
    """At a T junction with give way lines nobody drives into another, and the side road gets out."""
    main, side, seed, cross = a
    m = tee(1.0, main, side, cross=cross); m.set_priority("A5", "side"); r = sim.Sim(m, "J1", 15, seed).run()
    h = [v for v in touching(r, m.S).values() if v[0] > 0.3]; out, want = len(r["passed"]["A5.1"]), side * (3 if cross else 2) / 4
    return "%s, %d and %d PCU/hr, run %d: %d of %d out of the side road, %d in another's place" % ("crossroads" if cross else "T junction", main, side, seed, out, want, len(h)), not h and out > 0.8 * want


def untried(_):
    """A way with no flow gets a car of its own when the drive asks for one, and the rest are as before."""
    m = tee(); next(c for c in m.kind("conn") if c["a"] == "A5.1" and c["b"] == "A4.1")["flow"] = 0; m.set_priority("A5"); a = sim.Sim(m, "J1", 10, 1).run()
    b = sim.run(m, "J1", 10, tour=a["unused"]); new = [c for c in b["cars"] if c[1] == a["unused"][0][0]]
    return "a car for the way with no flow", len(a["unused"]) == 1 and len(b["cars"]) == len(a["cars"]) + 1 and len(new) == 1 and not b["unused"]


def circle(a):
    """Round a roundabout nobody drives into another, everyone gets through, and it never locks up."""
    flow, seed = a
    m = roundabout(1.0, flow); m.give_ways("J1"); s = sim.Sim(m, "J1", 15, seed); r = s.run()
    h = [v for v in touching(r, m.S).values() if v[0] > 0.3]; n = sum(map(len, r["passed"].values())); last = sum(t > 600 for v in r["passed"].values() for t in v)
    brake = min((b - 2 * v + u) / r["dt"] ** 2 for *_, k, _ in r["cars"] for u, v, b in zip(k, k[1:], k[2:]))
    return "roundabout, %d PCU/hr a movement, run %d: %d of %d got in, %d in another's place, hardest braking %.1f m/s2" % (flow, seed, n, 3 * flow, len(h), -brake), \
        not h and last > (0.8 if flow < 130 else 0.4) * flow and brake > -9


def go(j): return j[0](j[1])


if __name__ == "__main__":
    jobs = []
    for name, m in cases():
        jobs += [(normal, (name, m))]
        jobs += [(full, (name, m, r)) for r, x in G.Net(m).lanes.items() if x["sig"] and x["q"] and not x.get("feeder")]
    long = {"mix": {"van": 10, "bus": 5, "hgv": 10}}; one = shared(); two = linked()
    jobs += [(solid, (*q, a, s)) for q in (("one lane each way", one), ("linked", two)) for a in ({}, long) for s in (1, 2, 3)] + [(solid, ("sample", next(cases())[1], a, 1)) for a in ({}, long)]
    jobs += [(circle, (f, s)) for f in (60, 110, 200) for s in (1, 2, 3)]
    jobs += [(side_road, (a, b, s, x)) for a, b, x in ((300, 60, False), (600, 80, False), (300, 40, True)) for s in (1, 2, 3)] + [(untried, 0)]
    jobs += [(yielding, (s, few)) for s in (1, 2, 3) for few in (False, True)]
    with Pool(max(1, min(4, (os.cpu_count() or 2) - 1))) as p:
        ok = True
        for s, good in p.imap(go, jobs, 1):
            print(s, "" if good else "  <-- too far out"); ok = ok and good
    assert ok
    m = sample()                                                     # one that cannot be played says why
    for want in ("stages", "traffic"):
        try: sim.run(m, "J1", 1); assert False
        except ValueError as e: assert want in str(e), e
        G.plan(m.get("J1"))["stages"] = [["A", "B"], ["C"], ["D"]]; G.plan(m.get("J1"))["green"] = [20, 10, 6]
        for c in m.kind("conn"): c["flow"] = 0
    m = next(cases())[1]; a, b = sim.run(m, "J1", 2), sim.run(m, "J1", 2)
    assert a == b and len(a["cars"]) > 40 and len(a["queues"]["A1.1"]) == 121      # the same model always plays the same way

    # vans, buses and HGVs: the right shares, the same PCU, and no fewer PCU through a full lane
    mix = {"van": 10, "bus": 5, "hgv": 15}
    x = sim.Sim(m, "J1", 60, 1, None, {"mix": mix}); now = [k for t, _, k in x.come if t >= 0]
    assert all(abs(100 * now.count(k) / len(now) - n) < 1.5 for k, n in mix.items()), {k: now.count(k) for k in mix}
    assert abs(sum(sim.KINDS[k][2] for k in now) / sum(r.q for r in x.routes.values()) - 1) < 0.02
    x = sim.Sim(m, "J1", 40, 1, {"C1": 1400}, {"mix": mix}); r = x.run()
    got = sum(sim.KINDS[k][2] for _, i, _, kept, k in r["cars"] if i == "C1" and kept[0] < 0 <= kept[-1]) * 1.5
    cap = G.Net(m).solve()["lanes"]["A1.1"]["cap"]; assert abs(got / cap - 1) < 0.12, (got, cap)
    # flows that build up from 40% over 20 minutes
    x = sim.Sim(m, "J1", 60, 1, None, {"ramp": [40, 20]}); q = sum(r.q for r in x.routes.values()) / 60
    n = lambda a, b: sum(a * 60 <= t < b * 60 for t, _, _ in x.come) / (b - a) / q
    assert abs(n(0, 20) - 0.7) < 0.07 and abs(n(20, 60) - 1) < 0.05 and n(0, 5) < 0.6 < n(10, 20), (n(0, 5), n(0, 20), n(20, 60))
    # a crossing stage in one cycle out of three: the cycle stays the same, and no conflicting phases meet
    net = G.Net(m); base = net.timeline("J1"); ig = net.intergreens("J1"); C = base["cycle"]
    assert [w for _, _, w, _ in sim.crossings_in(net, "J1")] == ["D"]
    t = sim.skipping(net, "J1", base, {"D": 3}, 50)
    assert t["cycle"] == 3 * C and len(t["periods"]["D"]) == 1 and [a for a, _, k in t["shown"] if k == 1] == [0, C, 2 * C], t
    for a, b in ig:
        for _, end in t["periods"][a]:
            wait = min((s - end) % t["cycle"] for s, _ in t["periods"][b])
            assert wait >= ig[a, b], (a, b, end, wait)
    p = G.plan(m.get("J1")); p["stages"], p["green"] = [["A", "B"], ["C", "D"]], [45, 25]           # traffic shares the walkers' stage
    p["ig"].update({"C>D": -1, "D>C": -1}); net = G.Net(m); base = net.timeline("J1")
    t = sim.skipping(net, "J1", base, {"D": 2}, 50)
    assert t["cycle"] == 2 * base["cycle"] and len(t["periods"]["D"]) == 1 and len(t["periods"]["C"]) == 2 and len(t["shown"]) == 4, t
    # people: the typed number, stepping out on green only, never in a vehicle's way or in one another's
    def afoot(m, say, q=400):
        m.kind("ped")[0]["flow"] = q
        x = sim.Sim(m, "J1", 30, 1); r = x.run(); S = m.S
        n = sum(q[2] >= 0 for q in r["people"]); over = [q for q in r["people"] if q[3] < r["T"] - 30]
        assert abs(n - q / 2) <= 2 and len(over) > 0.8 * n, (say, n, len(over))
        ph = m.kind("ped")[0]["ph"]
        if ph:
            assert all(any((q[3] - a) % r["J"]["J1"]["C"] < b - a for a, b in r["J"]["J1"]["periods"][ph]) for q in over), say
        tr = {i: sim.Track(z["pts"], z["zero"], S) for i, z in r["routes"].items()}
        import scene
        for t in [z / 2 for z in range(0, 1800)]:
            ps = [[sum(p[z] for p in body[0][0]) / 8 for z in (0, 1)] for body in scene.people(r, S, t, 0)]
            road = [q for q in over if 0 <= sim.WALK * (t - q[3]) <= M.dist(*r["walks"][q[0]]["pts"]) / S]
            a, b = r["walks"][r["people"][0][0]]["pts"]
            on = [p for p in ps if 0 <= M.dot(M.sub(p, a), M.unit(M.sub(b, a))) <= M.dist(a, b)]
            for i, p in enumerate(on):
                assert all(M.dist(p, q) > 0.45 * S for q in on[i + 1:]), (say, t, "people touching")
            if on:
                for c in r["cars"]:
                    z = scene.where(r, c, t)
                    if z is not None:
                        for _, f, u, long, wide in tr[c[1]].bodies(z, c[4]):
                            for p in on:
                                back, side = M.dot(M.sub(f, p), u) / S, abs(M.cross(u, M.sub(p, f))) / S
                                assert not (-0.25 < back < long + 0.25 and side < wide / 2 + 0.25), (say, t, c[:3], back, side)
        print("%s: %d people, %d over the road" % (say, n, len(over)))
    m = next(cases())[1]; m.get("J1")["anim"] = {"mix": mix}; a = sim.Sim(m, "J1", 5, 1).run()["cars"]
    afoot(m, "signals")
    assert a == sim.Sim(m, "J1", 5, 1).run()["cars"]             # people do not change the traffic
    m.get("J1")["anim"] = {"every": {"D": 3}}; afoot(m, "one cycle in 3", 250)
    m.get("J1")["anim"] = {}; m.kind("ped")[0]["ph"] = ""; afoot(m, "no signals on the crossing")
    print("animation checks passed")
