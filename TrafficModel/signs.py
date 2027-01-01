"""The drawing's signs for the 3D drive, each with its own face.

Signs lie flat on a plan, drawn as they are read. read() finds them in CADCraft: the blocks of the Signs General, Temporary,
Advisory and Traffic Management tabs, signs from the Sign Builder, and other blocks on a layer named for signs. place()
stands them on posts at their real size, facing the traffic of the nearest lane. boxes() puts box signs on their signal heads.

A face is {"b": [left, bottom, right, top], "o": [...]} in the block's own units, painted in order:
  ["f", colour, [outline, ...]]          filled; an outline inside another is a hole
  ["l", colour, width, [line, ...]]
  ["t", colour, x, y, height, words, across: 0 left 1 middle 2 right, up: 0 base 1 bottom 2 middle 3 top, turned, bold]
where an outline or line is x, y, x, y, ..."""
import glob
import math
import os
import re
import tempfile

import backdrop
import model as M

HERE = os.path.dirname(os.path.abspath(__file__))
BLOCKS = os.path.join(os.path.dirname(HERE), "CADCraft", "Blocks")
TABS = ("T_Signs", "T_TM", "T_Temp", "T_Advisory", "T_Furniture")
NOT_SIGNS = re.compile(r"Cone|Traffic Barrier|Railing|Lamp Column|ESP-|Temporary Base|Yellow Globe", re.I)
BUILT = re.compile(r"MS-(Flag|Stack|Route|Lane|Map|Gantry|Diversion|Sign)-[0-9A-F]{8}$", re.I)      # as SignBuilder.sign_name
BOX = "minisigsboxsignnew"
LAYER = re.compile(r"(?<!DE)SIGN(?!AL|ED)", re.I)
NOT_LAYER = re.compile(r"_ID$|URBAN64|TEXT|LABEL|NAME|KEY|TABLE", re.I)
BLANK = {"b": [-0.3, 0, 0.3, 0.6], "o": [["f", "#8d9399", [[round(v, 3) for i in range(24) for v in (0.3 * math.cos(i * math.pi / 12), 0.3 + 0.3 * math.sin(i * math.pi / 12))]]]]}
REACH = 30.0                       # metres from a lane: further off it is a key, or another road's
CLEAR, LOW, GROUND = 2.1, 0.3, 0.9      # metres to the bottom of a sign: over a footway, a temporary one, and one on two posts in a verge


def tabs():
    """{block name: the folder of its tab}"""
    return {os.path.basename(f)[:-4].lower(): t for t in TABS for f in glob.glob(os.path.join(BLOCKS, t, "*.dwg")) if not NOT_SIGNS.match(os.path.basename(f))}


# ---- reading ------------------------------------------------------------------
def ink(d, fill):
    """The colour of an object on a sign. Unlike a drawing's lines, black stays black."""
    if 420 in d:
        return "#%06x" % (int(d[420]) & 0xffffff)
    n = abs(int(float(d.get(62, 256))))
    if n in (0, 7, 256):
        return "#ffffff" if fill else "#16181a"
    return "#%02x%02x%02x" % tuple(int(v) for v in backdrop.index(n))


def within(l, q):
    """Whether most of the outline l is inside the outline q."""
    n, ps = 0, list(zip(l[::2], l[1::2]))
    ps = ps[::max(1, len(ps) // 9)]
    qs = list(zip(q[::2], q[1::2]))
    for x, y in ps:
        n += sum((a[1] > y) != (b[1] > y) and x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0] for a, b in zip(qs, qs[1:] + qs[:1])) % 2
    return n * 2 > len(ps)


def face(name, defs, words=None):
    """The face a block draws, or None if it is only a symbol: nothing filled, or all one colour. words: {tag: text}"""
    out = []

    def add(name, at, size, turned, deep):
        base, es = defs.get(name, ((0.0, 0.0), []))
        put = lambda p: at((p[0] - base[0], p[1] - base[1]))
        flat = lambda ps: [round(v, 4) for p in ps for v in put(p)]
        for kind, cs in es:
            d = {}
            for k, v in cs:
                d.setdefault(k, v)
            if d.get(60) == "1":
                continue
            if kind in ("TEXT", "ATTDEF"):
                s = d.get(1, "")
                if kind == "ATTDEF":
                    s = "" if int(float(d.get(70, 0))) & 1 else (words or {}).get(d.get(2, "").upper(), s)
                if s.strip():
                    h, v = int(float(d.get(72, 0))), int(float(d.get(74 if kind == "ATTDEF" else 73, 0)))
                    p = put([float(x) for x in d[11 if (h or v) and 11 in d else 10].split(",")[:2]])
                    style = d.get(7, "").upper()
                    out.append(["t", ink(d, False), round(p[0], 4), round(p[1], 4), round(float(d.get(40, 0.2)) * size, 4), s, {1: 1, 2: 2, 4: 1}.get(h, 0), 2 if h == 4 else v,
                                round(turned + float(d.get(50, 0)), 4), int(style in ("MS_SIGN", "MS_TH") or "BOLD" in style)])
                continue
            g = backdrop.geometry(kind, cs)
            if kind == "INSERT":
                if deep < 5:
                    o, sx, sy, r = g["insert"], g["scale"]["x"], g["scale"]["y"], g["rotation"]
                    c, s = math.cos(r), math.sin(r)
                    add(g["block"], lambda p, o=o, sx=sx, sy=sy, c=c, s=s: put((o[0] + p[0] * sx * c - p[1] * sy * s, o[1] + p[0] * sx * s + p[1] * sy * c)), size * math.sqrt(abs(sx * sy)), turned + r, deep + 1)
                continue
            if kind == "HATCH":
                if g["solid"]:
                    loops = [flat(backdrop.corners(l["vertices"], True)) for l in g["loops"] if len(l["vertices"]) > 1]
                    if d.get(75) == "1":                      # "outer": what is inside a hole is left out
                        loops = [l for i, l in enumerate(loops) if sum(within(l, q) for j, q in enumerate(loops) if j != i) < 2]
                    if loops:
                        out.append(["f", ink(d, True), loops])
                continue
            for s in backdrop.shapes(g) if g else ():
                if s[0] != "line":
                    out.append(["f", ink(d, True), [flat(s[1])]])
                elif len(s[1]) > 1:
                    c, w = ink(d, False), round(s[2] * size, 4)
                    if out and out[-1][:3] == ["l", c, w]:       # a sign's edges come as many short lines
                        out[-1][3].append(flat(s[1]))
                    else:
                        out.append(["l", c, w, [flat(s[1])]])
    add(name, lambda p: p, 1.0, 0.0, 0)
    if name.lower() == "sign symbolic" or len({o[1] for o in out}) < 2 or not any(o[0] == "f" for o in out):
        return None
    xs = [v for o in out if o[0] != "t" for l in o[-1] for v in l[::2]]
    ys = [v for o in out if o[0] != "t" for l in o[-1] for v in l[1::2]]
    b = [min(xs), min(ys), max(xs), max(ys)]
    if name.lower().startswith("bollard"):                       # drawn in outline: black on a white panel, or red for no entry
        for o in out:
            o[1] = "#c4161c" if "no entry" in name.lower() else "#16181a"
        out.insert(0, ["f", "#f4f4f0", [[b[0], b[1], b[2], b[1], b[2], b[3], b[0], b[3]]]])
    return {"b": b, "o": out}


def inner_words(cad, name):
    """The words of the box signs in a block, in order: [{tag: text}]. CADCraft's Lisp and queries do not give the words of a block that is
    inside another, so CADCraft writes the block to a temporary file, which leaves the drawing as it is."""
    with tempfile.TemporaryDirectory(prefix="minisignals_box_") as d:
        path = os.path.join(d, "block.dxf")
        try:
            cad.run("wblock", path=path.replace("\\", "/"), name=name)
            with open(path, encoding="utf-8", errors="replace") as f:
                return dxf_words(f.read())
        except (OSError, RuntimeError):
            return []


def dxf_words(text):
    ls = [l.strip() for l in text.split("\n")]
    out, kind, own, d, here = [], "", False, {}, False
    for k, v in list(zip(ls[::2], ls[1::2])) + [("0", "EOF")]:
        if k == "0":
            if kind == "INSERT":
                own = here and d.get("2", "").lower().startswith(BOX)
                if own:
                    out.append({})
            elif kind == "ATTRIB" and own:
                out[-1][d.get("2", "").upper()] = d.get("1", "")
            kind, d = v, {}
        elif k == "2" and kind == "SECTION":
            here = v == "ENTITIES"                               # not the blocks before them
        else:
            d[k] = v
    return out


def read(cad, box):
    """[{"name", "tab": its folder, "built" or "", "p", "a", "k", "face": a face or None}] for the signs in the box (drawing units).
    A box sign has the tab "box", and "words" instead: {"TL": "NRT", ...}."""
    mine, found, at = tabs(), [], 0
    while True:
        r = cad.tool("query_entities", type="Block Reference", window=[[box[0], box[1]], [box[2], box[3]]], offset=at, limit=500)
        found += [e for e in r["entities"] if not re.search(r"KEY", e["layer"], re.I)]
        at += r["returned"]
        if at >= r["count"] or not r["returned"]:
            break
    kind = lambda n: mine.get(n.lower()) or ("built" if BUILT.match(n) else None)
    defs = backdrop.blocks(cad, {e["geometry"]["block"] for e in found} - {""})
    out, faces, inner = [], {}, {}

    def look(name, layer, p, a, k, words, deep):
        tab = kind(name)
        if name.lower().startswith(BOX):
            out.append({"name": name, "tab": "box", "p": p, "a": a, "k": k, "face": None, "words": {t[-2:]: w.strip() for t, w in words.items() if t.startswith("POSITION") and w.strip()}})
            return
        if tab is None and LAYER.search(layer) and not NOT_LAYER.search(layer) and not NOT_SIGNS.match(name):
            tab = ""
        if tab is not None:
            key = name, tuple(sorted(words.items()))
            if key not in faces:
                faces[key] = face(name, defs, words)
            out.append({"name": name, "tab": tab, "p": p, "a": a, "k": k, "face": faces[key], "layer": layer})
        elif deep < 4:                                           # a sign inside another block, such as an attached drawing
            base, es = defs.get(name, ((0.0, 0.0), []))
            if name not in inner:
                inner[name] = inner_words(cad, name) if any(t == "INSERT" and dict(cs).get(2, "").lower().startswith(BOX) for t, cs in es) else []
            said = iter(inner[name])
            for t, cs in es:
                if t == "INSERT":
                    g, on = backdrop.geometry(t, cs), dict(cs).get(8, "0")
                    x, y = (g["insert"][0] - base[0]) * k, (g["insert"][1] - base[1]) * k
                    look(g["block"], layer if on == "0" else on, (p[0] + x * math.cos(a) - y * math.sin(a), p[1] + x * math.sin(a) + y * math.cos(a)), a + g["rotation"], k * abs(g["scale"]["x"]), next(said, {}) if g["block"].lower().startswith(BOX) else {}, deep + 1)

    for e in found:
        g = e["geometry"]
        words = {str(t.get("tag", "")).upper(): str((t.get("text") or {}).get("value", "")) for t in g.get("attribs") or ()}
        look(g["block"], e["layer"], backdrop.xy(g["insert"]), float(g["rotation"]), abs(float(g["scale"]["x"])), words, 0)
    return out


# ---- standing them up -----------------------------------------------------------
def size(s, S):
    """Metres for one unit of its face. The buttons' symbols are drawn large to be read on a plan: real signs are smaller."""
    if s["face"] is None:
        return 1.0
    b = s["face"]["b"]
    w, h, tab = b[2] - b[0], b[3] - b[1], s["tab"]
    if s["name"].lower().startswith("bollard"):
        return 1.0
    if w > 50:                                                   # drawn in millimetres, and large like the rest
        return 0.75 / max(w, h)
    if tab in ("T_Signs", "T_Furniture") or tab in ("T_TM", "T_Temp") and abs(w - 2.26) < 0.05:
        return 0.375                                             # a triangle 750 mm high, a circle 600 mm across
    if tab in TABS:
        return 0.6
    k, big = s["k"] / S, max(w, h, 1e-9)
    return k if tab == "built" or 0.3 <= big * k <= 4 else 0.75 / big


def stacks(signs):
    """The signs in groups that share a post: a plate drawn under a sign. Each from the bottom up."""
    left, out = sorted((s for s in signs), key=lambda s: s["face"] is None), []
    def over(a, b):
        """Whether b is drawn standing on a."""
        if not a["face"] or not b["face"] or a.get("own") and b.get("own") or abs(math.remainder(a["a"] - b["a"], 2 * math.pi)) > 0.1:
            return False
        d, c, s = M.sub(b["p"], a["p"]), math.cos(a["a"]), math.sin(a["a"])
        x, y = (d[0] * c + d[1] * s) / a["k"], (-d[0] * s + d[1] * c) / a["k"]
        return abs(x) < 0.4 and abs(y + b["face"]["b"][1] * b["k"] / a["k"] - a["face"]["b"][3]) < 0.4
    while left:
        g = [left.pop(0)]
        more = True
        while more:
            more = next((s for s in left if over(g[-1], s) or over(s, g[0])), None)
            if more:
                left.remove(more)
                g.insert(len(g) if over(g[-1], more) else 0, more)
        out.append(g)
    return out


def facing(p, a, no_entry, lanes, S):
    """(metres to the nearest lane, the way its driver is going), for a sign at p drawn turned by a. lanes: [points]"""
    best = None
    for q in lanes:
        for u, v in zip(q, q[1:]):
            d = M.sub(v, u)
            L = math.hypot(*d)
            if L < 1e-9:
                continue
            t = min(max(M.dot(M.sub(p, u), d) / L / L, 0), 1)
            off = M.dist(p, M.add(u, d, t)) / S
            if best and off > best[0] + 6:
                continue
            way = math.atan2(d[1], d[0])
            score = off + (0 if M.cross(d, M.sub(p, u)) > 0 else 1.5)      # on its driver's left, unless another lane is nearer
            if abs(math.sin(a)) > 0.02 and not no_entry and math.cos(a + math.pi / 2 - way) < 0.5:
                score += 2.5                                     # it was turned to be read from another way
            if not best or score < best[0]:
                best = score, off, way + (math.pi if no_entry else 0)
    return best and best[1:]


def belongs(p, s, S):
    """Whether a sign is just where a Street Works layout draws the one for the symbol p. With signs close together, the nearest may be another's."""
    up, out = s["a"] + math.pi / 2, 0.3 * S + 0.78 * p["k"] + 1.2 * s["k"]
    at = M.add(M.add(p["p"], (math.cos(p["a"]), math.sin(p["a"])), out), (math.cos(up), math.sin(up)), -s["k"])
    return M.dist(at, s["p"]) < 0.3 * S


def temporary(g):
    """Whether a group of signs is for street works: from those tabs, drawn on their layer, or standing at one of their symbols."""
    return any(s["tab"] in ("T_TM", "T_Temp") or s["name"] == "New Signals Ahead" or s.get("temp") and s["tab"] != "built" for s in g)


def paired(groups, S):
    """The groups, without the plan symbols for a sign's post that have a sign drawn beside them: that sign stands where the symbol is."""
    posts = [g for g in groups if g[0]["name"].lower() == "sign symbolic"]
    faced = [g for g in groups if g[0]["face"] and (temporary(g) or any(s["name"] in ("Signals Ahead", "Warning Sign") for s in g))]
    half = lambda s: max(s["face"]["b"][2] - s["face"]["b"][0], s["face"]["b"][3] - s["face"]["b"][1]) / 2 * s["k"]      # as it is drawn
    ds = sorted((not belongs(p[0], s, S), M.dist(p[0]["p"], s["p"]), i, k) for i, p in enumerate(posts) for k, g in enumerate(faced) for s in g[-1:])
    used, held = set(), set()
    for _, d, i, k in ds:
        if i not in used and k not in held and d < 1.3 * (0.3 * S + 0.78 * posts[i][0]["k"] + 1.56 * half(faced[k][-1])):     # as ms-sw-sign-at sets them out
            used.add(i)
            held.add(k)
            to = posts[i][0]["p"]
            for s in faced[k]:
                s["p"], s["temp"] = to, True
    return [g for g in groups if not any(g is posts[i] for i in used)]


def place(signs, lanes, S, poles, clear, cones=()):
    """(faces, signs) for the page, still in drawing units: a sign is {"p", "a": the way it faces, "f": [[face, metres up, metres for a unit]],
    "post": [the metres across to each post], "kind"}, and "frame": its half width if it stands on a folding frame. clear(p, way) moves a point off
    the road, or gives None. cones: the cones and barriers, among which a sign stays where it is drawn."""
    faces, out, known = [], [], {}
    signs = [dict(s) for s in signs if s["tab"] != "box"]
    posts = [s for s in signs if s["name"].lower() == "sign symbolic"]
    for s in signs:
        s["own"] = bool(s["face"]) and any(belongs(p, s, S) for p in posts)      # it has a post of its own, so it is not a plate under another sign
    for g in paired(stacks(signs), S):
        foot = g[0]
        near = facing(foot["p"], foot["a"], any(s["name"].lower().startswith(("no entry", "bollard-no entry")) for s in g), lanes, S)
        if not near or near[0] > REACH:
            continue
        way, p = near[1], foot["p"]
        if foot["name"].lower().startswith("temporary footway closure"):
            way = foot["a"] + math.pi / 2                        # for those on the footway, and not for the traffic
        bollard = foot["name"].lower().startswith("bollard")
        q = None if any(M.dist(p, c) < 2 * S for c in cones) else clear(p, (-math.sin(way), math.cos(way)))
        p = q if q and M.dist(p, q) < (1 if bollard else 4) * S else p      # off the edge of the road, but not across it
        wide = max((s["face"] or BLANK)["b"][2] * size(s, S) * 2 for s in g)
        temp = temporary(g)
        board = foot["name"].lower() in ("stop board", "go board")        # held up on a pole
        two = wide > 1.3
        z, fs = 0.35 if bollard else 1.5 if board else LOW if temp else GROUND if two and foot["tab"] == "built" and wide > 2.5 else CLEAR, []
        for s in g:
            f, k = s["face"] or BLANK, size(s, S)
            if id(f) not in known:
                known[id(f)] = len(faces)
                faces.append(f)
            fs.append([known[id(f)], round(z - f["b"][1] * k, 3), round(k, 7)])
            z += (f["b"][3] - f["b"][1]) * k + 0.03
        shared = any(M.dist(p, q) < 0.6 * S for q in poles)
        out.append({"p": p, "a": way + math.pi, "f": fs, "kind": "bollard" if bollard else "blank" if foot["face"] is None else "sign",
                    "post": [] if bollard or shared else [round(-0.3 * wide, 2), round(0.3 * wide, 2)] if two else [0], "shared": shared})
        if temp and not (bollard or shared or board):
            out[-1].update(post=[], frame=round(0.22 * wide, 2))
    return faces, out


# ---- box signs ------------------------------------------------------------------
def plate(code):
    """The face of a box sign: a 300 mm square box, two units across, with the sign its code stands for, or its own words."""
    disc = lambda r, c, x=0.0, y=0.0: ["f", c, [[round(v, 3) for i in range(40) for v in (x + r * math.cos(i * math.pi / 20), y + r * math.sin(i * math.pi / 20))]]]
    red, blue, white, black = "#d0121b", "#005eb8", "#fefefe", "#16181a"
    box = ["f", "#101214", [[-1, -1, 1, -1, 1, 1, -1, 1]]]
    def arrow(c, w, line, way):
        """A thick line with a head at its end, pointing along way."""
        x, y, (u, v) = line[-2], line[-1], way
        return [["l", c, w, [line]], ["f", c, [[round(q, 3) for q in (x - v * w * 1.5, y + u * w * 1.5, x + u * w * 2.1, y + v * w * 2.1, x + v * w * 1.5, y - u * w * 1.5)]]]]
    if code in ("NRT", "NLT", "NUT"):
        k = 1 if code == "NRT" else -1
        if code == "NUT":
            bend = [q for i in range(11) for q in (round(.25 * math.cos(i * math.pi / 10), 3), round(.2 + .25 * math.sin(i * math.pi / 10), 3))]
            inside = arrow(black, .17, [.25, -.5] + bend + [-.25, -.12], (0, -1))
        else:
            inside = arrow(black, .17, [-.2 * k, -.5, -.2 * k, .22, .1 * k, .22], (k, 0))
        return {"b": [-1, -1, 1, 1], "o": [box, disc(.94, red), disc(.75, white)] + inside + [["l", red, .15, [[-.56, .56, .56, -.56]]]]}
    if code in ("AHO", "TL", "TR"):
        u = {"AHO": (0, 1), "TL": (-1, 0), "TR": (1, 0)}[code]
        return {"b": [-1, -1, 1, 1], "o": [box, disc(.94, blue)] + arrow(white, .24, [-.6 * u[0], -.6 * u[1], .15 * u[0], .15 * u[1]], u)}
    if code == "BO":
        bus = [["f", white, [[-.66, -.3, .66, -.3, .66, .32, .6, .38, -.6, .38, -.66, .32]]]] + [["f", blue, [[x, .02, x + .2, .02, x + .2, .24, x, .24]]] for x in (-.58, -.34, -.1, .14, .38)]
        return {"b": [-1, -1, 1, 1], "o": [box, disc(.94, blue)] + bus + [disc(.15, blue, x, -.3) for x in (-.36, .36)] + [disc(.1, white, x, -.3) for x in (-.36, .36)]}
    words, lines = (["Except", "buses"] if code == "EXB" else code.split()), []
    for w in words:                                              # short words share a line
        if lines and len(lines[-1]) + len(w) < max(6, max(map(len, words))):
            lines[-1] += " " + w
        else:
            lines.append(w)
    h = min(.6, 1.15 / len(lines), (1.7 if code != "EXB" else 2.3) / max(max(map(len, lines), default=1), 1))
    return {"b": [-1, -1, 1, 1], "o": [box, ["f", white, [[-.92, -.92, .92, -.92, .92, .92, -.92, .92]]]] +
            [["t", black, 0, round(((len(lines) - 1) / 2 - i) * h * 1.45, 3), round(h, 3), w, 1, 2, 0, 1] for i, w in enumerate(lines)]}


def boxes(signs, heads, S, faces):
    """Box signs in the boards of their signal heads, as place() gives signs. Their faces are added to faces, and each head is told where its board
    has to reach round them: "plates": [[metres across, metres up from the amber]]. Left and right are as the driver sees them."""
    out, known = [], {}
    for s in signs:
        if s["tab"] != "box":
            continue
        face = s["a"] + math.pi / 2                              # like the head, its symbol's north is towards the driver
        h = min((h for h in heads if h["k"] in ("std", "cycle") and math.cos(h["a"] - face) > 0.9), key=lambda h: M.dist(h["p"], s["p"]), default=None)
        if h is None or M.dist(h["p"], s["p"]) > 0.8 * S:
            continue
        for at, code in s["words"].items():
            code = code.upper()
            if at not in ("TL", "BL", "TR", "BR"):
                continue
            if code not in known:
                known[code] = len(faces)
                faces.append(plate(code))
            side = 1 if at[1] == "R" else -1                     # plus is to the right of someone looking at it
            low, lens = at[0] == "B", h["x"] == ("right" if side > 0 else "left")
            off, up = side * (0.23 if h["k"] == "cycle" else 0.66 if low and lens else 0.35), -0.3 if low else 0.04      # a low one goes outside a green arrow
            fore = 0.17 if h["on"] else 0.07
            h.setdefault("plates", []).append([off, up])
            c, n = math.cos(h["a"]), math.sin(h["a"])
            out.append({"p": (h["p"][0] + (c * fore - n * off) * S, h["p"][1] + (n * fore + c * off) * S), "a": h["a"],
                        "f": [[known[code], round(h["z"] + up, 3), 0.15]], "kind": "box", "post": [], "shared": True})
    return out
