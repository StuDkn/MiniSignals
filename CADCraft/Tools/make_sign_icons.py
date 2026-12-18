"""Icons for the Sign Builder tab, drawn from SignBuilder's own layouts.

    python3 make_sign_icons.py

Writes Icons/MSSIGN*.png: 48 px on the grey road square of the other icons.
The letters are drawn as white or black bars, as real letters would be too
small to read.
"""
import os, sys
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import SignBuilder as SB  # noqa: E402

ICONS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Icons")
ROAD = (107, 112, 117)
N = 8 * 48                                   # drawn 8 times over, then shrunk

FLAG = {"type": "flag", "back": "primary", "x": 100, "round": False,
        "sections": [{"rows": [{"name": "Bbbbbb", "dist": "12"}, {"name": "Tttt", "dist": "8"}]}]}
STACK = {"type": "stack", "back": "primary", "x": 100, "round": False,
         "sections": [{"arrow": "Ahead", "rows": [{"name": "Bbbbbbb"}]},
                      {"arrow": "Left", "rows": [{"name": "Llllll"}]},
                      {"arrow": "Right", "rows": [{"name": "Rrrrrr"}]}]}
LANE = {"type": "lane", "back": "primary", "x": 100, "round": False,
        "sections": [{"arrow": "Ahead", "lanes": 2, "rows": [{"name": "Aaaa"}]},
                     {"arrow": "Right", "lanes": 1, "rows": [{"name": "Rrrr"}]}]}
MAP = {"type": "map", "back": "primary", "x": 100, "round": False, "junction_type": "roundabout",
       "sections": [{"rows": [{"name": "Aaaaaa"}]}, {"rows": [{"name": "Llllll"}]},
                    {"rows": [{"name": "Rrrrrr"}]}]}
GANTRY = {"type": "gantry", "gantry": "drop", "back": "primary", "x": 250, "lanes": 1, "round": False,
          "sections": [{"rows": [{"name": "Llllll"}, {"route": "A46", "below": True}]}]}
DIVERSION = {"type": "diversion", "x": 100, "round": False,
             "sections": [{"arrow": "Left", "rows": [{"symbol": "div_tri_s"}]}]}
CONFIRM = {"type": "confirm", "back": "primary", "x": 100, "round": False, "header": "A38",
           "sections": [{"rows": [{"name": "Wwwwww", "dist": "4"}, {"name": "Eeeeee", "dist": "29"},
                                  {"name": "Tttttt", "dist": "52"}]}]}


def draw_sign(dr, sign, box):
    """Draw sign into box (x0, y0, x1, y1) of the image."""
    d, W, H, _ = SB.layout(sign)
    x0, y0, x1, y1 = box
    k = min((x1 - x0) / W, (y1 - y0) / H)
    ox, oy = (x0 + x1 - W * k) / 2, (y0 + y1 + H * k) / 2
    for col, pts in d.fills:
        dr.polygon([(ox + x * k, oy - y * k) for x, y in SB.expand(pts, 3)], fill=SB.RGB[col])
    # each run of characters on a line becomes one rounded bar
    lines = {}
    for ch, cx, by, f, col, *sc in d.chars:
        lines.setdefault((round(by, 3), col), []).append(cx)
    for (by, col), xs in lines.items():
        xs.sort()
        runs, cur = [], [xs[0]]
        for x in xs[1:]:
            if x - cur[-1] > 7.5:
                runs.append(cur)
                cur = [x]
            else:
                cur.append(x)
        runs.append(cur)
        for r in runs:
            dr.rounded_rectangle([ox + (r[0] - 2.3) * k, oy - (by + 4.6) * k, ox + (r[-1] + 2.3) * k,
                                  oy - (by + 0.4) * k], radius=1.2 * k, fill=SB.RGB[col])


def pencil(dr):
    """A yellow pencil across the lower right, for the Sign Builder button."""
    u = N / 48.0
    body = [(20, 44), (17, 41), (39, 19), (42, 22)]
    dr.polygon([(x * u, y * u) for x, y in body], fill=(255, 200, 40), outline=(60, 60, 60))
    dr.polygon([(x * u, y * u) for x, y in [(20, 44), (17, 41), (14, 47)]], fill=(235, 205, 160))
    dr.polygon([(x * u, y * u) for x, y in [(15.4, 45), (14.6, 44.2), (14, 47)]], fill=(40, 40, 40))
    dr.polygon([(x * u, y * u) for x, y in [(39, 19), (42, 22), (44, 20), (41, 17)]], fill=(230, 120, 140))


def icon(name, signs, extra=None):
    im = Image.new("RGB", (N, N), ROAD)
    dr = ImageDraw.Draw(im)
    for sign, box in signs:
        draw_sign(dr, sign, [v * N for v in box])
    if extra:
        extra(dr)
    im = im.resize((48, 48), Image.LANCZOS)
    tile = Image.new("RGB", (48, 48), (255, 255, 255))
    tile.paste(im.crop((1, 1, 47, 47)), (1, 1))
    tile.save(os.path.join(ICONS, name + ".png"))


if __name__ == "__main__":
    m = 0.06
    icon("MSSIGNBUILDER", [(FLAG, (m, 0.12, 0.86, 0.62))], pencil)
    icon("MSSIGNFLAG", [(FLAG, (m, m, 1 - m, 1 - m))])
    icon("MSSIGNSTACK", [(STACK, (m, m, 1 - m, 1 - m))])
    icon("MSSIGNLANE", [(LANE, (m, m, 1 - m, 1 - m))])
    icon("MSSIGNMAP", [(MAP, (m, m, 1 - m, 1 - m))])
    icon("MSSIGNCONFIRM", [(CONFIRM, (m, m, 1 - m, 1 - m))])
    icon("MSSIGNGANTRY", [(GANTRY, (m, m, 1 - m, 1 - m))])
    icon("MSSIGNDIVERSION", [(DIVERSION, (m, m, 1 - m, 1 - m))])
    # saved signs: a pile of three
    icon("MSSIGNSAVED", [(CONFIRM, (0.30, 0.06, 0.94, 0.52)), (STACK, (0.06, 0.26, 0.62, 0.76)),
                         (FLAG, (0.20, 0.58, 0.96, 0.94))])
    print("written to", ICONS)
