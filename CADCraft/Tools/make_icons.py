"""Redraw every ribbon icon the same way as the Signs General ones: rendered
by CADCraft from what the button actually draws.

  block buttons     insert their block (first type) and render it
  drawing commands  run the command headlessly with sample points and render
  other buttons     a small pictogram drawn here

Writes Icons/<COMMAND>.png (48 px) and points ribbon.json at them.
Runs headless, so the CADCraft window is not touched.

    python3 make_icons.py            # all
    python3 make_icons.py MPRI MDYW  # just these
"""
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_signs import CC, Pen, CAD, ROOT, ICONS, WHITE, SYMBOL, RED, BLUE   # noqa: E402

SIZE = 48
RIBBON = os.path.join(CAD, "ribbon.json")
DARK = {"MYELLOWBARS", "MSBUSSTOP", "MBUSKERBLINE", "MBUSOUTERLINE", "MBUSENDLINE", "MBUSLEGEND"}                     # icons whose pale colour is deepened to show on white


def lisp_str(s):
    return '"%s"' % s.replace("\\", "/").replace('"', '\\"')


# --- block buttons: (layer function, category, block, type or None) -------
BLOCKS = {
    "MPRI": ("T_Signals", "T_Signals", "Mpri", "P- F Green"),
    "MSEC": ("T_Signals", "T_Signals", "Msec", "S- F Green"),
    "MSTUNNEL": ("T_Signals", "T_Signals", "TunnelHood", "General"),
    "MPOLE": ("T_Signals", "T_Signals", "Mpole", "Standard Pole"),
    "MPED": ("T_Signals", "T_Signals", "Mped", "Far sided Ped"),
    "MPBU": ("T_Signals", "T_Signals", "Mpbu", "Tactile Motor - NO"),
    "MSC": ("T_Signals", "T_Signals", "Msc", None),
    "VLOUVER": ("T_Signals", "T_Signals", "VLouvers", "V Red Amber Green"),
    "HLOUVER": ("T_Signals", "T_Signals", "HLouvers", "H Red Amber Green"),
    "MCONT": ("T_Signals", "T_Signals", "Mcont", "Generic Controller"),
    "MCAM": ("T_Signals", "T_Signals", "Mcam", "MVD1"),
    "BOXSIGN": ("T_Signals", "T_Signals", "MiniSigsBoxSignNew", "TL BL TR BR"),
    "MSTARM": ("T_Signals", "T_Signals", "Mast Arm", "Mast Arm 4m"),
    "MBRACKET": ("T_Signals", "T_Signals", "Extension Bracket", "Extension Bracket 1m"),
    "MARW": ("T_Lines", "T_Lines", "Marw", "Ahead"),
    "M6ARW": ("T_Lines", "T_Lines", "M6arw", "Ahead + Right"),
    "MMERG": ("T_Lines", "T_Lines", "Mmerg", "Merge L (4.5m)"),
    "MGW": ("T_Lines", "T_Lines", "Mgw", "Standard"),
    "MBIKE": ("T_Lines", "T_Lines", "Mbike", "1215"),
    "MDEA": ("T_Lines", "T_Lines", "Mdea", "Demarcation (R)"),
    "M9ARW": ("T_Lines", "T_Lines", "M9arw", "Ahead + Left"),
    "MTURN": ("T_Lines", "T_Lines", "Mturn", "Right 3m"),
    "MCYCLEARW": ("T_Lines", "T_Lines", "Mcyclearw", "Left 1m"),
    "MSLOW": ("T_Lines", "T_Lines", "Mslow", "1600"),
    "MKEEPCLEAR": ("T_Lines", "T_Lines", "Mkeepclear", "1600 with bars"),
    "MEND": ("T_Lines", "T_Lines", "Mend", "705"),
    "MSPEED": ("T_Lines", "T_Lines", "Mspeed", "30 (4.3m)"),
    "MHUMP": ("T_Lines", "T_Lines", "Mhump", None),
    "MKEEPAPART": ("T_Lines", "T_Lines", "Mkeepapart", None),
    "MLBX": ("T_Ducting", "T_Ducting", "Mlbx", "Square"),
    "MPBX": ("T_Ducting", "T_Ducting", "Mpbx", "Socket 1"),
    "MBOX": ("T_Ducting", "T_Ducting", "Mbox", "600 x 450"),
    "MAGBOX": ("T_Ducting", "T_Ducting", "MagChamber", None),
    "GA0": ("T_Staging", "T_Staging", "GA0", None),
    "GA1": ("T_Staging", "T_Staging", "GA1", None),
    "GA2": ("T_Staging", "T_Staging", "GA2", None),
    "GA3": ("T_Staging", "T_Staging", "GA3", None),
    "GA4": ("T_Staging", "T_Staging", "GA4", None),
    "GA5": ("T_Staging", "T_Staging", "GA5", None),
    "GA6": ("T_Staging", "T_Staging", "GA6", None),
    "STP1": ("T_Staging", "T_Staging", "STP1", None),
    "STP2": ("T_Staging", "T_Staging", "STP2", None),
    "MBOL": ("T_Furniture", "T_Furniture", "Bollard", "Keep Left"),
    "MRAL": ("T_Furniture", "T_Furniture", "Railing", "2m"),
    "MESP": ("T_Furniture", "T_Furniture", "ESP", "Top Left"),
    "NEWSIGSAHEAD": ("T_Furniture", "T_Furniture", "New Signals Ahead", None),
    "WARNINGLAB": ("T_Furniture", "T_Furniture", "Warning Sign", None),
    "SIGSAHEAD": ("T_Furniture", "T_Furniture", "Signals Ahead", None),
    "TEMPBASE": ("T_Furniture", "T_Furniture", "Temporary Base", None),
    "ROADWORKS": ("T_TM", "T_TM", "Road Works Ahead", "Road Works"),
    "ROADNARROWS": ("T_TM", "T_TM", "Road Narrows Ahead", "Left"),
    "DIRECTARROW": ("T_TM", "T_TM", "Directional Arrow", "Keep Left"),
    "TMPGIVEWAY": ("T_TM", "T_TM", "Giveway to oncoming vehicles", "GiveWay to Oncoming"),
    "TMSYMBOL": ("T_TM", "T_TM", "Sign Symbolic", None),
    "TMCONE": ("T_TM", "T_TM", "Cone", None),
    "TMBARRIER": ("T_TM", "T_TM", "Traffic Barrier", None),
    "TMFPCLOSED": ("T_TM", "T_TM", "Temporary Footway Closure", "Temp Footway Closure"),
    "TMSIGSOUT": ("T_TM", "T_TM", "Signals Out", None),
    "TMPRIORITY": ("T_TM", "T_TM", "Priority Over Oncoming Vehicles", "Priority Over On Coming Veh"),
    "MNORTH": ("T_Signals", "T_Signals", "Mnorth", "100%"),
}
# a pole with a head on it
POLE_HEAD = {"MPHP": ("Mpri", "P- F Green"), "MPHS": ("Msec", "S- F Green")}

# --- drawing commands: the answers typed at each prompt ---------------------
RUN = {
    "MSHATCHLANEDROP": ["0,0", "12,3", "", "", "0,0", "12,0", ""],
    "MSHATCHEDGE": ["0,0", "4,2", "12,2", "", "", "0,0", "12,0", ""],
    "MSHATCHHARDSHOULDER": ["0,3", "6,0.3", "12,0.3", "", "", "0,3", "12,3", ""],
    "MROADTEXT": ["A3", "", "0,0", "0,5"],
    "MHBAR": ["", "0,0", "4,0"],
    "MYELLOWBARS": ["0,0", "0,7", "10,0", "8", "0.5", "0.6", "1.6"],
    "MSTP2": ["0,0", "3.5,0", ""],
    "MSTP3": ["0,0", "3.5,0", ""],
    "MGIVEWAY": ["", "0,0", "3.5,0"],
    "MSHATCH": ["", "0,0", "12,0", "", "0,3", "12,3", ""],      # Parallel type
    "MSHATCHPAR": ["0,0", "7,0", "", "0,5", "7,5", ""],
    "MSHATCHTAPER": ["0,0", "9,-4", "", "9,4", ""],
    "MSCHEVRONPAR": ["0,0", "7,0", "", "0,5", "7,5", ""],
    "MSCHEVRONTAPER": ["0,0", "9,-4", "", "9,4", ""],
    "MSTDS": ["0,0", "6,0"],
    "MCHVN": ["0,0", "3.5,0", "1"],
    "MCHVO": ["0,0", "3.5,0", "1"],
    "MSLL": ["0,0", "3.5,0", "1"],
    "MOVA": ["0,0", "3.5,0", "1"],
    "MBUTTERFLY": ["0,0", "3.5,0", "1"],
    "MBUTTERFLYREV": ["0,0", "3.5,0", "1"],
    "CREATELOOPLBLD": ["A", "0,0", ""],
    "CREATELOOPLBLD2": ["A", "40", "0,0", ""],
    "TACTILESTRAIGHT2": ["0,0", "3,0"],
    "TACTILESTRAIGHT3": ["0,0", "3,0"],
    "TACTILEPAVING": ["0,0", "0,3", "3,0"],
    "MSSTAGELETTER": ["A", "0,0", ""],
    "STAGEDIAGRAM": ["3", "1", "0,0"],
    "MSPOLENUMBER": ["1", "0,0", ""],
    "MSPHASELETTER": ["A", "0,0", ""],
    "KEYBUILD": ["0,0"],
    # bus stop: Enter draws a kerb, then the ends, the carriageway side, width, legend, colour
    "MSBUSSTOP": ["", "0,0", "8,0", "", "0.5,0", "7.5,0", "4,3", "3", "Stop", "No"],
    "MBUSKERBLINE": ["", "0,0", "4,0", ""],
    "MBUSOUTERLINE": ["0,3", "4,3", ""],
    "MBUSENDLINE": ["0,0", "0,3", "3,3"],
    "MBUSLEGEND": ["", "0,0", "0,3"],
}


# --- pictograms for buttons that draw nothing -------------------------------
def pic_snap(p, n, save):
    p.line([(-0.9, -0.2), (-0.3, -0.2), (-0.3, 0.4), (-0.9, 0.4)], 0.07, closed=True)  # endpoint marker
    p.text(0.35, 0.1, str(n), 0.9)
    if save:   # arrow down into a tray
        p.line([(-0.6, 1.1), (-0.6, 0.65)], 0.08)
        p.fill([(-0.78, 0.72), (-0.42, 0.72), (-0.6, 0.5)])
    else:      # arrow up out of it
        p.line([(-0.6, 0.55), (-0.6, 1.0)], 0.08)
        p.fill([(-0.78, 0.95), (-0.42, 0.95), (-0.6, 1.17)])
    p.line([(-1.05, -0.45), (1.0, -0.45)], 0.06)


def pic_info(p):
    p.disc(0, 0, 1.0, BLUE)
    p.text(0, -0.05, "i", 1.4, WHITE)


def pic_gear(p):
    pts = []
    for k in range(32):
        a = math.radians(k * 11.25)
        r = 1.0 if (k // 2) % 2 == 0 else 0.74
        pts.append((r * math.cos(a), r * math.sin(a)))
    p.fill(pts)
    p.disc(0, 0, 0.32, WHITE)


def pic_sheet(p, label=None, lines=True, big=False):
    p.fill([(-0.75, -1.0), (0.75, -1.0), (0.75, 0.65), (0.4, 1.0), (-0.75, 1.0)], WHITE)
    p.line([(-0.75, -1.0), (0.75, -1.0), (0.75, 0.65), (0.4, 1.0), (-0.75, 1.0)], 0.07, closed=True)
    p.line([(0.4, 1.0), (0.4, 0.65), (0.75, 0.65)], 0.05)
    if lines:
        for y in (0.55, 0.3) if big else (0.45, 0.15, -0.15):
            p.line([(-0.5, y), (0.2 if big and y > 0.5 else 0.5, y)], 0.06)
    if label:
        p.text(0, -0.4 if big else -0.55, label, 0.8 if big else 0.42)


def pic_loop_table(p):
    p.fill([(-1.0, -0.8), (1.0, -0.8), (1.0, 0.8), (-1.0, 0.8)], WHITE)
    p.line([(-1.0, -0.8), (1.0, -0.8), (1.0, 0.8), (-1.0, 0.8)], 0.07, closed=True)
    for y in (0.4, 0.0, -0.4):
        p.line([(0.05, y), (1.0, y)], 0.05)
    p.line([(0.05, -0.8), (0.05, 0.8)], 0.05)
    p.line([(-0.48, -0.55), (-0.12, 0.0), (-0.48, 0.55), (-0.84, 0.0)], 0.1, "210,30,30", closed=True)


def pic_intergreen(p):
    """Two vehicle paths meeting at a collision point: the losing phase's (red)
    from its stop line at the bottom, the gaining phase's (green) from its stop
    line on the left."""
    red, green = "210,30,30", "0,150,60"
    p.line([(-0.1, -0.95), (0.7, -0.95)], 0.12)                          # losing stop line
    p.line([(-0.95, -0.1), (-0.95, 0.7)], 0.12)                          # gaining stop line
    p.line([(0.3, -0.85), (0.3, 0.3)], 0.16, color=red)                  # losing path
    p.line([(-0.85, 0.3), (0.3, 0.3)], 0.16, color=green)                # gaining path
    p.disc(0.3, 0.3, 0.2)                                                # collision point


def pic_visibility(p):
    """A car seen from above at the bottom, its driver's 30 degree cone of vision
    (green) opening up the icon."""
    green = "0,150,60"
    t = math.tan(math.radians(30))
    p.fill([(0.05, -0.45), (0.05 - 1.25 * t * 1.25, 0.92), (0.05 + 1.25 * t * 1.25, 0.92)], "190,235,200")
    p.line([(0.05, -0.45), (0.05 - 1.25 * t * 1.25, 0.92)], 0.07, color=green)
    p.line([(0.05, -0.45), (0.05 + 1.25 * t * 1.25, 0.92)], 0.07, color=green)
    p.fill([(-0.24, -0.95), (0.24, -0.95), (0.24, -0.3), (-0.24, -0.3)], WHITE)
    p.line([(-0.24, -0.95), (0.24, -0.95), (0.24, -0.3), (-0.24, -0.3)], 0.07, closed=True)
    p.line([(-0.18, -0.48), (0.18, -0.48)], 0.06)                        # windscreen
    p.disc(0.05, -0.45, 0.07)                                            # driver's eye


def pic_title_block(p):
    """A landscape sheet with its title strip filled in."""
    p.fill([(-1.0, -0.72), (1.0, -0.72), (1.0, 0.72), (-1.0, 0.72)], WHITE)
    p.line([(-1.0, -0.72), (1.0, -0.72), (1.0, 0.72), (-1.0, 0.72)], 0.07, closed=True)
    p.line([(-1.0, -0.22), (1.0, -0.22)], 0.06)
    for x in (-0.3, 0.4):
        p.line([(x, -0.72), (x, -0.22)], 0.05)
    for x0, x1 in ((-0.85, -0.45), (-0.15, 0.25), (0.55, 0.85)):
        p.line([(x0, -0.47), (x1, -0.47)], 0.07, color=BLUE)


def pic_draw_order(p):
    """A signal head (blue) drawn over a duct (green): signals to the front, ducts to the back."""
    green = "0,150,60"
    p.line([(-0.95, -0.55), (0.95, -0.55)], 0.22, color=green)               # the duct, behind
    p.line([(-0.1, -0.85), (-0.1, 0.1)], 0.12, color=BLUE)                    # head on its stem, in front
    p.fill([(-0.5, 0.05), (0.3, 0.05), (-0.1, 0.85)], BLUE)
    p.line([(0.65, 0.0), (0.65, 0.75)], 0.08, color=BLUE)                     # up arrow: to the front
    p.fill([(0.47, 0.6), (0.83, 0.6), (0.65, 0.92)], BLUE)


def pic_yellow_box(p):
    """A yellow box junction: a box with criss-cross diagonals at 45 degrees."""
    y = "215,170,0"
    p.line([(-0.9, -0.75), (0.9, -0.75), (0.9, 0.75), (-0.9, 0.75)], 0.12, closed=True, color=y)
    for k in range(-3, 4):                       # x - y = c and x + y = c, clipped to the box
        c = k * 0.5
        for sgn in (1, -1):
            pts = []
            for x in (-0.9, 0.9):
                yy = sgn * (x - c)
                pts.append((x, yy))
            (x0, y0), (x1, y1) = pts
            def clip(xa, ya, xb, yb):
                if abs(ya) > 0.75:
                    t = (math.copysign(0.75, ya) - ya) / (yb - ya)
                    xa, ya = xa + t * (xb - xa), ya + t * (yb - ya)
                return xa, ya
            a = clip(x0, y0, x1, y1); b = clip(x1, y1, x0, y0)
            if abs(a[1]) <= 0.751 and abs(b[1]) <= 0.751 and math.dist(a, b) > 0.05:
                p.line([a, b], 0.08, color=y)


def pic_key(p):
    p.line([(-0.9, -0.9), (0.9, -0.9), (0.9, 0.9), (-0.9, 0.9)], 0.07, closed=True)
    for k, y in enumerate((0.55, 0.15, -0.25, -0.65)):
        p.rect(-0.7, y - 0.12, -0.4, y + 0.12, [RED, BLUE, "green", SYMBOL][k])
        p.line([(-0.25, y), (0.7, y)], 0.07)


def pic_resize(p):
    p.line([(-0.7, 0), (0.7, 0)], 0.09)
    for s in (-1, 1):
        p.fill([(s * 1.0, 0), (s * 0.7, 0.22), (s * 0.7, -0.22)])
        p.line([(s * 1.05, -0.45), (s * 1.05, 0.45)], 0.06)


def pic_linetypes(p):
    for y, dash in ((0.6, 0.25), (0.0, 0.45), (-0.6, 0.12)):
        x = -1.0
        while x < 1.0:
            p.line([(x, y), (min(x + dash, 1.0), y)], 0.1)
            x += dash * 1.8


def pic_scale(p):
    x = -1.0
    while x < 1.0:
        p.line([(x, 0.55), (min(x + 0.3, 1.0), 0.55)], 0.1)
        x += 0.5
    p.text(0, -0.35, "LTS", 0.62)


def pic_reset(p):
    p.line([(0.65, 0.35), (0.0, 0.75), (-0.75, 0.0), (0.0, -0.75), (0.75, 0.0)], 0.12,
           bulges=[0, 0.41, 0.41, 0.41, 0])
    p.fill([(0.42, 0.62), (0.95, 0.55), (0.70, 0.12)])


def pic_colour(p):
    for k, (x, col) in enumerate(((-0.7, RED), (0.0, "green"), (0.7, BLUE))):
        p.rect(x - 0.3, -0.3, x + 0.3, 0.3, col)
        p.line([(x - 0.3, -0.3), (x + 0.3, -0.3), (x + 0.3, 0.3), (x - 0.3, 0.3)], 0.04, closed=True)


def pic_duct(p, label):
    green = "0,255,0"
    for x0, x1 in ((-1.7, -0.55), (0.55, 1.7)):
        p.rect(x0, -0.12, x1, 0.12, green)
    p.text(0, 0, label, 1.1, green)


def pic_yellow(p, double, amber="235,185,0"):
    """Waiting restriction: kerb with one or two yellow (or red) lines beside it
    (CADCraft does not draw the double line's linetype, so drawn here)."""
    p.rect(-1.1, 0.55, 1.1, 0.75, "128,128,128")          # kerb
    p.rect(-1.1, 0.25, 1.1, 0.40, amber)
    if double:
        p.rect(-1.1, -0.05, 1.1, 0.10, amber)
    p.rect(-1.1, -0.75, -1.0, -0.65, WHITE)               # keep the icon square


def pic_look(p):
    """LOOK with an arrow under it (the real marking is too long to read at 48 px)."""
    black = "0,0,0"
    p.text(0, 0.35, "LOOK", 0.9, black)
    p.rect(-1.0, -0.78, 0.55, -0.58, black)
    p.fill([(1.1, -0.68), (0.45, -0.33), (0.45, -1.03)], black)


def pic_cycle_slow(p):
    """SLOW with the cycle symbol above, to tell it from the SLOW for traffic."""
    from make_signs import pic_cycle
    pic_cycle(p.at(0, 0.62, 1.1), fg="0,0,0")
    p.text(0, -0.55, "SLOW", 0.85, "0,0,0")


def pic_dashes(p, mark, gap, label, color="0,0,0", w=0.16):
    """A broken line in its mark/gap proportions: mark, gap, mark, gap, mark
    across the icon (a real line is too thin to see at 48 px), with its name
    under it, since several share the same proportions."""
    k = 2.2 / (3 * mark + 2 * gap)
    p.text(0, -0.55, label, 0.62 if len(label) < 5 else 0.42, color)
    x = -1.1
    for i in range(3):
        p.rect(x, 0.25 - w / 2, x + mark * k, 0.25 + w / 2, color)
        x += (mark + gap) * k
    p.rect(-1.1, -1.1, -1.05, -1.05, WHITE)              # keep the icon square
    p.rect(1.05, 1.05, 1.1, 1.1, WHITE)


def pic_edge(p, ribs):
    p.rect(-1.1, -0.1, 1.1, 0.1, "0,0,0")
    if ribs:
        for i in range(7):
            x = -0.96 + i * 0.32
            p.rect(x - 0.04, -0.06, x + 0.04, 0.06, "160,160,160")
    p.rect(-1.1, -1.1, -1.05, -1.05, WHITE)
    p.rect(1.05, 1.05, 1.1, 1.1, WHITE)


def pic_tram_studs(p):
    amber = "235,185,0"
    for i in range(4):
        p.disc(-0.9 + i * 0.6, 0, 0.11, amber)
    p.rect(-1.1, -1.1, -1.05, -1.05, WHITE)
    p.rect(1.05, 1.05, 1.1, 1.1, WHITE)


def pic_rotate_block(p):
    """Any block: a square outline turned a little, its insertion point (red),
    and a turning arrow round it."""
    a = math.radians(20)
    sq = [(0.4 * math.sqrt(2) * math.cos(a + k * math.pi / 2), 0.4 * math.sqrt(2) * math.sin(a + k * math.pi / 2))
          for k in (0.5, 1.5, 2.5, 3.5)]
    p.line(sq, 0.09, closed=True)
    p.fill([(-0.1, 0.0), (0.1, 0.0)], "255,0,0", bulges=[1, 1])
    p.line([(0.62, -0.55), (0.85, 0.0), (0.62, 0.55), (0.0, 0.85), (-0.62, 0.55)], 0.08,
           bulges=[0.2, 0.2, 0.2, 0.2, 0])
    p.fill([(-0.85, 0.30), (-0.40, 0.80), (-0.82, 0.88)])


def repeat_icon(cmd):
    """The last command again: an arrow all the way round and a play mark, white on the road square."""
    from PIL import Image, ImageDraw
    k = 8                                               # drawn 8 times over, then shrunk
    im = Image.new("RGB", (SIZE * k, SIZE * k), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([k, k, 47 * k - 1, 47 * k - 1], fill=(107, 112, 117))
    at = lambda *ps: [(x * k, y * k) for x, y in ps]
    d.arc(at((8, 8), (40, 40)), -35, 250, fill="white", width=4 * k)
    d.polygon(at((17, 3.5), (28.5, 9.5), (18, 17)), fill="white")
    d.polygon(at((20, 17), (32, 24), (20, 31)), fill="white")
    im.resize((SIZE, SIZE), Image.LANCZOS).save(os.path.join(ICONS, cmd + ".png"))
    return cmd + ".png"


def pic_high_level(p):
    """A high level signal: two blue heads one beyond the other on the arm."""
    blue = "0,0,255"
    p.line([(0.0, -0.9), (0.0, 0.85)], 0.08, color=blue)
    p.fill([(-0.42, -0.45), (0.42, -0.45), (0.0, 0.2)], blue)
    p.fill([(-0.42, 0.2), (0.42, 0.2), (0.0, 0.85)], blue)

PICS = {
    "MHIGHLEVEL": pic_high_level,
    "MROTBLK": pic_rotate_block,
    "MLOOK": pic_look, "MCYCLESLOW": pic_cycle_slow,
    "MEDGE": lambda p: pic_edge(p, False), "MEDGERIB": lambda p: pic_edge(p, True),
    "MTRAMSTUDS": pic_tram_studs,
    "M1-1": lambda p: pic_dashes(p, 1, 1, "1-1"),
    "M1-3": lambda p: pic_dashes(p, 1, 3, "1-3"),
    "M1-5": lambda p: pic_dashes(p, 1, 5, "1-5"),
    "M2-7": lambda p: pic_dashes(p, 2, 7, "2-7"),
    "M2-4": lambda p: pic_dashes(p, 2, 4, "2-4"),
    "M3-6": lambda p: pic_dashes(p, 3, 6, "3-6"),
    "M4-2": lambda p: pic_dashes(p, 4, 2, "4-2"),
    "M6-3": lambda p: pic_dashes(p, 6, 3, "6-3"),
    "M600-300": lambda p: pic_dashes(p, 0.6, 0.3, "600-300"),
    "M300-150": lambda p: pic_dashes(p, 0.3, 0.15, "300-150"),

    "MOSS1": lambda p: pic_snap(p, 1, True), "MOSS2": lambda p: pic_snap(p, 2, True),
    "MOSS3": lambda p: pic_snap(p, 3, True), "MOSS1R": lambda p: pic_snap(p, 1, False),
    "MOSS2R": lambda p: pic_snap(p, 2, False), "MOSS3R": lambda p: pic_snap(p, 3, False),
    "MSINFORMATION": pic_info, "MINISIGSETTINGS": pic_gear,
    "MSSTANDARDS": lambda p: pic_sheet(p, "STD"), "MSSCHEDULE": lambda p: pic_sheet(p, "QTY"), "MSQUANTITIES": lambda p: pic_sheet(p, "\u00a3", big=True), "MSLOOPTABLE": pic_loop_table, "MSTITLEBLOCK": pic_title_block, "MSDRAWORDER": pic_draw_order, "MSINTERGREEN": pic_intergreen, "MSVISIBILITY": pic_visibility, "MSINTERGREENTABLE": lambda p: pic_sheet(p, "IG"), "MSYELLOWBOX": pic_yellow_box, "OPN": lambda p: pic_sheet(p, "dwt"),
    "MRSZ": pic_resize, "MLLT": pic_linetypes, "MSCALE": pic_scale, "MRST": pic_reset,
    "MDCOL": pic_colour,
    "MDYW": lambda p: pic_yellow(p, True), "MSYW": lambda p: pic_yellow(p, False), "MDRL": lambda p: pic_yellow(p, True, "210,30,30"),
}
for n in "123456789OX":
    PICS["MDUCT" + n] = (lambda n: lambda p: pic_duct(p, n))(n)



# ---------------------------------------------------------------------------
class Maker:
    def __init__(self):
        self.c = CC()

    def fresh(self):
        c = self.c
        c.tool("new_drawing", metric=True)
        c.ex("lisp", code='(setvar "insunits" 6)')
        c.ex("lisp", code="(setq *MS-ROOT* %s) (load (strcat *MS-ROOT* \"CADCraft/MiniSignals.lsp\")) "
                          "(ms-textstyle) \"ok\"" % lisp_str(ROOT + os.sep))
        c.ex("style", name="MS_Sign", font="arialbd.ttf")

    def count(self):
        return self.c.tool("inspect_drawing").get("entityCount", 0)

    def render(self, cmd):
        """Render at twice the size; thin line work is thickened so it reads as
        boldly as the sign icons, then everything is scaled down to SIZE."""
        from PIL import Image, ImageFilter
        path = os.path.join(ICONS, cmd + ".png")
        big = path + ".tmp.png"
        dark = cmd in DARK
        self.c.tool("render", fit=True, background="white",
                    width=SIZE * 2, height=SIZE * 2, path=big)
        im = Image.open(big).convert("RGB")
        os.remove(big)
        ink = sum(1 for px in im.getdata() if min(px) < 200) / (im.width * im.height)
        if ink < 0.15:
            im = im.filter(ImageFilter.MinFilter(5 if ink < 0.06 else 3))
        if dark:   # pale yellow on white: show it as a deeper amber
            im = Image.eval(im, lambda v: v)   # copy
            px = im.load()
            for y in range(im.height):
                for x in range(im.width):
                    r, g, b = px[x, y]
                    k = (255 - b) / 255.0
                    px[x, y] = (int(255 - k * 30), int(255 - k * 85), int(255 - k * 255))
        im.resize((SIZE, SIZE), Image.LANCZOS).save(path)
        return os.path.basename(path)

    def block(self, cmd):
        lay, cat, base, st = BLOCKS[cmd]
        self.fresh()
        r = self.c.ex("lisp", code="(oldstuff) (%s) (ms-insert-at %s %s %s (list 0 0) 1 0 nil) (oldback) \"ok\""
                      % (lay, lisp_str(cat), lisp_str(base), lisp_str(st) if st else "nil"))
        return r.get("error")

    def pole_head(self, cmd):
        base, st = POLE_HEAD[cmd]
        self.fresh()
        r = self.c.ex("lisp", code="(oldstuff) (T_Signals) "
                      "(ms-insert-at \"T_Signals\" \"Mpole\" \"Standard Pole\" (list 0 0) 1 0 nil) "
                      "(ms-insert-at \"T_Signals\" %s %s (list 0 0) 1 0 nil) (oldback) \"ok\""
                      % (lisp_str(base), lisp_str(st)))
        return r.get("error")

    def run(self, cmd):
        self.fresh()
        c = self.c

        def done(r):
            return isinstance(r, dict) and str(r.get("prompt", "")).startswith("Command")
        r = c.tool("command_line", text=cmd)
        for ans in RUN[cmd]:
            if done(r):
                return
            r = c.tool("command_line", text=ans)
        for _ in range(3):          # Enter only while the command still waits
            if done(r):
                return
            r = c.tool("command_line", text="")

    def pic(self, cmd):
        self.fresh()
        PICS[cmd](Pen(self.c, s=1.0))

    def make(self, cmd):
        if cmd in BLOCKS:
            err = self.block(cmd)
        elif cmd in POLE_HEAD:
            err = self.pole_head(cmd)
        elif cmd in RUN:
            err = self.run(cmd)
        elif cmd in PICS:
            err = self.pic(cmd)
        else:
            return None, "no icon recipe"
        if not self.count():
            return None, err or "nothing drawn"
        return self.render(cmd), None


GENERAL = ["MROTBLK", "MSREPEAT"]


# the Signals tab icons are drawn by make_signal_icons.py, not here
SIGNAL_ICONS = {"MPHP", "MPHS", "MPRI", "MSEC", "MHIGHLEVEL", "MSTUNNEL", "MPOLE", "MPED", "MPBU",
                "MSC", "VLOUVER", "HLOUVER", "MCONT", "MCAM", "BOXSIGN", "MSTARM", "MBRACKET",
                "MSPOLENUMBER", "MSPHASELETTER", "MLLCS", "MWIGWAG", "MSASL", "MSCROSSING", "MSFULLCROSSING", "MSZEBRA", "TACTILESTRAIGHT2", "TACTILESTRAIGHT3", "TACTILEPAVING", "MSPHASETABLE", "MSCABLESCHEDULE", "MSCHAMBERLABEL", "MSUPDATETABLE", "KEYBUILD", "MSDETECTZONE", "MSDROPKERB", "MSCROSSINGDIM"}


def main(only=None):
    rb = json.load(open(RIBBON))
    m = Maker()
    problems = []
    for panel in rb:
        if panel["name"] == "Signs General":
            continue
        for row in panel["rows"]:
            for b in [x for top in row for x in [top] + top.get("options", [])]:
                cmd = (b.get("cmd") or "").replace("^C^C", "").lstrip("_").upper()
                if not cmd or (only and cmd not in only):
                    continue
                if (b.get("icon") or "")[:-4].upper() in SIGNAL_ICONS:
                    continue          # drawn by make_signal_icons.py
                icon, err = m.make(cmd)
                if icon:
                    b["icon"] = icon
                    b.pop("dark", None)
                    print(cmd, icon)
                else:
                    problems.append((cmd, err))
                    print(cmd, "KEPT OLD ICON:", err)
    json.dump(rb, open(RIBBON, "w"), indent=1)
    # buttons kept outside ribbon.json, under the menu (GENERAL_BUTTONS in the ribbon)
    for cmd in GENERAL:
        if not only or cmd in only:
            icon, err = (repeat_icon(cmd), None) if cmd == "MSREPEAT" else m.make(cmd)
            print(cmd, icon or "KEPT OLD ICON: %s" % err)
            if not icon:
                problems.append((cmd, err))
    if problems:
        print("problems:", problems)


if __name__ == "__main__":
    main([a.upper() for a in sys.argv[1:]] or None)
