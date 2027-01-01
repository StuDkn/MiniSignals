"""Build the "Signs General" blocks (TSRGD 2016 Schedule 12 Part 20 symbols).

Each sign starts from the Road Works Ahead block's red triangle and white face
(2 units tall, inserted at the middle of its base, like the other TM signs),
then gets its own symbol. Writes CADCraft/Blocks/T_Signs/<Base>-<State>.dwg,
the picker thumbnails and the ribbon icons. Needs a CADCraft 0.21+ cadcraft-cli;
runs headless, so the CADCraft window is not touched.

    python3 make_signs.py
"""
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CAD = os.path.dirname(HERE)                       # .../Mini_Signals/CADCraft
ROOT = os.path.dirname(CAD)
sys.path.insert(0, CAD)
from MiniSignalsRibbon import _cli_candidates     # noqa: E402

import subprocess


class CC:
    """Minimal MCP client for a headless cadcraft-cli."""

    def __init__(self):
        self.p = subprocess.Popen([_cli_candidates()[0], "mcp"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True)
        self.i = 0
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "make_signs", "version": "1"}})
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        self.p.stdin.flush()

    def rpc(self, m, params):
        self.i += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.i, "method": m, "params": params}) + "\n")
        self.p.stdin.flush()
        while True:
            r = json.loads(self.p.stdout.readline())
            if r.get("id") == self.i:
                return r

    def tool(self, name, **a):
        r = self.rpc("tools/call", {"name": name, "arguments": a})
        if "error" in r:
            raise RuntimeError(r["error"])
        res = r["result"]
        txt = res["content"][0].get("text", "")
        if res.get("isError"):
            raise RuntimeError(txt)
        try:
            return json.loads(txt)
        except ValueError:
            return txt

    def ex(self, command, **params):
        return self.tool("execute", command=command, params=params)

    def new(self, cmd, **params):
        """Run a drawing command, bring what it made to the front (so things
        paint in the order they are drawn) and return its handles."""
        before = {e["handle"] for e in self.tool("query_entities", limit=5000)["entities"]}
        self.ex(cmd, **params)
        after = self.tool("query_entities", limit=5000)["entities"]
        h = [e["handle"] for e in after if e["handle"] not in before]
        if h:
            self.ex("draworder.front", handles=h)
        return h


TEMPLATE = os.path.join(CAD, "Blocks", "T_TM", "Road Works Ahead.dwg")
SYMBOL = "250"            # the dark grey the other TM signs use
WHITE = "254,254,254"
RED = "red"
OUT = os.path.join(CAD, "Blocks", "T_Signs")
PREV = os.path.join(CAD, "Previews", "States")
ICONS = os.path.join(ROOT, "Icons")

# Triangles: the inner white face has its base at y 0.208 between x -0.878 and
# 0.878 and its apex at (0, 1.730); the sign is 2 tall, inserted at (0, 0).
# Circles: 1.6 across, centre (0, 0.8), inserted at the bottom (0, 0).
CY, R_OUT, R_IN = 0.8, 0.8, 0.66


class Pen:
    """Drawing helpers. A point (x, y) is drawn at (ox + sx*x, oy + s*y), where
    sx = -s when the symbol is reversed (mirror=True)."""

    def __init__(self, c, mirror=False, ox=0.0, oy=0.0, s=1.0):
        self.c, self.ox, self.oy, self.s = c, ox, oy, s
        self.sx = -s if mirror else s

    def at(self, ox, oy, s, flip=False):
        """A pen for a pictogram drawn round (0, 0), placed at (ox, oy), scaled by s,
        and reversed about its own centre when flip is set."""
        p = Pen(self.c)
        p.ox, p.oy = self.ox + self.sx * ox, self.oy + self.s * oy
        p.s, p.sx = self.s * s, self.sx * s * (-1 if flip else 1)
        return p

    @property
    def m(self):
        return 1 if self.sx > 0 else -1

    def _xy(self, x, y):
        return self.ox + self.sx * x, self.oy + self.s * y

    def _v(self, pts, bulges=None):
        out = []
        for i, (x, y) in enumerate(pts):
            X, Y = self._xy(x, y)
            b = (bulges[i] if bulges else 0) * self.m
            out.append({"p": [X, Y], "bulge": b} if b else [X, Y])
        return out

    def fill(self, pts, color=SYMBOL, bulges=None):
        """A solid filled closed shape."""
        pl = self.c.new("pline", vertices=self._v(pts, bulges), closed=True)
        h = self.c.new("hatch", handles=pl, pattern="SOLID", associative=False)
        self.c.ex("properties.set", handles=pl + h, color=color)
        return pl + h

    def rect(self, x0, y0, x1, y1, color=SYMBOL):
        return self.fill([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], color)

    def disc(self, cx, cy, r, color=SYMBOL):
        return self.fill([(cx - r, cy), (cx + r, cy)], color, bulges=[1, 1])

    def line(self, pts, w, color=SYMBOL, bulges=None, closed=False):
        """A thick polyline."""
        pl = self.c.new("pline", vertices=self._v(pts, bulges), closed=closed, width=w * self.s)
        self.c.ex("properties.set", handles=pl, color=color)
        return pl

    def ring(self, cx, cy, r, w, color=SYMBOL):
        return self.line([(cx - r, cy), (cx + r, cy)], w, color, bulges=[1, 1], closed=True)

    def wave(self, x0, x1, y, w=0.025, step=0.09):
        n = max(2, int(round((x1 - x0) / step)))
        pts = [(x0 + (x1 - x0) * i / n, y) for i in range(n + 1)]
        return self.line(pts, w, bulges=[0.5 if i % 2 else -0.5 for i in range(n + 1)])

    def text(self, x, y, s, h, color=SYMBOL, rot=0.0):
        X, Y = self._xy(x, y)
        t = self.c.new("text", at=[X, Y], text=s, height=h * self.s, rotation=rot * self.m, justify="MC")
        self.c.ex("properties.set", handles=t, color=color, style="MS_Sign")
        return t


def triangle(c):
    """Open the template and keep only its red border, with a new white face."""
    c.tool("open", path=TEMPLATE)
    ents = c.tool("query_entities", limit=5000)["entities"]
    keep = {e["handle"] for e in ents if e["color"] == "Red"}
    c.ex("erase", handles=[e["handle"] for e in ents if e["handle"] not in keep])
    c.ex("style", name="MS_Sign", font="arialbd.ttf")
    # the template's face has holes where its symbol was, so draw a new one
    Pen(c).fill([(-0.8781, 0.2081), (0.8781, 0.2081), (0, 1.7305)], WHITE)


def empty(c):
    """The template with everything removed (keeps its units and settings)."""
    c.tool("open", path=TEMPLATE)
    ents = c.tool("query_entities", limit=5000)["entities"]
    c.ex("erase", handles=[e["handle"] for e in ents])
    c.ex("style", name="MS_Sign", font="arialbd.ttf")


def roundel(c, cy=CY, r=R_OUT, ri=R_IN):
    """A red-ringed circular sign with a white middle."""
    empty(c)
    p = Pen(c)
    p.disc(0, cy, r, RED)
    p.disc(0, cy, ri, WHITE)


def red_bar(c, cy=CY, ri=R_IN):
    """The red diagonal of a prohibition, top left to bottom right."""
    d = ri * math.sqrt(0.5)
    Pen(c).line([(-d, cy + d), (d, cy - d)], 0.13, RED)


# ---------------------------------------------------------------- items 1, 2

def steep_hill(c, pct, up):
    """Items 1 and 2: black wedge, the gradient in white along the slope."""
    triangle(c)
    pts = [(-0.74, 0.30), (0.74, 0.30), (0.40, 0.92)] if up else \
          [(-0.74, 0.30), (0.74, 0.30), (-0.40, 0.92)]
    Pen(c).fill(pts)
    top, low = (pts[2], pts[0]) if up else (pts[2], pts[1])
    ang = math.degrees(math.atan2(top[1] - low[1], top[0] - low[0]))
    if ang > 90 or ang < -90:
        ang -= 180 if ang > 0 else -180
    # centre of the text: just inside the wedge, below the middle of the slope
    mx, my = (top[0] + low[0]) / 2, (top[1] + low[1]) / 2
    ux, uy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    nx, ny = uy, -ux                            # normal pointing down into the wedge
    if ny > 0:
        nx, ny = -nx, -ny
    shift = 0.12 if up else -0.12               # towards the thick end of the wedge
    Pen(c).text(mx + nx * 0.14 + ux * shift, my + ny * 0.14 + uy * shift, pct, 0.17, WHITE, ang)


# ------------------------------------------------------------- items 3 to 18

def hump_bridge(c, st):
    triangle(c)
    Pen(c).fill([(-0.62, 0.30), (-0.62, 0.46), (0.62, 0.46), (0.62, 0.30), (0.20, 0.30), (-0.20, 0.30)],
                bulges=[0, -0.419, 0, 0, 1, 0])


def swing_bridge(c, st):
    triangle(c)
    p = Pen(c)
    p.fill([(-0.78, 0.27), (-0.48, 0.27), (-0.48, 0.58), (-0.60, 0.58)])      # left abutment
    p.fill([(0.45, 0.27), (0.76, 0.27), (0.58, 0.58), (0.45, 0.58)])         # right abutment
    p.line([(-0.52, 0.62), (0.12, 1.20)], 0.11)                               # raised deck
    for y in (0.33, 0.41, 0.49):
        p.wave(-0.44, 0.41, y)


def tunnel(c, st):
    triangle(c)
    p = Pen(c)
    ro, ri, ys = 0.40, 0.22, 0.80                # portal, opening, springing line
    p.line([(-ro, 0.28), (-ro, ys), (ro, ys), (ro, 0.28)], 0.02, bulges=[0, -1, 0, 0])
    p.fill([(-ri, 0.28), (-ri, ys), (ri, ys), (ri, 0.28)], bulges=[0, -1, 0, 0])
    for a in range(0, 181, 20):                  # voussoirs round the arch
        t = math.radians(a)
        p.line([(ri * math.cos(t), ys + ri * math.sin(t)), (ro * math.cos(t), ys + ro * math.sin(t))], 0.015)
    p.line([(-ro, 0.28), (ro, 0.28)], 0.02)
    for k, y in enumerate((0.40, 0.52, 0.64)):   # brick courses down the sides
        for sx in (-1, 1):
            p.line([(sx * ri, y), (sx * ro, y)], 0.015)
            xm = sx * (ri + (ro - ri) * (0.33 if k % 2 else 0.66))
            p.line([(xm, y - 0.12), (xm, y)], 0.015)


HEADROOM = [("3.6m", "12'0\""), ("3.8m", "12'6\""), ("3.9m", "13'0\""), ("4.1m", "13'6\""),
            ("4.2m", "14'0\""), ("4.4m", "14'6\""), ("4.5m", "15'0\""), ("4.7m", "15'6\""),
            ("4.8m", "16'0\""), ("5.0m", "16'6\"")]


def headroom_state(m, i):
    ft, inch = i.split("'")
    return "%s (%sft %sin)" % (m, ft, inch.rstrip('"'))


def headroom(c, st):
    triangle(c)
    m, i = next((m, i) for m, i in HEADROOM if headroom_state(m, i) == st)
    p = Pen(c)
    p.fill([(-0.13, 1.13), (0.13, 1.13), (0, 0.95)])
    p.text(0, 0.70, m[:-1] + " m", 0.22)
    p.text(0, 0.42, i, 0.18)


def zebra(c, st):
    triangle(c)
    p = Pen(c)
    x = -0.70
    while x < 0.66:                               # stud line at the bottom
        p.rect(x, 0.28, x + 0.08, 0.33)
        x += 0.12
    x = -0.55
    while x < 0.52:                               # give way line
        p.rect(x, 0.555, x + 0.06, 0.585)
        x += 0.10
    p.disc(-0.02, 1.38, 0.08)                    # walking pedestrian
    p.line([(-0.05, 1.24), (-0.10, 0.90)], 0.14)
    p.line([(-0.06, 1.19), (0.10, 1.03), (0.22, 0.97)], 0.07)
    p.line([(-0.08, 1.17), (-0.22, 1.01), (-0.30, 0.93)], 0.07)
    p.line([(-0.10, 0.92), (0.05, 0.70), (0.20, 0.45)], 0.09)
    p.line([(-0.10, 0.92), (-0.22, 0.68), (-0.36, 0.47)], 0.09)


def words(*lines):
    def draw(c, st):
        triangle(c)
        p = Pen(c)
        if len(lines) == 1:
            p.text(0, 0.47, lines[0], 0.26)
        else:
            p.text(0, 0.68, lines[0], 0.22)
            p.text(0, 0.40, lines[1], 0.22)
    return draw


def water_course(c, st):
    triangle(c)
    p = Pen(c, mirror=(st == "Water on Right"))
    p.fill([(0.04, 0.27), (0.76, 0.27), (0.60, 0.55), (0.08, 0.55)])      # bank
    for y in (0.31, 0.39):
        p.wave(-0.70, 0.00, y)
    a = math.radians(25)                                                   # car tipping into the water

    def car(pts):
        return [(x * math.cos(a) - y * math.sin(a) + 0.07, x * math.sin(a) + y * math.cos(a) + 0.544) for x, y in pts]
    p.fill(car([(-0.36, 0.0), (0.30, 0.0), (0.30, 0.16), (-0.36, 0.16)]))
    p.fill(car([(-0.20, 0.16), (0.18, 0.16), (0.14, 0.34), (-0.16, 0.34)]))
    p.fill(car([(-0.13, 0.19), (-0.01, 0.19), (-0.01, 0.30), (-0.11, 0.30)]), WHITE)
    p.fill(car([(0.02, 0.19), (0.13, 0.19), (0.11, 0.30), (0.02, 0.30)]), WHITE)
    for wx in (-0.22, 0.18):
        (cx, cy), = car([(wx, 0.0)])
        p.disc(cx * 1, cy, 0.07)


def road_hump(c, st):
    triangle(c)
    Pen(c).fill([(-0.66, 0.28), (0.66, 0.28), (0.66, 0.32), (0.32, 0.32), (-0.32, 0.32), (-0.66, 0.32)],
                bulges=[0, 0, 0, 0.406, 0, 0])


def gate(c, st):
    triangle(c)
    p = Pen(c)
    for y in (0.40, 0.55):
        p.rect(-0.50, y - 0.025, 0.50, y + 0.025)
    for k in range(9):
        x = -0.45 + k * 0.1125
        p.fill([(x - 0.03, 0.30), (x + 0.03, 0.30), (x + 0.03, 0.66), (x, 0.70), (x - 0.03, 0.66)])


def locomotive(c, st):
    triangle(c)
    p = Pen(c)
    p.rect(-0.58, 0.36, 0.42, 0.42)              # frame
    p.rect(-0.50, 0.42, 0.05, 0.62)              # boiler
    p.rect(0.05, 0.42, 0.38, 0.78)               # cab
    p.rect(0.02, 0.78, 0.42, 0.82)               # roof
    p.rect(0.13, 0.62, 0.30, 0.72, WHITE)        # cab window
    p.rect(-0.42, 0.62, -0.32, 0.74)             # chimney
    p.rect(-0.20, 0.62, -0.10, 0.68)             # dome
    p.rect(-0.62, 0.38, -0.58, 0.46)             # buffer
    for x in (-0.38, -0.15, 0.08):
        p.disc(x, 0.36, 0.08)
    p.disc(0.28, 0.34, 0.06)
    for x, y, r in ((-0.30, 0.86, 0.07), (-0.16, 0.94, 0.08), (0.00, 0.98, 0.07)):
        p.disc(x, y, r)                          # smoke


def tram(c, st):
    triangle(c)
    p = Pen(c)
    p.fill([(-0.58, 0.38), (0.58, 0.38), (0.55, 0.62), (-0.55, 0.62)])
    for k in range(5):
        x = -0.44 + k * 0.19
        p.rect(x, 0.49, x + 0.13, 0.58, WHITE)
    p.rect(-0.58, 0.43, 0.58, 0.45, WHITE)       # skirt line
    for x in (-0.38, -0.24, 0.24, 0.38):
        p.disc(x, 0.36, 0.04)
    p.line([(-0.05, 0.62), (0.10, 0.74), (-0.05, 0.84)], 0.025)   # pantograph
    p.line([(-0.18, 0.84), (0.10, 0.84)], 0.03)


def overhead_cable(c, st):
    triangle(c)
    p = Pen(c)
    p.line([(0, 1.32), (0, 1.12)], 0.04)
    p.disc(0, 1.10, 0.05)
    p.fill([(0.02, 1.02), (0.12, 1.02), (0.02, 0.80), (0.12, 0.82), (-0.04, 0.56),
            (0.02, 0.56), (-0.12, 0.40), (-0.15, 0.62), (-0.09, 0.59), (-0.02, 0.73), (-0.10, 0.71)])


def cycle(c, st):
    triangle(c)
    p = Pen(c, mirror=(st == "Facing Left"))
    p.ring(-0.30, 0.46, 0.17, 0.04)
    p.ring(0.32, 0.46, 0.17, 0.04)
    w = 0.035
    p.line([(-0.30, 0.46), (0.0, 0.46), (0.24, 0.70), (0.32, 0.46)], w)
    p.line([(-0.30, 0.46), (-0.08, 0.70), (0.24, 0.70)], w)
    p.line([(0.0, 0.46), (-0.10, 0.76)], w)
    p.line([(-0.18, 0.78), (-0.02, 0.78)], 0.05)
    p.line([(0.24, 0.70), (0.22, 0.80), (0.32, 0.80)], w)


# ------------------------------------------------------------ items 19 to 22

def no_turn(c, st):
    roundel(c)
    p = Pen(c, mirror=(st == "No Left Turn"))
    p.line([(-0.16, 0.24), (-0.16, 0.85), (0.20, 0.85)], 0.15)
    p.fill([(0.16, 1.02), (0.40, 0.85), (0.16, 0.68)])
    red_bar(c)


def no_u_turn(c, st):
    roundel(c)
    p = Pen(c)
    p.line([(-0.18, 0.24), (-0.18, 0.85), (0.18, 0.85), (0.18, 0.56)], 0.14, bulges=[0, -1, 0, 0])
    p.fill([(0.02, 0.58), (0.34, 0.58), (0.18, 0.36)])
    red_bar(c)


def no_entry(c, st):
    empty(c)
    p = Pen(c)
    p.disc(0, CY, R_OUT, RED)
    p.rect(-0.58, CY - 0.12, 0.58, CY + 0.12, WHITE)


NO_VEHICLES = {"No vehicles half mile": ("No vehicles", "½ mile"),
               "No vehicles": ("No vehicles",),
               "Play Street": ("Play Street",),
               "No plate": ()}


def no_vehicles(c, st):
    lines = NO_VEHICLES[st]
    if not lines:
        roundel(c)
        return
    roundel(c, cy=1.30, r=0.5, ri=0.41)          # small roundel above the plate
    p = Pen(c)
    p.rect(-0.95, 0.0, 0.95, 0.62, WHITE)
    p.line([(-0.95, 0.0), (0.95, 0.0), (0.95, 0.62), (-0.95, 0.62)], 0.05, closed=True)
    if len(lines) == 1:
        p.text(0, 0.31, lines[0], 0.22)
    else:
        p.text(0, 0.43, lines[0], 0.20)
        p.text(0, 0.18, lines[1], 0.20)


# ------------------------------------------------- pictograms (items 23-45)
# Each is drawn round (0, 0) about 1.1 wide; fg is the symbol colour and bg the
# colour of its windows and details (the sign's background).

BLUE = "0,94,184"
ORANGE = "247,148,30"


def pic_car_front(p, fg=SYMBOL, bg=WHITE):
    p.fill([(-0.50, -0.25), (0.50, -0.25), (0.50, 0.08), (0.36, 0.10), (0.28, 0.38),
            (-0.28, 0.38), (-0.36, 0.10), (-0.50, 0.08)], fg)
    p.fill([(-0.27, 0.13), (0.27, 0.13), (0.21, 0.32), (-0.21, 0.32)], bg)        # windscreen
    p.disc(-0.34, -0.06, 0.07, bg)
    p.disc(0.34, -0.06, 0.07, bg)
    p.rect(-0.16, -0.13, 0.16, -0.03, bg)                                        # grille
    p.rect(-0.46, -0.40, -0.28, -0.25, fg)                                       # tyres
    p.rect(0.28, -0.40, 0.46, -0.25, fg)


def pic_motorcycle(p, fg=SYMBOL, bg=WHITE):
    """Rider on a motorcycle, facing right."""
    p.ring(-0.32, -0.14, 0.16, 0.06, fg)
    p.ring(0.34, -0.14, 0.16, 0.06, fg)
    p.fill([(-0.30, -0.02), (0.16, -0.06), (0.26, 0.10), (-0.04, 0.16), (-0.32, 0.10)], fg)
    p.line([(0.22, 0.24), (0.34, -0.14)], 0.05, fg)                              # forks
    p.disc(0.02, 0.50, 0.09, fg)                                                 # rider
    p.line([(-0.02, 0.40), (-0.12, 0.16)], 0.13, fg)
    p.line([(-0.01, 0.35), (0.20, 0.24)], 0.06, fg)
    p.line([(-0.12, 0.16), (0.06, 0.06), (0.04, -0.10)], 0.07, fg)


def pic_lorry(p, label=None, fg=SYMBOL, bg=WHITE):
    """Box lorry facing right, the weight on its box."""
    p.rect(-0.52, -0.14, 0.20, 0.34, fg)
    p.fill([(0.23, -0.14), (0.52, -0.14), (0.52, 0.12), (0.44, 0.24), (0.23, 0.24)], fg)
    p.rect(0.30, 0.04, 0.44, 0.17, bg)                                           # cab window
    p.rect(-0.52, -0.22, 0.52, -0.14, fg)
    for x in (-0.38, -0.18, 0.36):
        p.disc(x, -0.24, 0.09, fg)
    if label:
        p.text(-0.16, 0.10, label, 0.24, bg)


def pic_lorry_trailer(p, fg=SYMBOL, bg=WHITE):
    p.rect(-0.60, -0.10, 0.18, 0.30, fg)
    p.fill([(0.21, -0.10), (0.52, -0.10), (0.52, 0.12), (0.44, 0.24), (0.21, 0.24)], fg)
    p.rect(0.28, 0.06, 0.42, 0.17, bg)
    for x in (-0.48, -0.30, 0.05, 0.38):
        p.disc(x, -0.18, 0.08, fg)


def pic_bus(p, fg=SYMBOL, bg=WHITE, local=False):
    """Single-deck bus facing left."""
    p.fill([(-0.56, -0.18), (0.56, -0.18), (0.56, 0.22), (-0.50, 0.22), (-0.56, 0.14)], fg)
    if local:
        p.rect(-0.30, -0.02, 0.44, 0.16, bg)
        p.text(0.07, 0.07, "local", 0.15, fg)
        p.rect(-0.48, -0.02, -0.36, 0.16, bg)
    else:
        for k in range(6):
            x = -0.48 + k * 0.17
            p.rect(x, 0.00, x + 0.13, 0.15, bg)
    p.disc(-0.34, -0.20, 0.08, fg)
    p.disc(0.36, -0.20, 0.08, fg)
    p.disc(-0.34, -0.20, 0.03, bg)
    p.disc(0.36, -0.20, 0.03, bg)


def pic_tram(p, fg=SYMBOL, bg=WHITE):
    p.fill([(-0.58, -0.16), (0.58, -0.16), (0.55, 0.12), (-0.55, 0.12)], fg)
    for k in range(5):
        x = -0.44 + k * 0.19
        p.rect(x, -0.02, x + 0.13, 0.07, bg)
    p.rect(-0.58, -0.10, 0.58, -0.08, bg)
    p.line([(-0.05, 0.12), (0.10, 0.24), (-0.05, 0.34)], 0.025, fg)
    p.line([(-0.18, 0.34), (0.10, 0.34)], 0.03, fg)
    for x in (-0.38, -0.24, 0.24, 0.38):
        p.disc(x, -0.18, 0.04, fg)


def pic_cycle(p, fg=SYMBOL, bg=WHITE):
    """Bicycle facing right (the item 18 one, centred)."""
    q = p.at(0, -0.60, 1)
    q.ring(-0.30, 0.46, 0.17, 0.04, fg)
    q.ring(0.32, 0.46, 0.17, 0.04, fg)
    w = 0.04
    q.line([(-0.30, 0.46), (0.0, 0.46), (0.24, 0.70), (0.32, 0.46)], w, fg)
    q.line([(-0.30, 0.46), (-0.08, 0.70), (0.24, 0.70)], w, fg)
    q.line([(0.0, 0.46), (-0.10, 0.76)], w, fg)
    q.line([(-0.18, 0.78), (-0.02, 0.78)], 0.05, fg)
    q.line([(0.24, 0.70), (0.22, 0.80), (0.32, 0.80)], w, fg)


def pic_taxi(p, fg=SYMBOL, bg=WHITE):
    p.text(0, 0, "taxi", 0.34, fg)


def pic_car_side(p, fg=SYMBOL, bg=WHITE):
    """Car facing left."""
    p.fill([(-0.50, -0.08), (0.45, -0.08), (0.45, 0.12), (0.22, 0.14), (0.12, 0.32),
            (-0.22, 0.32), (-0.32, 0.14), (-0.50, 0.10)], fg)
    p.rect(-0.20, 0.15, -0.04, 0.28, bg)
    p.rect(0.0, 0.15, 0.12, 0.28, bg)
    p.disc(-0.30, -0.10, 0.09, fg)
    p.disc(0.28, -0.10, 0.09, fg)


def pic_caravan(p, fg=SYMBOL, bg=WHITE):
    p.fill([(-0.36, -0.08), (0.40, -0.08), (0.40, 0.30), (-0.30, 0.30), (-0.36, 0.20)], fg)
    p.rect(-0.22, 0.10, 0.04, 0.22, bg)
    p.disc(0.10, -0.12, 0.09, fg)
    p.line([(-0.36, 0.0), (-0.52, 0.0)], 0.04, fg)                                # tow bar


def pic_horse_cart(p, fg=SYMBOL, bg=WHITE):
    """Horse facing left pulling a two-wheeled cart."""
    p.fill([(-0.50, 0.30), (-0.42, 0.40), (-0.30, 0.34), (-0.24, 0.14), (0.08, 0.14),
            (0.12, 0.00), (-0.30, 0.00), (-0.36, 0.20)], fg)                    # body, neck, head
    p.fill([(-0.52, 0.30), (-0.44, 0.30), (-0.46, 0.24), (-0.54, 0.26)], fg)    # muzzle
    for x0, x1 in ((-0.28, -0.34), (-0.18, -0.16), (0.0, -0.04), (0.08, 0.12)):
        p.line([(x0, 0.02), (x1, -0.26)], 0.04, fg)                             # legs
    p.line([(0.10, 0.10), (0.26, 0.04)], 0.03, fg)                               # shafts
    p.fill([(0.22, 0.0), (0.56, 0.0), (0.56, 0.12), (0.40, 0.26), (0.22, 0.18)], fg)
    p.ring(0.40, -0.10, 0.14, 0.04, fg)
    p.line([(0.40, -0.24), (0.40, 0.04)], 0.02, fg)
    p.line([(0.26, -0.10), (0.54, -0.10)], 0.02, fg)


def pic_burst(p, color=ORANGE):
    pts = []
    for k in range(16):
        a = math.radians(k * 22.5)
        r = 0.5 if k % 2 == 0 else 0.30
        pts.append((r * math.cos(a), r * 0.8 * math.sin(a)))
    p.fill(pts, color)


def roundel_rows(c, rows, fg, bg, disc_color, ring=False):
    """Pictograms in rows in a roundel (rows top to bottom; a row may hold two)."""
    if ring:
        roundel(c)
    else:
        empty(c)
        Pen(c).disc(0, CY, R_OUT, disc_color)
    n = len(rows)
    ys = {1: [0.80], 2: [1.06, 0.56], 3: [1.20, 0.82, 0.42], 4: [1.27, 0.98, 0.68, 0.38]}[n]
    sc = {1: 0.95, 2: 0.60, 3: 0.46, 4: 0.40}[n]
    base = Pen(c)
    for y, row in zip(ys, rows):
        k = len(row)
        for j, pic in enumerate(row):
            x = 0 if k == 1 else (-0.22 if j == 0 else 0.22)
            pic(base.at(x, y, sc * (0.75 if k > 1 else 1)), fg, bg)


def plate(c, lines, w=1.9, h=0.62, x=0.0, y=0.0, sizes=None):
    """A white plate with a black border and up to two lines of text."""
    p = Pen(c)
    p.rect(x - w / 2, y, x + w / 2, y + h, WHITE)
    p.line([(x - w / 2, y), (x + w / 2, y), (x + w / 2, y + h), (x - w / 2, y + h)], 0.05, closed=True)
    if len(lines) == 1:
        p.text(x, y + h / 2, lines[0], (sizes or [0.24])[0])
    else:
        p.text(x, y + h * 0.69, lines[0], 0.20)
        p.text(x, y + h * 0.29, lines[1], 0.20)


def motor_vehicles(c, st):            # 23
    roundel(c)
    p = Pen(c)
    pic_motorcycle(p.at(0, 1.08, 0.42, flip=(st == "Motorcycle Reversed")))
    pic_car_front(p.at(0, 0.58, 0.62))


def goods_weight(c, st):              # 24
    roundel(c)
    pic_lorry(Pen(c).at(0, 0.82, 0.95), st.replace(" tonnes", "t"))


def structural_weight(c, st):         # 25
    roundel(c)
    p = Pen(c)
    p.text(0, 0.95, st.replace(" tonnes", "t"), 0.50)
    p.text(0, 0.48, "m g w", 0.18)


def explosives(c, st):                # 26
    roundel(c)
    p = Pen(c)
    pic_burst(p.at(0, 1.02, 0.95))
    pic_car_front(p.at(0, 0.66, 0.70))


def tunnel_code(c, st):               # 27
    roundel(c)
    p = Pen(c)
    p.rect(-0.30, 0.66, 0.30, 1.16, ORANGE)                                      # orange panel
    p.line([(-0.30, 0.66), (0.30, 0.66), (0.30, 1.16), (-0.30, 1.16)], 0.02, closed=True)
    p.rect(-0.30, 0.54, 0.30, 0.60)                                              # axle and wheels
    p.rect(-0.24, 0.44, -0.10, 0.60)
    p.rect(0.10, 0.44, 0.24, 0.60)
    p.line([(-0.04, 0.52), (0.04, 0.52)], 0.02, WHITE)
    # the tunnel category plate beside it
    q = Pen(c)
    q.rect(1.02, 0.42, 1.62, 1.18, WHITE)
    q.line([(1.02, 0.42), (1.62, 0.42), (1.62, 1.18), (1.02, 1.18)], 0.05, closed=True)
    q.text(1.32, 0.80, st.replace("Category ", ""), 0.52)


def buses_prohibited(c, st):          # 28
    roundel(c)
    pic_bus(Pen(c).at(0, 0.80, 0.95))


def cars_only(c, st):                 # 29
    roundel(c)
    pic_car_front(Pen(c).at(0, 0.82, 0.95))


def caravans(c, st):                  # 30
    roundel(c)
    q = Pen(c).at(0, 0.80, 0.62, flip=(st == "Reversed"))
    pic_car_side(q.at(-0.42, 0.0, 1))
    pic_caravan(q.at(0.52, 0.0, 1))


def motorcycles(c, st):               # 31
    roundel(c)
    pic_motorcycle(Pen(c).at(0, 0.74, 0.90, flip=(st == "Reversed")))


def horse_drawn(c, st):               # 32
    roundel(c)
    pic_horse_cart(Pen(c).at(0, 0.82, 1.0, flip=(st == "Reversed")))


def arrow_head(p, x, y, dx, dy, size=0.10):
    """A filled arrowhead with its tip at (x, y) pointing along (dx, dy)."""
    nx, ny = -dy, dx
    p.fill([(x, y), (x - dx * size * 1.5 + nx * size, y - dy * size * 1.5 + ny * size),
            (x - dx * size * 1.5 - nx * size, y - dy * size * 1.5 - ny * size)])


def length_limit(c, st):              # 33
    roundel(c)
    p = Pen(c)
    pic_lorry_trailer(p.at(0, 1.10, 0.62, flip=st.endswith("Reversed")))
    p.text(0, 0.76, LENGTHS[st.replace(" Reversed", "")], 0.22)
    p.line([(-0.34, 0.50), (0.34, 0.50)], 0.03)
    arrow_head(p, -0.44, 0.50, -1, 0)
    arrow_head(p, 0.44, 0.50, 1, 0)


WIDTHS = [("1.6m", "5'6\""), ("1.8m", "6'0\""), ("2.0m", "6'6\""), ("2.1m", "7'0\""), ("2.2m", "7'6\"")]
LENGTHS = {"9.9m": "9.9 m", "32ft 6in": "32'6\""}


def width_limit(c, st):               # 34
    roundel(c)
    m, i = next((m, i) for m, i in WIDTHS if headroom_state(m, i) == st)
    p = Pen(c)
    p.text(0, 0.98, m[:-1] + " m", 0.21)
    p.text(0, 0.62, i, 0.19)
    arrow_head(p, -0.42, 0.98, 1, 0, 0.08)
    arrow_head(p, 0.42, 0.98, -1, 0, 0.08)


def height_limit(c, st):              # 35
    roundel(c)
    m, i = next((m, i) for m, i in HEADROOM if headroom_state(m, i) == st)
    p = Pen(c)
    arrow_head(p, 0, 1.20, 0, -1, 0.09)
    p.text(0, 0.94, m[:-1] + " m", 0.24)
    p.text(0, 0.64, i, 0.19)
    arrow_head(p, 0, 0.40, 0, 1, 0.09)


def blue(rows):
    """Items 36-43: white pictograms on a blue roundel; "Local bus" types put
    "local" on the bus."""
    def draw(c, st):
        local = (st == "Local bus")
        bus = (lambda p, fg, bg: pic_bus(p, fg, bg, local=local))
        rr = [[bus if f is pic_bus else f for f in row] for row in rows]
        roundel_rows(c, rr, WHITE, BLUE, BLUE)
    return draw


DISTANCES = {"2 miles": "2 miles", "1 mile": "1 mile", "half mile": "½ mile",
             "100 yds": "100 yds", "200 yds": "200 yds", "500 yds": "500 yds"}
EXCEPTIONS = {"Except buses": ("Except", "buses"), "Except for access": ("Except", "for access"),
              "Except for loading": ("Except", "for loading"), "Except trams": ("Except", "trams"),
              "Except taxis": ("Except", "taxis"), "Except cycles": ("Except", "cycles"),
              "and authorised vehicles": ("and authorised", "vehicles")}


def distance_plate(c, st):            # 44
    empty(c)
    plate(c, [DISTANCES[st]], w=1.5, h=0.50, sizes=[0.30])


# Schedule 14 Part 2 item 29, diagram 543.1: the plate under Traffic Signals Ahead
PART_TIME = [w + a for w in ("Part time signals", "Peak hour signals", "Traffic control")
             for a in ("", " + arrow left", " + arrow right")]
WITH_DISTANCE = " with distance"      # the same plates with a distance (an attribute)


def part_time(c, st):
    """Drawn below (0, 0), so that it hangs under the sign when it is placed at
    the sign's own insertion point."""
    empty(c)
    dist = st.endswith(WITH_DISTANCE)
    words, _, arr = (st[:-len(WITH_DISTANCE)] if dist else st).partition(" + arrow ")
    a, b = words.rsplit(" ", 1)
    W, H = 1.66, 0.83 + (0.30 if dist else 0) + (0.38 if arr else 0)
    y0 = -PLATE_GAP - H
    p = Pen(c, oy=y0)
    pts, bl = rounded(W, H, 0.09)
    p.fill(pts, SYMBOL, bl)
    pts, bl = rounded(W - 0.10, H - 0.10, 0.05, y0=0.05)
    p.fill(pts, WHITE, bl)
    p.text(0, H - 0.25, a, 0.20)
    p.text(0, H - 0.55, b, 0.20)
    if arr:
        d = -1 if arr == "left" else 1
        arrow(p, [(-0.28 * d, 0.29), (0.28 * d, 0.29)], 0.09, SYMBOL, head=0.24)
    if dist:
        h = c.new("attdef", tag="DISTANCE", prompt="Distance", default="400 yds", at=[0, y0 + H - 0.95],
                  height=0.20, style="MS_Sign", justify="C")
        c.ex("properties.set", handles=h, color=SYMBOL)
    return 0.0


def exception_plate(c, st):           # 45
    empty(c)
    plate(c, EXCEPTIONS[st], w=1.6, h=0.62)



# ===================================================================
#  Schedule 13 Part 2: signs for use in temporary situations
#  A warning triangle with an optional plate under it. The block's
#  insertion point is the bottom of the whole sign (plate or triangle).
# ===================================================================
TEMP_OUT = os.path.join(CAD, "Blocks", "T_Temp")
NO_PLATE = "No plate"
PLATE_W, PLATE_H, PLATE_GAP = 1.7, 0.50, 0.08


def plate_lines(txt):
    """Split a long legend onto two lines at the space nearest the middle."""
    if len(txt) <= 13 or " " not in txt:
        return [txt]
    mid = len(txt) / 2
    cut = min((i for i, ch in enumerate(txt) if ch == " "), key=lambda i: abs(i - mid))
    return [txt[:cut], txt[cut + 1:]]


def temp_plate(c, st):
    """Draw the plate for a state under the triangle; returns the block's base y."""
    if not st or st == NO_PLATE:
        return 0.0
    p = Pen(c)
    arrow = None
    for word, d in (("Arrow left", -1), ("Arrow right", 1)):
        if st.endswith(word):
            arrow, st = d, st[:-len(word)].strip()
    lines = plate_lines(st) if st else []
    h = PLATE_H if len(lines) < 2 else 0.66
    w = PLATE_W + (0.45 if arrow and lines else 0.0)
    y0 = -PLATE_GAP - h
    p.rect(-w / 2, y0, w / 2, -PLATE_GAP, WHITE)
    p.line([(-w / 2, y0), (w / 2, y0), (w / 2, -PLATE_GAP), (-w / 2, -PLATE_GAP)], 0.05, closed=True)
    cx, room = 0.0, PLATE_W - 0.25
    if arrow:
        ax = (w / 2 - 0.36) * arrow if lines else 0.0
        q = p.at(ax, y0 + h / 2, 1, flip=(arrow < 0))
        q.line([(-0.26, 0), (0.10, 0)], 0.08)
        q.fill([(0.24, 0), (0.06, 0.13), (0.06, -0.13)])
        cx = -0.24 * arrow
    for k, ln in enumerate(lines):          # Arial Bold: allow about 0.72 h per character
        th = min(0.24 if len(lines) == 1 else 0.20, room / (0.72 * len(ln)))
        y = y0 + h / 2 if len(lines) == 1 else y0 + h * (0.70 if k == 0 else 0.30)
        p.text(cx, y, ln, th)
    return y0


def pic_toad(p):
    p.fill([(-0.40, 0.0), (0.18, 0.0), (0.34, 0.12), (0.40, 0.26), (0.28, 0.36),
            (0.10, 0.34), (-0.20, 0.30), (-0.42, 0.16)], bulges=[0, 0.2, 0.2, 0.3, 0.1, 0.2, 0.3, 0.2])
    p.disc(0.22, 0.30, 0.035, WHITE)                                # eye
    for pts in ([(-0.30, 0.06), (-0.46, -0.08), (-0.56, -0.10)],    # back legs
                [(-0.10, 0.02), (-0.16, -0.12), (-0.04, -0.14)],
                [(0.20, 0.04), (0.26, -0.12), (0.36, -0.14)],       # front legs
                [(0.06, 0.02), (0.04, -0.12), (0.14, -0.14)]):
        p.line(pts, 0.06)
    for x, y in ((-0.22, 0.18), (-0.02, 0.22), (-0.12, 0.10), (0.06, 0.12)):
        p.disc(x, y, 0.03, WHITE)                                   # warts


def pic_snowflake(p):
    for k in range(6):
        a = math.radians(90 + 60 * k)
        ux, uy = math.cos(a), math.sin(a)
        p.line([(0, 0), (0.40 * ux, 0.40 * uy)], 0.07)
        for side in (-1, 1):
            b = a + side * math.radians(45)
            bx, by = 0.22 * ux, 0.22 * uy
            p.line([(bx, by), (bx + 0.13 * math.cos(b), by + 0.13 * math.sin(b))], 0.05)
    p.disc(0, 0, 0.08)


def pic_skid(p):
    pic_car_front(p.at(0.06, 0.36, 0.5))
    for x in (-0.12, 0.16):                         # S-shaped skid marks
        p.line([(x, 0.14), (x - 0.10, -0.06), (x + 0.02, -0.24), (x - 0.10, -0.40)], 0.045,
               bulges=[0.35, -0.35, 0.35, 0])


def pic_exclaim(p):
    p.fill([(-0.10, 0.50), (0.10, 0.50), (0.04, -0.10), (-0.04, -0.10)])
    p.disc(0, -0.27, 0.09)


def pic_chippings(p):
    pic_car_side(p.at(0.18, 0.02, 0.85, flip=True))    # car facing right, stones thrown back
    for x, y in ((-0.32, 0.02), (-0.40, 0.14), (-0.46, -0.02), (-0.54, 0.22), (-0.58, 0.06),
                 (-0.40, -0.12), (-0.54, -0.12), (-0.66, -0.06), (-0.34, 0.26), (-0.48, 0.34)):
        p.disc(x, y, 0.036)


def temp_sign(symbol):
    """A drawer: the triangle with its symbol, then the plate for the state."""
    def draw(c, st):
        if symbol == "roadworks":
            c.tool("open", path=TEMPLATE)                  # the existing TM sign is the 7001 symbol
            c.ex("style", name="MS_Sign", font="arialbd.ttf")
        else:
            triangle(c)
            symbol(Pen(c))
        return temp_plate(c, st)
    return draw


def sym_words(*lines):
    def draw(p):
        if len(lines) == 1:
            p.text(0, 0.50, lines[0], 0.28)
        else:
            p.text(0, 0.70, lines[0], 0.24)
            p.text(0, 0.42, lines[1], 0.24)
    return draw


def sym_two_cycles(p):
    pic_cycle(p.at(-0.27, 0.72, 0.68))
    pic_cycle(p.at(0.27, 0.44, 0.68))


DIST = ["For 1 mile", "For 500 yds"]
AHEAD = ["200 yds", "Arrow left", "Arrow right", "200 yds Arrow left", "200 yds Arrow right"]
DANGER = ["Accident", "Census", "Dust cloud", "Fallen tree", "Frost damage", "Overhead cable repairs",
          "Runners in road", "Smoke", "Walkers in road"]
WORKS = ["Line painting", "At level crossing", "Blasting", "Ditching", "Grass cutting", "Gritting",
         "Gully emptying", "Hedge cutting", "Lighting maintenance", "Mobile road works", "On hard shoulder",
         "On slip road", "Overhead works", "Road sweeping", "Salting", "Sign erection", "Sign maintenance",
         "Snow ploughing", "Surveying", "Tree cutting", "Weed spraying", "End"]

TEMP = [
    (1, "Migratory Toad Crossing", [NO_PLATE] + DIST, temp_sign(lambda p: pic_toad(p.at(0.02, 0.62, 1.0)))),
    (2, "Flood", [NO_PLATE] + AHEAD, temp_sign(sym_words("Flood"))),
    (3, "No Smoking", [NO_PLATE] + AHEAD, temp_sign(sym_words("No", "smoking"))),
    (4, "Ice or Snow", [NO_PLATE, "Ice", "Ice for 2 miles", "Snowdrifts", "Snowdrifts for 2 miles"],
     temp_sign(lambda p: pic_snowflake(p.at(0, 0.66, 1.0)))),
    (5, "Uneven Road", [NO_PLATE] + DIST,
     temp_sign(lambda p: p.fill([(-0.66, 0.28), (0.66, 0.28), (0.66, 0.36), (0.42, 0.36), (0.04, 0.36),
                                 (-0.04, 0.36), (-0.42, 0.36), (-0.66, 0.36)],
                                bulges=[0, 0, 0, 0.75, 0, 0.75, 0, 0]))),
    (6, "Slippery Road", [NO_PLATE] + DIST, temp_sign(lambda p: pic_skid(p.at(0.05, 0.55, 1.0)))),
    (7, "Other Danger", [NO_PLATE] + DANGER + [d + " Arrow left" for d in ("Accident",)]
     + [d + " Arrow right" for d in ("Accident",)], temp_sign(lambda p: pic_exclaim(p.at(0, 0.72, 1.3)))),
    (8, "Cycle Race or Test", [NO_PLATE, "Cycle event", "Child cycle tests", "Child cycle training"],
     temp_sign(sym_two_cycles)),
    (9, "Road Works Temporary", [NO_PLATE, "1 mile", "For 1 mile", "Arrow left", "Arrow right"] + WORKS,
     temp_sign("roadworks")),
    (10, "Loose Chippings", [NO_PLATE, "200 yds", "For 1 mile", "Arrow left", "Arrow right"],
     temp_sign(lambda p: pic_chippings(p.at(0.02, 0.56, 1.0)))),
]



# -------------------------------------------------- Schedule 14 Part 2, items 58 to 67
#  Signs for portable signals, convoy working and Stop/Go boards. Sizes keep the
#  TSRGD proportions at 1 unit = 600 mm; inserted at the bottom centre.
GREEN = "0,122,61"
AMBER = "255,191,0"
YELLOW = "255,210,0"
BLACK = "0,0,0"


def rounded(w, h, r, x0=None, y0=0.0):
    """Corner points and bulges of a rounded rectangle, bottom centre at (0, y0)."""
    x0 = -w / 2 if x0 is None else x0
    x1, y1 = x0 + w, y0 + h
    k = math.tan(math.pi / 8)          # bulge for a quarter circle
    pts = [(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r), (x1 - r, y1), (x0 + r, y1),
           (x0, y1 - r), (x0, y0 + r)]
    return pts, [0, k, 0, k, 0, k, 0, k]


def fit_text(p, x, y, txt, hmax, room, color):
    per = 0.92 if txt.upper() == txt else 0.72        # capitals are wider
    p.text(x, y, txt, min(hmax, room / (per * len(txt))), color)


def board(lines, header=None, arrows=False):
    """Red board 1050 x 750 with a white edge and white capitals."""
    W, H = 1.75, 1.25

    def draw(c, st):
        empty(c)
        p = Pen(c)
        pts, b = rounded(W, H, 0.06)
        p.fill(pts, RED, b)
        pts, b = rounded(W - 0.08, H - 0.08, 0.04, y0=0.04)
        p.line(pts, 0.025, WHITE, b, closed=True)
        ls = lines(st) if callable(lines) else lines
        top, bot = H - 0.14, 0.14
        if header:
            hd = header(st) if callable(header) else header
            fit_text(p, 0, H - 0.20, hd, 0.15, 1.40, WHITE)
            p.line([(-0.80, H - 0.32), (0.80, H - 0.32)], 0.03, WHITE)
            top = H - 0.36
        if arrows:
            for d in (-1, 1):
                q = p.at(0.48 * d, H - 0.24, 1, flip=(d < 0))
                q.line([(-0.18, 0), (0.08, 0)], 0.06, WHITE)
                q.fill([(0.20, 0), (0.05, 0.10), (0.05, -0.10)], WHITE)
            top = H - 0.38
        n = len(ls)
        step = (top - bot) / n
        th = min([min(0.20, step * 0.62)] + [1.45 / (0.92 * len(ln)) for ln in ls])   # one size for all lines
        for k, ln in enumerate(ls):
            p.text(0, top - step * (k + 0.5), ln, th, WHITE)
        return 0.0
    return draw


WAIT = {"Red light": ["WHEN RED", "LIGHT SHOWS", "WAIT HERE"],
        "Stop sign": ["WHEN STOP SIGN", "SHOWS", "WAIT HERE"],
        "Red light convoy": ["WHEN RED LIGHT", "SHOWS WAIT HERE", "FOR CONVOY", "VEHICLE"],
        "Stop sign convoy": ["WHEN STOP SIGN", "SHOWS WAIT HERE", "FOR CONVOY", "VEHICLE"],
        "Green light follow convoy": ["WHEN GREEN", "LIGHT SHOWS", "FOLLOW CONVOY", "VEHICLE"],
        "Traffic control follow convoy": ["AT TRAFFIC", "CONTROL FOLLOW", "CONVOY VEHICLE"]}


def lights_off(c, st):                 # 61, diagram 7019
    empty(c)
    p = Pen(c)
    pts, b = rounded(0.84, 1.40, 0.10)
    p.fill(pts, WHITE, b)
    p.line(pts, 0.02, "128,128,128", b, closed=True)
    pts, b = rounded(0.74, 1.30, 0.07, y0=0.05)
    p.fill(pts, BLACK, b)
    for y, col in ((1.10, RED), (0.70, AMBER), (0.30, "0,150,60")):
        p.disc(0, y, 0.17, col)
    p.line([(-0.28, 0.16), (0.28, 1.24)], 0.11, RED)
    return 0.0


def octagon_pts(cx, cy, r):
    return [(cx + r * math.cos(math.radians(22.5 + 45 * k)), cy + r * math.sin(math.radians(22.5 + 45 * k)))
            for k in range(8)]


def stop_board(c, st):                 # 64, diagram 7023
    empty(c)
    p = Pen(c)
    R = 0.5 / math.cos(math.radians(22.5))          # 600 mm across the flats
    p.fill(octagon_pts(0, 0.5, R), WHITE)
    p.line(octagon_pts(0, 0.5, R), 0.015, "128,128,128", closed=True)
    p.fill(octagon_pts(0, 0.5, R - 0.05), RED)
    p.text(0, 0.5, "STOP", 0.26, WHITE)
    return 0.0


def go_board(c, st):                   # 65, diagram 7024
    empty(c)
    p = Pen(c)
    p.disc(0, 0.5, 0.5, WHITE)
    p.disc(0, 0.5, 0.47, GREEN)
    p.text(0, 0.5, "GO", 0.34, WHITE)
    return 0.0


def stop_works(c, st):                 # 66, diagram 7031
    empty(c)
    p = Pen(c)
    p.disc(0, 0.375, 0.375, RED)
    p.disc(0, 0.375, 0.30, YELLOW)
    p.line([(-0.20, 0.375), (0.20, 0.375)], 0.08, BLACK)
    p.text(0, 0.51, "STOP", 0.12, BLACK)
    p.text(0, 0.245, "WORKS", 0.09, BLACK)
    return 0.0


SCH14 = [
    (58, "Wait Here", list(WAIT), board(lambda st: WAIT[st])),
    (59, "Junction Control Wait Here", ["3-way", "4-way"],
     board(["WAIT HERE", "UNTIL GREEN", "LIGHT SHOWS"], header=lambda st: st.upper() + " CONTROL")),
    (60, "Pedestrian Crossing Wait Here", None,
     board(["PEDESTRIAN", "CROSSING", "WHEN RED", "LIGHT SHOWS", "WAIT HERE"])),
    (61, "Traffic Lights Not In Use", None, lights_off),
    (62, "Traffic Under Signal Control", None, board(["TRAFFIC", "UNDER", "SIGNAL", "CONTROL"], arrows=True)),
    (63, "Joining Traffic Not Signal Controlled", None, board(["JOINING", "TRAFFIC", "NOT SIGNAL", "CONTROLLED"])),
    (64, "Stop Board", None, stop_board),
    (65, "Go Board", None, go_board),
    (66, "Stop Works", None, stop_works),
    (67, "New Level Crossing Ahead", ["With control", "Without control"],
     board(lambda st: ["NEW", "LEVEL", "CROSSING"] + (["CONTROL"] if st == "With control" else []) + ["AHEAD"])),
]
TEMP += SCH14


# ===================================================================
#  Schedule 11 Part 2 items 1 to 15: upright informatory signs
#  ("Advisory Signs" tab). 1 unit = 600 mm; inserted at the bottom centre.
# ===================================================================
ADV_OUT = os.path.join(CAD, "Blocks", "T_Advisory")


def panel(p, w, h, y0=0.0, bg=BLUE, edge=WHITE, outline=None):
    """A sign face with rounded corners and an inset border."""
    pts, b = rounded(w, h, 0.05, y0=y0)
    p.fill(pts, bg, b)
    if outline:
        p.line(pts, 0.015, outline, b, closed=True)
    pts, b = rounded(w - 0.07, h - 0.07, 0.035, y0=y0 + 0.035)
    p.line(pts, 0.022, edge, b, closed=True)


def text_block(p, lines, top, bottom, room, color=WHITE, hmax=0.22, cx=0.0):
    """Lines spread evenly between top and bottom, all one height."""
    step = (top - bottom) / len(lines)
    th = min([hmax, step * 0.66] + [room / ((0.92 if l.upper() == l else 0.70) * max(1, len(l)))
                                      for l in lines])
    for k, ln in enumerate(lines):
        p.text(cx, top - step * (k + 0.5), ln, th, color)


def arrow(p, pts, w, color=WHITE, head=0.16):
    """A thick arrow along pts, with its head at the last point."""
    (x0, y0), (x1, y1) = pts[-2], pts[-1]
    a = math.atan2(y1 - y0, x1 - x0)
    bx, by = x1 - head * math.cos(a), y1 - head * math.sin(a)
    p.line(pts[:-1] + [(bx, by)], w, color)
    hw = head * 0.8
    p.fill([(x1, y1), (bx - hw * math.sin(a), by + hw * math.cos(a)),
            (bx + hw * math.sin(a), by - hw * math.cos(a))], color)


def pic_person(p, color=WHITE):
    p.disc(0.02, 0.30, 0.055, color)
    p.line([(0.0, 0.22), (0.0, 0.02)], 0.08, color)
    p.line([(0.0, 0.03), (-0.07, -0.16)], 0.06, color)
    p.line([(0.0, 0.03), (0.08, -0.15)], 0.06, color)
    p.line([(0.0, 0.18), (-0.08, 0.06)], 0.05, color)
    p.line([(0.0, 0.18), (0.08, 0.08)], 0.05, color)


def pic_wheelchair(p, color=WHITE):
    p.ring(0.0, -0.04, 0.12, 0.035, color)
    p.disc(-0.02, 0.32, 0.05, color)
    p.line([(-0.04, 0.25), (-0.06, 0.07), (0.10, 0.07), (0.14, -0.12)], 0.06, color)
    p.line([(-0.04, 0.20), (0.08, 0.16)], 0.045, color)


def no_through_t(p, x, y, s, color=WHITE):
    q = p.at(x, y, s)
    q.rect(-0.11, -0.30, 0.11, 0.12, color)
    q.rect(-0.30, 0.12, 0.30, 0.30, RED)


def plate_below(p, lines, w, h=0.42):
    """A white plate with a black edge at the bottom; returns its height plus gap."""
    pts, b = rounded(w, h, 0.03)
    p.fill(pts, WHITE, b)
    p.line(pts, 0.03, BLACK, b, closed=True)
    text_block(p, lines, h - 0.05, 0.05, w - 0.12, BLACK, 0.14)
    return h + 0.06


def adv_priority(c, st):                       # 1: 811A / 811B
    empty(c)
    p = Pen(c)
    if st == "End":
        y0 = plate_below(p, ["End"], 0.55, 0.30)
    else:
        y0 = plate_below(p, ["Priority over", "oncoming", "vehicles for", "50 yards"], 0.85, 0.62)
    panel(p, 0.85, 1.15, y0)
    arrow(p, [(-0.17, y0 + 0.12), (-0.17, y0 + 1.03)], 0.17, WHITE, 0.30)
    arrow(p, [(0.20, y0 + 0.78), (0.20, y0 + 0.14)], 0.10, RED, 0.20)
    return 0.0


def adv_one_way(c, st):                        # 2: 810
    empty(c)
    p = Pen(c)
    panel(p, 1.5, 0.62)
    d = -1 if st == "Left" else 1
    arrow(p, [(-0.55 * d, 0.42), (0.58 * d, 0.42)], 0.09, WHITE, 0.20)
    p.text(0, 0.17, "ONE WAY", 0.17, WHITE)
    return 0.0


def adv_ramp(c, st):                           # 3: 814.2 / 814.4
    empty(c)
    p = Pen(c)
    panel(p, 1.0, 1.0)
    q = Pen(c, mirror=(st == "Ramp up"))
    q.fill([(-0.40, 0.34), (0.40, 0.34), (-0.40, 0.52)], WHITE)       # the ramp
    pic_person(q.at(-0.22, 0.68, 0.9))
    pic_wheelchair(q.at(0.18, 0.56, 0.9))
    p.text(0, 0.23, "50 yards", 0.10, WHITE)
    arrow(p, [(-0.12, 0.10), (0.14, 0.10)], 0.035, WHITE, 0.07)
    return 0.0


def adv_steps(c, st):                          # 4: 814.1 / 814.3
    empty(c)
    p = Pen(c)
    panel(p, 1.0, 1.0)
    q = Pen(c, mirror=(st == "Steps up"))
    pts = [(-0.40, 0.14)]
    for k in range(5):
        x, y = -0.40 + 0.16 * k, 0.14 + 0.09 * (k + 1)
        pts += [(x, y), (x + 0.16, y)]
    pts += [(0.40, 0.14)]
    q.fill(pts, WHITE)
    pic_person(q.at(0.0, 0.57, 1.0))                     # standing on the middle step
    return 0.0


def adv_no_through(c, st):                     # 5: 816
    empty(c)
    p = Pen(c)
    y0 = plate_below(p, ["Except", "cycles"], 0.75, 0.40) if st == "Except cycles" else 0.0
    panel(p, 0.8, 0.8, y0)
    no_through_t(p, 0, y0 + 0.40, 1.05)
    return 0.0


def adv_street(c, st):                         # 6: 816.1
    empty(c)
    p = Pen(c)
    pts, b = rounded(2.4, 0.72, 0.05)
    p.fill(pts, WHITE, b)
    p.line(pts, 0.035, BLACK, b, closed=True)
    text_block(p, ["STREET", "NAME"], 0.66, 0.06, 1.45, BLACK, 0.24, cx=-0.35)
    p.rect(0.62, 0.03, 1.17, 0.69, BLUE)
    no_through_t(p, 0.895, 0.36, 0.9)
    return 0.0


def adv_no_through_junction(c, st):            # 7: 817
    empty(c)
    p = Pen(c)
    panel(p, 1.05, 0.95)
    q = Pen(c, mirror=st.endswith("right"))
    if st.startswith("Side road"):
        q.rect(0.06, 0.08, 0.28, 0.87, WHITE)                            # the road ahead
        a = math.radians(145)
        ux, uy = math.cos(a), math.sin(a)
        x0, y0, L = 0.10, 0.45, 0.38
        nx, ny = -uy * 0.11, ux * 0.11
        q.fill([(x0 + nx, y0 + ny), (x0 + L * ux + nx, y0 + L * uy + ny),
                (x0 + L * ux - nx, y0 + L * uy - ny), (x0 - nx, y0 - ny)], WHITE)
        ex, ey = x0 + L * ux, y0 + L * uy                                 # red end of the side road
        q.fill([(ex + nx * 1.6, ey + ny * 1.6), (ex + 0.13 * ux + nx * 1.6, ey + 0.13 * uy + ny * 1.6),
                (ex + 0.13 * ux - nx * 1.6, ey + 0.13 * uy - ny * 1.6), (ex - nx * 1.6, ey - ny * 1.6)], RED)
    else:
        q.rect(-0.11, 0.08, 0.11, 0.50, WHITE)
        q.rect(-0.42, 0.50, 0.30, 0.72, WHITE)
        q.rect(0.30, 0.44, 0.42, 0.78, RED)
    return 0.0


SINGLE_TRACK = {"With passing places": ["Single", "track", "road", "with", "passing", "places"],
                "No passing places": ["Single", "track", "road", "No", "passing", "places for", "½ mile"],
                "Use passing places": ["Single", "track", "road", "Use", "passing", "places", "to permit", "overtaking"]}


def adv_single_track(c, st):                   # 8: 821
    empty(c)
    p = Pen(c)
    panel(p, 0.75, 1.30)
    text_block(p, SINGLE_TRACK[st], 1.22, 0.08, 0.60, WHITE, 0.15)
    return 0.0


def adv_passing(c, st):                        # 9: 822
    empty(c)
    p = Pen(c)
    pts, b = rounded(1.0, 1.0, 0.05)
    p.fill(pts, WHITE, b)
    p.line(pts, 0.015, BLACK, b, closed=True)
    pts, b = rounded(0.92, 0.92, 0.035, y0=0.04)
    p.line(pts, 0.03, BLACK, b, closed=True)
    text_block(p, ["PASSING", "PLACE"], 0.78, 0.22, 0.80, BLACK, 0.17)
    return 0.0


def adv_tunnel(c, st):                         # 10: 892 / 893
    empty(c)
    p = Pen(c)
    if st == "Motorway":
        panel(p, 2.1, 0.62)
        col = WHITE
    else:
        pts, b = rounded(2.1, 0.62, 0.05)
        p.fill(pts, WHITE, b)
        p.line(pts, 0.035, BLACK, b, closed=True)
        col = BLACK
    p.text(0, 0.42, "NAME TUNNEL", 0.17, col)
    p.text(0, 0.17, "Length 1¼ miles", 0.15, col)
    return 0.0


MILES = {"Half mile": "½ mile", "Quarter mile": "¼ mile"}   # type names stay plain ASCII


def adv_dual_ahead(c, st):                     # 11: 818.1
    empty(c)
    p = Pen(c)
    panel(p, 1.45, 1.0)
    text_block(p, ["Dual", "carriageway", MILES.get(st, st) + " ahead"], 0.92, 0.08, 1.25, WHITE, 0.20)
    return 0.0


def adv_dual_for(c, st):                       # 12: 818.1A
    empty(c)
    p = Pen(c)
    panel(p, 1.3, 0.75)
    text_block(p, ["Dual", "carriageway", "for " + MILES.get(st, st)], 0.68, 0.07, 1.12, WHITE, 0.17)
    return 0.0


HARD_SHOULDER = {"400 yards ahead": ["No hard", "shoulder", "400 yards", "ahead"],
                 "For 400 yards": ["No hard", "shoulder for", "400 yards"],
                 "For 400 yds": ["No hard", "shoulder", "for", "400 yds"]}


def adv_hard_shoulder(c, st):                  # 13: 820.1
    empty(c)
    p = Pen(c)
    panel(p, 0.85, 0.95)
    text_block(p, HARD_SHOULDER[st], 0.88, 0.08, 0.72, WHITE, 0.15)
    return 0.0


def lane_panel(p):
    panel(p, 1.0, 1.65)
    p.line([(-0.43, 0.30), (0.43, 0.30)], 0.025, WHITE)
    p.text(0, 0.17, "200 yards", 0.13, WHITE)


def adv_lane_gain(c, st):                      # 14: 873 / 874
    empty(c)
    p = Pen(c)
    lane_panel(p)
    q = Pen(c, mirror=st.endswith("Right"))
    for x in (0.12, 0.32):
        arrow(q, [(x, 0.38), (x, 1.52)], 0.06, WHITE, 0.14)
    if st.startswith("873"):
        q.line([(-0.06, 0.70), (-0.06, 0.95)], 0.025, WHITE)
        q.line([(-0.06, 1.10), (-0.06, 1.35)], 0.025, WHITE)
        arrow(q, [(-0.34, 0.38), (-0.30, 0.90), (-0.24, 1.52)], 0.06, WHITE, 0.14)
    else:
        for y in (0.38, 0.66):                           # two lanes joining at an angle
            arrow(q, [(-0.42, y), (-0.42 + 0.30, y + 0.63)], 0.06, WHITE, 0.14)
    return 0.0


def adv_lane_drop(c, st):                      # 15: 872.1
    empty(c)
    p = Pen(c)
    lane_panel(p)
    q = Pen(c, mirror=st.startswith("Right"))
    for x in (0.02, 0.28):
        arrow(q, [(x, 0.38), (x, 1.52)], 0.07, WHITE, 0.15)
    arrow(q, [(-0.30, 0.38), (-0.30, 0.80), (-0.10, 1.12)], 0.07, WHITE, 0.15)
    return 0.0


ADVISORY = [
    (1, "Priority Over Oncoming", ["Priority over oncoming", "End"], adv_priority),
    (2, "One Way Pedestrians", ["Left", "Right"], adv_one_way),
    (3, "Ramped Access", ["Ramp down", "Ramp up"], adv_ramp),
    (4, "Stepped Access", ["Steps down", "Steps up"], adv_steps),
    (5, "No Through Road", ["Standard", "Except cycles"], adv_no_through),
    (6, "No Through Road Street Name", None, adv_street),
    (7, "No Through Road Junction Ahead", ["Side road left", "Side road right", "T junction left",
                                           "T junction right"], adv_no_through_junction),
    (8, "Single Track Road", list(SINGLE_TRACK), adv_single_track),
    (9, "Passing Place", None, adv_passing),
    (10, "Tunnel Name", ["Motorway", "All-purpose road"], adv_tunnel),
    (11, "Dual Carriageway Ahead", ["2 miles", "1 mile", "Half mile"], adv_dual_ahead),
    (12, "Dual Carriageway For", ["Half mile", "Quarter mile"], adv_dual_for),
    (13, "No Hard Shoulder", list(HARD_SHOULDER), adv_hard_shoulder),
    (14, "Lane Gain", ["873 Left", "873 Right", "874 Left", "874 Right"], adv_lane_gain),
    (15, "Lane Drop", ["Left lane ends", "Right lane ends"], adv_lane_drop),
]


# ------------------------------------------------ Schedule 11 Part 2, items 16 to 29
GREEN_P = "0,112,60"           # primary route green


def hatch_strip(p, x0, x1, y0, y1, color=WHITE):
    """The hatched centre strip of the overtaking lane signs."""
    p.line([(x0, y0), (x0, y1)], 0.025, color)
    p.line([(x1, y0), (x1, y1)], 0.025, color)
    y = y0 + 0.04
    while y + (x1 - x0) < y1:
        p.line([(x0, y), (x1, y + (x1 - x0))], 0.025, color)
        y += 0.12


def band(p, w, text, h=0.26, color=WHITE):
    """The legend along the bottom of a lane sign, under a dividing line."""
    p.line([(-w / 2 + 0.06, h), (w / 2 - 0.06, h)], 0.025, color)
    p.text(0, h / 2 + 0.015, text, 0.13, color)


def adv_overtake_ahead(c, st):                 # 16: 887
    empty(c)
    p = Pen(c)
    panel(p, 1.2, 1.0)
    text_block(p, ["Overtaking", "lane", MILES.get(st, st), "ahead"], 0.93, 0.07, 1.0, WHITE, 0.20)
    return 0.0


def adv_overtake_for(c, st):                   # 17: 888
    empty(c)
    p = Pen(c)
    panel(p, 1.3, 1.25, bg=GREEN_P)
    band(p, 1.3, "For " + MILES.get(st, st))
    for x in (-0.46, -0.20):
        arrow(p, [(x, 0.34), (x, 1.15)], 0.06, WHITE, 0.14)
    p.line([(-0.33, 0.45), (-0.33, 0.62)], 0.02, WHITE)
    p.line([(-0.33, 0.80), (-0.33, 0.97)], 0.02, WHITE)
    hatch_strip(p, -0.04, 0.16, 0.34, 1.16)
    arrow(p, [(0.40, 1.15), (0.40, 0.34)], 0.06, WHITE, 0.14)
    return 0.0


def adv_one_lane(c, st):                       # 18: 889
    empty(c)
    p = Pen(c)
    panel(p, 1.3, 1.0, bg=GREEN_P)
    arrow(p, [(-0.40, 0.10), (-0.40, 0.90)], 0.06, WHITE, 0.14)
    hatch_strip(p, -0.22, -0.02, 0.08, 0.92)
    for x in (0.18, 0.44):
        arrow(p, [(x, 0.90), (x, 0.10)], 0.06, WHITE, 0.14)
    p.line([(0.31, 0.25), (0.31, 0.42)], 0.02, WHITE)
    p.line([(0.31, 0.60), (0.31, 0.77)], 0.02, WHITE)
    return 0.0


def adv_overtake_ends(c, st, dual=False):      # 19: 890, 20: 891
    empty(c)
    p = Pen(c)
    panel(p, 1.3, 1.35, bg=GREEN_P)
    band(p, 1.3, st)
    arrow(p, [(-0.42, 0.34), (-0.42, 1.25)], 0.06, WHITE, 0.14)
    arrow(p, [(-0.12, 0.34), (-0.12, 0.70), (-0.30, 0.98)], 0.06, WHITE, 0.14)
    if dual:   # the central reservation of the dual carriageway ahead
        p.fill([(0.06, 0.34), (0.20, 0.34), (0.20, 1.27), (0.02, 1.27), (0.02, 0.90), (0.06, 0.80)], WHITE)
    else:
        hatch_strip(p, 0.04, 0.20, 0.34, 1.26)
    arrow(p, [(0.42, 1.25), (0.42, 0.34)], 0.06, WHITE, 0.14)
    return 0.0


def adv_countdown(c, st):                      # 21: 823 / 824 / 825
    empty(c)
    p = Pen(c)
    panel(p, 0.70, 1.20)
    n = {"300 yards": 3, "200 yards": 2, "100 yards": 1}[st]
    for k in range(n):
        y = 0.40 + 0.22 * k + (0.22 if n == 1 else 0.0)
        p.fill([(-0.29, y + 0.20), (-0.29, y + 0.31), (0.29, y + 0.03), (0.29, y - 0.08)], WHITE)
    return 0.0


def lane_arrow(p, x, kind, y0, y1, color=BLACK, w=0.05):
    """An ahead arrow, a turn arrow, or an ahead arrow with a turning branch."""
    if kind in ("ahead", "ahead+right", "ahead+left"):
        arrow(p, [(x, y0), (x, y1)], w, color, 0.13)
    if kind in ("right", "left", "ahead+right", "ahead+left"):
        d = 1 if kind.endswith("right") else -1
        ym = y0 + (y1 - y0) * 0.55
        start = (x, ym - 0.12) if kind.startswith("ahead") else (x, y0)
        arrow(p, [start, (x, ym), (x + 0.05 * d, ym + 0.10), (x + 0.24 * d, ym + 0.10)], w, color, 0.12)


LANES = {"Ahead and right turn": ["ahead", "right"],
         "Ahead and ahead-right": ["ahead", "ahead+right"],
         "Four lanes except buses": ["left", "ahead", "ahead", "right"]}


def adv_lanes(c, st):                          # 22: 877
    empty(c)
    p = Pen(c)
    lanes = LANES[st]
    lw = 0.55
    w, h = lw * len(lanes) + 0.12, 0.95
    pts, b = rounded(w, h, 0.05)
    p.fill(pts, WHITE, b)
    p.line(pts, 0.035, BLACK, b, closed=True)
    x0 = -w / 2 + 0.06
    for k, kind in enumerate(lanes):
        cx = x0 + lw * (k + 0.5) - (0.08 if kind in ("right", "ahead+right") else 0.08 * (kind == "ahead+left") * -1)
        lane_arrow(p, cx, kind, 0.10, 0.82)
        if k:
            for y in (0.12, 0.42, 0.72):
                p.line([(x0 + lw * k, y), (x0 + lw * k, y + 0.16)], 0.025, BLACK)
    if st == "Four lanes except buses":
        p.rect(x0 + 0.10, 0.70, x0 + 0.30, 0.76, RED)
        p.text(x0 + 0.20, 0.84, "Except buses", 0.06, BLACK)
    return 0.0


UNSUITABLE = ["heavy goods vehicles", "articulated vehicles", "motor vehicles", "wide vehicles",
              "long vehicles", "buses", "trailers", "caravans", "HGVs"]


def adv_unsuitable(c, st):                     # 23: 820
    empty(c)
    p = Pen(c)
    words = "for " + st
    lines = ["Unsuitable"] + (plate_lines(words) if len(words) > 13 else [words])
    panel(p, 1.0, 0.30 + 0.16 * len(lines))
    text_block(p, lines, 0.22 + 0.16 * len(lines), 0.08, 0.86, WHITE, 0.13)
    return 0.0


def crossed_lorry(p, x, y, s):
    """The lorry symbol on a white tile, crossed through in red."""
    q = p.at(x, y, s)
    q.rect(-0.62, -0.40, 0.62, 0.40, WHITE)
    pic_lorry(q.at(0, 0.0, 0.95), fg=BLACK, bg=WHITE)
    q.line([(-0.55, -0.36), (0.55, 0.36)], 0.10, RED)


def adv_unsuitable_hgv(c, st):                 # 24: 820A
    empty(c)
    p = Pen(c)
    if st == "Symbol with arrow":
        panel(p, 0.80, 0.78)
        crossed_lorry(p, 0, 0.52, 0.48)
        arrow(p, [(-0.22, 0.17), (0.24, 0.17)], 0.06, WHITE, 0.12)
    else:
        lines = ["Unsuitable", "for HGVs"] if st == "Unsuitable for HGVs" else ["Unsuitable", "for heavy", "goods", "vehicles"]
        h = 0.62 + 0.15 * len(lines)
        panel(p, 1.0, h)
        crossed_lorry(p, 0, h - 0.30, 0.50)
        text_block(p, lines, h - 0.56, 0.07, 0.86, WHITE, 0.13)
    return 0.0


def adv_speed_check(c, st):                    # 25: 829.5
    empty(c)
    p = Pen(c)
    panel(p, 0.85, 1.05)
    text_block(p, ["POLICE", "Speed", "check", "area"], 0.97, 0.08, 0.70, WHITE, 0.17)
    p.line([(-0.36, 0.745), (0.36, 0.745)], 0.02, WHITE)
    return 0.0


POLICE_WAIT = {"Police vehicles only": ["Police", "vehicles", "only"],
               "Police patrol vehicles only": ["Police patrol", "vehicles", "only"],
               "Authorised vehicles only": ["Authorised", "vehicles", "only"]}


def adv_police_wait(c, st):                    # 26: 829.6
    empty(c)
    p = Pen(c)
    panel(p, 0.95, 0.70)
    text_block(p, POLICE_WAIT[st], 0.63, 0.07, 0.82, WHITE, 0.15)
    return 0.0


def pic_house(p, color=WHITE, bg=BLUE):
    p.rect(-0.22, -0.20, 0.22, 0.14, color)
    p.fill([(-0.28, 0.12), (0.28, 0.12), (0.0, 0.32)], color)
    for x, y in ((-0.12, 0.02), (0.04, 0.02), (-0.12, -0.12)):
        p.rect(x, y, x + 0.08, y + 0.07, bg)
    p.rect(0.05, -0.20, 0.13, -0.06, bg)


def home_zone(c, st, end=False):               # 27: 881, 28: 882
    empty(c)
    p = Pen(c)
    panel(p, 0.95, 1.55)
    p.line([(-0.40, 0.40), (0.40, 0.40)], 0.022, WHITE)
    if end:
        text_block(p, ["Home Zone", "ENDS"], 0.37, 0.06, 0.80, WHITE, 0.12)
    else:
        text_block(p, ["Place Name", "Home Zone"], 0.37, 0.06, 0.80, WHITE, 0.12)
    pic_car_front(p.at(-0.20, 1.20, 0.30), fg=WHITE, bg=BLUE)
    pic_house(p.at(0.20, 1.20, 0.75))
    pic_person(p.at(-0.20, 0.72, 0.85))
    pic_person(p.at(0.12, 0.64, 0.62))
    pic_person(p.at(0.30, 0.64, 0.62))
    if end:
        p.line([(-0.40, 0.46), (0.40, 1.48)], 0.09, RED)
    return 0.0


def adv_shared_space(c, st):                   # 29: 886
    empty(c)
    p = Pen(c)
    panel(p, 0.80, 1.30)
    pic_person(p.at(-0.18, 0.98, 0.62))
    pic_cycle(p.at(0.14, 0.96, 0.38), fg=WHITE)
    pic_car_front(p.at(0.0, 0.70, 0.40), fg=WHITE, bg=BLUE)
    p.line([(-0.33, 0.48), (0.33, 0.48)], 0.02, WHITE)
    text_block(p, ["Share", "space"], 0.45, 0.07, 0.65, WHITE, 0.15)
    return 0.0


ADVISORY += [
    (16, "Overtaking Lane Ahead", ["2 miles", "1 mile", "Half mile"], adv_overtake_ahead),
    (17, "Overtaking Lane For", ["2 miles", "1 mile"], adv_overtake_for),
    (18, "One Lane No Overtaking", None, adv_one_lane),
    (19, "Overtaking Lane Ends", ["300 yards", "200 yards", "100 yards"], adv_overtake_ends),
    (20, "Overtaking Lane Ends Dual", ["300 yards", "200 yards", "100 yards"],
     lambda c, st: adv_overtake_ends(c, st, dual=True)),
    (21, "Countdown Markers", ["300 yards", "200 yards", "100 yards"], adv_countdown),
    (22, "Lane Destination", list(LANES), adv_lanes),
    (23, "Unsuitable For", UNSUITABLE, adv_unsuitable),
    (24, "Unsuitable For HGVs", ["Symbol with arrow", "Unsuitable for HGVs", "Unsuitable for heavy goods vehicles"],
     adv_unsuitable_hgv),
    (25, "Police Speed Check", None, adv_speed_check),
    (26, "Police Waiting", list(POLICE_WAIT), adv_police_wait),
    (27, "Home Zone", None, home_zone),
    (28, "Home Zone End", None, lambda c, st: home_zone(c, st, end=True)),
    (29, "Shared Space", None, adv_shared_space),
]


# ------------------------------------------------ Schedule 11 Part 2, items 33 to 50
TIMES = ["Mon - Fri", "7 - 9 am", "4 - 6 pm"]


def white_sign(p, w, h, y0=0.0):
    pts, b = rounded(w, h, 0.05, y0=y0)
    p.fill(pts, WHITE, b)
    p.line(pts, 0.035, BLACK, b, closed=True)


def side_arrow(p, x, y, d, L=0.34, color=BLACK, w=0.05):
    arrow(p, [(x - d * L / 2, y), (x + d * L / 2, y)], w, color, 0.11)


def adv_buses_only(c, st):                     # 33: 953.3
    empty(c)
    p = Pen(c)
    panel(p, 1.25, 0.58)
    text_block(p, ["BUSES", "ONLY"], 0.52, 0.06, 1.05, WHITE, 0.19)
    return 0.0


def adv_bus_lane_junction(c, st):              # 34: 962
    empty(c)
    p = Pen(c)
    white_sign(p, 0.80, 1.10)
    d = {"Left": -1, "Right": 1}.get(st, 0)
    pic_bus(p.at(0, 0.92, 0.48, flip=(d == 1)), fg=BLACK)
    if d:
        side_arrow(p, 0, 0.72, d)
    text_block(p, ["Bus lanes" if not d else "Bus lane"] + TIMES, 0.64, 0.06, 0.66, BLACK, 0.12)
    return 0.0


def adv_cycle_lane_junction(c, st):            # 35: 962.1
    empty(c)
    p = Pen(c)
    white_sign(p, 0.80, 1.18)
    d = -1 if st == "Left" else 1
    pic_cycle(p.at(0, 1.00, 0.42), fg=BLACK)
    side_arrow(p, 0, 0.78, d)
    text_block(p, ["Cycle lane"] + TIMES, 0.68, 0.06, 0.66, BLACK, 0.12)
    return 0.0


def adv_contraflow(c, st):                     # 36: 962.2
    empty(c)
    p = Pen(c)
    white_sign(p, 0.95, 1.05)
    d = -1 if st == "Left" else 1
    pic_bus(p.at(0, 0.86, 0.62, flip=(d == 1)), fg=BLACK)
    pic_cycle(p.at(0, 0.62, 0.30), fg=BLACK)
    side_arrow(p, 0, 0.45, d)
    text_block(p, ["Bus and", "cycle lane"], 0.36, 0.06, 0.80, BLACK, 0.13)
    return 0.0


def lane_diagram(p, w, top, y0):
    """The kerb line and dashed diagonal of the with-flow lane signs."""
    x1 = w / 2 - 0.18
    p.line([(x1, y0 + 0.02), (x1, top - 0.04)], 0.035, WHITE)
    x, y, dx, dy = -w / 2 + 0.10, y0 + 0.05, (x1 - 0.06 - (-w / 2 + 0.10)), (top - y0) * 0.55
    for k in range(5):
        f0, f1 = k / 5, k / 5 + 0.12
        p.line([(x + dx * f0, y + dy * f0), (x + dx * f1, y + dy * f1)], 0.035, WHITE)


def adv_with_flow_bus(c, st):                  # 37: 958
    empty(c)
    p = Pen(c)
    panel(p, 0.85, 1.65)
    p.line([(-0.38, 0.42), (0.38, 0.42)], 0.022, WHITE)
    text_block(p, TIMES[:1] + ["7 - 10 am", "4.00 - 6.30 pm"], 0.39, 0.05, 0.72, WHITE, 0.09)
    lane_diagram(p, 0.85, 1.58, 0.44)
    pic_bus(p.at(-0.14, 1.47, 0.36), fg=WHITE, bg=BLUE)
    p.text(-0.12, 1.31, "authorised", 0.065, WHITE)
    p.text(-0.12, 1.24, "vehicles", 0.065, WHITE)
    pic_motorcycle(p.at(-0.24, 1.12, 0.16), fg=WHITE, bg=BLUE)
    pic_cycle(p.at(-0.04, 1.12, 0.16), fg=WHITE)
    p.text(-0.22, 1.02, "taxi", 0.065, WHITE)
    return 0.0


def adv_with_flow_cycle(c, st):                # 38: 958.1
    empty(c)
    p = Pen(c)
    panel(p, 1.05, 1.30)
    p.line([(-0.48, 0.42), (0.48, 0.42)], 0.022, WHITE)
    text_block(p, TIMES[:1] + ["7 - 10 am", "4.00 - 6.30 pm"], 0.39, 0.05, 0.90, WHITE, 0.10)
    lane_diagram(p, 1.05, 1.24, 0.44)
    pic_cycle(p.at(-0.18, 1.06, 0.40), fg=WHITE)
    return 0.0


def adv_cycle_route_number(c, st):             # 39: 2602.2
    empty(c)
    p = Pen(c)
    panel(p, 0.42, 0.50)
    pic_cycle(p.at(0, 0.36, 0.30), fg=WHITE)
    col = RED if st == "National" else BLUE
    pts, b = rounded(0.22, 0.17, 0.02, y0=0.06)
    p.fill(pts, col, b)
    p.line(pts, 0.012, WHITE, b, closed=True)
    p.text(0, 0.145, "14", 0.10, WHITE)
    return 0.0


LOOK = {"Look right": "LOOK RIGHT", "Look both ways": "LOOK BOTH WAYS", "Look left": "LOOK LEFT"}


def look_sign(c, st, title, pics):             # 40 to 43
    """Title at the top, the pictograms in the middle, LOOK ... at the bottom."""
    empty(c)
    p = Pen(c)
    both = st == "Look both ways"
    tl = [title] if len(title) < 12 else ["BUS AND", "CYCLE LANES" if both else "CYCLE LANE"]
    if both and len(tl) == 1 and title.endswith("LANE"):
        tl = [title + "S"]
    look = ["LOOK BOTH", "WAYS"] if both else [LOOK[st]]
    th, lh, m = 0.065, 0.09, 0.08
    pic_h = 0.20 if len(pics) == 1 else 0.30
    h = 2 * m + lh * (len(tl) + len(look)) + pic_h + 0.06
    panel(p, 0.80, h)
    for k, t in enumerate(tl):
        p.text(0, h - m - lh * (k + 0.5), t, th, WHITE)
    for k, t in enumerate(look):
        p.text(0, m + lh * (len(look) - k - 0.5), t, th, WHITE)
    lo, hi = m + lh * len(look) + 0.03, h - m - lh * len(tl) - 0.03
    flip = st == "Look left"
    n = len(pics)
    for k, (fn, sc, is_bus) in enumerate(pics):
        yy = hi - (hi - lo) * (k + 0.5) / n
        fn(p.at(0, yy, sc, flip=(not flip) if is_bus else flip))
    return 0.0


def adv_look_bus(c, st):                       # 40: 963
    return look_sign(c, st, "BUS LANE", [(lambda q: pic_bus(q, fg=WHITE, bg=BLUE), 0.32, True)])


def adv_look_cycle(c, st):                     # 41: 963.1
    return look_sign(c, st, "CYCLE LANE", [(lambda q: pic_cycle(q, fg=WHITE), 0.30, False)])


def adv_look_bus_cycle(c, st):                 # 42: 963.2
    return look_sign(c, st, "BUS AND CYCLE LANE", [(lambda q: pic_bus(q, fg=WHITE, bg=BLUE), 0.26, True),
                                                    (lambda q: pic_cycle(q, fg=WHITE), 0.22, False)])


def adv_look_tram(c, st):                      # 43: 963.3
    return look_sign(c, st, "TRAMWAY", [(lambda q: pic_tram(q, fg=WHITE, bg=BLUE), 0.32, False)])


def adv_cycle_route(c, st):                    # 44: 967
    empty(c)
    p = Pen(c)
    panel(p, 0.75, 0.60)
    pic_cycle(p.at(0, 0.36, 0.60), fg=WHITE)
    return 0.0


def adv_end_cycle_route(c, st):                # 45: 965
    empty(c)
    p = Pen(c)
    panel(p, 0.80, 0.95)
    p.text(0, 0.80, "END OF", 0.11, WHITE)
    pic_cycle(p.at(0, 0.53, 0.50), fg=WHITE)
    p.text(0, 0.16, "ROUTE", 0.11, WHITE)
    return 0.0


DISMOUNT = {"Cyclists dismount": ["CYCLISTS", "DISMOUNT"],
            "Cyclists rejoin carriageway": ["CYCLISTS REJOIN", "CARRIAGEWAY"],
            "Cyclists rejoin carriageway 3 lines": ["CYCLISTS", "REJOIN", "CARRIAGEWAY"]}


def adv_cyclists_dismount(c, st):              # 46: 966
    empty(c)
    p = Pen(c)
    lines = DISMOUNT[st]
    w = 0.30 + 0.062 * max(len(l) for l in lines)
    h = 0.12 + 0.13 * len(lines)
    panel(p, w, h)
    text_block(p, lines, h - 0.05, 0.05, w - 0.12, WHITE, 0.09)
    return 0.0


def p_tile(p, x, y, s):
    q = p.at(x, y, s)
    pts, b = rounded(1.0, 1.0, 0.06, y0=-0.5)
    q.fill(pts, BLUE, b)
    pts, b = rounded(0.9, 0.9, 0.04, y0=-0.45)
    q.line(pts, 0.04, WHITE, b, closed=True)
    q.text(0, 0, "P", 0.72, WHITE)


def cycle_tile(p, x, y, w, h):
    pts, b = rounded(w, h, 0.03, x0=x - w / 2, y0=y - h / 2)
    p.fill(pts, WHITE, b)
    p.line(pts, 0.025, BLACK, b, closed=True)
    pic_cycle(p.at(x, y, h * 0.8), fg=BLACK)


def adv_cycle_parking(c, st):                  # 47: 968 / 968.1
    empty(c)
    p = Pen(c)
    if st == "Side by side":
        p_tile(p, -0.40, 0.25, 0.42)
        cycle_tile(p, 0.18, 0.25, 0.62, 0.42)
    else:
        p_tile(p, 0, 0.62, 0.62)
        cycle_tile(p, 0, 0.18, 0.62, 0.36)
    return 0.0


def adv_taxi_rank(c, st):                      # 48: 857.1
    empty(c)
    p = Pen(c)
    panel(p, 1.55, 1.25)
    p.line([(-0.72, 1.02), (0.72, 1.02)], 0.022, WHITE)
    p.text(0, 1.11, st, 0.13, WHITE)
    pts, b = rounded(1.30, 0.80, 0.03, y0=0.12)
    p.fill(pts, WHITE, b)
    return 0.0


def adv_distance(c, st):                       # 49: 2934
    empty(c)
    p = Pen(c)
    panel(p, 1.05, 0.62)
    text_block(p, st.rsplit(" ", 1), 0.56, 0.06, 0.92, WHITE, 0.12)      # "Keep your" / "distance"
    return 0.0


def adv_keep_apart(c, st):                     # 50: 2933
    empty(c)
    p = Pen(c)
    panel(p, 1.35, 1.15)
    text_block(p, ["Keep apart", "2 chevrons"], 1.08, 0.74, 1.15, WHITE, 0.13)
    # the road in perspective: edges narrowing to the horizon, two chevrons, a car ahead
    def half(y):                              # half the road width at height y
        return 0.52 - (y - 0.08) * 0.95
    p.line([(-half(0.08), 0.08), (-half(0.52), 0.52)], 0.025, WHITE)
    p.line([(half(0.08), 0.08), (half(0.52), 0.52)], 0.025, WHITE)
    for y in (0.14, 0.34):
        w = half(y) * 0.80
        p.line([(-w, y), (0, y + w * 0.45), (w, y)], 0.04 * (w / 0.4) ** 0.5, WHITE)
    pic_car_front(p.at(0, 0.58, 0.14), fg=WHITE, bg=BLUE)
    return 0.0


ADVISORY += [
    (33, "Buses Only", None, adv_buses_only),
    (34, "Bus Lane At Junction", ["Left", "Right", "Both ways"], adv_bus_lane_junction),
    (35, "Cycle Lane At Junction", ["Left", "Right"], adv_cycle_lane_junction),
    (36, "Contraflow Bus And Cycle Lane", ["Left", "Right"], adv_contraflow),
    (37, "With-flow Bus Lane Ahead", None, adv_with_flow_bus),
    (38, "With-flow Cycle Lane Ahead", None, adv_with_flow_cycle),
    (39, "Cycle Route Number", ["National", "Regional"], adv_cycle_route_number),
    (40, "Look Bus Lane", list(LOOK), adv_look_bus),
    (41, "Look Cycle Lane", list(LOOK), adv_look_cycle),
    (42, "Look Bus And Cycle Lane", list(LOOK), adv_look_bus_cycle),
    (43, "Look Tramway", list(LOOK), adv_look_tram),
    (44, "Cycle Route On Carriageway", None, adv_cycle_route),
    (45, "End Of Cycle Route", None, adv_end_cycle_route),
    (46, "Cyclists Dismount", list(DISMOUNT), adv_cyclists_dismount),
    (47, "Cycle Parking", ["Side by side", "Stacked"], adv_cycle_parking),
    (48, "Taxi Rank Information", ["Stand for 3 taxis"], adv_taxi_rank),
    (49, "Keep Your Distance", ["Keep your distance", "Check your distance"], adv_distance),
    (50, "Keep Apart 2 Chevrons", None, adv_keep_apart),
]


# ------------------------------------- Schedule 11 Part 2, items 55-57, 63-70 and 72-74
def pic_camera(p, fg=BLACK, bg=WHITE):
    """Speed / traffic camera, lens to the left."""
    pts, b = rounded(0.70, 0.46, 0.06, y0=-0.24)
    p.fill(pts, fg, b)
    p.rect(0.18, 0.22, 0.34, 0.32, fg)                       # flash on top
    p.disc(-0.08, -0.01, 0.17, bg)
    p.disc(-0.08, -0.01, 0.10, fg)
    p.rect(0.12, 0.04, 0.28, 0.14, bg)


def pic_phone(p, fg=BLACK):
    """Telephone handset: a curved grip with the ear and mouth pieces to the right."""
    p.line([(-0.02, 0.30), (-0.02, -0.30)], 0.11, fg, bulges=[0.45, 0])
    p.fill([(-0.06, 0.20), (0.20, 0.24), (0.22, 0.40), (-0.02, 0.42)], fg)
    p.fill([(-0.06, -0.20), (0.20, -0.24), (0.22, -0.40), (-0.02, -0.42)], fg)


def p_letter(p, x, y, s, color=WHITE):
    p.text(x, y, "P", s, color)


def sos_tile(p, x, y, s):
    q = p.at(x, y, s)
    pts, b = rounded(1.0, 1.0, 0.08, y0=-0.5)
    q.fill(pts, ORANGE, b)
    pic_phone(q.at(0.16, -0.04, 0.85))
    q.rect(-0.44, 0.12, -0.06, 0.38, BLACK)
    q.text(-0.25, 0.25, "SOS", 0.15, ORANGE)


def adv_parking_distance(c, st):               # 55: 2501
    empty(c)
    p = Pen(c)
    panel(p, 0.70, 0.95)
    p_letter(p, 0, 0.58, 0.55)
    p.text(0, 0.16, MILES.get(st, st), 0.14, WHITE)
    return 0.0


def adv_parking(c, st):                        # 56: 801
    empty(c)
    p = Pen(c)
    panel(p, 1.0, 1.0)
    p_letter(p, 0, 0.50, 0.78)
    return 0.0


def adv_sos_ahead(c, st):                      # 57: 2713.1
    empty(c)
    p = Pen(c)
    if st == "Parking and SOS":
        panel(p, 1.10, 0.85)
        p_letter(p, -0.26, 0.58, 0.38)
        sos_tile(p, 0.22, 0.58, 0.36)
    elif st == "Parking above SOS":
        panel(p, 0.70, 1.25)
        p_letter(p, 0, 1.00, 0.36)
        sos_tile(p, 0, 0.58, 0.38)
    else:
        panel(p, 0.70, 0.85)
        sos_tile(p, 0, 0.58, 0.38)
    p.text(0, 0.29, "½ mile", 0.11, WHITE)
    arrow(p, [(0.16, 0.12), (-0.18, 0.12)], 0.045, WHITE, 0.09)
    return 0.0


def adv_signal_cameras(c, st):                 # 63: 878
    empty(c)
    p = Pen(c)
    if st == "Portrait":
        white_sign(p, 0.75, 0.95)
        pic_camera(p.at(0, 0.70, 0.55))
        text_block(p, ["Traffic", "signal", "cameras"], 0.48, 0.06, 0.62, BLACK, 0.12)
    else:
        white_sign(p, 1.25, 0.62)
        pic_camera(p.at(0.36, 0.31, 0.60))
        text_block(p, ["Traffic", "signal", "cameras"], 0.55, 0.07, 0.62, BLACK, 0.12, cx=-0.20)
    return 0.0


def camera_panel(p, w, h):
    panel(p, w, h)
    s = w * 0.55
    pts, b = rounded(s, s * 0.80, 0.03, y0=h - 0.08 - s * 0.80)
    p.fill(pts, WHITE, b)
    pic_camera(p.at(0, h - 0.08 - s * 0.40, s * 0.95))
    return h - 0.12 - s * 0.80


def adv_camera_30(c, st):                      # 64: 880
    empty(c)
    p = Pen(c)
    top = camera_panel(p, 0.70, 1.20)
    r = min(0.29, top / 2 - 0.03)
    cy = top / 2 + 0.02
    p.disc(0, cy, r, RED)
    p.disc(0, cy, r * 0.78, WHITE)
    p.text(0, cy, "30", r * 0.85, BLACK)
    return 0.0


def adv_camera_nsl(c, st):                     # 65: 880.1
    empty(c)
    p = Pen(c)
    top = camera_panel(p, 0.80, 1.40)
    r = min(0.34, top / 2 - 0.03)
    cy = top / 2 + 0.02
    national_face(p, 0, cy, 2 * r, False)        # diagram 671: the band rises to the right
    return 0.0


HOSPITAL = {"No A and E": (BLUE, ["No A & E"]), "A and E not 24 hrs": (RED, ["A & E", "not 24 hrs"]),
            "Minor injury unit not 24 hrs": (RED, ["Minor injury", "unit", "not 24 hrs"])}


def adv_hospital(c, st):                       # 66: 827.1 to 827.3
    empty(c)
    p = Pen(c)
    col, lines = HOSPITAL[st]
    h = 0.62 + 0.11 * len(lines)
    panel(p, 0.62, h, bg=col)
    p.text(0, h - 0.27, "H", 0.40, WHITE)
    text_block(p, lines, 0.07 + 0.11 * len(lines), 0.06, 0.52, WHITE, 0.08)
    return 0.0


def adv_keep_crossing_clear(c, st):            # 67: 775
    empty(c)
    p = Pen(c)
    white_sign(p, 1.30, 0.78)
    text_block(p, ["KEEP", "CROSSING", "CLEAR"], 0.72, 0.06, 1.12, BLACK, 0.17)
    return 0.0


PHONE_FIRST = {"Long low vehicles": ["DRIVERS OF LONG", "LOW VEHICLES"],
               "Large or slow vehicles": ["DRIVERS OF LARGE", "OR SLOW VEHICLES"]}


def adv_phone_first(c, st):                    # 68: 783
    empty(c)
    p = Pen(c)
    panel(p, 1.30, 0.62)
    text_block(p, PHONE_FIRST[st], 0.56, 0.28, 1.15, WHITE, 0.10)
    text_block(p, ["phone", "before crossing"], 0.27, 0.06, 1.15, WHITE, 0.09)
    return 0.0


def adv_crossing_name(c, st):                  # 69: 785.1
    empty(c)
    p = Pen(c)
    panel(p, 1.40, 1.25)
    p.line([(-0.63, 0.80), (0.63, 0.80)], 0.025, WHITE)
    text_block(p, ["NAME", "CROSSING"], 1.18, 0.83, 1.20, WHITE, 0.15)
    text_block(p, ["TO CONTACT", "RAILWAY", "phone", "020 8123 4567"], 0.77, 0.06, 1.20, WHITE, 0.13)
    return 0.0


PARK_PHONE = {"Park here and use phone": ["PARK HERE", "AND USE", "PHONE"],
              "Phone at crossing": ["PARK HERE", "AND USE", "PHONE AT", "CROSSING"]}


def adv_park_phone(c, st):                     # 70: 786
    empty(c)
    p = Pen(c)
    lines = PARK_PHONE[st]
    h = 0.14 + 0.16 * len(lines)
    white_sign(p, 1.10, h)
    text_block(p, lines, h - 0.06, 0.06, 0.95, BLACK, 0.12)
    return 0.0


def adv_phone_direction(c, st):                # 72: 788
    empty(c)
    p = Pen(c)
    sos = st.startswith("SOS")
    d = -1 if st.endswith("left") else 1
    h = 1.15 if sos else 0.95
    pts, b = rounded(0.62, h, 0.05)
    p.fill(pts, YELLOW, b)
    pts, b = rounded(0.55, h - 0.07, 0.035, y0=0.035)
    p.line(pts, 0.022, BLACK, b, closed=True)
    pic_phone(p.at(0.02, h - 0.33, 0.62))
    if sos:
        p.text(0, 0.38, "SOS", 0.14, BLACK)
    arrow(p, [(-0.17 * d, 0.17), (0.19 * d, 0.17)], 0.05, BLACK, 0.10)
    return 0.0


def adv_pass_either_side(c, st):               # 73: 611
    empty(c)
    p = Pen(c)
    p.disc(0, 0.50, 0.50, BLUE)
    p.ring(0, 0.50, 0.46, 0.02, WHITE)
    for d in (-1, 1):                         # arrows down to the left and to the right
        arrow(p, [(0.0, 0.80), (0.0, 0.66), (0.22 * d, 0.24)], 0.08, WHITE, 0.15)
    return 0.0


def adv_premises(c, st):                       # 74: 833 to 836
    empty(c)
    p = Pen(c)
    panel(p, 0.80, 0.60)
    text_block(p, st.upper().split(" ") if " " in st else [st.upper()], 0.54, 0.06, 0.66, WHITE,
               0.24 if " " not in st else 0.15)
    return 0.0


ADVISORY += [
    (55, "Parking Ahead", ["1 mile", "Half mile", "Quarter mile"], adv_parking_distance),
    (56, "Parking Place", None, adv_parking),
    (57, "Emergency Telephone Ahead", ["Parking and SOS", "Parking above SOS", "SOS only"], adv_sos_ahead),
    (63, "Traffic Signal Cameras", ["Portrait", "Landscape"], adv_signal_cameras),
    (64, "Speed Camera 30", None, adv_camera_30),
    (65, "Speed Camera National Limit", None, adv_camera_nsl),
    (66, "Hospital Ahead", list(HOSPITAL), adv_hospital),
    (67, "Keep Crossing Clear", None, adv_keep_crossing_clear),
    (68, "Phone Before Crossing", list(PHONE_FIRST), adv_phone_first),
    (69, "Level Crossing Name", None, adv_crossing_name),
    (70, "Park Here And Use Phone", list(PARK_PHONE), adv_park_phone),
    (72, "Telephone Direction", ["Telephone left", "Telephone right", "SOS left", "SOS right"], adv_phone_direction),
    (73, "Pass Either Side", None, adv_pass_either_side),
    (74, "Premises Entry And Exit", ["In", "Out", "No exit", "No entry"], adv_premises),
]


# ------------------------- speed limits: TSRGD 2016 Schedule 10 Part 2, items 1 to 8
# Measured in millimetres from the DfT working drawings P670 to P675 (676 from TSM
# chapter 3, figure 8-6), then drawn so that a 600 mm sign is 1.6 units, like the
# other circular signs. The letters are outlines taken from the Transport fonts, so
# these signs look the same where the fonts are not installed; to run this again the
# fonts must be.
MM = 1.6 / 600
GREY = "150,150,150"
SPEEDS = ["30", "20", "40", "50", "60", "70", "10", "15"]
REPEATERS = {"20 repeater (300mm)": 0.5, "30 repeater (300mm)": 0.5, "40 repeater (300mm)": 0.5,
             "50 repeater (450mm)": 0.75, "Repeater (450mm)": 0.75}      # TSM chapter 3, table 8-4
MINIMUM = ["30", "20", "40", "50"]
ZONE_ENDS = ["30", "40", "50", "60", "National"]
_fonts = {}


def letters(p, x, y, txt, xh, color=BLACK, bg=WHITE, weight="Heavy"):
    """Transport letters with the middle of their ink at x and their feet at y (mm), for an x-height of xh."""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.ttLib import TTFont
    if weight not in _fonts:
        _fonts[weight] = TTFont(subprocess.check_output(
            ["fc-match", "-f", "%{file}", "Transport" + (":style=Medium" if weight == "Medium" else " Heavy")], text=True))
        if "Transport" not in _fonts[weight].reader.file.name:
            raise SystemExit("Install the Transport Medium and Heavy fonts first")
    f = _fonts[weight]
    gs, cm, at, out = f.getGlyphSet(), f.getBestCmap(), 0, []
    for ch in txt:
        pen = DecomposingRecordingPen(gs)
        gs[cm[ord(ch)]].draw(pen)
        for op, a in pen.value:
            if op == "moveTo":
                out.append([a[0]])
            elif op == "lineTo":
                out[-1].append(a[0])
            elif op == "qCurveTo":
                off = list(a[:-1])
                for i, q in enumerate(off):
                    a0 = out[-1][-1]
                    a2 = a[-1] if i == len(off) - 1 else ((q[0] + off[i + 1][0]) / 2, (q[1] + off[i + 1][1]) / 2)
                    steps = max(3, int(math.dist(a0, a2) / 40))
                    for t in (j / steps for j in range(1, steps + 1)):
                        out[-1].append(tuple((1 - t) ** 2 * a0[k] + 2 * t * (1 - t) * q[k] + t * t * a2[k] for k in (0, 1)))
        n = sum(1 for op, a in pen.value if op == "moveTo")
        for c in out[len(out) - n:]:
            c[:] = [(px + at, py) for px, py in c]
        at += gs[cm[ord(ch)]].width
    area = lambda c: sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(c, c[1:] + c[:1]))
    turn = area(max(out, key=lambda c: abs(area(c))))
    foot, k = 218.0, xh * 1.4 / 1528                     # capitals stand from 218 to 1746 in these fonts
    xs = [q[0] for c in out for q in c]
    mid = (min(xs) + max(xs)) / 2
    for hole in (False, True):
        for c in out:
            if (area(c) * turn < 0) == hole:
                pts = [q for i, q in enumerate(c) if q != c[i - 1]]
                p.fill([(x + (px - mid) * k, y + (py - foot) * k) for px, py in pts], bg if hole else color)


def clipped(pts, x0, y0, x1, y1):
    """The part of a convex outline inside a rectangle."""
    for k, v, s in ((0, x0, 1), (0, x1, -1), (1, y0, 1), (1, y1, -1)):
        out = []
        for a, b in zip(pts, pts[1:] + pts[:1]):
            ia, ib = (a[k] - v) * s >= 0, (b[k] - v) * s >= 0
            if ia:
                out.append(a)
            if ia != ib:
                t = (v - a[k]) / (b[k] - a[k])
                out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        pts = out
    return pts


def slash(p, x, y, r, w, color):
    """A band w wide across a circle, from bottom left to top right, its ends on the circle."""
    h = math.asin(w / 2 / r)
    arc = lambda m: [(x + r * math.cos(m + h * t / 6), y + r * math.sin(m + h * t / 6)) for t in range(-6, 7)]
    p.fill(arc(math.pi / 4) + arc(math.pi * 5 / 4), color)


def limit_face(p, x, y, d, n, ring=RED, ink=BLACK):
    """Diagram 670, d across with its middle at x, y."""
    k = d / 600
    p.disc(x, y, 300 * k, ring)
    p.disc(x, y, 240 * k, WHITE)
    letters(p, x, y - 112 * k, n, 160 * k, ink)


def national_face(p, x, y, d, edge=True):
    """Diagram 671. It has no border: the thin grey edge only shows it on white paper."""
    p.disc(x, y, d / 2, WHITE)
    slash(p, x, y, d / 2, d * 160 / 600, BLACK)
    if edge:
        p.ring(x, y, d / 2 - 2, 4, GREY)


def mm_pen(c, k=1.0):
    empty(c)
    return Pen(c, s=MM * k)


def speed_limit(c, st):                        # item 1, diagram 670
    limit_face(mm_pen(c, REPEATERS.get(st, 1)), 0, 300, 600, st.split()[0])


def national_limit(c, st):                     # item 2, diagram 671
    national_face(mm_pen(c, REPEATERS.get(st, 1)), 0, 300, 600)


def minimum_limit(c, st, end=False):           # items 3 and 4, diagrams 672 and 673
    p = mm_pen(c)
    p.disc(0, 300, 300, WHITE)
    p.disc(0, 300, 288, BLUE)
    letters(p, 0, 160, st, 200, WHITE, BLUE, "Medium")
    if end:
        slash(p, 0, 300, 288, 60, RED)
    p.ring(0, 300, 298, 4, GREY)


def zone_panel(p, h, y0, y1, bg=WHITE):
    """A white panel inside the black board of a zone sign."""
    r = 15
    k = 0.4142
    p.fill([(-285 + r, y0), (285 - r, y0), (285, y0 + r), (285, y1 - r), (285 - r, y1), (-285 + r, y1),
            (-285, y1 - r), (-285, y0 + r)], bg, [0, k, 0, k, 0, k, 0, k])


def zone_board(p, h):
    r, k = 30, 0.4142
    p.fill([(-300 + r, 0), (300 - r, 0), (300, r), (300, h - r), (300 - r, h), (-300 + r, h), (-300, h - r), (-300, r)],
           BLACK, [0, k, 0, k, 0, k, 0, k])


def zone(n):                                   # items 5 and 8, diagrams 674 (no lower panel) and 676
    def draw(c, st):
        p = mm_pen(c)
        zone_board(p, 780)
        zone_panel(p, 780, 15, 765)
        limit_face(p, 0, 480, 500, n)
        letters(p, 0, 74, "ZONE", 80)
    return draw


def zone_ends(c, st):                          # items 6 and 7, diagrams 675A and 675B
    p = mm_pen(c)
    zone_board(p, 855)
    zone_panel(p, 855, 270, 840, GREY if st == "National" else WHITE)
    zone_panel(p, 855, 15, 255)
    if st == "National":
        national_face(p, 0, 555, 500, False)
    else:
        limit_face(p, 0, 555, 500, st)
    limit_face(p, -165, 135, 200, "20", GREY, GREY)
    for i in range(-2, 3):                     # five 5 mm bars with 5 mm gaps
        o, w = i * 10 * math.sqrt(2), 2.5 * math.sqrt(2)
        bar = [(-165 - 400, 135 - 400 + o - w), (-165 + 400, 135 + 400 + o - w),
               (-165 + 400, 135 + 400 + o + w), (-165 - 400, 135 - 400 + o + w)]
        p.fill(clipped(bar, -285, 15, 285, 255), BLACK)
    letters(p, 111, 160, "Zone", 40)
    letters(p, 111, 55.5, "ENDS", 50)


PCT = ["10%", "12%", "14%", "15%", "17%", "20%", "25%"]

# (item, base name, states (None: one block, no picker), drawer)
SIGNS = [
    (1, "Steep Hill Downwards", PCT, lambda c, st: steep_hill(c, st, up=False)),
    (2, "Steep Hill Upwards", PCT, lambda c, st: steep_hill(c, st, up=True)),
    (3, "Hump Bridge", None, hump_bridge),
    (4, "Opening or Swing Bridge", None, swing_bridge),
    (5, "Tunnel", None, tunnel),
    (6, "Maximum Headroom", [headroom_state(m, i) for m, i in HEADROOM], headroom),
    (7, "Zebra Crossing", None, zebra),
    (8, "Cattle Grid", None, words("Cattle", "grid")),
    (9, "Gate", None, words("Gate")),
    (10, "Gates", None, words("Gates")),
    (11, "Ford", None, words("Ford")),
    (12, "Water Course Alongside Road", ["Water on Left", "Water on Right"], water_course),
    (13, "Road Hump", None, road_hump),
    (14, "Level Crossing with Gate or Barrier", None, gate),
    (15, "Level Crossing without Gate or Barrier", None, locomotive),
    (16, "Tramcars Crossing", None, tram),
    (17, "Overhead Electric Cable", None, overhead_cable),
    (18, "Cycle Crossing", ["Facing Right", "Facing Left"], cycle),
    (19, "No Right Turn", ["No Right Turn", "No Left Turn"], no_turn),
    (20, "No U-Turn", None, no_u_turn),
    (21, "No Entry", None, no_entry),
    (22, "No Vehicles", list(NO_VEHICLES), no_vehicles),
    (23, "Motor Vehicles Prohibited", ["Standard", "Motorcycle Reversed"], motor_vehicles),
    (24, "Goods Vehicle Weight Limit", ["7.5t", "3t", "5t", "10t", "13t", "17t", "18t"], goods_weight),
    (25, "Structural Weight Limit", ["18t", "3t", "7.5t", "10t", "13t", "26t", "33t"], structural_weight),
    (26, "No Explosives", None, explosives),
    (27, "Tunnel Dangerous Goods", ["Category B", "Category C", "Category D", "Category E"], tunnel_code),
    (28, "Buses Prohibited", None, buses_prohibited),
    (29, "Motor Vehicles Except Solo Motorcycles", None, cars_only),
    (30, "Towed Caravans Prohibited", ["Standard", "Reversed"], caravans),
    (31, "Solo Motorcycles Prohibited", ["Standard", "Reversed"], motorcycles),
    (32, "Horse Drawn Vehicles Prohibited", ["Standard", "Reversed"], horse_drawn),
    (33, "Length Limit", ["9.9m", "32ft 6in", "9.9m Reversed", "32ft 6in Reversed"], length_limit),
    (34, "Width Limit", [headroom_state(m, i) for m, i in WIDTHS], width_limit),
    (35, "Height Limit", [headroom_state(m, i) for m, i in HEADROOM], height_limit),
    (36, "Buses Cycles and Taxis Only", ["Standard", "Local bus"], blue([[pic_cycle], [pic_bus], [pic_taxi]])),
    (37, "Buses Cycles and Motorcycles Only", ["Standard", "Local bus"],
     blue([[pic_cycle], [pic_bus], [pic_motorcycle]])),
    (38, "Buses Cycles Motorcycles and Taxis Only", ["Standard", "Local bus"],
     blue([[pic_motorcycle, pic_cycle], [pic_bus], [pic_taxi]])),
    (39, "Trams Only", None, blue([[pic_tram]])),
    (40, "Trams and Buses Only", ["Standard", "Local bus"], blue([[pic_tram], [pic_bus]])),
    (41, "Trams Buses and Cycles Only", ["Standard", "Local bus"], blue([[pic_tram], [pic_bus], [pic_cycle]])),
    (42, "Trams Buses Cycles and Taxis Only", ["Standard", "Local bus"],
     blue([[pic_tram], [pic_bus], [pic_cycle, pic_taxi]])),
    (43, "Trams Buses Cycles Motorcycles and Taxis Only", ["Standard", "Local bus"],
     blue([[pic_tram], [pic_bus], [pic_motorcycle, pic_cycle], [pic_taxi]])),
    (44, "Distance Plate", list(DISTANCES), distance_plate),
    (45, "Exception Plate", list(EXCEPTIONS), exception_plate),
    ("543.1", "Part Time Signals Plate", PART_TIME, part_time),
    (670, "Speed Limit", SPEEDS + [r for r in REPEATERS if r[0].isdigit()], speed_limit),
    (671, "National Speed Limit", ["Standard", "Repeater (450mm)"], national_limit),
    (672, "Minimum Speed Limit", MINIMUM, minimum_limit),
    (673, "End of Minimum Speed Limit", MINIMUM, lambda c, st: minimum_limit(c, st, end=True)),
    (674, "20 mph Zone", None, zone("20")),
    (675, "20 mph Zone Ends", ZONE_ENDS, zone_ends),
    (676, "40 mph Zone", None, zone("40")),
]


def icon(c, path):
    """The ribbon icon: the sign on the grey road square of the other icons."""
    from PIL import Image
    c.tool("render", fit=True, background="#6b7075", width=368, height=368, path=path)
    tile = Image.new("RGB", (48, 48), "white")
    tile.paste(Image.open(path).convert("RGB").resize((46, 46), Image.LANCZOS), (1, 1))
    tile.save(path)


def main(only=None):
    """only: base names or item numbers; T<n> for a temporary sign, A<n> for an advisory sign."""
    c = CC()
    made = {}
    for cat, out, table, tag in (("T_Signs", OUT, SIGNS, ""), ("T_Temp", TEMP_OUT, TEMP, "T"),
                                 ("T_Advisory", ADV_OUT, ADVISORY, "A")):
        os.makedirs(out, exist_ok=True)
        for item, base, states, draw in table:
            if only and base not in only and tag + str(item) not in only:
                continue
            more = [s + WITH_DISTANCE for s in states] if draw is part_time else []
            for st in (states or [None]) + more:
                y0 = draw(c, st) or 0.0
                name = "%s-%s" % (base, st) if st else base
                path = os.path.join(out, name + ".dwg")
                c.ex("wblock", path=path, name="*", base=[0, y0])
                if st and st not in more:
                    c.tool("render", fit=True, background="white", width=96, height=96,
                           path=os.path.join(PREV, name + ".png"))
                if st == (states or [None])[0]:
                    icon(c, os.path.join(ICONS, base + ".png"))
                print(tag + str(item), path)
            if states:
                made[base] = {"cat": cat, "states": states}
    sj = os.path.join(CAD, "Blocks", "states.json")
    data = json.load(open(sj))
    data.update(made)
    json.dump(data, open(sj, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1:] or None)
