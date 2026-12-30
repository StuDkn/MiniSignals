"""Checks the map sums, the survey's numbers and the matching, with made-up buildings and no internet: python3 Tools/test_buildings.py"""
import math, os, struct, sys
sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import buildings as B, drive, make_test

e, n = B.airy_to_grid(52 + 39 / 60 + 27.2531 / 3600, 1 + 43 / 60 + 4.5177 / 3600)      # Ordnance Survey's own worked example
assert math.dist((e, n), (651409.903, 313177.270)) < 0.01, (e, n)
for p in ((530000, 180000), (180000, 40000), (430000, 565000)):
    assert math.dist(B.to_grid(*B.to_gps(*p)), p) < 0.01
assert B.letters("SU 387 148") == (438750, 114850) and B.find("tq3080") == (530500, 180500) and B.find("530000, 180000") == (530000, 180000)
for bad in ("somewhere", "10, 20", "ZZ 12 34 5"):
    try: B.find(bad); raise SystemExit(bad + " was taken")
    except B.Trouble: pass

def tif(rows, tile=0, o=">"):
    H, W = len(rows), len(rows[0])
    if tile:
        body = [b"".join(struct.pack(o + "f", rows[y][x] if y < H and x < W else 0) for y in range(b, b + tile) for x in range(a, a + tile)) for b in range(0, H, tile) for a in range(0, W, tile)]
    else: body = [b"".join(struct.pack(o + "f", v) for r in rows for v in r)]
    k = len(body); tags = [(256, 3, 1, W), (257, 3, 1, H), (258, 3, 1, 32), (259, 3, 1, 1), (339, 3, 1, 3)] + ([(322, 3, 1, tile), (323, 3, 1, tile)] if tile else [(278, 3, 1, H)])
    at = 8 + 2 + 12 * (len(tags) + 1) + 4; data = at + 4 * k; offs = [data + sum(map(len, body[:i])) for i in range(k)]
    tags = sorted(tags + [(324 if tile else 273, 4, k, offs[0] if k == 1 else at)])
    out = (b"MM\0*" if o == ">" else b"II*\0") + struct.pack(o + "IH", 8, len(tags))
    for t, kind, c, v in tags: out += struct.pack(o + "HHI", t, kind, c) + (struct.pack(o + "HH", v, 0) if kind == 3 else struct.pack(o + "I", v))
    return out + b"\0" * 4 + struct.pack("%s%dI" % (o, k), *offs) + b"".join(body)
rows = [[x + 100.0 * y for x in range(37)] for y in range(21)]
for t, o in ((0, "<"), (0, ">"), (16, ">")): assert B.tiff(tif(rows, t, o)) == rows, (t, o)

# a street of houses, surveyed 3 m east and 2 m south of where the map has them, on sloping ground
E0, N0, R = 400000, 300000, 120
box = lambda x, y, w, d: [(E0 + x, N0 + y), (E0 + x + w, N0 + y), (E0 + x + w, N0 + y + d), (E0 + x, N0 + y + d)]
hs = [{"id": "w%d" % i, "ring": box(-70 + 25 * (i % 6), -30 + 45 * (i // 6), 9 + i % 3, 8 + i % 4), "tag": None} for i in range(12)]
hs += [{"id": "new", "ring": box(80, 80, 10, 10), "tag": 9.0}, {"id": "low", "ring": box(60, 80, 10, 10), "tag": None}]
def up(x, y): return next((5.0 + i for i, h in enumerate(hs[:12]) if h["ring"][0][0] + 3 <= x < h["ring"][1][0] + 3 and h["ring"][0][1] - 2 <= y < h["ring"][2][1] - 2), 0.0)
def ask(url, wait=0, data=None):
    top, x0, y0 = "surface" in url, E0 - R, N0 - R
    return tif([[50 + 0.05 * x + (up(x0 + x + .5, y0 + y + .5) if top else 0) for x in range(2 * R)] for y in range(2 * R - 1, -1, -1)], 64)
B.ask = ask; g = B.Heights(E0, N0, R); s = B.align(hs, g); assert s and math.dist(s, (3, -2)) <= 0.75, s
B.measure(hs, g, s); assert all(abs(h["high"] - 5 - i) < 0.11 and h["how"] == "survey" for i, h in enumerate(hs[:12])), hs
assert (hs[12]["high"], hs[12]["how"], hs[13]["high"], hs[13]["how"]) == (9.0, "map", 6.0, "guess")
def down(*a, **k): raise OSError("no answer")
B.ask = down; g = B.Heights(E0, N0, R); assert g.rows is None and B.align(hs, g) is None; B.measure(hs, g, None); assert hs[0]["high"] == 6.0

f = B.Fit(math.radians(37), E0, N0); a, b = (12.0, 5.0), (90.0, -40.0); k = B.match(a, b, f.grid(a), f.grid(b))
assert max(math.dist(k.grid(p), f.grid(p)) for p in ((0, 0), (300, 200))) < 1e-6 and math.dist(k.back(k.grid((7, 8))), (7, 8)) < 1e-6
for pair in ((a, b, f.grid(a), f.grid((70, -30))), (a, (13, 5), f.grid(a), f.grid((13, 5)))):
    try: B.match(*pair); raise SystemExit("a bad match was taken")
    except B.Trouble: pass
m = make_test.sample(); assert B.placed(m) == (None, False)
m.kind("junc")[0]["geo"] = f.keep(); q, by = B.placed(m); assert by and math.dist(q.grid(a), f.grid(a)) < 0.01

d = {"elements": [{"type": "way", "id": 1, "tags": {"building": "yes", "building:levels": "3"}, "geometry": [dict(zip(("lat", "lon"), B.to_gps(*p))) for p in box(0, 0, 9, 9) + box(0, 0, 9, 9)[:1]]},
     {"type": "way", "id": 2, "tags": {"building": "roof"}, "geometry": []}, {"type": "way", "id": 3, "tags": {"highway": "residential", "name": "High St"}, "geometry": [dict(zip(("lat", "lon"), B.to_gps(E0 + i, N0))) for i in (0, 50)]},
     {"type": "relation", "id": 4, "tags": {"building": "yes", "height": "30'"}, "members": [{"role": r, "geometry": [dict(zip(("lat", "lon"), B.to_gps(*p))) for p in q]} for r, q in
         (("outer", box(20, 0, 9, 9)[:3]), ("outer", [box(20, 0, 9, 9)[i] for i in (0, 3, 2)]), ("inner", box(22, 2, 3, 3)))]}]}
hs, rd = B.read_map(d); assert [(h["id"], round(h["tag"], 2), len(h["ring"])) for h in hs] == [("w1", 9.0, 4), ("r4", 9.14, 4)] and rd[0][0] == "High St", (hs, rd)
# roofs: a gable with a lower part behind it, a hipped one and a flat one, found again from the survey and stood up the same whichever way round the outline goes
cells = lambda r, f: [(p, f(*p)) for p in B.inside(r, 1.0)]
house = [(E0, N0), (E0 + 6, N0), (E0 + 6, N0 + 14), (E0, N0 + 14)]; shed = lambda x, y: 9 - 0.8 * abs(y - N0 - 4) if y < N0 + 8 else 3.0
r = B.roof(house, cells(house, shed)); assert r[0] == "along", r
got = B.stand(house, 5.8, ["survey", "brick", B.told(r)], "w1", drive.ears); turned = B.stand(house[::-1], 5.8, ["survey", "brick", B.told((r[0], (2 - r[1]) % 4, r[2], [(-v, z) for v, z in r[3][::-1]]))], "w1", drive.ears)
tops = lambda o: sorted((round(v[0] + (v[2] - v[0]) * s / math.dist(v[:2], v[2:4]), 1), round(v[1] + (v[3] - v[1]) * s / math.dist(v[:2], v[2:4]), 1), z) for v in o["w"] for s, z in zip(v[4][::2], v[4][1::2]))
assert tops(got) == tops(turned), (got, turned)
zs = got["t"][2::3] + got["s"][2::3]; assert 8 < max(zs) < 9.6 and 2.5 < min(zs) < 3.6, zs
size = lambda t: sum(abs((t[i + 3] - t[i]) * (t[i + 7] - t[i + 1]) - (t[i + 6] - t[i]) * (t[i + 4] - t[i + 1])) / 2 for i in range(0, len(t), 9)); assert abs(size(got["t"]) + size(got["s"]) - 84) < 1, "the roof does not cover the house"
sq = [(E0, N0), (E0 + 12, N0), (E0 + 12, N0 + 9), (E0, N0 + 9)]; hip = lambda x, y: 5 + 0.8 * min(x - E0, E0 + 12 - x, y - N0, N0 + 9 - y)
r = B.roof(sq, cells(sq, hip)); assert r[0] == "hip" and B.heard(B.told(r), 4) == r, r
o = B.stand(sq, 6.5, ["survey", "render", B.told(r)], "w2", drive.ears); assert len(o["t"]) == 6 * 9 and abs(max(o["t"][2::3]) - 8.6) < 0.7 and o["f"] == 1, o
assert B.roof(sq, cells(sq, lambda x, y: 7.0)) is None and B.heard("flat", 4) is None and B.heard("along 9 0 1 2 3 4", 4) is None and B.heard("along x", 4) is None
assert len(B.stand(sq, 7.0, ["survey"], "w3", drive.ears)["t"]) > 18, "outlines from before roofs get a usual one"
assert B.stand(sq, 7.0, [], "", drive.ears)["t"][2::3] == [7.0] * 6, "the user's own stay flat"
a, b = (B.stand([(x + d, y) for x, y in sq], 7.0, ["survey", "brick", "flat"], "w%d" % d, drive.ears) for d in (0, 12)); B.neighbours([a, b], [(E0 + 6, N0 - 5), (E0 + 18, N0 - 5)])
assert [w[5] for w in a["w"]] == [2, 0, 1, 1] and [w[5] for w in b["w"]] == [2, 1, 1, 0], (a["w"], b["w"])
print("building checks passed")
