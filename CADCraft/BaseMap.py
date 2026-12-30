"""A base to draw on when there is no survey: what the open map has round a place, put in the drawing on MS_Base_ layers.

Buildings, walls, hedges, trees and so on are as OpenStreetMap has them. It has no kerbs, only the middle of each road, so the kerbs and
footways here are worked out from that and the width it gives, or the usual width for that kind of road. No window in it."""
import json
import math
import re
from concurrent.futures import ThreadPoolExecutor

import buildings as B                  # in the TrafficModel folder: the National Grid, the services and the buildings

APP = "MSBASE"                         # hidden data on everything drawn: the place it is for, so that nothing is put in twice
NOTE = ("Base map from \u00a9 OpenStreetMap contributors (ODbL). Building heights \u00a9 Environment Agency (Open Government Licence).",
        "Kerbs and footways are ESTIMATED from road centre lines and usual widths. Not a survey: do not set out from it.")
# what can be brought in: (key, name, what it is, on to begin with)
KINDS = [("kerbs", "Kerbs", "Estimated from the middle of each road and its width. Not surveyed.", True),
         ("footways", "Footways", "The backs of footways, and paths. Estimated, like the kerbs.", True),
         ("centres", "Centre lines", "The middle of each road, as mapped", False),
         ("names", "Road names", "The name of each road, along it", True),
         ("buildings", "Buildings", "Their outlines, with heights and roofs for the 3D drive", True),
         ("walls", "Walls, hedges", "Walls, fences and hedges, each on a layer of its own", True),
         ("trees", "Trees", "Single trees and rows of trees", True),
         ("furniture", "Street furniture", "Bus stops, lamp columns, bollards, post boxes and so on, with their names", True),
         ("parking", "Car parks", "The edges of car parks", True),
         ("green", "Green, water", "The edges of grass, parks, woods and water", True),
         ("rail", "Railways", "The middle of each track, railway or tram", True)]
LAYERS = {"kerbs": ("MS_Base_Kerbs", 7), "footways": ("MS_Base_Footways", 132), "centres": ("MS_Base_Centre Lines", 9), "names": ("MS_Base_Road Names", 9),
          "wall": ("MS_Base_Walls", 32), "fence": ("MS_Base_Fences", 33), "hedge": ("MS_Base_Hedges", 94), "trees": ("MS_Base_Trees", 104),
          "furniture": ("MS_Base_Furniture", 141), "parking": ("MS_Base_Car Parks", 253), "green": ("MS_Base_Green", 84), "water": ("MS_Base_Water", 150),
          "rail": ("MS_Base_Railways", 40), "note": ("MS_Base_Note", 1)}
PARTS = {"walls": ("wall", "fence", "hedge"), "green": ("green", "water")}      # kinds that are on more than one layer
# full width, one-way width, width of a lane where lanes are counted, corner radius: metres
ROADS = {"motorway": (11, 11, 3.65, 10), "trunk": (7.3, 7.3, 3.65, 10), "primary": (7.3, 4.5, 3.5, 9), "secondary": (7.0, 4.5, 3.4, 8), "tertiary": (6.5, 4.2, 3.2, 7),
         "unclassified": (6.0, 4.2, 3.0, 6), "residential": (5.5, 4.2, 2.75, 6), "living_street": (4.8, 3.7, 2.75, 4), "road": (5.5, 4.0, 3.0, 6),
         "service": (4.5, 3.5, 2.75, 4), "busway": (6.5, 3.5, 3.25, 8), "track": (3.0, 3.0, 3.0, 3)}
SERVICE = {"driveway": 3.0, "alley": 3.0, "parking_aisle": 5.5, "drive-through": 3.0}
PATHS = {"footway": 2.0, "path": 1.5, "cycleway": 3.0, "steps": 2.0, "pedestrian": 5.0, "bridleway": 2.5}
FOOTWAY = 2.0                          # metres, where the width is not given
THINGS = {("highway", "bus_stop"): "Bus stop", ("highway", "street_lamp"): "Lamp column", ("highway", "traffic_signals"): "Signals", ("highway", "crossing"): "Crossing",
          ("highway", "speed_camera"): "Speed camera", ("barrier", "bollard"): "Bollard", ("barrier", "gate"): "Gate", ("barrier", "lift_gate"): "Barrier",
          ("barrier", "cycle_barrier"): "Cycle barrier", ("amenity", "post_box"): "Post box", ("amenity", "telephone"): "Telephone", ("amenity", "bench"): "Bench",
          ("amenity", "waste_basket"): "Bin", ("amenity", "bicycle_parking"): "Cycle parking", ("amenity", "grit_bin"): "Grit bin", ("amenity", "charging_station"): "Charging point",
          ("man_made", "surveillance"): "CCTV", ("man_made", "mast"): "Mast", ("man_made", "street_cabinet"): "Cabinet", ("man_made", "manhole"): "Manhole",
          ("power", "pole"): "Pole", ("power", "tower"): "Pylon", ("emergency", "fire_hydrant"): "Hydrant", ("advertising", "column"): "Advert column", ("advertising", "billboard"): "Billboard"}
GREEN = {("landuse", v) for v in ("grass", "forest", "meadow", "recreation_ground", "village_green", "flowerbed", "cemetery", "allotments")} | \
        {("natural", v) for v in ("wood", "scrub", "grassland", "heath")} | {("leisure", v) for v in ("park", "garden", "pitch", "playground", "golf_course")}


# ---- asking the map --------------------------------------------------------------------
def fetch(e, n, r):
    """Everything wanted within r metres each way, as OpenStreetMap gives it."""
    ps = [B.to_gps(e + x, n + y) for x in (-r, r) for y in (-r, r)]
    box = "%.6f,%.6f,%.6f,%.6f" % (min(p[0] for p in ps), min(p[1] for p in ps), max(p[0] for p in ps), max(p[1] for p in ps))
    ways = ("building", "highway", "barrier", "natural", "landuse", "leisure", "railway", "waterway")
    code = "[out:json][timeout:50][bbox:%s];(%sway[amenity=parking];%snode[natural=tree];node[highway];node[barrier];node[amenity];node[man_made];node[power];node[emergency];node[advertising];);out tags geom;" % (
        box, "".join("way[%s];" % w for w in ways), "".join("relation[type=multipolygon][%s];" % w for w in ("building", "natural", "landuse", "leisure")))
    why = None
    for url in B.MAPS:
        try:
            return json.loads(B.ask(url, 60, {"data": code}))
        except (OSError, ValueError) as x:
            why = x
    raise B.Trouble("OpenStreetMap did not answer. Check the internet connection, or try again in a minute.") from why


def number(s, lo, hi):
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*(m\b|'|ft|$)", str(s or ""))
    v = float(m[1]) * (0.3048 if m[2] in ("'", "ft") else 1) if m else 0
    return v if lo <= v <= hi else None


def road(t):
    """(width, corner radius, footway on the left, on the right) of a road from its tags."""
    kind = t["highway"].replace("_link", "")
    full, one, lane, corner = ROADS[kind]
    oneway = t.get("oneway") in ("yes", "1", "-1", "true") or t.get("junction") in ("roundabout", "circular") or kind == "motorway"
    lanes = number(t.get("lanes"), 1, 9)
    w = number(t.get("width:carriageway"), 2, 30) or number(t.get("width"), 2, 30)
    if not w:
        w = SERVICE.get(t.get("service")) or (max(lanes * lane, one if lanes == 1 else 0) if lanes else one if oneway else full)
        if t.get("junction") in ("roundabout", "circular") and not lanes:
            w = 6.0
    side = t.get("sidewalk")
    sides = []
    for s in ("left", "right"):
        v = t.get("sidewalk:" + s) or t.get("sidewalk:both")
        if v is None and side is not None:
            v = "yes" if side in ("both", s, "yes") else "no"
        if v is None:                                            # not said: streets have them, and country roads do not
            town = kind in ("residential", "living_street") or kind in ("primary", "secondary", "tertiary", "unclassified") and (number(t.get("maxspeed", "").replace("mph", ""), 1, 30) or t.get("lit") == "yes")
            v = "yes" if town and t.get("junction") != "roundabout" else "no"
        sides.append((number(t.get("sidewalk:%s:width" % s) or t.get("sidewalk:both:width"), 0.5, 10) or FOOTWAY) if v == "yes" else 0.0)
    return w, SERVICE.get(t.get("service")) and 3 or corner, sides[0], sides[1]


def read(d, move=(0, 0)):
    """The map sorted out, on the National Grid and moved by so much:
    {"roads", "paths", "areas": paved ones, "houses", "lines": {layer key: [points]}, "trees": [(place, radius)], "things": [(place, name)]}."""
    grid = lambda ps: [(x + move[0], y + move[1]) for x, y in (B.to_grid(p["lat"], p["lon"]) for p in ps if p)]
    out = {"roads": [], "paths": [], "areas": [], "lines": {}, "trees": [], "things": []}
    out["houses"] = B.read_map({"elements": [x for x in d["elements"] if x["type"] != "node" and "building" in x.get("tags", {})]})[0]
    for h in out["houses"]:
        h["ring"] = [(x + move[0], y + move[1]) for x, y in h["ring"]]
    put = lambda k, ps: len(ps) > 1 and out["lines"].setdefault(k, []).append(ps)
    for x in d["elements"]:
        t = x.get("tags") or {}
        if x["type"] == "node":
            p = grid([x])[0]
            if t.get("natural") == "tree":
                out["trees"].append((p, (number(t.get("diameter_crown"), 1, 30) or 4) / 2))
            for k, v in t.items():
                if (k, v) in THINGS:
                    out["things"].append((p, THINGS[k, v]))
                    break
            continue
        if "building" in t or t.get("location") == "underground" or t.get("tunnel") in ("yes", "culvert"):
            continue
        if x["type"] == "way":
            parts = [grid(x.get("geometry") or ())]
        else:
            parts = B.join([grid(m["geometry"]) for m in x.get("members", ()) if m.get("role") != "inner" and m.get("geometry")])
        for ps in parts:
            if len(ps) < 2:
                continue
            kind, flat = t.get("highway", "").replace("_link", ""), t.get("area") == "yes"
            shut = math.dist(ps[0], ps[-1]) < 0.01
            level = int(number(t.get("layer", "").lstrip("-"), 0, 9) or 0) * (-1 if t.get("layer", "").startswith("-") else 1)
            if kind in ROADS and not flat:
                w, corner, l, r = road(t)
                out["roads"].append({"pts": ps, "w": w, "corner": corner, "left": l, "right": r, "name": t.get("name", ""), "kind": kind, "level": level})
            elif kind in PATHS and flat and shut:
                out["areas"].append(ps)
            elif kind in PATHS and not flat and t.get("footway") != "crossing" and t.get("cycleway") != "crossing" and t.get("indoor") != "yes":
                w = number(t.get("width"), 0.5, 15) or PATHS[kind]
                out["paths"].append({"pts": ps, "w": w, "corner": 1, "left": 0, "right": 0, "name": t.get("name", "") if kind == "pedestrian" else "", "kind": kind, "level": level})
            elif t.get("barrier") in ("wall", "retaining_wall", "city_wall"):
                put("wall", ps)
            elif t.get("barrier") in ("fence", "guard_rail", "railing", "handrail"):
                put("fence", ps)
            elif t.get("barrier") == "hedge":
                put("hedge", ps)
            elif t.get("natural") == "tree_row":
                n = max(int(length(ps) // 8), 1)
                out["trees"] += [(along(ps, length(ps) * i / n), 2.0) for i in range(n + 1)]
            elif t.get("amenity") == "parking" and shut and t.get("parking") not in ("underground", "multi-storey", "rooftop"):
                put("parking", ps)
            elif t.get("natural") == "water" or t.get("waterway") in ("river", "stream", "canal", "drain", "ditch", "riverbank"):
                put("water", ps)
            elif shut and any((k, t.get(k)) in GREEN for k in ("landuse", "natural", "leisure")):
                put("green", ps)
            elif t.get("railway") in ("rail", "light_rail", "tram", "narrow_gauge", "subway"):
                put("rail", ps)
    return out


# ---- lines ------------------------------------------------------------------------------
def length(ps): return sum(math.dist(a, b) for a, b in zip(ps, ps[1:]))


def along(ps, d):
    for a, b in zip(ps, ps[1:]):
        s = math.dist(a, b)
        if d <= s and s:
            return a[0] + (b[0] - a[0]) * d / s, a[1] + (b[1] - a[1]) * d / s
        d -= s
    return ps[-1]


def turn(a, b, c):
    """How far the way turns at b, to the left, in radians."""
    x, y = math.atan2(b[1] - a[1], b[0] - a[0]), math.atan2(c[1] - b[1], c[0] - b[0])
    return (y - x + math.pi) % (2 * math.pi) - math.pi


def tidy(ps):
    out = [ps[0]]
    for p in ps[1:]:
        if math.dist(p, out[-1]) > 0.02:
            out.append(p)
    return out


def window(ps, box, shut=False):
    """The parts of a line inside a box; the corners of an area are followed round its edge instead when shut."""
    x0, y0, x1, y1 = box
    if shut:
        ring = ps[:-1] if math.dist(ps[0], ps[-1]) < 0.01 else list(ps)
        for f in (lambda p: p[0] - x0, lambda p: x1 - p[0], lambda p: p[1] - y0, lambda p: y1 - p[1]):
            ring = B.cut(ring, f) if ring else ring
        return [ring + ring[:1]] if len(ring) > 2 else []
    out, cur = [], []
    for a, b in zip(ps, ps[1:]):
        t0, t1, dx, dy = 0.0, 1.0, b[0] - a[0], b[1] - a[1]
        for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
            if p == 0:
                if q < 0:
                    t0 = 2
            elif p < 0:
                t0 = max(t0, q / p)
            else:
                t1 = min(t1, q / p)
        if t0 > t1:
            if len(cur) > 1:
                out.append(cur)
            cur = []
            continue
        s, e = (a[0] + dx * t0, a[1] + dy * t0), (a[0] + dx * t1, a[1] + dy * t1)
        if not cur or t0 > 0:
            if len(cur) > 1:
                out.append(cur)
            cur = [s]
        cur.append(e)
        if t1 < 1:
            out.append(cur)
            cur = []
    return out + ([cur] if len(cur) > 1 else [])


# ---- kerbs ------------------------------------------------------------------------------
def chains(roads):
    """Roads joined end to end wherever one carries on as another, so that the kerb runs straight past a side road.
    Each: {"pts", "w": [half width to the left and right of each stretch], "corner", "ends": whether each end is one to close off}."""
    key = lambda p: (round(p[0], 2), round(p[1], 2))
    todo = [{"pts": tidy(r["pts"]), "road": [r] * (len(tidy(r["pts"])) - 1), "flip": [False] * (len(tidy(r["pts"])) - 1)} for r in roads]
    todo = [c for c in todo if len(c["pts"]) > 1]
    at, uses = {}, {}
    for i, c in enumerate(todo):
        for p in c["pts"]:
            uses[key(p)] = uses.get(key(p), 0) + 1
        if key(c["pts"][0]) != key(c["pts"][-1]):
            at.setdefault(key(c["pts"][0]), []).append((i, 0))
            at.setdefault(key(c["pts"][-1]), []).append((i, 1))
    pair = {}
    for k, ends in at.items():
        def out_(e):
            ps = todo[e[0]]["pts"] if e[1] == 0 else todo[e[0]]["pts"][::-1]
            return ps[0], ps[1]
        rank = []
        for i, a in enumerate(ends):
            for b in ends[i + 1:]:
                if a[0] == b[0]:
                    continue
                ra, rb = todo[a[0]]["road"][0], todo[b[0]]["road"][0]
                bend = abs(turn(out_(a)[1], out_(a)[0], out_(b)[1]))
                if bend < (1.2 if len(ends) == 2 and uses[k] == 2 else 0.6):
                    rank.append((bend + 0.4 * (ra["name"] != rb["name"]) + 0.3 * (ra["kind"] != rb["kind"]), a, b))
        for _, a, b in sorted(rank):
            if a not in pair and b not in pair:
                pair[a], pair[b] = b, a
    done, out = set(), []
    for start in range(len(todo)):
        if start in done:
            continue
        i, side, seen = start, 0, {start}                        # back to one end of the chain, then forward along it
        while (i, side) in pair and pair[i, side][0] not in seen:
            i, side = pair[i, side][0], 1 - pair[i, side][1]
            seen.add(i)
        first = (i, side)
        pts, rs, fl = [], [], []
        while i not in done:
            done.add(i)
            c = todo[i]
            back = side == 1
            ps = c["pts"][::-1] if back else c["pts"]
            pts += ps if not pts else ps[1:]
            rs += c["road"]
            fl += [back] * len(c["road"])
            last = (i, 1 - side)
            if last not in pair or pair[last][0] in done:
                break
            i, side = pair[last]
        shut = key(pts[0]) == key(pts[-1])
        ends = [not shut and uses[key(p)] == 1 for p in (pts[0], pts[-1])]
        line = list(pts)
        loose = [p for e, p in ((first, pts[0]), (last, pts[-1])) if not shut and uses[key(p)] > 1 and len(at.get(key(p), ())) == uses[key(p)]]
        met = {i for i, p in enumerate(pts) if uses[key(p)] > 1}
        for e, p, q in ((first, 0, 1), (last, -1, -2)):          # a side road goes a little past the middle of the one it meets
            if not shut and uses[key(pts[p])] > 1 and len(at.get(key(pts[p]), ())) < uses[key(pts[p])]:
                a, b = pts[q], pts[p]
                pts[p] = tuple(b[k] + 0.5 * (b[k] - a[k]) / math.dist(a, b) for k in (0, 1))
        out.append({"pts": pts, "line": line, "met": met, "roads": rs, "flip": fl, "shut": shut, "ends": ends,
                    "loose": loose})
    return out


def ribbon(c, extra):
    """The two edges of a chain: [(middle, left, right, corner radius)] for places along it. extra: footways as well as the road."""
    ps, wide = c["pts"], []
    for r, f in zip(c["roads"], c["flip"]):
        l, q = (r["right"], r["left"]) if f else (r["left"], r["right"])
        wide.append((r["w"] / 2 + (l if l else -0.3) * extra, r["w"] / 2 + (q if q else -0.3) * extra, r["corner"]))
    n, out = len(ps), []
    for i in range(n):                                           # each bend rounded off, and each change of width drawn out
        before, after = (i - 1) if i else (n - 2 if c["shut"] else None), i if i < n - 1 else (0 if c["shut"] else None)
        if before is None or after is None:
            w = wide[after if before is None else before]
            out.append((ps[i], *w))
            continue
        a, p, b = ps[before], ps[i], ps[after + 1]
        wa, wb, t = wide[before], wide[after], abs(turn(a, p, b))
        most = min(12.0 if t < 0.5 else 5.0, 0.5 * min(wa[0], wa[1], wb[0], wb[1]) / math.sin(t / 2) if t > 0.05 and i in c["met"] else 12.0)
        d1, d2 = (min(math.dist(p, q) / 2.02, most) for q in (a, b))
        if not (0.05 < t < 1.6) and wa[:2] == wb[:2]:
            out.append((p, *wa))
            continue
        d = min(d1, d2) if t > 0.05 else None
        d1, d2 = (d, d) if d else (d1, d2)
        s, e = ([p[k] + (q[k] - p[k]) * v / math.dist(p, q) for k in (0, 1)] for q, v in ((a, d1), (b, d2)))
        steps = 1 if t < 0.05 else max(2, int(t / 0.09) + 1)
        for j in range(steps + 1):
            u = j / steps
            m = tuple((1 - u) ** 2 * s[k] + 2 * u * (1 - u) * p[k] + u * u * e[k] for k in (0, 1)) if t > 0.05 else tuple(s[k] + (e[k] - s[k]) * u for k in (0, 1))
            out.append((m, wa[0] + (wb[0] - wa[0]) * u, wa[1] + (wb[1] - wa[1]) * u, max(wa[2], wb[2])))
    if c["shut"]:
        out = out[:-1] if math.dist(out[0][0], out[-1][0]) < 0.02 else out
        out.append(out[0])
    out = [q for i, q in enumerate(out) if not i or math.dist(q[0], out[i - 1][0]) > 0.02]
    return out


def edges(rib, shut):
    """The left and right edges of a ribbon, a point for each place on it."""
    n, L, R = len(rib), [], []
    for i, (p, l, r, _) in enumerate(rib):
        a = rib[i - 1][0] if i else (rib[-2][0] if shut else None)
        b = rib[i + 1][0] if i < n - 1 else (rib[1][0] if shut else None)
        ds = [((q[0] - o[0]) / math.dist(o, q), (q[1] - o[1]) / math.dist(o, q)) for o, q in ((a, p), (p, b)) if o and q]
        x, y = sum(d[0] for d in ds), sum(d[1] for d in ds)
        h = math.hypot(x, y) or 1
        x, y = x / h, y / h
        k = min(1 / max(x * ds[0][0] + y * ds[0][1], 0.3), 2.0)
        L.append((p[0] - y * l * k, p[1] + x * l * k))
        R.append((p[0] + y * r * k, p[1] - x * r * k))
    return L, R


class Grid:
    def __init__(self, size=8.0): self.size, self.at = size, {}

    def cells(self, ps):
        xs, ys, s = [p[0] for p in ps], [p[1] for p in ps], self.size
        for i in range(int(min(xs) // s), int(max(xs) // s) + 1):
            for j in range(int(min(ys) // s), int(max(ys) // s) + 1):
                yield i, j

    def add(self, ps, what):
        for k in self.cells(ps):
            self.at.setdefault(k, []).append(what)

    def near(self, ps):
        seen = {}
        for k in self.cells(ps):
            for w in self.at.get(k, ()):
                seen[id(w)] = w
        return seen.values()


def within(p, ring, by=0.004):
    """Inside an outline and not on its edge."""
    got = False
    for a, b in zip(ring, ring[1:] + ring[:1]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        q = dx * dx + dy * dy
        if q:
            t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / q))
            if math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t) < by:
                return False
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + dx * (p[1] - a[1]) / dy:
            got = not got
    return got


def outline(lines, solid):
    """What is left of some lines outside every solid outline: chains of [(point, corner radius)]. lines: [(a, b, radius)], each with the solid on its right."""
    grid, cutters = Grid(), Grid()
    for s in solid:
        grid.add(s, s)
        for a, b in zip(s, s[1:] + s[:1]):
            cutters.add((a, b), (a, b))
    kept, had = [], set()
    for a, b, corner in lines:
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        if n < 1e-3:
            continue
        ts = {0.0, 1.0}
        for c, d in cutters.near((a, b)):
            ex, ey = d[0] - c[0], d[1] - c[1]
            q = dx * ey - dy * ex
            if abs(q) < 1e-9 * n * (math.hypot(ex, ey) or 1):
                for p in (c, d):                                 # along the same line: cut where the other one ends
                    if abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / n < 0.01:
                        t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n / n
                        if 0 < t < 1:
                            ts.add(t)
                continue
            t, u = ((c[0] - a[0]) * ey - (c[1] - a[1]) * ex) / q, ((c[0] - a[0]) * dy - (c[1] - a[1]) * dx) / q
            if 0 < t < 1 and -1e-6 <= u <= 1 + 1e-6:
                ts.add(t)
        ts = sorted(ts)
        for s, e in zip(ts, ts[1:]):
            if (e - s) * n < 0.003:
                continue
            m = a[0] + dx * (s + e) / 2, a[1] + dy * (s + e) / 2
            if any(within(m, r) for r in grid.near((m,))):
                continue
            p, q = (a[0] + dx * s, a[1] + dy * s), (a[0] + dx * e, a[1] + dy * e)
            k = round(m[0], 2), round(m[1], 2)
            if k not in had:
                had.add(k)
                kept.append((p, q, corner))
    ends = Grid(0.5)
    for i, k in enumerate(kept):
        ends.add((k[0],), (i, k[0]))
    after, into = {}, set()
    for i, (_, q, _) in enumerate(kept):
        x, y = q
        near = [(math.dist(w[1], q), w[0]) for w in ends.near(((x - .02, y - .02), (x + .02, y + .02))) if w[0] != i and w[0] not in into]
        if near and min(near)[0] < 0.02:
            after[i] = min(near)[1]
            into.add(after[i])
    out, done = [], set()
    for i in [i for i in range(len(kept)) if i not in into] + list(range(len(kept))):
        if i in done:
            continue
        ch, j = [], i
        while j is not None and j not in done:
            done.add(j)
            ch.append((kept[j][0], kept[j][2]))
            last, j = j, after.get(j)
        shut = j == i
        ch.append((kept[i][0] if shut else kept[last][1], kept[last][2]))
        out.append((ch, shut))
    return out


def rounded(ch, shut, clear, least=0.35, less=0.0, gained=None):
    """Corners that stick out into the road given a radius: [(point, bulge)]. The road is on the right.
    clear: a Grid of buildings to stay out of; gained: a list for the bits of road this adds."""
    ps = [p for i, (p, _) in enumerate(ch) if not i or math.dist(p, ch[i - 1][0]) > 0.01]
    rs = {}
    for (p, a), (_, b) in zip(ch, ch[-2:-1] + ch):               # the lesser of the two roads at a corner
        rs[p] = min(a, b)
    if shut and len(ps) > 3:                                     # begin where it is straight, never at a corner to be rounded
        ps = ps[:-1] if math.dist(ps[0], ps[-1]) < 0.02 else ps
        bend = lambda i: turn(ps[i - 1], ps[i], ps[(i + 1) % len(ps)])
        k = min(range(len(ps)), key=lambda i: (bend(i) > least, abs(bend(i)) - 0.01 * min(math.dist(ps[i - 1], ps[i]), 30)))
        ps = ps[k:] + ps[:k] + [ps[k]]
    n = len(ps)
    sharp = [i for i in range(1, n - 1) if turn(ps[i - 1], ps[i], ps[i + 1]) > least]
    run = [0.0]
    for a, b in zip(ps, ps[1:]):
        run.append(run[-1] + math.dist(a, b))
    cuts = []                                                    # (from segment, where, to segment, where, bulge)
    for q, i in enumerate(sharp):
        lo = (run[sharp[q - 1]] + run[i]) / 2 if q else 0.0
        hi = (run[sharp[q + 1]] + run[i]) / 2 if q + 1 < len(sharp) else run[-1]
        r = max(rs.get(ps[i], 6) - less, 0.5)
        found = None
        while r > 0.2 and not found:
            for total in range(0, 24):
                for back in range(total + 1):
                    a, b = i - 1 - back, i + total - back
                    if a < 0 or b > n - 2 or run[a + 1] < lo or run[b] > hi:
                        continue
                    f = fillet(ps[a], ps[a + 1], ps[b], ps[b + 1], r)
                    if f and any(within(q, h) for q in bow(f[2], f[3], f[4])[1:-1] for h in clear.near((q,))):
                        continue
                    if f and run[a] + f[0] * (run[a + 1] - run[a]) >= lo and run[b] + f[1] * (run[b + 1] - run[b]) <= hi:
                        found = (a, f[2], b, f[3], f[4])
                        break
                if found:
                    break
            r *= 0.85
        if found:
            cuts.append(found)
            if gained is not None:
                gained.append(ps[found[0] + 1:found[2] + 1] + bow(found[1], found[3], found[4])[::-1])
    out, i = [], 0
    for a, p, b, q, bulge in cuts:
        out += [(v, 0.0) for v in ps[i:a + 1]] + [(p, bulge), (q, 0.0)]
        i = b + 1
    out += [(v, 0.0) for v in ps[i:]]
    return [v for k, v in enumerate(out) if v[1] or k in (0, len(out) - 1) or math.dist(v[0], out[k - 1][0]) > 0.01]


def fillet(a, b, c, d, r):
    """An arc of radius r on the left of both ab and cd, touching each: (how far along ab, along cd, the two places, bulge)."""
    n1, n2 = math.dist(a, b), math.dist(c, d)
    if not n1 or not n2:
        return None
    u, v = ((b[0] - a[0]) / n1, (b[1] - a[1]) / n1), ((d[0] - c[0]) / n2, (d[1] - c[1]) / n2)
    x = u[0] * v[1] - u[1] * v[0]
    if x < 0.05 and u[0] * v[0] + u[1] * v[1] > -0.9 or abs(x) < 1e-6:
        return None
    p, q = (a[0] - u[1] * r, a[1] + u[0] * r), (c[0] - v[1] * r, c[1] + v[0] * r)
    s = ((q[0] - p[0]) * v[1] - (q[1] - p[1]) * v[0]) / x
    m = p[0] + u[0] * s, p[1] + u[1] * s
    t = (m[0] - c[0]) * v[0] + (m[1] - c[1]) * v[1]
    if not (0 <= s <= n1 and 0 <= t <= n2):
        return None
    bend = math.atan2(x, u[0] * v[0] + u[1] * v[1]) % (2 * math.pi)
    return s / n1, t / n2, (a[0] + u[0] * s, a[1] + u[1] * s), (c[0] + v[0] * t, c[1] + v[1] * t), math.tan(bend / 4)


def bow(a, b, bulge, n=8):
    """Points along an arc given by its ends and its bulge."""
    if not bulge:
        return [a, b]
    t, c = 4 * math.atan(bulge), math.dist(a, b)
    r = c / 2 / math.sin(t / 2)
    h, ux, uy = r * math.cos(t / 2), (b[0] - a[0]) / c, (b[1] - a[1]) / c
    x, y = (a[0] + b[0]) / 2 - uy * h, (a[1] + b[1]) / 2 + ux * h
    s = math.atan2(a[1] - y, a[0] - x)
    return [a] + [(x + abs(r) * math.cos(s + t * i / n), y + abs(r) * math.sin(s + t * i / n)) for i in range(1, n)] + [b]


def squeeze(roads, houses):
    """Make a road narrower where buildings stand closer than its usual width allows."""
    grid = Grid(10.0)
    for h in houses:
        for a, b in zip(h["ring"], h["ring"][1:] + h["ring"][:1]):
            grid.add((a, b), (a, b))
    for r in roads:
        near = 99.0
        for i in range(0, int(length(r["pts"]) // 4) + 1):
            x, y = p = along(r["pts"], 4 * i + 2)
            for a, b in grid.near(((x - 6, y - 6), (x + 6, y + 6))):
                dx, dy = b[0] - a[0], b[1] - a[1]
                t = max(0, min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy or 1)))
                d = math.hypot(x - a[0] - dx * t, y - a[1] - dy * t)
                near = min(near, d) if d > 1.5 else near         # nearer than that, it goes under the building
        if near < r["w"] / 2 + 0.8:
            r["w"] = max(2 * (near - 0.8), 3.0)


def kept(lines, solid):
    """Lines of [(point, bulge)] without the parts that are inside some solid outlines."""
    grid, out = Grid(), []
    for s in solid:
        grid.add(s, s)
    for ln in lines:
        cur = []
        for (a, k), (b, _) in zip(ln, ln[1:]):
            near = list(grid.near((a, b)))
            ts = [0.0, 1.0]
            dx, dy = b[0] - a[0], b[1] - a[1]
            for s in near if not k else ():
                for c, d in zip(s, s[1:] + s[:1]):
                    ex, ey = d[0] - c[0], d[1] - c[1]
                    q = dx * ey - dy * ex
                    if abs(q) > 1e-9:
                        t, u = ((c[0] - a[0]) * ey - (c[1] - a[1]) * ex) / q, ((c[0] - a[0]) * dy - (c[1] - a[1]) * dx) / q
                        if 0 < t < 1 and 0 <= u <= 1:
                            ts.append(t)
            ts.sort()
            for s, e in zip(ts, ts[1:]):
                p, q = (a[0] + dx * s, a[1] + dy * s), (a[0] + dx * e, a[1] + dy * e)
                m = bow(a, b, k)[4] if k else ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                if math.dist(p, q) < 1e-6 or any(within(m, r) for r in near):
                    if len(cur) > 1:
                        out.append(cur)
                    cur = []
                    continue
                cur = cur or [(p, 0.0)]
                cur[-1] = (cur[-1][0], k)
                cur.append((q, 0.0))
        if len(cur) > 1:
            out.append(cur)
    return out


def shapes(chs, extra):
    """(edges, solid outlines) of some chains. Dead ends are closed, and roads that only meet at their ends are joined."""
    lines, solid, joints = [], [], {}
    for c in chs:
        rib = ribbon(c, extra)
        if len(rib) < 2:
            continue
        L, R = edges(rib, c["shut"])
        lines += [(a, b, q[3]) for a, b, q in zip(L, L[1:], rib)] + [(b, a, q[3]) for a, b, q in zip(R, R[1:], rib)]
        solid += [[a, b, d, e] for a, b, d, e in zip(L, L[1:], R[1:], R)]
        if c["ends"][0]:
            lines.append((R[0], L[0], 1))
        if c["ends"][1]:
            lines.append((L[-1], R[-1], 1))
        for p in c["loose"]:
            w = min(min(rib[0][1:3]), min(rib[-1][1:3]))
            k = round(p[0], 2), round(p[1], 2)
            joints[k] = min(joints.get(k, 99), w)
    for p, w in joints.items():
        ring = [(p[0] + w * math.cos(i * math.pi / 12), p[1] + w * math.sin(i * math.pi / 12)) for i in range(24)]
        solid.append(ring)
        lines += [(b, a, 3) for a, b in zip(ring, ring[1:] + ring[:1])]
    return lines, solid


def kerbs(m):
    """(kerbs, footways): lines of [(point, bulge)], worked out for each level, so that a bridge does not join the road below."""
    squeeze([r for r in m["roads"] if r["level"] == 0], m["houses"])
    out, back, clear = [], [], Grid()
    for h in m["houses"]:
        clear.add(h["ring"], h["ring"])
    for level in sorted({r["level"] for r in m["roads"] + m["paths"]}):
        ends = {}
        for r in m["roads"]:                                     # where a road goes on at another level, it is not a dead end
            if r["level"] != level:
                for p in r["pts"]:
                    ends[round(p[0], 2), round(p[1], 2)] = 1
        chs = chains([r for r in m["roads"] if r["level"] == level])
        paths = chains([r for r in m["paths"] if r["level"] == level])
        for c in chs + paths:
            c["ends"] = [e and (round(p[0], 2), round(p[1], 2)) not in ends for e, p in zip(c["ends"], (c["pts"][0], c["pts"][-1]))]
        for c in paths:
            c["ends"] = [False, False]
        lines, road_ = shapes(chs, 0)
        gained = []
        out += [rounded(*q, clear, gained=gained) for q in outline(lines, road_)]
        wide, solid = shapes(chs, 1)
        more, trod = shapes(paths, 0)
        walls = [h["ring"] for h in m["houses"]] if level == 0 else []
        more += [(a, b, 1) for ring in m["areas"] * (level == 0) for r in [ring[:-1] if B.area(ring[:-1]) < 0 else ring[:-1][::-1]] for a, b in zip(r, r[1:] + r[:1])]
        trod += [ring[:-1] for ring in m["areas"] * (level == 0)]
        back += kept([rounded(*q, clear, less=2.0) for q in outline(wide + more, road_ + solid + trod + walls)], gained)
    return out, [b for b in back if length([p for p, _ in b]) > 1.2]


def trimmed(lines, box):
    """Lines of [(point, bulge)] cut off at the edge of a box, with the arcs inside it kept."""
    x0, y0, x1, y1 = box
    ok = lambda p: x0 <= p[0] <= x1 and y0 <= p[1] <= y1
    out = []
    for ln in lines:
        if all(ok(p) for p, _ in ln):
            out.append(ln)
            continue
        cur = []
        for (a, k), (b, _) in zip(ln, ln[1:]):
            if ok(a) and ok(b):
                cur = cur or [(a, 0.0)]
                cur[-1] = (cur[-1][0], k)
                cur.append((b, 0.0))
                continue
            for part in window([a, b], box):
                if ok(a) and cur:
                    cur.append((part[-1], 0.0))
                else:
                    cur = [(p, 0.0) for p in part]
            if not ok(b):
                if len(cur) > 1:
                    out.append(cur)
                cur = []
        if len(cur) > 1:
            out.append(cur)
    return out


# ---- the base --------------------------------------------------------------------------
def look(e, n, r):
    """Everything within r metres of a place, ready to show and to draw. Slow: it asks the services."""
    with ThreadPoolExecutor(1) as pool:
        heights = pool.submit(B.Heights, e, n, r + 90)
        d = fetch(e, n, r + 40)
        hs = heights.result()
    m = read(d)
    shift = B.align(m["houses"], hs)
    if shift:                                                    # the map is a metre or two off the National Grid
        m = read(d, shift)
    B.measure(m["houses"], hs, (0, 0) if shift else None)
    if not any(m[k] for k in ("roads", "paths", "houses", "lines")):
        raise B.Trouble("There is nothing on the map there.")
    m["kerbs"], m["footways"] = kerbs(m)
    m.update(at=(e, n), r=r, shift=shift)
    return m


def names(roads, box):
    """One name for each road, along the longest part of it in the box: [(place, angle, name)]."""
    best = {}
    for c in chains(roads):
        by = {}
        for a, b, r in zip(c["pts"], c["pts"][1:], c["roads"]):
            if r["name"]:
                by.setdefault(r["name"], []).append((a, b))
        for name, segs in by.items():
            for ps in window([segs[0][0]] + [b for _, b in segs], box):
                if length(ps) > best.get(name, (0,))[0]:
                    best[name] = length(ps), ps
    out = []
    for name, (d, ps) in best.items():
        if d > 15:
            a, b = along(ps, d / 2 - 3), along(ps, d / 2 + 3)
            t = math.atan2(b[1] - a[1], b[0] - a[0])
            t = t if -math.pi / 2 < t <= math.pi / 2 else t - math.pi if t > 0 else t + math.pi
            out.append((along(ps, d / 2), t, name))
    return out


def items(m, kinds, box):
    """What to draw, by layer: {layer key: [("line", [(point, bulge)], closed) or ("ring", place, radius) or ("text", place, angle, height, words)]}. Not buildings."""
    x0, y0, x1, y1 = box
    ok = lambda p: x0 <= p[0] <= x1 and y0 <= p[1] <= y1
    out = {}

    def line(k, ps, shut=None):
        if shut is None:
            shut = len(ps) > 3 and math.dist(ps[0][0], ps[-1][0]) < 0.02
        if len(ps) > 1:
            out.setdefault(k, []).append(("line", ps[:-1] if shut else ps, shut))
    for k in ("kerbs", "footways"):
        if k in kinds:
            for ln in trimmed(m[k], box):
                line(k, ln)
    if "centres" in kinds:
        for c in chains(m["roads"]):
            for ps in window(c["line"], box):
                line("centres", [(p, 0.0) for p in ps])
    if "names" in kinds:
        out["names"] = [("text", p, a, 1.8, s) for p, a, s in names(m["roads"] + [p for p in m["paths"] if p["name"]], box)]
    for kind in ("walls", "parking", "green", "rail"):
        for k in PARTS.get(kind, (kind,)) if kind in kinds else ():
            for ps in m["lines"].get(k, ()):
                shut = k in ("parking", "green", "water") and math.dist(ps[0], ps[-1]) < 0.01
                for q in window(ps, box, shut):
                    line(k, [(p, 0.0) for p in q])
    if "trees" in kinds:
        out["trees"] = [q for p, r in m["trees"] if ok(p) for q in (("ring", p, r), ("ring", p, 0.15))]
    if "furniture" in kinds:
        out["furniture"] = [q for p, s in m["things"] if ok(p) for q in (("ring", p, 0.2), ("text", (p[0] + 0.4, p[1] - 0.25), 0.0, 0.5, s))]
    return {k: v for k, v in out.items() if v}


def houses(m, box):
    """The buildings with any part of them in the box."""
    x0, y0, x1, y1 = box
    return [h for h in m["houses"] if any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in h["ring"])]


def stamped(cad, layers, stamp):
    """Which of these layers have something from the same place on them already."""
    text = cad.lisp('(progn (setq msb-o "") (foreach n (list %s) (setq msb-s (ssget "_X" (list (cons 8 n))) msb-n (if msb-s (sslength msb-s) 0) msb-i 0)'
                    ' (while (< msb-i msb-n) (if (= (cdr (assoc 1000 (cdr (cadr (assoc -3 (entget (ssname msb-s msb-i) (list %s))))))) %s)'
                    ' (setq msb-o (strcat msb-o n "|") msb-i msb-n) (setq msb-i (1+ msb-i))))) msb-o)' % (" ".join(map(B.q, layers)), B.q(APP), B.q(stamp)))
    return set(text.split("|")) - {""}


def code(things, fit, S, stamp, box, more=(), note=True):
    """The Lisp that draws it all, in one go so that one undo takes it out. more: buildings, to go in with it."""
    q = B.q
    out = ["(progn (regapp %s)" % q(APP)]
    tag = "(list -3 (list %s (cons 1000 %s)))" % (q(APP), q(stamp))
    at = lambda p: "%.4f %.4f" % tuple(v * S for v in fit.back(p))
    text = lambda layer, p, a, h, s: '(entmake (list (cons 0 "TEXT") (cons 8 %s) (list 10 %s 0.0) (cons 40 %.4f) (cons 50 %.6f) (cons 1 %s) %s))' % (q(layer), at(p), h * S, a - fit.turn, q(s), tag)
    for k in list(things) + ["note"] * note:
        name, colour = LAYERS[k]
        out.append(B.layered(name, colour))
        for t in things.get(k, ()):
            if t[0] == "line":
                out.append('(entmake (list (cons 0 "LWPOLYLINE") (cons 100 "AcDbEntity") (cons 8 %s) (cons 100 "AcDbPolyline") (cons 90 %d) (cons 70 %d) %s %s))' % (
                    q(name), len(t[1]), t[2], " ".join("(list 10 %s)%s" % (at(p), " (cons 42 %.6f)" % b if b else "") for p, b in t[1]), tag))
            elif t[0] == "ring":
                out.append('(entmake (list (cons 0 "CIRCLE") (cons 8 %s) (list 10 %s 0.0) (cons 40 %.4f) %s))' % (q(name), at(t[1]), t[2] * S, tag))
            else:
                out.append(text(name, *t[1:]))
    low = min([box[1]] + [y for h in more for _, y in h["ring"]])
    for i, s in enumerate(NOTE * note):
        out.append(text(LAYERS["note"][0], (box[0], low - 4 - 3 * i), 0.0, 1.5, s))
    if more:
        out.append(B.drawing(more, fit, S))
    return "\n".join(out) + ' "Y")'
