"""Checks of the signal calculations against hand formulas:   python3 Tools/test_signals.py"""
import math, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model as M, signals as G
from make_test import sample, tee
near = lambda a, b, t: abs(a - b) <= t

# one lane, one conflicting lane, no turns: Webster's uniform delay and queue
m = M.Model()
m.add_arm([(-10, 0), (-90, 0)], "in", [3.25]); m.add_arm([(10, 0), (90, 0)], "out", [3.25])
m.add_arm([(0, -12), (0, -90)], "in", [3.25]); m.add_arm([(0, 10), (0, 90)], "out", [3.25])
a = m.add_conn("A1.1", "A2.1"); b = m.add_conn("A3.1", "A4.1")
a["flow"], b["flow"] = 600, 400
m.lane("A1.1")[1]["ph"], m.lane("A3.1")[1]["ph"] = "A", "B"
p = G.plan(m.get("J1")); p["stages"], p["green"] = [["A"], ["B"]], [40, 30]
n = G.Net(m); ig = n.intergreens("J1")
assert set(ig) == {("A", "B"), ("B", "A")} and set(ig.values()) == {5}, ig
t = n.timeline("J1"); assert t["cycle"] == 80 and t["periods"] == {"A": [(0, 40)], "B": [(45, 75)]}, t
# an empty stage in between does not shorten the clearance from A to B
p["stages"], p["green"] = [["A"], [], ["B"]], [40, 2, 30]
e = n.timeline("J1")["periods"]; assert e["B"][0][0] - e["A"][0][1] == 5, e
p["stages"], p["green"] = [["A"], ["B"]], [40, 30]
r = n.solve(); v = r["lanes"]["A1.1"]
s, C, g, q = 1940.0, 80.0, 41.0, 600.0
assert near(v["cap"], s * g / C, 0.5) and near(v["x"], q / (s * g / C), 1e-3), v
lam, x = g / C, q / (s * g / C)
rnd = x / (2 * (1 - x))                                  # what the hour-long formula tends to
uni = q / 3600 * C * (1 - lam) ** 2 / (2 * (1 - lam * x))
assert near(v["delay"], uni + rnd, 0.12), (v["delay"], uni + rnd)
assert near(v["mmq"], q / 3600 * (C - g) / (1 - q / s) + rnd, 0.35), (v["mmq"], q / 3600 * (C - g) / (1 - q / s) + rnd)
# the manual's section 3.1.1.5: 400 PCU/hr on a capacity of 320 averages 40 over the hour from
# oversaturation alone; the formula here holds the random part as well, so it is a little more
ro = lambda f, F: 0.25 * (math.sqrt((f - F) ** 2 + 4 * f) + f - F)
assert 40 < ro(400, 320) < 43, ro(400, 320)
# and its worked queues: 600 PCU at 90% queues about 19, 10% more flow about 29 (a 90 s cycle and
# 1900 PCU/hr are assumed here, as the manual does not give them)
def queue(f, F, C=90.0, s=1900.0): return f / 3600 * C * (1 - F / s) / (1 - f / s) + ro(f, F)
assert near(queue(600, 667), 19, 1.5) and near(queue(660, 667), 29, 1.5), (queue(600, 667), queue(660, 667))
# balanced timings: two conflicting lanes end up equally full, and the best cycle is not beaten nearby
g2, top = n.optimise("J1", 80); w = n.solve({"J1": g2})["lanes"]
assert sum(g2) == 70 and near(w["A1.1"]["x"], w["A3.1"]["x"], 0.03), (g2, w["A1.1"]["x"], w["A3.1"]["x"])
for d in (-1, 1): assert n.solve({"J1": [g2[0] + d, g2[1] - d]})["junctions"]["J1"]["worst"] >= top[1] - 1e-9

# the sample crossroads
for S in (1.0, 1000.0):
    m = sample(S); m.get("C2")["gw"] = ["C3", "C4"]; n = G.Net(m); J = "J1"
    ph, ig = n.phases(J), n.measured(J)
    assert {k: v["type"] for k, v in ph.items()} == {"A": "veh", "B": "veh", "C": "veh", "D": "ped"}
    assert ("A", "B") not in ig and ("A", "C") in ig and ("C", "B") in ig, sorted(ig)
    assert ig[("D", "A")][0] == math.ceil(19 / 1.2 + 2), ig[("D", "A")]
    st = n.suggest(J); assert sorted({x for s in st for x in s}) == list("ABCD") and all(not n.clash(n.intergreens(J), s, x) for s in st for x in s), st
    p = n.plan(J); p["stages"] = st; p["green"] = n.least(J)
    t0 = time.time(); c = max(90, n.shortest(J)); p["green"], top = n.optimise(J, c); el = time.time() - t0
    r = n.solve(); j = r["junctions"][J]
    assert j["cycle"] == c and not n.faults(J), (j["cycle"], n.faults(J))
    print("S=%g stages %s greens %s cycle %d worst %.1f%% PRC %+.0f%% delay %.1f in %.2fs" % (S, st, p["green"], c, 100 * j["worst"], j["prc"], j["delay"], el))
    if S == 1.0:
        for k, v in r["lanes"].items():
            if v["cap"]: print("  %-5s q%4d s%5.0f cap%5.0f x%5.1f%% delay%5.1f s/pcu queue%5.1f pcu %s" % (m.label(k), v["q"], v["s"], v["cap"], 100 * v["x"], v["each"], v["mmq"], "OVER" if v["over"] else ""))
        print("  ig", {a + b: v[0] for (a, b), v in ig.items()})
        # more opposing traffic, less right turn capacity
        c0 = r["lanes"]["A1.2"]["cap"]; m.get("C3")["flow"] = 900; assert G.Net(m).solve()["lanes"]["A1.2"]["cap"] < c0
        # with no gaps at all, those waiting in the junction (2 PCU) still clear once a cycle, and so does what
        # crosses in the two seconds before the opposing traffic gets there
        m.get("C3")["flow"] = 3000; v = G.Net(m).solve()["lanes"]["A1.2"]; assert near(v["cap"], (2 + 2 * v["s"] / 3600) * 3600 / c, 2), v["cap"]
        # a typed intergreen replaces a measured one, and -1 removes it
        p["ig"] = {"A>C": 9, "C>A": -1}; i2 = G.Net(m).intergreens(J); assert i2[("A", "C")] == 9 and ("C", "A") not in i2
    # the queue drawn on a lane lies inside it, and is as long as the queue
    for z in [z for z in G.shapes(n, r) if z["t"] == "line" and z["tag"] == "RES.A6.1"][:1]:
        L = M.length(z["pts"]) / S; assert near(L, r["lanes"]["A6.1"]["metres"], 0.2), (L, r["lanes"]["A6.1"]["metres"])
        assert all(m.hit(q, ("lane",)) == "A6.1" for q in z["pts"][1:-1] + [M.at(z["pts"], L * S / 2)[0]]), z["pts"]

# giving way in gaps lets two phases share a stage, but never shortens the change between them when they do not
def gaps(gw, stages):
    m = sample(1.0); m.get("C2")["gw"] = gw; p = G.plan(m.get("J1")); p["stages"], p["green"] = stages, [20] * len(stages)
    return G.Net(m)
apart, beside = [["A"], ["B"], ["C"], ["D"]], [["A", "B"], ["C"], ["D"]]
full = gaps([], apart).intergreens("J1"); assert ("A", "B") in full and ("B", "A") in full, full
for gw in ([], ["C3"], ["C4"], ["C3", "C4"]):
    n = gaps(gw, apart); assert n.intergreens("J1") == full, (gw, n.intergreens("J1"), full)
    t = n.timeline("J1")["periods"]; assert t["B"][0][0] - t["A"][0][1] == full[("A", "B")] and not n.faults("J1"), (gw, t, n.faults("J1"))
    n = gaps(gw, beside); ok = len(gw) == 2                      # together only if the turn gives way to all it meets
    assert (("A", "B") not in n.intergreens("J1")) == ok == (not n.faults("J1")), (gw, n.faults("J1"))
    assert any({"A", "B"} <= set(q) for q in gaps(gw, apart).suggest("J1")) == ok, gw
n = gaps(["C3", "C4"], beside); G.plan(n.m.get("J1"))["stages"] = apart; G.plan(n.m.get("J1"))["green"] = [20] * 4
assert n.intergreens("J1") == full                               # follows the stages as they change

# an indicative arrow: phase E runs with A after B has stopped, and lifts the right turn's capacity
m = sample(1.0); m.get("C2")["gw"] = ["C3", "C4"]; m.lane("A1.2")[1]["ar"] = "E"; n = G.Net(m); ig = n.intergreens("J1")
assert n.phases("J1")["E"]["type"] == "arrow" and ("A", "E") not in ig and ("B", "E") in ig and ("E", "C") in ig, sorted(ig)
p = n.plan("J1"); p["stages"], p["green"] = [["A", "B"], ["A", "E"], ["C"], ["D"]], [30, 8, 18, 6]
assert not n.faults("J1"), n.faults("J1")
with_ = n.solve()["lanes"]["A1.2"]["cap"]; t = n.timeline("J1")["periods"]
assert t["A"][0] == (0, 30 + ig[("B", "E")] + 8) and t["E"][0][1] - t["E"][0][0] == 8, t      # A runs on through the change
p["stages"], p["green"] = [["A", "B"], ["C"], ["D"]], [30 + ig[("B", "E")] + 8, 18, 6]
m.lane("A1.2")[1]["ar"] = ""; m.get("C3")["flow"] = 1500; low = G.Net(m).solve()["lanes"]["A1.2"]["cap"]
assert with_ > low, (with_, low)

# two junctions: a platoon arriving on green waits less than one arriving on red
m = M.Model(); J1 = m.add_junction((0, 30))["id"]; J2 = m.add_junction((160, 30))["id"]
def add(x, j):
    e = m.add_arm([(x - 10, 0), (x - 50, 0)], "in", [3.25], junc=j); o = m.add_arm([(x + 10, 0), (x + 40, 0)], "out", [3.25], junc=j)
    s = m.add_arm([(x, -12), (x, -60)], "in", [3.25], junc=j); u = m.add_arm([(x, 10), (x, 60)], "out", [3.25], junc=j)
    c = m.add_conn(e["id"] + ".1", o["id"] + ".1"); d = m.add_conn(s["id"] + ".1", u["id"] + ".1"); c["flow"], d["flow"] = 600, 300
    m.lane(e["id"] + ".1")[1]["ph"], m.lane(s["id"] + ".1")[1]["ph"] = "A", "B"
    q = G.plan(m.get(j)); q["stages"], q["green"] = [["A"], ["B"]], [40, 30]
    return e["id"] + ".1", o["id"] + ".1"
e1, o1 = add(0, J1); e2, o2 = add(160, J2); m.add_conn(o1, e2)["flow"] = 600
n = G.Net(m); d = {}
for off in range(0, 80, 5): n.plan(J2)["off"] = off; d[off] = n.solve()["lanes"][e2]["delay"]
assert min(d.values()) < 0.45 * max(d.values()), d
print("offsets: least delay at %d s, most at %d s" % (min(d, key=d.get), max(d, key=d.get)), "link", round(n.conns["C5"]["drive"], 1), "s")
assert near(m.drive(m.get("C5"))[0], 30 + 70 + 40, 0.1) and near(n.conns["C5"]["drive"], 140 / 13.41, 0.1)      # stop line to stop line: both lanes and the connector
# every junction at one cycle time: set together, never worse than before, and kept level by whatever is changed
from make_links import linked
q = linked(); G.plan(q.get("J2"))["green"][0] += 7; g = G.Net(q); cyc = lambda: {j: g.timeline(j)["cycle"] for j in g.timed()}
assert len(set(cyc().values())) == 2 and not G.same(q); G.set_same(q, True); assert G.same(q)
assert g.level("J2") == 97 and set(cyc().values()) == {97}
low = g.common(); assert low == max(g.shortest(j) for j in g.timed()) and g.level(cycle=5) == low and set(cyc().values()) == {low}
for C in (90, 91):
    g.level(cycle=C); d0 = sum(j["cost"] for j in g.solve()["junctions"].values()); d1 = g.coordinate(cycle=C)[0]
    assert d1 <= d0 + 1e-9 and set(cyc().values()) == {C} and not any(g.faults(j) for j in g.timed()), (C, d0, d1)
import search; C = search.best_cycle(g); d2 = sum(j["cost"] for j in g.solve()["junctions"].values()); assert set(cyc().values()) == {C} and d2 <= d1 + 1e-9, (C, d1, d2)
r = [x["worst"] for x in g.solve()["junctions"].values()]; assert g.coordinate("prc", C)[0] <= max(r) + 1e-9
print("two junctions together: best cycle %d s, delay %.1f, against %.1f at 91 s" % (C, d2, d1)); G.set_same(q, False); assert not G.same(q)
# stage pictures: the whole of every movement from the junction's own stop lines, and nothing from further round a roundabout
q = M.Model(); q.add_junction((0, 0)); q.add_junction((200, 0))
i1 = q.add_arm([(0, 0), (-60, 0)], "in", [3.5], junc="J1")["id"]; i2 = q.add_arm([(200, 0), (60, 0)], "in", [3.5], junc="J2")["id"]
o_ = q.add_arm([(220, 0), (300, 0)], "out", [3.5], junc="J1")["id"]; f_ = q.add_arm([(-70, 0), (-120, 0)], "in", [3.5], junc="J1")["id"]
q.set_join(f_); q.add_conn(f_ + ".1", i1 + ".1"); q.add_conn(i1 + ".1", i2 + ".1"); q.add_conn(i2 + ".1", o_ + ".1"); g = G.Net(q)
x0, _, x1, _ = G.view(g, "J1"); assert -15 < x0 < -5 and 60 < x1 < 70, (x0, x1)
for j in ("J1", "J2"):
    x0, y0, x1, y1 = G.view(g, j); assert all(x0 < p[0] < x1 and y0 < p[1] < y1 for c in G.mine(g, j)[0] for p in G.track(g, c["id"]))
q = tee(); [q.lane(r)[1].update(sig=True, ph=p) for r, p in (("A1.1", "A"),)]; q.remove(next(c["id"] for c in q.kind("conn") if c["b"] == "A4.1")); q = G.Net(q)         # stage pictures: only what has phases
(x0, y0, x1, y1), (u0, v0, u1, v1) = G.view(q, "J1"), G.view(q, "J1", True); assert v1 == y1 and u0 == x0 and u1 < x1 and len(G.outlines(q, "J1", True)) == 2 < len(G.outlines(q, "J1")), (G.view(q, "J1"), G.view(q, "J1", True))
assert G.view(g, "J1", True) == G.view(G.Net(g.m), "J1", True) and G.view(G.Net(tee()), "J1", True) == G.view(G.Net(tee()), "J1")
assert len(G.outlines(g, "J1")) == 2 and len(G.outlines(g, "J2")) == 2
# periods: each keeps its own flows and timings, and going back restores them exactly
import copy, report
m = sample(1.0); m.get("C2")["gw"] = ["C3", "C4"]; p = G.plan(m.get("J1")); p["stages"], p["green"] = [["A", "B"], ["C"], ["D"]], [48, 22, 6]
G.use(m, "AM"); G.set_flow(m, m.get("C1"), "PM", 700); before = copy.deepcopy(m.items)
G.use(m, "PM"); assert m.get("C1")["flow"] == 700 and m.get("C3")["flow"] == 0 and p["green"] == [48, 22, 6] and G.flow_in(m, m.get("C1"), "AM") == 420
G.set_flow(m, m.get("C3"), "PM", 300); p["green"][0] = 30; p["stages"][0].remove("B")
G.use(m, "AM"); assert p["green"] == [48, 22, 6] and p["stages"][0] == ["A", "B"] and [c["flow"] for c in m.kind("conn")] == [before[c["id"]]["flow"] for c in m.kind("conn")]
G.use(m, "PM"); assert p["green"] == [30, 22, 6] and p["stages"][0] == ["A"] and m.get("C3")["flow"] == 300
# no stages: no made-up results for signalled lanes, but a junction without signals still has some
q = sample(1.0); v = G.Net(q).solve(); assert v["junctions"]["J1"]["prc"] is None and v["lanes"]["A1.1"]["cap"] is None
for a in q.kind("arm"):
    for l in a["lanes"]: l["sig"], l["ph"] = False, ""
q.get("P1")["ph"] = ""; g = G.Net(q); v = g.solve(); print({k: (x["cap"], round(x["x"], 2)) for k, x in v["lanes"].items() if x["cap"]})
assert v["lanes"]["A1.2"]["cap"] and v["junctions"]["J1"]["prc"] is not None and not g.faults("J1")
import tempfile
for z in (sample(1.0), q): report.write(z, os.path.join(tempfile.mkdtemp(), "r.pdf"), "x")
# the report covers the periods with flows, leaves the model alone, and its plan is at a true scale
import tempfile
out = os.path.join(tempfile.mkdtemp(), "r.pdf"); was = copy.deepcopy(m.items); assert report.write(m, out, "Test (1)") == ["AM", "PM"] and m.items == was
n_, k = report.plan_scale(150, 100, 1.0); assert n_ == 1000 and near(100 * k / report.MM, 100, 1e-6), (n_, k)    # 100 m is 100 mm
n2, k2 = report.plan_scale(150000, 100000, 1000.0); assert n2 == 1000 and near(k2 * 1000, k, 1e-9)
# lanes that share a queue: one capacity between them, equally full, and no more than the two apart could pass
m = M.Model(); m.add_arm([(-10, 0), (-300, 0)], "in", [3.1]); m.add_arm([(10, 0), (90, 0)], "out", [3.65]); m.add_arm([(0, 10), (0, 90)], "out", [3.65])
m.add_arm([(0, -12), (0, -90)], "in", [3.25])
short = m.add_lane("A1.1", "L", 7.8 * M.PCU); refs = ["%s.%d" % ("A1", l["id"]) for l in m.get("A1")["lanes"]]
left_ = next(x for x in refs if m.lane(x)[1]["short"]); long_ = next(x for x in refs if x != left_)
m.add_conn(left_, "A3.1")["flow"] = 247; m.add_conn(long_, "A2.1")["flow"] = 527; m.add_conn("A4.1", "A3.1")["flow"] = 100
for x, s_ in ((left_, 1711), (long_, 1752)): l = m.lane(x)[1]; l["ph"], l["sat"], l["s"] = "A", "typed", s_
m.lane("A4.1")[1]["ph"] = "B"; p = G.plan(m.get("J1")); p["stages"], p["ig"] = [["A"], ["B"]], {"A>B": 5, "B>A": 5}
for g_, C_, want in ((26, 68, 920), (14, 61, 632), (28, 89, 742)):      # LinSig's own capacities for this lane pair (a 2011 report)
    p["green"] = [g_, C_ - g_ - 10]; r = G.Net(m).solve()["lanes"]; a, b = r[left_], r[long_]
    assert near(a["x"], b["x"], 1e-9) and near(a["cap"] + b["cap"], want, 0.05 * want), (g_, a["cap"] + b["cap"], want)
    assert a["cap"] + b["cap"] <= (1711 + 1752) * (g_ + 1) / C_ + 1
# a turn that nothing opposes while it is green gets its green and no more
m = M.Model(); m.add_arm([(-10, 0), (-90, 0)], "in", [3.25]); m.add_arm([(10, 0), (90, 0)], "in", [3.25]); m.add_arm([(0, -12), (0, -90)], "out", [3.65]); m.add_arm([(-10, 6), (-90, 6)], "out", [3.65])
c = m.add_conn("A1.1", "A3.1"); d = m.add_conn("A2.1", "A4.1"); c["gw"] = [d["id"]]; c["flow"], d["flow"] = 200, 300
for x, h in (("A1.1", "A"), ("A2.1", "B")): m.lane(x)[1]["ph"] = h
p = G.plan(m.get("J1")); p["stages"], p["green"], p["ig"] = [["A"], ["B"]], [20, 30], {"A>B": 5, "B>A": 5}
v = G.Net(m).solve()["lanes"]["A1.1"]; assert near(v["cap"], v["s"] * 21 / 60, 0.5), v
print("signal checks passed")
