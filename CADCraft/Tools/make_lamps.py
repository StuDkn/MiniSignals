"""Build the lamp columns of the Signals tab: the blocks, their pictures in the picker, and the button's icon.

  Lamp Column-<height> <kind>     Post Top, Single Arm, Double Arm, Curved Arm, Heritage and High Mast

Generic shapes at true size, in metres on layer 0, with the middle of the column at (0, 0) and the arm to the north.
ARM is how far out the lantern starts; the 3D drive has the same in TrafficModel/drive.py LAMP_ARM. The pictures are
side views, as the heights all look alike from above. Writes Blocks/T_Furniture/*.dwg, Previews/States/*.png,
Blocks/states.json (the same list is in MiniSignals.lsp *ms-states*) and Icons/MLAMP.png.
Runs headless.   python3 make_lamps.py [blocks] [icons]
"""
import json
import math
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_crossing_blocks import D, BY                                        # noqa: E402
from make_signs import CC, CAD, PREV                                          # noqa: E402
from make_signal_icons import P, ICONS_DIR                                    # noqa: E402

BASE = "Lamp Column"
STATES = ["4m Post Top", "5m Post Top", "6m Post Top", "6m Single Arm", "8m Single Arm", "10m Single Arm", "12m Single Arm",
          "8m Double Arm", "10m Double Arm", "12m Double Arm", "8m Curved Arm", "10m Curved Arm", "5m Heritage", "20m High Mast"]
ARM = {6: 0.75, 8: 1.0, 10: 1.5, 12: 2.0}
LONG, WIDE = 0.65, 0.3                         # a lantern on an arm


def split(st):
    h, kind = st.split("m ", 1)
    return int(h), kind


def radius(h): return 0.25 if h > 15 else 0.11 if h > 8 else 0.085


def block(d, st):
    h, kind = split(st)
    r = radius(h)
    if kind.endswith("Arm"):
        for s in (1, -1) if kind == "Double Arm" else (1,):
            a, b = s * ARM[h], s * (ARM[h] + LONG)
            d.p.fill([(-0.04, 0), (0.04, 0), (0.04, a), (-0.04, a)], BY)
            k = s * 0.1
            d.line((-WIDE / 2 + 0.06, a), (WIDE / 2 - 0.06, a), (WIDE / 2, a + k), (WIDE / 2, b - k), (WIDE / 2 - 0.06, b),
                   (-WIDE / 2 + 0.06, b), (-WIDE / 2, b - k), (-WIDE / 2, a + k), closed=True)
            d.line((0, a), (0, b))
    elif kind == "High Mast":
        d.p.ring(0, 0, 1.0, 0.0, BY)
        for i in range(6):
            a = i * math.pi / 3
            c, s = math.cos(a), math.sin(a)
            d.line(*[(x * c - y * s, x * s + y * c) for x, y in ((1.0, -0.2), (1.55, -0.2), (1.55, 0.2), (1.0, 0.2))], closed=True)
            d.line((r * c, r * s), (c, s))
    elif kind == "Heritage":
        d.line((-0.22, -0.22), (0.22, -0.22), (0.22, 0.22), (-0.22, 0.22), closed=True)
        d.line((-0.22, -0.22), (0.22, 0.22))
        d.line((-0.22, 0.22), (0.22, -0.22))
    else:
        d.p.ring(0, 0, 0.27, 0.0, BY)
    d.p.disc(0, 0, r, BY)


# ---- side views
STEEL, EDGE, GLOW = "#8b96a1", "#4d5761", "#ffd54a"


def side(p, st, x=50, foot=94, k=7.0, w=4.2, word=True, steel=STEEL, edge=EDGE):
    """The column from the side, k hundredths of the picture to a metre; a high mast is cut short."""
    h, kind = split(st)
    top = foot - min(h, 12.2) * k
    p.rect(x - w / 2, top, x + w / 2, foot, fill=steel)
    p.rect(x - w * 0.8, foot - 1.1 * k, x + w * 0.8, foot, fill=edge)
    def lantern(x0, s, y):
        p.poly([(x0, y - 1.6), (x0 + s * 11, y - 2.6), (x0 + s * 12, y + 1.6), (x0, y + 1.6)], fill=edge)
        p.rect(min(x0 + s * 2, x0 + s * 11), y + 1.6, max(x0 + s * 2, x0 + s * 11), y + 4.2, fill=GLOW)
    if kind.endswith("Arm"):
        reach = 8 + ARM[h] * 6
        for s in (1, -1) if kind == "Double Arm" else (1,):
            if kind == "Curved Arm":
                p.line([(x + s * reach * (1 - math.cos(t * math.pi / 20)), top + 2 - 9 * math.sin(t * math.pi / 20)) for t in range(11)], w * 0.7, steel)
                lantern(x + s * reach, s, top - 7)
            else:
                p.line([(x, top + 2), (x + s * reach, top - 2)], w * 0.7, steel)
                lantern(x + s * reach, s, top - 2)
    elif kind == "High Mast":
        p.rect(x - 22, top - 1, x + 22, top + 2, fill=edge)
        for a in (-20, -7, 7, 20):
            p.rect(x + a - 5, top + 2, x + a + 5, top + 6, fill=GLOW, outline=edge, w=1)
        p.poly([(x - 5, 58), (x + 5, 54), (x + 5, 58), (x - 5, 62)], fill="#ffffff")       # cut short
    elif kind == "Heritage":
        p.poly([(x - 5, top + 2), (x + 5, top + 2), (x + 8, top - 9), (x - 8, top - 9)], fill=GLOW, outline=edge, w=1.3)
        p.poly([(x - 10, top - 9), (x + 10, top - 9), (x, top - 16)], fill=edge)
        p.rect(x - 7, top + 6, x + 7, top + 8, fill=edge)
    else:
        p.rect(x - 8, top - 1, x + 8, top + 3, fill=GLOW)
        p.poly([(x - 11, top - 1), (x + 11, top - 1), (x + 7, top - 5), (x - 7, top - 5)], fill=edge)
    if word:
        p.text(20, 85, "%dm" % h, 13, "#1f2329")


def flat(p, size, colour, path):
    bg = Image.new("RGBA", (size, size), colour)
    bg.alpha_composite(p.done(size))
    bg.convert("RGB").save(path)


def blocks():
    c = CC()
    path = os.path.join(CAD, "Blocks", "states.json")
    data = json.load(open(path))
    for st in STATES:
        block(D(c), st)
        name = "%s-%s" % (BASE, st)
        c.ex("wblock", path=os.path.join(CAD, "Blocks", "T_Furniture", name + ".dwg"), name="*", base=[0, 0])
        print(name)
    data[BASE] = {"cat": "T_Furniture", "states": STATES}
    json.dump(data, open(path, "w"), indent=1)


def icons():
    for st in STATES:
        p = P()
        side(p, st, x=42 if split(st)[1] in ("Single Arm", "Curved Arm") else 50, k=6.6)
        flat(p, 96, "#ffffff", os.path.join(PREV, "%s-%s.png" % (BASE, st)))
    p = P()
    side(p, "10m Double Arm", k=7.9, w=7, word=False, steel="#d5dbe1", edge="#2b3036")
    flat(p, 48, "#6b7075", os.path.join(ICONS_DIR, "MLAMP.png"))


if __name__ == "__main__":
    what = sys.argv[1:] or ["blocks", "icons"]
    if "blocks" in what:
        blocks()
    if "icons" in what:
        icons()
