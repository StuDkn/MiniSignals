"""Checks of the geometry and rules that need no CADCraft:   python3 Tools/test_model.py"""
import copy, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model as M
from make_test import sample
near = lambda a, b, t=1e-6: abs(a - b) <= t
def refuses(fn):
    try: fn()
    except ValueError: return True
    return False

for S, o in ((1.0, (0, 0)), (1000.0, (0, 0)), (1.0, (365000.0, 172000.0))):     # metres, mm, National Grid
    m = sample(S, o)
    assert near(m.lane_len("A3.3"), 20) and near(m.lane_len("A2.1"), 61, 1e-4)
    # RR67: 2080, less 140 nearside, plus 100 per metre over 3.25; turning /(1 + 1.5/r)
    assert near(m.satflow("A1.1")[0], 1940)
    r = m.path(m.conns("A1.2")[0])[1]
    assert near(m.satflow("A1.2")[0], 2080 / (1 + 1.5 / r), 1e-3), m.satflow("A1.2")
    c = m.conns("A1.2")[0]
    assert m.turn(c) == "R" and m.turn(m.conns("A6.1")[0]) == "L" and m.turn(m.conns("A1.1")[0]) == "A"
    assert [x["a"] for x in m.opposers(c)] == ["A3.1", "A3.3"], [x["a"] for x in m.opposers(c)]
    assert m.control("A1.2") == "siggw" and m.control("A2.1") == "free"
    for i in m.items:                                     # every item draws; first shape carries the data
        assert m.shapes(i)[0]["tag"] == i and m.shapes(i)[0]["t"] == "line"
    p = m.lane_end("A3.1", True)[0]                       # clicking a lane or its number finds it
    assert m.hit((p[0] + 5 * S, p[1]), ("lane",)) == "A3.1" and m.hit((p[0] - 2 * S, p[1]), ("lane",)) == "A3.1"
    # reading back: nothing moved, then one arm moved, copied and lost
    found = [(copy.deepcopy(i), [tuple(q) for q in i.get("pts", [i.get("pos", (0, 0))])]) for i in m.items.values()]
    n = M.Model(S); assert n.load(copy.deepcopy(found)) == set()
    f = copy.deepcopy(found); k = next(j for j, x in enumerate(f) if x[0]["id"] == "A6")
    f[k] = (f[k][0], [(q[0] + 2 * S, q[1]) for q in f[k][1]])
    n = M.Model(S); assert n.load(f) == {"A6"}
    n.tidy({"A6"}); assert {"A6"} | {c["id"] for c in n.conns("A6")} <= n.dirty
    f = copy.deepcopy(found); f.append((copy.deepcopy(f[k][0]), [(q[0] + 50 * S, q[1]) for q in f[k][1]]))
    n = M.Model(S); assert n.load(f) == {"A7"} and n.get("A7")["no"] == 7
    n = M.Model(S); lost = n.load([x for x in copy.deepcopy(found) if x[0]["id"] != "A6"]); n.tidy(lost)
    assert not n.conns("A6") and all(z["in"] != "A6" for z in n.kind("zone"))

# the same arm whichever side the edges are clicked from, with staggered stop lines
a = M.Model(); b = M.Model()
x = a.trace([(-12, 6.4), (-13, 3.4), (-13, 0)], [(-60, 6.4)], "in"); y = b.trace([(-13, 0), (-13, 3.4), (-12, 6.4)], [(-60, 0)], "in")
for q, m in ((x, a), (y, b)):
    assert [l["w"] for l in q["lanes"]] == [3.0, 3.4] and [l["back"] for l in q["lanes"]] == [0, 0.5], q["lanes"]
    assert M.dist(m.lane_end("A1.1", True)[0], (-12.5, 4.9)) < 1e-6
assert refuses(lambda: a.trace([(0, 0), (0, .2)], [(9, 0)], "in"))
# lanes added either side leave the others where they are; numbers stay in order
m = sample(); p = m.lane_end("A1.1", True)[0]
new = m.add_lane("A1.1", "L"); assert m.lane_end("A1.1", True)[0] == p and m.label(new) == "1/1" and m.label("A1.1") == "1/2"
m.remove_lane(new); assert M.dist(m.lane_end("A1.1", True)[0], p) < 1e-9 and m.lane("A1.1")[1]["near"]
assert refuses(lambda: m.add_lane("A3.3", "L", 20)) and refuses(lambda: m.remove_lane("A3.1"))
assert refuses(lambda: m.add_conn("A1.1", "A3.1")) and refuses(lambda: m.add_conn("A1.1", "A2.1"))
# round a signalled roundabout one stop line leads to the next; a lane that comes towards this one is still refused
q = M.Model(); q.add_junction((0, 0))
a, b, x = (q.add_arm(p, w, [3.5])["id"] + ".1" for p, w in (([(0, 0), (-60, 0)], "in"), ([(90, 0), (30, 0)], "in"), ([(120, 0), (180, 0)], "out")))
c = q.add_conn(a, b); q.add_conn(b, x); assert q.turn(c) == "A" and near(q.cruise(c)[0], 30, 0.1) and refuses(lambda: q.add_conn(b, a))
# an arm that only joins lanes: nothing to signal, no stop line or arrows, and it goes with the junction it feeds
q.add_junction((40, 5)); q.get("A2")["j"] = "J2"; q.lane(a)[1]["ph"] = "A"; c["gw"] = ["C2"]
n0 = len(q.shapes("A1")); q.set_join("A1"); l = q.lane(a)[1]
assert (l["sig"], l["ph"], l["sat"], c["gw"], q.get("A1")["j"], q.control(a), q.satflow(a)[0]) == (False, "", "inf", [], "J2", "free", None) and len(q.shapes("A1")) < n0
new = q.add_lane(a, "R"); assert not q.lane(new)[1]["sig"] and refuses(lambda: q.add_lane(a, "L", 20)) and refuses(lambda: q.set_short(new, 20)) and refuses(lambda: q.set_join(x[:-2]))
q.remove_lane(new); assert not any("A1" in str(r[1]) and "signal" in r[2] for r in q.check())
q.set_join("A1", False); assert q.lane(a)[1]["sig"] and q.lane(a)[1]["sat"] == "calc" and "join" not in q.get("A1") and len(q.shapes("A1")) == n0
# a path drawn by hand: through its points, smooth, at every scale, and it goes with the model when that is moved or turned
for S in (1.0, 1000.0):
    m = sample(S); c = m.conns("A1.2")[0]; auto, r0 = m.path(c); L0 = m.cruise(c)[0]; mid = M.at(auto, M.length(auto) / 2); via = [M.add(mid[0], M.left(mid[1]), k * S) for k in (3,)]
    m.set_via(c["id"], [M.add(auto[0], M.neg(m.lane_end("A1.2", True)[1]), 4 * S)] + via + [M.add(auto[-1], m.lane_end(c["b"], False)[1], 5 * S)])
    p, r = m.path(c); assert len(c["via"]) == 1 and min(M.dist(via[0], q) for q in p) < 1e-3 * S and M.dist(p[0], auto[0]) + M.dist(p[-1], auto[-1]) < 1e-6 * S
    us = [M.unit(M.sub(b, a)) for a, b in zip(p, p[1:])]; assert min(M.dot(a, b) for a, b in zip(us, us[1:])) > 0.9 and near(M.dot(us[0], m.lane_end("A1.2", True)[1]), 1, 0.02) and r and m.cruise(c)[0] > L0
    assert refuses(lambda: m.set_via(c["id"], [M.add(auto[0], M.neg(m.lane_end("A1.2", True)[1]), 200 * S)]))
    sh = m.shapes(c["id"])[0]["pts"]; turn = lambda q: (-q[1] + 7 * S, q[0] - 3 * S)
    k = copy.deepcopy(c); n = M.Model(S); assert n.load([(k, sh)]) == {c["id"]}        # its lanes are missing, but it has not moved
    assert k["via"] == c["via"] and n._place(k, [turn(q) for q in sh], 1e-4 * S) and M.dist(k["via"][0], turn(via[0])) < 1e-3 * S
    m.set_via(c["id"]); assert "via" not in c and m.path(c)[0] == auto
circle = [(20 * math.cos(a), 20 * math.sin(a)) for a in (0, .4, 1, 1.3, 2)]
assert near(M.drawn_path(circle[0], (0, 1), circle[1:-1], circle[-1], (-math.sin(2), math.cos(2)))[1], 20, 0.6)
m = sample()
m.remove("A2"); assert [a["no"] for a in m.kind("arm")] == [1, 2, 3, 4, 5] and not m.conns(to="A2")
print("model checks passed")
