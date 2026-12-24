"""Checks of walkers, phase delays, zone tables, growth and stage streams:   python3 Tools/test_flows.py"""
import copy, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flows as F, model as M, report, search, signals as G
from make_test import sample
near = lambda a, b, t: abs(a - b) <= t

def cross(greens, stages, S=1.0):
    """Four arms at right angles, a lane each way, with crossings as phases E to I (from a LinSig report)."""
    m = M.Model(S); arms = [((-1, 0), (0, 1)), ((1, 0), (0, -1)), ((0, 1), (1, 0)), ((0, -1), (-1, 0))]
    for (x, y), (u, v) in arms: m.add_arm([(x * 15 * S, y * 15 * S), (x * 150 * S, y * 150 * S)], "in", [3.5], o0=-3.5)
    for (x, y), (u, v) in arms: m.add_arm([(x * 12 * S, y * 12 * S), (x * 150 * S, y * 150 * S)], "out", [3.5], o0=-3.5)
    for i, a in enumerate(("A1.1", "A2.1", "A3.1", "A4.1")): m.lane(a)[1]["ph"] = "ABCD"[i]
    for a in range(1, 5):
        for b in range(5, 9):
            if b - a != 4: m.add_conn("A%d.1" % a, "A%d.1" % b)["flow"] = 50
    for i in range(5):
        p = m.add_ped((-40 + 2 * i, -40), (-40 + 2 * i, -30)); p["ph"] = "EFGHI"[i]
    p = G.plan(m.get("J1")); rows = {"A": "- - 7 5 5 - 8 - 8", "B": "- - 6 6 - 9 7 5 -", "C": "5 5 - - - 8 8 - 7", "D": "5 5 - - - 7 5 - 9", "E": "8 - - - - - - - -",
        "F": "- 6 6 6 - - - - -", "G": "11 11 11 11 - - - - -", "H": "- 8 - - - - - - -", "I": "6 - 6 6 - - - - -"}
    p["ig"] = {a + ">" + b: -1 if v == "-" else int(v) for a, r in rows.items() for b, v in zip("ABCDEFGHI", r.split()) if a != b}
    p["min"] = {x: 5 for x in "EFGHI"}; p["stages"], p["green"] = [list(s) for s in stages], list(greens)
    return m, p

# phase delays: LinSig's own two signal plans for a junction where C and D run on 2 s after stage 1
for greens, C, starts, A, Ph in (([15, 26, 11, 5], 84, [0, 26, 59, 70], (33, 59), (11, 28)), ([7, 13, 8, 5], 60, [0, 18, 38, 46], (25, 38), (11, 20))):
    m, p = cross(greens, ["CD", "AB", "B", "EFGHI"]); p["late"] = [{"C": 2, "D": 2}, {}, {}, {}]; n = G.Net(m); t = n.timeline("J1")
    assert t["cycle"] == C, t["cycle"]
    lag = 11                                                 # LinSig times a stage from the change before it, so 11 s earlier than here
    change = [(s + d) % C for s, d in t["stages"]]; assert [(x + lag) % C for x in change] == starts[1:] + [0], (change, starts)
    assert [((a + lag) % C, (a + lag) % C + b - a) for a, b in t["periods"]["A"]] == [A] and [((a + lag) % C, (a + lag) % C + b - a) for a, b in t["periods"]["C"]] == [Ph], t["periods"]
assert n.least("J1")[0] == 5                                 # 7 s least green, 2 of them after the stage
g0 = n.timeline("J1")["periods"]["F"][0]; p["late"][2] = {"F": 3}; t = n.timeline("J1"); assert t["periods"]["F"][0][0] == g0[0] + 3 and t["cycle"] == 63, t
G.restage(p, lambda s: (s["stages"].reverse(), s["green"].reverse())); assert not any(p["late"]), p["late"]     # every change is a different one now
p["late"] = [{"C": 4}, {}, {}, {}]; G.prune(p); assert not any(p["late"]) or "C" in p["late"][0]
m, p = cross([15, 26, 11, 5], ["CD", "AB", "B", "EFGHI"]); p["late"] = [{"C": 2}, {}, {"F": 1}, {}]
G.restage(p, lambda s: (s["stages"].append(["G"]), s["green"].append(5))); assert p["late"][0] == {"C": 2} and p["late"][2] == {"F": 1} and len(p["late"]) == 5, p["late"]

# lost time: only green that moves nothing else. LinSig's own delays on C and D hold A and B back, so they are not lost time
for order, want in ((["CD", "AB", "B", "EFGHI"], {(3, "E"): 11, (3, "F"): 5, (3, "H"): 11, (3, "I"): 5}), (["AB", "CD", "EFGHI"], {(0, "B"): 1})):
    m, p = cross([15, 26, 11, 5][:len(order)], order)
    if len(order) == 3: p["ig"]["B>D"] = -1                   # A holds C back for 7 s and B only for 6
    n = G.Net(m); t = n.timeline("J1"); free = n.lost("J1")
    assert all(free.get(q) == v for q, v in want.items()) and (len(order) == 3 or free == want), free
    for (k, x), v in free.items(): G.set_late(p, k, x, v)
    u = G.Net(m).timeline("J1"); assert (u["cycle"], u["inter"]) == (t["cycle"], t["inter"]) and not G.Net(m).lost("J1"), u
    for x in u["periods"]:
        more = sum(v for (k, y), v in free.items() if y == x); long = lambda w: sum(b - a for a, b in w["periods"][x])
        assert long(u) == long(t) + more, x
# intergreen lines: every start has one that sets it (or needs none), and none lets a phase start later than it does
for late in ([{}] * 4, [{"C": 2, "D": 2, "A": 3}, {}, {"F": 1}, {}]):
    m, p = cross([15, 26, 11, 5], ["CD", "AB", "B", "EFGHI"]); p["late"] = [dict(d) for d in late]; n = G.Net(m); ig = n.intergreens("J1")
    for c in n.changes("J1"):
        for y, on, d in c["starts"]:
            mine = [q for q in c["links"] if q[1] == y]
            assert all(q[3] - q[2] == ig[q[0], y] and q[3] <= on - d for q in mine), (y, on, mine)
            assert not on or any(q[4] and q[3] == on - d for q in mine), (y, on, d, mine)

# walkers: one green of 7 s in 90 waits 83 squared over 180, and two spread evenly wait about half as long
assert near(G.Net.wait([(10, 17)], 90), 83 ** 2 / 180, 1e-9) and near(G.Net.wait([(10, 17), (55, 62)], 90), 2 * 38 ** 2 / 180, 1e-9)
assert near(G.Net.wait([(85, 97)], 90), 78 ** 2 / 180, 1e-9) and G.Net.wait([(0, 90)], 90) == 0
m, p = cross([15, 26, 11, 5], ["CD", "AB", "B", "EFGHI"]); m.get("P3")["flow"] = 400; n = G.Net(m); r = n.solve()["junctions"]["J1"]
assert near(r["walkers"], 400 * r["ped"]["G"] / 3600, 1e-9) and r["cost"] == r["delay"], r["walkers"]
d0, t0 = n.optimise("J1", 100, "delay"); p["walk"] = 1; r1 = n.solve()["junctions"]["J1"]; assert near(r1["cost"], r1["delay"] + r1["walkers"], 1e-9)
d1, t1 = n.optimise("J1", 100, "delay"); w = lambda g: n.solve({"J1": g})["junctions"]["J1"]
assert w(d1)["cost"] <= w(d0)["cost"] + 1e-9 and d1[3] >= d0[3], (d0, d1)
G.use(m, "PM"); assert m.get("P3")["flow"] == 0; G.set_flow(m, m.get("P3"), "PM", 90); G.use(m, "AM"); assert m.get("P3")["flow"] == 400 and G.flow_in(m, m.get("P3"), "PM") == 90
assert m.shapes("P3")[-1]["s"].endswith("400/h")

# growth: the same as typing bigger flows, for one period only, and the typed flows are kept
m = sample(1.0); m.get("C2")["gw"] = ["C3", "C4"]; p = G.plan(m.get("J1")); p["stages"], p["green"] = [["A", "B"], ["C"], ["D"]], [48, 22, 6]
big = copy.deepcopy(m); before = {c["id"]: c["flow"] for c in m.kind("conn")}
for c in big.kind("conn"): c["flow"] *= 1.2
G.set_growth(m, "AM", 1.2); a, b = G.Net(m).solve(), G.Net(big).solve()
for x in a["lanes"]: assert near(a["lanes"][x]["delay"], b["lanes"][x]["delay"], 1e-6) and near(a["lanes"][x]["q"], b["lanes"][x]["q"], 1e-6)
assert {c["id"]: c["flow"] for c in m.kind("conn")} == before; G.use(m, "PM"); assert m.grow() == 1.0; G.use(m, "AM"); assert m.grow() == 1.2 == G.growth(m)

# zone tables: LinSig's own matrices land on the turns they belong to, and can be read back from them
for od in ([[0, 602, 111, 54], [707, 0, 284, 37], [130, 358, 0, 54], [27, 19, 27, 0]], [[0, 377, 83, 10], [541, 0, 280, 7], [108, 303, 0, 10], [22, 16, 22, 0]]):
    m, p = cross([15, 26, 11, 5], ["CD", "AB", "B", "EFGHI"]); assert F.add_zones(m) == 4 and F.add_zones(m) == 0
    z = {x["in"]: x["id"] for x in m.kind("zone")}; assert all(x["in"] and x["out"] for x in m.kind("zone")), m.kind("zone")
    zs = [z["A%d" % k] for k in range(1, 5)]
    for i, a in enumerate(zs):
        for j, b in enumerate(zs):
            if od[i][j]: F.put(m, a, b, od[i][j])
    assert F.apply(m) == [] and all(c["flow"] == od[int(c["a"][1]) - 1][int(c["b"][1]) - 5] for c in m.kind("conn")), [(c["a"], c["b"], c["flow"]) for c in m.kind("conn")]
    was = F.table(m); 
    for x in m.kind("zone"): x["od"] = {}
    F.from_turns(m); assert F.table(m) == was and sum(v[0] for v in F.ends(m).values()) == sum(map(sum, od))
    m.remove(m.conns("A1", "A8")[0]["id"]); assert F.apply(m) == [(zs[0], zs[3])]                 # nowhere to go is reported
    m.remove(zs[1]); assert not any(zs[1] in k for k in F.table(m))
# a choice of lanes: shared evenly, in whole vehicles that add up, less to a short lane
def two(short):
    m = M.Model(); m.add_arm([(-10, 0), (-200, 0)], "in", [3.5]); m.add_lane("A1.1", "R", short); m.add_arm([(10, 0), (200, 0)], "out", [3.5, 3.5]); m.add_arm([(0, 10), (0, 200)], "out", [3.5])
    m.add_conn("A1.1", "A2.1"); m.add_conn("A1.2", "A2.2"); m.add_conn("A1.1", "A3.1"); F.add_zones(m); z = m.kind("zone")
    a = next(x["id"] for x in z if x["in"]); e, n_ = (next(x["id"] for x in z if x["out"] == k) for k in ("A2", "A3")); F.put(m, a, e, 701); F.put(m, a, n_, 200); assert F.apply(m) == []
    return [m.conns(k)[0]["flow"] if k == "A1.2" else sum(c["flow"] for c in m.conns(k)) for k in ("A1.1", "A1.2")]
u, v = two(0.0); assert u + v == 901 and abs(u - v) <= 25, (u, v)
u, v = two(20.0); assert u + v == 901 and near(v, 225, 40), (u, v)
# an exit lane already busy with other traffic does not make a queue lopsided, unless it is nearly full
def busy(v):
    m = M.Model(); m.add_arm([(-10, 0), (-200, 0)], "in", [3.5, 3.5]); m.add_arm([(10, 0), (200, 0)], "out", [3.5, 3.5]); m.add_arm([(0, -14), (0, -200)], "in", [3.5])
    m.add_conn("A1.1", "A2.1"); m.add_conn("A1.2", "A2.2"); m.add_conn("A3.1", "A2.1"); F.add_zones(m); z = {x["in"] or x["out"]: x["id"] for x in m.kind("zone")}
    F.put(m, z["A1"], z["A2"], 300); F.put(m, z["A3"], z["A2"], v); assert F.apply(m) == []; return [m.conns(k)[0]["flow"] for k in ("A1.1", "A1.2")]
u, v = busy(600); assert u + v == 300 and abs(u - v) <= 10, (u, v)
u, v = busy(1700); assert u + v == 300 and u < 60, (u, v)
# through two junctions, and a flow off every route is left alone
m = M.Model(); J1 = m.add_junction((0, 30))["id"]; J2 = m.add_junction((160, 30))["id"]
def add(x, j):
    e = m.add_arm([(x - 10, 0), (x - 50, 0)], "in", [3.25], junc=j); o = m.add_arm([(x + 10, 0), (x + 40, 0)], "out", [3.25], junc=j)
    s = m.add_arm([(x, -12), (x, -60)], "in", [3.25], junc=j); u = m.add_arm([(x, 10), (x, 60)], "out", [3.25], junc=j)
    m.add_conn(e["id"] + ".1", o["id"] + ".1"); m.add_conn(s["id"] + ".1", o["id"] + ".1"); m.add_conn(e["id"] + ".1", u["id"] + ".1"); return e["id"], o["id"], s["id"], u["id"]
e1, o1, s1, u1 = add(0, J1); e2, o2, s2, u2 = add(160, J2); link = m.add_conn(o1 + ".1", e2 + ".1"); F.add_zones(m); ways = F.routes(m)
za, zs1 = (next(z["id"] for z in m.kind("zone") if z["in"] == k) for k in (e1, s1)); zo, zu = (next(z["id"] for z in m.kind("zone") if z["out"] == k) for k in (o2, u2))
assert [len(r) for r in ways[(za, zo)]] == [3], ways
F.put(m, za, zo, 300); F.put(m, zs1, zu, 80); assert F.apply(m) == [] and link["flow"] == 380 and m.conns(e2 + ".1", o2 + ".1")[0]["flow"] == 300
try: F.from_turns(m); assert False
except ValueError: pass

# stage streams: the crossings on their own, twice in each cycle
m, p = cross([15, 26, 11, 5], ["CD", "AB", "B", "EFGHI"]); m.get("P3")["flow"] = 400; one = G.Net(m).timeline("J1")
G.use(m, "PM"); G.use(m, "AM"); k = G.add_stream(p)
p["ig"].update({a + ">" + "G": -1 for a in "ABCD"}); p["ig"].update({"G>" + a: -1 for a in "ABCD"}); G.move_phase(p, "G", 1)
assert p["of"] == {"G": 1} and p["more"][0]["stages"] == [["G"]] and "G" not in p["stages"][3] and p["sets"]["PM"]["more"][0]["stages"] == [["G"]] and "G" not in p["sets"]["PM"]["stages"][3]
s = p["more"][0]; s["stages"], s["green"], s["twice"] = [["G"], []], [7, 20], True; n = G.Net(m); n.fit("J1", 0); t = n.timeline("J1")
assert t["cycle"] % 2 == 0 and [r["cycle"] for r in t["streams"]] == [t["cycle"], t["cycle"] // 2] and len(t["periods"]["G"]) == 2, t
assert n.solve()["junctions"]["J1"]["ped"]["G"] < 0.6 * (one["cycle"] - 9) ** 2 / (2 * one["cycle"]) and not n.faults("J1"), n.faults("J1")
s["off"] = 5; a, b = t["periods"]["G"], n.timeline("J1")["periods"]["G"]; assert sorted((x + 5) % t["cycle"] for x, _ in a) == sorted(x for x, _ in b)
g, top = n.tune("J1", 100); assert len(g) == 2 and top[0] == 0 and n.alone("J1", 1, g[1])["cycle"] == 50 and n.alone("J1", 0, g[0])["cycle"] == 100, (g, top)
got = list(search.best_at(m, "J1", [96, 100])); assert sorted((r[0], r[1]) for r in got)[1] == (100, g), got
s["green"] = [7, 5]; t = n.timeline("J1"); assert t["streams"][1]["cycle"] == t["cycle"] // 2            # a short stream waits in its last stage
p["ig"]["G>A"] = 5; assert any("different streams" in x for x in G.Net(m).faults("J1"))
two_ = [x for x in G.Net(m).suggest("J1", 1)]; assert two_ == [["G"]], two_
out = os.path.join(tempfile.mkdtemp(), "r.pdf"); m.get("P3")["flow"] = 300; report.write(m, out, "streams")
G.drop_stream(p, 1); assert p["more"] == [] and p["of"] == {} and any("G" in x for x in p["stages"]) and p["sets"]["PM"]["more"] == []
# two streams of traffic: each is timed for its own lanes, as if it were alone
m, p = cross([20, 20], ["A", "C"]); p["ig"] = {**{x + ">" + y: -1 for x in "ABCDEFGHI" for y in "ABCDEFGHI" if x != y}, "A>C": 5, "C>A": 5, "B>D": 6, "D>B": 6}
for c in m.conns("A1"): c["flow"] = 200
q = copy.deepcopy(m)
for c in q.conns("A2") + q.conns("A4"): c["flow"] = 0
alone = G.Net(q).optimise("J1", 60)[0]                       # the first stream's lanes with no other traffic about
G.add_stream(p)
for x in "BD": G.move_phase(p, x, 1)
g = G.Net(m).tune("J1", 60)[0]; assert g[0] == alone and sum(g[1]) == 48, (g, alone)
print("flow checks passed")
