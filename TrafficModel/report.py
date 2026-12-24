"""The printed report: an A4 PDF of the plan to scale, each period's stages, timings and results,
and the data behind them. Nothing here needs a window, CADCraft or extra packages."""
import copy
import math
import time

import flows
import model as M
import signals as G

W, H, EDGE = 595.0, 842.0, 42.0
MM = 72 / 25.4                                  # points in a millimetre
SCALES = (100, 200, 250, 500, 1000, 1250, 2000, 2500, 5000, 10000, 20000, 50000)
INK, GREY, PALE, RULE = (25, 28, 32), (105, 110, 118), (238, 241, 244), (190, 195, 202)
GREEN, AMBER, RED, ROAD = (46, 160, 74), (240, 165, 0), (205, 50, 40), (214, 218, 223)
WIDTHS = {c: w for w, cs in ((222, "ijl"), (278, " .,:;/fIt!|"), (333, "-()r"), (500, "ckvxyzsJ"), (556, "0123456789abdeghnopqu?L"),
                             (584, "+=><"), (611, "FTZ"), (667, "ABEKPSVXY"), (722, "CDHNRUw"), (778, "GOQ"), (833, "mM"), (889, "%"), (944, "W")) for c in cs}


def width(s, size, bold=False): return sum(WIDTHS.get(c, 600) for c in str(s)) * size / 1000 * (1.07 if bold else 1)


class Pdf:
    """Just enough PDF: Helvetica, lines and filled shapes. y is up from the foot of the page."""

    def __init__(self, title): self.title, self.pages = title, []

    def page(self): self.pages.append([])

    def op(self, s): self.pages[-1].append(s)

    @staticmethod
    def rgb(c): return "%.3f %.3f %.3f" % tuple(v / 255 for v in c)

    def text(self, x, y, s, size=9, bold=False, col=INK, align="l", rot=0.0):
        s = str(s)
        w = width(s, size, bold) * {"l": 0, "c": 0.5, "r": 1}[align]
        c, n = math.cos(rot), math.sin(rot)
        safe = s.encode("cp1252", "replace").decode("cp1252").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        self.op("BT %s rg /F%d %.2f Tf %.4f %.4f %.4f %.4f %.2f %.2f Tm (%s) Tj ET" % (
            self.rgb(col), 2 if bold else 1, size, c, n, -n, c, x - w * c, y - w * n, safe))

    def line(self, pts, w=0.5, col=INK, dash=None, closed=False):
        self.op("q 0 J 1 j %s RG %.2f w %s d %s %s Q" % (self.rgb(col), w, "[%g %g] 0" % dash if dash else "[] 0", self.path(pts), "s" if closed else "S"))

    def fill(self, pts, col): self.op("%s rg %s f" % (self.rgb(col), self.path(pts)))

    def rect(self, x, y, w, h, col): self.fill([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], col)

    @staticmethod
    def path(pts): return " ".join("%.2f %.2f %s" % (p[0], p[1], "l" if i else "m") for i, p in enumerate(pts))

    def disc(self, x, y, r, col, half=None):
        ring = lambda a, b: [(x + r * math.cos(t), y + r * math.sin(t)) for t in [a + (b - a) * k / 24 for k in range(25)]]
        self.fill(ring(0, 2 * math.pi), col)
        if half:
            self.fill(ring(math.pi, 2 * math.pi), half)

    def arrow(self, pts, w, col, dash=None, both=False):
        self.line(pts, w, col, dash)
        for a, b in [(pts[-2], pts[-1])] + ([(pts[1], pts[0])] if both else []):
            u = M.unit(M.sub(b, a))
            n, r = M.left(u), 1.5 + 1.6 * w
            self.fill([M.add(b, u, r), M.add(b, n, 0.6 * r), M.add(b, n, -0.6 * r)], col)

    def clip(self, x, y, w, h): self.op("q %.2f %.2f %.2f %.2f re W n" % (x, y, w, h))

    def unclip(self): self.op("Q")

    def save(self, path):
        n, objs = len(self.pages), []
        kids = " ".join("%d 0 R" % (6 + 2 * i) for i in range(n))
        safe = self.title.encode("cp1252", "replace").decode("cp1252").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        objs += ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, n)]
        objs += ["<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica%s /Encoding /WinAnsiEncoding >>" % b for b in ("", "-Bold")]
        objs.append("<< /Title (%s) /Producer (Traffic Model) >>" % safe)
        for i, ops in enumerate(self.pages):
            data = "\n".join(ops)
            objs.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents %d 0 R /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>" % (7 + 2 * i))
            objs.append("<< /Length %d >>\nstream\n%s\nendstream" % (len(data.encode("cp1252")), data))
        out, at = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
        for i, o in enumerate(objs, 1):
            at.append(len(out))
            out += ("%d 0 obj\n%s\nendobj\n" % (i, o)).encode("cp1252")
        x = len(out)
        out += ("xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + "".join("%010d 00000 n \n" % a for a in at) +
                "trailer\n<< /Size %d /Root 1 0 R /Info 5 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)).encode()
        with open(path, "wb") as f:
            f.write(out)


class Flow:
    """Headings, words, tables and pictures placed down the pages."""

    def __init__(self, title, name):
        self.pdf, self.title, self.name = Pdf(title + " - " + name), title, name
        self.page()

    def page(self):
        self.pdf.page()
        self.y = H - EDGE

    def room(self, h):
        if self.y - h < EDGE + 14:
            self.page()

    def heading(self, s, size=13, keep=70):
        self.room(size + 8 + keep)
        self.y -= size + 6
        self.pdf.text(EDGE, self.y, s, size, True)
        self.y -= 7

    def words(self, s, size=9, col=INK):
        line, lines = "", []
        for w in s.split():
            if width(line + " " + w, size) > W - 2 * EDGE - 4:
                lines.append(line)
                line = ""
            line = (line + " " + w).strip()
        for ln in lines + [line]:
            self.room(size + 4)
            self.y -= size + 3.5
            self.pdf.text(EDGE, self.y, ln, size, col=col)
        self.y -= 4

    def table(self, heads, rows, widths, left=1):
        """The first `left` columns read from the left, the others from the right. A cell may be (text, colour)."""
        k = (W - 2 * EDGE) / sum(widths)
        xs = [EDGE + k * sum(widths[:i]) for i in range(len(widths) + 1)]
        def put(y, cells, bold=False, col=INK):
            for i, c in enumerate(cells):
                s, cc = c if isinstance(c, tuple) else (c, col)
                s = str(s)
                while s and width(s, 8, bold) > xs[i + 1] - xs[i] - 6:
                    s = s[:-1]
                self.pdf.text(xs[i] + 3 if i < left else xs[i + 1] - 3, y, s, 8, bold, cc, "l" if i < left else "r")
        def head():
            self.y -= 13
            self.pdf.rect(EDGE, self.y - 3.5, W - 2 * EDGE, 13, (222, 227, 232))
            put(self.y, heads, True)
        self.room(45)
        head()
        for n, r in enumerate(rows):
            if self.y - 13 < EDGE + 14:
                self.page()
                head()
            self.y -= 13
            if n % 2:
                self.pdf.rect(EDGE, self.y - 3.5, W - 2 * EDGE, 13, PALE)
            put(self.y, r)
        self.pdf.line([(EDGE, self.y - 4), (W - EDGE, self.y - 4)], 0.5, RULE)
        self.y -= 12

    def save(self, path):
        for i, ops in enumerate(self.pdf.pages, 1):
            self.pdf.pages[-1], keep = ops, self.pdf.pages[-1]          # write on page i
            self.pdf.line([(EDGE, 34), (W - EDGE, 34)], 0.4, RULE)
            self.pdf.text(EDGE, 23, "%s - %s" % (self.title, self.name), 7.5, col=GREY)
            self.pdf.text(W - EDGE, 23, "Page %d of %d" % (i, len(self.pdf.pages)), 7.5, col=GREY, align="r")
            self.pdf.pages[-1] = keep
        self.pdf.save(path)


def plan_scale(w, h, S, tall=300):
    """The largest usual scale at which w x h drawing units fit the page."""
    for n in SCALES:
        k = 1000.0 / n * MM / S
        if w * k <= W - 2 * EDGE - 8 and h * k <= tall:
            return n, k
    return None, min((W - 2 * EDGE - 8) / w, tall / h)


def extent(shapes, pad):
    pts = [p for s in shapes for p in s.get("pts", ())]
    return min(p[0] for p in pts) - pad, min(p[1] for p in pts) - pad, max(p[0] for p in pts) + pad, max(p[1] for p in pts) + pad


def plan(f, m, title, box, extra=(), tall=300, size=13):
    """The part of the model in box drawn to a stated scale, with a scale bar. extra: results to add."""
    order = sorted(m.items, key=lambda i: "PAZJC".find(i[0]))
    shapes = [s for i in order for s in m.shapes(i)] + list(extra)
    x0, y0, x1, y1 = box
    n, k = plan_scale(x1 - x0, y1 - y0, m.S, tall)
    h = (y1 - y0) * k
    f.heading(title + (", 1:%d on A4" % n if n else ", not to scale"), size, h + 46)
    top = f.y - 4
    ox = W / 2 - (x0 + x1) / 2 * k
    P = lambda p: (ox + p[0] * k, top - (y1 - p[1]) * k)
    pdf = f.pdf
    pdf.clip(EDGE, top - h, W - 2 * EDGE, h)
    def ink(c, a=1.0):
        c = c or INK
        return tuple(255 - (255 - v) * a for v in c)
    for s in shapes:
        if s["layer"] == M.LANES and s["rgb"] and min(s["rgb"]) > 235:      # white road markings, dark on paper
            s = dict(s, rgb=(70, 74, 80))
        if s["t"] == "line":
            pdf.line([P(p) for p in s["pts"]], max(s["w"] * k, 0.4), INK if min(ink(s["rgb"])) > 235 and s["w"] == 0 else ink(s["rgb"]), closed=s["closed"])
        elif s["t"] == "fill":
            pdf.fill([P(p) for p in s["pts"]], ink(s["rgb"], s["alpha"]))
        elif s["t"] == "disc":
            pdf.disc(*P(s["c"]), s["r"] * k, ink(s["rgb"]), s["rgb2"])
        else:
            size = s["h"] * k * 1.35
            x, y = P(s["p"])
            pdf.text(x + 0.35 * size * math.sin(s["rot"]), y - 0.35 * size * math.cos(s["rot"]), s["s"], size, align="c", rot=s["rot"])
    pdf.unclip()
    pdf.line([(EDGE, top), (W - EDGE, top), (W - EDGE, top - h), (EDGE, top - h)], 0.5, RULE, closed=True)
    f.y = top - h - 16
    step = next(v for v in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000) if v * m.S * k > 32)
    for i in range(4):
        pdf.rect(EDGE + i * step * m.S * k, f.y, step * m.S * k, 5, INK if i % 2 == 0 else RULE)
        pdf.text(EDGE + (i + 1) * step * m.S * k, f.y - 9, "%d m" % ((i + 1) * step), 7, align="c", col=GREY)
    if n:
        pdf.text(W - EDGE, f.y, "To measure from it, print at actual size (100%), not fit to page.", 7.5, col=GREY, align="r")
    f.y -= 16


def picture(pdf, net, jid, stage, x, y, w, h):
    """One stage: the junction's lanes, with what runs in green."""
    m = net.m
    x0, y0, x1, y1 = G.view(net, jid)
    k = min((w - 6) / (x1 - x0), (h - 6) / (y1 - y0))
    P = lambda p: (x + w / 2 + (p[0] - (x0 + x1) / 2) * k, y + h / 2 + (p[1] - (y0 + y1) / 2) * k)
    pdf.clip(x, y, w, h)
    for a in m.kind("arm"):
        if a["j"] == jid:
            for e in G.stubs(m, a):
                pdf.fill([P(p) for p in e], ROAD)
                pdf.line([P(p) for p in e], 0.4, (255, 255, 255), closed=True)
    ph = net.phases(jid)
    for on in (False, True):
        for p, d in ph.items():
            if (p in stage) != on or (d["type"] == "arrow" and not on):
                continue
            col = GREEN if on else (176, 181, 188)
            for c in d["conns"]:
                pdf.arrow([P(q) for q in G.track(net, c)], 1.8 if on else 0.5, col)
            for q in d["peds"]:
                pdf.arrow([P(tuple(v)) for v in m.get(q)["pts"]], 1.8 if on else 0.5, col, (3, 2), True)
    pdf.unclip()


def stages(f, net, jid, t, i):
    st, ph, pdf = G.streams(net.plan(jid))[i]["stages"], net.phases_in(jid, i), f.pdf
    per = 4
    for row in range(0, len(st), per):
        w, h = (W - 2 * EDGE) / per, 104
        f.room(h + 20)
        for k, s in enumerate(st[row:row + per], row):
            x, y = EDGE + (k - row) * w, f.y - h
            pdf.line([(x + 2, y), (x + w - 2, y), (x + w - 2, y + h - 2), (x + 2, y + h - 2)], 0.5, RULE, closed=True)
            pdf.text(x + 7, y + h - 13, "Stage %d" % (k + 1), 9, True)
            pdf.text(x + w - 7, y + h - 13, "%d s" % t["stages"][k][1], 9, align="r")
            picture(pdf, net, jid, s, x + 4, y + 14, w - 8, h - 32)
            pdf.text(x + w / 2, y + 5, ("Phase " if len(s) == 1 else "Phases ") + (", ".join(p for p in s if p in ph) or "none"), 8, align="c")
        f.y -= h + 6


def bars(f, net, jid, t, i):
    ph, C, pdf = net.phases_in(jid, i), t["cycle"], f.pdf
    h = 14 + 12 * len(ph) + 14
    f.room(h)
    x0, k, top = EDGE + 30, (W - 2 * EDGE - 34) / C, f.y - 2
    foot = top - 14 - 12 * len(ph)
    for n, (s, d) in enumerate(t["stages"]):
        pdf.rect(x0 + s * k, top - 11, d * k, 11, (31, 111, 120))
        lab = "Stage %d: %d s" % (n + 1, d)
        pdf.text(x0 + (s + d / 2) * k, top - 8.5, lab if width(lab, 7.5, True) < d * k - 2 else n + 1, 7.5, True, (255, 255, 255), "c")
    for s, d in t["inter"]:
        pdf.rect(x0 + s * k, foot, d * k, top - foot, (233, 235, 238))
        if d * k > 9:
            pdf.text(x0 + (s + d / 2) * k, top - 8.5, d, 7, col=GREY, align="c")
    for n, p in enumerate(ph):
        y = top - 14 - 12 * (n + 1)
        pdf.text(EDGE + 6, y + 3, p, 9, True)
        pdf.line([(x0, y + 6), (x0 + C * k, y + 6)], 1.6, (222, 160, 152))
        for a, b in t["periods"][p]:
            for u, v in ((a, min(b, C)), (0, b - C)):
                if v > u:
                    pdf.rect(x0 + u * k, y + 1.5, (v - u) * k, 9, GREEN)
            if (min(b, C) - a) * k > 22:
                pdf.text(x0 + (a + min(b, C)) / 2 * k, y + 3.5, "%d s" % (b - a), 7.5, True, (255, 255, 255), "c")
    mid = {p: top - 14 - 12 * (i_ + 1) + 6 for i_, p in enumerate(ph)}
    ch = net.changes(jid, i, t)
    for sets in (False, True):                       # intergreens, drawn as in Mini Signals
        for (over, _), x in zip(t["inter"], ch):
            for a, b, u, v, s in x["links"]:
                if s == sets and u + over >= 0:
                    col, p, q = (58, 160, 224) if s else (46, 158, 68), (x0 + (u + over) * k, mid[a]), (x0 + (v + over) * k, mid[b])
                    pdf.line([p, q], 1.2 if s else 0.7, col)
                    for z in (p, q):
                        pdf.disc(*z, 2.2, (255, 255, 255))
                        pdf.disc(*z, 1.6, col)
    for (over, _), x in zip(t["inter"], ch):
        for p, when, d in x["stops"] + x["starts"]:
            if d:
                y, e = mid[p] - 5, x0 + (over + when) * k
                pdf.line([(e - d * k, y), (e, y)], 0.8, RED, (1.5, 1.5))
                pdf.fill([(e, y), (e - 3, y + 1.6), (e - 3, y - 1.6)], RED)
    for s in range(0, C + 1, 10):
        pdf.line([(x0 + s * k, foot), (x0 + s * k, foot - 3)], 0.4, GREY)
        pdf.text(x0 + s * k, foot - 10, s, 6.5, col=GREY, align="c")
    f.y = foot - 18


def percent(x): return "never clears" if x > 9 else "%.0f%%" % (100 * x)


def shade(x): return RED if x > G.PRACTICAL else (190, 120, 0) if x >= 0.8 else INK


def write(m, path, name, when=None):
    """Save the report for every period that has flows. Returns the periods it covers."""
    f = Flow("Traffic model report", name)
    js = m.kind("junc")
    now = G.period(m)
    seen = []
    for k, title in G.PERIODS:
        if any(G.flow_in(m, c, k) for c in m.kind("conn")):
            x = copy.deepcopy(m)
            G.use(x, k)
            net = G.Net(x)
            seen.append((k, title, net, net.solve()))
    base = G.Net(m)
    f.heading("Traffic model report", 18)
    f.words("Drawing: %s.   Date: %s." % (name, when or time.strftime("%d/%m/%Y")))
    f.words("Produced by Traffic Model, not by LinSig. Its results can differ from LinSig's, most of all where right turns give way. Have the design checked before it is relied on.", 9, GREY)
    empty = [t for k, t in G.PERIODS if k not in [s[0] for s in seen]]
    f.heading("Summary")
    rows = []
    for j in js:
        for k, title, net, res in seen:
            r = res["junctions"][j["id"]]
            if r["prc"] is None:
                rows.append(["J%d %s" % (j["no"], j["name"]), title, "-", "no results", "-", "-"])
                continue
            bad = bool(net.faults(j["id"]))
            rows.append(["J%d %s" % (j["no"], j["name"]), title + (" *" if bad else ""), "%d s" % r["cycle"] if r["time"] else "no signals", (percent(r["worst"]), shade(r["worst"])),
                         ("-" if r["prc"] is None or r["worst"] > 9 else "%+.0f%%" % r["prc"], shade(r["worst"])), "%.1f" % r["delay"]])
    if rows:
        f.table(["Junction", "Period", "Cycle", "Fullest lane", "PRC", "Total delay, pcuHr"], rows, [190, 80, 55, 70, 50, 90], 2)
    f.words("PRC is the practical reserve capacity, against 90% on the fullest lane." + (" * has warnings, listed with its results." if any("*" in r[1] for r in rows) else "") +
            (" No flows were given for: %s." % ", ".join(empty) if empty else ""), 8, GREY)
    everything = [s for i in m.items for s in m.shapes(i)]
    plan(f, m, "Plan", extent(everything, 2 * m.S), tall=250)
    f.words("Connector figures on the plan are the %s flows in PCU an hour." % dict(G.PERIODS)[now], 8, GREY)
    for j in js:
        if any(a["j"] == j["id"] for a in m.kind("arm")):
            x0, y0, x1, y1 = G.view(base, j["id"])
            plan(f, m, "J%d %s, close up" % (j["no"], j["name"]), (x0 - 3 * m.S, y0 - 3 * m.S, x1 + 3 * m.S, y1 + 3 * m.S), tall=270)
    for j in js:
        jid = j["id"]
        for k, title, net, res in seen:
            r = res["junctions"][jid]
            f.page()
            f.heading("J%d %s: %s" % (j["no"], j["name"], title), 15)
            for w in net.faults(jid):
                f.words("Warning: " + w, 9, RED)
            if r["prc"] is None:
                f.words("No results: there are no stages, or no flows at this junction.")
                continue
            off = net.plan(jid)["off"]
            f.words("%s  Fullest lane %s, PRC %s, total delay %.1f pcuHr.%s" % (
                ("Traffic x %g for growth.  " % round(net.m.grow(), 4) if net.m.grow() != 1 else "") + "Cycle %d s%s." % (r["cycle"], ", offset %d s" % off if len(js) > 1 else "") if r["time"] else "No signals.", percent(r["worst"]),
                "-" if r["prc"] is None or r["worst"] > 9 else "%+.0f%%" % r["prc"], r["delay"],
                "  Average wait to cross: " + ", ".join("phase %s %.0f s" % i for i in r["ped"].items()) + "." if r["ped"] else ""))
            if r["time"]:
                f.heading("Stages and timings", 11)
                ss = G.streams(net.plan(jid))
                for i, s in enumerate(ss):
                    q = r["time"]["streams"][i]
                    if len(ss) > 1:
                        f.words("Stream %d%s" % (i + 1, ": no stages." if not q else ": %d s%s%s." % (
                            q["cycle"], ", twice in each cycle" if s.get("twice") else "", ", starting %d s after stream 1" % s["off"] if i and s.get("off") else "")), 9.5)
                    if not q:
                        continue
                    stages(f, net, jid, q, i)
                    bars(f, net, jid, q, i)
                    n = len(s["stages"])
                    d = ["phase %s %s %d s late (stage %d to %d)" % (p, "stops" if p in s["stages"][k] else "starts", v, k + 1, (k + 1) % n + 1)
                         for k in range(n) for p, v in sorted(G.late(s, k).items())]
                    if d:
                        f.words("Phase delays: " + "; ".join(d) + ".", 8.5)
            f.heading("Lanes", 11)
            out = []
            for ref, v in sorted(res["lanes"].items(), key=lambda i: (net.lanes[i[0]]["arm"]["no"], net.m.lane(i[0])[2])):
                x = net.lanes[ref]
                if x["j"] == jid and v["cap"] is not None:
                    l = x["l"]
                    note = "past its end" if v["over"] else "blocks flare" if v["blocks"] else ""
                    out.append([net.m.label(ref), x["arm"]["name"], (l["ph"] + ("+" + l["ar"] if l["ar"] else "")) or "-", "%d" % v["q"],
                                "%.0f" % v["s"] if v["s"] else "-", "%d" % v["cap"], (percent(v["x"]) if v["q"] else "-", shade(v["x"])),
                                "%.1f" % v["mmq"], ("%.0f" % v["metres"], RED if v["over"] else INK), "%.0f" % v["each"], (note, RED if v["over"] else (190, 120, 0))])
            f.table(["Lane", "Arm", "Phase", "Flow", "Sat flow", "Capacity", "Deg of sat", "Queue, PCU", "Queue, m", "Delay, s", ""], out,
                    [30, 76, 34, 32, 44, 46, 56, 62, 50, 44, 58], 3)
            f.words("Flows, saturation flows and capacities in PCU an hour. Queue: mean maximum queue. Delay: average for each PCU.", 8, GREY)
            if any(w["q"] for w in r["walk"].values()):
                f.heading("Crossings", 11)
                f.table(["Crossing", "Phase", "People an hour", "Average wait, s", "Total delay, person hours"],
                        [["P%d" % net.m.get(p)["no"], net.m.get(p)["ph"], "%g" % w["q"], "%.0f" % w["wait"], "%.2f" % (w["q"] * w["wait"] / G.HOUR)]
                         for p, w in sorted(r["walk"].items(), key=lambda q: net.m.get(q[0])["no"])], [60, 50, 90, 90, 140], 2)
            mine = [z for i, a in net.m.items.items() if a["k"] in ("arm", "ped") and a["j"] == jid for z in net.m.shapes(i)]
            if any(v["q"] for v in res["lanes"].values()):
                plan(f, net.m, "Queues on the lanes", extent(mine, 3 * net.m.S), [z for z in G.shapes(net, res) if not z["tag"].startswith("RES.J")], 260, 11)
        f.page()
        f.heading("J%d %s: data" % (j["no"], j["name"]), 15)
        ph, ig, seen_ig, typed = base.phases(jid), base.intergreens(jid), base.measured(jid), base.plan(jid)["ig"]
        if ph:
            f.heading("Phases", 11)
            f.table(["Phase", "Type", "Controls", "Least green"], [[p, {"veh": "Traffic", "arrow": "Arrow", "ped": "Walkers"}[d["type"]],
                    ", ".join([m.label(x) for x in d["lanes"]] + [m.label(x) for x in d["peds"]]), "%d s" % base.minimum(jid, p, ph)] for p, d in ph.items()], [40, 60, 330, 70], 3)
            f.heading("Intergreens, seconds (from the row to the column)", 11)
            f.table([""] + list(ph), [[a] + ["" if a == b else "%s%s" % (ig.get((a, b), "-"), "*" if "%s>%s" % (a, b) in typed else "") for b in ph] for a in ph],
                    [40] + [40] * len(ph) + [max(0, 480 - 40 * len(ph))][:0], 1)
            if typed:
                f.words("* typed in", 8, GREY)
            got = [[("%s to %s" % q), "%d s" % ig[q] if q in ig else "none", "typed in; measured %d s" % v[0] if "%s>%s" % q in typed else v[2]] for q, v in sorted(seen_ig.items())]
            got += [["%s to %s" % tuple(q.split(">")), "%s s" % v, "typed in; the paths do not meet"] for q, v in sorted(typed.items())
                    if v >= 0 and tuple(q.split(">")) not in seen_ig and set(q.split(">")) <= set(ph)]
            if got:
                f.table(["Change", "Intergreen", "From the drawing"], got, [60, 60, 390], 3)
        f.heading("Flows, PCU an hour" + (", before growth" if any(G.growth(m, k) != 1 for k, _ in G.PERIODS) else ""), 11)
        turn = {"L": "left", "R": "right", "A": "ahead", "U": "U-turn"}
        cs = [c for c in m.kind("conn") if m.lane(c["a"])[0]["j"] == jid]
        cs.sort(key=lambda c: (m.lane(c["a"])[0]["no"], m.lane(c["a"])[2]))
        f.table(["From", "To", "Turn", "Gives way to"] + [t for _, t in G.PERIODS],
                [[m.label(c["a"]), m.label(c["b"]), turn[m.turn(c)], ", ".join(m.label(o) for o in c["gw"])] + ["%g" % G.flow_in(m, c, k) for k, _ in G.PERIODS] for c in cs],
                [45, 45, 45, 180, 60, 60, 60], 4)
        if any(G.growth(m, k) != 1 for k, _ in G.PERIODS):
            f.words("Growth, already in the results: " + ", ".join("%s x %g" % (n, round(G.growth(m, k), 4)) for k, n in G.PERIODS) + ".", 8.5)
        ps = [p for p in m.kind("ped") if p["j"] == jid]
        if any(G.flow_in(m, p, k) for p in ps for k, _ in G.PERIODS):
            f.table(["Crossing", "Phase"] + [n + ", people" for _, n in G.PERIODS],
                    [["P%d" % p["no"], p["ph"]] + ["%g" % G.flow_in(m, p, k) for k, _ in G.PERIODS] for p in ps], [60, 60, 100, 100, 100], 2)
        f.heading("Lanes", 11)
        rows = []
        for a in m.kind("arm"):
            if a["j"] == jid and a["dir"] == "in":
                for i, l in enumerate(a["lanes"]):
                    ref = "%s.%d" % (a["id"], l["id"])
                    s, how = m.satflow(ref)
                    rows.append([m.label(ref), a["name"], how.split(",")[0], "%.2f" % l["w"], "%.0f%s" % (m.lane_len(ref), " short" if l["short"] else ""),
                                 "%.1f" % l["gr"], "yes" if l["near"] else "no", "no limit" if s is None else "%.0f" % s])
        f.table(["Lane", "Arm", "Saturation flow", "Width, m", "Length, m", "Uphill, %", "Nearside", "PCU an hour"], rows, [40, 110, 80, 55, 65, 55, 55, 70], 3)
        f.words("Saturation flows shown here are for the %s turning shares." % dict(G.PERIODS)[now], 8, GREY)
    zs = [z for z in m.kind("zone") if any(z.get("od", {}).values()) or any(z["id"] in r for o in m.kind("zone") for r in o.get("od", {}).values())]
    for k, title in G.PERIODS:
        od = flows.table(m, k)
        for part in range(0, len(zs), 12) if od else ():             # a wide table goes on in another below it
            to = zs[part:part + 12]
            f.heading("Zone to zone, %s, PCU an hour%s" % (title, " before growth" if G.growth(m, k) != 1 else ""), 11)
            f.table(["From"] + [z["letter"] for z in to] + ["Total"],
                    [[z["letter"]] + ["%g" % od.get((z["id"], o["id"]), 0) for o in to] + ["%g" % sum(v for q, v in od.items() if q[0] == z["id"])] for z in zs] +
                    [["Total"] + ["%g" % sum(v for q, v in od.items() if q[1] == o["id"]) for o in to] + ["%g" % sum(od.values())]], [40] + [34] * len(to) + [42], 1)
    f.heading("How it is worked out", 13)
    for s in ("Saturation flows: TRL RR67, from the lane widths and turning radii on the drawing, unless typed in.",
              "Intergreens: Traffic Signs Manual chapter 6, Table 6-1, on the path distances. After walkers: the time to cross at %.1f m/s, plus 2 s." % M.WALK,
              "Effective green starts %d s after green and ends %d s after it. A PCU is taken as %.2f m of queue." % (G.START, G.END, M.PCU),
              "Queues and uniform delay come from one typical cycle in one-second steps; the random and oversaturation part is added by formula for one hour.",
              "Right turns that give way use the gaps left by the traffic they oppose (starting from 1439 PCU an hour, slope 1.09), and those waiting in the junction clear as the lights change. Where they share a lane, they hold up the traffic behind once there is no more room.",
              "Lines on the timing bars are intergreens: blue ones set when a phase starts, green ones have time to spare. Red dotted arrows are phase delays.",
              "Walkers are taken to arrive evenly, and to wait for the start of their green." + (
                  " Least delay timings count a walker as %s PCU." % " or ".join(sorted({"%g" % j["sig"]["walk"] for j in js if j.get("sig", {}).get("walk")}))
                  if any(j.get("sig", {}).get("walk") for j in js) else ""),
              "Traffic between junctions keeps its platoons, spreading out on the way, when both run the same cycle time."):
        f.words(s, 8.5)
    f.save(path)
    return [s[0] for s in seen]
