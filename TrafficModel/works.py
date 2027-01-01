"""Street works for the 3D drive: what the Traffic Management and Street Works tabs draw, other than signs, which signs.py reads.

read() takes the lines and words on the Traffic Management layer; find() knows the layouts' own shapes among them by their colours and
widths, as MiniSignals.lsp draws them, and adds the cones, barriers and temporary bases, which are blocks."""
import math
import re

import backdrop
import model as M

CONE, BARRIER, BASE = "cone", "traffic barrier", "temporary base"
LONG = 2.52                          # metres: a barrier, as its block draws it
AREA, VAN, WALKWAY, RAMP = "#96c896", "#ffec00", "#ececec", "#ffdc00"     # the colours of ms-sw-fill
EARTH, TRENCH, MAT = "#8b7459", "#5d4a38", "#77797b"
VAN_LONG, VAN_WIDE = 5.3, 1.95
CLEAR = 1.0                          # metres from the middle of a lane within which something stands in the way of its traffic


def read(cad, layer, box, S):
    """{"lines": shapes, "words": [(text, place, angle, height)]} on the Traffic Management layer, leaving out its blocks."""
    out, at = {"lines": backdrop.read(cad, [layer], box, S, False, False)[0], "words": []}, 0
    while True:
        r = cad.tool("query_entities", type="Text", window=[[box[0], box[1]], [box[2], box[3]]], layer=layer, offset=at, limit=500)
        for e in r["entities"]:
            g = e["geometry"]
            t = str(g.get("value") or "").strip()
            if re.fullmatch(r"\d+ yds", t):
                out["words"].append((t, backdrop.xy(g.get("alignPt") or g["insert"]), float(g.get("rotation") or 0), float(g.get("height") or 0)))
        at += r["returned"]
        if at >= r["count"] or not r["returned"]:
            return out


def plates(words):
    """The distance plates that are drawn and not blocks, as signs.read gives signs."""
    out = []
    for t, p, a, h in words:
        k = h / 0.3                                              # as ms-sw-plate draws them
        if k > 0:
            out.append({"name": "Distance Plate drawn", "tab": "T_Signs", "p": (p[0] + math.sin(a) * 0.25 * k, p[1] - math.cos(a) * 0.25 * k), "a": a, "k": k,
                        "face": {"b": [-0.92, 0, 0.92, 0.5], "o": [["f", "#16181a", [[-0.92, 0, 0.92, 0, 0.92, 0.5, -0.92, 0.5]]], ["f", "#ffffff", [[-0.89, 0.03, 0.89, 0.03, 0.89, 0.47, -0.89, 0.47]]],
                                                                  ["t", "#16181a", 0, 0.25, 0.3, t, 1, 2, 0, 1]]}})
    return out


def band(pts, w):
    """The outline of a wide line."""
    return M.offset(pts, w / 2) + M.offset(pts, -w / 2)[::-1]


def inside(p, q):
    n = False
    for a, b in zip(q, q[1:] + q[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            n = not n
    return n


def mean(q): return sum(p[0] for p in q) / len(q), sum(p[1] for p in q) / len(q)


def find(drawn, near, S):
    """In drawing units: {"cones": [(place, whether it has a lamp)], "barriers": [(middle, angle, metres long)], "bases": [(place, angle)],
    "vans": [(its front, the way it points)], "ramps": [(middle, the way along the kerb, metres long)], "ground": [(colour, outline)]}"""
    lines = [(M.clean(s[1]), s[2], s[3] / S) for s in (drawn.get("works") or {}).get("lines", ()) if s[0] == "line"]
    lines = [l for l in lines if len(l[0]) > 1]
    of = lambda name: [b for b in drawn["blocks"] if b["name"].lower() == name and near(b["p"])]
    rings = []
    for q, _, w in lines:                                        # the donut round a cone that has a lamp
        if len(q) > 11 and M.dist(q[0], q[-1]) < 0.2 * S and 0.04 < w < 0.3:
            c = mean(q[:-1] if M.dist(q[0], q[-1]) < 1e-6 * S else q)
            if all(0.2 * S < M.dist(p, c) < 0.5 * S for p in q):
                rings.append(c)
    out = {"cones": [(b["p"], any(M.dist(b["p"], c) < 0.15 * S for c in rings)) for b in of(CONE)], "barriers": [], "vans": [], "ramps": [], "ground": [],
           "bases": [(b["p"], b["a"]) for b in of(BASE)]}
    bs = [(M.add(b["p"], (-math.sin(b["a"]), math.cos(b["a"])), 0.1 * b["k"]), b["a"], LONG * b["k"] / S) for b in of(BARRIER)]
    for i, (p, a, long) in enumerate(bs):                        # a row of them is set out to fit, each over the end of the last: cut them to meet
        u = (math.cos(a), math.sin(a))
        for j, (q, b, _) in enumerate(bs):
            d = M.sub(q, p)
            if i != j and abs(math.sin(a - b)) < 0.2 and abs(M.cross(u, d)) < 0.3 * S and abs(M.dot(u, d)) > 0.3 * S:
                long = min(long, abs(M.dot(u, d)) / S)
        out["barriers"].append((p, a, long))
    wide = lambda c, lo, hi: [l for l in lines if l[1] == c and lo <= l[2] <= hi and near(l[0][0])]
    bonnets = wide(VAN, 1.0, 1.3)
    for q, _, _ in wide(VAN, 1.6, 2.0):
        mid = M.add(q[0], M.sub(q[-1], q[0]), 0.5)
        b = min((mean(b[0]) for b in bonnets), key=lambda p: M.dist(p, mid), default=None)
        if b and M.dist(b, mid) < 4 * S:
            u = M.unit(M.sub(b, mid))
            out["vans"].append((M.add(mid, u, VAN_LONG / 2 * S), math.atan2(u[1], u[0])))
    for q, _, w in wide(RAMP, 0.7, 1.1):
        u = M.sub(q[-1], q[0])
        out["ramps"].append((M.add(q[0], u, 0.5), math.atan2(u[1], u[0]), math.hypot(*u) / S))
    for q, _, w in wide(WALKWAY, 0.5, 5):
        out["ground"].append((MAT, band(q, w * S)))
    rims = [q for q, c, w in lines if c == "#ff0000" and abs(w - 0.06) < 0.015 and len(q) > 3]
    for q, _, w in wide(AREA, 0.3, 30):
        area = band(q, w * S)
        dug = [r for r in rims if inside(mean(r), area) and all(M.dist(mean(r), v[0]) > 2 * S for v in out["vans"])]
        if dug:                                                  # the working space is marked inside it: the rest is clear round it
            out["ground"] += [(EARTH, r) for r in dug]
        else:
            out["ground"].append((EARTH, area))
            long = M.length(q)                                   # the hole itself, clear of the edge
            if long > 2 * S and w > 1:
                out["ground"].append((TRENCH, band(M.cut(q, 0.5 * S, long - 0.5 * S), (w - 0.8) * S)))
    return out


def blocking(got, lanes, S):
    """How many cones, barriers and vans stand in the way of the traffic, which keeps to the model's lanes. lanes: [points]"""
    spots = [p for p, _ in got["cones"]] + [M.add(p, (math.cos(a), math.sin(a)), k * long / 3 * S) for p, a, long in got["barriers"] for k in (-1, 0, 1)] + \
            [M.add(p, (math.cos(a), math.sin(a)), -2.6 * S) for p, a in got["vans"]]
    n = 0
    for p in spots:
        for q in lanes:
            if any(near_line(p, a, b) < CLEAR * S for a, b in zip(q, q[1:])):
                n += 1
                break
    return n


def near_line(p, a, b):
    d = M.sub(b, a)
    k = min(max(M.dot(M.sub(p, a), d) / max(M.dot(d, d), 1e-12), 0), 1)
    return M.dist(p, M.add(a, d, k))
