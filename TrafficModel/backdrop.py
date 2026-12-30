"""Layers of the drawing shown under the traffic in the Animate window and its videos: kerbs, lining and so on.

read() asks CADCraft for what is on them near a junction and turns it into plain shapes in drawing units:
  ("line", points, colour, width)    ("fill", points, colour)    ("hole", points)
Curves are made of short straight lines and dashed lines are cut into their dashes. Objects inside blocks and attached
drawings count as being on their own layer, or on the block's if that is 0, as they do in CADCraft. Words are left out."""
import colorsys
import math

from cad import q

OWN = "MS_Model_"                  # the Traffic Model's own layers
MOST = 6000                        # objects to read, so that a whole town's survey does not hold CADCraft up
NAMES = {"red": 1, "yellow": 2, "green": 3, "cyan": 4, "blue": 5, "magenta": 6, "white": 7}
PLAIN = "#c9ced4"

# (mod-bd-e entity-list): one line of text for an object, its codes parted by tabs
LISP = r'''(defun mod-bd-v (v) (cond ((= (type v) (quote STR)) v) ((= (type v) (quote INT)) (itoa v)) ((= (type v) (quote REAL)) (rtos v 2 6))
 ((and (listp v) v (numberp (car v))) (strcat (rtos (float (car v)) 2 6) "," (if (and (listp (cdr v)) (cadr v)) (rtos (float (cadr v)) 2 6) "0"))) (T "")))
(defun mod-bd-e (d / s) (setq s "") (foreach x d (if (and (= (type (car x)) (quote INT)) (>= (car x) 0) (not (member (car x) (quote (5 100 330 410 210)))))
 (setq s (strcat s (itoa (car x)) " " (mod-bd-v (cdr x)) "\t")))) s)
'''


def colour(c, layer=None, block=None):
    """#rrggbb for a colour as CADCraft names it: "Red", "30", "120,130,140", "ByLayer", "ByBlock"."""
    s = str(c).strip().lower().replace("aci ", "").replace("aci", "").replace("color ", "")
    if s in ("bylayer", "256"):
        return layer or PLAIN
    if s in ("byblock", "0"):
        return block or layer or PLAIN
    if s.startswith("#") and len(s) == 7:
        rgb = [int(s[i:i + 2], 16) for i in (1, 3, 5)]
    elif s.count(",") == 2:
        rgb = [int(float(v)) for v in s.split(",")]
    else:
        n = NAMES.get(s)
        if n is None:
            if not s.isdigit() or not 1 <= int(s) <= 255:
                return PLAIN
            n = int(s)
        rgb = index(n)
    if max(rgb) < 90:                                            # black on white paper would not be seen here
        return PLAIN
    return "#%02x%02x%02x" % tuple(min(max(v, 0), 255) for v in rgb)


def index(n):
    """The red, green and blue of one of the 255 numbered colours."""
    if n < 10:
        return [(255, 0, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255), (0, 0, 255), (255, 0, 255), (255, 255, 255), (128, 128, 128), (192, 192, 192)][n - 1]
    if n >= 250:
        return ((51, 91, 132, 173, 214, 255)[n - 250],) * 3
    v = (1.0, 0.65, 0.5, 0.3, 0.15)[n % 10 // 2]
    return tuple(int(255 * x) for x in colorsys.hsv_to_rgb((n // 10 - 1) / 24.0, 0.5 if n % 2 else 1.0, v))


# ---- one object as lines and fills ------------------------------------------
def xy(p): return (float(p["x"]), float(p["y"])) if isinstance(p, dict) else (float(p[0]), float(p[1]))


def turn(c, r, a, b):
    """Points round an arc from angle a on to b, anticlockwise if b is more."""
    n = max(2, int(math.ceil(abs(b - a) / math.radians(7.5))))
    return [(c[0] + r * math.cos(a + (b - a) * i / n), c[1] + r * math.sin(a + (b - a) * i / n)) for i in range(n + 1)]


def bulged(p, r, b):
    """The points after p of a polyline's side to r, which is an arc when its bulge b is not 0."""
    d = math.hypot(r[0] - p[0], r[1] - p[1])
    if abs(b) < 1e-9 or d < 1e-12:
        return [r]
    k = (1 / b - b) / 4                                          # how far the middle is off the side, for its length
    c = ((p[0] + r[0]) / 2 - (r[1] - p[1]) * k, (p[1] + r[1]) / 2 + (r[0] - p[0]) * k)
    a = math.atan2(p[1] - c[1], p[0] - c[0])
    return turn(c, math.hypot(p[0] - c[0], p[1] - c[1]), a, a + 4 * math.atan(b))[1:-1] + [r]


def corners(vs, closed):
    vs = [v if "p" in v else {"p": v} for v in vs]
    out = [xy(vs[0]["p"])] if vs else []
    for v, w in zip(vs, vs[1:] + (vs[:1] if closed else [])):
        out += bulged(xy(v["p"]), xy(w["p"]), float(v.get("bulge") or 0))
    return out


def spline(g):
    ctl, knots, d = [xy(p) for p in g.get("control") or ()], g.get("knots") or [], int(g.get("degree") or 3)
    n = len(ctl)
    if n <= d or len(knots) != n + d + 1:
        return [xy(p) for p in g.get("fit") or ctl]
    ws = g.get("weights") or []
    ws = [float(w) for w in ws] if len(ws) == n else [1.0] * n
    out = []
    for i in range(d, n):
        if knots[i + 1] - knots[i] > 1e-12:
            for z in range(8 + (i == n - 1 or knots[i + 1] >= knots[n] - 1e-12)):
                t = knots[i] + (knots[i + 1] - knots[i]) * z / 8.0
                p = [(ctl[j][0] * ws[j], ctl[j][1] * ws[j], ws[j]) for j in range(i - d, i + 1)]
                for r in range(1, d + 1):
                    for j in range(d, r - 1, -1):
                        lo, hi = knots[j + i - d], knots[j + 1 + i - r]
                        a = (t - lo) / (hi - lo) if hi > lo else 0.0
                        p[j] = tuple((1 - a) * u + a * v for u, v in zip(p[j - 1], p[j]))
                out.append((p[d][0] / p[d][2], p[d][1] / p[d][2]))
    return out


def shapes(g):
    """[("line", points, width) or ("fill" or "hole", points)] for an object's geometry as CADCraft gives it."""
    t = str(g.get("type", "")).lower()
    if t == "line":
        return [("line", [xy(g["a"]), xy(g["b"])], 0)]
    if t in ("arc", "circle"):
        a, b = (float(g["start"]), float(g["end"])) if t == "arc" else (0.0, 2 * math.pi)
        return [("line", turn(xy(g["center"]), float(g["radius"]), a, b if b > a else b + 2 * math.pi), 0)]
    if t == "ellipse":
        c, m, k, a, b = xy(g["center"]), xy(g["major"]), float(g["ratio"]), float(g.get("start", 0)), float(g.get("end", 2 * math.pi))
        return [("line", [(c[0] + m[0] * u - m[1] * k * v, c[1] + m[1] * u + m[0] * k * v) for u, v in turn((0, 0), 1, a, b if b > a else b + 2 * math.pi)], 0)]
    if t == "spline":
        return [("line", spline(g), 0)]
    if t in ("solid", "trace"):
        p = [xy(v) for v in g["corners"]]
        return [("fill", p[:2] + p[2:][::-1])]
    if t == "hatch":
        loops = [(corners(l["vertices"], True), l.get("outer", True)) for l in g.get("loops") or () if l.get("vertices")]
        if g.get("solid", True):
            return [("fill" if o else "hole", p) for p, o in sorted(loops, key=lambda l: not l[1])]
        return [("line", p, 0) for p, _ in loops]
    if g.get("points"):                                          # a 3D polyline, as in surveys: seen from above
        p = [xy(v) for v in g["points"]]
        return [("line", p + p[:1] if g.get("closed") else p, 0)]
    if g.get("vertices"):
        vs = g["vertices"]
        w = float(g.get("const_width") or 0) or max([float(v.get("start_width") or 0) for v in vs])
        return [("line", corners(vs, g.get("closed")), w)]
    return []


def geometry(kind, cs):
    """The same geometry from an object's codes, for those inside blocks. cs: [(code, text)]"""
    d = {}
    for k, v in cs:
        d.setdefault(k, v)
    f = lambda k, z=0.0: float(d.get(k, z) or z)
    p = lambda v: tuple(float(x) for x in v.split(",")[:2])
    if kind == "LINE":
        return {"type": "line", "a": p(d[10]), "b": p(d[11])}
    if kind in ("ARC", "CIRCLE"):
        return {"type": kind.lower(), "center": p(d[10]), "radius": f(40), "start": f(50), "end": f(51)}
    if kind == "ELLIPSE":
        return {"type": "ellipse", "center": p(d[10]), "major": p(d[11]), "ratio": f(40, 1), "start": f(41), "end": f(42, 2 * math.pi)}
    if kind in ("SOLID", "TRACE"):
        return {"type": "solid", "corners": [p(d[k]) for k in (10, 11, 12, 13) if k in d]}
    if kind == "SPLINE":
        return {"type": "spline", "degree": f(71, 3), "knots": [float(v) for k, v in cs if k == 40], "control": [p(v) for k, v in cs if k == 10],
                "weights": [float(v) for k, v in cs if k == 41], "fit": [p(v) for k, v in cs if k == 11]}
    if kind in ("LWPOLYLINE", "POLYLINE"):
        vs = []
        for k, v in cs:
            if k == 10 and (kind == "LWPOLYLINE" or vs or v is not d.get(10)):
                vs.append({"p": p(v)})
            elif k in (40, 42) and vs:
                vs[-1]["start_width" if k == 40 else "bulge"] = float(v)
        return {"type": "polyline", "closed": int(f(70)) & 1, "const_width": f(43), "vertices": vs}
    if kind == "HATCH":
        loops, on, edges = [], False, False
        for k, v in cs:
            if k == 92:
                edges = not int(float(v)) & 2
                loops.append({"outer": bool(int(float(v)) & 17) or not loops, "vertices": []})
                on = True
            elif k in (97, 75):
                on = False
            elif on and k in ((10, 11) if edges else (10,)):
                loops[-1]["vertices"].append({"p": p(v)})
            elif on and k == 42 and not edges and loops[-1]["vertices"]:
                loops[-1]["vertices"][-1]["bulge"] = float(v)
        return {"type": "hatch", "solid": f(70) == 1, "loops": loops}
    if kind == "INSERT":
        return {"type": "insert", "block": d.get(2, ""), "insert": p(d[10]), "rotation": f(50), "scale": {"x": f(41, 1), "y": f(42, 1)},
                "cols": f(70, 1), "rows": f(71, 1), "colSpacing": f(44), "rowSpacing": f(45)}
    return {}


# ---- clipping and dashes ----------------------------------------------------
def inside(a, b, box):
    """The part of a to b in the box, or None."""
    t0, t1 = 0.0, 1.0
    for p, d, lo, hi in ((a[0], b[0] - a[0], box[0], box[2]), (a[1], b[1] - a[1], box[1], box[3])):
        if abs(d) < 1e-12:
            if not lo <= p <= hi:
                return None
            continue
        u, v = sorted(((lo - p) / d, (hi - p) / d))
        t0, t1 = max(t0, u), min(t1, v)
    return (t0, t1) if t0 < t1 else None


def pieces(pts, box, dash):
    """A line's parts within the box, cut into its dashes. dash: [on, -off, ...] in drawing units."""
    out, run, s = [], [], 0.0
    total = sum(map(abs, dash)) if dash else 0.0
    for a, b in zip(pts, pts[1:]):
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        if d < 1e-12:
            continue
        k = inside(a, b, box)
        if k:
            at = lambda t: (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            if not dash:
                parts = [k]
            else:
                parts, base = [], math.floor((s + k[0] * d) / total) * total
                while base < s + k[1] * d:
                    x = base
                    for v in dash:
                        if v >= 0:
                            u0, u1 = max((x - s) / d, k[0]), min((x + max(v, total * 0.02) - s) / d, k[1])
                            if u0 < u1:
                                parts.append((u0, u1))
                        x += abs(v)
                    base += total
            for u0, u1 in parts:
                p, r = at(u0), at(u1)
                if run and math.hypot(run[-1][0] - p[0], run[-1][1] - p[1]) < 1e-6 * d + 1e-9:
                    run.append(r)
                else:
                    if len(run) > 1:
                        out.append(run)
                    run = [p, r]
        s += d
    if len(run) > 1:
        out.append(run)
    return out


# ---- asking CADCraft --------------------------------------------------------
def names(cad):
    """[(layer, colour, whether anything is on it)], in order."""
    ls = [l for l in cad.tool("inspect_drawing", entities=False, layers=True)["layers"] if not l["name"].startswith(OWN)]
    code = r'''(progn (setq mod-l nil mod-s (ssget "X") mod-i 0)
 (if mod-s (while (< mod-i (sslength mod-s)) (setq mod-n (cdr (assoc 8 (entget (ssname mod-s mod-i)))) mod-i (1+ mod-i)) (if (and mod-n (not (member mod-n mod-l))) (setq mod-l (cons mod-n mod-l)))))
 (setq mod-b (tblnext "BLOCK" T))
 (while mod-b (setq mod-e (cdr (assoc -2 mod-b)))
  (while mod-e (setq mod-n (cdr (assoc 8 (entget mod-e))) mod-e (entnext mod-e)) (if (and mod-n (/= mod-n "0") (not (member mod-n mod-l))) (setq mod-l (cons mod-n mod-l))))
  (setq mod-b (tblnext "BLOCK")))
 (setq mod-o "") (foreach n mod-l (setq mod-o (strcat mod-o n "\n"))) mod-o)'''
    used = {n.lower() for n in cad.lisp(code).split("\n")}
    return sorted(((l["name"], colour(l["color"]), l["name"].lower() in used) for l in ls), key=lambda l: (not l[2], l[0].lower()))


def picked(cad):
    """The layers of the objects selected in CADCraft."""
    return sorted({e["layer"] for e in cad.tool("query_entities", selected=True, limit=500)["entities"] if not e["layer"].startswith(OWN)})


def rows(text):
    """[(kind, [(code, text)])] from what mod-bd-e writes."""
    out = []
    for ln in text.split("\n"):
        cs = [(int(a), b) for a, _, b in (f.partition(" ") for f in ln.split("\t")) if a.isdigit()]
        if cs:
            out.append((next((v for k, v in cs if k == 0), ""), cs))
    return out


def blocks(cad, first):
    """{block: (its base point, [(kind, codes)])} for these and the blocks inside them."""
    out, want = {}, set(first)
    while want:
        code = "(progn %s (setq mod-o \"\") %s mod-o)" % (LISP, " ".join(
            '(if (setq mod-b (tblsearch "BLOCK" %s)) (progn (setq mod-o (strcat mod-o "0 *\\t2 " %s "\\t10 " (mod-bd-v (cdr (assoc 10 mod-b))) "\\n") mod-e (cdr (assoc -2 mod-b)))'
            ' (while mod-e (setq mod-o (strcat mod-o (mod-bd-e (entget mod-e)) "\\n") mod-e (entnext mod-e)))))' % (q(n), q(n)) for n in sorted(want)))
        now = None
        for kind, cs in rows(cad.lisp(code)):
            d = dict(cs)
            if kind == "*":
                now = out[d[2]] = (tuple(float(v) for v in d[10].split(",")), [])
            elif kind == "VERTEX" and now[1]:
                now[1][-1][1].extend((k, v) for k, v in cs if k in (10, 40, 42))
            elif kind not in ("SEQEND", "ENDBLK"):
                now[1].append((kind, cs))
        for n in want:
            out.setdefault(n, ((0.0, 0.0), []))
        want = {dict(cs).get(2, "") for _, es in out.values() for k, cs in es if k == "INSERT"} - set(out)
    return out


def read(cad, layers, box, S, inserts=True, dashed=True, skip=()):
    """What is on these layers in the box (drawing units): (shapes, whether there was too much to read). inserts: look in blocks too.
    dashed: leave the gaps in broken lines. skip: handles to pass over."""
    want = {l.lower() for l in layers}
    info = cad.tool("inspect_drawing", entities=False, layers=True)
    about = {l["name"].lower(): (colour(l["color"]), l.get("linetype") or "Continuous") for l in info["layers"]}
    window, found, more = [[box[0], box[1]], [box[2], box[3]]], [], False
    for a in [{"layer": l["name"]} for l in info["layers"] if l["name"].lower() in want] + [{"type": "Block Reference"}] * inserts:
        at = 0
        while len(found) < MOST:
            r = cad.tool("query_entities", window=window, offset=at, limit=500, **a)
            found += [e for e in r["entities"] if e["handle"] not in skip and ("type" in a or e["geometry"].get("type") != "insert")]
            at += r["returned"]
            if at >= r["count"] or not r["returned"]:
                break
        else:
            more = True
    dashes = {}
    hs = [e["handle"] for e in found]
    for i in range(0, len(hs), 400):                             # the query does not say which line type they have
        code = '(progn (setq mod-o "") (foreach h (quote (%s)) (setq mod-d (entget (handent h))) (if (or (assoc 6 mod-d) (assoc 48 mod-d)) (setq mod-o (strcat mod-o h "\\t" (if (assoc 6 mod-d) (cdr (assoc 6 mod-d)) "ByLayer") "\\t" (if (assoc 48 mod-d) (rtos (cdr (assoc 48 mod-d)) 2 6) "1") "\\n")))) mod-o)'
        for ln in cad.lisp(code % " ".join(q(h) for h in hs[i:i + 400])).split("\n"):
            f = ln.split("\t")
            if len(f) == 3:
                dashes[f[0]] = f[1], float(f[2])
    defs = blocks(cad, {e["geometry"]["block"] for e in found if e["geometry"].get("type") == "insert"} - {""})
    kinds = {t for t, _ in dashes.values()} | {t for _, t in about.values()} | {v for _, es in defs.values() for _, cs in es for k, v in cs if k == 6}
    kinds = [k for k in kinds if k.lower() not in ("bylayer", "byblock", "continuous", "")]
    lines, scale = {}, 1.0
    code = '(progn %s (setq mod-o (rtos (getvar "ltscale") 2 6)) (foreach n (quote (%s)) (if (tblsearch "LTYPE" n) (setq mod-o (strcat mod-o "\\n2 " n "\\t" (mod-bd-e (entget (tblobjname "LTYPE" n))))))) mod-o)'
    text, _, rest = cad.lisp(code % (LISP, " ".join(q(k) for k in kinds))).partition("\n")
    scale = float(text)
    for _, cs in rows(rest):
        lines[cs[0][1].lower()] = [float(v) for k, v in cs if k == 49]
    out = []

    def pattern(name, size, layer):
        if not dashed:
            return None
        if name.lower() in ("bylayer", "byblock"):
            name = about.get(layer, (None, "Continuous"))[1]
        p = [v * size * scale for v in lines.get(name.lower(), ())]
        return p if any(v < 0 for v in p) and sum(map(abs, p)) > 0.02 * S else None      # too fine to see is drawn solid

    def add(g, col, dash, at, size):
        for s in shapes(g):
            pts = [at(p) for p in s[1]]
            if s[0] == "line":
                out.extend(("line", p, col, s[2] * size) for p in pieces(pts, box, dash))
            elif len(pts) > 2 and max(p[0] for p in pts) > box[0] and min(p[0] for p in pts) < box[2] and max(p[1] for p in pts) > box[1] and min(p[1] for p in pts) < box[3]:
                out.append(("fill", pts, col) if s[0] == "fill" else ("hole", pts))

    def insert(g, layer, col, at, size, deep):
        base, es = defs.get(g["block"], ((0, 0), []))
        o, sx, sy = xy(g["insert"]), float(g["scale"]["x"]), float(g["scale"]["y"])
        c, s = math.cos(float(g["rotation"])), math.sin(float(g["rotation"]))
        for i in range(max(int(g.get("cols") or 1), 1)):
            for j in range(max(int(g.get("rows") or 1), 1)):
                dx, dy = i * float(g.get("colSpacing") or 0), j * float(g.get("rowSpacing") or 0)
                def put(p, dx=dx, dy=dy):
                    x, y = (p[0] - base[0]) * sx + dx, (p[1] - base[1]) * sy + dy
                    return at((o[0] + x * c - y * s, o[1] + x * s + y * c))
                k = size * math.sqrt(abs(sx * sy))
                for kind, cs in es:
                    d = {}
                    for a, v in cs:
                        d.setdefault(a, v)
                    own = d.get(8, "0").lower()
                    own = layer if own == "0" else own
                    if kind != "INSERT" and own not in want or d.get(60) == "1":
                        continue
                    n = "%d,%d,%d" % (int(d[420]) >> 16 & 255, int(d[420]) >> 8 & 255, int(d[420]) & 255) if 420 in d else d.get(62, "256")
                    paint = colour(n, about.get(own, (PLAIN,))[0], col)
                    z = geometry(kind, cs)
                    if kind == "INSERT":
                        if deep < 8:
                            insert(z, own, paint, put, k, deep + 1)
                    elif z:
                        add(z, paint, pattern(d.get(6, "ByLayer"), float(d.get(48, 1)) * k, own), put, k)

    for e in found:
        layer, g = e["layer"].lower(), e["geometry"]
        col = colour(e["color"], about.get(layer, (PLAIN,))[0])
        if g.get("type") == "insert":
            insert(g, layer, col, lambda p: p, 1.0, 0)
        else:
            if g.get("type") == "hatch" and "pattern" in g:
                g = dict(g, solid="solid" in str(g["pattern"]).lower() or bool(g.get("solid")))
            name, size = dashes.get(e["handle"], ("ByLayer", 1.0))
            add(g, col, pattern(name, size, layer), lambda p: p, 1.0)
    return sorted(out, key=lambda s: {"fill": 0, "hole": 1, "line": 2}[s[0]]), more
