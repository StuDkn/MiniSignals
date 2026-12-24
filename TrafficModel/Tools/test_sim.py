"""Checks of the animation: cars get through at about the rate the calculation gives, stop at red, wait for gaps,
and never run into each other.   python3 Tools/test_sim.py"""
import contextlib, io, math, os, sys
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import model as M, signals as G, sim
from make_test import sample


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
    name, m, ref = a
    net = G.Net(m); res = net.solve()["lanes"]
    refs = [ref] + ([net.lanes[ref]["pair"]] if net.lanes[ref].get("pair") else [])
    cap = sum(res[z]["cap"] for z in refs)
    k = 1.6 * cap / sum(res[z]["q"] for z in refs)
    r = sim.Sim(m, "J1", 40, 1, {c["id"]: c["flow"] * k for z in refs for c in net.lanes[z]["out"]}).run()
    e = sum(len(r["passed"][z]) for z in refs) * 1.5 / cap - 1
    return "%s, lane %s: %+.0f%% of its capacity of %.0f" % (name, m.label(ref), 100 * e, cap), abs(e) < (0.15 if name == "sample" else 0.30)


def go(j): return j[0](j[1])


if __name__ == "__main__":
    jobs = []
    for name, m in cases():
        jobs += [(normal, (name, m))]
        jobs += [(full, (name, m, r)) for r, x in G.Net(m).lanes.items() if x["sig"] and x["q"] and not x.get("feeder")]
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
