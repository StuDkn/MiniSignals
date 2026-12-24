"""The cycle chart: the stages, stage changes and phases of every junction on one time axis.

Each junction is drawn at its own offset, so what is in line on the chart happens at the same moment. One that runs a
shorter cycle than the longest repeats, more faintly, to the end of the chart. Dragging a junction sideways moves its offset.
"""
import math
import tkinter as tk
import tkinter.font as tkfont

import signals as G
from __main__ import BG, DIM, FG, FONT, ON, TILE
from signals_window import AMBER, DARK, GREEN, Signals

LEFT, RIGHT, HEAD, FOOT, GAP = 176, 22, 22, 17, 12       # the names' column, the margin, a junction's stage bar, its times, the space between
FAINT = {ON: "#1b454c", GREEN: "#24603a", AMBER: "#7a5a14", FG: DIM}


def spans(a, b, cycle, shift, span):
    """Where something that lasts from a to b of a cycle shows on the chart: [(from, to, whether it is a repeat)]."""
    out = []
    for n in range(-3, math.ceil(span / cycle) + 1):
        u, v = max(a + shift + n * cycle, 0), min(b + shift + n * cycle, span)
        if v > u:
            out.append((u, v, u >= cycle))
    return out


def rows(net, full=None, offs=None):
    """[(junction, stream number, stream, its timeline, where its cycle starts)] for each stream that has stages.
    full: {junction: timeline} of any whose timings are being tried out; offs: {junction: offset} likewise."""
    out = []
    for j in sorted(net.m.kind("junc"), key=lambda j: j["no"]):
        p = net.plan(j["id"])
        t = (full or {}).get(j["id"]) or net.timeline(j["id"])
        for i, s in enumerate(G.streams(p)):
            if t and t["streams"][i]:
                q = t["streams"][i]
                out.append((j, i, s, q, ((offs or {}).get(j["id"], p["off"]) + (s.get("off", 0) if i else 0)) % q["cycle"]))
    return out


class Chart:
    def __init__(self, signals):
        self.signals = signals
        self.drag, self.pulled, self.put = None, None, None      # the junction being dragged, where to, and one just let go
        self.blocks, self.k = [], 1.0                            # [(top, bottom, junction, stream)], pixels a second
        t = self.top = tk.Toplevel(signals.top, bg=BG)
        t.title("Cycle chart")
        t.attributes("-topmost", True)
        self.say = tk.Label(t, bg=BG, fg=DIM, font=(FONT, 9), anchor="w", justify="left")
        self.say.pack(fill="x", padx=10, pady=(6, 2))
        f = tk.Frame(t, bg=BG)
        f.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.c = c = tk.Canvas(f, bg=DARK, highlightthickness=1, highlightbackground="#4a515c")
        bar = tk.Scrollbar(f, command=c.yview)
        c.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        c.pack(side="left", fill="both", expand=True)
        for k, d in (("<Button-4>", -1), ("<Button-5>", 1)):
            c.bind(k, lambda e, d=d: self.roll(d))
        c.bind("<MouseWheel>", lambda e: self.roll(-1 if e.delta > 0 else 1))
        c.bind("<Configure>", lambda e: self.draw())
        c.bind("<Button-1>", self.grab)
        c.bind("<B1-Motion>", self.pull)
        c.bind("<ButtonRelease-1>", self.drop)
        c.bind("<Motion>", lambda e: c.configure(cursor="sb_h_double_arrow" if self.under(e) else ""))
        n = sum(HEAD + FOOT + GAP + 24 * len(r[3]["periods"]) for r in rows(signals.net)) if signals.net else 0
        t.geometry("%dx%d+50+50" % (min(1250, t.winfo_screenwidth() - 80), min(max(n + 80, 300), t.winfo_screenheight() - 140)))
        t.minsize(700, 260)

    def alive(self): return bool(self.top.winfo_exists())

    def roll(self, d):
        if self.c.yview() != (0.0, 1.0):
            self.c.yview_scroll(d, "units")

    def draw(self):
        c, s = self.c, self.signals
        c.delete("all")
        self.blocks = []
        if self.put and s.net and (not s.net.m.get(self.put[0]) or s.net.plan(self.put[0])["off"] == self.put[1]):
            self.put = None                                      # the drawing has it now
        held = (self.drag["jid"], self.drag["now"]) if self.drag else self.put
        rs = rows(s.net, {s.jid: s.full}, dict([held]) if held else None) if s.net else []
        if not rs:
            self.say.configure(text="Junctions show here once they have stages.")
            return
        net, W, H = s.net, max(c.winfo_width(), 600), c.winfo_height()
        cycles = {t["cycle"] * (2 if q.get("twice") else 1) for _, _, q, t, _ in rs}
        span = max(cycles)
        many = len({j["id"] for j, *_ in rs}) > 1
        name = dict(G.PERIODS)[G.period(net.m)]
        if not (self.drag and self.drag["moved"]):
            self.say.configure(fg="#ffe98a" if len(cycles) > 1 else DIM, text=name + ": " + (
                "the junctions run different cycle times, so how they line up changes every cycle. The faint part is a shorter one repeating." if len(cycles) > 1 and many else
                "every stage and stage change over one cycle of %d s. %sClick a junction to work on it." % (span, "Drag a junction left or right to change its offset. " if many else "")))
        n = sum(len(r[3]["periods"]) for r in rs)
        h = max(15, min(26, (H - 8 - len(rs) * (HEAD + FOOT + GAP)) / max(n, 1)))
        self.k = k = (W - LEFT - RIGHT) / span
        X = lambda x: LEFT + x * k
        y = 8
        for r in rs:
            end = self.one(net, r, X, k, span, y, h, W)
            self.blocks.append((y - 3, end, r[0]["id"], r[1]))
            y = end + GAP
        c.configure(scrollregion=(0, 0, W, max(y, H - 2)))

    def one(self, net, r, X, k, span, y, h, W):
        """One stream of one junction, from y down. Returns where it ends."""
        c, (j, i, s, t, at) = self.c, r
        jid, C, tag = j["id"], t["cycle"], "j:%s:%d" % (j["id"], i)
        ph = net.phases_in(jid, i)
        top, bot = y + HEAD, y + HEAD + h * len(ph)
        mine = jid == self.signals.jid and i == self.signals.stream
        more = len(G.streams(net.plan(jid))) > 1
        c.create_rectangle(2, y - 3, W - 4, bot + FOOT, fill="#1d222a" if mine else DARK, outline="#4fd1d9" if mine else "", tags=tag)
        c.create_text(12, y + 8, anchor="w", text="J%d" % j["no"] + (", stream %d" % (i + 1) if more else ""), fill=FG, font=(FONT, 11, "bold"), tags=tag)
        name = "" if more or j["name"] == "Junction %d" % j["no"] else j["name"]
        if name:                                                 # as much of it as fits before the bars
            f = tkfont.Font(font=(FONT, 8))
            cut = name
            while f.measure(cut) > LEFT - 46:
                cut = cut[:-1] if cut == name else cut[:-2]
                cut = cut.rstrip() + "\u2026"
            c.create_text(42, y + 9, anchor="w", text=cut, fill=DIM, font=(FONT, 8), tags=tag)
        c.create_text(12, top + 7, anchor="w", text="%d s cycle" % C, fill=DIM, font=(FONT, 9), tags=tag)
        c.create_text(12, top + 21, anchor="w", text="starts at %d s" % at, fill=DIM, font=(FONT, 9), tags=tag)
        for a, d in t["inter"]:
            for u, v, old in spans(a, a + d, C, at, span):
                c.create_rectangle(X(u), y, X(v), bot, fill="#2a2f38", outline="", tags=tag)
                if (v - u) * k > 14:
                    c.create_text((X(u) + X(v)) / 2, y + 9, text="%d" % d, fill=DIM, font=(FONT, 8), tags=tag)
        for n, (a, d) in enumerate(t["stages"]):
            for u, v, old in spans(a, a + d, C, at, span):
                c.create_rectangle(X(u), y, X(v), y + HEAD - 4, fill=FAINT[ON] if old else ON, outline="", tags=(tag, "stage"))
                w, on = (v - u) * k, " ".join(x for x in s["stages"][n] if x in ph)
                full = "Stage %d: %d s   %s" % (n + 1, d, on)
                text = full if w > 6.6 * len(full) + 8 else "%d: %d s" % (n + 1, d) if w > 48 else "%d" % (n + 1) if w > 9 else ""
                c.create_text((X(u) + X(v)) / 2, y + 9, text=text, fill=FAINT[FG] if old else FG, font=(FONT, 9, "bold"), tags=tag)
        for n, p in enumerate(ph):
            m = top + (n + 0.5) * h
            c.create_text(LEFT - 40, m, text=p, fill=FG, font=(FONT, 10, "bold"), tags=tag)
            c.create_text(LEFT - 20, m, text={"veh": "\u25b2", "arrow": "\u2197", "ped": "walk"}[ph[p]["type"]], fill=DIM, font=(FONT, 8), tags=tag)
            c.create_line(X(0), m, X(span), m, fill="#8a3a30", width=2, tags=tag)
            low = net.minimum(jid, p, ph)
            for a, b in t["periods"][p]:
                col = AMBER if b - a < min(low, C) else GREEN
                for u, v, old in spans(a, b, C, at, span):
                    c.create_rectangle(X(u), m - h / 2 + 2, X(v), m + h / 2 - 2, fill=FAINT[col] if old else col, outline="", tags=(tag, "green"))
                    if (v - u) * k > 30:
                        c.create_text((X(u) + X(v)) / 2, m, text="%d s" % (b - a), fill="#0f2a16", font=(FONT, 8, "bold"), tags=tag)
        mid = {p: top + (n + 0.5) * h for n, p in enumerate(ph)}
        for sets in (False, True):                               # intergreens, over the greens
            for (over, _), x in zip(t["inter"], net.changes(jid, i, t)):
                for a, b, u, v, first in x["links"]:
                    if first == sets and a in mid and b in mid:
                        for n in range(-3, math.ceil(span / C) + 1):
                            z = over + at + n * C
                            if u + z < span and v + z > 0:
                                Signals.link(c, X(u + z), mid[a], X(v + z), mid[b], first, X(0), X(span))
        marks = sorted({u for a, d in t["stages"] for x in (a, a + d) for u in ((x + at) % C + n * C for n in range(math.ceil(span / C) + 1)) if u <= span})
        was = -99
        for u in marks:                                          # when each stage starts and ends, on the clock they all share
            c.create_line(X(u), y, X(u), bot + 3, fill="#f0d860", dash=(2, 3), tags=tag)
            if X(u) - was > 20:
                c.create_text(X(u), bot + 9, text="%d" % u, fill=FG, font=(FONT, 8), tags=(tag, "time"))
                was = X(u)
        return bot + FOOT

    # -- dragging a junction to another offset
    def under(self, e):
        y = self.c.canvasy(e.y)
        return next(((j, i) for a, b, j, i in self.blocks if a <= y <= b), None)

    def grab(self, e):
        got = self.under(e)
        if got and self.signals.alive() and not self.put:
            net = self.signals.net
            self.drag = {"jid": got[0], "stream": got[1], "x": e.x, "off": net.plan(got[0])["off"], "now": net.plan(got[0])["off"],
                         "cycle": net.timeline(got[0])["cycle"], "moved": False, "was": None}

    def pull(self, e):
        if self.drag:
            if self.pulled is None:                              # places passed while the last was worked out are left out
                self.top.after_idle(self.pull_to)
            self.pulled = e.x

    def pull_to(self):
        x, self.pulled, d = self.pulled, None, self.drag
        if not d or x is None:
            return
        d["moved"] = d["moved"] or abs(x - d["x"]) > 4
        now = (d["off"] + int(round((x - d["x"]) / self.k))) % d["cycle"]
        if not d["moved"] or now == d["now"] and d["was"] is not None:
            return
        if d["was"] is None:
            d["was"] = self.delay(d["jid"], d["off"])
        d["now"] = now
        v = self.delay(d["jid"], now)
        self.draw()
        self.say.configure(fg="#ffe98a", text="J%d offset %d s, was %d s.   Total delay of every junction %.1f pcuHr, was %.1f." % (
            self.signals.net.m.get(d["jid"])["no"], now, d["off"], v, d["was"]))

    def delay(self, jid, off):
        """The total delay with a junction at another offset."""
        net = self.signals.net
        p = net.plan(jid)
        was, p["off"] = p["off"], off
        try:
            return sum(r["delay"] for r in net.solve()["junctions"].values())
        finally:
            p["off"] = was

    def drop(self, e):
        d = self.drag
        if not d:
            return
        self.pulled = e.x
        self.pull_to()
        self.drag = None
        jid, now, s = d["jid"], d["now"], self.signals
        if not s.alive():
            return
        if now != d["off"]:
            self.put = jid, now                                  # stays where it was let go while the drawing takes it
            self.top.after(4000, self.forget, self.put)
        self.go(jid, d["stream"])
        if now != d["off"]:
            s.change(lambda _, net: net.plan(jid).update(off=now), "J%d offset %d s" % (s.net.m.get(jid)["no"], now))

    def forget(self, put):
        """The drawing never took it, so show what it has."""
        if self.put is put:
            self.put = None
            self.draw()

    def go(self, jid, i):
        s = self.signals
        if s.alive():
            s.jid, s.stream = jid, i
            s.told = ""
            s.fresh()
