"""Traffic Management tab: TSRGD 2016 Schedule 13 Part 6 (Additional Temporary
Signs), items 9, 10, 12-18, 21, 23-27, 37.

Blocks go to Blocks/T_TM, one file per state, inserted at the bottom centre,
1 unit = 600 mm like the other sign blocks. Previews for the picture picker go
to Previews/States, the ribbon icon (first state) to Icons/<base>.png, and the
states to Blocks/states.json.

    python3 make_tm.py            # everything
    python3 make_tm.py 13 27      # only these items
"""
import json
import os
import sys

from make_signs import (CC, Pen, empty, rounded, panel, arrow, pic_cycle, pic_lorry,
                        CAD, PREV, ICONS, WHITE, RED, BLUE, BLACK, YELLOW)

OUT = os.path.join(CAD, "Blocks", "T_TM")
LAMP = "250,170,120"          # the amber lamps on vehicle-mounted boards


# ------------------------------------------------------------------ pieces

def ybox(p, x0, y0, x1, y1, fill=YELLOW, edge=0.035, r=0.06):
    """A rounded panel with a black border."""
    pts, b = rounded(x1 - x0, y1 - y0, r, x0=x0, y0=y0)
    p.fill(pts, fill, b)
    p.line(pts, edge, BLACK, b, closed=True)


def lane_up(p, x, y0, y1, k):
    arrow(p, [(x, y0), (x, y1)], 0.13 * k, BLACK, head=0.36 * k)


def lane_closed(p, x, y0, y1, k):
    """Closed lane: a red block on a black stem."""
    p.rect(x - 0.30 * k, y1 - 0.30 * k, x + 0.30 * k, y1 - 0.06 * k, RED)
    p.rect(x - 0.065 * k, y0, x + 0.065 * k, y1 - 0.36 * k, BLACK)


def lane_contraflow(p, x, y0, y1, k):
    """White down arrow with a black edge (traffic coming the other way)."""
    arrow(p, [(x, y1), (x, y0)], 0.22 * k, BLACK, head=0.46 * k)
    arrow(p, [(x, y1 - 0.04 * k), (x, y0 + 0.07 * k)], 0.12 * k, WHITE, head=0.36 * k)


def lanes(p, spec, xl, xr, y0, y1, k):
    """spec: one letter a lane, left to right: A open, C closed, D contraflow."""
    slot = (xr - xl) / len(spec)
    for i, ch in enumerate(spec):
        x = xl + slot * (i + 0.5)
        {"A": lane_up, "C": lane_closed, "D": lane_contraflow}[ch](p, x, y0, y1, k)


def vehicle_board(p, W=4.17, H=4.17):
    """Yellow board for the back of a works vehicle, with its four lamps."""
    p.rect(-W / 2, 0, W / 2, H, YELLOW)
    p.line([(-W / 2, 0), (W / 2, 0), (W / 2, H), (-W / 2, H)], 0.015, "128,128,128", closed=True)
    for x in (-1, 1):
        for y in (0.33, H - 0.33):
            p.disc(x * (W / 2 - 0.33), y, 0.2, LAMP)


def max_speed(p, y0, y1, x0, x1, mph="30"):
    ybox(p, x0, y0, x1, y1)
    my = (y0 + y1) / 2
    p.text(-0.45, my + 0.07, "Max", 0.10, BLACK)
    p.text(-0.45, my - 0.07, "speed", 0.10, BLACK)
    p.text(0.20, my, mph, 0.32, BLACK)


def top_legend(p, lines, y0, x0, x1):
    """Top panel with one or two lines of capitals; returns its height."""
    h = 0.30 + 0.24 * len(lines)
    ybox(p, x0, y0, x1, y0 + h)
    for k, ln in enumerate(lines):
        p.text(0, y0 + h - 0.27 - 0.25 * k, ln, 0.19, BLACK)
    return h


# ------------------------------------------------------------------ items

LANES9 = {"3 lanes right closed": "AAC", "3 lanes left closed": "CAA",
          "3 lanes two right closed": "ACC", "3 lanes two left closed": "CCA",
          "2 lanes right closed": "AC", "2 lanes left closed": "CA"}
PLATE9 = {"500 yds": "500 yds", "Ahead": "Ahead", "no plate": None}
STATES9 = ["%s %s" % (l, pl) for l in LANES9 for pl in PLATE9]


def mobile_lanes(c, st):                       # 9: diagram 7402
    empty(c)
    p = Pen(c)
    lane = next(l for l in LANES9 if st.startswith(l))
    plate = PLATE9[st[len(lane) + 1:]]
    vehicle_board(p)
    ybox(p, -1.4, 1.62, 1.4, 3.85, edge=0.07)
    lanes(p, LANES9[lane], -1.25, 1.25, 1.85, 3.62, 0.8)
    if plate:
        ybox(p, -1.25, 0.82, 1.25, 1.42, fill=WHITE, edge=0.06)
        p.text(0, 1.12, plate, 0.36, BLACK)
    return 0.0


def mobile_keep(c, st):                        # 10: diagram 7403
    empty(c)
    p = Pen(c)
    vehicle_board(p)
    p.disc(0, 2.55, 1.25, WHITE)
    p.disc(0, 2.55, 1.21, BLUE)
    q = p.at(0, 2.55, 1, flip=(st == "Keep left"))
    arrow(q, [(-0.55, 0.55), (0.55, -0.55)], 0.30, WHITE, head=0.55)
    return 0.0


def maintenance(c, st):                        # 12: diagram 7404
    empty(c)
    p = Pen(c)
    ybox(p, -1.3, 0, 1.3, 0.8, edge=0.03, r=0.03)
    p.text(0, 0.56, st.upper(), 0.20, BLACK)
    p.text(0, 0.24, "MAINTENANCE", 0.20, BLACK)
    return 0.0


LANES13 = {"Right lane closed": "AAC", "Left lane closed": "CAA", "Two right lanes closed": "ACC",
           "Two left lanes closed": "CCA", "Contraflow": "ACD"}
STATES13 = [s + d for s in LANES13 for d in ("", " 200 yds")]


def lane_availability(c, st):                  # 13: diagram 7202.1
    empty(c)
    p = Pen(c)
    plate = st.endswith(" 200 yds")
    spec = LANES13[st[:-8] if plate else st]
    y0 = 0.0
    if plate:
        ybox(p, -0.95, 0, 0.95, 0.45)
        p.text(0, 0.225, "200 yds", 0.20, BLACK)
        y0 = 0.5
    ybox(p, -0.95, y0, 0.95, y0 + 1.55)
    lanes(p, spec, -0.82, 0.82, y0 + 0.14, y0 + 1.40, 0.55)
    return 0.0


TOP14 = {"Use hard shoulder": ["USE HARD", "SHOULDER"], "Narrow lanes": ["NARROW", "LANES"],
         "No top panel": None}


def layout_restrictions(c, st):                # 14: diagram 7243
    empty(c)
    p = Pen(c)
    X0, X1 = -1.15, 1.15
    max_speed(p, 0, 0.5, X0, X1)
    y0, y1 = 0.55, 2.85
    ybox(p, X0, y0, X1, y1)
    if TOP14[st]:
        top_legend(p, TOP14[st], y1 + 0.05, X0, X1)
    p.line([(-1.0, y0 + 0.05), (-1.0, y1 - 0.05)], 0.03, BLACK)            # hard shoulder edge
    p.fill([(-0.68, 2.72), (-0.10, 2.72), (-0.10, 1.05), (-0.68, 1.55)], RED)
    p.fill([(0.30, 0.62), (1.08, 0.62), (1.08, 1.15)], RED)
    arrow(p, [(-0.30, 0.60), (-0.30, 0.80), (-0.85, 1.25), (-0.85, 1.95)], 0.07, BLACK, head=0.16)
    arrow(p, [(0.05, 0.60), (0.05, 0.80), (0.55, 1.25), (0.55, 1.95)], 0.07, BLACK, head=0.16)
    # width limit roundel
    p.disc(0.62, 2.32, 0.33, RED)
    p.disc(0.62, 2.32, 0.26, WHITE)
    p.text(0.62, 2.40, "2.0 m", 0.10, BLACK)
    p.text(0.62, 2.23, "6'6\"", 0.09, BLACK)
    for d in (-1, 1):
        p.fill([(0.62 + d * 0.235, 2.32), (0.62 + d * 0.19, 2.35), (0.62 + d * 0.19, 2.29)], BLACK)
    return 0.0


def layout_destinations(c, st):                # 15: diagram 7244
    empty(c)
    p = Pen(c)
    X0, X1 = -1.15, 1.15
    ybox(p, X0, 0, X1, 0.5)
    p.text(0, 0.25, "800 yards", 0.22, BLACK)
    ybox(p, X0, 0.55, X1, 2.35)
    p.text(-0.62, 2.02, "A 411", 0.25, BLACK)
    p.rect(-0.86, 1.62, -0.38, 1.82, BLACK)
    p.text(-0.62, 1.72, "23A", 0.13, WHITE)
    arrow(p, [(-0.55, 0.68), (-0.55, 1.10), (-0.82, 1.40)], 0.08, BLACK, head=0.18)
    p.text(0.47, 2.12, "B'ham", 0.19, BLACK)
    p.text(0.47, 1.84, "M 43", 0.25, BLACK)
    p.line([(0.05, 1.62), (0.92, 1.62)], 0.035, BLACK)
    for x in (0.22, 0.75):
        arrow(p, [(x, 0.68), (x, 1.48)], 0.08, BLACK, head=0.18)
    return 0.0


TOP16 = {"Rejoin main carriageway": ["REJOIN MAIN", "CARRIAGEWAY"], "Narrow lanes": ["NARROW", "LANES"],
         "No top panel": None}


def layout_rejoin(c, st):                      # 16: diagram 7245
    empty(c)
    p = Pen(c)
    X0, X1 = -1.15, 1.15
    max_speed(p, 0, 0.5, X0, X1)
    y0, y1 = 0.55, 1.95
    ybox(p, X0, y0, X1, y1)
    if TOP16[st]:
        top_legend(p, TOP16[st], y1 + 0.05, X0, X1)
    p.fill([(-1.06, 1.86), (-0.90, 1.86), (-0.90, 1.15), (-1.06, 0.95)], RED)
    p.fill([(0.45, 0.62), (1.07, 0.62), (1.07, 1.86), (0.85, 1.86), (0.85, 1.10)], RED)
    for xe in (-0.35, -0.02, 0.31, 0.64):
        xs = xe - 0.40
        arrow(p, [(xs, 0.62), (xs, 0.90), (xe, 1.35), (xe, 1.80)], 0.06, BLACK, head=0.14)
    return 0.0


def stop_roundel(p, face, below):
    """600 mm stop roundel (diagram 633 family), centre (0, 0.5)."""
    p.disc(0, 0.5, 0.5, RED)
    p.disc(0, 0.5, 0.41, face)
    p.text(0, 0.69, "STOP", 0.14, BLACK)
    pts, b = rounded(0.62, 0.09, 0.045, y0=0.455)
    p.fill(pts, BLACK, b)
    below(p)


def stop_police(c, st):                        # 17: diagram 633
    empty(c)
    stop_roundel(Pen(c), WHITE, lambda p: p.text(0, 0.30, "POLICE", 0.075, BLACK))
    return 0.0


def stop_cycle(c, st):                         # 18: diagram 633.1
    empty(c)
    stop_roundel(Pen(c), YELLOW, lambda p: pic_cycle(p.at(0, 0.29, 0.34), fg=BLACK, bg=YELLOW))
    return 0.0


NAMES21 = {"Metropolitan Police": ["METROPOLITAN", "POLICE"], "Police": ["POLICE"], "No name": []}


def no_stopping(c, st):                        # 21: diagram 636.2
    empty(c)
    p = Pen(c)
    ybox(p, -0.52, 0, 0.52, 1.75, edge=0.03, r=0.04)
    name = NAMES21[st]
    for k, ln in enumerate(name):
        p.text(0, 1.65 - 0.10 * k - (0.05 if len(name) == 1 else 0), ln, 0.058, BLACK)
    cy = 1.30 if name else 1.42
    p.disc(0, cy, 0.22, RED)
    p.disc(0, cy, 0.17, BLUE)
    d = 0.12
    p.line([(-d, cy + d), (d, cy - d)], 0.05, RED)
    p.line([(-d, cy - d), (d, cy + d)], 0.05, RED)
    p.text(0, 0.92, "No", 0.14, BLACK)
    p.text(0, 0.72, "stopping", 0.125, BLACK)
    p.text(0, 0.46, "7 - 10 am", 0.12, BLACK)
    p.text(0, 0.24, "4 - 7 pm", 0.12, BLACK)
    return 0.0


def police_sign(lines):
    """Blue 900 x 600 police sign (diagrams 829.1 to 829.4); lines: (text, height, y)."""
    def draw(c, st):
        empty(c)
        p = Pen(c)
        panel(p, 1.5, 1.0, bg=BLUE, edge=WHITE)
        for txt, h, y in lines:
            p.text(0, y, txt, h, WHITE)
        return 0.0
    return draw


def check_lane(c, st):                         # 27: diagram 832.7
    empty(c)
    p = Pen(c)
    X0, X1 = -1.25, 1.25
    ybox(p, X0, 0, X1, 0.68)
    p.text(-0.30, 0.47, "Goods vehicle", 0.15, BLACK)
    p.text(-0.30, 0.22, "Check Point", 0.15, BLACK)
    p.text(0.90, 0.22, "½ m", 0.17, BLACK)
    ybox(p, X0, 0.73, X1, 1.95)
    for x in (-0.42, 0.42):                    # broken lane lines
        y = 0.82
        while y < 1.88:
            p.rect(x - 0.012, y, x + 0.012, min(y + 0.12, 1.88), BLACK)
            y += 0.22
    p.text(-0.83, 1.78, "Any", 0.11, BLACK)
    p.text(-0.83, 1.62, "Vehicle", 0.11, BLACK)
    for x in (0.0, 0.83):
        pic_lorry(p.at(x, 1.70, 0.30), fg=BLACK, bg=YELLOW)
        p.line([(x - 0.17, 1.58), (x + 0.17, 1.84)], 0.05, RED)
    for x in (-0.83, 0.0, 0.83):
        arrow(p, [(x, 0.86), (x, 1.44)], 0.06, BLACK, head=0.15)
    ybox(p, X0, 2.0, X1, 2.48)
    p.text(0, 2.24, st.upper(), 0.22, BLACK)
    return 0.0


# the wordings diagram 7014 allows (in capitals, over two lines) and the
# sign's width, the same margin round each; signal ones first
WORDS37 = {"Signal timings changed": ("SIGNAL TIMINGS", "CHANGED", 2.7),
           "Signal priorities changed": ("SIGNAL PRIORITIES", "CHANGED", 3.12),
           "New traffic signals": ("NEW TRAFFIC", "SIGNALS", 2.33),
           "New road layout": ("NEW ROAD", "LAYOUT", 1.96),
           "New roundabout": ("NEW", "ROUNDABOUT", 2.43),
           "New one way system": ("NEW ONE WAY", "SYSTEM", 2.43),
           "New traffic islands": ("NEW TRAFFIC", "ISLANDS", 2.33),
           "New zebra crossing": ("NEW ZEBRA", "CROSSING", 2.1),
           "Changed priorities": ("CHANGED", "PRIORITIES", 1.99),
           "Gap closed": ("GAP", "CLOSED", 1.59)}


def changes_ahead(c, st):                      # 37: diagram 7014
    """White on red. The last line is an attribute: AHEAD, or a distance in yards."""
    empty(c)
    p = Pen(c)
    a, b2, W = WORDS37[st]
    H = 1.2
    pts, b = rounded(W, H, 0.06)
    p.fill(pts, WHITE, b)
    p.line(pts, 0.012, RED, b, closed=True)
    pts, b = rounded(W - 0.10, H - 0.10, 0.04, y0=0.05)
    p.fill(pts, RED, b)
    p.text(0, 0.92, a, 0.20, WHITE)
    p.text(0, 0.60, b2, 0.20, WHITE)
    h = c.new("attdef", tag="AHEAD", prompt="AHEAD or distance", default="AHEAD", at=[0, 0.18],
              height=0.20, style="MS_Sign", justify="C")   # by its base: MC is lost when filled in
    c.ex("properties.set", handles=h, color=WHITE)
    return 0.0


# item, base name, states (None = one block), drawer
TM = [
    (9, "Mobile Works Lanes Closed", STATES9, mobile_lanes),
    (10, "Mobile Works Keep Right", ["Keep right", "Keep left"], mobile_keep),
    (12, "Maintenance Vehicle Plate", ["Highway", "Motorway", "Road"], maintenance),
    (13, "Temporary Lane Availability", STATES13, lane_availability),
    (14, "Temporary Layout Lane Restrictions", list(TOP14), layout_restrictions),
    (15, "Temporary Layout Destinations", None, layout_destinations),
    (16, "Temporary Layout Rejoin", list(TOP16), layout_rejoin),
    (17, "Stop Police", None, stop_police),
    (18, "Stop Cycle Event", None, stop_cycle),
    (21, "Temporary No Stopping", list(NAMES21), no_stopping),
    (23, "Police Slow", None, police_sign([("POLICE", 0.22, 0.68), ("SLOW", 0.28, 0.33)])),
    (24, "Police Accident", None, police_sign([("POLICE", 0.22, 0.68), ("ACCIDENT", 0.17, 0.33)])),
    (25, "Police Use Hard Shoulder", None,
     police_sign([("POLICE", 0.11, 0.80), ("USE HARD", 0.15, 0.53), ("SHOULDER", 0.15, 0.28)])),
    (26, "Police Rejoin Main Carriageway", None,
     police_sign([("POLICE", 0.10, 0.80), ("REJOIN MAIN", 0.115, 0.53), ("CARRIAGEWAY", 0.115, 0.30)])),
    (27, "Check Point Lanes", ["Get in lane", "Stay in lane"], check_lane),
    (37, "Changes Ahead", list(WORDS37), changes_ahead),
]


def main(only=None):
    c = CC()
    made = {}
    os.makedirs(OUT, exist_ok=True)
    for item, base, states, draw in TM:
        if only and str(item) not in only:
            continue
        for st in states or [None]:
            draw(c, st)
            name = "%s-%s" % (base, st) if st else base
            c.ex("wblock", path=os.path.join(OUT, name + ".dwg"), name="*", base=[0, 0])
            if st:
                c.tool("render", fit=True, background="white", width=96, height=96,
                       path=os.path.join(PREV, name + ".png"))
            if st == (states or [None])[0]:
                c.tool("render", fit=True, background="white", width=48, height=48,
                       path=os.path.join(ICONS, base + ".png"))
            print(item, name)
        if states:
            made[base] = {"cat": "T_TM", "states": states}
    sj = os.path.join(CAD, "Blocks", "states.json")
    data = json.load(open(sj))
    data.update(made)
    json.dump(data, open(sj, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1:] or None)
