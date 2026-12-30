"""Checks the base map's kerbs and what it sends to the drawing, with made-up streets and no internet: python3 CADCraft/Tools/test_basemap.py"""
import math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(os.path.dirname(HERE)), "TrafficModel")]
import BaseMap as M, buildings as B

E0, N0 = 400000.0, 300000.0
way = lambda i, pts, **t: {"type": "way", "id": i, "tags": {k.replace("_c_", ":"): v for k, v in t.items()}, "geometry": [dict(zip(("lat", "lon"), B.to_gps(E0 + x, N0 + y))) for x, y in pts]}
def base(*ws):
    m = M.read({"elements": list(ws)}); m["kerbs"], m["footways"] = M.kerbs(m); return m
def flat(lines): return [[p for (a, k), (b, _) in zip(l, l[1:]) for p in M.bow(a, b, k)[:-1]] + [l[-1][0]] for l in lines]
def near(lines, x, y):
    def off(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]; t = max(0, min(1, ((E0 + x - a[0]) * dx + (N0 + y - a[1]) * dy) / (dx * dx + dy * dy or 1)))
        return math.dist((E0 + x, N0 + y), (a[0] + dx * t, a[1] + dy * t))
    return min(off(a, b) for l in flat(lines) for a, b in zip(l, l[1:]))
shut = lambda l: math.dist(l[0][0], l[-1][0]) < 0.05

# a straight street, closed at its dead ends, as wide as the map says and 2 m footways where it says they are
m = base(way(1, [(0, 0), (100, 0)], highway="residential", width="6", sidewalk="left"))
assert len(m["kerbs"]) == 1 and shut(m["kerbs"][0]) and near(m["kerbs"], 50, 3) < 0.05 and near(m["kerbs"], 50, -3) < 0.05, m["kerbs"]
assert near(m["footways"], 50, 5) < 0.05 and near(m["footways"], 50, -5) > 1.5, m["footways"]

# a crossroads in four pieces: four kerbs, each with one arc of 6 m, and nothing across the mouths
arms = [way(i, [(0, 0), p], highway="residential", width="6", sidewalk="no") for i, p in enumerate(((80, 0), (0, 80), (-80, 0), (0, -80)))]
m = base(*arms); arcs = [(a, b, k) for l in m["kerbs"] for (a, k), (b, _) in zip(l, l[1:]) if k]
assert len(arcs) == 4 and all(abs(math.dist(a, b) / 2 / math.sin(2 * math.atan(k)) - 6) < 0.05 for a, b, k in arcs), arcs
assert near(m["kerbs"], 0, 0) > 5 and near(m["kerbs"], 20, 0) > 2.9, "a kerb crosses the junction"

# a side road: the far kerb runs straight past it
m = base(way(1, [(-80, 0), (0, 0), (80, 0)], highway="residential", width="6", sidewalk="no"), way(2, [(0, 0), (0, 60)], highway="service", width="4", service="alley"))
assert all(near(m["kerbs"], x, -3) < 0.05 for x in range(-60, 61, 5)) and max(p[1] for l in flat(m["kerbs"]) for p in l if p[1] < N0) < N0 - 2.9, "the far kerb is not straight"

# a roundabout has a middle island, and a dual carriageway keeps its reserve
ring = [(20 * math.cos(i * math.pi / 12), 20 * math.sin(i * math.pi / 12)) for i in range(24)]; ring[0] = (20.0, 0.0)
m = base(way(1, ring + ring[:1], highway="primary", junction="roundabout", width="8"), way(2, [(20, 0), (90, 0)], highway="primary", width="7"))
assert len(m["kerbs"]) == 2 and all(map(shut, m["kerbs"])) and near(m["kerbs"], 0, 16) < 0.5 and near(m["kerbs"], 0, 24) < 0.5, [len(l) for l in m["kerbs"]]
m = base(way(1, [(0, 0), (90, 0)], highway="primary", oneway="yes", width="7"), way(2, [(90, 10), (0, 10)], highway="primary", oneway="yes", width="7")); assert near(m["kerbs"], 45, 3.5) < 0.05 and near(m["kerbs"], 45, 6.5) < 0.05

# a bridge does not join the road below, kerbs keep out of buildings, and a road is not wider than the gap between them
m = base(way(1, [(-50, 0), (50, 0)], highway="residential", width="6"), way(2, [(0, -50), (0, 50)], highway="residential", width="6", layer="1", bridge="yes")); assert near(m["kerbs"], 0, 3) < 0.05 and near(m["kerbs"], 3, 0) < 0.05
sq = lambda x, y, w, d: [(x, y), (x + w, y), (x + w, y + d), (x, y + d), (x, y)]
m = base(way(1, [(-50, 0), (50, 0)], highway="residential"), way(2, sq(-40, 2.5, 80, 9), building="yes"), way(3, sq(-40, -11, 80, 9), building="yes")); assert not any(M.within(p, h["ring"]) for l in flat(m["kerbs"]) for p in l for h in m["houses"])

# what goes in the drawing: cut off at the edge, only what is ticked, layers with their colours, quotes in names kept safe
m = base(way(1, [(-300, 0), (300, 0)], highway="residential", name='King "Hal" St'), way(2, [(0, 30), (40, 30)], barrier="hedge"), way(3, sq(-20, 40, 60, 90), leisure="park"), way(4, sq(10, -30, 9, 9), building="yes"),
         {"type": "node", "id": 9, "lat": B.to_gps(E0 + 5, N0 + 6)[0], "lon": B.to_gps(E0 + 5, N0 + 6)[1], "tags": {"natural": "tree"}}, {"type": "node", "id": 8, "lat": B.to_gps(E0 + 9, N0 + 6)[0], "lon": B.to_gps(E0 + 9, N0 + 6)[1], "tags": {"highway": "bus_stop"}})
box = (E0 - 100, N0 - 100, E0 + 100, N0 + 100); every = {k[0] for k in M.KINDS}; got = M.items(m, every, box)
assert set(got) == {"kerbs", "footways", "centres", "names", "hedge", "trees", "furniture", "green"}, set(got)
assert all(box[0] - 0.01 <= p[0] <= box[2] + 0.01 and box[1] - 0.01 <= p[1] <= box[3] + 0.01 for k in ("kerbs", "footways", "centres", "green") for t in got[k] for p, _ in t[1])
assert set(M.items(m, {"kerbs"}, box)) == {"kerbs"} and len(M.houses(m, box)) == 1
for h in m["houses"]: h.update(high=6.0, how="guess", roof=None, face="brick")
code = M.code(got, B.Fit(0, E0, N0), 1000.0, "x", box, m["houses"])
depth, inside, back = 0, False, False
for c in code:                                                   # brackets outside the words must pair up
    if back: back = False
    elif c == "\\": back = True
    elif c == '"': inside = not inside
    elif not inside: depth += (c == "(") - (c == ")")
    assert depth >= 0
assert depth == 0 and not inside and 'King \\"Hal\\" St' in code and '"_Color" "94" "MS_Base_Hedges"' in code and "MS_Buildings" in code and "ESTIMATED" in code
assert "ESTIMATED" not in M.code(got, B.Fit(), 1.0, "x", box, note=False)
print("base map: right")
