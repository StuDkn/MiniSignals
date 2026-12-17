"""Build the road marking blocks for the Lining tab (TSRGD 2016 Schedule 11 Part 4).

Like the other lining blocks they are drawn in metres on layer 0 with colour
ByLayer (so they take the lining layer's colour), as filled shapes, with the
direction of travel up the page and the insertion point at the bottom middle.
Writes CADCraft/Blocks/T_Lines/<Base>-<State>.dwg and the picker thumbnails,
and adds the types to Blocks/states.json. Runs headless.

    python3 make_markings.py               # everything
    python3 make_markings.py Mbike Mslow   # just these blocks
"""
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_signs import CC, Pen, CAD, PREV, empty      # noqa: E402

OUT = os.path.join(CAD, "Blocks", "T_Lines")
BY = "ByLayer"


def start(c):
    empty(c)
    c.ex("style", name="MS_Road", font="arialbd.ttf")
    c.ex("lisp", code='(setvar "clayer" "0") "ok"')


def text(c, x, y, s, h, wf, rot=0.0):
    """Road lettering: bottom centre at (x, y), height h, narrowed by wf."""
    c.ex("lisp", code='(entmake (list (quote (0 . "TEXT")) (quote (8 . "0")) (list 10 %f %f 0.0) '
                      '(list 11 %f %f 0.0) (cons 40 %f) (cons 41 %f) (cons 1 "%s") (cons 50 %f) '
                      '(quote (7 . "MS_Road")) (quote (72 . 1)) (quote (73 . 0)))) "ok"'
         % (x, y, x, y, h, wf, s, rot))


# ------------------------------------------------------------------ arcs
def arc_pts(p1, p2, b, n=10):
    """Points along a polyline arc segment with bulge b (excluding p1)."""
    if abs(b) < 1e-9:
        return [p2]
    th = 4 * math.atan(b)
    (x1, y1), (x2, y2) = p1, p2
    c = math.hypot(x2 - x1, y2 - y1)
    r = c / (2 * math.sin(th / 2))
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    d = r * math.cos(th / 2)                      # centre from the chord's middle
    ux, uy = (x2 - x1) / c, (y2 - y1) / c
    cx, cy = mx - uy * d, my + ux * d
    a1 = math.atan2(y1 - cy, x1 - cx)
    return [(cx + abs(r) * math.cos(a1 + th * k / n), cy + abs(r) * math.sin(a1 + th * k / n))
            for k in range(1, n + 1)]


def flatten(verts, closed):
    pts = [(v["p"]["x"], v["p"]["y"]) for v in verts]
    bl = [v.get("bulge", 0.0) for v in verts]
    out = [pts[0]]
    n = len(pts) if closed else len(pts) - 1
    for i in range(n):
        out += arc_pts(pts[i], pts[(i + 1) % len(pts)], bl[i])
    return out[:-1] if closed else out


def stretch(c, src, fx, fy, wscale=1.0):
    """Redraw an existing lining block scaled by fx across and fy along."""
    c.tool("open", path=os.path.join(OUT, src + ".dwg"))
    ents = c.tool("query_entities", limit=5000)["entities"]
    c.ex("erase", handles=[e["handle"] for e in ents])
    c.ex("lisp", code='(setvar "clayer" "0") "ok"')
    p = Pen(c)
    for e in ents:
        g = e["geometry"]
        if e["type"] == "Hatch":
            for lp in g["loops"]:
                pts = flatten(lp["vertices"], True)
                p.fill([(x * fx, y * fy) for x, y in pts], BY)
        elif e["type"] == "Polyline":
            pts = flatten(g["vertices"], g.get("closed"))
            p.line([(x * fx, y * fy) for x, y in pts], (g.get("const_width") or 0.0) * wscale, BY,
                   closed=g.get("closed", False))
        elif e["type"] == "Line":
            a, b = g["start"], g["end"]
            p.line([(a["x"] * fx, a["y"] * fy), (b["x"] * fx, b["y"] * fy)], 0.0, BY)


# ------------------------------------------------------------------ helpers
def arrow_head(p, tip, ang, hl, hw):
    """A filled arrow head with its tip at tip, pointing at ang."""
    x, y = tip
    bx, by = x - hl * math.cos(ang), y - hl * math.sin(ang)
    nx, ny = -math.sin(ang) * hw / 2, math.cos(ang) * hw / 2
    p.fill([(x, y), (bx + nx, by + ny), (bx - nx, by - ny)], BY)
    return bx, by


def ellipse(cx, cy, rx, ry, n=36):
    return [(cx + rx * math.cos(2 * math.pi * k / n), cy + ry * math.sin(2 * math.pi * k / n)) for k in range(n)]


# ------------------------------------------------------------------ the markings
def turn_arrow(c, st):                          # item 21, diagram 1038.1
    start(c)
    d = 1 if st.startswith("Right") else -1
    L = 3.025 if st.endswith("3m") else 4.45
    k = L / 3.025
    w, hl, hw, th = 0.15 * k, 0.9 * k, 0.6 * k, math.radians(55)
    # an arc turning th from straight ahead; its chord plus the head make L
    R = (L - hl) / (2 * math.sin(th / 2))
    pts = [(0.0, 0.0)]
    for i in range(1, 17):
        a = th * i / 16
        pts.append((d * R * (1 - math.cos(a)), R * math.sin(a)))
    p = Pen(c)
    p.line(pts, w, BY)
    end_ang = math.radians(90) - d * th
    x, y = pts[-1]
    arrow_head(p, (x + hl * math.cos(end_ang), y + hl * math.sin(end_ang)), end_ang, hl, hw)


def cycle_arrow(c, st):                         # item 32, diagram 1059
    start(c)
    L = 1.0 if st.endswith("1m") else 2.0
    w, hl = 0.1 * L, 0.35 * L
    p = Pen(c)
    if st.startswith("Ahead"):
        p.line([(0, 0), (0, L - hl)], w, BY)
        arrow_head(p, (0, L), math.pi / 2, hl, 0.175 * L)
    else:
        d = 1 if st.startswith("Right") else -1
        r = 0.12 * L
        pts = [(0, 0), (0, 0.45 * L)]
        for i in range(1, 9):                     # a quarter turn towards the side, then up again
            a = math.pi / 4 * i / 8
            pts.append((d * r * (1 - math.cos(a)), 0.45 * L + r * math.sin(a)))
        p.line(pts, w, BY)
        ang = math.pi / 2 - d * math.pi / 4
        x, y = pts[-1]
        arrow_head(p, (x + hl * math.cos(ang), y + hl * math.sin(ang)), ang, hl, 0.25 * L)


BIKE = {"1215": (0.75, 1.215), "1780": (1.10, 1.78), "2750": (1.70, 2.75)}


def bike(c, st):                                # item 28, diagram 1057
    start(c)
    W, H = BIKE[st.split()[0]]
    m = -1 if st.endswith("Reversed") else 1
    sx, sy = W, H / 0.64                        # a side-on bicycle 1 wide, 0.64 high, stretched
    p = Pen(c)
    lw = 0.08 * W

    def P(x, y):
        return (m * x * sx, y * sy)
    for cx in (-0.31, 0.31):                    # the wheels (ellipses once stretched)
        pts = ellipse(cx * sx * m, 0.19 * sy, 0.17 * sx, 0.17 * sy)
        p.line(pts + [pts[0]], lw, BY)
    frame = [[(-0.31, 0.19), (-0.02, 0.19), (0.18, 0.43), (-0.08, 0.43), (-0.31, 0.19)],
             [(-0.02, 0.19), (-0.10, 0.50)],                 # seat tube
             [(0.18, 0.43), (0.31, 0.19)],                   # fork
             [(0.18, 0.43), (0.15, 0.56), (0.25, 0.58)],     # stem and handlebar
             [(-0.18, 0.52), (-0.02, 0.52)]]                 # saddle
    for f in frame:
        p.line([P(x, y) for x, y in f], lw, BY)


def word(c, s, h, wf):
    start(c)
    text(c, 0.0, 0.0, s, h, wf)


def slow(c, st):                                # item 15, diagram 1024
    word(c, "SLOW", int(st) / 1000.0, 0.40)


def keep_clear(c, st):                          # item 16, diagram 1026
    start(c)
    h = int(st.split()[0]) / 1000.0
    bars = st.endswith("bars")
    p = Pen(c)
    y = 0.0
    if bars:
        p.line([(-1.275, 0.075), (1.275, 0.075)], 0.15, BY)
        y = 0.75
    text(c, 0, y, "CLEAR", h, 0.40)
    y += h + 0.625 * h
    text(c, 0, y, "KEEP", h, 0.40)
    if bars:
        p.line([(-1.275, y + h + 0.6), (1.275, y + h + 0.6)], 0.15, BY)


def look(c, st):                                # item 18, diagram 1029
    start(c)
    p = Pen(c)
    right = st == "Look right"
    h = 0.28
    text(c, 0, 0, st.upper(), h, 1.0)
    d = 1 if right else -1                      # an arrow beside the words, pointing the way to look
    x0 = d * (0.21 * h * len(st) + 0.80)        # clear of the end of the words
    p.line([(x0, h / 2), (x0 + d * 0.45, h / 2)], 0.06, BY)
    arrow_head(p, (x0 + d * 0.70, h / 2), 0 if right else math.pi, 0.25, 0.24)


def end(c, st):                                 # item 30, diagram 1058
    word(c, "END", int(st) / 1000.0, 0.50)


def cycle_slow(c, st):                          # item 31, diagram 1058.1
    word(c, "SLOW", int(st) / 1000.0, 0.50)


def bus_stop(c, st):                            # Sch 7 Pt 4 item 9, diagram 1025.1
    """BUS STOP or BUS STAND: 1600 letters reading up the page (out from the
    kerb, which runs across the page below), the words 1000 apart with BUS on
    the left, where the tops of the letters face. Insertion point in the middle
    of the legend; colour ByBlock, so the insert gives it the lining colour."""
    start(c)
    h = 1.6
    for x, s in ((-(h + 1.0) / 2, "BUS"), ((h + 1.0) / 2, st.upper())):
        c.ex("lisp", code='(entmake (list (quote (0 . "TEXT")) (quote (8 . "0")) (quote (62 . 0)) '
                          '(list 10 %f 0.0 0.0) (list 11 %f 0.0 0.0) (cons 40 %f) (cons 41 0.36) '
                          '(cons 1 "%s") (cons 50 %f) (quote (7 . "MS_Road")) (quote (72 . 4)) '
                          '(quote (73 . 0)))) "ok"' % (x, x, h, s, math.pi / 2))


SPEEDS = ["10", "15", "20", "30", "40", "50", "60", "70"]


def speed(c, st):                               # Sch 10 Pt 2 item 9, diagram 1065
    """The speed limit roundel on the road: a white elliptical ring 1500 wide,
    4300 long with 1600 numerals or 7500 long with 2800 numerals; the inside
    of the ring is the outside scaled by 0.8 (150 at the sides, 430 or 750 at
    the ends, as drawn in the diagram). The numerals may be varied."""
    start(c)
    num, size = st.split()
    long_ = size == "(7.5m)"
    L, h = (7.5, 2.8) if long_ else (4.3, 1.6)
    wf = 0.21 if long_ else 0.42                  # the numerals about 0.9 m across
    rx, ry, cy = 0.75, L / 2, L / 2
    n = 96
    outer = ellipse(0.0, cy, rx, ry, n) + [(rx, cy)]
    inner = ellipse(0.0, cy, rx * 0.8, ry * 0.8, n) + [(rx * 0.8, cy)]
    Pen(c).fill(outer + inner[::-1], BY)        # a ring: out round, in and back round the hole
    text(c, 0.0, cy - h / 2, num, h, wf)


def hump(c, st):                                # item 33, diagram 1062
    start(c)
    Pen(c).fill([(-0.375, 0), (0.375, 0), (0, 1.85)], BY)


def keep_apart(c, st):                          # item 34, diagram 1064
    start(c)
    d = math.sqrt(3.0 ** 2 - 0.7 ** 2)
    Pen(c).line([(-0.7, 0), (0, d), (0.7, 0)], 0.25, BY)


def stretched(src, fx, fy, w=1.0):
    return lambda c, st: stretch(c, src(st), fx, fy, w)


MARKINGS = [
    ("M9arw", ["Ahead", "Left", "Right", "Ahead + Left", "Ahead + Right"],
     stretched(lambda st: "M6arw-" + st, 1.0, 1.5)),
    ("Mmerg", ["Merge L (9m)", "Merge R (9m)"],
     stretched(lambda st: "Mmerg-" + st.replace("9m", "6m"), 1.5, 1.5, 1.5)),
    ("Mdea", ["Demarcation (R) 16m", "Demarcation (L) 16m"],
     stretched(lambda st: "Mdea-" + st[:-4], 1.0, 2.0)),
    ("Mdea", ["Demarcation (R) 32m", "Demarcation (L) 32m"],
     stretched(lambda st: "Mdea-" + st[:-4], 1.0, 4.0)),
    ("Mturn", ["Left 3m", "Right 3m", "Left 4.5m", "Right 4.5m"], turn_arrow),
    ("Mcyclearw", ["Ahead 1m", "Left 1m", "Right 1m", "Ahead 2m", "Left 2m", "Right 2m"], cycle_arrow),
    ("Mbike", ["1215", "1215 Reversed", "1780", "1780 Reversed", "2750", "2750 Reversed"], bike),
    ("Mslow", ["1600", "2800"], slow),
    ("Mkeepclear", ["1600 with bars", "1600", "2800 with bars", "2800"], keep_clear),
    ("Mlook", ["Look right", "Look left"], look),
    ("Mend", ["705", "1035", "1600"], end),
    ("Mcycleslow", ["705", "1035"], cycle_slow),
    ("Mbusstop", ["Stop", "Stand"], bus_stop),
    ("Mspeed", [v + s for v in SPEEDS for s in (" (4.3m)", " (7.5m)")], speed),
    ("Mhump", None, hump),
    ("Mkeepapart", None, keep_apart),
]


TYPES = {
    "M9arw": ["Ahead", "Left", "Right", "Ahead + Left", "Ahead + Right"],
    "Mmerg": ["Merge L (4.5m)", "Merge L (6m)", "Merge L (9m)", "Merge R (4.5m)", "Merge R (6m)", "Merge R (9m)"],
    "Mdea": ["Demarcation (R)", "Demarcation (L)", "Demarcation (R) 16m", "Demarcation (L) 16m",
             "Demarcation (R) 32m", "Demarcation (L) 32m"],
}
TYPES.update({b: st for b, st, d in MARKINGS if st and b not in TYPES})


def main(only=None):
    c = CC()
    for base, states, draw in MARKINGS:
        if only and base not in only:
            continue
        for st in states or [None]:
            draw(c, st)
            name = "%s-%s" % (base, st) if st else base
            path = os.path.join(OUT, name + ".dwg")
            c.ex("wblock", path=path, name="*", base=[0, 0])
            if st:
                c.tool("render", fit=True, background="white", width=96, height=96,
                       path=os.path.join(PREV, name + ".png"))
            print(path)
    # the full type lists, as in MiniSignals.lsp *ms-states*
    sj = os.path.join(CAD, "Blocks", "states.json")
    data = json.load(open(sj))
    for base, states in TYPES.items():
        data[base] = {"cat": "T_Lines", "states": states}
    json.dump(data, open(sj, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1:] or None)
