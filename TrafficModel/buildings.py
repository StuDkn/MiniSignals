"""Real buildings round the junction: their outlines from OpenStreetMap, and how high they are from the Environment Agency's
laser survey of England. No window or CADCraft in it, except draw() and drawn(), which put outlines in the drawing and read them back.

Everything is in metres on the Ordnance Survey's National Grid. A place in the drawing is turned into that by a Fit.
The two services are asked only for the area; nothing about the drawing or who is asking is sent."""
import json
import math
import re
import struct
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor

LAYER = "MS_Buildings"                 # has BUILD in its name, so the 3D drive stands it up
APP = "MSBUILDING"                     # hidden data on each outline: which building it is, and where its height came from
CREDIT = "Building outlines \u00a9 OpenStreetMap contributors (ODbL). Heights \u00a9 Environment Agency (Open Government Licence)."
MAPS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")
SURVEY = "https://environment.data.gov.uk/spatialdata/lidar-composite-%s-1m/wcs"
SURFACE = "digital-surface-model-last-return-dsm", "9ba4d5ac-d596-445a-9056-dae3ddec0178__Lidar_Composite_Elevation_LZ_DSM_1m"
GROUND = "digital-terrain-model-dtm", "13787b9a-26a4-4775-8523-806d13af58fc__Lidar_Composite_Elevation_DTM_1m"
POSTCODES = "https://api.postcodes.io/postcodes/"
USUAL, STOREY, LEAST = 6.0, 3.0, 2.0   # metres: where nothing says, each floor, and what is too low to be a building
OPEN_ = {"no", "roof", "carport", "canopy", "demolished", "ruins"}      # these have no walls to hide anything


class Trouble(ValueError):
    """Something to tell the user."""


# ---- the National Grid ------------------------------------------------------------
def _merc(la):
    a, b, f0, la0, n0 = 6377563.396, 6356256.909, 0.9996012717, math.radians(49), -100000.0
    n = (a - b) / (a + b)
    d, s = la - la0, la + la0
    return b * f0 * ((1 + n + 1.25 * n ** 2 + 1.25 * n ** 3) * d - (3 * n + 3 * n ** 2 + 2.625 * n ** 3) * math.sin(d) * math.cos(s)
                     + (1.875 * n ** 2 + 1.875 * n ** 3) * math.sin(2 * d) * math.cos(2 * s) - 35 / 24 * n ** 3 * math.sin(3 * d) * math.cos(3 * s)) + n0


def airy_to_grid(lat, lon):
    """Eastings and northings from a latitude and longitude on the old Ordnance Survey datum."""
    a, b, f0 = 6377563.396, 6356256.909, 0.9996012717
    la, lo = math.radians(lat), math.radians(lon) - math.radians(-2)
    e2 = 1 - b * b / (a * a)
    s, c, t = math.sin(la), math.cos(la), math.tan(la)
    v, r = a * f0 / math.sqrt(1 - e2 * s * s), a * f0 * (1 - e2) / (1 - e2 * s * s) ** 1.5
    h = v / r - 1
    n = _merc(la) + v / 2 * s * c * lo ** 2 + v / 24 * s * c ** 3 * (5 - t ** 2 + 9 * h) * lo ** 4 + v / 720 * s * c ** 5 * (61 - 58 * t ** 2 + t ** 4) * lo ** 6
    e = 400000 + v * c * lo + v / 6 * c ** 3 * (v / r - t ** 2) * lo ** 3 + v / 120 * c ** 5 * (5 - 18 * t ** 2 + t ** 4 + 14 * h - 58 * t ** 2 * h) * lo ** 5
    return e, n


def to_grid(lat, lon):
    """Eastings and northings from a GPS latitude and longitude: within a few metres. align() finds the rest."""
    la, lo, a, b = math.radians(lat), math.radians(lon), 6378137.0, 6356752.3142
    e2 = 1 - b * b / (a * a)
    v = a / math.sqrt(1 - e2 * math.sin(la) ** 2)
    x, y, z = v * math.cos(la) * math.cos(lo), v * math.cos(la) * math.sin(lo), (1 - e2) * v * math.sin(la)
    k, rx, ry, rz = 1 + 20.4894e-6, *(math.radians(q / 3600) for q in (-0.1502, -0.2470, -0.8421))
    x, y, z = -446.448 + k * x - rz * y + ry * z, 125.157 + rz * x + k * y - rx * z, -542.060 - ry * x + rx * y + k * z
    a, b = 6377563.396, 6356256.909
    e2, p = 1 - b * b / (a * a), math.hypot(x, y)
    la = math.atan2(z, p * (1 - e2))
    for _ in range(6):
        v = a / math.sqrt(1 - e2 * math.sin(la) ** 2)
        la = math.atan2(z + e2 * v * math.sin(la), p)
    return airy_to_grid(math.degrees(la), math.degrees(math.atan2(y, x)))


def to_gps(e, n):
    """The other way, by stepping towards it."""
    lat, lon = 54.0, -2.0
    for _ in range(8):
        x, y = to_grid(lat, lon)
        lat += (n - y) / 111200
        lon += (e - x) / (111200 * math.cos(math.radians(lat)))
    return lat, lon


def in_britain(e, n): return 1000 < e < 700000 and 4000 < n < 1300000


def letters(ref):
    """Eastings and northings from a grid reference such as TQ 300 800."""
    m = re.fullmatch(r"([A-HJ-Z])([A-HJ-Z])((?:\d\d){1,5})", re.sub(r"\s", "", ref.upper()))
    if not m:
        return None
    a, b = ("ABCDEFGHJKLMNOPQRSTUVWXYZ".index(c) for c in m.groups()[:2])
    e, n = ((a - 2) % 5) * 5 + b % 5, 19 - a // 5 * 5 - b // 5
    d = m[3]
    h = len(d) // 2
    k = 10 ** (5 - h)
    e, n = e * 100000 + int(d[:h]) * k + k // 2, n * 100000 + int(d[h:]) * k + k // 2
    return (e, n) if in_britain(e, n) else None


def find(text):
    """Where a place is: a grid reference, eastings and northings, latitude and longitude, or a postcode."""
    got = letters(text)
    if got:
        return got
    f = re.findall(r"-?\d+(?:\.\d+)?", text)
    if len(f) == 2 and re.fullmatch(r"[-\d.,\s\u00b0]+", text.strip()):
        a, b = map(float, f)
        if 49 < a < 61.5 and -9 < b < 2.5:
            return to_grid(a, b)
        if in_britain(a, b):
            return a, b
        raise Trouble("That place is not in Great Britain.")
    code = re.sub(r"\s", "", text.upper())
    if re.fullmatch(r"[A-Z]{1,2}\d[A-Z\d]?\d[A-Z]{2}", code):
        try:
            r = json.loads(ask(POSTCODES + code, 15))["result"]
        except urllib.error.HTTPError:
            r = None
        if r and r.get("eastings"):
            return float(r["eastings"]), float(r["northings"])
        raise Trouble("That postcode was not found.")
    raise Trouble("Type a postcode, a grid reference such as TQ 300 800, or a latitude and longitude.")


# ---- the services -------------------------------------------------------------------
def ask(url, wait=60, data=None):
    r = urllib.request.Request(url, urllib.parse.urlencode(data).encode() if data else None, {"User-Agent": "MiniSignals"})
    with urllib.request.urlopen(r, timeout=wait) as f:
        return f.read()


def outlines(e, n, r):
    """(buildings, roads) within r metres. A building: {"id", "ring", "tag": its height if OpenStreetMap has one, or None}. A road: (name, points)."""
    ps = [to_gps(e + x, n + y) for x in (-r, r) for y in (-r, r)]
    box = "%.6f,%.6f,%.6f,%.6f" % (min(p[0] for p in ps), min(p[1] for p in ps), max(p[0] for p in ps), max(p[1] for p in ps))
    code = '[out:json][timeout:40];(way["building"](%s);relation["building"]["type"="multipolygon"](%s);way["highway"](%s););out tags geom;' % (box, box, box)
    why = None
    for url in MAPS:
        try:
            return read_map(json.loads(ask(url, 50, {"data": code})))
        except (OSError, ValueError) as x:
            why = x
    raise Trouble("OpenStreetMap did not answer. Check the internet connection, or try again in a minute.") from why


def read_map(d):
    houses, roads = [], []
    for x in d["elements"]:
        t = x.get("tags") or {}
        if x["type"] == "way":
            parts = [[to_grid(p["lat"], p["lon"]) for p in x.get("geometry") or () if p]]
        else:
            parts = join([[to_grid(p["lat"], p["lon"]) for p in m["geometry"] if p] for m in x.get("members", ()) if m.get("role") != "inner" and m.get("geometry")])
        if "building" in t:
            if t["building"] in OPEN_ or t.get("location") == "underground":
                continue
            for i, p in enumerate(parts):
                ring = p[:-1] if len(p) > 3 and math.dist(p[0], p[-1]) < 0.01 else []
                if len(ring) >= 3 and abs(area(ring)) >= 6:
                    houses.append({"id": x["type"][0] + str(x["id"]) + (".%d" % i if i else ""), "ring": ring, "tag": tagged(t),
                                   "shape": t.get("roof:shape", ""), "made": t.get("building:material", ""), "kind": t["building"]})
        elif "highway" in t and len(parts[0]) > 1:
            roads.append((t.get("name", ""), parts[0]))
    return houses, roads


def tagged(t):
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*(m|')?", t.get("height", ""))
    if m:
        return float(m[1]) * (0.3048 if m[2] == "'" else 1)
    m = re.match(r"\s*(\d+(?:\.\d+)?)", t.get("building:levels", ""))
    return float(m[1]) * STOREY if m and float(m[1]) else None


def join(parts):
    """Closed rings from the pieces of one."""
    out, parts = [], [p for p in parts if len(p) > 1]
    while parts:
        ring = list(parts.pop(0))
        while math.dist(ring[0], ring[-1]) > 0.01:
            for i, p in enumerate(parts):
                if math.dist(p[0], ring[-1]) < 0.01 or math.dist(p[-1], ring[-1]) < 0.01:
                    ring += (p if math.dist(p[0], ring[-1]) < 0.01 else p[::-1])[1:]
                    del parts[i]
                    break
            else:
                break
        if math.dist(ring[0], ring[-1]) < 0.01:
            out.append(ring)
    return out


def area(p): return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) / 2


class Heights:
    """How far whatever is there stands above the ground, a square metre at a time."""
    def __init__(self, e, n, r):
        self.x, self.y, self.n = int(e - r), int(n - r), int(2 * r)
        self.rows = None
        try:
            with ThreadPoolExecutor(2) as pool:                  # both at once, as each takes a few seconds
                top, low = pool.map(lambda k: self.grid(*k), (SURFACE, GROUND))
        except (OSError, ValueError, struct.error, IndexError):
            return                                               # outside England, or not answering: heights are guessed
        self.rows = [[a - b if a > -1000 and b > -1000 else None for a, b in zip(p, q)] for p, q in zip(top, low)]

    def grid(self, name, key):
        q = [("service", "WCS"), ("version", "2.0.1"), ("request", "GetCoverage"), ("coverageId", key), ("format", "image/tiff"),
             ("subset", "E(%d,%d)" % (self.x, self.x + self.n)), ("subset", "N(%d,%d)" % (self.y, self.y + self.n))]
        rows = tiff(ask(SURVEY % name + "?" + urllib.parse.urlencode(q), 60))
        if len(rows) != self.n or len(rows[0]) != self.n:
            raise ValueError("not the area asked for")
        return rows[::-1]                                        # the south row first

    def at(self, e, n):
        i, j = int(n) - self.y, int(e) - self.x
        return self.rows[i][j] if 0 <= i < self.n and 0 <= j < self.n else None


def tiff(b):
    """The numbers in a plain TIFF of 32 bit ones, in rows from the top."""
    o = {b"II": "<", b"MM": ">"}[b[:2]]
    at, = struct.unpack_from(o + "I", b, 4)
    tags = {}
    for i in range(struct.unpack_from(o + "H", b, at)[0]):
        t, kind, n = struct.unpack_from(o + "HHI", b, at + 2 + 12 * i)
        f = {3: "H", 4: "I"}.get(kind)
        if f:
            p = at + 10 + 12 * i
            if n * struct.calcsize(f) > 4:
                p, = struct.unpack_from(o + "I", b, p)
            tags[t] = struct.unpack_from("%s%d%s" % (o, n, f), b, p)
    W, H = tags[256][0], tags[257][0]
    if tags.get(259, (1,))[0] != 1 or tags[258][0] != 32 or tags.get(339, (1,))[0] != 3 or W * H > 4e7:
        raise ValueError("a kind of TIFF that is not read here")
    rows = [[0.0] * W for _ in range(H)]
    tiles = 324 in tags
    w, h = (tags[322][0], tags[323][0]) if tiles else (W, tags.get(278, (H,))[0])
    for k, p in enumerate(tags[324 if tiles else 273]):
        x, y = (k % -(-W // w) * w, k // -(-W // w) * h) if tiles else (0, k * h)
        for r in range(min(h, H - y)):
            v = struct.unpack_from("%s%df" % (o, w), b, p + 4 * w * r)
            rows[y + r][x:x + w] = v[:W - x]
    return rows


# ---- how high ------------------------------------------------------------------------
def inside(ring, step=1.0):
    """Points a metre apart inside an outline."""
    out, y0, y1 = [], min(p[1] for p in ring), max(p[1] for p in ring)
    y = math.floor(y0) + 0.5
    while y < y1:
        xs = sorted(a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) for a, b in zip(ring, ring[1:] + ring[:1]) if (a[1] > y) != (b[1] > y))
        for a, b in zip(xs[::2], xs[1::2]):
            x = math.floor(a) + 0.5
            x += step * (x < a)
            while x < b:
                out.append((x, y))
                x += step
        y += step
    return out


def align(houses, hs, reach=7):
    """How far the outlines are from the survey, (east, north) in metres: where most of what is inside them stands up
    and most of what is just outside does not. None when there is too little to go by."""
    if not hs.rows or len(houses) < 4:
        return None
    ins, outs, mine = [], [], {(int(x), int(y)) for h in houses for x, y in inside(h["ring"])}
    for h in houses:
        r = h["ring"] if area(h["ring"]) > 0 else h["ring"][::-1]
        ins += inside(r, 2.0)
        for a, b in zip(r, r[1:] + r[:1]):
            d = math.dist(a, b)
            for k in range(int(d / 3)):
                t = (k + 0.5) / int(d / 3)
                outs.append((a[0] + (b[0] - a[0]) * t + (b[1] - a[1]) / d * 1.5, a[1] + (b[1] - a[1]) * t - (b[0] - a[0]) / d * 1.5))
    outs = [p for p in outs if (int(p[0]), int(p[1])) not in mine]          # not where the house next door is
    ins, outs = ins[::max(1, len(ins) // 2500)], outs[::max(1, len(outs) // 2500)]
    up = [[v is not None and v > LEAST for v in row] for row in hs.rows]

    def share(ps, dx, dy):
        n = 0
        for x, y in ps:
            i, j = int(y + dy) - hs.y, int(x + dx) - hs.x
            n += 0 <= i < hs.n and 0 <= j < hs.n and up[i][j]
        return n / max(len(ps), 1)
    score = lambda d: share(ins, *d) - share(outs, *d)
    best = max(((x, y) for x in range(-reach, reach + 1) for y in range(-reach, reach + 1)), key=lambda d: (score(d), -math.hypot(*d)))
    best = max(((best[0] + x / 2, best[1] + y / 2) for x in (-1, 0, 1) for y in (-1, 0, 1)), key=lambda d: (score(d), -math.hypot(*d)))
    return best if share(ins, *best) > 0.6 and score(best) > 0.25 else None


def around(ring, k):
    """The box round an outline that lies along its edge k: (middle, the way along, half its length, half its width, how much of it is filled)."""
    a, b = ring[k], ring[(k + 1) % len(ring)]
    d = math.dist(a, b) or 1
    c, s = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    us, vs = [c * x + s * y for x, y in ring], [c * y - s * x for x, y in ring]
    u, v, L, W = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2, (max(us) - min(us)) / 2, (max(vs) - min(vs)) / 2
    return (c * u - s * v, s * u + c * v), (c, s), L, W, abs(area(ring)) / max(4 * L * W, 1e-9)


def lie(ring, k, across):
    """The box again, along the ridge: across says the ridge runs across edge k, not along it."""
    mid, (c, s), L, W, full = around(ring, k)
    return (mid, (-s, c), W, L, full) if across else (mid, (c, s), L, W, full)


def slope(p, box):
    """How far up a hipped roof a place is: 0 at the eaves and 1 at the ridge."""
    (x, y), (c, s), L, W, _ = box
    u, v = abs(c * (p[0] - x) + s * (p[1] - y)), abs(c * (p[1] - y) - s * (p[0] - x))
    return max(0.0, min(1 - v / W, (L - u) / W))


def off(p, box):
    """How far to the left of the middle line a place is."""
    (x, y), (c, s) = box[:2]
    return c * (p[1] - y) - s * (p[0] - x)


def thin(line, by):
    """The same line with fewer points, none of those left out further than this from it."""
    if len(line) < 3:
        return line
    (x0, y0), (x1, y1) = line[0], line[-1]
    far, i = max((abs(y0 + (y1 - y0) * (x - x0) / ((x1 - x0) or 1) - y), i) for i, (x, y) in enumerate(line[1:-1], 1))
    return [line[0], line[-1]] if far <= by else thin(line[:i + 1], by)[:-1] + thin(line[i:], by)


def pitched(W, rise): return [(round(-W, 2), round(-rise / 2, 2)), (0.0, round(rise / 2, 2)), (round(W, 2), round(-rise / 2, 2))]


def roof(ring, pts, shape="", house=False):
    """The roof that fits best: None for a flat one, or (kind, edge, across, numbers). It lies along that edge of the outline, or across it.
    "along": the same all the way along, so the numbers are its cross-section, [(metres left of the middle, metres above the middle height)].
    "hip": sloping in at the ends as well, [below the middle height at the eaves, above it at the ridge].
    pts: [(place, height)] from the survey. Without them it goes by the shape on the map, or by what a house usually has."""
    k = min(range(len(ring)), key=lambda i: (lambda b: b[2] * b[3])(around(ring, i)))
    ways = [(k, 0), (k, 1)]
    if around(ring, k)[2] < around(ring, k)[3]:
        ways.reverse()                                           # the long way first
    box = lie(ring, *ways[0])
    if abs(area(ring)) < 18 or box[4] < 0.5:
        return None
    if len(pts) < 14:
        W = box[3]
        if not (1.8 < W < 7.5 and box[4] > 0.72 and (shape in ("gabled", "hipped") or house and not shape)):
            return None
        return ("hip", *ways[0], [round(-0.35 * W, 2), round(0.35 * W, 2)]) if shape == "hipped" and len(ring) == 4 else ("along", *ways[0], pitched(W, 0.7 * W))
    zs = sorted(z for _, z in pts)
    mid = zs[len(zs) // 2]
    good = [(p, z) for p, z in pts if abs(z - mid) < 9]
    flat = sum(abs(z - mid) for _, z in good) / len(good)
    best, got = 0.68 * flat, None
    for w in ways:
        box = lie(ring, *w)
        if not 1.8 < box[3] < 22:
            continue
        rows = {}
        for p, z in good:
            rows.setdefault(math.floor(off(p, box)), []).append(z)
        line = [(v + 0.5, sorted(r)[len(r) // 2]) for v, r in sorted(rows.items()) if len(r) > 1]
        line = [p for p in line if p[1] > LEAST]                 # not the ground beside it
        if len(line) < 4:
            continue
        line = line[1:-1]                                        # the survey blurs what is at the edge, so carry on the slope there
        ends = [(line[i][0], line[i][1], line[j][0], line[j][1]) for i, j in ((0, 1), (-1, -2))]
        for v, (x, y, x2, y2) in zip((-box[3], box[3]), ends):
            z = y + max(-1.2, min(1.2, (y - y2) / (x - x2))) * (v - x)
            line.insert(0 if v < 0 else len(line), (v, max(min(z, y), LEAST)))
        by = 0.45
        while len(thin(line, by)) > 6:
            by += 0.15
        line = thin(line, by)
        left = sum(abs(z - height(line, off(p, box))) for p, z in good) / len(good)
        if left < best and max(z for _, z in line) - min(z for _, z in line) > 0.9:
            best, got = left, ("along", *w, [(round(v, 2), round(z - mid, 2)) for v, z in line])
        if len(ring) == 4 and box[2] > 0.95 * box[3] and box[4] > 0.9:
            g = [slope(p, box) for p, _ in good]
            q, m = sum(g) / len(g), sum(z for _, z in good) / len(good)
            b = min(sum((x - q) * z for x, (_, z) in zip(g, good)) / max(sum((x - q) ** 2 for x in g), 1e-6), 1.3 * box[3])
            a = m - b * q
            left = sum(abs(z - a - b * x) for x, (_, z) in zip(g, good)) / len(good)
            if left < best and b > 0.9 and a > LEAST:
                best, got = left, ("hip", *w, [round(a - mid, 2), round(a + b - mid, 2)])
    return got


def height(line, v):
    """How high a cross-section is there."""
    if v <= line[0][0]:
        return line[0][1]
    for (a, y), (b, z) in zip(line, line[1:]):
        if v <= b:
            return y + (z - y) * (v - a) / ((b - a) or 1)
    return line[-1][1]


HOMES = {"house", "detached", "semidetached_house", "terrace", "residential", "bungalow", "yes", "apartments", "farm", "cottage", "pub"}
SHEDS = {"industrial", "warehouse", "retail", "supermarket", "commercial", "office", "hangar", "sports_centre", "school", "hospital", "university"}


def chance(s):
    """A number from 0 to 1 that is always the same for the same words."""
    return zlib.crc32(str(s).encode()) / 2 ** 32


def finish(h, high):
    """What the walls are faced in: brick, render, stone or panel. Neighbours tend to match."""
    said = h.get("made", "").lower()
    for k, names in (("brick", ("brick",)), ("render", ("plaster", "render", "stucco", "concrete")), ("stone", ("stone", "limestone", "flint", "granite")), ("panel", ("metal", "glass", "steel", "cladding"))):
        if any(n in said for n in names):
            return k
    size = abs(area(h["ring"]))
    if h.get("kind") in SHEDS and size > 250 or size > 900 or high > 16:
        return "panel" if chance(h["id"]) < 0.6 else "brick"
    x, y = h["ring"][0]
    v = chance((int(x // 45), int(y // 45))) if chance(h["id"]) < 0.7 else chance(h["id"] + "b")
    return "brick" if v < 0.65 else "render" if v < 0.9 else "stone"


def measure(houses, hs, shift):
    """Give each building its "high", its middle height; "how": survey, map or guess; its "roof"; and its "face"."""
    dx, dy = shift or (0, 0)
    for h in houses:
        pts = [(p, v) for p, v in ((p, hs.at(p[0] + dx, p[1] + dy)) for p in inside(h["ring"])) if v is not None] if hs.rows else []
        got = sorted(v for _, v in pts)
        mid = got[len(got) // 2] if len(got) >= 4 else 0
        h["high"], h["how"] = (mid, "survey") if mid >= LEAST else (h["tag"], "map") if h["tag"] else (USUAL, "guess")
        h["high"] = round(h["high"], 1)
        h["roof"] = roof(h["ring"], pts if h["how"] == "survey" else (), h.get("shape", ""), h.get("kind") in HOMES and abs(area(h["ring"])) < 260 and h["high"] < 13)
        h["face"] = finish(h, h["high"])


# ---- the drawing's place on the map ------------------------------------------------------
class Fit:
    """Turns metres in the drawing into the grid: a turn, then a move."""
    def __init__(self, turn=0.0, e=0.0, n=0.0): self.turn, self.e, self.n = turn, e, n
    def grid(self, p):
        c, s = math.cos(self.turn), math.sin(self.turn)
        return c * p[0] - s * p[1] + self.e, s * p[0] + c * p[1] + self.n
    def back(self, p):
        c, s, x, y = math.cos(self.turn), math.sin(self.turn), p[0] - self.e, p[1] - self.n
        return c * x + s * y, -s * x + c * y
    def keep(self): return [round(self.turn, 7), round(self.e, 3), round(self.n, 3)]


def match(d1, d2, g1, g2):
    """The Fit that puts two places in the drawing (metres) on two on the map."""
    a, b = math.dist(d1, d2), math.dist(g1, g2)
    if min(a, b) < 15:
        raise Trouble("Those two places are too close together. Choose two at least 15 m apart.")
    if abs(a - b) > max(1.5, 0.03 * b):
        raise Trouble("They are %.1f m apart in the drawing but %.1f m on the map, so one of them is not the same place. Match them again." % (a, b))
    t = math.atan2(g2[1] - g1[1], g2[0] - g1[0]) - math.atan2(d2[1] - d1[1], d2[0] - d1[0])
    f = Fit(math.atan2(math.sin(t), math.cos(t)))
    m, g = f.grid(((d1[0] + d2[0]) / 2, (d1[1] + d2[1]) / 2)), ((g1[0] + g2[0]) / 2, (g1[1] + g2[1]) / 2)
    f.e, f.n = g[0] - m[0], g[1] - m[1]
    return f


def placed(m):
    """(the model's Fit, whether it was matched by hand), or (None, False) when nobody has said where it is."""
    kept = next((j["geo"] for j in m.kind("junc") if j.get("geo")), None)
    if kept:
        return Fit(*kept), True
    p = m.kind("junc")[0]["pos"] if m.kind("junc") else (0, 0)
    return (Fit(), False) if in_britain(p[0] / m.S, p[1] / m.S) else (None, False)


# ---- CADCraft ------------------------------------------------------------------------------
def drawn(cad, layer=LAYER):
    """[(handle, height, points, which building, [what else is known], its own colour)] of the outlines on a layer that have a Thickness, in drawing units."""
    out, at = [], 0
    while True:                                                  # a few hundred at a time
        text = cad.lisp('(progn (setq msb-o "" msb-s (ssget "_X" (list (cons 0 "LWPOLYLINE") (cons 8 %s))) msb-n (if msb-s (sslength msb-s) 0) msb-i %d)'
                        ' (while (and (< msb-i msb-n) (< msb-i %d)) (setq msb-d (entget (ssname msb-s msb-i) (list %s)) msb-i (1+ msb-i))'
                        ' (if (and (assoc 39 msb-d) (> (cdr (assoc 39 msb-d)) 0)) (progn (setq msb-p "") (foreach g msb-d (if (= (car g) 10) (setq msb-p (strcat msb-p (rtos (cadr g) 2 4) "," (rtos (caddr g) 2 4) ";"))))'
                        ' (setq msb-x "") (foreach g (cdr (cadr (assoc -3 msb-d))) (if (= (car g) 1000) (setq msb-x (strcat msb-x (cdr g) "~"))))'
                        ' (setq msb-o (strcat msb-o (cdr (assoc 5 msb-d)) "|" (rtos (cdr (assoc 39 msb-d)) 2 4) "|" (itoa (cdr (assoc 70 msb-d))) "|" msb-p "|" msb-x "|" (cond ((assoc 420 msb-d) (strcat "#" (itoa (cdr (assoc 420 msb-d))))) ((assoc 62 msb-d) (itoa (cdr (assoc 62 msb-d)))) (T "")) "\\n")))))'
                        ' (strcat (itoa msb-n) "\\n" msb-o))' % (q(wild(layer)), at, at + 200, q(APP)))
        n, _, rest = text.partition("\n")
        for ln in rest.split("\n"):
            f = ln.split("|")
            if len(f) == 6:
                pts = [tuple(map(float, p.split(","))) for p in f[3].split(";") if p]
                out.append((f[0], float(f[1]), pts + pts[:1] * (int(f[2]) & 1), f[4].split("~")[0], f[4].split("~")[1:-1], f[5]))
        at += 200
        if at >= int(n):
            return out


def draw(cad, houses, fit, S):
    """Put outlines in the drawing, one undo step. Each one's Thickness is its height."""
    cad.lisp(drawing(houses, fit, S))


def layered(name, colour):
    """The Lisp that makes a layer, if there is not one. The command, as CADCraft's entmake makes no layers."""
    return '(if (not (tblsearch "LAYER" %s)) (command "_.-LAYER" "_New" %s "_Color" "%d" %s ""))' % (q(name), q(name), colour, q(name))


def drawing(houses, fit, S):
    """The Lisp that puts outlines in the drawing."""
    code = ["(progn (regapp %s) %s" % (q(APP), layered(LAYER, 33))]
    for h in houses:
        pts = [fit.back(p) for p in h["ring"]]
        code.append('(entmake (list (cons 0 "LWPOLYLINE") (cons 100 "AcDbEntity") (cons 8 %s) (cons 100 "AcDbPolyline") (cons 90 %d) (cons 70 1) (cons 39 %.4f) %s (list -3 (list %s %s))))' % (
            q(LAYER), len(pts), h["high"] * S, " ".join("(list 10 %.4f %.4f)" % (x * S, y * S) for x, y in pts), q(APP), " ".join("(cons 1000 %s)" % q(v) for v in (h["id"], h["how"], h.get("face", ""), told(h.get("roof"))))))
    return "\n".join(code) + ' "Y")'


def told(r):
    """A roof as words, to keep with its outline, and heard() to read them back."""
    if not r:
        return "flat"
    return "%s %d %d %s" % (*r[:3], " ".join("%g" % v for p in r[3] for v in (p if r[0] == "along" else (p,))))


def heard(s, corners):
    f = s.split()
    try:
        v = [float(x) for x in f[3:]]
        if f[0] == "along" and int(f[1]) < corners and len(v) >= 4:
            return "along", int(f[1]), int(f[2]), list(zip(v[::2], v[1::2]))
        if f[0] == "hip" and int(f[1]) < corners and len(v) == 2:
            return "hip", int(f[1]), int(f[2]), v
    except (IndexError, ValueError):
        pass
    return None


# ---- standing them up ------------------------------------------------------------------------
FACES = {"brick": ("#8a4a36", "#9a5a42", "#7d4334", "#a56a4e", "#8f5b45"), "render": ("#e6dfcf", "#d9d2c4", "#efe9dd", "#cfd6d4", "#e3d3b4"),
         "stone": ("#b8a98a", "#a89c84", "#c4b596"), "panel": ("#9aa3aa", "#7f8a93", "#b4b8b8", "#6f7c86")}
STYLE = {k: i for i, k in enumerate(FACES)}
SLATES, FELT = ("#4e545c", "#5a5d63", "#7a4a3a", "#4a4f57", "#6b4a40"), "#77746f"


def cut(poly, side):
    """The part of an outline where side(point) is not below 0."""
    out = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        x, y = side(a), side(b)
        if x >= 0:
            out.append(a)
        if (x > 0) != (y > 0) and abs(x - y) > 1e-9 and x and y:
            t = x / (x - y)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def stand(ring, high, words, name, ears, colour=None):
    """A building to draw, in metres: {"f": how it is faced, "c": its colour, "r": its roof's, "n": a number of its own, "w": walls, "t": the roof in
    triangles, "s": steep parts of it, which are wall, "k": a chimney}. A wall: [x, y, x, y, [how far along, how high, ...]]. words: what is kept with the outline."""
    if area(ring) < 0:
        n = len(ring)
        ring, turned = ring[::-1], lambda k: (n - 2 - k) % n     # the edges are numbered the other way
    else:
        turned = lambda k: k
    size, one = abs(area(ring)), chance(name)
    if len(words) >= 3:
        face, r = words[1], heard(words[2], len(ring))
        r = r and (r[0], turned(r[1]), *r[2:])
        if r and turned(0) and r[0] == "along":                  # and so left and right have changed over
            r = (*r[:3], [(-v, z) for v, z in reversed(r[3])])
    else:                                                        # drawn by the user, or brought in before roofs were
        face, r = finish({"id": name, "ring": ring}, high), roof(ring, (), "", size < 260 and high < 13) if words else None
    face = face if face in STYLE else "brick"
    low = lambda z: round(max(high + z, 2.0), 2)
    out = {"f": STYLE[face], "c": colour or FACES[face][int(chance((name, int(ring[0][0] // 40), int(ring[0][1] // 40)) if one < 0.3 else (int(ring[0][0] // 40), int(ring[0][1] // 40))) * len(FACES[face]))],
           "r": SLATES[int(chance((int(ring[0][0] // 60), int(ring[0][1] // 60))) * len(SLATES))] if r else FELT, "n": round(one, 3), "w": [], "t": [], "s": [], "k": []}
    box = lie(ring, *r[1:3]) if r else None
    line = r[3] if r and r[0] == "along" else None
    stops = [v for v, _ in line[1:-1]] if line else []
    top = (lambda p: low(height(line, off(p, box)))) if line else (lambda p: low(r[3][0])) if r else (lambda p: low(0))
    for a, b in zip(ring, ring[1:] + ring[:1]):
        d = math.dist(a, b)
        if d < 0.05:
            continue
        ts = [0.0, 1.0]
        if line:
            va, vb = off(a, box), off(b, box)
            ts += [(v - va) / (vb - va) for v in stops if min(va, vb) + 0.02 < v < max(va, vb) - 0.02]
        out["w"].append([round(v, 2) for v in (*a, *b)] + [[x for t in sorted(ts) for x in (round(t * d, 2), top((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)))]])
    lift = lambda tris, z: [round(v, 2) for p in tris for v in (p[0], p[1], z(p))]
    if line:
        for i, ((v0, z0), (v1, z1)) in enumerate(zip(line, line[1:])):
            part = ring if i == 0 else cut(ring, lambda p: off(p, box) - v0)
            part = part if i == len(line) - 2 else cut(part, lambda p: v1 - off(p, box))
            if len(part) > 2 and v1 > v0:
                out["s" if abs(z1 - z0) > 2.2 * (v1 - v0) else "t"] += lift(ears(part), top)
        v, z = max(line, key=lambda p: p[1])
        if face in ("brick", "stone") and size < 260 and one < 0.7 and box[2] > 2:
            u = box[2] - 0.5
            out["k"] = [round(box[0][0] + box[1][0] * u - box[1][1] * v, 2), round(box[0][1] + box[1][1] * u + box[1][0] * v, 2), low(z), round(math.atan2(box[1][1], box[1][0]), 3)]
    elif r:                                                      # hipped: two long sides and two ends, up to the ridge
        (x, y), (c, s), L, W, _ = box
        at = lambda u, v: (x + c * u - s * v, y + s * u + c * v)
        e, h, k = low(r[3][0]), low(r[3][1]), max(L - W, 0)
        A, B_, C, D = [(*at(*p), e) for p in ((-L, -W), (L, -W), (L, W), (-L, W))]
        P, Q = (*at(-k, 0), h), (*at(k, 0), h)
        for f in ((A, B_, Q, P), (B_, C, Q), (C, D, P, Q), (D, A, P)):
            for i in range(2, len(f)):
                out["t"] += [round(v, 2) for p in (f[0], f[i - 1], f[i]) for v in p]
    else:
        out["t"] = lift(ears(ring), top)
    return out


def neighbours(houses, roads):
    """Leave windows off walls that have another building against them, and put a front door on the side nearest a road.
    A wall gets a sixth number: 0 for no windows, 1 for windows, 2 for a door as well."""
    grid, rings = {}, [[tuple(w[:2]) for w in h["w"]] for h in houses]
    for i, r in enumerate(rings):
        xs, ys = [p[0] for p in r], [p[1] for p in r]
        for x in range(int(min(xs) // 20), int(max(xs) // 20) + 1):
            for y in range(int(min(ys) // 20), int(max(ys) // 20) + 1):
                grid.setdefault((x, y), []).append(i)

    def within(p, r):
        got = False
        for a, b in zip(r, r[1:] + r[:1]):
            if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]):
                got = not got
        return got
    for i, h in enumerate(houses):
        best = None
        for w in h["w"]:
            x0, y0, x1, y1 = w[:4]
            d = math.dist((x0, y0), (x1, y1))
            p = (x0 + x1) / 2 + (y1 - y0) / d * 0.5, (y0 + y1) / 2 - (x1 - x0) / d * 0.5
            w.append(0 if any(j != i and within(p, rings[j]) for j in grid.get((int(p[0] // 20), int(p[1] // 20)), ())) else 1)
            if w[5] and d > 2.6 and h["f"] != STYLE["panel"] and roads:
                k = min(math.dist(p, q) for q in roads)
                if best is None or k < best[0]:
                    best = k, w
        if best:
            best[1][5] = 2


def wild(s): return re.sub(r"([#@.*?~\[\],`-])", r"`\1", s)


def q(s): return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'
