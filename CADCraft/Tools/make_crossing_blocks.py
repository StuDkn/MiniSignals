"""Build the cycle, tram, bus and equestrian signal blocks (Signals tab).

The shapes follow the common drawing symbols in the Traffic Signs Manual
chapter 6, Appendix A.2 (cycle signal to diagram 3000.2, tramcar signal to
diagram 3013, wig wag signal to diagram 3014, equestrian signals to diagrams
4003.2 and 4003.4). The manual has no
symbol for a low level cycle signal (diagram 3000.2A), a green cycle aspect
(3001.4) or a bus signal, so those are ours: marked LL, a cycle cup on a side
arm, and BUS.

Like the other heads they are drawn in metres on layer 0, colour ByLayer,
facing north with the post at (0, 0). Writes CADCraft/Blocks/T_Signals/*.dwg
and the picker thumbnails, and adds the types to Blocks/states.json (the same
lists are in MiniSignals.lsp *ms-states*). Runs headless.

    python3 make_crossing_blocks.py                 # all of them
    python3 make_crossing_blocks.py "Yellow Globe"  # some
"""
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_signs import CC, Pen, CAD, PREV, empty      # noqa: E402

OUT = os.path.join(CAD, "Blocks", "T_Signals")
BY = "ByLayer"
Y0, Y1, HW = 2.9, 4.0, 0.4              # the heads' triangle: base, tip, half width


class D:
    def __init__(self, c):
        empty(c)
        c.ex("lisp", code='(setvar "clayer" "0") "ok"')
        self.c, self.p = c, Pen(c)

    def line(self, *pts, closed=False):
        self.p.line(list(pts), 0.0, BY, closed=closed)

    def cup(self, x, y, r=0.4):
        """The cycle symbol: a half circle standing on (x, y), open forwards."""
        self.p.line([(x - r, y + r), (x + r, y + r)], 0.0, BY, bulges=[1, 0])

    def text(self, x, y, s, h):
        self.p.text(x, y, s, h, BY)

    def visor(self):
        for m in (1, -1):
            self.line((m * 0.6128, Y0), (m * 0.2128, Y1))


def vehicle(d, sec):
    d.line((0, 0), (0, Y0))
    d.p.fill([(HW, Y0), (-HW, Y0), (0, Y1)], BY)
    if sec:
        d.visor()


def cycle(d, sec):
    vehicle(d, sec)
    d.cup(0, Y1)


def cycle_filter(d, sec):
    vehicle(d, sec)
    d.line((0, 1.9), (1.0, 1.9), (1.0, 2.15))
    d.cup(1.0, 2.15, 0.35)


def tram(d, sec):
    d.line((0, 0), (0, Y0))
    m = (Y0 + Y1) / 2
    d.p.fill([(0, Y0), (HW, m), (0, Y1), (-HW, m)], BY)
    if sec:
        d.visor()


def bus(d, sec):
    vehicle(d, sec)
    d.text(0, Y1 + 0.45, "BUS", 0.5)


def low_level(d):
    """Half-size cycle head on a short stem, marked LL."""
    d.line((0, 0), (0, 1.1))
    d.p.fill([(0.25, 1.1), (-0.25, 1.1), (0, 1.75)], BY)
    d.cup(0, 1.75, 0.25)
    d.text(0.75, 1.45, "LL", 0.4)


def eq_head(d, y):
    """Open triangle with its base at y, and the E standing on its tip."""
    d.line((-0.5, y), (0.5, y), (0, y + 0.8), closed=True)
    e = y + 0.8
    d.line((-0.4, e + 0.6), (-0.4, e), (0.4, e), (0.4, e + 0.6))
    d.line((0, e), (0, e + 0.5))


def eq_far(d):
    d.line((0, 0), (0, 3.0))
    eq_head(d, 3.0)


def eq_near(d, pbu):
    y = 1.06
    d.line((0, 0), (0, y))
    if pbu:                                     # the push button symbol, as in Mped-Near Side + PBU
        d.line((-0.7, 0.24), (0.7, 0.24))
        d.p.fill([(-0.5763, 0.8163), (0.5763, 0.8163), (0, 0.24)], BY)
    eq_head(d, y)


def wig_wag(d):
    """The stem branching to three open arrowheads, one for each lamp."""
    y, w = 1.3, 1.55
    d.line((0, 0), (0, y))
    d.line((-w, Y1), (-w, y), (w, y), (w, Y1))
    d.line((0, y), (0, Y1))
    for x in (-w, 0, w):
        d.p.line([(x - 0.6, Y1 - 1.05), (x, Y1), (x + 0.6, Y1 - 1.05)], 0.1, BY)


def globe(d):
    """Yellow globe of a zebra crossing (diagram 4007) in plan: a 300 mm globe in a ring."""
    d.p.disc(0, 0, 0.15, BY)
    d.p.ring(0, 0, 0.3, 0.0, BY)


def wide_low(d):
    """The Wide Base pole (a half filled pole in a ring) with the door of its low
    level access as a solid tab on the ring, at the front (north)."""
    r, i = 0.24, 0.2146
    d.p.ring(0, 0, (r + i) / 2, r - i, BY)
    d.p.fill([(0, -i), (0, i)], BY, bulges=[1, 0])
    d.p.ring(0, 0, 0.4, 0.0, BY)
    d.p.fill([(-0.17, 0.36), (0.17, 0.36), (0.17, 0.54), (-0.17, 0.54)], BY)


HEADS = [("F Green", None), ("Cycle", cycle), ("Cycle Filter", cycle_filter), ("Tram", tram), ("Bus", bus)]
BLOCKS = []
for base, pre, sec in (("Mpri", "P- ", False), ("Msec", "S- ", True)):
    for st, fn in HEADS:
        if fn:
            BLOCKS.append((base, pre + st, lambda d, fn=fn, sec=sec: fn(d, sec)))
BLOCKS += [("Mped", "Far sided Equestrian", eq_far),
           ("Mped", "Near Side Equestrian", lambda d: eq_near(d, False)),
           ("Mped", "Near Side Equestrian + PBU", lambda d: eq_near(d, True)),
           ("Mllcs", None, low_level), ("Mwigwag", None, wig_wag), ("Yellow Globe", None, globe),
           ("Mpole", "Wide Base + Low Level Access", wide_low)]
FOLDER = {"Yellow Globe": "T_Furniture"}            # the rest are in T_Signals


def main(only=None):
    c = CC()
    sj = os.path.join(CAD, "Blocks", "states.json")
    data = json.load(open(sj))
    for base, st, draw in BLOCKS:
        if only and base not in only:
            continue
        draw(D(c))
        name = "%s-%s" % (base, st) if st else base
        path = os.path.join(os.path.dirname(OUT), FOLDER.get(base, "T_Signals"), name + ".dwg")
        c.ex("wblock", path=path, name="*", base=[0, 0])
        if st:
            c.tool("render", fit=True, background="white", width=96, height=96,
                   path=os.path.join(PREV, name + ".png"))
            if st not in data[base]["states"]:
                data[base]["states"].append(st)
        print(path)
    json.dump(data, open(sj, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1:])
