"""Draws the Signals tab icons (Icons/<NAME>.png, 48 x 48 on white).

The first five buttons (pole + head, heads, high level) use pictorial icons,
the equipment as seen on street; the rest use the plan symbols as they appear
on the drawing, cleaned up and colour coded. make_icons.py leaves these icons
alone (see SIGNAL_ICONS there). Drawn at 400 px and shrunk, so edges are smooth.

    python3 make_signal_icons.py            # all of them
    python3 make_signal_icons.py MPRI MPED  # some
"""
import math, os, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))          # .../Mini_Signals
ICONS_DIR = os.path.join(ROOT, "Icons")
S = 400                         # drawing canvas; coordinates below are 0..100
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

RED, AMB, GRN = "#e53935", "#ffb300", "#2e9e44"
HOUSE, EDGE = "#26292d", "#ffffff"
POLE, POLED = "#9aa5b1", "#5f6b77"
INK = "#1f2a36"
BLUE = "#1e63c6"
YEL = "#f6c400"
CAB = "#55705f"


class P:
    def __init__(self):
        self.im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def k(self, v):
        return v * S / 100.0

    def pt(self, x, y):
        return (self.k(x), self.k(y))

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, w=0, r=0):
        box = [self.k(x0), self.k(y0), self.k(x1), self.k(y1)]
        if r:
            self.d.rounded_rectangle(box, radius=self.k(r), fill=fill, outline=outline, width=int(self.k(w)))
        else:
            self.d.rectangle(box, fill=fill, outline=outline, width=int(self.k(w)))

    def circ(self, x, y, r, fill=None, outline=None, w=0):
        self.d.ellipse([self.k(x - r), self.k(y - r), self.k(x + r), self.k(y + r)],
                       fill=fill, outline=outline, width=int(self.k(w)))

    def line(self, pts, w, fill=INK):
        p = [self.pt(*q) for q in pts]
        self.d.line(p, fill=fill, width=int(self.k(w)), joint="curve")
        for q in (p[0], p[-1]):        # round ends
            r = self.k(w) / 2
            self.d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=fill)

    def poly(self, pts, fill=None, outline=None, w=0):
        self.d.polygon([self.pt(*q) for q in pts], fill=fill)
        if outline:
            self.line(list(pts) + [pts[0]], w, outline)

    def arc(self, x, y, r, a0, a1, w, fill=INK):
        self.d.arc([self.k(x - r), self.k(y - r), self.k(x + r), self.k(y + r)], a0, a1,
                   fill=fill, width=int(self.k(w)))

    def text(self, x, y, s, h, fill=INK):
        f = ImageFont.truetype(BOLD, int(self.k(h)))
        self.d.text(self.pt(x, y), s, font=f, fill=fill, anchor="mm")

    def done(self, size):
        return self.im.resize((size, size), Image.LANCZOS)


# ---------------------------------------------------------------- style A
def head(p, cx, top, w=22, aspects=(RED, AMB, GRN), board=True):
    """Front view of a three-aspect head with its backboard."""
    h = w * 2.55
    if board:
        p.rect(cx - w * 0.95, top - w * 0.25, cx + w * 0.95, top + h + w * 0.25, fill=HOUSE,
               outline=EDGE, w=w * 0.09, r=w * 0.12)
    p.rect(cx - w / 2, top, cx + w / 2, top + h, fill=HOUSE, r=w * 0.18)
    for i, c in enumerate(aspects):
        p.circ(cx, top + w * 0.45 + i * w * 0.82, w * 0.34, fill=c)


def pole(p, x, y0, y1, w=7):
    p.rect(x - w / 2, y0, x + w / 2, y1, fill=POLE)
    p.rect(x - w / 2, y0, x - w / 2 + w * 0.3, y1, fill="#b9c3cd")


def badge(p, s, col=BLUE):
    p.circ(80, 80, 15, fill=col, outline="#ffffff", w=2.5)
    p.text(80, 81, s, 17, "#ffffff")


def a_pole_pri(p):
    pole(p, 50, 44, 96); head(p, 50, 6); badge(p, "P")


def a_pole_sec(p):
    pole(p, 50, 44, 96); head(p, 50, 6); badge(p, "S", "#6a4fb3")


def a_pri(p):
    head(p, 50, 18, w=26); badge(p, "P")


def a_sec(p):
    head(p, 50, 18, w=26); badge(p, "S", "#6a4fb3")


def a_high(p):
    pole(p, 50, 30, 97, w=6)
    head(p, 50, 3, w=16)
    head(p, 50, 52, w=16)
    p.line([(70, 40), (70, 12)], 4, BLUE)
    p.poly([(63, 18), (77, 18), (70, 6)], fill=BLUE)


def a_tunnel(p):
    head(p, 50, 18, w=26, board=False)
    for i in range(3):                 # long hood over each aspect
        y = 18 + 26 * 0.45 + i * 26 * 0.82 - 9
        p.poly([(37, y), (63, y), (68, y - 5), (32, y - 5)], fill="#4a4f55")


def a_pole(p):
    pole(p, 50, 8, 92, w=12)
    p.rect(36, 88, 64, 95, fill=POLED, r=1.5)
    p.circ(50, 8, 6, fill=POLE)


def a_ped(p):
    p.rect(26, 8, 74, 92, fill=HOUSE, outline=EDGE, w=2, r=4)
    p.rect(32, 13, 68, 48, fill="#3a1010", r=3)
    p.rect(32, 52, 68, 87, fill="#0f2f17", r=3)
    # standing red man
    p.circ(50, 19, 3.4, fill=RED); p.rect(46, 23.5, 54, 36, fill=RED, r=1.5)
    p.rect(46.5, 35, 49.3, 45, fill=RED); p.rect(50.7, 35, 53.5, 45, fill=RED)
    # walking green man
    p.circ(52, 58, 3.4, fill="#48d16b")
    p.line([(51, 62), (49, 72)], 5, "#48d16b")
    p.line([(49, 72), (44, 84)], 3.5, "#48d16b"); p.line([(49, 72), (55, 84)], 3.5, "#48d16b")
    p.line([(50.5, 64), (44, 70)], 3, "#48d16b"); p.line([(50.5, 64), (57, 69)], 3, "#48d16b")


def a_pbu(p):
    p.rect(24, 10, 76, 90, fill=YEL, outline="#8a6d00", w=2, r=6)
    p.rect(32, 18, 68, 40, fill="#222", r=3)
    p.text(50, 29, "WAIT", 9, "#ff5a4f")
    p.circ(50, 62, 13, fill="#d9d9d9", outline="#666", w=1.5)
    p.circ(50, 62, 8, fill="#f2f2f2")


def a_pe(p):
    pole(p, 50, 42, 96, w=7)
    p.rect(38, 30, 62, 44, fill="#e6e9ec", outline=POLED, w=1.5, r=2)
    p.d.chord([p.k(38), p.k(18), p.k(62), p.k(42)], 180, 360, fill="#cfe8ff", outline=POLED, width=int(p.k(1.5)))
    for a in range(200, 341, 35):       # sun rays
        r1, r2 = 16, 24
        p.line([(50 + r1 * math.cos(math.radians(a)), 30 + r1 * math.sin(math.radians(a))),
                (50 + r2 * math.cos(math.radians(a)), 30 + r2 * math.sin(math.radians(a)))], 3, AMB)


def louvred(p, horizontal):
    head(p, 50, 14, w=28)
    for i in range(3):
        cy = 14 + 28 * 0.45 + i * 28 * 0.82
        for j in range(-2, 3):
            if horizontal:
                p.rect(41, cy + j * 3 - 0.8, 59, cy + j * 3 + 0.8, fill="#151515")
            else:
                p.rect(50 + j * 3 - 0.8, cy - 9, 50 + j * 3 + 0.8, cy + 9, fill="#151515")


def a_vlouv(p): louvred(p, False)


def a_hlouv(p): louvred(p, True)


def a_cont(p):
    p.rect(22, 10, 78, 92, fill=CAB, outline="#2f3f35", w=2.5, r=3)
    p.line([(50, 14), (50, 88)], 1.5, "#2f3f35")
    p.rect(44, 46, 47, 56, fill="#c9d1cc", r=1); p.rect(53, 46, 56, 56, fill="#c9d1cc", r=1)
    p.rect(26, 80, 46, 86, fill="#3d5245")


def a_cam(p):
    pole(p, 30, 10, 96, w=7)
    p.rect(30, 22, 52, 40, fill="#3b4148", r=3)
    for r in (12, 20, 28):
        p.arc(54, 31, r, -35, 35, 3.5, BLUE)


def a_box(p):
    head(p, 30, 10, w=20, board=False)
    p.rect(50, 18, 92, 40, fill="#ffffff", outline=INK, w=2.5, r=2)
    p.text(71, 29, "NO", 12)
    p.rect(50, 46, 92, 68, fill="#ffffff", outline=INK, w=2.5, r=2)
    p.circ(71, 57, 8, outline=RED, w=2.5)
    p.line([(65, 63), (77, 51)], 2.5, RED)


def a_mast(p):
    pole(p, 18, 10, 96, w=8)
    p.rect(18, 12, 92, 18, fill=POLE)
    p.line([(18, 30), (50, 15)], 2.5, POLED)
    head(p, 76, 20, w=14)


def a_bracket(p):
    pole(p, 26, 8, 96, w=8)
    p.rect(26, 30, 52, 35, fill=POLED)
    head(p, 64, 18, w=17)


# ---------------------------------------------------------------- style B
# plan symbols as drawn: pole = filled circle, head = triangle on a stem,
# secondary = hollow double triangle. Colours code the item type.
SIG = "#1e63c6"      # signal equipment
POLEC = "#5f6b77"


def b_head(p, cx, top, col=SIG, secondary=False, stem=True, size=1.0):
    w = 15 * size
    if stem:
        p.line([(cx, top + w * 1.6), (cx, 94)], 5, col)
    tri = [(cx - w, top + w * 1.7), (cx + w, top + w * 1.7), (cx, top)]
    if secondary:
        p.poly(tri, fill="#ffffff", outline=col, w=4.5)
        p.line([(cx, top + 7 * size), (cx, top + w * 1.7)], 3.5, col)
    else:
        p.poly(tri, fill=col)


def b_pole_pri(p):
    b_head(p, 50, 6); p.circ(50, 86, 9, fill=POLEC)


def b_pole_sec(p):
    b_head(p, 50, 6, secondary=True); p.circ(50, 86, 9, fill=POLEC)


def b_pri(p): b_head(p, 50, 8)


def b_sec(p): b_head(p, 50, 8, secondary=True)


def b_high(p):
    b_head(p, 50, 34, size=0.9)
    b_head(p, 50, 4, stem=False, size=0.9)
    p.line([(50, 30), (50, 34)], 5, SIG)


def b_tunnel(p):
    p.line([(22, 14), (22, 84), (78, 84), (78, 14)], 7, SIG)
    p.poly([(36, 70), (64, 70), (50, 44)], fill=SIG)


def b_pole(p):
    p.circ(50, 50, 30, fill=POLEC)
    p.circ(42, 42, 9, fill="#8794a1")


def b_ped(p):
    p.line([(50, 36), (50, 94)], 5, SIG)
    p.d.pieslice([p.k(28), p.k(6), p.k(72), p.k(50)], 0, 180, fill=SIG)
    p.line([(28, 28), (72, 28)], 4.5, SIG)


def b_pbu(p):
    p.line([(10, 60), (90, 60)], 4, POLEC)
    p.poly([(24, 24), (76, 24), (50, 58)], fill=YEL, outline="#8a6d00", w=3)


def b_pe(p):
    p.line([(30, 30), (30, 94)], 5, SIG)
    p.rect(30, 8, 84, 40, fill="#ffffff", outline=SIG, w=4, r=3)
    p.text(57, 25, "PE", 22, SIG)


def b_louv(p, horizontal):
    p.rect(26, 8, 74, 92, fill="#ffffff", outline=SIG, w=4, r=4)
    for i in range(3):
        cy = 22 + i * 28
        p.circ(50, cy, 10, fill=(RED, AMB, GRN)[i])
        for j in (-1, 0, 1):
            if horizontal:
                p.line([(38, cy + j * 4.5), (62, cy + j * 4.5)], 1.8, INK)
            else:
                p.line([(50 + j * 4.5, cy - 11), (50 + j * 4.5, cy + 11)], 1.8, INK)


def b_vlouv(p): b_louv(p, False)


def b_hlouv(p): b_louv(p, True)


def b_cont(p):
    p.rect(14, 46, 86, 84, fill=CAB)
    p.arc(14, 46, 36, 270, 360, 3, POLEC)           # door swing
    p.line([(14, 46), (14, 10)], 3.5, POLEC)


def b_cam(p):
    p.line([(50, 34), (50, 94)], 5, SIG)
    p.line([(36, 8), (36, 34), (64, 34), (64, 8)], 5, SIG)
    for r in (8, 15):
        p.arc(50, 8, r, 20, 160, 3, BLUE)


def b_box(p):
    for x0, n in ((6, "1"), (56, "3")):
        p.rect(x0, 26, x0 + 38, 48, fill="#ffffff", outline=SIG, w=3.5)
        p.rect(x0, 48, x0 + 38, 70, fill="#ffffff", outline=SIG, w=3.5)
    p.line([(44, 48), (56, 48)], 3.5, SIG)
    p.circ(50, 48, 5, fill=POLEC)


def b_mast(p):
    p.circ(50, 86, 9, fill=POLEC)
    p.poly([(46, 84), (54, 84), (52, 8), (48, 8)], fill=SIG)


def b_bracket(p):
    p.circ(50, 86, 9, fill=POLEC)
    p.line([(50, 84), (50, 26)], 6, SIG)
    p.circ(50, 20, 9, fill=SIG)


# ---------------------------------------------------------------- crossings tab
TAR = "#6b7075"


def bike(p, cx, cy, s, fill="#ffffff", w=4):
    for dx in (-0.62, 0.62):
        p.circ(cx + dx * s, cy + 0.35 * s, 0.42 * s, outline=fill, w=w)
    p.line([(cx - 0.62 * s, cy + 0.35 * s), (cx - 0.2 * s, cy - 0.35 * s), (cx + 0.4 * s, cy - 0.35 * s),
            (cx - 0.02 * s, cy + 0.35 * s), (cx - 0.2 * s, cy - 0.35 * s)], w, fill)
    p.line([(cx + 0.62 * s, cy + 0.35 * s), (cx + 0.34 * s, cy - 0.62 * s), (cx + 0.55 * s, cy - 0.66 * s)], w, fill)
    p.line([(cx - 0.4 * s, cy - 0.55 * s), (cx - 0.1 * s, cy - 0.55 * s)], w, fill)


def c_llcs(p):
    p.rect(44, 60, 56, 98, fill=POLE)
    p.rect(30, 4, 70, 72, fill=HOUSE, r=6)
    for y, c in ((16, RED), (38, AMB), (60, GRN)):
        p.circ(50, y, 10, fill=c)
        bike(p, 50, y, 6, "#26292d", 1.6)


def c_wigwag(p):
    """Front view of diagram 3014: two red lamps over an amber, red and white border."""
    p.rect(45, 70, 55, 98, fill=POLE)
    x0, y0, x1, y1, b = 3, 12, 97, 76, 10
    p.rect(x0, y0, x1, y1, fill="#ffffff")
    n, m = 7, 5
    for i in range(0, n, 2):
        for y in (y0, y1 - b):
            p.rect(x0 + (x1 - x0) * i / n, y, x0 + (x1 - x0) * (i + 1) / n, y + b, fill=RED)
    for i in range(0, m, 2):
        for x in (x0, x1 - b):
            p.rect(x, y0 + (y1 - y0) * i / m, x + b, y0 + (y1 - y0) * (i + 1) / m, fill=RED)
    p.rect(x0 + b, y0 + b, x1 - b, y1 - b, fill=HOUSE, r=2)
    p.rect(x0, y0, x1, y1, outline="#8a949e", w=2)
    p.circ(30, 37, 10, fill=RED); p.circ(70, 37, 10, fill=RED); p.circ(50, 54, 10, fill=AMB)


def c_asl(p):
    p.rect(4, 2, 96, 98, fill=TAR)
    p.rect(4, 8, 96, 16, fill="#ffffff")
    p.rect(34, 62, 96, 70, fill="#ffffff")
    p.rect(89, 8, 94, 98, fill="#ffffff")
    p.rect(32, 62, 37, 98, fill="#ffffff")
    bike(p, 48, 40, 25, w=4.5)


def c_crossing(p):
    p.rect(4, 2, 96, 98, fill=TAR)
    for y in (34, 66):
        for k in range(6):
            x = 12 + k * 15.2
            p.rect(x - 4, y - 4, x + 4, y + 4, fill="#ffffff")
    p.rect(50, 8, 96, 16, fill="#ffffff")
    p.rect(4, 84, 50, 92, fill="#ffffff")


def c_full(p):
    p.rect(16, 2, 84, 98, fill=TAR)
    for x0, x1 in ((2, 16), (84, 98)):                     # blister paving
        p.rect(x0, 36, x1, 64, fill="#d8342b")
        for y in (43, 50, 57):
            p.line([(x0, y), (x1, y)], 1.5, "#ffffff")
        p.line([((x0 + x1) / 2, 36), ((x0 + x1) / 2, 64)], 1.5, "#ffffff")
    for y in (39, 61):
        for x in (24, 37, 50, 63, 76):
            p.rect(x - 3, y - 3, x + 3, y + 3, fill="#ffffff")
    p.rect(50, 25, 84, 31, fill="#ffffff")
    p.rect(16, 69, 50, 75, fill="#ffffff")
    for x, s in ((20, 1), (46, 1), (80, -1)):              # zig-zags
        p.line([(x, 22), (x + 8 * s, 12), (x, 2)], 4, "#ffffff")
        p.line([(x, 78), (x + 8 * s, 88), (x, 98)], 4, "#ffffff")


def c_zebra(p):
    p.rect(12, 2, 88, 98, fill=TAR)
    for k in range(7):
        p.rect(12 + k * 10.86, 30, 22.86 + k * 10.86, 70, fill="#ffffff" if k % 2 else "#111111")
    for y in (17, 79):
        for x in (15, 34, 53, 72):
            p.rect(x, y, x + 12, y + 5, fill="#ffffff")
    for x, y in ((92, 22), (8, 78)):
        p.circ(x, y, 7.5, fill=YEL, outline="#8a6d00", w=1.5)


def tactile(cells, n, x0, y0):
    """Blister paving: n slabs across from (x0, y0), over a kerb and the road."""
    def draw(p):
        s = 88.0 / n
        p.rect(2, 2, 98, 74, fill="#c9ced3")
        p.rect(2, 74, 98, 98, fill=TAR)
        p.rect(2, 74, 98, 79, fill="#8d949a")
        for c, r in cells:
            x, y = x0 + c * s, y0 + r * s
            p.rect(x, y, x + s, y + s, fill="#d8342b", outline="#ffffff", w=2)
            p.circ(x + s / 2, y + s / 2, s * 0.2, fill="#ffffff")
    return draw


c_tac2 = tactile([(c, r) for c in range(5) for r in range(2)], 5, 6, 74 - 2 * 17.6)
c_tac3 = tactile([(c, r) for c in range(5) for r in range(3)], 5, 6, 74 - 3 * 17.6)
c_tacl = tactile([(c, r) for c in range(5) for r in range(4) if r > 1 or c < 2], 5, 6, 74 - 4 * 17.6)


def c_detect(p):
    p.rect(30, 2, 98, 98, fill=TAR)
    for x0, y0, x1, y1, col in ((4, 26, 28, 74, "#00a5c8"), (34, 26, 96, 74, "#00e5ff")):
        n = 5
        for (a, b, c, d) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
            k = n if abs(c - a) + abs(d - b) > 40 else 2
            for i in range(k):
                t0, t1 = i / k, (i + 0.6) / k
                p.line([(a + (c - a) * t0, b + (d - b) * t0), (a + (c - a) * t1, b + (d - b) * t1)], 4, col)
    p.circ(65, 40, 5, fill="#ffffff")                      # a person crossing
    p.line([(65, 46), (65, 57), (58, 68)], 5, "#ffffff")
    p.line([(65, 57), (72, 68)], 5, "#ffffff")


def c_kerb(p):
    p.rect(2, 66, 98, 98, fill=TAR)
    p.poly([(2, 34), (22, 34), (36, 60), (64, 60), (78, 34), (98, 34), (98, 66), (2, 66)], fill="#c9cdd1",
           outline="#e07b00", w=4)
    p.line([(50, 8), (50, 46)], 6, "#e07b00")
    p.poly([(50, 58), (38, 40), (62, 40)], fill="#e07b00")


def c_dim(p):
    for y in (22, 78):
        for k in range(4):
            x = 10 + k * 13
            p.rect(x - 4, y - 4, x + 4, y + 4, fill=INK)
        p.line([(58, y), (94, y)], 3, BLUE)
    p.line([(84, 28), (84, 72)], 4, BLUE)
    p.poly([(84, 22), (77, 38), (91, 38)], fill=BLUE)
    p.poly([(84, 78), (77, 62), (91, 62)], fill=BLUE)
    p.text(38, 50, "2.4", 30, BLUE)


# ---------------------------------------------------------------- tables
def t_grid(p, x0, y0, x1, y1, cols, rows, head):
    p.rect(x0, y0, x1, y1, fill="#ffffff", outline=INK, w=3)
    p.rect(x0, y0, x1, y0 + (y1 - y0) / rows, fill=head, outline=INK, w=3)
    for k in range(1, rows):
        y = y0 + (y1 - y0) * k / rows
        p.line([(x0, y), (x1, y)], 2, INK)
    for x in cols:
        p.line([(x, y0), (x, y1)], 2, INK)


def t_phase(p):
    t_grid(p, 4, 6, 96, 94, (38,), 3, "#bfe9f2")
    for y, s, c in ((50, "A", GRN), (79, "B", GRN)):
        p.text(21, y, s, 26, INK)
        p.poly([(67, y - 12), (55, y + 11), (79, y + 11)], fill=BLUE)
    p.text(21, 21, "Ph", 20, INK)


def t_cable(p):
    t_grid(p, 4, 44, 96, 96, (40,), 3, "#c9efc9")
    p.line([(20, 20), (80, 20)], 6, "#00a000")
    for x in (20, 80):
        p.rect(x - 14, 6, x + 14, 34, fill="#ffffff", outline="#00a000", w=4)
        p.line([(x - 14, 6), (x + 14, 34)], 3, "#00a000")
        p.line([(x - 14, 34), (x + 14, 6)], 3, "#00a000")
    p.text(22, 70, "CH1", 15, INK)
    p.text(68, 70, "12 m", 15, INK)
    p.text(22, 87, "CH2", 15, INK)
    p.text(68, 87, "8 m", 15, INK)


def t_key(p):
    p.rect(4, 4, 96, 96, fill="#ffffff", outline=INK, w=4)
    p.rect(4, 4, 96, 30, fill="#ffd75e", outline=INK, w=4)
    p.text(50, 17, "KEY", 20, INK)
    p.circ(22, 43, 7, fill=BLUE)                                  # pole, head and chamber
    p.line([(15, 63), (30, 63)], 4, BLUE)
    p.poly([(12, 63), (26, 55), (26, 71)], fill=BLUE)
    p.rect(14, 76, 30, 91, fill="#ffffff", outline="#00a000", w=4)
    p.line([(14, 76), (30, 91)], 3, "#00a000")
    p.line([(14, 91), (30, 76)], 3, "#00a000")
    for y, x in ((43, 86), (63, 74), (83, 82)):
        p.line([(42, y), (x, y)], 6, INK)


def t_update(p):
    t_grid(p, 4, 6, 96, 94, (38,), 4, "#d5dae0")
    p.circ(50, 54, 33, fill="#ffffff")
    for a0 in (200, 20):                                  # two arrows chasing round
        pts = [(50 + 23 * math.cos(math.radians(a0 + k * 12)), 54 + 23 * math.sin(math.radians(a0 + k * 12)))
               for k in range(11)]
        p.line(pts, 8, "#00a000")
        a = math.radians(a0 + 124)
        x, y = 50 + 23 * math.cos(a), 54 + 23 * math.sin(a)
        tx, ty, nx, ny = -math.sin(a), math.cos(a), math.cos(a), math.sin(a)
        p.poly([(x + 15 * tx, y + 15 * ty), (x + 13 * nx, y + 13 * ny), (x - 13 * nx, y - 13 * ny)], fill="#00a000")


def t_label(p):
    p.rect(8, 46, 56, 94, fill="#ffffff", outline="#00a000", w=5)
    p.line([(8, 46), (56, 94)], 4, "#00a000")
    p.line([(8, 94), (56, 46)], 4, "#00a000")
    p.text(52, 22, "CH1", 38, INK)


def ringed(p, s, col):
    """The label as it looks on the drawing: a letter or number in a circle."""
    p.circ(66, 50, 31, fill="#ffffff", outline=col, w=6)
    b = p.d.textbbox((0, 0), s, font=ImageFont.truetype(BOLD, int(p.k(44))), anchor="mm")
    p.text(66 - (b[0] + b[2]) / 2 * 100 / S, 50 - (b[1] + b[3]) / 2 * 100 / S, s, 44, col)


def t_polenum(p):
    p.rect(13, 6, 23, 96, fill=POLE)
    p.rect(5, 90, 31, 96, fill=POLED)
    ringed(p, "1", INK)


def t_phaselet(p):
    head(p, 19, 26, w=16)
    ringed(p, "A", "#0099bd")


# icon file -> drawing (A pictorial for the first five and the mast arm and bracket, B plan symbols for the rest)
SIGNAL_ICONS = {
    "MPHP": a_pole_pri, "MPHS": a_pole_sec, "MPRI": a_pri, "MSEC": a_sec, "MHIGHLEVEL": a_high,
    "MSTUNNEL": b_tunnel, "MPOLE": b_pole, "MPED": b_ped, "MPBU": b_pbu, "MSC": b_pe,
    "VLOUVER": b_vlouv, "HLOUVER": b_hlouv, "MCONT": b_cont, "MCAM": b_cam,
    "BOXSIGN": b_box, "MSTARM": a_mast, "MBRACKET": a_bracket,
    "MSPOLENUMBER": t_polenum, "MSPHASELETTER": t_phaselet,
    "MLLCS": c_llcs, "MWIGWAG": c_wigwag, "MSASL": c_asl, "MSCROSSING": c_crossing, "MSFULLCROSSING": c_full, "MSZEBRA": c_zebra,
    "TACTILESTRAIGHT2": c_tac2, "TACTILESTRAIGHT3": c_tac3, "TACTILEPAVING": c_tacl, "MSDETECTZONE": c_detect,
    "MSPHASETABLE": t_phase, "MSCABLESCHEDULE": t_cable, "MSCHAMBERLABEL": t_label, "MSUPDATETABLE": t_update, "KEYBUILD": t_key,
    "MSDROPKERB": c_kerb, "MSCROSSINGDIM": c_dim,
}


def render(fn, size):
    p = P(); fn(p); return p.done(size)


def main(only=None):
    for name, fn in SIGNAL_ICONS.items():
        if only and name not in only:
            continue
        im = render(fn, 48)
        bg = Image.new("RGBA", im.size, "#ffffff")
        bg.alpha_composite(im)
        bg.convert("RGB").save(os.path.join(ICONS_DIR, name + ".png"))
        print(name)


if __name__ == "__main__":
    main([a.upper() for a in sys.argv[1:]] or None)
