"""Build the Urban 64 tab's two blocks and its icons.

  Mpole-Urban 64 Block        a yellow concrete block, 1 m x 1 m, with a pole 7 m high in its middle
  Mcont-Urban 64 Controller   the controller's cabinet, 0.8 m x 0.45 m, with its door open at the front (north)

They are kinds of pole and controller, so that heads, numbers, schedules and the 3D drive treat them as such. Drawn in
metres on layer 0, the pole or the middle of the cabinet's back at (0, 0). Writes the blocks, the picker thumbnails, Blocks/states.json (the same lists
are in MiniSignals.lsp *ms-states*) and Icons/U64*.png. Runs headless.   python3 make_urban64.py [blocks] [icons]
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_crossing_blocks import D, OUT, BY                                   # noqa: E402
from make_signs import CC, CAD, PREV                                          # noqa: E402
from make_signal_icons import (P, ICONS_DIR, POLE, POLED, INK, CAB, badge, head)         # noqa: E402

CONCRETE, EDGE = "255,204,0", "110,85,0"
POWER, DATA = "#ff8c1a", "#2f8cff"               # the cables' colours, as on the drawing and in the 3D drive
YEL, YELS, YELD = "#ffcc00", "#e0ac00", "#8a6d00"


def block(d):
    d.p.rect(-0.5, -0.5, 0.5, 0.5, CONCRETE)
    d.p.line([(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)], 0.0, EDGE, closed=True)
    for x, y in ((1, 1), (-1, 1), (-1, -1), (1, -1)):                          # the edges of its sloping top
        d.p.line([(0.5 * x, 0.5 * y), (0.13 * x, 0.13 * y)], 0.0, EDGE)
    d.p.disc(0, 0, 0.13, BY)


def controller(d):
    """A cabinet drawn like the other controllers: filled, with its door standing open at the front (north) and its swing."""
    d.p.fill([(-0.4, 0), (0.4, 0), (0.4, 0.45), (-0.4, 0.45)], BY)
    d.line((-0.4, 0), (0.4, 0), (0.4, 0.45), (-0.4, 0.45), closed=True)
    a, n = math.radians(60), 16
    d.line((-0.4, 0.45), (-0.4 + 0.8 * math.cos(a), 0.45 + 0.8 * math.sin(a)))
    d.line(*[(-0.4 + 0.8 * math.cos(a * k / n), 0.45 + 0.8 * math.sin(a * k / n)) for k in range(n + 1)])


def blocks():
    c = CC()
    path = os.path.join(CAD, "Blocks", "states.json")
    data = json.load(open(path))
    for base, st, draw in (("Mpole", "Urban 64 Block", block), ("Mcont", "Urban 64 Controller", controller)):
        draw(D(c))
        name = "%s-%s" % (base, st)
        c.ex("wblock", path=os.path.join(OUT, name + ".dwg"), name="*", base=[0, 0])
        c.tool("render", fit=True, background="white", width=96, height=96, path=os.path.join(PREV, name + ".png"))
        if st not in data[base]["states"]:
            data[base]["states"].append(st)
        print(name)
    json.dump(data, open(path, "w"), indent=1)


# ---- icons, on the grey road square of the others
def base(p, x, y, w):
    """A block seen from the front: its top edge's middle at (x, y)."""
    h = w / 2
    p.poly([(x - h, y + h * .55), (x - h * .22, y), (x + h * .22, y), (x + h, y + h * .55)], fill=YEL, outline=YELD, w=1.5)
    p.rect(x - h, y + h * .55, x + h, y + h * 1.15, fill=YELS, outline=YELD, w=1.5)


def mast(p, x, top, y, w=5): p.rect(x - w / 2, top, x + w / 2, y, fill="#d5dbe1", outline=POLED, w=1)


def sag(p, a, b, drop, colour, w=5):
    p.line([(a[0] + (b[0] - a[0]) * t / 20, a[1] + (b[1] - a[1]) * t / 20 + drop * 4 * t / 20 * (1 - t / 20)) for t in range(21)], w, colour)


def i_pole(p): mast(p, 50, 5, 66, 7); base(p, 50, 64, 56)
def i_pri(p, s="P", c="#1e63c6"): mast(p, 42, 4, 74); base(p, 42, 72, 40); head(p, 42, 14, w=17); badge(p, s, c)
def i_sec(p): i_pri(p, "S", "#6a4fb3")


def i_cont(p):
    p.rect(12, 14, 62, 88, fill="#4b5054", outline=INK, w=2)                   # inside, with its racks
    for y in (24, 42, 60):
        p.rect(19, y, 55, y + 11, fill="#c9d2da", outline="#8d979f", w=1)
        p.circ(26, y + 5.5, 2.2, fill="#2fbf5b")
    p.poly([(62, 14), (90, 5), (90, 97), (62, 88)], fill=CAB, outline=INK, w=2)    # the door, open
    p.circ(84, 52, 3, fill="#e9edf1")


def pair(p):
    for x in (17, 83):
        mast(p, x, 10, 78)
        base(p, x, 77, 30)


def i_link(p): pair(p); sag(p, (17, 12), (83, 12), 13, POWER); sag(p, (17, 24), (83, 24), 13, DATA)


def i_one(colour, mark):
    def draw(p):
        pair(p); sag(p, (17, 12), (83, 12), 13, colour, 6)
        p.circ(50, 58, 18, fill="#ffffff", outline=colour, w=5)
        if mark == "power":
            p.poly([(53, 45), (41, 61), (49, 61), (46, 72), (59, 55), (51, 55)], fill=colour)
        else:
            p.text(50, 58, "01", 19, colour)
    return draw


def i_all(p):
    at = [(50, 14), (87, 34), (76, 80), (24, 80), (13, 34)]
    for (a, b), c in zip(zip(at, at[1:]), (POWER, DATA, POWER, DATA)):
        d = math.hypot(b[0] - a[0], b[1] - a[1]); n = (-(b[1] - a[1]) / d * 3.4, (b[0] - a[0]) / d * 3.4)
        for s, col in ((1, POWER), (-1, DATA)):
            p.line([(a[0] + n[0] * s, a[1] + n[1] * s), (b[0] + n[0] * s, b[1] + n[1] * s)], 4, col)
    for x, y in at:
        p.rect(x - 9, y - 9, x + 9, y + 9, fill=YEL, outline=YELD, w=2)
        p.circ(x, y, 3.4, fill="#59636e")


URBAN = {"U64POLE": i_pole, "U64PRI": i_pri, "U64SEC": i_sec, "U64CONT": i_cont, "U64LINKALL": i_all, "U64LINK": i_link,
         "U64POWER": i_one(POWER, "power"), "U64DATA": i_one(DATA, "data")}


def icons():
    from PIL import Image
    for name, fn in URBAN.items():
        p = P()
        fn(p)
        bg = Image.new("RGBA", (48, 48), "#6b7075")
        bg.alpha_composite(p.done(48))
        bg.convert("RGB").save(os.path.join(ICONS_DIR, name + ".png"))
    # the tables' buttons: the usual picture, smaller, with a block and pole
    for name in ("SCHEDULE", "PHASETABLE", "QUANTITIES"):
        bg = Image.new("RGBA", (384, 384), "#6b7075")
        pic = Image.open(os.path.join(ICONS_DIR, "MS" + name + ".png")).convert("RGBA")
        bg.paste(pic.crop((1, 1, 47, 47)).resize((300, 300), Image.LANCZOS), (6, 6))
        p = P()
        mast(p, 78, 28, 78, 8)
        base(p, 78, 72, 40)
        bg.alpha_composite(p.done(384))
        bg.resize((48, 48), Image.LANCZOS).convert("RGB").save(os.path.join(ICONS_DIR, "U64" + name + ".png"))


if __name__ == "__main__":
    what = sys.argv[1:] or ["blocks", "icons"]
    if "blocks" in what:
        blocks()
    if "icons" in what:
        icons()
