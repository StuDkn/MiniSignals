"""Checks of the animation through two linked junctions.   python3 Tools/test_links.py"""
import os, sys
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import model as M, signals as G, sim
from make_links import linked


def flows(_):
    """Every lane, at both junctions, gets the traffic it should, and vehicles go on without a jump or a sharp stop."""
    m = linked(); m.get("J1")["anim"] = {"mix": {"van": 10, "bus": 4, "hgv": 8}}
    s = sim.Sim(m, "J1", 60, 1); r = s.run(); assert s.js == ["J1", "J2"] == sim.group(G.Net(m), "J2") and not r["extra"]
    got = {}
    for _, trip, _, k, kind in r["cars"]:
        zero = 0.0
        for i in trip.split(">"):
            if i in s.routes and k[0] - 1e-6 < s_line(s, trip, i) <= k[-1]:
                got[m.get(i)["a"]] = got.get(m.get(i)["a"], 0) + sim.KINDS[kind][2]
    for ref, x in G.Net(m).lanes.items():
        if x["arm"]["dir"] == "in":
            assert abs(got[ref] - x["q"]) < max(0.12 * x["q"], 25), (m.label(ref), got[ref], x["q"])
    ks = [k for *_, k, _ in r["cars"]]
    assert all(0 <= b - a < 7 for k in ks for a, b in zip(k, k[1:])), "a vehicle jumps"
    hard = min((a - 2 * b + c) / r["dt"] ** 2 for k in ks for a, b, c in zip(k, k[1:], k[2:])); assert hard > -12, hard
    far = [q for q in r["cars"] if q[1].count(">") and q[3][-1] - q[3][0] > 250]; assert len(far) > 500, len(far)
    end = {i: M.length(x["pts"]) / m.S for i, x in r["routes"].items()}
    assert all(k[-1] + r["routes"][i]["zero"] < end[i] + 40 for _, i, _, k, _ in r["cars"])
    return "%d vehicles, %d of them through both, hardest braking %.1f m/s2" % (len(ks), len(far), -hard)


def s_line(s, trip, conn):
    """Metres along a trip to the stop line of one of its legs."""
    at, ids = 0.0, trip.split(">")
    for a, b in zip(ids, ids[1:]):
        if a == conn:
            break
        at += s.routes[a].len + next(w[3] for w in s.onward[s.routes[a].exit] if w[0].id == b) + s.routes[b].before
    return at


def offset(off):
    m = linked(); G.plan(m.get("J2"))["off"] = off
    return off, sim.Sim(m, "J1", 30, 1).run()["J"]["J2"]["delay"], G.Net(m).solve()["junctions"]["J2"]["delay"]


def packed(_):
    """Far too much traffic, and the second junction hardly green: queues block back but it never locks up."""
    m = linked()
    for c in m.kind("conn"): c["flow"] *= 1.7
    p = G.plan(m.get("J2")); p["green"] = [12, 45, 6]
    p["off"] = 6              # at some offsets, room on the full link only opens on the main road's green, and the side roads rightly stay shut out
    s = sim.Sim(m, "J1", 40, 1); r = s.run()
    late = {x: sum(t > 1800 for t in v) for x, v in r["passed"].items()}
    assert all(n > 3 for n in late.values()), late
    link = [x for x in s.lanes if s.net.lanes[x]["j"] == "J2" and s.net.lanes[x]["in"]]
    assert max(max(r["queues"][x]) for x in link) > 12, "no queue on the link"
    return "too much traffic: still moving at the end, up to %d queuing on the link" % max(max(r["queues"][x]) for x in link)


def alone(_):
    """A junction that is not ready is left out; flow that does not come from upstream is made up; another order of asking is the same."""
    m = linked(); a = sim.Sim(m, "J1", 5, 1).run()["cars"]; assert a == sim.Sim(m, "J2", 5, 1).run()["cars"]
    m.conns("A9.1")[0]["flow"] += 400; r = sim.Sim(m, "J1", 10, 1); assert 0.3 < r.extra["A9.1"] < 0.6 and r.run()["extra"] == ["A9.1"], r.extra
    m = linked(); G.plan(m.get("J2"))["stages"] = []; s = sim.Sim(m, "J1", 5, 1); assert s.js == ["J1"] and s.run()["cars"]
    return "a junction without stages is left out"


def go(j): return j[0](j[1])


if __name__ == "__main__":
    with Pool(max(1, min(4, (os.cpu_count() or 2) - 1))) as p:
        got = p.map(go, [(flows, 0), (packed, 0), (alone, 0)] + [(offset, x) for x in range(0, 90, 15)], 1)
    for x in got[:3]: print(x)
    d = got[3:]; print("offset, delay at the second junction played, and calculated in PCU hours:", [(a, round(b), round(c, 1)) for a, b, c in d])
    best, worst = min(d, key=lambda x: x[2])[0], max(d, key=lambda x: x[2])[0]; at = {a: b for a, b, _ in d}
    assert at[best] < 0.9 * at[worst], (best, worst, at)
    n, u, v = len(d), sum(x[1] for x in d) / len(d), sum(x[2] for x in d) / len(d)
    r = sum((x[1] - u) * (x[2] - v) for x in d) / (sum((x[1] - u) ** 2 for x in d) * sum((x[2] - v) ** 2 for x in d)) ** 0.5
    assert r > 0.93, "the calculated delays do not follow the animation: %.2f" % r
    print("link checks passed, calculated delays follow the animation: %.2f" % r)
