"""Checks of the geometry and rules that need no CADCraft:   python3 Tools/test_model.py"""
import copy, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model as M
from make_test import sample, roundabout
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
new = q.add_lane(a, "R"); assert not q.lane(new)[1]["sig"] and refuses(lambda: q.add_lane(a, "L", 20)) and refuses(lambda: q.set_short(new, 20))
q.remove_lane(new); assert not any("A1" in str(r[1]) and "signal" in r[2] for r in q.check())
q.set_join("A1", False); assert q.lane(a)[1]["sig"] and q.lane(a)[1]["sat"] == "calc" and "join" not in q.get("A1") and len(q.shapes("A1")) == n0
# an exit that only joins: the same road, now between two links, and back again
q = M.Model(); q.add_junction((0, 0)); q.add_junction((300, 0)); z = q.add_arm([(0, 0), (-60, 0)], "in", [3.5])["id"]
e, f = (q.add_arm(p, "out", [3.5, 3.0], o0=0.4)["id"] for p in ([(20, 0), (80, 5), (140, 0)], [(180, 0), (260, 0)])); q.get(f)["j"] = "J2"
c = q.add_conn(z + ".1", e + ".1"); q.add_zone((150, 0)); ends = [q.lane_end(e + ".2", d) for d in (0, 1)]; path = q.path(c)[0]; was = copy.deepcopy(q.get(e))
q.add_zone((145, 5)); assert refuses(lambda: q.add_conn(e + ".1", f + ".1"))
q.set_join(e); now = [q.lane_end(e + ".2", d) for d in (0, 1)]
assert all(M.dist(a[0], b[0]) < 1e-6 and M.dist(a[1], b[1]) < 1e-6 for a, b in zip(ends, now)) and M.dist(q.path(c)[0][-1], path[-1]) < 1e-6, (ends, now)
assert not any(y["out"] == e for y in q.kind("zone")) and q.satflow(e + ".1")[0] is None and not q.lane(e + ".1")[1]["sig"]
k = q.add_conn(e + ".1", f + ".1"); assert q.get(e)["j"] == "J2" and refuses(lambda: q.set_join(e, False)); q.remove(k["id"]); q.set_join(e, False)
assert {**q.get(e), "j": 0} == {**was, "j": 0}, (q.get(e), was)
# an exit swapped to an entry. Turned round: the same ground, traffic the other way, and back again
q = M.Model(); q.add_junction((0, 0)); q.add_junction((160, 0)); z, e, g = (q.add_arm(p, w, [3.5, 3.0][:n], o0=o)["id"] for p, w, n, o in (
    ([(0, 0), (-60, 0)], "in", 1, 0), ([(20, 0), (80, 5), (140, 0)], "out", 2, 0.4), ([(180, 0), (260, 0)], "out", 1, 0)))
q.get(g)["j"] = "J2"; q.get(e)["lanes"][0]["near"] = True; q.add_conn(z + ".1", e + ".1"); y = q.add_zone((145, 5))["id"]; q.get(y)["out"] = e; q.get(z)["pri"] = "main"
rim = lambda q, a: [sorted((round(p[0], 3), round(p[1], 3)) for p in M.offset(M.clean(q.get(a)["pts"]), o * q.side(q.get(a)))) for i in range(len(q.get(a)["lanes"])) for o in q.band(q.get(a), i)]
keep = copy.deepcopy(q); ends = [q.lane_end(e + ".2", d) for d in (0, 1)]; ground = sorted(rim(q, e))
assert q.swap(e) == 1 and sorted(rim(q, e)) == ground and [l["id"] for l in q.get(e)["lanes"]] == [2, 1] and [l["near"] for l in q.get(e)["lanes"]] == [True, False]
assert (q.get(e)["dir"], q.get(e)["j"], q.get(y)["in"], q.get(y)["out"]) == ("in", "J1", e, "") and not q.conns() and q.lane(e + ".1")[1]["sig"] and q.lane(e + ".1")[1]["sat"] == "calc"
now = [q.lane_end(e + ".2", d) for d in (1, 0)]; assert all(M.dist(a[0], b[0]) < 1e-6 and M.dist(a[1], M.neg(b[1])) < 1e-6 for a, b in zip(ends, now)), (ends, now)
q.swap(e); assert q.get(e) == keep.get(e) and q.get(y)["out"] == e, (q.get(e), keep.get(e))
# at the other end: the traffic, and the connector on to it, stay as they were, and it goes with the next junction
q = copy.deepcopy(keep); path = q.path(q.kind("conn")[0])[0]
assert q.swap(e, True) == 0 and (q.get(e)["dir"], q.get(e)["j"], q.get(y)["out"]) == ("in", "J2", "") and all(M.dist(a, b) < 1e-6 for a, b in zip(q.path(q.kind("conn")[0])[0], path)), (q.get(e), q.path(q.kind("conn")[0])[0], path)
assert all(M.dist(a[0], b[0]) < 1e-6 and M.dist(a[1], b[1]) < 1e-6 for a, b in zip(ends, [q.lane_end(e + ".2", d) for d in (0, 1)])); k = q.add_conn(e + ".1", g + ".1")
k["gw"] = [q.kind("conn")[0]["id"]]; q.lane(e + ".1")[1]["ph"] = "A"; assert q.swap(e, True) == 1 and q.get(e) == {**keep.get(e), "lanes": [{**l, "near": l["near"]} for l in keep.get(e)["lanes"]]} and len(q.conns()) == 1
# no signals where the junction has none; and refused with a short lane, or while it only joins
q = copy.deepcopy(keep); q.lane(z + ".1")[1]["sig"] = False; q.swap(e); assert not q.lane(e + ".1")[1]["sig"] and q.lane(e + ".1")[1]["sat"] == "inf"
q.add_lane(e + ".1", "R", 20); assert refuses(lambda: q.swap(e)); q = copy.deepcopy(keep); q.set_join(e); assert refuses(lambda: q.swap(e))
# an arm split for a junction: an entry with a short lane, then the exit beside it. What joined on at each end still does, with its flow
for S in (1.0, 1000.0):
    q = M.Model(S); q.add_junction((0, 0)); q.add_junction((-200 * S, 0)); P = lambda *xs: [(x * S, y * S) for x, y in xs]
    e, x, up, go, to, back = (q.add_arm(P(*p), w, [3.5, 3.0][:n], o0=o)["id"] for p, w, n, o in (
        ([(0, 0), (-90, 4), (-180, 0)], "in", 2, 0), ([(0, 0), (-90, 4), (-180, 0)], "out", 1, 0), ([(-210, 0), (-260, 0)], "in", 1, 0),
        ([(20, 0), (80, 0)], "out", 1, 0), ([(20, 8), (80, 8)], "in", 1, 0), ([(-210, 8), (-260, 8)], "out", 1, 0)))
    for a in (up, back): q.get(a)["j"] = "J2"
    s = q.add_lane(e + ".2", "R", 25); q.lane(e + ".1")[1].update(ph="A", back=1.5); q.lane(e + ".1")[1]["near"] = True
    c = [q.add_conn(*v) for v in ((up + ".1", e + ".1"), (up + ".1", e + ".2"), (e + ".1", go + ".1"), (e + ".2", go + ".1"), (s, go + ".1"), (to + ".1", x + ".1"))]
    for k, v in zip(c, (300, 200, 300, 150, 50, 400)): k["flow"], k["flows"] = v, {"PM": v / 2}
    z = q.add_zone((-175 * S, 9 * S)); z["in"] = ""; z["out"] = x; paths = {k["id"]: q.path(k)[0] for k in c}; n = len(q.conns())
    assert refuses(lambda: q.split(e, P((-5, 0))[0])) and refuses(lambda: q.split(e, P((-40, 0))[0])) and refuses(lambda: q.split(e, P((-90, 0))[0], 170)) and len(q.conns()) == n
    new, j, made = q.split(e, P((-90, 0))[0]); a, b = q.get(new), q.get(e); assert made and j == "J3" and (a["dir"], a["j"], b["dir"], b["j"]) == ("in", "J3", "in", "J1")
    assert [l["id"] for l in a["lanes"]] == [1, 2] and a["lanes"][0]["near"] and len(b["lanes"]) == 3 and b["lanes"][0]["ph"] == "A" and not any(l["sig"] for l in a["lanes"])
    ks = q.conns(frm=new); assert [(k["b"], k["flow"], k["flows"]) for k in ks] == [(e + ".1", 300, {"PM": 150}), (e + ".2", 200, {"PM": 100})] and all(near(q.cruise(k)[0], 20, 0.5) and q.turn(k) == "A" for k in ks)
    assert {k["b"] for k in q.conns(frm=up)} == {new + ".1", new + ".2"} and len(q.conns(frm=e)) == 3
    new2, j2, made = q.split(x, P((-84, 0))[0]); a, b = q.get(new2), q.get(x); assert (j2, made, a["dir"], a["j"], b["dir"], b["j"]) == ("J3", False, "in", "J3", "out", "J3")
    k = q.conns(frm=new2)[0]; assert (k["b"], k["flow"], z["out"]) == (x + ".1", 400, x) and q.conns(to=new2)[0]["id"] == c[5]["id"]
    assert abs(q.lane_end(new2 + ".1", True)[0][0] / S - q.lane_end(e + ".1", False)[0][0] / S) < 1 and all(M.dist(p, r) < 1e-6 * S for i, w in paths.items() for p, r in zip(w, q.path(q.get(i))[0]))
    q.get(x)["j"] = "J3"; assert not [t for l, _, t in q.check() if "connected" in t and "7/" in t]
# a stop line moved, and an arm drawn again: everything but the line stays, and paths drawn by hand still fit
for S in (1.0, 1000.0):
    q = sample(S); a = q.get("A1"); keep = copy.deepcopy(a); cs = copy.deepcopy(q.conns()); c = q.conns(frm="A1")[0]; e, u = q.lane_end(c["a"], True)
    q.set_via(c["id"], [M.add(e, u, 4 * S), M.add(e, u, 9 * S)]); L = q.lane_len("A1.1")
    far, lost = q.move_end("A1.1", M.add(e, u, 2 * S)); assert near(far, 2, 0.01) and not lost and near(q.lane_len("A1.1"), L + 2, 0.1) and M.dist(q.lane_end(c["a"], True)[0], M.add(e, u, 2 * S)) < 0.01 * S and c["via"] == [[round(v, 4) for v in M.add(e, u, 9 * S)]]
    far, lost = q.move_end("A1.1", M.add(e, u, -6 * S)); assert near(far, -8, 0.01) and near(q.lane_len("A1.1"), L - 6, 0.1) and not lost
    assert {**a, "pts": 0} == {**keep, "pts": 0} and [{**x, "via": 0} for x in q.conns()] == [{**x, "via": 0} for x in cs] and refuses(lambda: q.move_end("A1", M.add(e, u, 80 * S))) and refuses(lambda: q.move_end("A1", a["pts"][-1]))
    q.move_end("A1.1", M.add(e, u, 2 * S)); q.move_end("A1.1", e); line = [tuple(p) for p in a["pts"]]; far = [M.add(p, M.left(u), 3 * S) for p in line]
    assert refuses(lambda: q.redraw_arm("A1", line[::-1])) and refuses(lambda: q.redraw_arm("A1", line[:1])); q.redraw_arm("A1", far)
    assert {**a, "pts": 0, "o0": 0} == {**keep, "pts": 0, "o0": 0} and len(q.conns()) == len(cs) and near(M.dist(q.lane_end("A1.1", True)[0], far[0]) / S, a["lanes"][0]["w"] / 2, 0.01)
# indicating at a roundabout: left all the way for the first exit, only to come off when going ahead, and right first to go right round
q = roundabout()
for c in q.kind("conn"):
    if q.circling(c) or q.round(c):
        assert [x[0] for x in q.indicates(c)] == {"L": [1], "A": [1], "R": [-1, 1], "U": [-1, 1]}[q.turn(c)] and (q.turn(c) != "A" or q.indicates(c)[0][1] > 0), q.label(c["id"])
# a roundabout: each entry gives way to the three movements that go round in front of it, whichever way it goes itself
import make_test
for S in (1.0, 1000.0):
    q = make_test.roundabout(S); at = lambda c: ((int(c["a"][1:-2]) - 1) // 2, (int(c["b"][1:-2]) - 2) // 2)
    for c in q.kind("conn"):
        k = at(c)[0]
        want = {(a, b) for a in range(4) for b in range(4) if a != k and b != a and 0 < (k - a) % 4 < (b - a) % 4}; got = {at(o) for o in q.opposers(c)}
        assert got == want and len(got) == 3, (S, at(c), got, want)
        assert {o["id"] for o in q.opposers(c)} <= {o["id"] for o in q.meets(c)}
    q.lane("A1.1")[1]["sig"] = True; assert q.ring_left("J1") and any("Control to None" in r[2] for r in q.check())
    assert sum("without giving way" in r[2] for r in q.check()) == 9 and q.give_ways("J1") == (12, ["A1.1"]) and not q.ring_left("J1") and not [r for r in q.check() if "roundabout" in r[2]]
    assert all(12 < q.ring_speed(c) / 0.44704 < 20 for c in q.kind("conn")), [q.ring_speed(c) / 0.44704 for c in q.kind("conn")]
    assert len(q.order()) == 12 and [at(c) for c in q.order()][:3] == [(0, 1), (0, 2), (0, 3)], [at(c) for c in q.order()]
q = sample(1.0); assert not any(q.round(c) or q.circling(c) for c in q.kind("conn")) and q.give_ways("J1") == (0, [])
# a junction without signals: the side road gives way to the main road, right turns to what they cross, whichever way it is drawn
def gives(q): return {q.label(c["id"]).replace("/1 to ", "-").replace("/1", ""): sorted(q.label(o).replace("/1 to ", "-").replace("/1", "") for o in c["gw"]) for c in q.kind("conn") if c["gw"]}
want = {"1-6": ["3-2", "3-6"], "5-2": ["3-2"], "5-4": ["1-4", "1-6", "3-2"]}
for S, turn in ((1.0, 0), (1000.0, 130), (1.0, 260)):
    q = make_test.tee(S, turn=turn); assert q.side_roads("A1") == {"A5"} and q.priority("A5") and len([r for r in q.check() if "without giving way" in r[2]]) == 3
    q.lane("A5.1")[1]["sig"] = True; assert q.set_priority("A1") == (3, ["A5.1"]) and gives(q) == want and not any(q.owing(c) for c in q.kind("conn")) and not q.undecided(), gives(q)
q.lane("A3.1")[1]["sig"], q.lane("A3.1")[1]["ph"] = True, "A"; assert not q.priority("A5")
q = make_test.tee(); q.set_priority("A5", "main"); q.set_priority("A1", "main"); assert q.side_roads("A1") == {"A3"} and not q.undecided()      # the main road bends
assert gives(q) == {"3-2": ["1-6", "5-2", "5-4"], "3-6": ["1-6"], "5-4": ["1-4", "1-6"]}, gives(q)
q = make_test.tee(cross=True); assert not q.side_roads("A1") and len(q.undecided()) == 4 and any("Side road" in r[2] for r in q.check())      # a crossroads: for someone to say
q.set_priority("A5", "side"); assert q.side_roads("A1") == {"A5", "A7"} and not q.undecided() and gives(q)["5-8"] == ["1-4", "1-6", "1-8", "3-2", "3-8"] and "1-4" not in gives(q)
q.set_priority("A5", "main"); assert q.side_roads("A1") == {"A1", "A3"} and not q.undecided() and "5-8" not in gives(q); q.set_priority("A5", "side"); assert q.side_roads("A1") == {"A5", "A7"}
# one lane past street works: the way that swings out gives way, the other does not, and Junction keeps it so or keeps what was chosen
def past_works(S):
    q = M.Model(S); q.add_junction((0, 20 * S)); P = lambda *v: [(x * S, y * S) for x, y in v]
    for pts, way in ((P((-40, 2), (-90, 2)), "in"), (P((40, 2), (90, 2)), "out"), (P((40, -2), (90, -2)), "in"), (P((-40, -2), (-90, -2)), "out")):
        q.add_arm(pts, way, [3.25])
    for a in q.kind("arm"): a["lanes"][0]["sig"] = False
    a, b, c, d = [x["id"] + ".1" for x in q.kind("arm")]
    q.add_conn(a, b); q.add_conn(c, d); out, on = q.conns(frm=a)[0], q.conns(frm=c)[0]
    q.set_via(out["id"], P((-20, -3), (20, -3)))
    return q, out, on
for S in (1.0, 1000.0):
    q, out, on = past_works(S); assert q.head_on(out, on) and q.owing(out) and q.owing(on)
    for first, then in ((out, on), (on, out)):
        first["gw"], then["gw"] = [then["id"]], []
        assert q.waited_for(then, first) and not q.waited_for(first, then) and not q.owing(first) and not q.owing(then) and not q.undecided() and not [r for r in q.check() if "giv" in r[2].lower()], q.check()
        for pri in (None, "main", "side"):
            q.set_priority(out["a"].split(".")[0], pri); assert first["gw"] == [then["id"]] and not then["gw"], (pri, out["gw"], on["gw"])
    for both in ([], [1]):
        out["gw"], on["gw"] = [on["id"]] * len(both), [out["id"]] * len(both)
        q.set_priority(on["a"].split(".")[0], "main" if both else None); assert out["gw"] == [on["id"]] and not on["gw"], (out["gw"], on["gw"])
assert not make_test.roundabout().crossroads("A1")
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
