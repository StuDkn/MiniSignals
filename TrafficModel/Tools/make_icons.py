"""Draws the button pictures into Icons/ (needs Pillow; only needed when a picture changes)."""
import math, os
from PIL import Image, ImageDraw, ImageFont
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Icons")
N, K = 48, 8
ROAD, EXIT, W, Y, B, G = "#8b929c", "#7f9a88", "#ffffff", "#ffd600", "#4696f0", "#3cbe50"
T, O, R, V, D, LIT = "#28b4b4", "#f0821e", "#e5503c", "#9b78dc", "#15181c", "#ffe98a"


class Pic:
    def __init__(self, size=N):
        self.n = size
        self.im = Image.new("RGBA", (size * K, size * K), (0, 0, 0, 0)); self.d = ImageDraw.Draw(self.im)
    def s(self, pts): return [(x * K, y * K) for x, y in pts]
    def poly(self, pts, col, line=None): self.d.polygon(self.s(pts), fill=col); line and self.line(pts + pts[:1], line, 1)
    def rect(self, a, b, c, e, col, line=None): self.poly([(a, b), (c, b), (c, e), (a, e)], col, line)
    def line(self, pts, col, w=2):
        self.d.line(self.s(pts), fill=col, width=int(w * K), joint="curve")
        for x, y in (pts[0], pts[-1]): self.dot(x, y, w / 2, col)
    def dot(self, x, y, r, col, line=None):
        self.d.ellipse([(x - r) * K, (y - r) * K, (x + r) * K, (y + r) * K], fill=col, outline=line, width=K)
    def dash(self, pts, col, w=2, on=3, off=4):
        L = [math.dist(a, b) for a, b in zip(pts, pts[1:])]; tot = sum(L); s = 0
        def at(s):
            for (a, b), l in zip(zip(pts, pts[1:]), L):
                if s <= l: return (a[0] + (b[0] - a[0]) * s / l, a[1] + (b[1] - a[1]) * s / l)
                s -= l
            return pts[-1]
        while s < tot: self.line([at(s), at(min(s + on, tot))], col, w); s += on + off
    def head(self, x, y, a, col, r=5):
        self.poly([(x + r * math.cos(math.radians(a + t)), y - r * math.sin(math.radians(a + t))) for t in (0, 140, 220)], col)
    def curve(self, p, c, q, n=24):
        return [tuple((1 - t) ** 2 * p[i] + 2 * t * (1 - t) * c[i] + t * t * q[i] for i in (0, 1)) for t in [k / n for k in range(n + 1)]]
    def text(self, x, y, s, h, col):
        f = None
        for p in ("DejaVuSans-Bold.ttf", "arialbd.ttf"):
            try: f = ImageFont.truetype(p, int(h * K)); break
            except OSError: pass
        self.d.text((x * K, y * K), s, font=f, fill=col, anchor="mm")
    def plus(self, x=39, y=39): self.dot(x, y, 7.5, G, D); self.line([(x - 4, y), (x + 4, y)], W, 2.4); self.line([(x, y - 4), (x, y + 4)], W, 2.4)
    def cross(self, x=39, y=39): self.dot(x, y, 7.5, R, D); self.line([(x - 3, y - 3), (x + 3, y + 3)], W, 2.4); self.line([(x - 3, y + 3), (x + 3, y - 3)], W, 2.4)
    def cursor(self, x, y): self.poly([(x, y), (x, y + 17), (x + 4, y + 13), (x + 7, y + 19), (x + 10, y + 17), (x + 7, y + 11.5), (x + 12, y + 11)], W, D)
    def save(self, name): self.im.resize((self.n, self.n), Image.LANCZOS).save(os.path.join(OUT, name + ".png"))


def icon(name):
    def deco(f):
        p = Pic(); f(p); p.save(name)
    return deco

def lanes(p, x0, n, w=9, top=14, bot=46, col=ROAD, lit=None):
    for i in range(n):
        p.rect(x0 + i * w, top, x0 + (i + 1) * w, bot, LIT if i == lit else col)
    for i in range(1, n): p.dash([(x0 + i * w, bot - 1), (x0 + i * w, top + 3)], D if lit in (i, i - 1) else W, 1, 3, 4)

@icon("select")
def _(p): lanes(p, 8, 2, 11, 8, 44, lit=0); p.cursor(24, 20)
@icon("trace")
def _(p):
    lanes(p, 6, 3, 12, 14, 46); p.rect(6, 13, 42, 15.5, W)
    for x in (6, 18, 30, 42): p.line([(x - 3, 5), (x + 3, 11)], O, 2); p.line([(x - 3, 11), (x + 3, 5)], O, 2)
@icon("entry")
def _(p): lanes(p, 8, 2, 11, 14, 46); p.rect(8, 12.5, 30, 15.5, W); p.dot(13.5, 6, 4.5, Y); p.dot(24.5, 6, 4.5, Y); p.line([(19, 40), (19, 28)], T, 3); p.head(19, 24, 90, T, 7); p.plus()
@icon("exit")
def _(p): lanes(p, 12, 1, 15, 14, 46, EXIT); p.line([(19.5, 18), (19.5, 32)], T, 3); p.head(19.5, 36, 270, T, 7); p.dot(19.5, 6, 4.5, G); p.plus()
@icon("join")
def _(p):
    lanes(p, 5, 2, 10, 24, 46, "#7f95b4"); lanes(p, 24, 2, 10, 2, 16)
    for x in (10, 20): p.line(p.curve((x, 40), (x, 20), (x + 19, 16)), T, 2.6); p.head(x + 19, 11, 90, T, 6)
@icon("both")
def _(p):
    lanes(p, 4, 1, 12, 12, 46); p.rect(4, 11, 16, 13.5, W); lanes(p, 20, 1, 12, 12, 46, EXIT)
    p.line([(10, 40), (10, 24)], T, 3); p.head(10, 20, 90, T, 6); p.line([(26, 16), (26, 34)], T, 3); p.head(26, 38, 270, T, 6); p.plus()
@icon("lane_left")
def _(p): lanes(p, 14, 2, 10, 8, 44, lit=0); p.line([(12, 26), (6, 26)], G, 3); p.head(4.5, 26, 180, G, 5); p.plus()
@icon("lane_right")
def _(p): lanes(p, 8, 2, 10, 8, 44, lit=1); p.line([(30, 22), (37, 22)], G, 3); p.head(39, 22, 0, G, 5); p.plus()
@icon("short_left")
def _(p): p.rect(20, 6, 31, 46, ROAD); p.poly([(9, 6), (20, 6), (20, 38), (9, 26)], LIT); p.dash([(20, 9), (20, 34)], D, 1); p.rect(9, 5, 31, 7.5, W); p.plus()
@icon("short_right")
def _(p): p.rect(8, 6, 19, 46, ROAD); p.poly([(19, 6), (30, 6), (30, 26), (19, 38)], LIT); p.dash([(19, 9), (19, 34)], D, 1); p.rect(8, 5, 30, 7.5, W); p.plus()
@icon("connect")
def _(p):
    p.rect(4, 30, 15, 46, ROAD); p.rect(4, 28.5, 15, 31, W); p.rect(32, 5, 46, 16, EXIT)
    p.line(p.curve((9.5, 26), (9.5, 10.5), (29, 10.5)), T, 3.2); p.head(31, 10.5, 0, T, 7); p.dot(9.5, 24, 4.5, Y)
@icon("giveway")
def _(p):
    p.line([(24, 3), (24, 38)], T, 3); p.head(24, 42, 270, T, 6); p.dash(p.curve((4, 26), (22, 26), (44, 10)), O, 3, 4, 5)
    p.poly([(28, 24), (46, 24), (37, 40)], W, None); p.line([(28, 24), (46, 24), (37, 40), (28, 24)], R, 2.4)
@icon("priority")
def _(p):
    p.rect(0, 8, 48, 24, ROAD); p.rect(16, 24, 32, 48, ROAD); p.line([(3, 16), (42, 16)], T, 3.4); p.head(45, 16, 0, T, 7); p.dash([(16, 26), (32, 26)], W, 2.6, 3.4, 2.4)
    p.poly([(32, 31), (47, 31), (39.5, 45)], W, None); p.line([(32, 31), (47, 31), (39.5, 45), (32, 31)], R, 2.2)
@icon("main_road")
def _(p):
    p.rect(0, 14, 48, 34, ROAD); p.line([(3, 24), (40, 24)], T, 4.5); p.head(45, 24, 0, T, 9)
@icon("weave")
def _(p):
    for y in (12, 34): p.line([(4, y), (40, y)], T, 2.6); p.head(43, y, 0, T, 5.5)
    p.dash([(6, 13), (40, 32)], V, 2.6, 1.5, 4.5); p.dash([(6, 33), (40, 14)], V, 2.6, 1.5, 4.5)
@icon("zone")
def _(p): p.poly([(20, 4), (37, 33), (3, 33)], W); p.line([(20, 4), (37, 33), (3, 33), (20, 4)], V, 3); p.text(20, 24, "A", 15, D); p.plus()
@icon("ped")
def _(p):
    p.rect(2, 14, 46, 38, ROAD)
    for x in range(5, 46, 5): p.rect(x - 1, 17, x + 1, 19, W); p.rect(x - 1, 33, x + 1, 35, W)
    p.dot(22, 9, 4, G); p.line([(22, 14), (22, 25)], G, 5); p.line([(22, 25), (17, 34)], G, 3); p.line([(22, 25), (28, 33)], G, 3); p.line([(22, 16), (29, 22)], G, 2.6); p.line([(22, 16), (15, 22)], G, 2.6); p.plus()
@icon("junction")
def _(p):
    p.rect(17, 2, 31, 46, ROAD); p.rect(2, 17, 46, 31, ROAD); p.rect(18.5, 9, 29.5, 39, D, W)
    for y, c in ((14.5, R), (24, "#ffaa00"), (33.5, G)): p.dot(24, y, 3.8, c)
    p.plus()
@icon("delete")
def _(p):
    p.rect(12, 15, 36, 44, R); p.rect(9, 10, 39, 14, R); p.rect(19, 6, 29, 10, R)
    for x in (18, 24, 30): p.line([(x, 20), (x, 39)], W, 2)
def arc_arrow(p, a0, a1, col, r=15, w=4.5, head=1):
    pts = [(24 + r * math.cos(math.radians(a)), 24 - r * math.sin(math.radians(a))) for a in range(a0, a1, 5 if a1 > a0 else -5)]
    p.line(pts, col, w); x, y = pts[-1]; p.head(x, y, a1 + (90 if a1 > a0 else -90), col, 8.5)
@icon("roundabout")
def _(p):
    p.dot(24, 24, 19, ROAD); p.dot(24, 24, 7, EXIT)
    for a in (100, 220, 340): arc_arrow(p, a, a - 80, T, 13, 3)
    p.poly([(31, 31), (47, 31), (39, 45)], W, None); p.line([(31, 31), (47, 31), (39, 45), (31, 31)], R, 2.2)
@icon("undo")
def _(p): arc_arrow(p, -20, 185, B)
@icon("redo")
def _(p): arc_arrow(p, 200, -5, B)
@icon("refresh")
def _(p): arc_arrow(p, 165, 35, T, 15, 4); arc_arrow(p, -15, -145, T, 15, 4)
@icon("refresh_on")
def _(p): p.rect(1, 1, 47, 47, "#ffb300"); arc_arrow(p, 165, 35, D, 15, 4.5); arc_arrow(p, -15, -145, D, 15, 4.5)
@icon("check")
def _(p):
    p.rect(6, 4, 34, 44, W, D)
    for y in (13, 23, 33): p.line([(17, y), (29, y)], "#9aa0a8", 2.2)
    for y, c in ((13, G), (23, G), (33, R)): p.dot(11.5, y, 2.6, c)
    p.dot(35, 32, 10, G, D); p.line([(30, 32), (34, 36.5), (40.5, 27.5)], W, 3)
@icon("buildings")
def _(p):
    p.poly([(4, 21), (13, 11), (22, 21)], R, D); p.rect(5, 21, 21, 44, "#c08a5a", D); p.rect(24, 5, 41, 44, "#9aa3af", D)
    for x in (27, 34):
        for y in (9, 17, 25, 33): p.rect(x, y, x + 4, y + 5, LIT)
    p.rect(8, 25, 12, 30, LIT); p.rect(14, 25, 18, 30, LIT); p.rect(11, 35, 15, 44, D); p.line([(2, 45), (46, 45)], G, 2.4)
@icon("find")
def _(p): p.dot(20, 19, 14, D); p.dot(20, 19, 11, "#bfe0ff"); p.line([(30, 30), (42, 42)], W, 5.5); p.poly([(13, 20), (20, 13), (27, 20)], R); p.rect(15, 20, 25, 26, "#c08a5a")
@icon("fit")
def _(p):
    p.rect(15, 15, 33, 33, ROAD); p.rect(22, 15, 26, 33, W)
    for x, y, a, b in ((4, 4, 1, 1), (44, 4, -1, 1), (4, 44, 1, -1), (44, 44, -1, -1)): p.line([(x, y + 10 * b), (x, y), (x + 10 * a, y)], T, 3.2)
@icon("save_model")
def _(p): p.poly([(5, 5), (37, 5), (43, 11), (43, 43), (5, 43)], B, D); p.rect(13, 5, 33, 17, W); p.rect(26, 7, 30, 15, B); p.rect(11, 24, 37, 43, W); lanes(p, 17, 2, 7, 27, 43)
@icon("measure")
def _(p):
    p.poly([(4, 32), (32, 4), (44, 16), (16, 44)], LIT, D)
    for i in range(1, 7): x, y = 4 + 28 * i / 7, 32 - 28 * i / 7; k = 6 if i % 2 else 4; p.line([(x, y), (x + k, y + k)], D, 1.6)
@icon("target")
def _(p): p.dot(24, 24, 17, R); p.dot(24, 24, 12.5, W); p.dot(24, 24, 8, R); p.dot(24, 24, 3.5, W)
@icon("sig")
def _(p):
    p.rect(14, 2, 34, 46, D, W)
    for y, c in ((10, R), (24, "#ffaa00"), (38, G)): p.dot(24, y, 5.8, c)
@icon("nosig")
def _(p):
    p.rect(14, 2, 34, 46, "#5c6068", "#9aa0a8")
    for y in (10, 24, 38): p.dot(24, y, 5.8, "#7a7f88")
    p.line([(6, 42), (42, 6)], R, 4)
@icon("long")
def _(p): p.rect(10, 3, 23, 46, ROAD); p.rect(25, 3, 38, 46, LIT); p.rect(10, 3, 38, 6, W)
@icon("short")
def _(p): p.rect(10, 3, 23, 46, ROAD); p.poly([(25, 3), (38, 3), (38, 22), (25, 36)], LIT); p.rect(10, 3, 38, 6, W)
@icon("nearside")
def _(p): p.rect(14, 2, 34, 46, ROAD); p.rect(10, 2, 14, 46, "#c9ced6"); p.dot(6, 14, 3, G); p.line([(6, 18), (6, 28)], G, 4); p.line([(6, 28), (4, 36)], G, 2.4); p.line([(6, 28), (9, 36)], G, 2.4); p.dash([(34, 4), (34, 45)], W, 1.6)
@icon("sat_calc")
def _(p):
    p.rect(8, 3, 40, 45, "#59616e", D); p.rect(12, 7, 36, 16, "#bfe8c8")
    for y in (22, 30, 38):
        for x in (15, 24, 33): p.rect(x - 3, y - 2.6, x + 3, y + 2.6, O if x == 33 else W)
@icon("sat_typed")
def _(p): p.rect(4, 14, 44, 36, W, B); p.text(20, 25, "19", 15, D); p.line([(34, 18), (34, 32)], B, 2)
@icon("sat_inf")
def _(p): p.line([(24 + 17 * math.cos(t) / (1 + math.sin(t) ** 2), 24 + 24 * math.sin(t) * math.cos(t) / (1 + math.sin(t) ** 2)) for t in [k * math.pi / 30 for k in range(61)]], G, 4.5)
@icon("reverse")
def _(p): p.rect(6, 3, 42, 45, ROAD); p.line([(16, 40), (16, 14)], W, 4); p.head(16, 9, 90, W, 8); p.line([(32, 8), (32, 34)], W, 4); p.head(32, 39, 270, W, 8)
@icon("flow")
def _(p):
    for y, c in ((9, R), (24, B), (39, G)): p.rect(6, y - 4, 24, y + 4, c); p.rect(10, y - 7, 20, y - 3, c); p.dot(11, y + 4, 2.4, D); p.dot(20, y + 4, 2.4, D); p.head(38, y, 0, W, 7); p.line([(29, y), (35, y)], W, 2.6)
@icon("finish")
def _(p): p.dot(24, 24, 19, G); p.line([(14, 25), (21, 33), (35, 16)], W, 5)
@icon("stop")
def _(p): p.poly([(24 + 20 * math.cos(math.radians(22.5 + 45 * k)), 24 + 20 * math.sin(math.radians(22.5 + 45 * k))) for k in range(8)], R); p.line([(17, 17), (31, 31)], W, 5); p.line([(17, 31), (31, 17)], W, 5)
@icon("app")
def _(p): p.rect(0, 0, 48, 48, "#1e2530"); p.rect(16, 0, 32, 48, ROAD); p.rect(0, 16, 48, 32, ROAD); p.line(p.curve((20, 46), (20, 21), (45, 21)), T, 3.4); p.dash(p.curve((3, 27), (27, 27), (27, 46)), O, 3, 4, 5); p.dot(20, 38, 5, Y); p.dot(9, 27, 5, B)
if __name__ == "__main__":
    fs = sorted(f for f in os.listdir(OUT) if f.endswith(".png"))
    print(len(fs), "icons")

# ---- the signals window
@icon("signals")
def _(p):
    p.rect(3, 4, 19, 44, D, "#9aa0a8")
    for y, c in ((11, R), (24, Y), (37, G)): p.dot(11, y, 4.6, c)
    for y, a, b in ((11, 23, 34), (24, 32, 45), (37, 23, 28)): p.rect(23, y - 4, 45, y + 4, "#5c6068"); p.rect(a, y - 4, b, y + 4, G)
@icon("results")
def _(p):
    p.rect(3, 16, 45, 32, ROAD); p.rect(3, 15, 45, 16.5, W); p.rect(3, 31.5, 45, 33, W); p.rect(42, 16, 45, 32, W)
    for x in (7, 16, 25, 34): p.rect(x, 20, x + 7, 28, G if x > 20 else O)
    p.text(24, 8, "85%", 11, W); p.line([(4, 41), (44, 41)], Y, 2); p.head(5, 41, 180, Y, 5); p.head(43, 41, 0, Y, 5)
def stages(p):
    for x in (3, 26): p.rect(x, 8, x + 19, 30, "#454d59", "#9aa0a8")
    p.line([(12, 27), (12, 13)], G, 3); p.head(12, 13, 90, G, 5.5); p.line([(29, 19), (40, 19)], G, 3); p.head(40, 19, 0, G, 5.5)
@icon("suggest")
def _(p):
    stages(p); c = [(38 + (9 if k % 2 == 0 else 3.4) * math.cos(math.pi * k / 4), 37 + (9 if k % 2 == 0 else 3.4) * math.sin(math.pi * k / 4)) for k in range(8)]
    p.poly(c, Y, D)
@icon("stage_add")
def _(p): stages(p); p.plus()
@icon("best_prc")
def _(p):
    p.rect(4, 5, 44, 43, "#454d59", "#9aa0a8"); p.line([(7, 14), (41, 14)], R, 2)
    for x, y in ((9, 21), (20, 21), (31, 21)): p.rect(x, y, x + 8, 41, G)
@icon("best_delay")
def _(p):
    p.dot(24, 25, 18, W, D); p.poly([(24, 25), (24, 8), (31, 9.5), (37, 14)], G)
    p.line([(24, 25), (24, 12)], D, 3); p.line([(24, 25), (34, 16)], D, 3); p.dot(24, 25, 2.6, D); p.rect(21, 2, 27, 7, W)
@icon("same_cycle")
def _(p):
    for y, a in ((5, 17), (19, 25), (33, 12)): p.rect(6, y, 42, y + 10, G); p.rect(a, y, a + 7, y + 10, "#5c6068")
    for x in (6, 42): p.line([(x, 1), (x, 47)], Y, 2.6)
@icon("best_cycle")
def _(p):
    for y, a in ((3, 17), (13, 25), (23, 12)): p.rect(6, y, 42, y + 7, G); p.rect(a, y, a + 7, y + 7, "#5c6068")
    for x in (6, 42): p.line([(x, 1), (x, 32)], Y, 2.6)
    p.dot(24, 37, 10, W, D); p.line([(24, 37), (24, 30.5)], D, 2.2); p.line([(24, 37), (29, 39)], D, 2.2)
@icon("cycle_chart")
def _(p):
    p.rect(3, 4, 45, 44, D, "#9aa0a8")
    for y, a, b, c in ((8, 6, 22, T), (8, 27, 42, T), (17, 6, 22, G), (24, 27, 42, G), (33, 6, 14, G), (38, 19, 42, G)): p.rect(a, y, b, y + 4.5, c)
    p.line([(24.5, 6), (24.5, 42)], Y, 1.6); p.line([(16.5, 31), (16.5, 42)], Y, 1.6)
@icon("path_auto")
def _(p):
    p.rect(8, 34, 18, 47, ROAD); p.rect(36, 6, 47, 16, ROAD); p.line(p.curve((13, 34), (13, 11), (34, 11)), T, 3.2); p.head(36, 11, 0, T, 7)
@icon("path_draw")
def _(p):
    q = [(13, 34), (9, 24), (15, 15), (26, 18), (31, 10)]
    p.rect(8, 34, 18, 47, ROAD); p.rect(36, 4, 47, 14, ROAD); p.line(p.curve(q[0], (6, 20), q[2]) + p.curve(q[2], (24, 14), (34, 9)), T, 3.2); p.head(36, 8.5, 0, T, 7)
    for x, y in ((8.8, 24), (15.5, 14.8), (25, 12.5)): p.dot(x, y, 3.6, Y, D)
    p.cursor(26, 22)
@icon("offset")
def _(p):
    for y, a in ((8, 6), (27, 18)): p.rect(3, y, 45, y + 12, "#5c6068"); p.rect(a, y, a + 20, y + 12, G)
    p.line([(6, 23.5), (18, 23.5)], Y, 2); p.head(17, 23.5, 0, Y, 4.5)
@icon("igreen")
def _(p):
    p.line([(4, 32), (44, 32)], ROAD, 9); p.line([(28, 46), (28, 4)], ROAD, 9); p.line([(4, 32), (36, 32)], O, 3); p.head(38, 32, 0, O, 6)
    p.line([(28, 45), (28, 12)], G, 3); p.head(28, 9, 90, G, 6); p.dot(28, 32, 5, R, W); p.text(12, 14, "6s", 13, W)
@icon("graph")
def _(p):
    p.line([(6, 5), (6, 42), (45, 42)], W, 2); p.line(p.curve((9, 38), (16, 4), (43, 13)), T, 3); p.dot(22, 17.3, 3.6, Y, D)
@icon("lanes_table")
def _(p):
    for y, w, c in ((9, 32, G), (20, 24, G), (31, 38, O), (42, 14, G)): p.rect(5, y - 4, 45, y + 4, "#454d59"); p.rect(5, y - 4, 5 + w, y + 4, c)
def sun(p, x, y, r, col=Y):
    for k in range(12): a = math.pi * k / 6; p.line([(x + (r + 3) * math.cos(a), y + (r + 3) * math.sin(a)), (x + (r + 7) * math.cos(a), y + (r + 7) * math.sin(a))], col, 2)
    p.dot(x, y, r, col)
def rise(p, up, col):
    sun(p, 24, 28, 9, col); p.im.paste((0, 0, 0, 0), (0, 30 * K, N * K, N * K)); p.line([(4, 31), (44, 31)], W, 2.4)
    p.line([(24, 36 if up else 34), (24, 45 if up else 42)], col, 3); p.head(24, 36 if up else 43, 90 if up else 270, col, 5)
@icon("AM")
def _(p): rise(p, True, Y)
@icon("PM")
def _(p): rise(p, False, O)
@icon("OP")
def _(p): sun(p, 24, 24, 10)
@icon("report")
def _(p):
    p.poly([(9, 3), (31, 3), (40, 12), (40, 45), (9, 45)], W, D); p.poly([(31, 3), (31, 12), (40, 12)], "#b8bfc8", D)
    p.rect(14, 16, 35, 27, "#454d59"); p.line([(16, 21.5), (30, 21.5)], G, 2.6); p.head(31, 21.5, 0, G, 4)
    for y, w, c in ((32, 19, G), (36, 13, O), (40, 16, G)): p.rect(14, y - 1.2, 14 + w, y + 1.2, c)
@icon("flows")
def _(p):
    p.rect(3, 3, 45, 45, W, D)
    for v in (3, 13.5, 24, 34.5): p.line([(v + 10.5, 3), (v + 10.5, 45)], "#9aa0a8", 1); p.line([(3, v + 10.5), (45, v + 10.5)], "#9aa0a8", 1)
    p.rect(3.5, 3.5, 13.5, 44.5, "#d9cdf4"); p.rect(3.5, 3.5, 44.5, 13.5, "#d9cdf4")
    for i, c in enumerate("AB"): p.text(19 + i * 10.5, 9, c, 8, D); p.text(8.7, 19 + i * 10.5, c, 8, D)
    p.rect(24.5, 14, 34, 23.5, T); p.rect(14, 24.5, 23.5, 34, O); p.line([(22, 40), (38, 40)], G, 3); p.head(41, 40, 0, G, 6)
@icon("delays")
def _(p):
    p.rect(16, 5, 30, 43, "#454d59"); p.line([(2, 14), (46, 14)], R, 2); p.line([(2, 33), (46, 33)], R, 2)
    p.rect(2, 9, 16, 19, G); p.rect(16, 9, 24, 19, "#a9ecb6"); p.rect(34, 28, 46, 38, G); p.rect(22.5, 6, 25.5, 22, Y); p.rect(32.5, 25, 35.5, 41, Y)
@icon("streams")
def _(p):
    for y, parts in ((8, ((3, 20, G), (20, 31, O), (31, 45, B))), (28, ((3, 12, V), (12, 24, "#6b7480"), (24, 33, V), (33, 45, "#6b7480")))):
        for a, b, c in parts: p.rect(a, y, b, y + 12, c, D)
    p.line([(3, 24), (45, 24)], W, 1.5)
def bars_lost(p, col):
    p.line([(2, 12), (46, 12)], R, 2); p.line([(2, 27), (46, 27)], R, 2)
    p.rect(2, 7, 17, 17, G); p.rect(18, 7, 29, 17, col, Y); p.rect(35, 22, 46, 32, G)
@icon("lost")
def _(p):
    bars_lost(p, "#5a4a12"); p.line([(31, 36), (40, 45)], W, 5); p.dot(24, 29, 11, W, D); p.dot(24, 29, 8, "#cfe8f5", D)
    p.line([(24, 24), (24, 29), (28, 31)], D, 2)
@icon("lost_use")
def _(p):
    bars_lost(p, "#a9ecb6"); p.dot(24, 35, 10, G, D); p.line([(19, 35), (23, 39), (30, 31)], W, 3)
@icon("animate")
def _(p):
    p.rect(2, 15, 46, 41, "#454d59"); p.dash([(3, 28), (45, 28)], W, 1.4, 4, 4)
    for x, y, c in ((6, 19, T), (25, 32, O)):
        p.rect(x, y - 1.5, x + 14, y + 6.5, c, D); p.rect(x + 8.5, y, x + 11, y + 5, D)
    p.dot(37, 12, 10, G, D); p.poly([(34, 6.5), (34, 17.5), (43, 12)], W)
@icon("play")
def _(p): p.poly([(13, 7), (13, 41), (41, 24)], G, D)
@icon("pause")
def _(p): p.rect(11, 8, 20, 40, Y, D); p.rect(28, 8, 37, 40, Y, D)
@icon("restart")
def _(p): p.rect(8, 9, 13, 39, W, D); p.poly([(40, 8), (40, 40), (15, 24)], T, D)
@icon("van")
def _(p): p.rect(4, 15, 44, 33, W, D); p.rect(35, 17, 40, 31, D); p.line([(8, 24), (30, 24)], "#b8bfc8", 1.5)
@icon("bus")
def _(p):
    p.rect(2, 14, 46, 34, "#c8202a", D); p.rect(41, 16, 44.5, 32, D)
    for x in (7, 18, 29): p.rect(x, 20, x + 8, 28, "#e8636a")
@icon("hgv")
def _(p): p.rect(34, 15, 46, 33, "#1f5fae", D); p.rect(41.5, 17, 44.5, 31, D); p.rect(2, 14, 36, 34, "#d5dae0", D)
@icon("ramp")
def _(p):
    p.poly([(4, 42), (4, 32), (30, 12), (44, 12), (44, 42)], "#28545a"); p.line([(4, 32), (30, 12), (44, 12)], T, 3)
    p.line([(4, 5), (4, 43), (45, 43)], W, 2)
@icon("rarely")
def _(p):
    p.dot(17, 9, 5, G); p.line([(17, 14), (17, 27)], G, 4); p.line([(17, 27), (11, 40)], G, 3.4); p.line([(17, 27), (23, 40)], G, 3.4); p.line([(9, 21), (25, 21)], G, 3)
    p.text(36, 17, "1", 15, W); p.line([(28, 25), (45, 25)], W, 2); p.text(36, 35, "N", 14, W)
@icon("film")
def _(p):
    p.rect(3, 8, 45, 40, D, W); p.rect(11, 12, 37, 36, "#454d59")
    for y in (12, 19, 26, 33):
        for x in (5, 39.5): p.rect(x, y, x + 3.5, y + 3.5, W)
    p.poly([(19, 16), (19, 32), (32, 24)], G)
@icon("drive")                                                 # the road ahead over a steering wheel, with a signal
def _(p):
    p.poly([(20, 5), (28, 5), (45, 30), (3, 30)], ROAD, D); p.line([(24, 8), (24, 12)], W, 1.6); p.line([(24, 16), (24, 23)], W, 2.6)
    p.rect(36, 3, 44, 21, D, W); p.dot(40, 7, 2.2, R); p.dot(40, 12, 2.2, "#6b5a1e"); p.dot(40, 17, 2.2, G)
    p.line([(7, 47), (10, 36), (17, 29), (24, 27), (31, 29), (38, 36), (41, 47)], W, 5); p.line([(9, 42), (39, 42)], W, 4); p.dot(24, 42, 6, T, D)
def road(p, y=48): p.poly([(12, 4), (36, 4), (36, y), (12, y)], ROAD); p.line([(12, 4), (12, y)], W, 1.2); p.line([(36, 4), (36, y)], W, 1.2)
def signal(p, x, y, lit=2):
    p.rect(x, y, x + 12, y + 30, D, W)
    for i, (on, off) in enumerate(((R, "#5a2a24"), (Y, "#5a4f1e"), (G, "#1f4a2a"))): p.dot(x + 6, y + 6 + 9 * i, 3.4, on if i == lit else off)
@icon("control")                                               # a signal, wired to a loop in the road
def _(p):
    p.rect(2, 30, 46, 46, ROAD, D); p.line([(8, 34), (22, 34), (22, 42), (8, 42), (8, 34)], "#4fe3ec", 2); p.line([(22, 38), (38, 38), (38, 32)], "#4fe3ec", 1.6); signal(p, 32, 2)
@icon("fixed")
def _(p): signal(p, 3, 8, 0); p.dot(32, 24, 14, W, D); p.dot(32, 24, 11.5, "#cfe8f5"); p.line([(32, 24), (32, 15)], D, 2.4); p.line([(32, 24), (38, 27)], D, 2.4)
@icon("va")
def _(p): signal(p, 3, 8, 2); p.rect(19, 16, 45, 30, T, D); p.rect(35, 18, 40, 28, D); p.line([(22, 38), (43, 38)], "#4fe3ec", 2.4); p.line([(27, 43), (38, 43)], "#4fe3ec", 2.4)
@icon("ahead")                                                 # a signal that looks up the road at each vehicle on its way
def _(p):
    signal(p, 3, 8, 2); p.poly([(16, 34), (46, 8), (46, 44)], "#2b7f86")
    for x, y, r in ((24, 34, 3), (32, 31, 4), (41, 27, 5)): p.dot(x, y, r, W, D)
@icon("loop")
def _(p): road(p); p.line([(17, 15), (31, 15), (31, 33), (17, 33), (17, 15)], "#4fe3ec", 2.6); p.line([(31, 33), (44, 41)], "#4fe3ec", 1.8)
@icon("mag")
def _(p):
    road(p); p.dot(24, 24, 5, "#4fe3ec", D)
    for r in (9, 13): p.line([(24 + r * math.cos(k / 10), 24 + r * math.sin(k / 10) * .7) for k in range(-7, 8)], "#4fe3ec", 1.6); p.line([(24 - r * math.cos(k / 10), 24 + r * math.sin(k / 10) * .7) for k in range(-7, 8)], "#4fe3ec", 1.6)
@icon("radar")
def _(p):
    road(p); p.poly([(41, 44), (15, 8), (33, 6)], "#2b7f86"); p.rect(36, 38, 46, 47, "#d5dae0", D)
    for k in (.35, .6, .85): p.line([(41 - 26 * k, 44 - 36 * k), (41 - 8 * k, 44 - 38 * k)], "#4fe3ec", 1.8)
@icon("track")                                                 # radar, and the vehicles it follows, each with its way ahead
def _(p):
    road(p); p.poly([(41, 44), (14, 4), (34, 4)], "#2b7f86"); p.rect(36, 38, 46, 47, "#d5dae0", D)
    for y in (12, 28): p.rect(18, y - 4, 28, y + 4, W, D); p.line([(23, y + 4), (23, y + 9)], "#ffe98a", 2)
@icon("video")
def _(p):
    road(p); p.line([(16, 10), (32, 10), (32, 28), (16, 28), (16, 10)], "#4fe3ec", 1.6); p.rect(6, 32, 28, 44, "#d5dae0", D); p.poly([(28, 36), (36, 32), (36, 44), (28, 40)], "#aab1bb", D); p.dot(13, 38, 3, R)
@icon("compare")
def _(p):
    p.line([(4, 4), (4, 44), (45, 44)], W, 2); p.line([(8, 32), (20, 26), (32, 17), (43, 6)], O, 3.4); p.line([(8, 38), (20, 35), (32, 29), (43, 21)], T, 3.4)
@icon("longest")
def _(p):
    p.rect(4, 14, 34, 24, G, D); p.rect(4, 30, 20, 40, G, D); p.dash([(20, 35), (42, 35)], G, 2, 3, 4); p.line([(42, 8), (42, 44)], R, 2.6)
@icon("layers")
def _(p):
    for y, c in ((32, D), (24, T), (16, W)): p.poly([(24, y - 10), (44, y), (24, y + 10), (4, y)], c, D)
@icon("only")
def _(p):
    for y in (33, 25): p.line([(24, y - 10), (44, y), (24, y + 10), (4, y), (24, y - 10)], "#5d6673", 1.6)
    p.poly([(24, 4), (44, 14), (24, 24), (4, 14)], G, D); p.line([(14, 14), (33, 14)], W, 2.6); p.head(35, 14, 0, W, 6)
@icon(os.path.join("..", "..", "Icons", "MSMODELLAYERS"))      # the ribbon's: the model's layers off and on
def _(p):
    for y in (34, 27): p.poly([(24, y - 10), (45, y), (24, y + 10), (3, y)], "#5d6673", D)
    p.poly([(24, 9), (45, 19), (24, 29), (3, 19)], ROAD, D); p.dash([(10, 19), (39, 19)], W, 2, 4, 5)
    p.poly(p.curve((21, 12), (33, -2), (46, 12)) + p.curve((46, 12), (33, 26), (21, 12)), W, D); p.dot(33.5, 12, 5, B, D); p.dot(33.5, 12, 2, D)
@icon(os.path.join("..", "..", "Icons", "MSBASEMAP"))          # the ribbon's: a street brought in for a new drawing
def _(p):
    p.rect(1, 1, 47, 47, "#eef1f4", D); p.rect(1, 27, 47, 41, ROAD); p.rect(20, 1, 30, 27, ROAD)
    for q in ([(1, 27), (15, 27), (20, 22), (20, 1)], [(47, 27), (35, 27), (30, 22), (30, 1)], [(1, 41), (47, 41)]): p.line(q, D, 2)
    p.dash([(3, 34), (45, 34)], W, 1.8, 4, 4)
    p.poly([(3, 12), (10, 5), (17, 12)], R, D); p.rect(4, 12, 16, 22, "#c08a5a", D); p.rect(34, 6, 44, 22, "#c08a5a", D); p.plus(39, 38)
@icon(os.path.join("..", "..", "Icons", "MSSTAGEMODEL"))       # the ribbon's: a stage box filled in from the model
def _(p):
    p.rect(0, 0, 48, 48, W); p.rect(1, 1, 47, 47, "#6b7075"); p.line([(6, 6), (42, 6), (42, 42), (6, 42), (6, 6)], W, 1.6)
    p.line([(18, 6), (18, 18), (6, 18)], W, 1.6); p.text(12, 12, "1", 10, W)
    p.line([(24, 38), (24, 27)], G, 3); p.head(24, 25, 90, G, 6); p.line([(24, 34), (31, 34)], G, 3); p.head(32, 34, 0, G, 5)
    p.line([(32, 10), (32, 17)], "#ff3b30", 3); p.line([(27, 18), (37, 18)], "#ff3b30", 3)
    p.dot(11, 35, 7, Y, D); p.d.pieslice([4 * K, 28 * K, 18 * K, 42 * K], 0, 180, fill=B, outline=D, width=K)
@icon("split")                                                 # an arm cut in two, the traffic going over the gap
def _(p):
    p.rect(17, 1, 31, 15, ROAD, W); p.rect(17, 33, 31, 47, ROAD, W); p.line([(17, 33), (31, 33)], W, 3)
    p.line([(24, 32), (24, 20)], T, 3); p.head(24, 17, 90, T, 6); p.dash([(3, 24), (17, 24)], O, 2.4, 3, 3); p.dash([(31, 24), (45, 24)], O, 2.4, 3, 3)
@icon("stop_line")                                             # the stop line, forwards or back along the lane
def _(p):
    p.rect(4, 11, 44, 37, ROAD); p.line([(4, 11), (44, 11)], W, 1.2); p.line([(4, 37), (44, 37)], W, 1.2); p.line([(24, 11), (24, 37)], W, 4)
    p.line([(28, 24), (36, 24)], G, 3.4); p.head(39, 24, 0, G, 6); p.line([(20, 24), (12, 24)], G, 3.4); p.head(9, 24, 180, G, 6)
@icon("redraw")                                                # the arm on a new line
def _(p):
    p.dash([(5, 34), (43, 34)], "#7d8794", 3, 4, 4); q = p.curve((5, 33), (26, 32), (42, 13)); p.line(q, ROAD, 11); p.line(q, W, 1.6)
    for x, y in ((6, 33), (26, 27), (41, 14)): p.dot(x, y, 3.4, "#4fe3ec", D)
@icon("swap_turn")                                             # the same road, its traffic turned round
def _(p):
    p.rect(4, 11, 44, 37, ROAD); p.line([(4, 11), (44, 11)], W, 1.2); p.line([(4, 37), (44, 37)], W, 1.2)
    p.line([(9, 18), (33, 18)], "#7d8794", 3); p.head(37, 18, 0, "#7d8794", 7); p.line([(39, 30), (15, 30)], G, 3.4); p.head(11, 30, 180, G, 7)
@icon("swap_far")                                              # the traffic runs on; the stop line moves to the far end
def _(p):
    p.rect(4, 11, 44, 37, ROAD); p.line([(4, 11), (44, 11)], W, 1.2); p.line([(4, 37), (44, 37)], W, 1.2)
    p.dash([(9, 12), (9, 36)], "#7d8794", 3, 4, 3); p.line([(40, 11), (40, 37)], W, 4); p.line([(14, 24), (30, 24)], G, 3.4); p.head(34, 24, 0, G, 7)
@icon("pick")
def _(p): p.poly([(12, 5), (12, 38), (20, 31), (26, 43), (32, 40), (26, 28), (37, 28)], W, D)
@icon("save")
def _(p): p.poly([(5, 5), (36, 5), (43, 12), (43, 43), (5, 43)], T, D); p.rect(13, 5, 33, 17, W, D); p.rect(26, 7, 30, 15, D); p.rect(11, 25, 37, 43, W, D)
@icon("close")
def _(p): p.line([(11, 11), (37, 37)], R, 6); p.line([(11, 37), (37, 11)], R, 6)
