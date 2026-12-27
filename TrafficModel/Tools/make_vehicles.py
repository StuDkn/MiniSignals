"""Makes ../vehicles.json, the vehicles of the 3D drive. Only needed to change them; it wants numpy, which Mini Signals does not.
  python3 Tools/make_vehicles.py <folder with the .glb files named in WANT>

The cars, the van and the single-deck bus are by Michael van Bonn, 3dcity.live (https://github.com/mvb78/3dcity-assets), and the
double-deck bus and the lorry's cab are "Double-Decker Bus" and "Tractor Unit" by vinish.dev (https://vinish.dev/free-3d-models/).
Both are CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). They are changed here: what cannot be seen from outside is
taken off, the rest is made simpler, they are mirrored to be right-hand drive with the doors on the left, and the rear number
plates are yellow. The trailer is drawn here."""
import base64, heapq, json, math, os, struct, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))

# ours: the file, which way it faces, its length if it is to be stretched, how many triangles to keep, whether to mirror it
WANT = {"compact": ("compact-max", "x", 0, 4200, 1), "hatch": ("hatchback-sports-max", "x", 0, 4200, 1), "estate": ("estate-max", "x", 0, 4200, 1),
        "saloon": ("sedan-max", "x", 0, 4200, 1), "suv": ("suv-max", "x", 0, 4200, 1), "van": ("delivery-max", "x", 5.6, 4200, 1),
        "single": ("solo-bus-max", "x", 12, 5000, 1), "decker": ("double-decker-bus", "z", 12, 9000, 1), "cab": ("tractor-unit", "z", 5.8, 9000, 1)}
WHEEL = 700
OFF = ("lens", "lens_dim", "glass_clear")                        # clear covers, which would hide the lamps
DARK, TYRE, GLASS = [38, 40, 44], [30, 31, 33], "glass"
NAMED = {"paint": "paint", "paint_blue": "paint", "livery_double": "paint", "red": "tail", "lamp_red": "tail", "glass": GLASS, "glass_tint": GLASS, "glass_dark": GLASS,
         "windows": GLASS, "screen": GLASS, "plastic": DARK, "trim": DARK, "skin": DARK, "tyre": TYRE, "sidewall": TYRE, "tread_steer": TYRE, "tread_drive": TYRE,
         "signs": [255, 176, 40], "led": [240, 244, 250], "lamp": [240, 242, 245], "step": [120, 124, 130], "chequer": [120, 124, 130], "mesh": DARK,
         "white": "plate", "plate": "plate", "seat": DARK, "seat_insert": DARK, "seat_driver": DARK, "floor": DARK, "screens": DARK, "labels": DARK, "visor": GLASS}


def glb(path):
    """Every triangle of a file, in metres: [(node, material, its colour, (n, 3, 3))]"""
    b = open(path, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); data = b[28 + n:]
    def read(i):
        a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]
        t = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]]; w = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        o, size = v.get("byteOffset", 0) + a.get("byteOffset", 0), np.dtype(t).itemsize * w
        step = v.get("byteStride") or size
        raw = np.frombuffer(data, "u1", (a["count"] - 1) * step + size, o)
        return np.frombuffer(np.lib.stride_tricks.as_strided(raw, (a["count"], size), (step, 1)).tobytes(), t).reshape(a["count"], w)
    out = []
    for q in j["nodes"]:
        if "mesh" not in q:
            continue
        x, y, z, w = q.get("rotation", (0, 0, 0, 1))
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        for p in j["meshes"][q["mesh"]]["primitives"]:
            v = read(p["attributes"]["POSITION"]).astype(float) * np.array(q.get("scale", (1, 1, 1))) @ R.T + np.array(q.get("translation", (0, 0, 0)))
            m = j["materials"][p["material"]]
            out.append((q.get("name", ""), m["name"].lower(), m.get("pbrMetallicRoughness", {}).get("baseColorFactor", (1, 1, 1, 1)), v[read(p["indices"])[:, 0]].reshape(-1, 3, 3)))
    return out


def colour(name, c):
    if name in NAMED:
        return NAMED[name]
    return [min(255, max(22, round(255 * min(v, 1) ** (1 / 2.2)))) for v in c[:3]]


def seen(tri):
    """Which triangles can be seen from outside, looked at from 38 sides."""
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    k = np.clip(np.ceil(np.sqrt(np.linalg.norm(np.cross(e1, e2), axis=1) / 2) / 0.007).astype(int) ** 2, 3, 40000)
    of = np.repeat(np.arange(len(tri)), k); r = np.random.default_rng(1); u, v = r.random(len(of)), r.random(len(of)); s = u + v > 1; u[s], v[s] = 1 - u[s], 1 - v[s]
    p = tri[of, 0] + e1[of] * u[:, None] + e2[of] * v[:, None]
    count = np.zeros(len(tri), int)
    for up, turns in ((0, 12), (20, 12), (50, 12), (90, 1), (-12, 1)):
        for i in range(turns):
            a, b = 2 * math.pi * (i + 0.5) / turns, math.radians(up)
            d = np.array([math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b)]); x = np.array([-math.sin(a), math.cos(a), 0]); y = np.cross(d, x)
            X, Y, Z = ((p @ x) / 0.012).round().astype(int), ((p @ y) / 0.012).round().astype(int), p @ d
            at = (X - X.min()) * (Y.max() - Y.min() + 1) + Y - Y.min(); top = np.full(at.max() + 1, -1e9); np.maximum.at(top, at, Z)
            count += np.bincount(of[Z > top[at] - 0.008], minlength=len(tri))
    return count > np.minimum(k * 0.04, 6)


def simpler(tri, kind, want):
    """The same shape with about `want` triangles: edges are closed up in order of how little it changes (quadric errors)."""
    pts, idx = np.unique(tri.reshape(-1, 3).round(4), axis=0, return_inverse=True); F = idx.reshape(-1, 3); kind = np.asarray(kind)
    ok = (F[:, 0] != F[:, 1]) & (F[:, 1] != F[:, 2]) & (F[:, 0] != F[:, 2]); F, kind = F[ok], kind[ok]
    n = np.cross(pts[F[:, 1]] - pts[F[:, 0]], pts[F[:, 2]] - pts[F[:, 0]]); area = np.linalg.norm(n, axis=1); ok = area > 1e-9; F, kind, n, area = F[ok], kind[ok], n[ok], area[ok]; n /= area[:, None]
    P = [tuple(p) for p in pts]; Q = np.zeros((len(P), 4, 4)); pl = np.c_[n, -(n * pts[F[:, 0]]).sum(1)]
    for k in range(3):
        np.add.at(Q, F[:, k], pl[:, :, None] * pl[:, None, :] * area[:, None, None])
    faces, at, edge = {i: list(f) for i, f in enumerate(F.tolist())}, [set() for _ in P], {}
    for i, f in faces.items():
        for a, b in zip(f, f[1:] + f[:1]):
            at[a].add(i); edge.setdefault((min(a, b), max(a, b)), []).append(i)
    for (a, b), fs in edge.items():                              # keep the outline of each part and each colour
        if len(fs) != 2 or kind[fs[0]] != kind[fs[1]]:
            for i in fs:
                d = pts[b] - pts[a]; m = np.cross(d, n[i]); L = np.linalg.norm(m)
                if L > 1e-9:
                    m = np.r_[m / L, 0]; m[3] = -m[:3] @ pts[a]; q = np.outer(m, m) * (d @ d) * 8; Q[a] += q; Q[b] += q
    stamp, heap = [0] * len(P), []
    def cost(a, b):
        q = Q[a] + Q[b]; best = None
        tries = [P[a], P[b], tuple((u + v) / 2 for u, v in zip(P[a], P[b]))]
        if abs(np.linalg.det(q[:3, :3])) > 1e-12:
            o = np.linalg.solve(q[:3, :3], -q[:3, 3])
            if math.dist(o, tries[2]) < 2 * math.dist(P[a], P[b]): tries.append(tuple(o))
        for p in tries:
            v = np.array((*p, 1.0)); c = float(v @ q @ v) + 1e-7 * math.dist(P[a], P[b])
            if best is None or c < best[0]: best = c, p
        return best
    def push(a, b):
        c, p = cost(a, b); heapq.heappush(heap, (c, a, b, stamp[a], stamp[b], p))
    for a, b in edge: push(a, b)
    def normal(p, q, r):
        u, v = [q[i] - p[i] for i in range(3)], [r[i] - p[i] for i in range(3)]; return u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
    while len(faces) > want and heap:
        c, a, b, sa, sb, p = heapq.heappop(heap)
        if stamp[a] != sa or stamp[b] != sb: continue
        bad = False
        for v, o in ((a, b), (b, a)):
            for i in at[v]:
                f = faces[i]
                if o in f: continue
                m, w = normal(*(P[k] for k in f)), normal(*(p if k == v else P[k] for k in f)); L = math.hypot(*m) * math.hypot(*w)
                if L < 1e-14 or sum(x * y for x, y in zip(m, w)) < 0.3 * L: bad = True; break
            if bad: break
        if bad: continue
        P[a] = p; Q[a] += Q[b]
        for i in list(at[b]):
            f = faces[i]
            if a in f:
                for k in f: at[k].discard(i)
                del faces[i]
            else:
                f[f.index(b)] = a; at[a].add(i)
        at[b] = set(); stamp[a] += 1; stamp[b] += 1
        for k in {k for i in at[a] for k in faces[i]} - {a}: push(min(a, k), max(a, k))
    ids = sorted(faces)
    return np.array([[P[k] for k in faces[i]] for i in ids]), kind[ids]


def pack(tri, kinds, table, crease=42):
    """Triangles as base64: corners of 3 int16 (mm), 3 int8 (normal) and a colour's number; and their order in threes."""
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]); L = np.linalg.norm(n, axis=1, keepdims=True); unit = n / np.maximum(L, 1e-12)
    near, keys = {}, [[tuple(k) for k in t] for t in (tri * 1000).round().astype(int).tolist()]
    for i, t in enumerate(keys):
        for k in t: near.setdefault(k, []).append(i)
    corners, order = {}, []
    for i, t in enumerate(keys):
        if L[i] < 1e-10 or len(set(t)) < 3: continue
        for k in t:
            js = near[k]; use = [j for j in js if unit[j] @ unit[i] > math.cos(math.radians(crease))]       # round where it bends a little, sharp where it bends a lot
            m = n[use].sum(0); m = m / (np.linalg.norm(m) or 1)
            order.append(corners.setdefault((*k, *(int(round(v * 127)) for v in m), int(kinds[i])), len(corners)))
    used = sorted({k[6] for k in corners}); new = {c: i for i, c in enumerate(used)}
    assert len(corners) < 65536
    return {"v": base64.b64encode(b"".join(struct.pack("<hhhbbbB", *k[:6], new[k[6]]) for k in corners)).decode(), "i": base64.b64encode(struct.pack("<%dH" % len(order), *order)).decode(), "c": [table[c] for c in used]}


def vehicle(path, faces, length, want, mirror):
    table, sets, wheels, tyres = [], [], {}, []
    for node, name, c, t in sorted(glb(path), key=lambda q: q[1] != "tyre"):         # the tyres first: they say where the wheels are
        if name in OFF: continue
        t = np.stack([t[..., 0], -t[..., 2], t[..., 1]], -1) if faces == "x" else np.stack([t[..., 2], t[..., 0], t[..., 1]], -1)       # forward, left, up
        if mirror: t = t[:, ::-1] * np.array([1, -1, 1])
        c = colour(name, c)
        if name == "red" and "bus" not in path and "delivery" not in path: c = "tail"
        def add(t, c, to):
            if len(t):
                if c not in table: table.append(c)
                to.append((t, np.full(len(t), table.index(c))))
        if "wheel" in node.lower() and "steering" not in node.lower() or name in ("tyre", "rim"):
            mid = t.mean(1)
            if faces == "x" and "bus" not in path:
                if name == "tyre":
                    for back in (0, 1): q = t[(mid[:, 0] < 0) == back].reshape(-1, 3); tyres.append((q.min(0), q.max(0)))
                on = np.any([(mid[:, 0] > a[0]) & (mid[:, 0] < b[0]) & (mid[:, 2] < b[2]) for a, b in tyres], 0)
                add(t[~on], c, sets); t, mid = t[on], mid[on]    # a grille may be of the same stuff as the wheels
            for right in (0, 1):
                for back in (0, 1):
                    add(t[((mid[:, 1] < 0) == right) & ((mid[:, 0] < 0 if faces == "x" else mid[:, 0] < -1) == back)], c, wheels.setdefault((back, right), []))
        elif c == "plate":
            front = t.mean(1)[:, 0] > 0; add(t[front], [238, 240, 240], sets); add(t[~front], [246, 200, 20], sets)
        else: add(t, c, sets)
    body, kind = np.concatenate([t for t, _ in sets]), np.concatenate([k for _, k in sets])
    keep = seen(body); body, kind = body[keep], kind[keep]; had = len(keep), len(body)
    # its ends, by the painted body rather than whatever sticks out
    x1, x0 = body[..., 0].max(), body[..., 0].min(); s = length / (x1 - x0) if length else 1
    move = lambda t: (t - np.array([x1, 0, 0])) * np.array([s, 1, 1])
    body, kind = simpler(move(body), kind, want)
    res = {"body": pack(body, kind, table), "wheels": [], "high": round(float(body[..., 2].max()), 3), "len": round(float((x1 - x0) * s), 3)}
    for (back, right), ws in sorted(wheels.items()):
        t = move(np.concatenate([q for q, _ in ws])); lo, hi = t.reshape(-1, 3).min(0), t.reshape(-1, 3).max(0); mid = (lo + hi) / 2
        if not back and not right: half = float(hi[1] - lo[1]) / 2      # all have the front wheel, with its outside where theirs was
        out = float(lo[1]) + half if right else float(hi[1]) - half
        res["wheels"].append([round(float(mid[0]), 3), round(out, 3), -1 if right else 1])
        if not back and not right:
            r = float(hi[2] - lo[2]) / 2; w = (t - mid) * np.array([1 / s, 1, 1]); k = np.concatenate([q for _, q in ws]); on = seen(w); w, k = simpler(w[on], k[on], WHEEL)
            res["r"], res["wheel"] = round(r, 3), pack(w, k, table)
    print("%-8s %6d triangles, %6d can be seen, %5d kept; %.2f m long, %.2f high, wheels %s" % (os.path.basename(path)[:-4], *had, len(body), res["len"], res["high"], res["wheels"]))
    return res


def trailer(cab):
    """A 13.5 m curtain-sided trailer: three axles, side guards, landing legs, doors, lamps, reflective tape and a yellow plate."""
    table, T, K = ["paint", [226, 229, 232], [40, 42, 46], [96, 100, 106], "tail", [246, 200, 20], [208, 40, 36], [150, 154, 160], [240, 150, 30]], [], []
    def quad(a, b, c, d, k): T.extend([(a, b, c), (a, c, d)]); K.extend([k, k])
    def box(x0, x1, y0, y1, z0, z1, k, r=0.0):                   # r: how round its upright corners and top edges are
        ring = []
        for cx, cy, a0 in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
            ring += [(cx, cy, math.radians(a0 + 30 * i)) for i in range(4 if r else 1)]
        lay = [(z0, r), (z1 - r, r)] + ([(z1 - r + r * math.sin(math.radians(30 * i)), r * math.cos(math.radians(30 * i))) for i in (1, 2, 3)] if r else [])
        rows = [[(cx + q * math.cos(a), cy + q * math.sin(a), z) for cx, cy, a in ring] for z, q in lay] if r else [[(x1, y1, z), (x0, y1, z), (x0, y0, z), (x1, y0, z)] for z in (z0, z1)]
        for lo, hi in zip(rows, rows[1:]):
            for i in range(len(lo)):
                j = (i + 1) % len(lo); quad(lo[i], lo[j], hi[j], hi[i], k)
        for row, flip in ((rows[0], 1), (rows[-1], 0)):
            for i in range(1, len(row) - 1):
                f = (row[0], row[i], row[i + 1]); T.append(f[::-1] if flip else f); K.append(k)
    box(-13.5, 0, -1.24, 1.24, 1.2, 4.0, 1, 0.05)                # frame and roof
    for s in (1, -1):
        y = lambda a, b: (min(s * a, s * b), max(s * a, s * b))
        for i in range(24): box(-13.28 + i * 0.545, -13.28 + (i + 1) * 0.545 - 0.03, *y(1.2, 1.262), 1.34, 3.8, 0, 0.02)       # the curtain, in folds
        box(-13.45, -0.05, *y(1.2, 1.255), 1.2, 1.3, 7)          # the rave along the bottom, its straps and its tape
        for i in range(24): box(-13.02 + i * 0.545, -12.98 + i * 0.545, *y(1.26, 1.275), 1.24, 1.5, 2)
        for i in range(14): box(-13.2 + i * 0.95, -12.75 + i * 0.95, *y(1.25, 1.262), 1.215, 1.265, 5)
        for z in (0.5, 0.78): box(-7.0, -3.4, *y(1.16, 1.2), z, z + 0.12, 7)     # side guards
        for x in (-6.9, -5.2, -3.5): box(x, x + 0.08, *y(1.1, 1.16), 0.5, 1.2, 2)
        box(-2.95, -2.8, *y(0.75, 0.9), 0.35, 1.2, 3); box(-3.05, -2.7, *y(0.68, 0.97), 0.3, 0.35, 3)       # landing legs
        box(-11.85, -7.75, *y(0.78, 1.2), 1.08, 1.12, 2)         # over the wheels
        box(-13.3, -12.0, *y(0.4, 0.55), 0.85, 1.2, 2)
        box(-13.56, -13.45, *y(0.72, 1.14), 0.72, 0.9, 4); box(-13.555, -13.45, *y(0.6, 0.7), 0.74, 0.88, 8)    # lamps
        box(-13.53, -13.49, *y(0.02, 1.16), 1.36, 3.86, 1, 0.01)     # doors, their rods and the tape round them
        for a in (0.35, 0.85): box(-13.56, -13.53, *y(a, a + 0.035), 1.36, 3.86, 7)
        box(-13.545, -13.52, *y(1.12, 1.17), 1.4, 3.8, 6)
        box(-13.5, 0, *y(0.35, 0.5), 0.95, 1.2, 2)               # the chassis
        for x in (-2.0, -5.0): box(x, x + 0.1, *y(1.262, 1.275), 1.1, 1.16, 8)
    box(-13.545, -13.52, -1.12, 1.12, 1.38, 1.43, 6)
    box(-13.5, -13.42, -1.18, 1.18, 0.55, 1.0, 2)                # the bumper and the plate
    box(-13.515, -13.49, -0.26, 0.26, 0.6, 0.72, 5)
    box(-0.05, 0.02, -1.1, 1.1, 1.4, 3.7, 1, 0.01)
    r = cab["r"]; ax = (-8.3, -9.61, -10.92)
    for x in ax: box(x - 0.07, x + 0.07, -0.9, 0.9, r - 0.07, r + 0.07, 2)
    return {"body": pack(np.array(T, float), np.array(K), table), "wheels": [[x, s * 1.06, s] for x in ax for s in (1, -1)], "r": r, "high": 4.0, "len": 13.5, "wheel": cab["wheel"]}


def one(k, folder): f, faces, length, want, mirror = WANT[k]; return k, vehicle(os.path.join(folder, f + ".glb"), faces, length, want, mirror)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(min(5, os.cpu_count() or 1)) as ex:
        out = dict(ex.map(one, WANT, [sys.argv[1]] * len(WANT)))
    out["trailer"] = trailer(out["cab"])
    with open(os.path.join(os.path.dirname(HERE), "vehicles.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    print(os.path.getsize(os.path.join(os.path.dirname(HERE), "vehicles.json")) // 1024, "KB")
