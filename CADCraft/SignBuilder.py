"""Sign Builder: directional signs to TSRGD 2016 Schedule 12, laid out by the
rules of the Traffic Signs Manual chapter 7 (2018/2019).

Version one draws three kinds of sign:
  flag      flag-type direction sign with a chevron end (TSM 7.1, figure 7-1)
  stack     stack-type advance direction sign, one to three directions with
            arrows, and a junction name panel (TSM section 4)
  confirm   route confirmatory sign: route number, destinations and
            distances (TSM section 8)

Everything is worked out in stroke widths (sw, a quarter of the x-height),
measured to the letter tiles of the Schedule 17 working drawings TM 1-3
(Transport Medium, light letters on dark grounds) and TH 1-3 (Transport
Heavy, dark letters on light grounds). The sign is drawn in a headless
cadcraft-cli at full size in metres, saved as a block in
CADCraft/Blocks/Generated/Signs and inserted by the Lisp command
MSSignInsert.

The letters are TEXT in the Transport fonts when they are installed, each
centred on its tile; without them Arial stands in (same spacing, wrong
letter shapes) and the checks say so.
"""
import glob, hashlib, json, math, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "Blocks", "Generated", "Signs")
NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0

# --------------------------------------------------------------------------
#  Tile widths in stroke widths (working drawings TM 1-3 and TH 1-3)
# --------------------------------------------------------------------------
_TM_UP = "A5.44 B5.88 C5.92 D6.16 E5.28 F4.76 G6.20 H6.40 I2.92 J3.72 K5.52 L4.28 M7.36 N6.72 O6.24 " \
         "P5.20 Q6.32 R5.64 S5.48 T4.36 U6.16 V5.20 W7.32 X5.12 Y4.92 Z4.76"
_TM_LO = "a4.44 b4.68 c4.12 d4.76 e4.36 f3.00 g4.56 h4.48 i2.16 j2.32 k4.32 l2.48 m6.56 n4.48 o4.72 " \
         "p4.72 q4.72 r3.20 s3.88 t3.24 u4.60 v3.92 w5.88 x4.16 y3.92 z3.88"
_TM_NUM = "13.16 24.80 35.08 45.28 54.88 65.04 74.16 85.20 95.12 05.32"
_TM_SYM = {"(": 4.20, ")": 4.20, "&": 5.04, "?": 5.52, ".": 2.12, ":": 2.12, ",": 2.60, "'": 1.56,
           "\u2019": 1.56, "-": 2.64, '"': 3.68, "/": 3.12, "\u00a3": 5.36, "%": 6.40,
           "\u00bc": 4.92, "\u00bd": 5.28, "\u00be": 5.92, "\u2153": 5.16, "\u2154": 6.60}
_TH_UP = "A5.68 B5.84 C6.04 D6.00 E5.44 F4.84 G6.24 H6.36 I2.92 J3.80 K5.52 L4.72 M7.44 N6.72 O6.32 " \
         "P5.36 Q6.44 R5.92 S5.84 T4.72 U6.28 V5.32 W7.72 X5.20 Y5.12 Z4.76"
_TH_LO = "a4.44 b4.88 c4.28 d4.76 e4.40 f3.16 g4.68 h4.76 i2.20 j2.84 k4.56 l2.52 m6.92 n4.76 o4.60 " \
         "p4.80 q4.80 r3.40 s4.00 t3.36 u4.80 v4.28 w6.40 x4.40 y4.24 z3.72"
_TH_NUM = "13.36 25.00 35.44 45.52 55.20 65.16 74.28 85.52 95.16 05.80"
_TH_SYM = {"(": 4.60, ")": 4.60, "&": 5.08, "?": 5.80, ".": 2.24, ":": 2.24, ",": 2.72, "'": 1.64,
           "\u2019": 1.64, "-": 2.84, '"': 4.04, "/": 3.24, "\u00a3": 5.60, "%": 6.40,
           "\u00bc": 5.20, "\u00bd": 5.44, "\u00be": 6.48, "\u2153": 5.44, "\u2154": 6.88}


def _table(*parts):
    t = {}
    for p in parts:
        for item in p.split():
            t[item[0]] = float(item[1:])
    return t


TILES = {"TM": dict(_table(_TM_UP, _TM_LO, _TM_NUM), **_TM_SYM),
         "TH": dict(_table(_TH_UP, _TH_LO, _TH_NUM), **_TH_SYM)}
# TM 1 / TH 1 notes 5 and 6: T, V and Y overlap a following a e g o r u;
# W takes a wider tile before T V X Y Z
OVERLAP = {"TM": {"T": 0.44, "V": 0.68, "Y": 0.48}, "TH": {"T": 0.48, "V": 0.52, "Y": 0.40}}
W_WIDE = {"TM": 7.56, "TH": 8.00}
WORD = 2.5            # TSM 2.3.2
TILE = 8.0            # TSM 2.2.3
CAP = 5.6             # capitals 5.6 sw, 0.4 sw below the top of the tile (TSM 2.2.4)
BASE = 2.0            # baseline 2 sw above the bottom of the tile
DESCENDERS = set("gjpqy,")
# How CADCraft draws each font, per unit of text height, measured on its
# renders: (x-height, height of the baseline above the insertion point).
# CADCraft gives the Transport fonts capitals 1.4 times the x-height, as
# the working drawings do, so sizing them by the x-height (4 sw) makes the
# capitals 5.6 sw too. Arial is sized by its capitals instead.
TEXT_METRICS = {"TM": (0.611, 0.122), "TH": (0.625, 0.124)}
FRACTIONS = {"1/4": "\u00bc", "1/2": "\u00bd", "3/4": "\u00be", "1/3": "\u2153", "2/3": "\u2154"}

# --------------------------------------------------------------------------
#  Colours (RGB) and the backgrounds of Schedule 12 Part 2
# --------------------------------------------------------------------------
RGB = {"green": (0, 112, 60), "white": (255, 255, 255), "black": (0, 0, 0), "yellow": (255, 210, 0),
       "blue": (0, 94, 184), "brown": (122, 62, 31), "red": (204, 0, 0)}
DARK = {"green", "blue", "brown", "black", "red"}

# key: label, background, border, legend colour, route number colour, Part 2
# item, x-height range (Part 2 column 4)
BACKS = {
    "primary": ("Primary route (dark green)", "green", "white", "white", "yellow", 2, 50, 300),
    "nonprimary": ("Non-primary or local route (white)", "white", "black", "black", "black", 3, 50, 300),
    "tourist": ("Tourist or leisure facility (brown)", "brown", "white", "white", "white", 5, 50, 400),
    "lorry": ("Goods vehicle route (black)", "black", "white", "white", "white", 7, 50, 400),
    "cycle": ("Cycle route (blue)", "blue", "white", "white", "white", 8, 25, 60),
}
# panels on stack signs (TSM 3.2, 3.3): background, legend, route number colour
PANELS = {"none": None,
          "green": ("Primary route panel (green)", "green", "white", "yellow"),
          "white": ("Non-primary route panel (white)", "white", "black", "black"),
          "brown": ("Tourist panel (brown)", "brown", "white", "white"),
          "blue": ("Motorway panel (blue)", "blue", "white", "white")}
# route number styles: plain tiles, or a patch (TSM 3.3.4, Part 3 item 4)
PATCHES = {"plain": None, "green": ("green", "yellow"), "blue": ("blue", "white")}
STANDARD_X = [50, 60, 75, 100, 125, 150, 200, 250, 300, 400]
ARROWS = {"Ahead": 90, "Ahead left": 135, "Left": 180, "Ahead right": 45, "Right": 0,
          "Back left": 225, "Back right": 315}
SIGN_TYPES = {"flag": "Flag direction sign", "stack": "Stack advance direction sign",
              "lane": "Lane advance direction sign", "map": "Map-type advance direction sign",
              "confirm": "Route confirmatory sign"}


# Symbols that can go beside a destination, from TSRGD Schedule 12 Part 11
# and (tourist and leisure facilities) Part 14:
# key: (name, reference, width sw, height sw, backgrounds allowed).
# Backgrounds are BACKS keys, plus "motorway" (Part 2 item 1) for a blue
# panel. The regulations give the sizes only in the diagrams; these follow
# the proportions of the TSM chapter 7 figures (a patch is 9.5 sw high, as a
# patched route number is) and are approximate.
_ALL = ("primary", "nonprimary", "tourist", "cycle")
SYMBOLS = {
    "airport": ("Airport", "Part 11 item 6", 9.0, 9.0, ("motorway", "primary", "nonprimary")),
    "railway": ("National railway station", "Part 11 item 7", 14.0, 8.0, ("motorway",) + _ALL),
    "ferry": ("Vehicular ferry", "Part 11 item 11", 12.0, 7.5, ("motorway",) + _ALL),
    "toilets": ("Public toilets", "Part 11 item 15", 12.0, 10.0, _ALL),
    "hospitalae": ("Hospital with A&E (red H)", "Part 11 item 21", 9.5, 9.5,
                   ("motorway", "primary", "nonprimary", "cycle")),
    "hospital": ("Hospital (blue H)", "Part 11 item 22", 9.5, 9.5, ("primary", "nonprimary", "cycle")),
    "parking": ("Parking (P)", "Part 11 item 25", 9.5, 9.5, _ALL),
    # Part 14: on a brown sign (Part 2 item 5), a cycle or pedestrian sign
    # (items 8, 9) or a brown panel (Part 9 item 4) only (Part 13 para 7)
    "t1": ("Tourist information (i)", "Part 14 item 1, T 1", 10.0, 10.0, ("tourist", "cycle")),
    "t2": ("Castle", "Part 14 item 2, T 2", 12.0, 10.0, ("tourist", "cycle")),
    "t3": ("Historic house", "Part 14 item 3, T 3", 12.0, 10.0, ("tourist", "cycle")),
    "t4": ("Picnic area", "Part 14 item 4, T 4", 12.0, 10.0, ("tourist", "cycle")),
    "t5": ("Youth hostel", "Part 14 item 5, T 5", 12.0, 10.0, ("tourist", "cycle")),
    "t6": ("Caravan site", "Part 14 item 6, T 6", 12.0, 10.0, ("tourist", "cycle")),
    "t7": ("Camping site", "Part 14 item 7, T 7", 12.0, 10.0, ("tourist", "cycle")),
    "t8": ("Woodland recreation area", "Part 14 item 8, T 8", 12.0, 10.0, ("tourist", "cycle")),
    "t10": ("Light refreshments (cup)", "Part 14 item 10, T 10", 12.0, 10.0, ("tourist", "cycle")),
    "t11": ("Restaurant (knife and fork)", "Part 14 item 11, T 11", 12.0, 10.0, ("tourist", "cycle")),
    "t12": ("Hotel or accommodation (bed)", "Part 14 item 12, T 12", 12.0, 10.0, ("tourist", "cycle")),
}
# the sign or panel colour a symbol stands on, as a SYMBOLS background key
GROUND_KEYS = {"green": "primary", "white": "nonprimary", "brown": "tourist", "blue": "motorway",
               "black": "lorry"}


def font_for(colour):
    """Transport Medium for light letters on dark grounds, Heavy for dark (TSM 2.1.1)."""
    return "TH" if colour == "black" else "TM"


def clean_distance(s):
    """'2 1/2', '2½' or '2.5' as the characters to show, else the text as typed."""
    s = (s or "").strip()
    if not s:
        return ""
    m = re.match(r"^(\d*)\s*(\d/\d)$", s)
    if m and m.group(2) in FRACTIONS:
        return m.group(1) + FRACTIONS[m.group(2)]
    m = re.match(r"^(\d+)\.(25|5|75)$", s)
    if m:
        return m.group(1) + {"25": "\u00bc", "5": "\u00bd", "75": "\u00be"}[m.group(2)]
    return s


def distance_value(s):
    v = 0.0
    for ch in s:
        if ch.isdigit():
            v = v * 10 + int(ch)
        elif ch in "\u00bc\u00bd\u00be\u2153\u2154":
            v += {"\u00bc": 0.25, "\u00bd": 0.5, "\u00be": 0.75, "\u2153": 1 / 3.0, "\u2154": 2 / 3.0}[ch]
        else:
            return None
    return v


# --------------------------------------------------------------------------
#  Words on tiles
# --------------------------------------------------------------------------
def tiles(text, font, route=False):
    """[(char, x of tile, tile width)], total width. Spaces are 2.5 sw (1.5
    after a comma); in a route number a letter and the numerals after it,
    and a numeral and a bracket, are 1 sw apart (TSM figure 2-2, 3-9)."""
    t = TILES[font]
    out, x, prev = [], 0.0, None
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == " ":
            x += 1.5 if prev == "," else WORD
            prev = " "
            i += 1
            continue
        nxt = text[i + 1] if i + 1 < len(text) else ""
        w = t.get(ch)
        if w is None:
            w = t.get(ch.upper(), 5.0)
        if ch == "W" and nxt in "TVXYZ" and nxt:
            w = W_WIDE[font]
        if route and prev and prev not in " (" and (
                (prev.isalpha() and ch.isdigit()) or (prev.isdigit() and ch == "(")):
            x += 1.0
        if prev in ("'", "\u2019") and ch in "bhkl":
            x += 0.5
        out.append((ch, x, w))
        x += w
        if ch in OVERLAP[font] and nxt in "aegoru" and nxt:
            x -= OVERLAP[font][ch]
        prev = ch
        i += 1
    return out, x


class Part:
    """Something on one line: words on tiles, or a route number patch."""

    def __init__(self, text, colour, route=False, patch=None, on=None):
        self.text, self.colour, self.route = text, colour, route
        self.patch = patch                # (patch colour, letter colour) or None
        self.border = bool(patch and patch[0] in DARK and on in DARK)
        self.font = font_for(patch[1] if patch else colour)
        self.chars, tw = tiles(text, self.font, route)
        self.w = tw + (2.0 + (1.0 if self.border else 0.0) if patch else 0.0)

    @property
    def desc(self):
        return not self.patch and any(c in DESCENDERS for c in self.text)


class Sym:
    """A Part 11 symbol on a line, centred on the tiles and raised 0.5 sw
    (TSM 3.5.1). ang is the way an aircraft points (90 = up)."""
    patch, border, desc, text, chars, route = None, False, False, "", [], False

    def __init__(self, key, on, colour, ang=90):
        self.key, self.on, self.colour = key, on, colour
        self.name, self.ref, self.w, self.h, self.backs = SYMBOLS[key]
        self.ang = ang

    @property
    def up(self):
        return max(0.0, (self.h - TILE) / 2.0 + 0.5)

    @property
    def down(self):
        return max(0.0, (self.h - TILE) / 2.0 - 0.5)


class Line:
    """One line of a block: parts side by side, 2.5 sw apart."""

    def __init__(self, parts, kind="tile", centre=False):
        self.parts, self.kind, self.centre = parts, kind, centre
        self.dist = None                  # distance shown at the right of this line
        self.w = sum(p.w for p in parts) + WORD * (len(parts) - 1)
        if any(p.patch or isinstance(p, Sym) for p in parts):
            self.kind = "patch"

    @property
    def border(self):
        return any(p.border for p in self.parts)

    @property
    def up(self):           # how far the line's box rises above its tiles
        u = (2.0 if self.border else 1.5) if any(p.patch for p in self.parts) else 0.0
        return max([u] + [p.up for p in self.parts if isinstance(p, Sym)])

    @property
    def down(self):
        return max([0.5 if self.border else 0.0] + [p.down for p in self.parts if isinstance(p, Sym)])

    @property
    def h(self):
        return TILE + self.up + self.down

    @property
    def desc(self):
        return any(p.desc for p in self.parts)

    @property
    def bracketed(self):
        return self.kind == "route" and self.parts and self.parts[0].text.startswith("(")


def line_gap(a, b, same_block=True):
    """Vertical space between two lines' boxes (TSM figures 3-16 and 3-17)."""
    ka = "patch" if a.kind == "patch" else "tile"
    if same_block:
        if b.kind == "patch":
            return 2.5 if ka == "patch" else (1.0 if a.desc else 0.5)
        if ka == "patch":
            return 2.0
        return 0.5 if b.bracketed else 0.0
    if b.kind == "patch":
        return 2.5
    return 4.0 if ka == "patch" else 2.0


class Block:
    """A place name (one or more lines) with its route number and distance."""

    def __init__(self, row, ctx, confirm=False, sdir=90):
        on, text, route_colour = ctx
        names = [n.strip() for n in (row.get("name") or "").split("/") if n.strip()]
        rno = (row.get("route") or "").strip()
        style = row.get("rstyle") or "plain"
        dist = clean_distance(row.get("dist"))
        patch = PATCHES.get(style)
        self.lines = [Line([Part(n, text)], centre=row.get("centre")) for n in names]
        if rno:
            rpart = Part(rno, route_colour, route=True, patch=patch, on=on)
            below = len(names) >= 3 or row.get("below")
            if self.lines and not below:
                last = self.lines[-1]
                self.lines[-1] = Line(last.parts + [rpart], centre=last.centre)
            else:
                self.lines.append(Line([rpart], kind="route" if not patch else "patch"))
        sym = row.get("symbol")
        if sym in SYMBOLS:
            sp = Sym(sym, on, text, sdir)
            if not self.lines:
                self.lines.append(Line([sp]))
            elif sym == "parking":           # the P always goes before its legend (TSM 6.1.11)
                self.lines[0] = Line([sp] + self.lines[0].parts, centre=self.lines[0].centre)
            else:
                ln = self.lines[0]
                self.lines[0] = Line(ln.parts + [sp], centre=ln.centre)
        if dist and self.lines:
            self.lines[0].dist = dist
        self.confirm = confirm

    def place(self):
        """Box tops of each line (y down from the block top) and the height."""
        ys, y = [], 0.0
        for i, ln in enumerate(self.lines):
            if i:
                y += line_gap(self.lines[i - 1], ln)
            ys.append(y)
            y += ln.h
        return ys, y


class Content:
    """Blocks stacked with block spacing, distances in a column on the right."""

    def __init__(self, rows, ctx, confirm=False, sdir=90):
        self.ctx = ctx
        self.blocks = [Block(r, ctx, confirm, sdir) for r in rows
                       if (r.get("name") or r.get("route") or r.get("symbol"))]
        self.confirm = confirm
        self.lines, self.tops = [], []
        y = 0.0
        prev = None
        for b in self.blocks:
            ys, h = b.place()
            if prev is not None:
                y += line_gap(prev, b.lines[0], same_block=confirm)
            for ln, t in zip(b.lines, ys):
                self.lines.append(ln)
                self.tops.append(y + t)
            y += h
            prev = b.lines[-1]
        self.h = y
        self.name_w = max([ln.w for ln in self.lines] or [0.0])
        dists = [ln.dist for ln in self.lines if ln.dist]
        self.int_w = self.frac_w = 0.0
        self.dist_font = font_for(ctx[1])
        for d in dists:
            ip = "".join(c for c in d if c.isdigit())
            fp = d[len(ip):]
            self.int_w = max(self.int_w, tiles(ip, self.dist_font)[1])
            self.frac_w = max(self.frac_w, tiles(fp, self.dist_font)[1])
        self.w = self.name_w + ((7.0 + self.int_w + self.frac_w) if dists else 0.0)

    @property
    def first(self):
        return self.lines[0] if self.lines else None

    @property
    def last(self):
        return self.lines[-1] if self.lines else None

    def bottom_margin(self):
        return 2.5 if (self.last and self.last.kind == "patch") else 1.5

    def draw(self, d, x0, ytop, width=None):
        """Draw with the block top at ytop (y up), left at x0."""
        width = self.w if width is None else width
        for ln, t in zip(self.lines, self.tops):
            tile_top = ytop - t - ln.up
            lx = x0
            if ln.centre:
                lx = x0 + (width - ln.w - ((7.0 + self.int_w + self.frac_w) if ln.dist else 0.0)) / 2.0
            for p in ln.parts:
                d.part(p, lx, tile_top)
                lx += p.w + WORD
            if ln.dist:
                ip = "".join(c for c in ln.dist if c.isdigit())
                fp = ln.dist[len(ip):]
                xr = x0 + width - self.frac_w          # right edge of the whole miles column
                iw = tiles(ip, self.dist_font)[1]
                d.words(ip, xr - iw, tile_top, self.ctx[1], self.dist_font)
                d.words(fp, xr, tile_top, self.ctx[1], self.dist_font)


# --------------------------------------------------------------------------
#  Shapes
# --------------------------------------------------------------------------
B90 = math.tan(math.pi / 8)          # bulge of a quarter circle


def rrect(x0, y0, x1, y1, r):
    """A rounded rectangle; r is one radius or (bottom-left, bottom-right,
    top-right, top-left). Vertices as (x, y, bulge)."""
    if not isinstance(r, (tuple, list)):
        r = (r, r, r, r)
    bl, br, tr, tl = [max(0.0, min(v, (x1 - x0) / 2, (y1 - y0) / 2)) for v in r]
    pts = []
    pts += [(x0 + bl, y0, 0.0), (x1 - br, y0, B90 if br else 0.0)]
    if br:
        pts += [(x1, y0 + br, 0.0)]
    pts += [(x1, y1 - tr, B90 if tr else 0.0)]
    if tr:
        pts += [(x1 - tr, y1, 0.0)]
    pts += [(x0 + tl, y1, B90 if tl else 0.0)]
    if tl:
        pts += [(x0, y1 - tl, 0.0)]
    pts += [(x0, y0 + bl, B90 if bl else 0.0)]
    # drop repeated points
    out = []
    for p in pts:
        if not out or abs(out[-1][0] - p[0]) > 1e-9 or abs(out[-1][1] - p[1]) > 1e-9:
            out.append(p)
        elif p[2]:
            out[-1] = p
    if len(out) > 1 and abs(out[0][0] - out[-1][0]) < 1e-9 and abs(out[0][1] - out[-1][1]) < 1e-9:
        out.pop()
    return out


def arrow_pts(length, ang_deg):
    """Directional arrow (S12-5-1, TSM figure 4-4), 8 sw wide, centred on
    its bounding box at (0, 0) once turned to ang_deg (0 = right)."""
    L = length
    pts = [(L, 0), (L - 8, 4), (L - 8 + 8 / 3.0, 4 / 3.0), (0, 4 / 3.0), (0, -4 / 3.0),
           (L - 8 + 8 / 3.0, -4 / 3.0), (L - 8, -4)]
    a = math.radians(ang_deg)
    rot = [(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in pts]
    xs, ys = [p[0] for p in rot], [p[1] for p in rot]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return [(x - cx, y - cy, 0.0) for x, y in rot], max(xs) - min(xs), max(ys) - min(ys)


def chevron_w(h):
    """Width of the chevron for a flag sign h sw high (TSM figure 7-1)."""
    for lim, w in ((19, 3), (27, 4), (35, 5), (43, 6), (51, 7), (59, 8)):
        if h < lim:
            return w
    return 8


# A simplified aircraft seen from above, nose up, 1 unit long
_AC = [(0.0, 0.5), (0.055, 0.43), (0.06, 0.14), (0.5, -0.08), (0.5, -0.17), (0.06, -0.06), (0.055, -0.31),
       (0.2, -0.43), (0.2, -0.5), (0.0, -0.45)]
AIRCRAFT = _AC + [(-u, v) for u, v in reversed(_AC[1:-1])]
# A simplified vehicle ferry, 12 sw long: hull, deck house, funnel
FERRY = [[(0, 3.0), (12, 3.0), (10.8, 0), (1.2, 0)],
         [(2.4, 3.6), (9.6, 3.6), (9.6, 5.3), (2.4, 5.3)],
         [(6.4, 5.9), (8.2, 5.9), (8.6, 7.5), (6.8, 7.5)]]


# Simplified pictograms, in sw within each symbol's box (bottom left 0, 0).
# Each is a list of (part, outline): "f" in the legend colour, "b" cut back
# to the colour of the ground (the brown parts of a Part 14 diagram take the
# ground colour, Part 13 para 8). Outlines are (x, y, bulge).
def _R(x0, y0, x1, y1):
    return [(x0, y0, 0.0), (x1, y0, 0.0), (x1, y1, 0.0), (x0, y1, 0.0)]


def _C(cx, cy, r):
    return [(cx - r, cy, 1.0), (cx + r, cy, 1.0)]


def _P(*xy):
    return [(xy[i], xy[i + 1], 0.0) for i in range(0, len(xy), 2)]


def _railway(W=14.0):
    """The double arrow: two rails joined by a diagonal, a barb at each
    outer end, all the diagonals at 60 degrees; turns into itself through
    180 degrees about the middle of its W x 8 box."""
    t, k = 1.3, math.tan(math.radians(30))
    dw = t / math.sin(math.radians(60))
    a = (W - dw - 4.0 * k) / 2.0
    e = W - 0.5                              # the right-hand tip
    top = [_P(a, 6.0, e, 6.0, e, 6.0 - t, a + t * k, 6.0 - t),          # the top rail
           _P(e - dw, 6.0 - t, e, 6.0 - t, e - 3.3 * k, 8.0, e - dw - 3.3 * k, 8.0)]  # its barb
    diag = _P(a, 6.0, a + dw, 6.0, W - a, 2.0, W - a - dw, 2.0)
    rot = [[(W - x, 8.0 - y, b) for x, y, b in sh] for sh in top]
    return [("f", sh) for sh in top + rot + [diag]]


PICTOS = {
    "railway": _railway(),
    "toilets": [("f", _C(3.0, 8.7, 1.15)), ("f", _R(1.6, 3.4, 4.4, 7.2)),
                ("f", _R(1.75, 0.0, 2.85, 3.5)), ("f", _R(3.15, 0.0, 4.25, 3.5)),
                ("f", _C(9.0, 8.7, 1.15)), ("f", _P(8.0, 7.2, 10.0, 7.2, 11.3, 2.6, 6.7, 2.6)),
                ("f", _R(8.05, 0.0, 8.85, 2.7)), ("f", _R(9.15, 0.0, 9.95, 2.7)),
                ("f", _R(5.75, 0.0, 6.25, 10.0))],
    "t1": [("f", [(1.0, 0.0, 0.0), (9.0, 0.0, B90), (10.0, 1.0, 0.0), (10.0, 9.0, B90), (9.0, 10.0, 0.0),
                  (1.0, 10.0, B90), (0.0, 9.0, 0.0), (0.0, 1.0, B90)]),
           ("b", _C(5.0, 7.7, 1.1)), ("b", _R(4.1, 2.2, 5.9, 5.9)), ("b", _R(3.4, 1.4, 6.6, 2.4)),
           ("b", _R(3.4, 5.1, 4.1, 5.9))],
    "t2": [("f", _R(1.0, 0.0, 11.0, 6.0)),
           ("f", _R(0.0, 0.0, 3.4, 8.2)), ("f", _R(8.6, 0.0, 12.0, 8.2)),
           ("f", _R(0.0, 8.2, 1.0, 9.4)), ("f", _R(2.4, 8.2, 3.4, 9.4)),
           ("f", _R(8.6, 8.2, 9.6, 9.4)), ("f", _R(11.0, 8.2, 12.0, 9.4)),
           ("f", _R(4.2, 6.0, 5.2, 7.2)), ("f", _R(6.8, 6.0, 7.8, 7.2)),
           ("b", [(5.0, 0.0, 0.0), (7.0, 0.0, 0.0), (7.0, 2.6, 1.0), (5.0, 2.6, 0.0)]),
           ("b", _R(1.3, 5.2, 2.1, 6.6)), ("b", _R(9.9, 5.2, 10.7, 6.6))],
    "t3": [("f", _R(0.5, 0.0, 11.5, 6.2)), ("f", _P(0.0, 6.2, 12.0, 6.2, 6.0, 9.6)),
           ("b", _R(5.2, 0.0, 6.8, 2.8)),
           ("b", _R(1.6, 3.6, 2.8, 5.2)), ("b", _R(3.6, 3.6, 4.8, 5.2)), ("b", _R(7.2, 3.6, 8.4, 5.2)),
           ("b", _R(9.2, 3.6, 10.4, 5.2)), ("b", _R(1.6, 0.8, 2.8, 2.4)), ("b", _R(3.6, 0.8, 4.8, 2.4)),
           ("b", _R(7.2, 0.8, 8.4, 2.4)), ("b", _R(9.2, 0.8, 10.4, 2.4))],
    "t4": [("f", _R(0.8, 6.4, 11.2, 7.6)), ("f", _R(0.0, 3.0, 12.0, 4.0)),
           ("f", _P(3.0, 6.4, 4.3, 6.4, 2.3, 0.0, 1.0, 0.0)), ("f", _P(7.7, 6.4, 9.0, 6.4, 11.0, 0.0, 9.7, 0.0))],
    "t5": [("f", _R(0.5, 0.0, 6.5, 5.0)), ("f", _P(-0.3, 5.0, 7.3, 5.0, 3.5, 8.6)),
           ("b", _R(2.8, 0.0, 4.2, 2.6)),
           ("f", _P(7.8, 2.2, 12.0, 2.2, 9.9, 10.0)), ("f", _R(9.4, 0.0, 10.4, 2.4))],
    "t6": [("f", [(0.6, 2.0, 0.0), (10.0, 2.0, 0.0), (10.0, 8.0, 0.3), (8.4, 9.6, 0.0), (2.2, 9.6, 0.3),
                  (0.6, 8.0, 0.0)]),
           ("f", _R(10.0, 2.0, 12.0, 2.7)), ("b", _C(4.0, 2.0, 2.2)), ("f", _C(4.0, 2.0, 1.6)),
           ("b", _C(4.0, 2.0, 0.6)), ("b", _R(2.0, 5.2, 8.6, 8.0))],
    "t7": [("f", _P(0.0, 0.0, 12.0, 0.0, 6.6, 9.0, 6.6, 10.0, 5.4, 10.0, 5.4, 9.0)),
           ("b", _P(3.8, 0.0, 8.2, 0.0, 6.0, 5.0))],
    "t8": [("f", _P(0.0, 2.4, 5.6, 2.4, 2.8, 8.4)), ("f", _R(2.3, 0.0, 3.3, 2.6)),
           ("f", _P(4.8, 1.6, 12.0, 1.6, 8.4, 10.0)), ("f", _R(7.8, 0.0, 9.0, 1.8))],
    "t10": [("f", _R(0.0, 0.4, 10.4, 1.4)),
            ("f", [(1.4, 2.0, 0.0), (8.6, 2.0, 0.0), (9.4, 7.6, 0.0), (0.6, 7.6, 0.0)]),
            ("f", _C(9.6, 5.4, 1.9)), ("b", _C(9.6, 5.4, 0.95)),
            ("f", _P(5.2, 8.2, 6.0, 8.2, 6.4, 10.0, 5.6, 10.0))],
    "t11": [("f", _R(2.6, 0.0, 3.6, 5.6)), ("f", [(1.2, 5.6, 0.0), (5.0, 5.6, 0.0), (5.0, 6.8, 0.0),
                                                  (1.2, 6.8, 0.0)]),
            ("f", _R(1.2, 6.8, 1.9, 10.0)), ("f", _R(2.75, 6.8, 3.45, 10.0)), ("f", _R(4.3, 6.8, 5.0, 10.0)),
            ("f", _R(8.0, 0.0, 9.0, 5.6)), ("f", [(7.6, 5.6, 0.0), (9.6, 5.6, 0.0), (9.6, 10.0, 0.45),
                                                  (7.6, 6.6, 0.0)])],
    "t12": [("f", _R(0.0, 0.0, 1.2, 8.0)), ("f", _R(0.0, 2.4, 12.0, 4.4)), ("f", _R(10.8, 0.0, 12.0, 6.0)),
            ("f", _R(1.6, 4.8, 4.6, 6.6)), ("f", [(5.0, 4.8, 0.0), (10.6, 4.8, 0.0), (10.6, 5.8, 0.0),
                                                 (9.8, 6.6, 0.0), (5.0, 6.6, 0.0)])],
}


# --------------------------------------------------------------------------
#  The drawing list
# --------------------------------------------------------------------------
class Draw:
    """Collects fills and letters in sw, y up."""

    def __init__(self):
        self.fills, self.chars = [], []

    def fill(self, colour, pts):
        self.fills.append((colour, pts))

    def words(self, text, x, tile_top, colour, font, route=False):
        chars, w = tiles(text, font, route)
        base = tile_top - TILE + BASE
        for ch, cx, cw in chars:
            self.chars.append((ch, x + cx + cw / 2.0, base, font, colour))
        return w

    def symbol(self, p, x, y0):
        """Draw symbol p with its box's bottom left at (x, y0)."""
        w, h = p.w, p.h
        if p.key in ("hospital", "hospitalae", "parking"):
            col = "red" if p.key == "hospitalae" else "blue"
            if p.on in DARK:            # white edge on the inside of the patch (Part 11 items 21, 22, 25)
                self.fill("white", rrect(x, y0, x + w, y0 + h, 1.0))
                self.fill(col, rrect(x + 0.5, y0 + 0.5, x + w - 0.5, y0 + h - 0.5, 0.5))
            else:
                self.fill(col, rrect(x, y0, x + w, y0 + h, 1.0))
            self.chars.append(("P" if p.key == "parking" else "H", x + w / 2.0, y0 + (h - CAP) / 2.0, "TM", "white"))
        elif p.key == "airport":
            ang = p.ang % 360
            if 180 < ang < 360:          # the aircraft must not point downwards (Part 11 item 6)
                ang = 0 if ang > 270 else 180
            a = math.radians(ang - 90)
            L = min(w, h)
            out = []
            for ux, uy in AIRCRAFT:
                px, py = ux * L, uy * L
                out.append((x + w / 2.0 + px * math.cos(a) - py * math.sin(a),
                            y0 + h / 2.0 + px * math.sin(a) + py * math.cos(a), 0.0))
            self.fill(p.colour, out)
        elif p.key == "ferry":
            k = w / 12.0
            for shape in FERRY:
                self.fill(p.colour, [(x + u * k, y0 + v * k, 0.0) for u, v in shape])
        elif p.key in PICTOS:
            for part, pts in PICTOS[p.key]:
                self.fill(p.colour if part == "f" else p.on, [(x + u, y0 + v, b) for u, v, b in pts])

    def part(self, p, x, tile_top):
        if isinstance(p, Sym):
            self.symbol(p, x, tile_top - TILE + (TILE - p.h) / 2.0 + 0.5)
        elif p.patch:
            bg, fg = p.patch
            b = 0.5 if p.border else 0.0
            top, bot = tile_top + 1.5, tile_top - TILE
            if b:
                self.fill("white", rrect(x, bot - b, x + p.w, top + b, 1.5))
            self.fill(bg, rrect(x + b, bot, x + p.w - b, top, 1.0))
            self.words(p.text, x + b + 1.0, tile_top, fg, p.font, route=True)
        else:
            self.words(p.text, x, tile_top, p.colour, p.font, route=p.route)

    def bounds(self):
        xs = [p[0] for _, pts in self.fills for p in pts]
        ys = [p[1] for _, pts in self.fills for p in pts]
        return min(xs), min(ys), max(xs), max(ys)


def round_z(x):
    """Rounding step for the sign size (TSM 2.6.2): 5% of the x-height,
    rounded up to 5 mm. Returned in sw."""
    z = math.ceil(0.05 * x / 5.0 - 1e-9) * 5.0
    return z / (x / 4.0)


def _up(v, step):
    return math.ceil(v / step - 1e-9) * step


# --------------------------------------------------------------------------
#  Layouts
# --------------------------------------------------------------------------
def layout(sign):
    """(Draw, width sw, height sw, messages). Messages: (level, text)."""
    kind = sign.get("type", "flag")
    back = BACKS.get(sign.get("back", "primary"), BACKS["primary"])
    x = float(sign.get("x") or 100)
    msgs = check(sign)
    d = Draw()
    if kind == "flag":
        W, H = _flag(sign, back, x, d, msgs)
    elif kind == "stack":
        W, H = _stack(sign, back, x, d, msgs)
    elif kind == "lane":
        W, H = _lane(sign, back, x, d, msgs)
    elif kind == "map":
        W, H = _map(sign, back, x, d, msgs)
    else:
        W, H = _confirm(sign, back, x, d, msgs)
    return d, W, H, msgs


def _ctx(back):
    return (back[1], back[3], back[4])


def _flag(sign, back, x, d, msgs):
    rows = sign.get("sections", [{}])[0].get("rows", [])
    c = Content(rows, _ctx(back), sdir=180 if sign.get("point") == "left" else 0)
    if not c.lines:
        raise ValueError("Enter at least one destination.")
    bw = 1.5
    H = bw + 2.5 + c.h + c.bottom_margin() + bw
    rz = round_z(x) if sign.get("round", True) else 0
    if rz:
        H2 = _up(H, rz)
        extra_v = (H2 - H) / 2.0
        H = H2
    else:
        extra_v = 0.0
    W = chevron_w(H)
    if H > 59:
        msgs.append(("warn", "The sign is %.0f sw high: over 59 sw two or more smaller signs are recommended "
                             "(TSM figure 7-1)." % H))
    tan60, sin60 = math.tan(math.radians(60)), math.sin(math.radians(60))
    L = (H / 2.0) / tan60                            # length of the point
    dlim = bw + 1.5 * W + 2.0                        # legend keeps 2 sw off the chevron (TSM 7.1.3)
    top = H - bw - 2.5 - extra_v                     # top of the legend block
    left = bw + 2.5                                  # from the square end
    # the length of the rectangular part: every line's tiles inside the limit
    need = 0.0
    for ln, t in zip(c.lines, c.tops):
        y_top = top - t
        y_bot = y_top - ln.h
        right = left + (c.w if ln.dist else ln.w)
        for y in (y_top, y_bot):
            # limit at y: Lr + L - |y - H/2|/tan60 - dlim/sin60 >= right
            need = max(need, right - L + abs(y - H / 2.0) / tan60 + dlim / sin60)
    Lr = need
    if rz:
        Lr = _up(Lr + L, rz) - L
    total = Lr + L
    point_left = sign.get("point", "right") == "left"

    def X(v):
        return total - v if point_left else v

    def poly(pts):
        return [(X(px), py, -b if point_left else b) for px, py, b in pts]

    def outline(inset):
        """The sign outline moved in by inset."""
        ex = inset / sin60          # sideways shift of the sloping edges
        r_out = max(0.0, 3.0 - inset)
        tipx = total - ex
        # where the sloping edges meet the top and bottom (moved in)
        ytop, ybot = H - inset, inset
        xt = Lr + L - (ytop - H / 2.0) / tan60 - ex
        xb = Lr + L - (H / 2.0 - ybot) / tan60 - ex
        pts = []
        pts += [(inset + r_out, ybot, 0.0), (xb, ybot, 0.0), (tipx, H / 2.0, 0.0), (xt, ytop, 0.0),
                (inset + r_out, ytop, B90 if r_out else 0.0)]
        if r_out:
            pts += [(inset, ytop - r_out, 0.0), (inset, ybot + r_out, B90)]
        else:
            pts += [(inset, ybot, 0.0)]
        return pts

    d.fill(back[2], poly(outline(0.0)))
    d.fill(back[1], poly(outline(bw)))
    # the chevron: a band W wide, W/2 in from the border, stopping 1.5 sw
    # short of the top and bottom borders
    da, db = bw + W / 2.0, bw + 1.5 * W
    y0, y1 = bw + 1.5, H - bw - 1.5

    def vx(y, dd):
        return Lr + L - abs(y - H / 2.0) / tan60 - dd / sin60
    ch = [(vx(y0, da), y0, 0.0), (total - da / sin60, H / 2.0, 0.0), (vx(y1, da), y1, 0.0),
          (vx(y1, db), y1, 0.0), (total - db / sin60, H / 2.0, 0.0), (vx(y0, db), y0, 0.0)]
    d.fill(back[2], poly(ch))
    # the legend reads left to right whichever way the sign points: on a
    # sign pointing left it moves along to end 2.5 sw from the square end
    # (the clearance from the chevron is the same, as the sign is symmetrical)
    dx = (total - 2 * left - c.w) if point_left else 0.0
    sub = Draw()
    c.draw(sub, left + dx, top)
    d.chars += sub.chars
    d.fills += sub.fills
    return total, H


def _stack(sign, back, x, d, msgs):
    secs = [s for s in sign.get("sections", []) if any((r.get("name") or r.get("route")) for r in s.get("rows", []))]
    if not secs:
        raise ValueError("Enter at least one destination.")
    bw, div = 1.5, 1.0
    built = []
    for s in secs:
        pan = PANELS.get(s.get("panel") or "none")
        ang = ARROWS.get(s.get("arrow", "Ahead"), 90)
        if pan:
            c = Content(s.get("rows", []), (pan[1], pan[2], pan[3]), sdir=ang)
            pb = 0.5 if (pan[1] in DARK and back[1] in DARK) else 0.0
            cw, chh = c.w + 5.0 + 2 * pb, c.h + 2.5 + c.bottom_margin() + 2 * pb
            panel_like = True
        else:
            c = Content(s.get("rows", []), _ctx(back), sdir=ang)
            pb, cw, chh, panel_like = 0.0, c.w, c.h, False
        single = len(c.lines) == 1 and not pan or (pan and chh <= 14)
        alen = 14.0 if (ang == 90 and single) else 16.0
        apts, aw, ah = arrow_pts(alen, ang)
        right = ang in (0, 45, 315)
        tile_bottom = 2.5 if (panel_like or (c.last and c.last.kind == "patch")) else 1.5
        inner_h = max(ah + 5.0, chh + 2.5 + tile_bottom)
        need_w = 2.5 + aw + 2.5 + cw + 2.5
        built.append(dict(c=c, pan=pan, pb=pb, cw=cw, chh=chh, panel_like=panel_like, apts=apts, aw=aw, ah=ah,
                          right=right, inner_h=inner_h, need_w=need_w, tb=tile_bottom))
    hd = _header(sign, back)
    inner_w = max([b["need_w"] for b in built] + [hd["w"] if hd else 0.0])
    rz = round_z(x) if sign.get("round", True) else 0
    H = bw * 2 + sum(b["inner_h"] for b in built) + div * (len(built) - 1) + ((hd["h"] + 1.5) if hd else 0.0)
    extra_v = 0.0
    if rz:
        H2 = _up(H, rz)
        extra_v = (H2 - H) / (2.0 * len(built))
        H = H2
        W = _up(inner_w + 2 * bw, rz)
        inner_w = W - 2 * bw
    else:
        W = inner_w + 2 * bw
    d.fill(back[2], rrect(0, 0, W, H, 3.0))
    y = H - bw
    if hd:
        hd["draw"](d, bw, W - bw, y)
        y -= hd["h"] + 1.5
    for i, b in enumerate(built):
        h = b["inner_h"] + 2 * extra_v
        r_top = 1.5 if i == 0 else div
        r_bot = 1.5 if i == len(built) - 1 else div
        d.fill(back[1], rrect(bw, y - h, W - bw, y, (r_bot, r_bot, r_top, r_top)))
        # arrow: centred vertically, 2.5 sw from the left (or right) border
        acx = (bw + 2.5 + b["aw"] / 2.0) if not b["right"] else (W - bw - 2.5 - b["aw"] / 2.0)
        acy = y - h / 2.0
        arrow_col = "red" if back[1] == "red" else ("black" if back[1] == "white" else "white")
        d.fill(arrow_col, [(acx + px, acy + py, 0.0) for px, py, _ in b["apts"]])
        # the legend: 2.5 sw from the arrow
        # ranged left: beside a left arrow, or from the left border when the arrow is on the right
        lx = bw + 2.5 + (0.0 if b["right"] else b["aw"] + 2.5)
        if b["ah"] + 5.0 >= b["chh"] + 2.5 + b["tb"]:      # the arrow sets the height
            if b["panel_like"]:
                ctop = acy + b["chh"] / 2.0
            else:     # top gap 1 sw more than the bottom gap (TSM 4.2.1)
                gap_b = (h - b["chh"] - 1.0) / 2.0
                ctop = y - h + gap_b + b["chh"]
        else:
            ctop = y - 2.5 - extra_v
        c = b["c"]
        if b["pan"]:
            pb = b["pb"]
            if pb:
                d.fill("white", rrect(lx, ctop - b["chh"], lx + b["cw"], ctop, 1.5))
            d.fill(b["pan"][1], rrect(lx + pb, ctop - b["chh"] + pb, lx + b["cw"] - pb, ctop - pb, 1.0))
            c.draw(d, lx + pb + 2.5, ctop - pb - 2.5)
        else:
            c.draw(d, lx, ctop)
        y -= h + div
    return W, H


LANE_ARROWS = {"Ahead": 90, "Left": 180, "Right": 0}
# the distances to the junction a lane sign may show (TSM 6.1.9)
JUNCTION_DISTANCES = ["2", "1\u00be", "1\u2154", "1\u00bd", "1\u2153", "1\u00bc", "1", "\u00be", "\u2154",
                      "\u00bd", "\u2153"]


def junction_distance(s):
    """'1/2' or '½' as the characters to show, or '' for none."""
    s = (s or "").strip().lower().replace("m", "").replace("miles", "").replace("mile", "").strip()
    if not s:
        return ""
    m = re.match(r"^(\d*)\s*(\d/\d)$", s)
    if m and m.group(2) in FRACTIONS:
        return m.group(1) + FRACTIONS[m.group(2)]
    return clean_distance(s)


def adv_distance(s):
    """The distance to the junction on an advance direction sign: '300 yds'
    or a mile figure such as '½ m'; '' for none; None if not understood."""
    s = (s or "").strip().lower()
    if not s:
        return ""
    m = re.match(r"^(\d+)\s*(y|yd|yds|yard|yards)\.?$", s)
    if m:
        return "%d yds" % int(m.group(1))
    v = junction_distance(s)
    if distance_value(v) is None:
        return None
    return v + " m"


def _header(sign, back, dist=True):
    """The band across the top of a stack, lane or map-type sign: the
    junction number in a black patch at the left (TSM 3.13), the junction
    name in the middle (TSM 3.11) and, when dist, the distance to the
    junction at the right. None when there is nothing to show; else a dict
    with h, the width w it needs, and draw(d, x0, x1, ytop)."""
    font = font_for(back[3])
    jlines = [n.strip() for n in (sign.get("junction") or "").strip().upper().split("/") if n.strip()]
    jnum = (sign.get("jnum") or "").strip().upper()
    np_ = Part(jnum, "white", route=True, patch=("black", "white"), on=back[1]) if jnum else None
    dtext = adv_distance(sign.get("jdist")) if dist else ""
    if not dtext:
        dtext = ""
    if not (jlines or np_ or dtext):
        return None
    dwid = tiles(dtext, font)[1] if dtext else 0.0
    nw = max([tiles(n, font)[1] for n in jlines] or [0.0])
    pw = np_.w if np_ else 0.0
    b = 0.5 if (np_ and np_.border) else 0.0
    side = max(pw + 1.5 + 5.0 if np_ else 0.0, dwid + 2.5 + 5.0 if dtext else 0.0)
    if jlines:
        w = nw + 2 * max(side, 2.5)
    else:
        w = (pw + 1.5 if np_ else 2.5) + (2.5 if (np_ and dtext) else 0.0) + (dwid + 2.5 if dtext else 0.0)
    h = max(4.0 + TILE * len(jlines) if jlines else 0.0, 3.0 + TILE + 1.5 + 2 * b if np_ else 0.0,
            4.0 + TILE if dtext else 0.0)

    def draw(d, x0, x1, ytop):
        d.fill(back[1], rrect(x0, ytop - h, x1, ytop, 1.5))
        tt = ytop - 2.5 - 0.3 - (h - 4.0 - TILE * len(jlines)) / 2.0        # lowered 0.3 sw (TSM 3.11.2)
        for n in jlines:
            d.words(n, (x0 + x1 - tiles(n, font)[1]) / 2.0, tt, back[3], font)
            tt -= TILE
        if np_:                              # 1.5 sw in from the top left of the band
            d.part(np_, x0 + 1.5, ytop - 1.5 - b - 1.5)
        if dtext:
            d.words(dtext, x1 - 2.5 - dwid, ytop - (h - TILE) / 2.0 - 0.5, back[3], font)
    return dict(h=h, w=w, draw=draw)


def turn_arrow_pts(right=True):
    """The curved turn arrow of a lane sign (TSM figure 6-1): 14 sw wide and
    18 sw high, its shaft rising from (0, 0), the bend of radius 4 inside."""
    t = 8 / 3.0
    b = B90
    pts = [(0, 0, 0.0), (t, 0, 0.0), (t, 8 + 2 / 3.0, -b), (6 + 2 / 3.0, 12 + 2 / 3.0, 0.0),
           (8 + 2 / 3.0, 12 + 2 / 3.0, 0.0), (6, 10, 0.0), (14, 14, 0.0), (6, 18, 0.0),
           (8 + 2 / 3.0, 15 + 1 / 3.0, 0.0), (6 + 2 / 3.0, 15 + 1 / 3.0, b), (0, 8 + 2 / 3.0, 0.0)]
    if right:
        return pts
    # mirrored: the bulge of each arc moves to the other end of its piece
    m = [(14 - px, py) for px, py, _ in pts]
    bul = [bb for _, _, bb in pts]
    n = len(pts)
    out = []
    for i in range(n):
        j = (n - i) % n                      # walk backwards
        prev = (j - 1) % n
        out.append((m[j][0], m[j][1], bul[prev]))
    return out


def _lane(sign, back, x, d, msgs):
    """Dedicated lane advance direction sign (TSM 6.1, figures 6-1 and 6-2):
    destination blocks over their lanes, 18 sw arrows, a bar under a block
    that serves two or more lanes, and broken lane lines."""
    secs = [s for s in sign.get("sections", []) if any(
        (r.get("name") or r.get("route") or r.get("symbol")) for r in s.get("rows", []))]
    if not secs:
        raise ValueError("Enter at least one destination.")
    bw = 1.5
    col = "red" if back[1] == "red" else ("black" if back[1] == "white" else "white")
    groups = []
    for s in secs:
        n = max(1, min(4, int(s.get("lanes") or 1)))
        arrow = s.get("arrow", "Ahead")
        if arrow not in LANE_ARROWS:
            msgs.append(("error", "A lane sign has ahead arrows and curved turn arrows only: '%s' is drawn as "
                                  "ahead (TSM 6.1, S12-5-3)." % arrow))
            arrow = "Ahead"
        pan = PANELS.get(s.get("panel") or "none")
        ang = LANE_ARROWS[arrow]
        if pan:
            c = Content(s.get("rows", []), (pan[1], pan[2], pan[3]), sdir=ang)
            pb = 0.5 if (pan[1] in DARK and back[1] in DARK) else 0.0
            cw, chh = c.w + 5.0 + 2 * pb, c.h + 2.5 + c.bottom_margin() + 2 * pb
        else:
            c = Content(s.get("rows", []), _ctx(back), sdir=ang)
            pb, cw, chh = 0.0, c.w, c.h
        boxed = bool(pan) or (c.last and c.last.kind == "patch")
        gap = 2.5 if boxed else 1.5          # legend to the bar or the arrow head (TSM 6.1.3)
        above = (3.5 if n > 1 else 0.0) + gap + chh
        aw = 8.0 if arrow == "Ahead" else 14.0
        lane_w = max(aw + 6.0, (cw + 5.0 - (n - 1)) / n)
        groups.append(dict(c=c, pan=pan, pb=pb, cw=cw, chh=chh, n=n, arrow=arrow, above=above, lane=lane_w))
    jd = junction_distance(sign.get("jdist"))
    if jd:
        if jd not in JUNCTION_DISTANCES:
            msgs.append(("error", "The distance to the junction may be 2, 1\u00be, 1\u2154, 1\u00bd, 1\u2153, "
                                  "1\u00bc, 1, \u00be, \u2154, \u00bd or \u2153 m; any other needs special "
                                  "authorisation (TSM 6.1.9)."))
        jtext = jd + " m"
        jfont = font_for(back[3])
        jwid = tiles(jtext, jfont)[1]
        g0 = groups[0]
        aw0 = 8.0 if g0["arrow"] == "Ahead" else 14.0
        # the arrow stays centred in its lane, with the distance 2.5 sw either side of it
        g0["lane"] = max(g0["lane"], aw0 + 2 * (jwid + 5.0))
    widest = max(g["lane"] for g in groups)
    for g in groups:                       # the widest lane at most twice the narrowest (TSM 6.1.4)
        g["lane"] = max(g["lane"], widest / 2.0)
    lanes = sum(g["n"] for g in groups)
    inner_w = sum(g["n"] * g["lane"] for g in groups) + (lanes - 1) * 1.0
    hd = _header(sign, back, dist=False)
    inner_w = max(inner_w, hd["w"] if hd else 0.0)
    body = 20.5 + max(g["above"] for g in groups) + 2.5
    H = 2 * bw + body + ((hd["h"] + 1.5) if hd else 0.0)
    W = inner_w + 2 * bw
    rz = round_z(x) if sign.get("round", True) else 0
    if rz:
        H2, W2 = _up(H, rz), _up(W, rz)
        body += H2 - H
        extra = W2 - W
        for g in groups:
            g["lane"] += extra / lanes
        H, W = H2, W2
    d.fill(back[2], rrect(0, 0, W, H, 3.0))
    top = H - bw
    if hd:
        hd["draw"](d, bw, W - bw, top)
        top -= hd["h"] + 1.5
    d.fill(back[1], rrect(bw, bw, W - bw, top, 1.5))
    atop = bw + 20.5                       # the tops of the arrows (TSM 6.1.3)

    def lane_line(lx, ytop):
        """A broken line 1 sw wide: 8 sw marks, 4 sw gaps, from 1.5 sw above
        the bottom border; a cut-short top mark is kept if 3 sw or more."""
        y = bw + 1.5
        while y < ytop - 1e-6:
            y2 = min(y + 8.0, ytop)
            if y2 - y >= 3.0 - 1e-6:
                d.fill(col, [(lx, y, 0.0), (lx + 1, y, 0.0), (lx + 1, y2, 0.0), (lx, y2, 0.0)])
            y += 12.0
    if jd:                                 # bottom left, 1.5 sw above the border (figure 6-2)
        d.words(jtext, bw + 2.5, bw + 1.5 + TILE, back[3], jfont)
    gx = bw
    for gi, g in enumerate(groups):
        L, n = g["lane"], g["n"]
        g_left, g_right = gx, gx + n * L + (n - 1)
        for i in range(n):
            lx = gx + i * (L + 1)
            cx = lx + L / 2.0
            if g["arrow"] == "Ahead":
                pts, aw, ah = arrow_pts(18.0, 90)
                d.fill(col, [(cx + px, bw + 2.5 + 9.0 + py, 0.0) for px, py, _ in pts])
            else:
                d.fill(col, [(cx - 7.0 + px, bw + 2.5 + py, bb)
                             for px, py, bb in turn_arrow_pts(g["arrow"] == "Right")])
            if i < n - 1:                  # between lanes to the same place: up to 1 sw above the arrows
                lane_line(lx + L, atop + 1.0)
        if n > 1:                          # the bar, 2.5 sw from the lane lines or border (TSM 6.1.4)
            d.fill(col, [(g_left + 2.5, atop + 2.5, 0.0), (g_right - 2.5, atop + 2.5, 0.0),
                         (g_right - 2.5, atop + 3.5, 0.0), (g_left + 2.5, atop + 3.5, 0.0)])
        if gi < len(groups) - 1:           # between destinations: up to 1.5 sw short of the top
            lane_line(g_right, top - 1.5)
        lx = g_left + 2.5
        ctop = top - 2.5
        c = g["c"]
        if g["pan"]:
            pb = g["pb"]
            if pb:
                d.fill("white", rrect(lx, ctop - g["chh"], lx + g["cw"], ctop, 1.5))
            d.fill(g["pan"][1], rrect(lx + pb, ctop - g["chh"] + pb, lx + g["cw"] - pb, ctop - pb, 1.0))
            c.draw(d, lx + pb + 2.5, ctop - pb - 2.5)
        else:
            c.draw(d, lx, ctop)
        gx = g_right + 1.0
    return W, H


# Route arm widths on map-type signs (TSM 5.2.1, S12-7-1)
ARM_WIDTHS = {"Primary route or motorway (6 sw)": 6.0, "Numbered or important route (4 sw)": 4.0,
              "Local road (2.5 sw)": 2.5}
MAP_ARMS = ("Ahead", "Left", "Right")      # the sections of a map-type sign, in order
JUNCTIONS = {"junction": "T-junction or crossroads", "roundabout": "Roundabout"}


def _blockinfo(s, back, ang):
    """A destination block with its panel, as on stack-type signs."""
    pan = PANELS.get(s.get("panel") or "none")
    if pan:
        c = Content(s.get("rows", []), (pan[1], pan[2], pan[3]), sdir=ang)
        pb = 0.5 if (pan[1] in DARK and back[1] in DARK) else 0.0
        return dict(c=c, pan=pan, pb=pb, w=c.w + 5.0 + 2 * pb, h=c.h + 2.5 + c.bottom_margin() + 2 * pb,
                    boxed=True)
    c = Content(s.get("rows", []), _ctx(back), sdir=ang)
    return dict(c=c, pan=None, pb=0.0, w=c.w, h=c.h, boxed=bool(c.last and c.last.kind == "patch"))


def _drawblock(d, b, lx, ctop):
    c = b["c"]
    if b["pan"]:
        pb = b["pb"]
        if pb:
            d.fill("white", rrect(lx, ctop - b["h"], lx + b["w"], ctop, 1.5))
        d.fill(b["pan"][1], rrect(lx + pb, ctop - b["h"] + pb, lx + b["w"] - pb, ctop - pb, 1.0))
        c.draw(d, lx + pb + 2.5, ctop - pb - 2.5)
    else:
        c.draw(d, lx, ctop)


def arm_pts(bx, by, ang, length, w, point=True):
    """A route arm from (bx, by) on its centre line, ang degrees, length to
    the tip; pointed with 45 degree edges, or square ended."""
    a = math.radians(ang)
    ux, uy = math.cos(a), math.sin(a)
    nx, ny = -uy, ux
    h = w / 2.0
    tx, ty = bx + ux * length, by + uy * length
    if point:
        sx, sy = tx - ux * h, ty - uy * h
        pts = [(bx - nx * h, by - ny * h), (sx - nx * h, sy - ny * h), (tx, ty), (sx + nx * h, sy + ny * h),
               (bx + nx * h, by + ny * h)]
    else:
        pts = [(bx - nx * h, by - ny * h), (tx - nx * h, ty - ny * h), (tx + nx * h, ty + ny * h),
               (bx + nx * h, by + ny * h)]
    return [(px, py, 0.0) for px, py in pts]


def fillet_pts(px, py, u, v, r=1.0):
    """The fillet of radius r in the corner at (px, py) between edges running
    along unit vectors u and v (TSM 5.7.3)."""
    sx, sy = px + u[0] * r, py + u[1] * r
    ex, ey = px + v[0] * r, py + v[1] * r
    cx, cy = px + (u[0] + v[0]) * r, py + (u[1] + v[1]) * r
    cross = (sx - cx) * (ey - cy) - (sy - cy) * (ex - cx)
    return [(px, py, 0.0), (sx, sy, B90 if cross > 0 else -B90), (ex, ey, 0.0)]


def ring_pts(cx, cy, ro, ri, gap_from, gap_to):
    """A roundabout ring, open between the angles gap_from and gap_to
    (degrees, gap_from < gap_to), as one outline."""
    sweep = 360.0 - (gap_to - gap_from)
    b = math.tan(math.radians(sweep / 2.0) / 4.0)      # each half of the sweep as one arc
    a0, am, a1 = gap_to, gap_to + sweep / 2.0, gap_to + sweep

    def P(r, a):
        return cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))
    pts = [P(ro, a0) + (b,), P(ro, am) + (b,), P(ro, a1) + (0.0,),
           P(ri, a1) + (-b,), P(ri, am) + (-b,), P(ri, a0) + (0.0,)]
    return pts


def _map(sign, back, x, d, msgs):
    """Map-type advance direction sign for a T-junction, a crossroads or a
    normal roundabout (TSM 5.1 to 5.7 and 5.10, figures 5-2 to 5-7, 5-13)."""
    secs = list(sign.get("sections", [])) + [{}] * 3
    rbt = sign.get("junction_type") == "roundabout"
    bw = 1.5
    col = "red" if back[1] == "red" else ("black" if back[1] == "white" else "white")
    arms = {}
    for name, s, ang in zip(MAP_ARMS, secs[:3], (90, 180, 0)):
        has = any((r.get("name") or r.get("route") or r.get("symbol")) for r in s.get("rows", []))
        w = ARM_WIDTHS.get(s.get("width"), 6.0 if back[1] == "green" else 4.0)
        ntr = bool(s.get("ntr")) and name != "Ahead"
        arms[name] = dict(w=w, b=_blockinfo(s, back, ang) if has else None, ang=ang,
                          stub=(not has and s.get("road", True)) or (ntr and not has), ntr=ntr)
    A, Lf, Rt = arms["Ahead"], arms["Left"], arms["Right"]
    if not (A["b"] or Lf["b"] or Rt["b"]):
        raise ValueError("Enter at least one destination.")
    wv = A["w"]                              # the approach and ahead arm
    margin = lambda b: 2.5 if b["boxed"] else 1.5
    NTR_T = 2.0                              # the red bar: 2 sw deep, 4 sw longer than the arm is wide
    NTR_B = 0.5 if back[1] in DARK else 0.0  # with a white edge on a dark ground

    def ntr_half(arm):
        return arm["w"] / 2.0 + 2.0 + NTR_B
    # --- horizontal: offsets from the centre line of the vertical arm ---
    if rbt:
        R, RI = 12.0, 7.0

        def side_off(arm):                   # from the centre to the near edge of a block below the arm
            dy = arm["w"] / 2.0 + 2.5
            return max(wv / 2.0 + 2.5, math.sqrt(max(0.0, 14.5 ** 2 - dy ** 2)))
    else:
        def side_off(arm):
            return wv / 2.0 + 2.5

    def side_need(arm):
        if arm["ntr"]:                       # the arm runs on past its block to the red bar
            return arm_len(arm) + NTR_T / 2.0 + NTR_B + 2.5
        if arm["b"]:
            return side_off(arm) + arm["b"]["w"] + 2.5
        if arm["stub"]:
            return (R if rbt else wv / 2.0) + arm["w"] + 2.5
        return (R if rbt else wv / 2.0) + 2.5

    def arm_len(arm):
        """From the centre line to the end of a no through road arm."""
        if arm["b"]:
            return side_off(arm) + arm["b"]["w"] + 2.5 + NTR_T / 2.0
        return (R if rbt else wv / 2.0) + max(arm["w"], 4.0) + 2.5
    ahw = A["b"]["w"] / 2.0 + 2.5 if A["b"] else 0.0
    left = max(side_need(Lf), ahw, (R + 2.5) if rbt else 0.0)
    right = max(side_need(Rt), ahw, (R + 2.5) if rbt else 0.0)
    inner_w = left + right
    # --- vertical: the height of the side arms' centre line above the inner bottom ---
    ws = max(Lf["w"] if (Lf["b"] or Lf["stub"]) else 0.0, Rt["w"] if (Rt["b"] or Rt["stub"]) else 0.0)
    if rbt:
        yc = 1.5 + 8.5 + R                   # approach arm at least 8.5 sw (TSM 5.10.1)
    else:
        yc = 1.5 + 8.5 + ws / 2.0
    for arm in (Lf, Rt):
        if arm["b"]:
            yc = max(yc, margin(arm["b"]) + arm["b"]["h"] + 2.5 + arm["w"] / 2.0)
        if arm["ntr"]:                       # the red bar clear of the bottom
            yc = max(yc, 1.5 + ntr_half(arm))
    if rbt:
        tip = yc + R + 12.0                  # exit arms at least 12 sw (TSM 5.10.1)
    else:
        tip = yc + ws / 2.0 + 12.5           # forward arm at least 12.5 sw (TSM 5.3.3)
    for arm in (Lf, Rt):
        if arm["ntr"]:
            tip = max(tip, yc + ntr_half(arm) + 1.5)
    if A["b"]:
        inner_h = tip + 1.5 + A["b"]["h"] + 2.5
    elif A["stub"]:
        tip = (yc + R + wv) if rbt else (yc + ws / 2.0 + wv)
        inner_h = tip + 2.5
    else:
        inner_h = (yc + R + 2.5) if rbt else (yc + ws / 2.0 + 2.5)
    for arm in (Lf, Rt):
        if arm["ntr"]:
            inner_h = max(inner_h, yc + ntr_half(arm) + 2.5)
    hd = _header(sign, back)
    inner_w = max(inner_w, hd["w"] if hd else 0.0)
    W = inner_w + 2 * bw
    H = inner_h + 2 * bw + ((hd["h"] + 1.5) if hd else 0.0)
    rz = round_z(x) if sign.get("round", True) else 0
    ex = ey = 0.0
    if rz:
        W2, H2 = _up(W, rz), _up(H, rz)
        ex, ey = W2 - W, H2 - H
        W, H = W2, H2
    xc = bw + left + ex / 2.0 + (inner_w - left - right) / 2.0
    d.fill(back[2], rrect(0, 0, W, H, 3.0))
    top = H - bw
    if hd:
        hd["draw"](d, bw, W - bw, top)
        top -= hd["h"] + 1.5
    d.fill(back[1], rrect(bw, bw, W - bw, top, 1.5))
    y0 = bw                                  # the inner bottom
    yc += y0
    tip += y0 + ey                           # extra height lengthens the forward arm
    # --- the route symbol ---
    if rbt:
        d.fill(col, ring_pts(xc, yc, R, RI, -60.0, -30.0))
        d.fill(col, arm_pts(xc, y0 + 1.5, 90, yc - 9.5 - (y0 + 1.5), wv, point=False))
        if A["b"]:
            d.fill(col, arm_pts(xc, yc + 9.5, 90, tip - yc - 9.5, wv))
        elif A["stub"]:
            d.fill(col, arm_pts(xc, yc + 9.5, 90, R - 9.5 + wv, wv, point=False))
    else:
        d.fill(col, arm_pts(xc, y0 + 1.5, 90, yc - (y0 + 1.5), wv, point=False))
        if A["b"]:
            d.fill(col, arm_pts(xc, yc, 90, tip - yc, wv))
        else:
            # no forward destinations: a stub (or just the corner of a T)
            up = (ws / 2.0 + wv) if A["stub"] else ws / 2.0
            d.fill(col, arm_pts(xc, yc - 0.01, 90, up, wv, point=False))
    for arm, sgn in ((Lf, -1), (Rt, 1)):
        start = (9.5 if rbt else 0.0)
        if arm["ntr"]:
            ln = arm_len(arm)
            d.fill(col, arm_pts(xc + sgn * start, yc, arm["ang"], ln - start, arm["w"], point=False))
            bx = xc + sgn * ln
            hb, hh = NTR_T / 2.0, arm["w"] / 2.0 + 2.0
            if NTR_B:
                d.fill("white", rrect(bx - hb - NTR_B, yc - hh - NTR_B, bx + hb + NTR_B, yc + hh + NTR_B, 0.5))
            d.fill("red", rrect(bx - hb, yc - hh, bx + hb, yc + hh, 0.0))
            if arm["b"]:
                off = side_off(arm)
                lx = xc + off if sgn > 0 else xc - off - arm["b"]["w"]
                _drawblock(d, arm["b"], lx, yc - arm["w"] / 2.0 - 2.5)
        elif arm["b"]:
            off = side_off(arm)
            # the tip two thirds along the block from its near end (TSM 5.3.4)
            reach = off + arm["b"]["w"] * 2.0 / 3.0
            if rbt:
                reach = max(reach, R + 12.0)
            d.fill(col, arm_pts(xc + sgn * start, yc, arm["ang"], reach - start, arm["w"]))
            lx = xc + off if sgn > 0 else xc - off - arm["b"]["w"]
            _drawblock(d, arm["b"], lx, yc - arm["w"] / 2.0 - 2.5)
        elif arm["stub"]:
            d.fill(col, arm_pts(xc + sgn * start, yc, arm["ang"], (R if rbt else wv / 2.0) + arm["w"] - start,
                                arm["w"], point=False))
        else:
            continue
        if not rbt:                          # fillets where the side arm meets the vertical arm
            ex_ = xc + sgn * wv / 2.0
            h = arm["w"] / 2.0
            if A["b"] or A["stub"]:          # above: only where the vertical arm carries on up
                d.fill(col, fillet_pts(ex_, yc + h, (0, 1), (sgn, 0)))
            d.fill(col, fillet_pts(ex_, yc - h, (0, -1), (sgn, 0)))
    if A["b"]:
        aw = A["b"]["w"]
        lx = min(max(xc - aw / 2.0, bw + 2.5), W - bw - 2.5 - aw)
        _drawblock(d, A["b"], lx, tip + 1.5 + A["b"]["h"])
    return W, H


def _confirm(sign, back, x, d, msgs):
    rows = sign.get("sections", [{}])[0].get("rows", [])
    c = Content(rows, _ctx(back), confirm=True)
    hdr = (sign.get("header") or "").strip()
    hstyle = PATCHES.get(sign.get("hstyle") or "plain")
    if not c.lines and not hdr:
        raise ValueError("Enter the route number and at least one destination.")
    bw = 1.5
    hl = Line([Part(hdr, back[4], route=True, patch=hstyle, on=back[1])]) if hdr else None
    gap = (3.0 if hstyle else 1.5) if hl else 0.0
    inner_w = max(c.w, hl.w if hl else 0.0) + 5.0
    H = bw + 2.5 + (hl.h + gap if hl else 0.0) + c.h + c.bottom_margin() + bw
    W = inner_w + 2 * bw
    rz = round_z(x) if sign.get("round", True) else 0
    ev = eh = 0.0
    if rz:
        H2, W2 = _up(H, rz), _up(W, rz)
        ev, eh = (H2 - H) / 2.0, (W2 - W) / 2.0
        H, W = H2, W2
    d.fill(back[2], rrect(0, 0, W, H, 3.0))
    d.fill(back[1], rrect(bw, bw, W - bw, H - bw, 1.5))
    y = H - bw - 2.5 - ev
    if hl:
        hx = (W - hl.w) / 2.0
        d.part(hl.parts[0], hx, y - hl.up)
        y -= hl.h + gap
    c.draw(d, bw + 2.5 + eh, y, width=max(c.w, (hl.w if hl else 0.0)))
    return W, H


# --------------------------------------------------------------------------
#  Checks against TSRGD 2016 Schedule 12 and the TSM
# --------------------------------------------------------------------------
def check(sign):
    msgs = []
    kind = sign.get("type", "flag")
    key = sign.get("back", "primary")
    back = BACKS.get(key, BACKS["primary"])
    try:
        x = float(sign.get("x") or 0)
    except ValueError:
        x = 0
    lo, hi = back[6], back[7]
    if not lo <= x <= hi:
        msgs.append(("error", "x-height %g mm is outside %d to %d mm for a %s sign (TSRGD Sch 12 Part 2 "
                              "item %d, column 4)." % (x, lo, hi, back[0].split(" (")[0].lower(), back[5])))
    elif x not in STANDARD_X:
        msgs.append(("info", "%g mm is not one of the standard x-heights %s mm (TSM 2.5.9, Appendix E)%s."
                     % (x, ", ".join(str(v) for v in STANDARD_X),
                        "; use a multiple of 5 mm" if x % 5 else "")))
    secs = sign.get("sections", [])
    if kind not in ("stack", "lane", "map"):
        secs = secs[:1]
    if kind == "lane":
        n_l = sum(max(1, int(s.get("lanes") or 1)) for s in secs if s.get("rows"))
        if n_l > 5:
            msgs.append(("warn", "%d lanes: a lane sign this wide is hard to read; consider gantry signs "
                                 "(TSM 6.1)." % n_l))
        if any(r.get("dist") for s in secs for r in s.get("rows", [])):
            msgs.append(("warn", "Distances to destinations should not normally be shown on lane signs "
                                 "(TSM 6.1.9)."))
    if kind == "stack" and len([s for s in secs if s.get("rows")]) > 3:
        msgs.append(("error", "A stack-type sign should not show more than three directions: use a map-type "
                              "sign (TSM 4.1.1)."))
    if kind == "stack":
        angs = [ARROWS.get(s.get("arrow", "Ahead"), 90) for s in secs if s.get("rows")]
        for i in range(len(angs)):
            for j in range(i + 1, len(angs)):
                diff = abs(angs[i] - angs[j]) % 360
                diff = min(diff, 360 - diff)
                if diff < 45:
                    msgs.append(("warn", "Two arrows are only %d\u00b0 apart; they should ideally be at least "
                                         "45\u00b0 apart (TSM 4.2.4)." % diff))
    n_dest = 0
    for s in secs:
        pan = s.get("panel") or "none"
        if kind == "flag" and pan in ("green", "white", "blue"):
            msgs.append(("error", "Flag signs may carry tourist panels and route number patches, but not blue, "
                                  "dark green or white destination panels (TSM 7.1.1, Sch 12 Part 8)."))
        if pan != "none" and PANELS[pan] and PANELS[pan][1] == back[1]:
            msgs.append(("warn", "A %s on a sign of the same colour has no meaning (TSM 3.2)."
                         % PANELS[pan][0].split(" (")[0].lower()))
        ground = PANELS[pan][1] if pan != "none" and PANELS.get(pan) else back[1]
        for r in s.get("rows", []):
            names = [n for n in (r.get("name") or "").split("/") if n.strip()]
            n_dest += len(names) or (1 if r.get("route") else 0)
            st = r.get("rstyle") or "plain"
            if r.get("route") and st != "plain":
                if PATCHES[st][0] == ground:
                    msgs.append(("error", "A %s route number patch on a %s background: patches show routes of "
                                          "a higher status only (TSM 3.2.3)." % (st, ground)))
                if st == "green" and ground == "green":
                    pass
            if r.get("route") and st == "plain" and ground == "brown":
                msgs.append(("warn", "Route numbers must be white on blue or black, yellow on dark green or "
                                     "black on white (Sch 12 Part 3 item 4): on a brown ground put %s on a patch."
                             % r.get("route")))
            if r.get("route") and st == "plain" and re.match(r"^\(?M\d", r.get("route", "")) and ground != "blue":
                msgs.append(("warn", "Motorway route number %s: motorway numbers on other signs go on a blue "
                                     "patch (TSM 3.2.3, Sch 12 Part 3 item 4 para 5)." % r.get("route")))
            sym = r.get("symbol")
            gkey = GROUND_KEYS.get(PANELS[pan][1]) if pan != "none" and PANELS.get(pan) else key
            if sym in SYMBOLS and gkey not in SYMBOLS[sym][4]:
                where = (PANELS[pan][0].split(" (")[0].lower() if gkey != key
                         else back[0].split(" (")[0].lower() + " sign")
                msgs.append(("error", "The %s symbol (Sch 12 %s) is not allowed on a %s%s." % (
                    SYMBOLS[sym][0].split(" (")[0].lower(), SYMBOLS[sym][1], where,
                    ": tourist symbols go on brown signs or brown panels (Sch 12 Part 13 para 7)"
                    if sym.startswith("t") else "")))
            dist = clean_distance(r.get("dist"))
            if dist:
                v = distance_value(dist)
                if v is None:
                    msgs.append(("error", "Distance '%s': use whole miles or quarter-mile fractions, e.g. 3 or "
                                          "2 1/2 (TSM 3.9.3)." % r.get("dist")))
                else:
                    frac = v - int(v)
                    if frac and v >= 3:
                        msgs.append(("error", "%s: distances of 3 miles or more are to the nearest mile "
                                              "(TSM 3.9.3)." % dist))
                    elif frac and abs(frac * 4 - round(frac * 4)) > 1e-6 and abs(v - 2 / 3.0) > 1e-6:
                        msgs.append(("error", "%s: fractions are to the nearest quarter mile; only \u2154 is "
                                              "allowed otherwise, for under a mile (TSM 3.9.3, Sch 12 Part 26)."
                                     % dist))
                if kind == "stack" and not any(n.strip() for n in names) and not r.get("route"):
                    pass
    if n_dest > 6:
        msgs.append(("warn", "%d destinations: more than 6 takes over the 4 second reading time "
                             "(TSM Appendix D)." % n_dest))
    if kind in ("stack", "map") and (sign.get("jdist") or "").strip() and adv_distance(sign["jdist"]) is None:
        msgs.append(("error", "Distance to the junction '%s': give yards (300 yds) or miles (1/2, 1 1/4) "
                              "(TSM 3.9)." % sign["jdist"]))
    if (sign.get("jnum") or "").strip() and not re.match(r"^\d{1,3}[A-Z]?$", sign["jnum"].strip().upper()):
        msgs.append(("warn", "Junction number '%s': normally a number, perhaps with a letter (e.g. 24, 6A) "
                             "(TSM 3.13)." % sign["jnum"]))
    if kind == "confirm" and not (sign.get("header") or "").strip():
        msgs.append(("warn", "A route confirmatory sign normally shows the route number at the top (TSM 8.1)."))
    return msgs


# --------------------------------------------------------------------------
#  Drawing in a headless CADCraft
# --------------------------------------------------------------------------
def find_font(weight):
    """A Transport Medium or Heavy font file installed on this computer: its
    file name, or None."""
    dirs = ["/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.local/share/fonts"),
            os.path.expanduser("~/.fonts"), os.path.join(HERE, "Fonts")]
    if sys.platform.startswith("win"):
        dirs = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
    for dd in dirs:
        for f in glob.glob(os.path.join(dd, "**", "*.[tT][tT][fF]"), recursive=True):
            n = os.path.basename(f).lower().replace(" ", "").replace("-", "").replace("_", "")
            if "transport" in n and weight in n and "greek" not in n:
                return os.path.basename(f)
    return None


class Headless:
    """A cadcraft-cli MCP server of our own, with no window."""

    def __init__(self, cli):
        self.p = subprocess.Popen([cli, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, creationflags=NO_WINDOW)
        self.i = 0
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "mini-signals-signs", "version": "1"}})
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        self.p.stdin.flush()

    def rpc(self, m, params):
        self.i += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.i, "method": m, "params": params}) + "\n")
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("The headless CADCraft stopped.")
            r = json.loads(line)
            if r.get("id") == self.i:
                return r

    def tool(self, name, **a):
        r = self.rpc("tools/call", {"name": name, "arguments": a})
        if "error" in r:
            raise RuntimeError(r["error"])
        res = r["result"]
        txt = res["content"][0].get("text", "") if res.get("content") else ""
        if res.get("isError"):
            raise RuntimeError(txt)
        try:
            return json.loads(txt)
        except ValueError:
            return txt

    def ex(self, command, **params):
        return self.tool("execute", command=command, params=params)

    def close(self):
        try:
            self.p.stdin.close()
            self.p.terminate()
        except Exception:
            pass


def _handles(r):
    if isinstance(r, dict):
        if r.get("handle"):
            return [r["handle"]]
        if r.get("handles"):
            return list(r["handles"])
    return []


def sign_name(sign):
    h = hashlib.sha1(json.dumps(sign, sort_keys=True).encode("utf-8")).hexdigest()[:8].upper()
    return {"flag": "MS-Flag-", "stack": "MS-Stack-", "confirm": "MS-Route-", "lane": "MS-Lane-",
            "map": "MS-Map-"}.get(sign.get("type"), "MS-Sign-") + h


def draw(cc, sign, preview=None, save=None):
    """Draw the sign in the headless CADCraft cc at full size in metres, its
    base point the bottom middle. Optionally render a preview PNG and save it
    as a drawing. Returns (width mm, height mm, messages, fonts found)."""
    d, W, H, msgs = layout(sign)
    x = float(sign.get("x") or 100)
    s = x / 4000.0                                  # metres per sw
    cc.tool("new_drawing", metric=True)
    cc.ex("lisp", code='(setvar "insunits" 6) (setvar "clayer" "0") "ok"')
    fonts = {"TM": find_font("medium"), "TH": find_font("heavy")}
    for k, f in fonts.items():
        cc.ex("style", name="MS_" + k, font=f or ("arial.ttf" if k == "TM" else "arialbd.ttf"))
    if not (fonts["TM"] and fonts["TH"]):
        msgs.append(("warn", "The Transport Medium and Heavy fonts are not installed, so Arial stands in: the "
                             "spacing and sizes are right but the letter shapes are not (TSM 2.1)."))

    hts = {}
    for k in ("TM", "TH"):
        if fonts[k]:
            xr, off = TEXT_METRICS[k]
            hts[k] = (4.0 / xr, off * 4.0 / xr)
        else:
            hts[k] = (CAP, 0.0)

    def P(px, py):
        return [round((px - W / 2.0) * s, 6), round(py * s, 6)]
    for col, pts in d.fills:
        verts = [{"p": P(px, py), "bulge": b} if b else P(px, py) for px, py, b in pts]
        pl = _handles(cc.ex("pline", vertices=verts, closed=True))
        hh = _handles(cc.ex("hatch", handles=pl, pattern="SOLID", associative=False))
        cc.ex("properties.set", handles=pl + hh, color="%d,%d,%d" % RGB[col])
        cc.ex("draworder.front", handles=pl + hh)
    code = []
    for ch, cx, by, font, col in d.chars:
        r, g, b = RGB[col]
        th, dy = hts[font]
        tx, ty = P(cx, by - dy)
        esc = ch.replace("\\", "\\\\").replace('"', '\\"')
        code.append('(entmake (list (quote (0 . "TEXT")) (quote (8 . "0")) (cons 420 %d) (list 10 %f %f 0.0) '
                    '(list 11 %f %f 0.0) (cons 40 %f) (cons 1 "%s") (quote (7 . "MS_%s")) (quote (72 . 1)) '
                    '(quote (73 . 0))))' % (r * 65536 + g * 256 + b, tx, ty, tx, ty, th * s, esc, font))
    for i in range(0, len(code), 40):
        cc.ex("lisp", code="(progn %s \"ok\")" % " ".join(code[i:i + 40]))
    if preview:
        cc.tool("render", fit=True, background="white", width=900, height=600, path=preview)
    if save:
        os.makedirs(os.path.dirname(save), exist_ok=True)
        cc.ex("wblock", path=save, name="*", base=[0, 0])
    return W * x / 4.0, H * x / 4.0, msgs, fonts


def expand(pts, step=10.0):
    """The outline with its arcs as short straight pieces, for a preview."""
    out = []
    n = len(pts)
    for i, (x0, y0, b) in enumerate(pts):
        out.append((x0, y0))
        if b:
            x1, y1 = pts[(i + 1) % n][:2]
            th = 4 * math.atan(b)                    # included angle
            ch = math.hypot(x1 - x0, y1 - y0)
            r = ch / (2 * math.sin(th / 2))
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            dd = r * math.cos(th / 2)
            ux, uy = (x1 - x0) / ch, (y1 - y0) / ch
            cx, cy = mx - uy * dd, my + ux * dd
            a0 = math.atan2(y0 - cy, x0 - cx)
            k = max(2, int(abs(math.degrees(th)) / step))
            for j in range(1, k):
                a = a0 + th * j / k
                out.append((cx + abs(r) * math.cos(a), cy + abs(r) * math.sin(a)))
    return out


def save_sign(sign, cli, log=None):
    """Draw the sign in a headless CADCraft and save it as a drawing (with its
    settings beside it as JSON). Returns (path, width mm, height mm, messages)."""
    name = sign_name(sign)
    path = os.path.join(OUT_DIR, name + ".dwg")
    cc = Headless(cli)
    try:
        w, h, msgs, fonts = draw(cc, sign, save=path)
    finally:
        cc.close()
    with open(os.path.join(OUT_DIR, name + ".json"), "w") as f:
        json.dump(sign, f, indent=1)
    return path, w, h, msgs


def saved_signs():
    """[(name, sign)] of the signs saved before, newest first."""
    out = []
    for p in sorted(glob.glob(os.path.join(OUT_DIR, "*.json")), key=os.path.getmtime, reverse=True):
        try:
            with open(p) as f:
                out.append((os.path.splitext(os.path.basename(p))[0], json.load(f)))
        except (OSError, ValueError):
            pass
    return out


def describe(sign):
    """A short name for a saved sign: its type and first destinations."""
    names = []
    if sign.get("header"):
        names.append(sign["header"])
    for s in sign.get("sections", []):
        for r in s.get("rows", []):
            if r.get("name") or r.get("route"):
                names.append((r.get("name") or r.get("route")).split("/")[0])
    return "%s: %s" % (SIGN_TYPES.get(sign.get("type"), "Sign"), ", ".join(names[:4]) or "(empty)")


def layout_ok(sign):
    """True when the sign has something to lay out."""
    try:
        layout(sign)
        return True
    except (ValueError, ZeroDivisionError):
        return False
