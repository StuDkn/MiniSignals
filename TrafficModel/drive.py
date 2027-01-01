"""The driver's eye view: a 3D scene of the junction and its traffic, saved as one web page that any browser can play.

read() asks CADCraft for the kerbs, lining and signals; scene() turns those, the model and the traffic from sim.py into
plain numbers in metres; page() puts them into drive.html. Only read() talks to CADCraft, and it changes nothing.

The drawing is flat, so the ground is level and heights come from HIGH: the usual ones, not measured. Where a junction
has no signals drawn, they are put where they usually go, and the page says so."""
import array
import base64
import heapq
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import webbrowser

import backdrop
import buildings
import signs
import works
import model as M
import scene as V
import sim

HERE = os.path.dirname(os.path.abspath(__file__))
KERBS = re.compile(r"KERB(?!.*TOP)", re.I)
PAINTED = re.compile(r"LINING|MARKING|^MS_LINES$", re.I)
SLABS = re.compile(r"TACTILE", re.I)
# what can stand between a driver and a signal, by the name of its layer, and how high it is taken to be (metres; the page can change it)
BLOCKS = [("BUILD", 6.0, "#b39c8a"), ("HEDGE", 2.0, "#4f6b3a"), ("HOARD", 2.4, "#c9c2b0"), ("WALL", 2.0, "#9d9389"), ("FENCE", 1.8, "#8a7660")]
NOT_BLOCKS = re.compile(r"TEXT|LABEL|HATCH|_ID$|NAME|LEVEL", re.I)
GRASS, PAVING, ROAD, WHITE, YELLOW = "#6f8a58", "#a9a79f", "#4b4e52", "#eef0ee", "#e8bd2e"
RED, BUFF = "#b0463c", "#d0b98a"     # tactile slabs
HIGH = {"post": 3.0, "high": 5.2, "arm": 6.1, "ped": 2.85, "near": 1.45, "portable": 2.2, "cycle": 1.7, "push": 1.1}     # metres up to the middle of the lamps, and to the button of a push button unit. ped: its green is level with a vehicle's
URBAN = re.compile(r"(Mpole|Mcont)-Urban 64", re.I)
LAMP = re.compile(r"Lamp Column-(\d+)m (.+)", re.I)
LAMP_ARM = {6: 0.75, 8: 1.0, 10: 1.5, 12: 2.0}      # metres out to the lantern, as CADCraft/Tools/make_lamps.py draws them
PHASE_REACH = 5.0                  # metres from a head to its phase letter, as in Mini Signals
FAR = 250.0                        # metres further out that buildings with heights are shown, as a skyline
UPSTAND, FLUSH, RAMP = 0.1, 0.006, 0.95       # metres: a kerb over the road, one that is dropped, and how far the path takes to go from one to the other
RAIL = 1.0                         # metres up to the top of a guard railing
CELL, SPREAD = 0.25, 5.0           # metres: the grid that finds the road between kerbs, and how far it looks from a lane

TOUCH = 1.35                       # metres from the middle of a Temporary Base within which a signal stands on it

HEADS = r'''(progn (setq drv-o "") (foreach b (ms-inv-all) (setq drv-k (ms-ph-kind (car b)))
 (if (or drv-k (wcmatch (strcase (car b)) "MPOLE*,MAST ARM-*,MCONT*,MPBU*,LAMP COLUMN-*,RAILING-*,CONE,TRAFFIC BARRIER,TEMPORARY BASE")) (setq drv-o (strcat drv-o (car b) "|" (rtos (car (cadr b)) 2 4) "|" (rtos (cadr (cadr b)) 2 4) "|" (rtos (caddr b) 2 6) "|" (rtos (cadddr b) 2 4) "|" (cdr (assoc 8 (entget (nth 4 b))))
 (if drv-k (strcat "|" (car drv-k) "|" (cadr drv-k) "|" (caddr drv-k) "|" (if (cadddr drv-k) (cadddr drv-k) "")) "") "\n")))) drv-o)'''
CABLES = r'''(progn (setq drv-o "") (foreach k (list "Power" "Data") (if (setq drv-s (ms-ss-model (ssget "_X" (list (cons 0 "LINE") (cons 8 (ms-u64-layer k)))))) (progn (setq drv-i 0) (repeat (sslength drv-s)
 (setq drv-d (entget (ssname drv-s drv-i)) drv-i (1+ drv-i)) (foreach q (list 10 11) (setq drv-o (strcat drv-o k "|" (rtos (cadr (assoc q drv-d)) 2 4) "|" (rtos (caddr (assoc q drv-d)) 2 4) "\n"))))))) drv-o)'''


# ---- the drawing ----------------------------------------------------------------
def read(cad, chosen, box, S):
    """{"kerbs": [points], "paint": shapes, "blocks": [...], "letters": [(letter, place)], "signs": as signs.read}; chosen: the layers ticked in Animate."""
    names = [l["name"] for l in cad.tool("inspect_drawing", entities=False, layers=True)["layers"] if not l["name"].startswith(backdrop.OWN)]
    mine = minisignals(cad)
    traffic = cad.lisp("(ReturnTMLayer)").strip().lower() if mine else ""
    traffic = next((n for n in names if n.lower() == traffic), None)     # its cones and works stand up, so it is not painted on the road too
    kerbs = [n for n in names if KERBS.search(n) and "DROP" not in n.upper()]
    paint = [n for n in names if n not in kerbs and n != traffic and not SLABS.search(n) and (PAINTED.search(n) or n.lower() in {c.lower() for c in chosen} and not signs.LAYER.search(n))]
    got = backdrop.read(cad, kerbs, box, S, False, False)[0] if kerbs else []
    if kerbs and not got:                                        # a kerb drawing brought in as a block
        got = backdrop.read(cad, kerbs, box, S, True, False)[0]
    dropped = [n for n in names if KERBS.search(n) and "DROP" in n.upper()]
    out = {"kerbs": [s[1] for s in got if s[0] == "line"], "drops": [s[1] for s in (backdrop.read(cad, dropped, box, S, False, False)[0] if dropped else []) if s[0] == "line" and len(s[1]) > 3 and M.dist(s[1][0], s[1][-1]) < 0.01 * S],
           "paint": backdrop.read(cad, paint, box, S)[0] if paint else [], "blocks": [], "cables": [], "letters": [], "signs": signs.read(cad, box)}
    slabs = [n for n in names if SLABS.search(n)]
    out["slabs"] = backdrop.read(cad, slabs, box, S)[0] if slabs else []
    out["works"] = works.read(cad, traffic, box, S) if traffic else None
    for s in out["signs"]:
        s["temp"] = bool(traffic) and s.get("layer", "").lower() == traffic.lower()
    if traffic:
        out["signs"] += works.plates(out["works"]["words"])
    out["walls"] = []
    for n in names:
        kind = next((k for k in BLOCKS if k[0] in n.upper()), None)
        if kind and not NOT_BLOCKS.search(n) and n not in kerbs:
            tall = buildings.drawn(cad, n)                       # those with a Thickness are as high as it says
            got = [s[1] for s in backdrop.read(cad, [n], box, S, False, False, {t[0] for t in tall})[0] if s[0] in ("line", "fill")]
            tall = [t for t in tall if len(t[2]) > 1 and any(box[0] - FAR * S < p[0] < box[2] + FAR * S and box[1] - FAR * S < p[1] < box[3] + FAR * S for p in t[2])]
            if tall:
                out["walls"].append((n, 1.0, kind[2], [t[2] for t in tall], [t[1] / S for t in tall], [t[3:] for t in tall]))
                out["credit"] = out.get("credit") or any(t[3] for t in tall)
            if got:
                out["walls"].append((n, kind[1], kind[2], got))
    if not mine:
        return out
    for ln in cad.lisp(HEADS).split("\n"):
        f = ln.split("|")
        if len(f) >= 6:
            out["blocks"].append({"name": f[0], "p": (float(f[1]), float(f[2])), "a": float(f[3]), "k": float(f[4]), "tm": bool(traffic) and f[5].lower() == traffic.lower(),
                                  **({"base": f[6], "state": f[7], "kind": f[8], "arrow": f[9]} if len(f) >= 10 else {})})
    f = [ln.split("|") for ln in cad.lisp(CABLES).split("\n") if ln.count("|") == 2]
    out["cables"] = [(a[0], (float(a[1]), float(a[2])), (float(b[1]), float(b[2]))) for a, b in zip(f[::2], f[1::2])]
    for layer in letter_layers(names, cad.lisp('(strcat (ms-getd "PhaseLetterLayer" "MS_PhaseLetter") "|" (ms-u64-layer "PhaseLetters"))').split("|")):
        at = 0
        while True:
            r = cad.tool("query_entities", type="Block Reference", window=[[box[0], box[1]], [box[2], box[3]]], layer=layer, offset=at, limit=500)
            for e in r["entities"]:
                if e["geometry"].get("block") == "Phase_Letter":
                    s = next((tag_text(a) for a in e["geometry"].get("attribs") or () if str(a.get("tag", "")).upper().startswith("PHASE")), "")
                    if s:
                        out["letters"].append((s, backdrop.xy(e["geometry"]["insert"])))
            at += r["returned"]
            if at >= r["count"] or not r["returned"]:
                break
    return out


def minisignals(cad):
    """Whether CADCraft has the Mini Signals Lisp, which is loaded if it was not."""
    lsp = os.path.join(os.path.dirname(HERE), "CADCraft", "MiniSignals.lsp")
    if cad.lisp('(if (and ms-ph-kind ms-u64-layer) "Y" "N")') != "Y":
        if not os.path.exists(lsp):
            return False
        # its folder first: the layers' names in Settings are read from there
        root = os.path.dirname(HERE).replace("\\", "/") + "/"
        cad.lisp("(progn (setq *MS-ROOT* %s) (load %s))" % (backdrop.q(root), backdrop.q(lsp.replace("\\", "/"))))
    return True


def letter_layers(names, usual=()):
    """The layers phase letters are on: those in Settings, and any named for them."""
    usual = {n.lower() for n in usual}
    return [n for n in names if n.lower() in usual or "PHASE" in n.upper() and "LETTER" in n.upper()]


def tag_text(a):
    t = a.get("text")
    for k in ("value", "text", "content", "string"):
        if isinstance(t, dict) and isinstance(t.get(k), str):
            return t[k].strip().upper()
    return str(a.get("value") or (t if isinstance(t, str) else "")).strip().upper()


# ---- the ground: flat triangles, painted one over another ---------------------------
class Ground:
    def __init__(self, at): self.at, self.out = at, []

    def fill(self, colour, tris):
        """tris: [(x, y)] in metres, three to a triangle."""
        if tris:
            if self.out and self.out[-1][0] == colour:
                self.out[-1][1].extend(tris)
            else:
                self.out.append([colour, list(tris)])

    def pack(self):
        return [[c, floats([v for p in t for v in p])] for c, t in self.out]


def floats(vs):
    a = array.array("f", vs)
    if sys.byteorder != "little":
        a.byteswap()
    return base64.b64encode(a.tobytes()).decode()


def hue(c):
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    top, low = max(r, g, b), min(r, g, b)
    if top - low < 0.35 * max(top, 1):
        return "grey"
    return "yellow" if r > 0.6 * top and g > 0.6 * top else "red" if r == top else "other"


def paint_of(c):
    """What a line would be painted in: the drawing's colours are for telling its layers apart."""
    return {"yellow": YELLOW, "red": RED}.get(hue(c), WHITE)


def fan(pts): return [p for a, b in zip(pts[1:], pts[2:]) for p in (pts[0], a, b)]


def ribbon(pts, w):
    """A line w metres wide, with its corners filled."""
    out, h = [], w / 2.0
    pts = M.clean(pts)
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        n = M.left(M.unit(M.sub(b, a)))
        out += fan([M.add(a, n, h), M.add(b, n, h), M.add(b, n, -h), M.add(a, n, -h)])
        if i and w > 0.3:
            k = max(6, int(w * 3))
            out += fan([(a[0] + h * math.cos(2 * math.pi * z / k), a[1] + h * math.sin(2 * math.pi * z / k)) for z in range(k)])
    return out


def ears(pts):
    """The triangles of any simple polygon."""
    p = [q for i, q in enumerate(pts) if M.dist(q, pts[i - 1]) > 1e-6]
    if len(p) < 3:
        return []
    if sum(M.cross(p[i - 1], p[i]) for i in range(len(p))) < 0:
        p.reverse()
    out = []
    if len(p) > 400:
        return fan(p)
    while len(p) > 3:
        for i in range(len(p)):
            a, b, c = p[i - 1], p[i], p[(i + 1) % len(p)]
            if M.cross(M.sub(b, a), M.sub(c, b)) <= 1e-12:
                continue
            if not any(q not in (a, b, c) and all(M.cross(M.sub(v, u), M.sub(q, u)) >= 0 for u, v in ((a, b), (b, c), (c, a))) for q in p):
                break
        else:
            i = min(range(len(p)), key=lambda i: abs(M.cross(M.sub(p[i], p[i - 1]), M.sub(p[(i + 1) % len(p)], p[i]))))      # it crosses itself: take the flattest corner off
        out += [p[i - 1], p[i], p[(i + 1) % len(p)]]
        del p[i]
    return out + p


def middle(arms):
    """The road where the arms of a junction meet: (outline, its corners). arms: [(where it ends, the way it leads off, its
    left edge, its right edge)]. Each corner curves in towards the junction, as a kerb does."""
    c = (sum(a[0][0] for a in arms) / len(arms), sum(a[0][1] for a in arms) / len(arms))
    arms = sorted(arms, key=lambda a: math.atan2(a[0][1] - c[1], a[0][0] - c[0]))
    out, corners = [], []
    for a, b in zip(arms, arms[1:] + arms[:1]):
        p, q, u, v = a[2], b[3], a[1], b[1]                      # anticlockwise: the left of one arm to the right of the next
        k, bend = M.cross(u, v), [p, q]
        if abs(k) > 0.2:
            s, t = M.cross(M.sub(q, p), v) / k, M.cross(M.sub(q, p), u) / k
            if s < 0 and t < 0 and max(-s, -t) < 4 * M.dist(p, q):      # their edges meet inside the junction
                z = M.add(p, u, s)
                bend = [((1 - w) ** 2 * p[0] + 2 * w * (1 - w) * z[0] + w * w * q[0], (1 - w) ** 2 * p[1] + 2 * w * (1 - w) * z[1] + w * w * q[1])
                        for w in (n / 10 for n in range(11))]
        out += [a[3]] + bend[:-1]
        if M.dot(u, v) < 0.9:
            corners.append(bend)
    return out, corners


# ---- the road between the kerbs --------------------------------------------------
def inside_kerbs(tris, middles, kerbs, found=None):
    """Where the road is wider or narrower than the model's lanes, from the kerbs: (road, paving) as triangles.
    It spreads out from the middles of the lanes until it meets a kerb. found: a dict to put the cells themselves into."""
    size = CELL if len(tris) < 12000 else CELL * 1.6
    cell = lambda p: (int(math.floor(p[0] / size)), int(math.floor(p[1] / size)))
    model = covered(tris, size)
    wall = set()
    for pts in kerbs:
        for a, b in zip(pts, pts[1:]):
            n = max(int(M.dist(a, b) / size * 4), 1)
            wall.update(cell((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)) for i in range(n + 1))
    # each cell belongs to the nearest point on a lane, and is road if nothing but road is in between: so it does not
    # get behind a kerb by going round the end of it
    seeds = {cell(M.at(p, s * size)[0]) for p in middles for s in range(int(M.length(p) / size) + 1)}
    heap, seen, reached = [(0, c, c, c not in wall) for c in seeds], {}, set()
    heapq.heapify(heap)
    lanes, reach = model | between(model, size), (SPREAD / size + 14) ** 2
    beside, edge = set(wall), list(wall)
    for _ in range(int(SPREAD * 1.4 / size)):                         # where a kerb is not far away
        edge = [q for x, y in edge for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if q not in beside and not beside.add(q)]
    while heap:
        d, c, o, free = heapq.heappop(heap)
        if c in seen:
            continue
        seen[c] = free
        if free and (c in lanes or c in beside):
            reached.add(c)
        x, y = c
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if q not in seen:
                e = (q[0] - o[0]) ** 2 + (q[1] - o[1]) ** 2
                if e < reach and (q in lanes or q in beside):
                    heapq.heappush(heap, (e, q, o, free and q not in wall))
    paving = {q for q in model if q not in reached}
    # the kerb itself is a smooth line: paving on one side of it and road on the other
    strips = {PAVING: [], ROAD: []}
    for pts in kerbs:
        for a, b in zip(pts, pts[1:]):
            if M.dist(a, b) < 1e-6:
                continue
            n, c = M.left(M.unit(M.sub(b, a))), M.at([a, b], M.dist(a, b) / 2)[0]
            for side in (1, -1):
                w = size * 1.5
                out = strips[ROAD if cell(M.add(c, n, side * size * 2)) in reached else PAVING]
                out += fan([a, b, M.add(b, n, side * w), M.add(a, n, side * w)])
    if found is not None:
        found.update(size=size, road=reached, paving=paving, wall=wall)
    return cells(reached, size), cells(paving, size), strips


def between(model, size, gap=2.0):
    """The gaps of up to twice this many metres between lanes, which are road too."""
    def grow(cs, n):
        got, edge = set(cs), cs
        for _ in range(n):
            edge = [q for x, y in edge for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if q not in got and not got.add(q)]
        return got, edge
    n = int(gap / size)
    wide, rim = grow(model, n)
    return wide - grow(rim, n - 1)[0] - model


def covered(tris, size):
    """The cells of a grid whose middles are in the triangles."""
    cell = lambda p: (int(math.floor(p[0] / size)), int(math.floor(p[1] / size)))
    model = set()
    for a, b, c in zip(tris[::3], tris[1::3], tris[2::3]):
        area = M.cross(M.sub(b, a), M.sub(c, a))
        if abs(area) < 1e-9:
            continue
        if area < 0:
            b, c = c, b
        (x0, y0), (x1, y1) = cell((min(a[0], b[0], c[0]), min(a[1], b[1], c[1]))), cell((max(a[0], b[0], c[0]), max(a[1], b[1], c[1])))
        for y in range(y0, y1 + 1):                              # one row of the triangle at a time
            v, lo, hi = (y + 0.5) * size, -1e18, 1e18
            for p, q in ((a, b), (b, c), (c, a)):
                d = M.sub(q, p)                                  # inside where d x (point - p) >= 0
                k = d[0] * (v - p[1]) + d[1] * p[0]
                if abs(d[1]) < 1e-12:
                    if k < 0:
                        lo = 1e18
                elif d[1] > 0:
                    hi = min(hi, k / d[1])
                else:
                    lo = max(lo, k / d[1])
            if lo < 1e17:
                for x in range(max(x0, int(math.ceil(lo / size - 0.5))), min(x1, int(math.floor(hi / size - 0.5))) + 1):
                    model.add((x, y))
    return model


def cells(cs, size):
    """Squares as triangles, joined into strips."""
    rows, out, open_ = {}, [], {}
    for x, y in cs:
        rows.setdefault(y, []).append(x)
    for y in sorted(rows) + [None]:
        runs = set()
        if y is not None:
            xs = sorted(rows[y])
            a = xs[0]
            for u, v in zip(xs, xs[1:] + [None]):
                if v != u + 1:
                    runs.add((a, u + 1))
                    a = v
        for r in [r for r in open_ if r not in runs or y != open_[r][1]]:
            (y0, y1), (a, b) = open_.pop(r), r
            out += fan([(a * size, y0 * size), (b * size, y0 * size), (b * size, y1 * size), (a * size, y1 * size)])
        for r in runs:
            open_[r] = (open_[r][0] if r in open_ else y, y + 1)
    return out


# ---- the footpaths, as high as the kerbs ---------------------------------------------
def pieces(pts, most):
    """A line with points added, so that none are more than this far apart."""
    out = [pts[0]]
    for a, b in zip(pts, pts[1:]):
        n = max(int(math.ceil(M.dist(a, b) / most - 1e-6)), 1)
        out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(1, n + 1)]
    return out


class Near:
    """Points, to find how far the nearest one is, up to reach."""

    def __init__(self, pts, reach):
        self.reach, self.at = reach, {}
        for p in pts:
            self.at.setdefault((int(p[0] // reach), int(p[1] // reach)), []).append(p)

    def __call__(self, p):
        x, y = int(p[0] // self.reach), int(p[1] // self.reach)
        return min((M.dist(p, q) for i in (x - 1, x, x + 1) for j in (y - 1, y, y + 1) for q in self.at.get((i, j), ())), default=self.reach)


def dropped(kerbs, walks, slabs, drops):
    """The lengths of kerb that are down at the road, as lists of points 0.15 m apart: across the crossings, where there is tactile paving
    behind the kerb, and where a dropped kerb is drawn. walks: [(one end of the middle of a crossing, the other, its width)]."""
    here = []
    for a, b, w in walks:
        L, u = M.dist(a, b), M.unit(M.sub(b, a))
        met = []                                                 # where the middle of the crossing meets kerbs
        for q in kerbs:
            for c, d in zip(q, q[1:]):
                v = M.sub(d, c)
                k = M.cross(u, v)
                if abs(k) > 1e-9:
                    s, t = M.cross(M.sub(c, a), v) / k, M.cross(M.sub(c, a), u) / k
                    if -1e-6 <= t <= 1 + 1e-6 and -3 < s < L + 3:
                        met.append(s)
        near, far = [s for s in met if s < L / 4], [s for s in met if s > L * 3 / 4]
        met = [s for s in met if L / 4 <= s <= L * 3 / 4] + ([min(near, key=abs)] if near else []) + ([min(far, key=lambda s: abs(s - L))] if far else [])
        here.append((a, u, w / 2, met))
    slab, drawn = Near([p for q in slabs for p in pieces(q, 0.2)], 0.3), Near([p for q in drops for p in pieces(q, 0.15)], 0.2)
    def low(p):
        for a, u, h, met in here:
            d = M.sub(p, a)
            if abs(M.cross(u, d)) <= h and any(abs(M.dot(u, d) - s) < h + 1 for s in met):
                return True
        return slab(p) < 0.3 or drawn(p) < 0.2
    out = []
    for q in kerbs:
        run = []
        for p in pieces(q, 0.15) + [None]:
            if p and low(p):
                run.append(p)
            elif run:
                out += [run] if len(run) > 1 else []
                run = []
    return out


class Footpaths:
    """The paving beside the kerbs, level with their tops. It comes down to the road where a kerb is dropped, and where there is no kerb."""

    def __init__(self, kerbs, drops, paved, found):
        self.size, road, wall = found["size"], found["road"], found["wall"]
        size, self.layers = self.size, []
        self.cells = (covered(paved, size) | found["paving"]) - road - wall
        self.ground = self.cells | wall
        around = [(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)]
        edge = {c for c in road if (c[0] + 1, c[1]) in self.cells or (c[0] - 1, c[1]) in self.cells or (c[0], c[1] + 1) in self.cells or (c[0], c[1] - 1) in self.cells}
        edge = {(x, y) for x, y in edge if not any((x + i, y + j) in wall for i, j in around)}
        middle_ = lambda c: ((c[0] + 0.5) * size, (c[1] + 0.5) * size)
        low, edge = [p for q in drops for p in q], [middle_(c) for c in edge]
        self.low, self.edge = Near(low, RAMP + 0.2), Near(edge, RAMP + size)
        n = int((RAMP + size) / size) + 1                         # the cells that are not all at full height
        self.sloping = {(x + i, y + j) for x, y in {self.cell(p) for p in low + edge} for i in range(-n, n + 1) for j in range(-n, n + 1)}
        # the far side comes down to the grass just inside the flat paving painted underneath, whose edge is smooth and not in steps
        known = self.ground | road
        rim = {(x, y) for x, y in self.cells if not ((x + 1, y) in known and (x - 1, y) in known and (x, y + 1) in known and (x, y - 1) in known and
               (x + 1, y + 1) in known and (x - 1, y - 1) in known and (x + 1, y - 1) in known and (x - 1, y + 1) in known)}
        bank = {(x + i, y + j) for x, y in rim for i, j in around} & self.cells - rim
        foot = {(x + i, y + j) for x, y in rim for i in (0, 1) for j in (0, 1)}
        tris, flat, top = [], cells(self.cells - self.sloping - rim - bank, 1), round(2000 * UPSTAND)
        self.slopes, high = array.array("h"), {}                  # the cells: from and to along x, from and to along y, and the heights of the corners in half millimetres
        for a, c in zip(flat[::6], flat[2::6]):                  # those that are flat, as large oblongs
            self.slopes.extend((a[0], c[0], a[1], c[1], top, top, top, top))
        for x, y in sorted((self.cells & self.sloping | bank) - rim):
            self.slopes.extend((x, x + 1, y, y + 1))
            for c in ((x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1)):
                if c not in high:
                    high[c] = 0 if c in foot else round(2000 * self.level((c[0] * size, c[1] * size)))
                self.slopes.append(high[c])
        self.kerbs = []
        for q in kerbs:                                          # a smooth edge along each kerb, and the kerb's own heights
            fine, q_ = [], M.clean(q)
            for a, b in zip(q_, q_[1:]):
                fine += [p for p in pieces([a, b], 0.15) if p == a or self.cell(p) in self.sloping]
            fine = M.clean(fine + [q_[-1]])
            self.kerbs.append([self.up(p) for p in fine])
            last, run = {}, pieces(fine, 1.0)
            for a, b in zip(run, run[1:]):
                n, c = M.left(M.unit(M.sub(b, a))), M.add(a, M.sub(b, a), 0.5)
                for side in (1, -1):
                    if self.cell(M.add(c, n, side * size * 2)) in road:
                        last.pop(side, None)
                        continue
                    k = side * size * 1.5
                    e, f = M.add(a, n, k), M.add(b, n, k)
                    if side in last:
                        tris += fan([self.up(a), self.up(last[side]), self.up(e)])
                    tris += fan([self.up(a), self.up(b), self.up(f), self.up(e)])
                    last[side] = f
            if len(q_) > 3 and M.dist(q_[0], q_[-1]) < 0.02:       # an island too narrow for the cells
                box = [(int(f([p[i] for p in q_]) // size)) for f in (min, max) for i in (0, 1)]
                if (box[2] - box[0]) * (box[3] - box[1]) * size * size < 200 and not any(
                        (x, y) in self.cells or (x, y) in road and inside_ring(middle_((x, y)), q_) for x in range(box[0], box[2] + 1) for y in range(box[1], box[3] + 1)):
                    tris += [self.up(p) for p in ears(q_[:-1])]
        self.layers.append([PAVING, tris])

    def cell(self, p): return int(math.floor(p[0] / self.size)), int(math.floor(p[1] / self.size))

    def level(self, p):
        if self.cell(p) not in self.sloping:
            return UPSTAND
        a, b = self.low(p), self.edge(p)
        return min(UPSTAND, FLUSH + max(a - 0.08, 0) / RAMP * UPSTAND, max(b - self.size * 0.7, 0) / RAMP * UPSTAND)

    def up(self, p): return p[0], p[1], self.level(p)

    def at(self, p):
        """How high the ground is at p."""
        return self.level(p) if self.cell(p) in self.ground else 0.0

    def fill(self, colour, tris, lining=False):
        """Lay something on the paving. Returns the part of it that is on the road instead. Lining is all on one or all on the other, so that
        a yellow line close to a kerb stays whole."""
        road, here = [], []
        if lining:
            on = [(area(t), self.cell((sum(p[0] for p in t) / 3, sum(p[1] for p in t) / 3)) in self.cells) for t in zip(tris[::3], tris[1::3], tris[2::3])]
            if sum(a for a, up in on if up) <= sum(a for a, _ in on) / 2:
                return tris
        todo = [(t, 0) for t in zip(tris[::3], tris[1::3], tris[2::3])]
        while todo:
            t, deep = todo.pop()
            on = [self.cell(p) for p in t]
            paved = [c in self.ground for c in on]
            i = max(range(3), key=lambda i: M.dist(t[i], t[i - 1]))
            long = M.dist(t[i], t[i - 1])
            if deep < 12 and (long > 0.4 and any(c in self.sloping and q for c, q in zip(on, paved)) or long > 1.0 and len(set(paved)) > 1):
                a, b, c = t[i], t[i - 1], t[i - 2]
                z = M.add(a, M.sub(b, a), 0.5)
                todo += [((a, z, c), deep + 1), ((z, b, c), deep + 1)]
                continue
            if self.cell((sum(p[0] for p in t) / 3, sum(p[1] for p in t) / 3)) in self.ground:
                here += [self.up(p) for p in t]
            else:
                road += t
        if here:
            if self.layers[-1][0] == colour:
                self.layers[-1][1].extend(here)
            else:
                self.layers.append([colour, here])
        return road

    def steps(self, a, b, wide):
        """How high the ground is along a crossing and where people wait for it, in whole centimetres: [metres along it at the first, metres
        between them, how many, metres to the left at the first, metres between rows, how many, the heights]."""
        L, u = M.dist(a, b), M.unit(M.sub(b, a))
        x0, dx, y0, dy = -12.0, 0.2, -(wide / 2 + 3), 0.5
        nx, ny = int((L + 24) / dx) + 2, int(-2 * y0 / dy) + 2
        return [x0, dx, nx, round(y0, 2), dy, ny, [round(100 * self.at(M.add(M.add(a, u, x0 + i * dx), M.left(u), y0 + j * dy))) for j in range(ny) for i in range(nx)]]

    def pack(self): return [[c, floats([v for p in t for v in p])] for c, t in self.layers]

    def pack_slopes(self):
        a = array.array("h", self.slopes)
        if sys.byteorder == "big":
            a.byteswap()
        return [self.size, PAVING, base64.b64encode(a.tobytes()).decode()]


def area(t): return abs(M.cross(M.sub(t[1], t[0]), M.sub(t[2], t[0]))) / 2


def inside_ring(p, q):
    return sum((a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in zip(q, q[1:])) % 2 == 1


# ---- the signals -----------------------------------------------------------------
def turn_of(a, b): return abs((a - b + math.pi) % (2 * math.pi) - math.pi)


def letters_for(heads, letters, reach):
    """{number of the head: (its phase, its arrow's)}: as Mini Signals gives letters to heads."""
    middle = lambda h: M.add(h["p"], (-math.sin(h["a"]), math.cos(h["a"])),
                             h["k"] * (3.4 if h["base"] in ("Primary", "Secondary", "Wig wag") else 1.6 if h["base"] == "Low level" else 3.0 if h["state"].upper().startswith("FAR") else 1.4))
    mid = [middle(h) for h in heads]
    near = {}
    for s, p in letters:
        i = min(range(len(mid)), key=lambda i: M.dist(p, mid[i]), default=None)
        if i is not None and M.dist(p, mid[i]) <= reach:
            near.setdefault(i, set()).add(s)
    out = {}
    for i, h in enumerate(heads):
        own = sorted(near.get(i, ()), key=lambda s: (len(s), s))
        if h["arrow"] and len(own) > 1:
            out[i] = own[0], own[1]
        else:
            s = min(letters, key=lambda l: M.dist(l[1], mid[i]), default=None)
            out[i] = (s[0] if s and M.dist(s[1], mid[i]) <= reach else ""), ""
    return out


def approaches(net, js):
    """[{"j", "stop": middle of the stop line, "a": the way traffic goes, "lanes": [(phase, arrow, left edge, right edge)]}], left to right."""
    m, out = net.m, []
    for arm in m.kind("arm"):
        if arm["j"] not in js or arm["dir"] != "in" or arm.get("join"):
            continue
        ax, sd = M.clean(arm["pts"]), m.side(arm)
        lanes = []
        for i, l in enumerate(arm["lanes"]):
            q, u = M.at(ax, l["back"] * m.S)
            left = M.left(M.neg(u))
            e = sorted((M.add(q, M.left(u), o * sd) for o in m.band(arm, i)), key=lambda p: -M.dot(p, left))
            lanes.append((l["ph"] if l.get("sig", True) else "", l.get("ar") or "", *e))
        q, u = M.at(ax, 0)
        lanes.sort(key=lambda l: -M.dot(l[2], M.left(M.neg(u))))
        out.append({"j": arm["j"], "a": math.atan2(-u[1], -u[0]), "lanes": lanes, "stop": M.add(lanes[0][2], M.sub(lanes[-1][3], lanes[0][2]), 0.5)})
    return out


def signals(net, js, drawn, clear):
    """(heads, poles, arms, cabinets, junctions whose signals are assumed), in drawing units.
    head: {"k": std, ped, near or cycle, "p", "a": the way it faces, "z", "j", "ph", "ar", "g": full, left, right or ahead, "x": its extra lamp}
    clear(p, way): p moved that way until it is off the road."""
    m, S = net.m, net.m.S
    where = lambda p: min(js, key=lambda j: min([M.dist(p, a["pts"][0]) for a in m.kind("arm") if a["j"] == j] or [M.dist(p, m.get(j)["pos"])]))
    phases = {j: net.phases(j) for j in js}
    ways = approaches(net, js)
    blocks = [b for b in drawn["blocks"] if min(M.dist(b["p"], a["pts"][0]) for a in m.kind("arm") if a["j"] in js) < 90 * S] if ways else []
    hs = [b for b in blocks if "base" in b]
    poles = [b["p"] for b in blocks if b["name"].upper().startswith("MPOLE")]
    arms = []
    for b in blocks:
        n = re.match(r"MAST ARM-.*?([\d.]+)M", b["name"].upper())
        if n:
            arms.append((b["p"], M.add(b["p"], (-math.sin(b["a"]), math.cos(b["a"])), float(n[1]) * b["k"])))
    cabs = [(b["p"], b["a"]) for b in blocks if b["name"].upper().startswith("MCONT") and not URBAN.match(b["name"])]
    bases = [b["p"] for b in blocks if b["name"].lower() == works.BASE]
    temporary = lambda p: any(M.dist(p, q) < TOUCH * S for q in bases) or any(b.get("tm") and M.dist(p, b["p"]) < 0.3 * S for b in blocks if "base" in b or b["name"].upper().startswith("MPOLE"))
    own = letters_for(hs, drawn["letters"], PHASE_REACH * S)
    out, assumed = [], []
    for i, h in enumerate(hs):
        j, face = where(h["p"]), h["a"] + math.pi / 2             # the symbol's north is towards the driver
        ph, ar = own[i]
        st, foot = h["state"].upper(), h["kind"] in ("Pedestrian", "Toucan", "Equestrian")
        if foot:
            k = "near" if st.startswith("NEAR") else "ped"
            if ph not in phases[j]:
                w = min((w for w in m.kind("ped") if w["j"] == j), key=lambda w: min(M.dist(h["p"], tuple(q)) for q in w["pts"]), default=None)
                ph = w["ph"] if w else ""
        else:
            k = "cycle" if h["base"] == "Low level" else "std"
            mine = [w for w in ways if w["j"] == j and turn_of(w["a"] + math.pi, face) < math.radians(60)]
            w = min(mine, key=lambda w: turn_of(w["a"] + math.pi, face) + M.dist(w["stop"], h["p"]) / (60 * S), default=None)
            if ph not in phases[j]:                              # no letter by it: the lane it faces
                have = [l for l in w["lanes"] if l[0]] if w else []
                right = "RTA" in st
                ph = (have[-1] if right else have[0])[0] if have else ""
            if h["arrow"] and ar not in phases[j]:
                ar = next((l[1] for l in w["lanes"] if l[1]), "") if w else ""
        at = next((a for a in arms if seg(h["p"], *a) < 1.5 * S and M.dist(h["p"], a[0]) > 1.0 * S), None) if k == "std" else None
        pole = min(poles, key=lambda p: M.dist(p, h["p"]), default=None)
        post = next((b["p"] for b in blocks if LAMP.match(b["name"]) and M.dist(b["p"], h["p"]) < 0.5 * S), None)
        if post and (pole is None or M.dist(pole, h["p"]) > M.dist(post, h["p"])):
            pole = post                                          # on a lamp column, which is its pole
        elif not at and (pole is None or M.dist(pole, h["p"]) > 1.5 * S):
            poles.append(h["p"])
            pole = h["p"]
        out.append({"k": k, "p": h["p"], "a": face, "z": HIGH["arm" if at else {"std": "post"}.get(k, k)], "j": j, "ph": ph, "ar": ar, "on": None if at else pole,
                    "b": {"Primary": "P", "Secondary": "S"}.get(h["base"], ""),
                    "g": "left" if "LTA" in st else "right" if "RTA" in st else "ahead" if "AHEAD" in st else "full",
                    "x": "right" if "RTIGA" in st else "left" if h["arrow"] else ""})
        if not at and k in ("std", "ped") and temporary(h["p"]):     # from a Street Works layout, or on a Temporary Base
            out[-1].update(t=1, z=HIGH["portable"])
    for h in out:                                                # a high level head is drawn in front of the one it is above
        if h["k"] == "std" and h["on"]:
            for q in out:
                d = M.sub(h["p"], q["p"])
                f, s = d[0] * math.cos(q["a"]) + d[1] * math.sin(q["a"]), abs(d[1] * math.cos(q["a"]) - d[0] * math.sin(q["a"]))
                if q["k"] == "std" and q["on"] and q["z"] == HIGH["post"] and turn_of(q["a"], h["a"]) < 0.02 and 0.8 * S < f < 1.4 * S and s < 0.1 * S:
                    h["p"], h["on"], h["z"] = q["p"], q["on"], HIGH["high"]
                    break
    for j in js:
        if any(h["j"] == j and h["k"] == "std" for h in out) or not any(v["type"] == "veh" for v in phases[j].values()):
            continue
        assumed.append(j)
        for w in (w for w in ways if w["j"] == j):
            u, groups = (math.cos(w["a"]), math.sin(w["a"])), []
            left = M.left(u)
            for l in w["lanes"]:
                if l[0] and l[0] not in [g[0] for g in groups]:
                    groups.append((l[0], next((q[1] for q in w["lanes"] if q[0] == l[0] and q[1]), "")))
            for n, (ph, ar) in enumerate(groups[:2]):
                side, edge = (1, w["lanes"][0][2]) if n == 0 else (-1, w["lanes"][-1][3])
                near = clear(M.add(M.add(edge, u, 1.5 * S), left, 0.7 * S * side), M.neg(left) if side < 0 else left)
                far = clear(M.add(M.add(edge, u, across(net, j, w, u) * S), left, 0.7 * S * side), M.neg(left) if side < 0 else left)
                for p in (near, far):
                    if p:
                        poles.append(p)
                        out.append({"k": "std", "p": p, "a": w["a"] + math.pi, "z": HIGH["post"], "j": j, "ph": ph, "ar": ar if p is far else "", "on": p, "g": "full", "x": "right" if ar and p is far else "", "b": "S" if p is far else "P"})
        for w in m.kind("ped"):
            if w["j"] == j and w["ph"]:
                a, b = (tuple(q) for q in w["pts"])
                for p, q in ((a, b), (b, a)):                    # each one is over the road from those it is for
                    u = M.unit(M.sub(q, p))
                    p = M.add(M.add(p, u, -0.5 * S), M.left(u), (w["w"] / 2 + 0.3) * S)
                    p = clear(p, M.neg(u)) or p
                    poles.append(p)
                    out.append({"k": "ped", "p": p, "a": math.atan2(u[1], u[0]), "z": HIGH["ped"], "j": j, "ph": w["ph"], "ar": "", "on": p, "g": "full", "x": "", "b": ""})
    return out, poles, arms, cabs, assumed


def lamps(drawn, near):
    """The lamp columns: [(place, the way the arm goes, kind, metres high, metres out to the lantern)], in drawing units."""
    got = [(b, LAMP.match(b["name"])) for b in drawn["blocks"] if near(b["p"])]
    return [(b["p"], b["a"] + math.pi / 2, n[2].lower(), int(n[1]), LAMP_ARM.get(int(n[1]), 0) if n[2].lower().endswith("arm") else 0) for b, n in got if n]


def rails(drawn, near):
    """The panels of guard railing: [(one end, the other)], in drawing units. A block starts at the middle of its first post and runs up the page."""
    out = []
    for b in drawn["blocks"]:
        n = re.match(r"Railing-([\d.]+)m", b["name"], re.I)
        if n and near(b["p"]):
            u = (-math.sin(b["a"]), math.cos(b["a"]))
            out.append((M.add(b["p"], u, 0.05 * b["k"]), M.add(b["p"], u, (float(n[1]) + 0.15) * b["k"])))
    return out


def urban(drawn, near, S):
    """The Urban 64 signals: ([(place, angle, whether it is the controller)], [(power or data, from, to, whether it ends at the controller)]),
    in drawing units. A controller has no pole, so its cable is turned to end there."""
    blocks = [(b["p"], b["a"], b["name"].upper().startswith("MCONT")) for b in drawn["blocks"] if URBAN.match(b["name"]) and near(b["p"])]
    at = lambda p: any(c and M.dist(p, q) < 0.3 * S for q, _, c in blocks)
    return blocks, [(k, b, a, True) if at(a) and not at(b) else (k, a, b, at(b)) for k, a, b in drawn.get("cables", ()) if near(a) or near(b)]


def buttons(heads, poles, drawn, near, S):
    """The push button units: [(place, the way it faces, whether it needs a post of its own)]. Those drawn, and one on each pole with a
    pedestrian signal, for whoever waits there: with their back to a far side signal's own way of facing, and under a near side one."""
    out = []
    for b in drawn["blocks"]:
        if b["name"].upper().startswith("MPBU") and near(b["p"]):
            p = min(poles, key=lambda p: M.dist(p, b["p"]), default=None)
            on = p is not None and M.dist(p, b["p"]) < 1.5 * S
            out.append((p if on else b["p"], b["a"] + math.pi / 2, not on))
    for h in heads:
        if h["k"] in ("ped", "near") and h["on"] and all(M.dist(h["on"], q[0]) > 0.3 * S for q in out):
            out.append((h["on"], h["a"] + (math.pi if h["k"] == "ped" else 0), False))
    return out


def across(net, j, w, u):
    """Metres from a stop line to just past the far side of the junction."""
    m = net.m
    ds = [M.dot(M.sub(tuple(a["pts"][0]), w["stop"]), u) / m.S for a in m.kind("arm") if a["j"] == j]
    return min(max(max(ds, default=10) + 1.5, 8.0), 45.0)


def seg(p, a, b):
    d = M.sub(b, a)
    k = min(max(M.dot(M.sub(p, a), d) / max(M.dot(d, d), 1e-12), 0), 1)
    return M.dist(p, M.add(a, d, k))


# ---- all of it ----------------------------------------------------------------------
def scene(net, js, g, drawn, title=""):
    """What the page needs, in metres from the middle of the junctions, x to the right and y up the plan."""
    m, S = net.m, net.m.S
    look = V.scene(net, js)
    x0, y0, x1, y1 = look["box"]
    o = ((x0 + x1) / 2, (y0 + y1) / 2)
    at = lambda p: ((p[0] - o[0]) / S, (p[1] - o[1]) / S)
    all_ = lambda ps: [at(p) for p in ps]
    roads, fills = [(all_(p), w / S) for p, w in look["roads"]], [all_(q) for q in look["fills"]]
    kerbs = [q for q in (M.clean(all_(k)) for k in drawn["kerbs"]) if len(q) > 1]
    G = Ground(at)

    # paving, then the road over it
    ends = {j: [] for j in js}
    for a in m.kind("arm"):
        if a["j"] in js:
            ax, sd = M.clean(a["pts"]), m.side(a)
            q, u = M.at(ax, 0)
            e = sorted((M.dot(M.sub(z, q), M.left(u)), z) for i in range(len(a["lanes"])) for k in m.band(a, i) for z in [M.add(q, M.left(u), k * sd)])
            ends[a["j"]].append((at(M.add(e[0][1], M.sub(e[-1][1], e[0][1]), 0.5)), u, at(e[-1][1]), at(e[0][1])))
    middles = [middle(q) for q in ends.values() if len(q) > 1]
    edges = [(all_(p), c, d) for p, c, d in look["lines"]]
    tris = [p for q in fills for p in fan(q)] + [p for q, w in roads for p in ribbon(q, w)] + [p for q, _ in middles for p in ears(q)]
    paved = [p for q, w in roads for p in ribbon(q, w + 4)] + [p for q, c, dash in edges if not dash for p in ribbon(q, 4)] + [p for _, cs in middles for q in cs for p in ribbon(q, 4)]
    G.fill(PAVING, paved)
    paths, lay = None, lambda c, t, lining=False: G.fill(c, t)
    if not kerbs:
        G.fill(ROAD, cells(between(covered(tris, 0.25), 0.25), 0.25))
    G.fill(ROAD, tris)
    if kerbs:
        paved += [p for q in kerbs for p in ribbon(q, 5.0)]
        for s in drawn["slabs"]:                                 # tactile paving is never laid on grass
            q = M.clean(all_(s[1]))
            if len(q) > 2:
                paved += ribbon(q + [q[0]], 1.0)
        G.fill(PAVING, paved)
        lanes = [all_(M.offset(M.clean(a["pts"]), sum(m.band(a, i)) / 2 * m.side(a))) for a in m.kind("arm") if a["j"] in js for i in range(len(a["lanes"]))]
        found = {}
        road, paving, strips = inside_kerbs(tris, lanes + [q for q, _ in roads], kerbs, found)
        G.fill(PAVING, paving)
        G.fill(ROAD, road)
        for c, t in strips.items():
            G.fill(c, t)
        walks = [(at(w["pts"][0]), at(w["pts"][-1]), w["w"]) for w in m.kind("ped") if w["j"] in js]
        paths = Footpaths(kerbs, dropped(kerbs, walks, [all_(s[1]) for s in drawn["slabs"]], [all_(q) for q in drawn.get("drops", ())]), paved, found)
        lay = lambda c, t, lining=False: G.fill(c, paths.fill(c, t, lining))
    up = lambda p: round(paths.at(at(p)), 3) if paths else 0

    # the lining: the drawing's own, or else plain lines from the model
    painted = [s for s in drawn["paint"] if s[0] in ("line", "fill", "hole")]
    lined = sum(M.length(s[1]) / S for s in painted if s[0] == "line") > 20
    if not lined:
        for q, _, dash in edges:
            if dash:
                L = M.length(q)
                for k in range(int(L // 6) + 1):
                    if min(k * 6 + 4, L) - k * 6 > 0.3:
                        G.fill(WHITE, ribbon(M.cut(q, k * 6, min(k * 6 + 4, L)), 0.1))
            else:
                G.fill("#c9cbc8", ribbon(q, 0.08))
        for q in (q for _, cs in middles for q in cs):
            G.fill("#c9cbc8", ribbon(q, 0.08))
        for q in look["lamps"].values():
            G.fill(WHITE, fan(all_(q)))
    for s in drawn["slabs"]:
        pts, c = all_(s[1]), s[2] if len(s) > 2 else "#888888"
        if s[0] == "line" and (len(pts) < 4 or M.dist(pts[0], pts[-1]) > 0.01):
            lay("#8d8a80", ribbon(pts, 0.02))
        else:
            c = RED if hue(c) == "red" else BUFF
            lay(c if s[0] != "hole" else PAVING, ears(pts))
    for s in painted:
        pts = all_(s[1])
        if s[0] == "line":
            lay(paint_of(s[2]), ribbon(pts, max(s[3] / S, 0.05)), True)
        elif s[0] == "fill":
            lay(paint_of(s[2]), ears(pts), True)
        else:
            t = ears(pts)
            G.fill(ROAD, paths.fill(PAVING, t) if paths else t)
    if not lined:
        for (_, ph), sides in look["walks"]:                     # studs either side of a crossing
            for q in map(all_, sides):
                L = M.length(q)
                G.fill(WHITE, [p for k in range(int(L / 0.6) + 1) for p in ribbon([M.at(q, k * 0.6)[0], M.at(q, min(k * 0.6 + 0.12, L + 0.12))[0]], 0.12)])

    near = lambda p: x0 <= p[0] <= x1 and y0 <= p[1] <= y1
    site = works.find(drawn, near, S)
    for c, q in site["ground"]:
        lay(c, ears(all_(q)))

    def clear(p, way):
        """In drawing units: p moved along way until it is 0.5 m clear of the road, or None if that is too far."""
        for k in range(25):
            q = M.add(p, way, 0.4 * k * S)
            z = at(q)
            if not on_road(z, tris, 0.5):
                return q
        return None
    heads, poles, arms, cabs, assumed = signals(net, js, drawn, clear)

    blocks, cables = urban(drawn, near, S)
    lights = lamps(drawn, near)
    columns = [l[0] for l in lights]
    pushes = buttons(heads, poles + columns, drawn, near, S)

    faces, stood = signs.place(drawn.get("signs", ()), [g["routes"][t]["pts"] for t in g["routes"]], S, poles + columns + [h["p"] for h in heads if not h["on"]], clear,
                               [c[0] for c in site["cones"]] + [b[0] for b in site["barriers"]])
    for s in stood:                                              # one on a lamp column goes on the front of it
        on = min(columns, key=lambda p: M.dist(p, s["p"]), default=None) if s["shared"] else None
        if on and M.dist(on, s["p"]) < 0.6 * S:
            s["p"] = M.add(on, (math.cos(s["a"]), math.sin(s["a"])), 0.06 * S)
    for s in stood:
        s["f"] = [[i, round(z + up(s["p"]), 3), k] for i, z, k in s["f"]]
    stood += signs.boxes(drawn.get("signs", ()), heads, S, faces)

    names, trips = {}, list(g["routes"])
    def label(a):
        """An arm's name; for an unnamed way out, the name of the way in beside it."""
        if a["name"]:
            return a["name"]
        def beside(b): return M.dist(M.clean(b["pts"])[0], M.clean(a["pts"])[0])
        p = M.clean(a["pts"])
        u = M.unit(M.sub(p[1], p[0]))
        by = [(M.dist(q[0], p[0]), b["name"]) for b in m.kind("arm") for q in [M.clean(b["pts"])]
              if b["j"] == a["j"] and b["dir"] != a["dir"] and b["name"] and M.dot(M.unit(M.sub(q[1], q[0])), u) > 0.7]
        near = min(by, default=(1e18, ""))
        if near[0] < 15 * S:
            return near[1]
        two = min([(beside(b), b["no"]) for b in m.kind("arm") for q in [M.clean(b["pts"])] if b["j"] == a["j"] and b["dir"] != a["dir"] and not b["name"]
                   and M.dot(M.unit(M.sub(q[1], q[0])), u) > 0.7], default=(1e18, 0))       # one road, whose two directions are arms of their own
        return "Arm %d" % a["no"] if two[0] > 15 * S else "Arm %d/%d" % tuple(sorted((a["no"], two[1])))
    for t in trips:
        cs = [net.conns[i]["c"] for i in t.split(">")]
        a, b = m.lane(cs[0]["a"])[0], m.lane(cs[-1]["b"])[0]
        p = net.conns[t.split(">")[0]]["path"], net.conns[t.split(">")[-1]]["path"]
        u, v = M.sub(p[0][1], p[0][0]), M.sub(p[1][-1], p[1][-2])
        names[t] = [a["id"], label(a), b["id"], label(b), round(math.degrees(math.atan2(M.cross(u, v), M.dot(u, v)))), len(cs), int(t.split(">") in g.get("added", []))]
    ways, lane_no = [], {}
    for a in m.kind("arm"):                                      # the middle of each lane that comes to a stop line, from far back up to it
        if a["j"] in js and a["dir"] == "in" and not a.get("join"):
            for i, l in enumerate(a["lanes"]):
                if l["ph"] and l.get("sig", True):
                    ref = "%s.%d" % (a["id"], i + 1)
                    lane_no[ref] = len(ways)
                    p = M.offset(M.clean(a["pts"]), sum(m.band(a, i)) / 2 * m.side(a))
                    p = M.cut(p, l["back"] * S, M.length(p))
                    ways.append({"arm": label(a), "lane": m.label(ref), "j": list(g["J"]).index(a["j"]) if a["j"] in g["J"] else 0, "ph": l["ph"], "ar": l.get("ar") or "", "p": [[round(v, 3) for v in at(q)] for q in p[::-1]]})
    num = {t: i for i, t in enumerate(trips)}
    r2 = lambda p: [round(p[0], 3), round(p[1], 3)]
    J = list(g["J"])
    walls = [walled(at, *w) for w in drawn.get("walls", ())]
    buildings.neighbours([h for w in walls if len(w) > 5 for h in w[5] if h], [at(M.at(a["pts"], d * S)[0]) for a in m.kind("arm") for d in range(0, int(M.length(a["pts"]) / S) + 1, 4)])
    return {
        "title": title, "control": V.control_words(g), "T": g["T"], "dt": g["dt"], "kinds": {k: v[:2] for k, v in sim.KINDS.items()}, "paint": V.PAINT, "trailer": V.TRAILER,
        "ground": G.pack(), "grass": GRASS, "size": round(max(x1 - x0, y1 - y0) / S),
        "kerbs": [[r2(p) + [round(p[2], 3)] for p in q] for q in paths.kerbs] if paths else [], "raised": paths.pack() if paths else [], "slopes": paths.pack_slopes() if paths else None,
        "steps": {w: paths.steps(at(a["pts"][0]), at(a["pts"][1]), next((q["w"] for q in m.kind("ped") if q["id"] == w), 3)) for w, a in g["walks"].items()} if paths else {},
        "rails": [[r2(at(a)) + [up(a)], r2(at(b)) + [up(b)]] for a, b in rails(drawn, near)], "railing": RAIL, "tall": HIGH["portable"],
        "routes": [{"p": [r2(at(p)) for p in g["routes"][t]["pts"]], "z": round(g["routes"][t]["zero"], 3), "n": names[t], "turns": g["routes"][t].get("turns", []),
                    "w": [lane_no.get(net.conns[i]["c"]["a"], -1) for i in t.split(">")]} for t in trips],
        "cars": [[c[0], num[c[1]], c[2], [round(c[3][0] * 100)] + [round(b * 100) - round(a * 100) for a, b in zip(c[3], c[3][1:])], c[4]] for c in g["cars"]],
        "J": [{"no": g["J"][j]["no"], "C": g["J"][j]["C"], "on": g["J"][j]["periods"], "stages": g["J"][j]["stages"]} for j in J],
        "heads": [{**h, "p": r2(at(h["p"])), "a": round(h["a"], 4), "on": h["on"] and r2(at(h["on"])), "j": J.index(h["j"]) if h["j"] in J else 0} for h in heads],
        "poles": [r2(at(p)) for p in poles], "arms": [[r2(at(a)), r2(at(b)), HIGH["arm"]] for a, b in arms], "cabs": [[r2(at(p)) + [up(p)], round(a, 3)] for p, a in cabs],
        "urban": [[r2(at(p)) + [up(p)], round(a, 3), int(c)] for p, a, c in blocks], "cables": [[k, r2(at(a)), r2(at(b)), int(end)] for k, a, b, end in cables],
        "lamps": [[r2(at(p)) + [up(p)], round(a, 3), k, h, out] for p, a, k, h, out in lights],
        "cones": [[r2(at(p)) + [up(p)], int(lamp)] for p, lamp in site["cones"]], "barriers": [[r2(at(p)) + [up(p)], round(a, 3), round(long, 2)] for p, a, long in site["barriers"]],
        "portables": portables(heads, site["bases"], lambda p: r2(at(p)) + [up(p)], S), "vans": [[r2(at(p)), round(a, 3)] for p, a in site["vans"]],
        "ramps": [downhill(p, a, long, up, r2, at, S) for p, a, long in site["ramps"]], "inway": works.blocking(site, [g["routes"][t]["pts"] for t in {c[1] for c in g["cars"]}], S),
        "pushes": [[r2(at(p)) + [up(p)], round(a, 3), HIGH["push"], int(own)] for p, a, own in pushes],
        "faces": faces, "signs": [{**s, "p": r2(at(s["p"])), "a": round(s["a"], 4)} for s in stood],
        "ways": ways, "walls": walls, "credit": buildings.CREDIT if drawn.get("credit") else "",
        "walks_": 0, "walks": {w: [r2(at(p)) for p in a["pts"]] for w, a in g["walks"].items()}, "people": g["people"], "walk": sim.WALK, "aside": sim.ASIDE,
        "assumed": ["J%d" % m.get(j)["no"] for j in assumed], "date": time.strftime("%d/%m/%Y"),
        "lined": lined, "kerbed": bool(kerbs)}


def portables(heads, bases, at, S):
    """The yellow bases of portable signals: [place, the way its signal faces, 1 if that is for vehicles, 2 if for people and 0 if there is none]. A Temporary Base with no signal on it shows just its pole."""
    out = {}
    for h in sorted((h for h in heads if h.get("t")), key=lambda h: h["k"] != "std"):
        if all(M.dist(h["on"], p) > 0.05 * S for p in out):
            out[h["on"]] = h["a"], 1 if h["k"] == "std" else 2
    for p, a in bases:
        if all(M.dist(p, q) > TOUCH * S for q in out):
            out[p] = a + math.pi / 2, 0
    return [[at(p), round(a, 3), n] for p, (a, n) in out.items()]


def downhill(p, a, long, up, r2, at, S):
    """A ramp from a kerb to the road: [its middle, the way down it, metres along the kerb, how high it starts]"""
    a, b = a + math.pi / 2, a - math.pi / 2
    one, two = (up(M.add(p, (math.cos(t), math.sin(t)), -0.6 * S)) for t in (a, b))      # behind it, going each way
    return [r2(at(p)), round(a if one >= two else b, 3), round(long, 2), max(one, two) or UPSTAND]


def walled(at, name, high, colour, lines, tall=None, about=None):
    """[layer, height, colour, outlines], and for those that have heights of their own, the heights, and for buildings how to draw them."""
    r2 = lambda p: [round(p[0], 2), round(p[1], 2)]
    out = [name, high, colour, [[r2(at(p)) for p in q] for q in lines]]
    if tall:
        def own(i, q):
            if len(q) < 4 or q[0] != q[-1] or "BUILD" not in name.upper():
                return None
            _id, words, c = about[i] if about else ("", [], "")
            c = c and c != "256" and backdrop.colour("%d,%d,%d" % (int(c[1:]) >> 16 & 255, int(c[1:]) >> 8 & 255, int(c[1:]) & 255) if c[0] == "#" else c)
            ring = [at(p) for p in lines[i][:-1]]
            return buildings.stand(ring, tall[i], words, _id or "%.0f %.0f" % ring[0], ears, c or None)
        out += [[round(h, 2) for h in tall], [own(i, q) for i, q in enumerate(out[3])]]
    return out


def on_road(p, tris, by):
    for a, b, c in zip(tris[::3], tris[1::3], tris[2::3]):
        if min(a[0], b[0], c[0]) - by > p[0] or max(a[0], b[0], c[0]) + by < p[0] or min(a[1], b[1], c[1]) - by > p[1] or max(a[1], b[1], c[1]) + by < p[1]:
            continue
        s = [M.cross(M.sub(v, u), M.sub(p, u)) for u, v in ((a, b), (b, c), (c, a))]
        if min(s) >= 0 or max(s) <= 0 or min(seg(p, a, b), seg(p, b, c), seg(p, c, a)) < by:
            return True
    return False


def page(data):
    with open(os.path.join(HERE, "drive.html"), encoding="utf-8") as f:
        s = f.read()
    with open(os.path.join(HERE, "vehicles.json"), encoding="utf-8") as f:
        s = s.replace("/*VEHICLES*/null", f.read(), 1)
    for a, b in (("/*DATA*/null", json.dumps(data, separators=(",", ":")).replace("</", "<\\/")),
                 ("<title>Drive</title>", "<title>%s</title>" % (data["title"] or "Drive").replace("&", "&amp;").replace("<", "&lt;"))):
        s = s.replace(a, b, 1)
    return s


# ---- showing it -------------------------------------------------------------
TEMP = "minisignals_drive_"


def temporary(page):
    """Write the page to a new temporary folder, and clear away those more than two days old. Returns its path."""
    root = tempfile.gettempdir()
    snap = re.match(r"([a-z0-9-]+)_[^/]*\.desktop$", browser() or "")   # a browser from a snap sees only its own folder
    if snap and os.path.isdir(os.path.expanduser("~/snap/%s/common" % snap[1])):
        root = os.path.expanduser("~/snap/%s/common" % snap[1])
    for n in os.listdir(root):
        old = os.path.join(root, n)
        try:
            if n.startswith(TEMP) and not os.path.islink(old) and time.time() - os.path.getmtime(old) > 2 * 86400:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass
    path = os.path.join(tempfile.mkdtemp(prefix=TEMP, dir=root), "drive.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path


def browser():
    """The default web browser, which need not be what opens HTML files: its .desktop name, or on Windows its command."""
    try:
        if os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as k:
                kind = winreg.QueryValueEx(k, "ProgId")[0]
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, kind + r"\shell\open\command") as k:
                return winreg.QueryValueEx(k, None)[0]
        if sys.platform != "darwin":
            return subprocess.run(["xdg-settings", "get", "default-web-browser"], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def browse(path):
    """Open a page in the default web browser. Returns whether something took it."""
    url, name = pathlib.Path(path).as_uri(), browser()
    quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    try:
        if name and os.name == "nt" and "%1" in name:
            subprocess.Popen(name.replace("%1", url), **quiet)
            return True
        if name and os.name != "nt" and shutil.which("gtk-launch") and subprocess.run(["gtk-launch", name, url], timeout=20, **quiet).returncode == 0:
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    return webbrowser.open(url)
