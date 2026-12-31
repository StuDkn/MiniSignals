"""The signals window: stage diagrams, timing bars to drag, intergreens, phase delays, streams, results and the cycle graph.

Everything shown is worked out from the palette's copy of the model. A change goes through the
palette's own edit(), so it is stored in the drawing and is one step for CADCraft's undo.
"""
import math
import threading
import tkinter as tk

import model as M
import search
import signals as G
from __main__ import BAR, BG, DIM, FG, FONT, ON, TILE, Tile, hexcol, replace

GREEN, RED, GREY, AMBER, ROAD = "#3cbe5a", "#e5503c", "#7a828e", "#ffb000", "#3b424d"
DARK = "#15181d"


def plot(c, net, jid, W, H, top=0, base=0):
    """Draw the junction's lanes in grey; returns drawing -> canvas."""
    x0, y0, x1, y1 = G.view(net, jid, True)
    k = min((W - 6) / (x1 - x0), (H - top - base - 6) / (y1 - y0))
    cx, cy, mx, my = (x0 + x1) / 2, (y0 + y1) / 2, W / 2, top + (H - top - base) / 2
    P = lambda p: (mx + (p[0] - cx) * k, my - (p[1] - cy) * k)
    for e in G.outlines(net, jid, True):
        c.create_polygon(*[v for p in e for v in P(p)], fill=ROAD, outline="#59616d")
    return P


def movement(c, net, P, cid, col, tag, width=3):
    """A connector as an arrow, with a little of the lane before it."""
    lane = net.m.lane(net.conns[cid]["c"]["a"])[1]["w"] * net.m.S
    width = min(width, max(abs(P((lane, 0))[0] - P((0, 0))[0]) * 0.36, 1.5))         # so that those side by side stay apart
    return c.create_line(*[v for q in G.track(net, cid) for v in P(q)], fill=col, width=width, arrow="last",
                         arrowshape=(6 + 1.4 * width, 7.5 + 1.8 * width, 2.6 + width * 0.7), tags=tag, capstyle="round")


def crossing(c, net, P, pid, col, tag, width=3):
    a, b = [P(p) for p in net.m.get(pid)["pts"]]
    return c.create_line(*a, *b, fill=col, width=width, arrow="both", arrowshape=(7, 8, 4), dash=(4, 3), tags=tag)

IG_SET, IG_OTHER = "#3aa0e0", "#2e9e44"            # Mini Signals' colours for intergreens


def full(x): return "%.0f%%" % (100 * x) if x <= 9 else "never clears"


class Signals:
    def __init__(self, app, jid=None):
        self.app, self.jid = app, jid
        self.tab, self.pair, self.phase = "lanes", None, None
        self.curve, self.curve_for, self.curve_run, self.todo = [], None, None, []
        self.drag, self.pulled = None, None
        self.chart = None                                     # the chart of every junction, when it is open
        self.told = ""                                        # what the last change had to say, until the next one
        self.just = False                         # whether that is about the change now being drawn
        self.hunt = False                                     # whether lost time is being shown
        self.stream, self.gap = 0, 0                          # the stage stream shown, and the stage change on the delays tab
        self.keys, self.steps, self.boxes = {}, {}, {}        # what each part of the window shows; its numbers; its frames
        t = self.top = tk.Toplevel(app.root, bg=BG)
        t.title("Signals")
        t.geometry("%dx850+20+20" % min(1250, t.winfo_screenwidth() - 60))
        t.minsize(1000, 700)
        t.attributes("-topmost", True)
        def box(name, bg, **kw):
            self.boxes[name] = tk.Frame(t, bg=bg, **kw)
            setattr(self, name, None)
            return self.boxes[name]
        b = box("bar", BAR, height=98)
        b.pack_propagate(False)
        b.pack(fill="x")
        self.head = tk.Canvas(t, bg=BG, height=44, highlightthickness=0)
        self.head.pack(fill="x", padx=8, pady=(4, 0))
        self.note = tk.Label(t, bg=BG, fg="#ffe98a", font=(FONT, 9), anchor="w", justify="left", height=2, wraplength=960)
        self.note.pack(fill="x", padx=10)
        b = box("strip", BG, height=230)
        b.pack_propagate(False)
        b.pack(fill="x", padx=8)
        self.bars = tk.Canvas(t, bg=DARK, height=190, highlightthickness=1, highlightbackground="#4a515c")
        self.bars.pack(fill="x", padx=8, pady=6)
        self.bars.bind("<Button-1>", self.grab)
        self.bars.bind("<B1-Motion>", self.pull)
        self.bars.bind("<ButtonRelease-1>", self.drop)
        self.bars.bind("<Motion>", self.over)
        self.tabs = {}
        f = tk.Frame(t, bg=BG)
        f.pack(side="left", fill="y", padx=(8, 4))
        for i, (k, ic, nm, tip) in enumerate((("lanes", "lanes_table", "Results", "Degree of saturation, queue and delay of each lane"),
                               ("ig", "igreen", "Intergreens", "Seconds between one phase ending and another starting, measured from the drawing"),
                               ("graph", "graph", "Cycle", "Spare capacity and delay at each cycle time"),
                               ("late", "delays", "Delays", "Phase delays: let a phase run on after its stage, or start later than it could"),
                               ("streams", "streams", "Streams", "Sets of stages that run side by side, such as a crossing worked on its own"))):
            self.tabs[k] = Tile(f, ic, nm, tip, lambda k=k: self.pick_tab(k), on=self.tab == k, w=66, h=64)
            self.tabs[k].grid(row=i % 3, column=i // 3, padx=1, pady=2)
        Tile(f, "cycle_chart", "All stages", "One chart of every junction's stages, stage changes and phases over the cycle", self.open_chart, w=66, h=64).grid(
            row=2, column=1, padx=1, pady=2)
        b = box("body", BG)
        b.pack_propagate(False)
        b.pack(side="left", fill="both", expand=True, padx=(0, 8), pady=(0, 8))
        self.size = None
        t.bind("<Configure>", self.resized)
        t.bind("<Destroy>", lambda e: e.widget is t and setattr(self, "curve_run", None))      # stops a search
        self.fresh()

    def alive(self): return bool(self.top.winfo_exists())

    def open_chart(self):
        import cycle_chart
        if self.chart and self.chart.alive():
            self.chart.top.lift()
        else:
            self.chart = cycle_chart.Chart(self)

    def raise_(self, jid):
        self.jid = jid or self.jid
        self.top.lift()
        self.fresh()

    def resized(self, e):
        if e.widget is self.top and self.size != (e.width, e.height):
            first, self.size = self.size is None, (e.width, e.height)
            if not first:
                self.show()

    # -- keeping up with the drawing
    def fresh(self):
        """The model has changed: measure and work everything out again."""
        if self.drag:
            return
        if not self.just:                                     # what was said was about the model before this change
            self.told = ""
        self.just = False
        m = self.app.view
        js = m.kind("junc")
        self.net = None
        if js:
            self.jid = self.jid if m.get(self.jid) in js else js[0]["id"]
            self.net = G.Net(m)
            self.all, self.ig, self.apart = self.net.phases(self.jid), self.net.intergreens(self.jid), self.net.intergreens(self.jid, False)
            self.base = self.net.plan(self.jid)               # the junction's plan; self.plan is the stream shown
            self.stream = min(self.stream, len(self.base["more"]))
            self.plan = G.streams(self.base)[self.stream]
            self.ph = self.net.phases_in(self.jid, self.stream, self.all)
            self.work()
        def without(i, *names): return {k: v for k, v in m.items[i].items() if k not in names}
        ids = sorted(m.items)
        self.layout = repr([self.jid] + [(i, without(i, "flow", "flows", "sig", "set", "name", "anim")) for i in ids])
        # one junction's best timings at each cycle time do not depend on the timings it has now
        plan = [{k: [{x: v for x, v in s.items() if x != "green"} for s in v] if k == "more" else v
                 for k, v in G.plan(j).items() if len(js) > 1 or k not in ("green", "off", "show", "sets")} for j in js] + [G.growth(m)]
        key = self.layout + repr([(i, without(i, "sig", "name", "anim")) for i in ids]) + repr(plan)
        if key != self.curve_for:
            self.curve, self.curve_for, self.curve_run, self.todo = [], key, None, []
        self.show()

    def work(self, green=None):
        green = {self.stream: green} if green else None
        self.full = self.net.timeline(self.jid, green)
        self.time = self.full and self.full["streams"][self.stream]      # the stream shown, by its own clock
        self.res = self.net.solve({self.jid: green} if green else None)

    def change(self, fn, say):
        """Change the plan: fn(stream shown, net) runs beside CADCraft, on the model as it is there."""
        jid, i, self.told = self.jid, self.stream, ""
        def go(m):
            net, m.lead = G.Net(m), jid                       # with Same cycle on, the others follow this one
            fn(G.streams(net.plan(jid))[i], net)
            net.fit(jid, i if i <= len(net.plan(jid)["more"]) else 0)
            m.touch(jid, False)
        self.app.edit(go, say)

    def tell(self, s):
        """Say something here that stays until the next change."""
        self.told, self.just = s, True
        self.note.configure(text=s, fg="#ffe98a")

    def working(self): self.note.configure(text="Finding the best timings...", fg="#ffe98a")

    # -- the window
    def part(self, name, key, build):
        """Build a part of the window again only if what it shows has changed, and put it in place whole."""
        if self.keys.get(name) == key and getattr(self, name) is not None:
            return False
        old, new = getattr(self, name), tk.Frame(self.boxes[name], bg=self.boxes[name]["bg"])
        setattr(self, name, new)
        build()
        new.about = self.jid
        replace(old, new, fill="both", expand=True)
        self.keys[name] = key
        return True

    def show(self):
        if self.chart and self.chart.alive():
            self.chart.draw()
        if not self.net:
            self.keys.clear()
            for n in self.boxes:
                self.part(n, object(), lambda: None)
                self.keys.pop(n)
            self.head.delete("all")
            self.bars.delete("all")
            self.note.configure(text="Draw some arms first: signals belong to a junction.", fg="#ffe98a")
            return
        if self.boxes["body"].winfo_width() < 2:
            self.top.update_idletasks()
        j = self.net.m.get(self.jid)
        self.top.title("Signals - J%d %s" % (j["no"], j["name"]))
        js = [(x["id"], x["no"], x["name"]) for x in self.net.m.kind("junc")]
        self.part("bar", (js, self.jid, G.period(self.net.m), bool(self.time), self.phase if self.phase in self.ph else None,
                          self.stream, len(self.base["more"]), self.walks(), G.same(self.net.m)), self.toolbar)
        for n, v in (("cycle", self.full and self.full["cycle"]), ("off", self.base["off"]), ("walk", self.base["walk"]),
                     ("low", self.phase in self.ph and self.net.minimum(self.jid, self.phase, self.ph))):
            if n in self.steps:
                self.steps[n].show(v)
        self.summary()
        W = max(self.boxes["strip"].winfo_width(), 700)
        self.part("strip", (len(self.plan["stages"]), W, bool(self.ph), self.stream), self.stages)
        for k in range(len(self.plan["stages"])):
            self.stage(k)
        self.timing()
        for k, x in self.tabs.items():
            x.show(on=self.tab == k)
        size = self.boxes["body"].winfo_width(), self.boxes["body"].winfo_height()
        if self.tab == "ig":
            self.part("body", ("ig", size, self.layout, self.pair, repr((self.base["ig"], [s["stages"] for s in G.streams(self.base)]))), self.intergreens)
        elif self.tab == "streams":
            self.part("body", ("streams", size, self.stream, sorted(self.all), repr((self.base["of"], [(s.get("off"), s.get("twice"), len(s["stages"])) for s in self.base["more"]]))), self.streams)
        else:
            self.part("body", self.tab, {"lanes": self.lanes_canvas, "graph": self.graph_canvas, "late": self.late_canvas}[self.tab])
            {"lanes": self.lanes, "graph": self.graph, "late": self.delays}[self.tab]()

    def walks(self):
        """Whether anybody is known to use the crossings here."""
        return any(p["j"] == self.jid and p.get("flow") for p in self.net.m.kind("ped"))

    def pick_stream(self, i):
        self.stream, self.phase, self.gap = i, None, 0
        self.keys.pop("strip", None)
        self.fresh()

    def pick_tab(self, k):
        self.tab = k
        self.show()

    def toolbar(self):
        self.steps = {}
        def cell(title):
            f = tk.Frame(self.bar, bg=BAR)
            f.pack(side="left", padx=(8, 4), pady=2)
            tk.Label(f, text=title, bg=BAR, fg=DIM, font=(FONT, 8)).pack(anchor="w")
            g = tk.Frame(f, bg=BAR)
            g.pack()
            return g
        js = self.net.m.kind("junc")
        if len(js) > 1:
            g = cell("Junction")
            for j in js:
                Tile(g, None, "J%d" % j["no"], j["name"], lambda j=j: self.raise_(j["id"]),
                     lambda c, w, h: c.create_image(w / 2, h / 2, image=self.app.small("junction")), 38, 56, on=j["id"] == self.jid).pack(side="left", padx=1)
        g = cell("Period")
        for k, n in G.PERIODS:
            Tile(g, k, n, "Its own flows, stages and timings", lambda k=k: self.app.press(k), on=k == G.period(self.net.m), w=50).pack(side="left", padx=1)
        if self.base["more"]:
            g = cell("Stream")
            for i in range(len(self.base["more"]) + 1):
                Tile(g, None, "", "Show stream %d" % (i + 1), lambda i=i: self.pick_stream(i),
                     lambda c, w, h, i=i: c.create_text(w / 2, h / 2, text=str(i + 1), fill=FG, font=(FONT, 13, "bold")), 26, 66, on=i == self.stream).pack(side="left", padx=1)
        f = tk.Frame(self.bar, bg=BAR)
        f.pack(side="right", padx=6, pady=(16, 2))
        Tile(f, "report", "Report", "A PDF to print: the plan to scale, stages, timings and results of every period",
             lambda: self.app.report(self.top)).pack()
        g = cell("Stages")
        Tile(g, "suggest", "Suggest", "Make stages that give every phase a turn, then find the best timings", self.suggest, w=62).pack(side="left", padx=1)
        Tile(g, "stage_add", "Add stage", "An empty stage at the end: click movements in it to run them", self.add_stage, w=62).pack(side="left", padx=1)
        if not self.time:
            return
        both = G.same(self.net.m)
        g = cell("Share out the green" + (", every junction" if both else ""))
        every = "Greens and offsets of every junction together, for the %s at this cycle time"
        Tile(g, "best_prc", "Most spare", every % "most spare capacity" if both else "Timings that give the most practical reserve capacity at this cycle time", lambda: self.best("prc"), w=66).pack(side="left", padx=1)
        Tile(g, "best_delay", "Least delay", every % "least total delay" if both else "Timings that give the least total delay at this cycle time", lambda: self.best("delay"), w=66).pack(side="left", padx=1)
        if not both:
            Tile(g, "best_cycle", "Best cycle", "Find the cycle time, up to 120 s, and the timings that give this junction the least total delay", self.best_one, w=62).pack(side="left", padx=1)
        def column():
            f = tk.Frame(self.bar, bg=BAR)
            f.pack(side="left", padx=(6, 2), anchor="n", pady=1)
            return f
        def number(col, key, *a, **kw):
            self.steps[key] = s = self.app.stepper(col, *a, **kw)
            s.pack(anchor="w")
        jid, f = self.jid, column()
        number(f, "cycle", "Cycle time, all" if both else "Cycle time", self.full["cycle"], "s", 1, lambda c: self.cycle(int(round(c))), 10, 300, "%d")
        if len(js) > 1:
            def put(v):
                self.change(lambda s, n: n.plan(jid).update(off=int(v) % n.timeline(jid)["cycle"]), "Offset set")
            number(f, "off", "Offset", self.base["off"], "s", 1, put, -300, 300, "%d")
            g = cell("Between junctions")
            Tile(g, "offset", "Best offset", "Start this junction's cycle when it best meets the traffic from the others", self.offset, w=62).pack(side="left", padx=1)
            Tile(g, "same_cycle", "Same cycle", "Keep every junction at one cycle time, as round a roundabout, and set their greens and offsets together. Press again to let them differ.",
                 self.same, on=both, w=62).pack(side="left", padx=1)
            if both:
                Tile(g, "best_cycle", "Best cycle", "Find the one cycle time, with the greens and offsets, that gives the least total delay over every junction", self.best_all, w=62).pack(side="left", padx=1)
        f = column()
        if self.phase in self.ph:
            p = self.phase
            def put(v):
                self.change(lambda s, n: n.plan(jid)["min"].update({p: int(v)}), "Minimum of phase %s" % p)
            number(f, "low", "Least green, phase " + p, self.net.minimum(self.jid, p, self.ph), "s", 1, put, 1, 60, "%d")
        if self.walks():
            def put(v):
                self.change(lambda s, n: n.plan(jid).update(walk=v), "Least delay counts a walker as %g PCU" % v if v else "Least delay leaves walkers out")
            number(f, "walk", "Least delay: a walker is", self.base["walk"], "PCU", 0.5, put, 0, 10)

    def summary(self):
        """How the junction does overall, as a gauge against the 90% limit."""
        c, W = self.head, max(self.head.winfo_width(), 700)
        c.delete("all")
        faults = self.net.faults(self.jid)
        t = self.res["junctions"][self.jid]
        note = (self.told + "   " if self.told else "") + "   ".join(faults[:3]) + ("   and %d more" % (len(faults) - 3) if len(faults) > 3 else "")
        others = [x for i, x in self.res["junctions"].items() if x["time"] and i != self.jid and x["cycle"] != t["cycle"]]
        if self.time and others and not faults and not self.told:
            note = "Another junction runs at a different cycle time, so traffic between them is taken as steady. Press Same cycle to link them."
        self.note.configure(text=note or "Drag the ends of the stages to change the timings. Click a movement in a stage to run it or stop it.",
                            fg="#ffb0a0" if faults and not self.told else "#ffe98a" if note else DIM)
        if self.hunt and self.tab == "late" and not note and not self.drag:
            self.say_lost()
        if t["prc"] is None:
            c.create_text(4, 22, anchor="w", fill=FG, font=(FONT, 12), text="No results yet: " + (
                "press Suggest for a first set of stages" if not self.time and self.ph else "the lanes need traffic flows (click a connector)"))
            return
        x, col = t["worst"], hexcol(G.colour(t["worst"]))
        w = 300
        c.create_rectangle(4, 12, 4 + w, 32, fill=TILE, outline="")
        c.create_rectangle(4, 12, 4 + w * min(x, 1.2) / 1.2, 32, fill=col, outline="")
        for v in (0.9, 1.0):
            c.create_line(4 + w * v / 1.2, 7, 4 + w * v / 1.2, 37, fill="#ffffff", width=2 if v == 0.9 else 1)
        c.create_text(12, 22, anchor="w", text="Fullest lane %s" % ("never clears" if x > 9 else "%.0f%%" % (100 * x)), fill="#101214", font=(FONT, 10, "bold"))
        s = 4 + w + 24
        for big, small in (("%+.0f%%" % t["prc"] if x < 9 else "-", "spare capacity (PRC)"), ("%.1f" % t["delay"], "total delay, pcuHr"),
                           ("%d s" % t["cycle"], "cycle time")) + ((("%.1f" % t["walkers"], "walkers' delay, person hours"),) if t["walkers"] else ()):
            i = c.create_text(s, 22, anchor="w", text=big, fill=FG, font=(FONT, 16, "bold"))
            s = c.bbox(i)[2] + 6
            i = c.create_text(s, 25, anchor="w", text=small, fill=DIM, font=(FONT, 9))
            s = c.bbox(i)[2] + 24
        if G.growth(self.net.m) != 1:                       # or the same flows seem to give other results in another period
            i = c.create_text(s, 22, anchor="w", text="x %g" % round(G.growth(self.net.m), 3), fill="#ffe98a", font=(FONT, 16, "bold"))
            i = c.create_text(c.bbox(i)[2] + 6, 25, anchor="w", text="traffic growth, " + dict(G.PERIODS)[G.period(self.net.m)], fill="#ffe98a", font=(FONT, 9))
            s = c.bbox(i)[2] + 24
        if t["ped"] and s < W - 100 - 45 * len(t["ped"]):
            c.create_text(s, 25, anchor="w", fill=DIM, font=(FONT, 9), text="walkers wait " + ", ".join("%s %.0f s" % (p, v) for p, v in t["ped"].items()))

    # -- stages
    def stages(self):
        st, self.pics = self.plan["stages"], []
        if not st:
            tk.Label(self.strip, bg=BG, fg=DIM, font=(FONT, 10), text="Press Suggest, or Add stage and click the movements that run in it." if self.ph else
                     "Give this stream some phases first, on the Streams tab." if self.all else
                     "Give the lanes and crossings their phase letters first: click a lane in CADCraft or in the Traffic Model window.").pack(pady=60)
            return
        W = max(self.boxes["strip"].winfo_width(), 700)
        w = int(min(320, W / len(st) - 6))
        for _ in st:
            c = tk.Canvas(self.strip, width=w, height=226, bg=DARK, highlightthickness=1, highlightbackground="#4a515c")
            c.pack(side="left", padx=2)
            c.w, c.key = w, None
            self.pics.append(c)

    def stage(self, k, H=226):
        """One stage's picture, painted again only if its movements have changed."""
        net, st, c = self.net, self.plan["stages"], self.pics[k]
        s, w = [p for p in st[k] if p in self.ph], c.w
        key = (self.layout, s, repr(sorted(self.apart)))
        if c.key == key:
            return c.itemconfigure("green", text="%d s" % self.plan["green"][k])
        c.key = key
        c.delete("all")
        P = plot(c, net, self.jid, w, H, 24, 28)
        clash = {p: net.clash(self.apart, s, p) for p in self.ph}
        def col(p): return GREEN if p in s and not clash[p] else RED if clash[p] else GREY
        for p in sorted(self.ph, key=lambda p: (p in s, p)):
            on, x = p in s, self.ph[p]
            for q in x["conns"]:
                if x["type"] != "arrow" or on:
                    movement(c, net, P, q, col(p), ("ph:" + p, "ph"), (4 if on else 1.5) + (x["type"] == "arrow"))
            for q in x["peds"]:
                crossing(c, net, P, q, col(p), ("ph:" + p, "ph"), 4 if on else 2)
        c.create_rectangle(0, 0, w + 4, 22, fill=TILE, outline="")
        c.create_text(8, 12, anchor="w", text=str(k + 1), fill=FG, font=(FONT, 12, "bold"))
        c.create_text(28, 12, anchor="w", text="%d s" % self.plan["green"][k], fill=FG, font=(FONT, 10), tags="green")
        x = w - 12
        def sign(tag, draw, fn):
            nonlocal x
            c.create_rectangle(x - 9, 2, x + 9, 20, fill=BAR, outline="", tags=tag)
            draw(x)
            c.tag_bind(tag, "<ButtonRelease-1>", lambda e: fn())
            x -= 21
        sign("del", lambda x: (c.create_line(x - 4, 7, x + 4, 15, fill="#ff9a8a", width=2, tags="del"), c.create_line(x - 4, 15, x + 4, 7, fill="#ff9a8a", width=2, tags="del")), lambda: self.del_stage(k))
        if k < len(st) - 1:
            sign("later", lambda x: c.create_polygon(x - 4, 6, x + 5, 11, x - 4, 16, fill=FG, tags="later"), lambda: self.swap(k, k + 1))
        if k:
            sign("sooner", lambda x: c.create_polygon(x + 4, 6, x - 5, 11, x + 4, 16, fill=FG, tags="sooner"), lambda: self.swap(k, k - 1))
        n = len(self.ph)                                      # every phase as a lamp, for the ones hard to click
        d = min(24, (w - 8) / max(n, 1))
        for i, p in enumerate(self.ph):
            cx = w / 2 + (i - (n - 1) / 2) * d
            c.create_oval(cx - d / 2 + 1, H - 25, cx + d / 2 - 1, H - 27 + d, fill=col(p) if p in s or clash[p] else TILE, outline=col(p), tags=("ph:" + p, "ph"))
            c.create_text(cx, H - 26 + d / 2, text=p, fill="#101214" if p in s or clash[p] else FG, font=(FONT, 9, "bold"), tags=("ph:" + p, "ph"))
        def click(e):
            for i in reversed(c.find_overlapping(e.x - 3, e.y - 3, e.x + 3, e.y + 3)):
                p = next((t[3:] for t in c.gettags(i) if t.startswith("ph:")), None)
                if p:
                    return self.toggle(k, p, clash[p])
        c.bind("<ButtonRelease-1>", click)
        c.tag_bind("ph", "<Enter>", lambda e: c.configure(cursor="hand2"))
        c.tag_bind("ph", "<Leave>", lambda e: c.configure(cursor=""))

    @staticmethod
    def settle(s, net, jid):
        """After a stream's stages change: no stage shorter than its phases need, and no delay without a use."""
        G.prune(s)
        i = next(i for i, x in enumerate(G.streams(net.plan(jid))) if x is s)
        s["green"] = [max(g, l) for g, l in zip(s["green"], net.least(jid, i))]

    def toggle(self, k, p, clash):
        on = p in self.plan["stages"][k]
        if not on and clash:
            return self.note.configure(fg="#ffb0a0", text="Phase %s cannot run in stage %d: it conflicts with %s. Stop that one first, or change their intergreen." %
                                       (p, k + 1, " and ".join(clash)))
        jid = self.jid
        def fn(pl, net):
            s = pl["stages"][k]
            s.remove(p) if on else s.append(p)
            s.sort()
            self.settle(pl, net, jid)
        self.change(fn, "Phase %s %s stage %d" % (p, "taken out of" if on else "runs in", k + 1))

    def add_stage(self):
        def fn(p, net):
            G.restage(p, lambda s: (s["stages"].append([]), s["green"].append(G.MIN_TRAFFIC)))
        self.change(fn, "Stage added")

    def del_stage(self, k):
        jid = self.jid
        def fn(p, net):
            G.restage(p, lambda s: (s["stages"].pop(k), s["green"].pop(k)))
            if p["stages"]:
                self.settle(p, net, jid)
        self.change(fn, "Stage %d deleted" % (k + 1))

    def swap(self, a, b):
        jid = self.jid
        def fn(p, net):
            def turn(s):
                for x in (s["stages"], s["green"]):
                    x[a], x[b] = x[b], x[a]
            G.restage(p, turn)
            self.settle(p, net, jid)
        self.change(fn, "Stages %d and %d swapped" % (a + 1, b + 1))

    @staticmethod
    def take(net, jid, greens):
        for s, g in zip(G.streams(net.plan(jid)), greens):
            if s["stages"]:
                s["green"] = g

    def suggest(self):
        jid, i = self.jid, self.stream
        others = [x["cycle"] for k, x in self.res["junctions"].items() if x["time"] and k != jid]
        def fn(p, net):
            st = net.suggest(jid, i)
            if not st:
                raise ValueError("Give the lanes and crossings their phase letters first." if not net.phases(jid) else "This stream has no phases yet.")
            p["stages"], p["green"], p["late"] = st, [1] * len(st), []
            p["green"] = net.least(jid, i)
            low = net.shortest(jid)
            if others:
                self.take(net, jid, net.tune(jid, max(others[0], low))[0])
            else:                                           # the shortest cycle that is within a little of the best
                found = [(top[2], c, g) for c, g, top in search.best_at(net.m, jid, range(low, max(121, low + 1), 8))]
                self.take(net, jid, min(found)[2])
        self.change(fn, "Stages suggested. Check them against the site before you rely on them.")
        self.working()

    def together(self, net, words):
        """Say how all the junctions do after they were set together. Called beside the window."""
        r = [x for x in net.solve()["junctions"].values() if x["time"]]
        worst = max([x["worst"] for x in r] or [0])
        self.app.post(self.tell, "%sAll %d junctions run at %d s: total delay %.1f pcuHr%s." % (words, len(r), r[0]["cycle"], sum(x["delay"] for x in r),
                      ", least spare capacity %+.0f%%" % ((G.PRACTICAL / worst - 1) * 100) if worst else ""))

    def same(self):
        on = not G.same(self.net.m)
        def fn(p, net):
            G.set_same(net.m, on)
            if on:
                search.best_cycle(net)
                self.together(net, "")
        self.change(fn, "Every junction runs at the same cycle time" if on else "Each junction has its own cycle time")
        if on:
            self.working()

    def best_all(self):
        def fn(p, net):
            search.best_cycle(net)
            self.together(net, "")
        self.change(fn, "Best cycle time found for every junction")
        self.working()

    def best(self, what):
        jid, c = self.jid, self.full["cycle"]
        if G.same(self.net.m):
            def every(p, net):
                net.coordinate(what, c)
                self.together(net, "")
            self.change(every, "Greens and offsets set for the most spare capacity" if what == "prc" else "Greens and offsets set for the least delay")
            return self.working()
        def fn(p, net):
            old = [list(s["green"]) for s in G.streams(net.plan(jid))]
            was = net.solve()["junctions"][jid]
            self.take(net, jid, net.tune(jid, c, what, None, old)[0])
            now = net.solve()["junctions"][jid]
            def how(r): return "fullest lane %s" % full(r["worst"]) if what == "prc" else "total delay %.1f pcuHr" % r["delay"]
            self.app.post(self.tell, ("The greens were already the best for a %d s cycle: %s." % (c, how(now)) if [s["green"] for s in G.streams(net.plan(jid))] == old else
                          "Best greens for a %d s cycle: %s, was %s." % (c, how(now), how(was).split(" ", 2)[2])) + " Best cycle tries other cycle times too.")
        self.change(fn, "Green shared for the most spare capacity" if what == "prc" else "Green shared for the least delay")
        self.working()

    def best_one(self):
        """The cycle time and greens with the least delay for this junction by itself."""
        jid = self.jid
        def fn(p, net):
            was, low = net.solve()["junctions"][jid], net.shortest(jid)
            found = [(top[0], top[1], c, g) for c, g, top in search.best_at(net.m, jid, range(low, max(121, low + 1), 2), "delay")]
            self.take(net, jid, min(found)[3])
            now = net.solve()["junctions"][jid]
            self.app.post(self.tell, "Best cycle time is %d s, was %d s: total delay %.1f pcuHr, was %.1f. Fullest lane %s, was %s." % (
                now["cycle"], was["cycle"], now["delay"], was["delay"], full(now["worst"]), full(was["worst"])))
        self.change(fn, "Best cycle time found")
        self.working()

    def cycle(self, c, best=False):
        jid, both = self.jid, G.same(self.net.m)
        def fn(p, net):
            if both:
                C = net.common(c)
                net.coordinate(cycle=C)
                top = max(net.timed(), key=net.shortest)
                return self.together(net, "%d s is too short: J%d needs %d s for its least greens and intergreens. " % (c, net.m.get(top)["no"], net.shortest(top))
                                     if c < net.shortest(top) else "")
            low = net.shortest(jid)
            ss = G.streams(net.plan(jid))
            C = max(c, low)
            C += C % 2 if any(s.get("twice") for s in ss) else 0
            if c < low:
                self.app.post(self.tell, "%d s is too short: J%d needs %d s for its least greens and intergreens, so it is set to that." % (c, net.m.get(jid)["no"], low))
            self.take(net, jid, net.tune(jid, C)[0] if best else
                      [s["stages"] and net.spread(jid, C // 2 if s.get("twice") else C, s["green"], i) for i, s in enumerate(ss)])
        self.change(fn, "Cycle time set")
        self.working()

    def offset(self):
        jid, C = self.jid, self.full["cycle"]
        def fn(_, net):
            p = net.plan(jid)
            def total(o):
                p["off"] = o % C
                return sum(j["delay"] for j in net.solve()["junctions"].values())
            o = min(range(0, C, 5), key=total)
            p["off"] = min(range(o - 4, o + 5), key=total) % C
        self.change(fn, "Offset set for the least delay across the model")
        self.working()

    # -- the timing bars
    X0, TOP, ROW = 58, 24, 20

    def timing(self, green=None):
        c, t = self.bars, self.time
        c.delete("all")
        if not t:
            return
        n = len(self.ph)
        self.row = min(self.ROW, 200 / max(n, 1))
        if not self.drag:
            c.configure(height=int(self.TOP + n * self.row + 20))
        W, C = max(c.winfo_width(), 600), t["cycle"]
        self.k = k = (W - self.X0 - 34) / C
        X, bot = lambda s: self.X0 + s * k, self.TOP + n * self.row
        for i, (s, d) in enumerate(t["stages"]):
            c.create_rectangle(X(s), 3, X(s + d), self.TOP - 3, fill=ON, outline="")
            c.create_text(X(s + d / 2), 12, text=("%d:  %d s" if d * k > 50 else "%d") % ((i + 1, d) if d * k > 50 else i + 1), fill=FG, font=(FONT, 9, "bold"))
        for s, d in t["inter"]:
            c.create_rectangle(X(s), 3, X(s + d), bot, fill="#2a2f38", outline="")
            if d * k > 14:
                c.create_text(X(s + d / 2), 12, text="%d" % d, fill=DIM, font=(FONT, 8))
        for i, p in enumerate(self.ph):
            y = self.TOP + i * self.row
            kind = self.ph[p]["type"]
            c.create_rectangle(2, y + 1, self.X0 - 6, y + self.row - 1, fill=ON if p == self.phase else TILE, outline="", tags="label:" + p)
            c.create_text(14, y + self.row / 2, text=p, fill=FG, font=(FONT, 10, "bold"), tags="label:" + p)
            c.create_text(36, y + self.row / 2, text={"veh": "\u25b2", "arrow": "\u2197", "ped": "walk"}[kind], fill=DIM, font=(FONT, 8), tags="label:" + p)
            c.create_line(X(0), y + self.row / 2, X(C), y + self.row / 2, fill="#8a3a30", width=3)
            low = self.net.minimum(self.jid, p, self.ph)
            for a, b in t["periods"][p]:
                short = b - a < min(low, C)
                for u, v in ((a, min(b, C)), (0, b - C)):
                    if v > u:
                        c.create_rectangle(X(u), y + 2, X(v), y + self.row - 2, fill=AMBER if short else GREEN, outline="")
                if (min(b, C) - a) * k > 70:
                    c.create_text(X(a) + 4, y + self.row / 2, anchor="w", text="%d" % a, fill="#0f2a16", font=(FONT, 8))
                    c.create_text(X(min(b, C)) - 4, y + self.row / 2, anchor="e", text="%d" % (b % C or C), fill="#0f2a16", font=(FONT, 8))
                if (min(b, C) - a) * k > 28:
                    c.create_text((X(a) + X(min(b, C))) / 2, y + self.row / 2, text="%d s" % (b - a), fill="#0f2a16", font=(FONT, 9, "bold"))
        self.intergreen_lines(c, X, bot)
        step = 10 if C * k / (C / 10) > 30 else 20
        for s in range(0, C + 1, step):
            c.create_line(X(s), bot, X(s), bot + 4, fill=DIM)
            c.create_text(X(s), bot + 11, text=str(s), fill=DIM, font=(FONT, 8))
        for i, (s, d) in enumerate(t["stages"]):              # the handles
            x = X(s + d)
            last = i == len(t["stages"]) - 1
            c.create_line(x, 2, x, bot, fill="#ffe100" if not last else "#ffffff", width=2)
            c.create_polygon(x - 6, 2, x + 6, 2, x, 12, fill="#ffe100" if not last else "#ffffff")

    def intergreen_lines(self, c, X, bot):
        """As in Mini Signals: from where a phase stops to when that lets another start. Blue sets the start; green has time to spare."""
        t, C = self.time, self.time["cycle"]
        Y = {p: self.TOP + (i + 0.5) * self.row for i, p in enumerate(self.ph)}
        ch, free = self.net.changes(self.jid, self.stream, t), self.lost_now()
        for (k, p), v in free.items():
            u = t["inter"][k][0] + G.late(self.plan, k).get(p, 0)
            c.create_rectangle(X(u), Y[p] - self.row / 2 + 3, X(u + v), Y[p] + self.row / 2 - 3, fill="#5a4a12", outline="#ffe100", dash=(3, 2))
        for sets in (False, True):
            for k, x in enumerate(ch):
                over = t["inter"][k][0]
                for a, b, u, v, s in x["links"]:
                    if s == sets:
                        for w in ((0, C) if u + over < 0 else (0,)):       # one that began in the cycle before is drawn at both ends
                            self.link(c, X(u + over + w), Y[a], X(v + over + w), Y[b], s, X(0), X(C))
        for k, x in enumerate(ch):
            over = t["inter"][k][0]
            for p, when, d in x["stops"] + x["starts"]:
                if d:
                    self.delay_arrow(c, X(over + when - d), X(over + when), Y[p] + self.row / 2 - 2)

    @staticmethod
    def link(c, x0, y0, x1, y1, sets, lo=None, hi=None):
        if lo is not None and x1 > x0:                                      # keep to the cycle
            at = lambda x: y0 + (y1 - y0) * (x - x0) / (x1 - x0)
            a, b = max(x0, lo), min(x1, hi)
            if a >= b:
                return
            x0, y0, x1, y1, cut0, cut1 = a, at(a), b, at(b), a > x0, b < x1
        else:
            cut0 = cut1 = False
        col = IG_SET if sets else IG_OTHER
        c.create_line(x0, y0, x1, y1, fill=col, width=2 if sets else 1, tags="ig")
        for x, y, cut in ((x0, y0, cut0), (x1, y1, cut1)):
            if not cut:
                c.create_oval(x - 3, y - 3, x + 3, y + 3, fill=col, outline="#15181d", tags="ig")

    @staticmethod
    def delay_arrow(c, x0, x1, y):
        c.create_line(x0, y, x1, y, fill="#ff4a40", width=2, dash=(2, 2), arrow="last", arrowshape=(6, 7, 3), tags="ig")

    def near(self, e):
        """The stage whose end is under the mouse."""
        if not self.net or not self.time or e.x < self.X0 - 4:
            return None
        ends = [(abs(self.X0 + (s + d) * self.k - e.x), i) for i, (s, d) in enumerate(self.time["stages"])]
        d, i = min(ends)
        return i if d <= 8 else None

    def over(self, e):
        self.bars.configure(cursor="sb_h_double_arrow" if self.near(e) is not None else "")

    def grab(self, e):
        i = self.near(e)
        if i is not None:
            g = list(self.plan["green"])
            self.drag = {"i": i, "x": e.x, "g": g, "now": g, "k": self.k, "low": self.net.least(self.jid, self.stream)}
            return
        for t in self.bars.gettags("current"):
            if t.startswith("label:"):
                self.phase = None if self.phase == t[6:] else t[6:]
                return self.show()

    def pull(self, e):
        """Where the mouse is now; places it passed while the last one was worked out are left out."""
        if self.drag:
            if self.pulled is None:
                self.top.after_idle(self.pull_to)
            self.pulled = e.x

    def pull_to(self):
        x, self.pulled, d = self.pulled, None, self.drag
        if not d or x is None:
            return
        i, g, low, by = d["i"], list(d["g"]), d["low"], int(round((x - d["x"]) / d["k"]))
        if i == len(g) - 1:                                   # the end of the last stage changes the cycle time
            g[i] = min(max(g[i] + by, low[i]), g[i] + max(0, 300 - self.net.alone(self.jid, self.stream, g)["cycle"]))
        else:
            by = min(max(by, min(low[i] - g[i], 0)), max(g[i + 1] - low[i + 1], 0))
            g[i], g[i + 1] = g[i] + by, g[i + 1] - by
        if g != d["now"]:
            d["now"] = g
            self.work(g)
            if self.chart and self.chart.alive():
                self.chart.draw()
            self.timing()
            self.summary()
            if self.tab == "lanes":
                self.lanes()

    def drop(self, _):
        self.pull_to()
        d, self.drag = self.drag, None
        if d and d["now"] != d["g"]:
            self.change(lambda p, net: p.update(green=d["now"]), "Timings changed")

    # -- results
    def lanes_canvas(self):
        c = self.table = tk.Canvas(self.body, bg=DARK, highlightthickness=1, highlightbackground="#4a515c")
        bar = tk.Scrollbar(self.body, command=c.yview)
        bar.pack(side="right", fill="y")
        c.pack(side="left", fill="both", expand=True)
        c.configure(yscrollcommand=bar.set)
        for b, d in (("<Button-4>", -1), ("<Button-5>", 1)):
            c.bind(b, lambda e, d=d: c.yview_scroll(d, "units"))
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(-1 if e.delta > 0 else 1, "units"))

    def lanes(self):
        c = self.table
        c.delete("all")
        W = max(self.boxes["body"].winfo_width() - 20, 600)
        rows = [(r, v) for r, v in self.res["lanes"].items() if self.net.lanes[r]["j"] == self.jid and v["cap"] is not None]
        rows.sort(key=lambda r: (self.net.lanes[r[0]]["arm"]["no"], self.net.m.lane(r[0])[2]))
        if not rows:
            return c.create_text(20, 20, anchor="w", text="Results show here once there are stages.", fill=DIM, font=(FONT, 10))
        cols = [("Lane", 8, "w"), ("Phase", 62, "w"), ("Flow", 146, "e"), ("Capacity", 214, "e"), ("Degree of saturation", 236, "w"), ("Queue, to the scale of the lane", 236 + (W - 330) * 0.38 + 16, "w"), ("Delay, s", W - 10, "e")]
        for s, x, a in cols:
            c.create_text(x, 12, text=s, anchor=a, fill=DIM, font=(FONT, 9))
        x1, bw = cols[4][1], (W - 330) * 0.38
        x2, qw = cols[5][1], W - 10 - 60 - 215 - cols[5][1]
        far = max([self.net.m.lane_len(r) for r, _ in rows] + [1])
        for i, (r, v) in enumerate(rows):
            y = 24 + i * 24
            l, tag = self.net.lanes[r]["l"], "lane:" + r
            c.create_rectangle(0, y, W + 8, y + 22, fill=ON if r == self.app.selection else TILE if i % 2 else DARK, outline="", tags=tag)
            m = y + 11
            text = lambda x, s, a="w", f=FG, b="normal": c.create_text(x, m, text=s, anchor=a, fill=f, font=(FONT, 9, b), tags=tag)
            text(8, self.net.m.label(r), b="bold")
            text(62, (l["ph"] + ("+" + l["ar"] if l["ar"] else "")) or "-")
            text(146, "%d" % v["q"], "e")
            text(214, "%d" % v["cap"], "e")
            c.create_rectangle(x1, y + 4, x1 + bw, y + 18, fill="#2a2f38", outline="", tags=tag)
            c.create_rectangle(x1, y + 4, x1 + bw * min(v["x"], 1.2) / 1.2, y + 18, fill=hexcol(G.colour(v["x"])), outline="", tags=tag)
            c.create_line(x1 + bw * 0.75, y + 2, x1 + bw * 0.75, y + 20, fill="#ffffff", width=2, tags=tag)
            text(x1 + 6, "-" if not v["q"] else "never clears" if v["x"] > 9 else "%.0f%%" % (100 * v["x"]), f="#101214" if v["x"] > 0.12 else FG, b="bold")
            size = self.net.m.lane_len(r)                      # the lane, and its queue, to the same scale
            c.create_rectangle(x2, y + 4, x2 + qw * size / far, y + 18, fill="#454d59", outline="", tags=tag)
            c.create_rectangle(x2, y + 7, x2 + qw * min(v["metres"] / far, 1), y + 15, fill=RED if v["over"] else AMBER if v["blocks"] else "#8fb7e8", outline="", tags=tag)
            text(x2 + qw + 10, "%.1f PCU, %.0f m%s" % (v["mmq"], v["metres"], ": past its end" if v["over"] else ": blocks flare" if v["blocks"] else ""),
                 f="#ff9a8a" if v["over"] else "#ffcf70" if v["blocks"] else FG)
            text(W - 10, "%.0f" % v["each"], "e")
            c.tag_bind(tag, "<ButtonRelease-1>", lambda e, r=r: (self.app.goto(r), self.show()))
        y = 30 + len(rows) * 24
        walk = self.res["junctions"][self.jid]["walk"]
        if walk:
            c.create_text(8, y + 12, anchor="w", text="Crossing", fill=DIM, font=(FONT, 9))
            c.create_text(214, y + 12, anchor="e", text="People an hour", fill=DIM, font=(FONT, 9))
            c.create_text(x1, y + 12, anchor="w", text="Average wait", fill=DIM, font=(FONT, 9))
            c.create_text(W - 10, y + 12, anchor="e", text="Total delay, person hours", fill=DIM, font=(FONT, 9))
            y += 24
            top = max([w["wait"] for w in walk.values()] + [60])
            for i, (p, w) in enumerate(sorted(walk.items(), key=lambda q: self.net.m.get(q[0])["no"])):
                x, tag = self.net.m.get(p), "ped:" + p
                c.create_rectangle(0, y, W + 8, y + 22, fill=ON if p == self.app.selection else TILE if i % 2 else DARK, outline="", tags=tag)
                for tx, s, an, b in ((8, "P%d" % x["no"], "w", "bold"), (62, x["ph"], "w", "normal"), (214, "%g" % w["q"] if w["q"] else "not given", "e", "normal"),
                                     (x1 + bw + 10, "%.0f s" % w["wait"], "w", "normal"), (W - 10, "%.2f" % (w["q"] * w["wait"] / G.HOUR), "e", "normal")):
                    c.create_text(tx, y + 11, anchor=an, text=s, fill=FG, font=(FONT, 9, b), tags=tag)
                c.create_rectangle(x1, y + 4, x1 + bw, y + 18, fill="#2a2f38", outline="", tags=tag)
                c.create_rectangle(x1, y + 4, x1 + bw * w["wait"] / top, y + 18, fill="#b9a0ec", outline="", tags=tag)
                c.tag_bind(tag, "<ButtonRelease-1>", lambda e, p=p: (self.app.goto(p), self.show()))
                y += 24
        c.configure(scrollregion=(0, 0, W, y + 6))

    # -- intergreens
    def intergreens(self):
        net, ps, seen = self.net, list(self.all), self.net.measured(self.jid)
        typed = self.base["ig"]
        if not ps:
            tk.Label(self.body, text="No phases yet.", bg=BG, fg=DIM).pack(pady=20)
            return
        H = max(self.boxes["body"].winfo_height(), 200)
        d = min(36, (H - 26) / (len(ps) + 1))
        c = tk.Canvas(self.body, width=d * (len(ps) + 1) + 24, height=H - 4, bg=BG, highlightthickness=0)
        c.pack(side="left", anchor="n", padx=(0, 10))
        c.create_text(d + 24 + len(ps) * d / 2, 7, text="starts", fill=DIM, font=(FONT, 8))
        c.create_text(7, d + 14 + len(ps) * d / 2, text="ends", fill=DIM, font=(FONT, 8), angle=90)
        together = {(a, b) for q in G.streams(self.base) for s in q["stages"] for a in s for b in s}
        for i, a in enumerate(ps):
            for x, y in (((i + 1.5) * d + 20, 14 + d / 2), (20 + d / 2, 14 + (i + 1.5) * d)):
                c.create_text(x, y, text=a, fill=FG, font=(FONT, 10, "bold"))
            for j, b in enumerate(ps):
                x, y, key = 20 + (j + 1) * d, 14 + (i + 1) * d, a + ">" + b
                v, tag = self.ig.get((a, b)), "ig:" + key
                fill = BG if a == b else ON if self.pair == (a, b) else "#7a2f28" if v is not None and (a, b) in together else \
                    "#7a6420" if v is None and (b, a) in self.ig else TILE
                c.create_rectangle(x + 1, y + 1, x + d - 1, y + d - 1, fill=fill, outline="", tags=tag)
                if a != b:
                    c.create_text(x + d / 2, y + d / 2, text="-" if v is None else "%d" % v, tags=tag,
                                  fill="#7fc4ff" if key in typed else FG if v is not None else DIM, font=(FONT, 11, "bold" if v is not None else "normal"))
                    c.tag_bind(tag, "<ButtonRelease-1>", lambda e, p=(a, b): self.pick_pair(p))
        if not self.pair or self.pair[0] not in ps or self.pair[1] not in ps:
            tk.Label(self.body, bg=BG, fg=DIM, font=(FONT, 9), justify="left", text="Click a number to see where the two phases meet.\n\nMeasured from the drawing, by Table 6-1 of the\nTraffic Signs Manual, chapter 6.\n\nBlue: typed in.  Yellow: none this way, but there is one back.\nRed: the two run together in a stage.").pack(side="left", anchor="n", pady=20)
            return
        a, b = self.pair
        w = 300
        k = tk.Canvas(self.body, width=w, height=H - 6, bg=DARK, highlightthickness=1, highlightbackground="#4a515c")
        k.pack(side="left", anchor="n", padx=(0, 10))
        P = plot(k, net, self.jid, w, H - 6)
        for p, col in ((a, "#f0821e"), (b, GREEN)):
            for q in self.all[p]["conns"]:
                movement(k, net, P, q, col, "x")
            for q in self.all[p]["peds"]:
                crossing(k, net, P, q, col, "x")
        m = seen.get((a, b))
        if m:
            x, y = P(m[1])
            k.create_oval(x - 7, y - 7, x + 7, y + 7, outline="#ffffff", width=3)
        f = tk.Frame(self.body, bg=BG)
        f.pack(side="left", anchor="n", fill="both", expand=True)
        tk.Label(f, bg=BG, fg=FG, font=(FONT, 10, "bold"), text="%s ends (orange), then %s starts (green)" % (a, b)).pack(anchor="w")
        tk.Label(f, bg=BG, fg=DIM, font=(FONT, 9), justify="left", wraplength=280, text="From the drawing: %d s\n%s" % (m[0], m[2]) if m else "Their paths do not meet on the drawing.").pack(anchor="w", pady=4)
        def put(v):
            jid = self.jid
            def fn(_, n):
                p = n.plan(jid)
                p["ig"].pop("%s>%s" % (a, b), None)
                if v is not None:
                    p["ig"]["%s>%s" % (a, b)] = v
                for s in G.streams(p):
                    if s["stages"]:
                        self.settle(s, n, jid)
            self.change(fn, "Intergreen %s to %s" % (a, b))
        self.app.stepper(f, "Intergreen", self.ig.get((a, b), 0), "s", 1, lambda v: put(int(v)), 0, 60, "%d").pack(anchor="w", pady=4)
        g = tk.Frame(f, bg=BG)
        g.pack(anchor="w")
        Tile(g, "measure", "Measured", "Use the value from the drawing", lambda: put(None), on="%s>%s" % (a, b) not in typed, w=66).pack(side="left", padx=1)
        Tile(g, "stop", "No conflict", "These two may run together", lambda: put(-1), on=typed.get("%s>%s" % (a, b)) == -1, w=66).pack(side="left", padx=1)

    def pick_pair(self, p):
        self.pair = None if p == self.pair else p
        self.show()

    # -- phase delays
    def late_canvas(self):
        f = tk.Frame(self.body, bg=BG)
        f.pack(side="right", fill="y", padx=(6, 0))
        self.hunter = Tile(f, "lost", "Lost time", "Look for green that costs nothing: phases that could run on after their stage without holding any other phase back",
                           self.find_lost, on=self.hunt, w=66, h=64)
        self.hunter.pack(pady=2)
        Tile(f, "lost_use", "Use all", "Give traffic phases all the lost time found, as phase delays. Walkers' greens, and any that could mislead "
             "drivers turning right, are left for you to decide", self.use_lost, w=66, h=64).pack(pady=2)
        c = self.lc = tk.Canvas(self.body, bg=DARK, highlightthickness=1, highlightbackground="#4a515c")
        c.pack(fill="both", expand=True)
        c.bind("<Configure>", lambda e: self.delays())
        c.bind("<Button-1>", self.late_grab)
        c.bind("<B1-Motion>", self.late_pull)
        c.bind("<ButtonRelease-1>", self.late_drop)

    def late_rows(self):
        """[(phase, whether it stops, when it stops or starts, its delay)] at the stage change shown."""
        x = self.net.changes(self.jid, self.stream, self.time)[self.gap]
        return [(p, True, v, d) for p, v, d in x["stops"]] + [(p, False, v, d) for p, v, d in x["starts"]]

    # -- lost time
    def lost_now(self):
        """The lost time to show, when it is being looked for."""
        if not self.hunt or not self.time or self.drag or self.tab != "late":
            return {}
        return self.net.lost(self.jid, self.stream, self.time)

    def care(self, k, p, v):
        """Why this lost time is not for Use all, in a few words, or nothing."""
        lanes = self.net.misled(self.jid, self.stream, k, p, v)
        return "right turn from %s may be misled" % ", ".join(lanes) if lanes else "walkers" if self.ph[p]["type"] == "ped" else ""

    def say_lost(self, start="Lost time: "):
        found = self.lost_now()
        if not found:
            return self.note.configure(fg="#ffe98a", text="No lost time here: every phase already runs on for as long as it can.")
        self.note.configure(fg="#ffe98a", text=start + ";  ".join("%s %d s after stage %d%s" % (
            p, v, k + 1, " (%s)" % w if w else "") for (k, p), v in sorted(found.items()) for w in [self.care(k, p, v)]))

    def find_lost(self):
        if not self.time:
            return
        self.hunt = not self.hunt
        self.hunter.show(on=self.hunt)
        if self.hunt:
            found = self.lost_now()
            if found and self.gap not in {k for k, _ in found}:
                self.gap = min(k for k, _ in found)
        self.timing()
        self.delays()
        self.summary()

    def use_lost(self):
        if not self.time:
            return
        self.hunt = True
        self.hunter.show(on=True)
        found = {q: v for q, v in self.lost_now().items() if not self.care(*q, v)}
        if not found:
            self.timing()
            self.delays()
            return self.say_lost("For you to decide, one at a time: ")
        def fn(s, net):
            for (k, p), v in found.items():
                G.set_late(s, k, p, G.late(s, k).get(p, 0) + v)
        self.change(fn, "Lost time used: " + ", ".join("%s %d s" % (p, v) for (_, p), v in sorted(found.items())))

    def delays(self):
        c = self.lc
        c.delete("all")
        n = len(self.plan["stages"])
        if not self.time or n < 2:
            return c.create_text(20, 20, anchor="w", text="Needs two stages or more.", fill=DIM, font=(FONT, 10))
        W, H = max(c.winfo_width(), 500), max(c.winfo_height(), 150)
        self.gap = min(self.gap, n - 1)
        h, free = min(34, (H - 12) / n), self.lost_now()
        for k in range(n):                                        # the stage changes, down the side
            y, tag, on = 6 + k * h, "gap:%d" % k, k == self.gap
            c.create_rectangle(6, y, 104, y + h - 3, fill=ON if on else TILE, outline="#4fd1d9" if on else TILE, tags=tag)
            c.create_text(26, y + h / 2 - 1, text=str(k + 1), fill=FG, font=(FONT, 11, "bold"), tags=tag)
            c.create_line(38, y + h / 2 - 1, 56, y + h / 2 - 1, fill=FG, width=2, arrow="last", tags=tag)
            c.create_text(68, y + h / 2 - 1, text=str((k + 1) % n + 1), fill=FG, font=(FONT, 11, "bold"), tags=tag)
            spare = sum(v for (g, _), v in free.items() if g == k)
            if spare:
                c.create_text(91, y + h / 2 - 1, text="%d s" % spare, fill="#ffe100", font=(FONT, 9, "bold"), tags=tag)
            elif G.late(self.plan, k):
                c.create_oval(86, y + h / 2 - 6, 96, y + h / 2 + 4, fill="#ff4a40", outline="", tags=tag)
        rows, il = self.late_rows(), self.time["inter"][self.gap][1]
        x0, x1 = 170, W - 190
        span = max(il + 4, 14) + 4
        if not self.drag:
            self.lk = (x1 - x0) / span
        X = lambda s: x0 + (s + 4) * self.lk
        r = min(24, (H - 52) / max(len(rows), 1))
        bot = 26 + r * len(rows)
        c.create_rectangle(X(0), 22, min(X(il), x1), bot, fill="#2a2f38", outline="")
        c.create_text(X(0), 12, text="stage %d ends" % (self.gap + 1), fill=DIM, font=(FONT, 8))
        if il:
            c.create_text(max(min(X(il), x1), X(0) + 90), 12, text="stage %d starts, %d s" % ((self.gap + 1) % n + 1, il), fill=DIM, font=(FONT, 8))
        for i, (p, stops, s, d) in enumerate(rows):
            y = 26 + i * r
            tag = "row:" + p
            c.create_text(126, y + r / 2, text=p, fill=FG, font=(FONT, 10, "bold"))
            c.create_text(150, y + r / 2, text="stops" if stops else "starts", fill=DIM, font=(FONT, 8))
            c.create_line(x0, y + r / 2, x1, y + r / 2, fill="#8a3a30", width=3)
            a, b = (x0, min(X(s), x1)) if stops else (min(X(s), x1), x1)
            c.create_rectangle(a, y + 3, b, y + r - 3, fill=GREEN, outline="", tags=tag)
            if d:                                                 # what the delay adds or takes away
                u, v = (X(0), X(s)) if stops else (X(s - d), X(s))
                c.create_rectangle(u, y + 3, min(v, x1), y + r - 3, fill="#8fdc9f" if stops else "#7a6420", outline="", tags=tag)
            e = b if stops else a
            c.create_rectangle(e - 3, y + 1, e + 3, y + r - 1, fill="#ffe100", outline="", tags=(tag, "edge"))
            for x, w, f in ((W - 172, "-", "less:"), (W - 66, "+", "more:")):
                c.create_rectangle(x, y + 2, x + 24, y + r - 2, fill=TILE, outline="", tags=f + p)
                c.create_text(x + 12, y + r / 2, text=w, fill=FG, font=(FONT, 12, "bold"), tags=f + p)
            v = free.get((self.gap, p))
            if v:                                                 # green it could have for nothing: click to use it
                c.create_rectangle(X(s) + 3, y + 3, min(X(s + v), x1), y + r - 3, fill="#5a4a12", outline="#ffe100", dash=(3, 2), tags="use:" + p)
                word = self.care(self.gap, p, v)
                if word:
                    i_ = c.create_text(min(X(s + v), x1) + 6, y + r / 2, anchor="w", text=word, fill="#ffe98a", font=(FONT, 8), tags="use:" + p)
                    u, w = c.bbox(i_)[0], c.bbox(i_)[2]
                    if w > x1:                                    # no room after the bar
                        c.move(i_, x1 - w, 0)
                        u, w = u + x1 - w, x1
                    c.tag_raise(i_, c.create_rectangle(u - 2, y + r / 2 - 3, w + 2, y + r / 2 + 3, fill=DARK if s + v >= il else "#2a2f38", outline=""))
            c.create_text(W - 107, y + r / 2, text="%d s lost" % v if v else "%d s late" % d if d else "no delay",
                          fill="#ffe100" if v else FG if d else DIM, font=(FONT, 9), tags="use:" + p if v else ())
        Y = {p: 26 + (i + 0.5) * r for i, (p, *_) in enumerate(rows)}
        links = self.net.changes(self.jid, self.stream, self.time)[self.gap]["links"]
        for a, b, u, v, sets in sorted(links, key=lambda q: q[4]):
            if a in Y and b in Y:
                self.link(c, X(u), Y[a], X(v), Y[b], sets, x0, x1)
        for p, _, s, d in rows:
            if d:
                self.delay_arrow(c, X(s - d), min(X(s), x1), Y[p] + r / 2 - 2)
        c.tag_raise("edge")
        c.tag_bind("edge", "<Enter>", lambda e: c.configure(cursor="sb_h_double_arrow"))
        c.tag_bind("edge", "<Leave>", lambda e: c.configure(cursor=""))
        for s in range(0, int(span) - 3, 2 if self.lk > 14 else 5):
            c.create_text(X(s), bot + 9, text=str(s), fill=DIM, font=(FONT, 8))
        if not rows:
            return c.create_text(x0, H - 9, anchor="w", fill=DIM, font=(FONT, 8), text="No phase stops or starts at this change.")
        if H - bot > 44:
            for x, sets, s in ((x0, True, "intergreen that sets the start"), (x0 + 210, False, "intergreen with time to spare")):
                self.link(c, x + 4, H - 25, x + 26, H - 25, sets)
                c.create_text(x + 34, H - 25, anchor="w", text=s, fill=DIM, font=(FONT, 8))
            self.delay_arrow(c, x0 + 414, x0 + 440, H - 25)
            c.create_text(x0 + 448, H - 25, anchor="w", text="phase delay", fill=DIM, font=(FONT, 8))
        c.create_text(x0, H - 9, anchor="w", fill=DIM, font=(FONT, 8), text="Click a dashed bar to use that lost time." if any(k == self.gap for k, _ in free) else
                      "Drag a yellow edge: a phase that stops can run on, and one that starts can wait longer.")

    def set_delay(self, p, v):
        jid, k = self.jid, self.gap
        def fn(s, net):
            G.set_late(s, k, p, v)
            self.settle(s, net, jid)
        self.change(fn, "Phase %s: %d s delay after stage %d" % (p, v, k + 1) if v else "Phase %s: no delay after stage %d" % (p, k + 1))

    def late_grab(self, e):
        c = self.lc
        for t in [t for i in reversed(c.find_overlapping(e.x - 4, e.y, e.x + 4, e.y)) for t in c.gettags(i)]:
            k, _, p = t.partition(":")
            if k == "gap":
                self.gap = int(p)
                return self.delays()
            now = {x: d for x, _, _, d in self.late_rows()} if k in ("less", "more", "row") else {}
            if k in ("less", "more") and p in now:
                v = max(0, now[p] + (1 if k == "more" else -1))
                return v != now[p] and self.set_delay(p, min(v, 60))
            if k == "use":
                now = {x: d for x, _, _, d in self.late_rows()}
                v = self.lost_now().get((self.gap, p))
                return v and self.set_delay(p, now[p] + v)
            if k == "row" and p in now:
                self.drag = {"late": p, "x": e.x, "was": now[p], "now": now[p]}
                return

    def late_pull(self, e):
        d = self.drag
        if d and "late" in d:
            v = min(max(d["was"] + int(round((e.x - d["x"]) / self.lk)), 0), 60)
            if v != d["now"]:
                d["now"] = v
                G.set_late(self.plan, self.gap, d["late"], v)      # on this window's copy, until it is let go
                self.work()
                self.timing()
                self.summary()
                self.delays()

    def late_drop(self, _):
        d, self.drag = self.drag, None
        if d and d["now"] != d["was"]:
            self.set_delay(d["late"], d["now"])

    # -- stage streams
    def streams(self):
        c = tk.Frame(self.body, bg=BG)
        c.pack(side="left", anchor="n", fill="y", pady=4)
        ss, ps, jid = G.streams(self.base), list(self.all), self.jid
        d = min(26, 420 / max(len(ps), 1))
        for i, s in enumerate(ss):
            r = tk.Frame(c, bg=BG)
            r.pack(anchor="w", pady=2)
            Tile(r, None, "", "Show this stream's stages and timings", lambda i=i: self.pick_stream(i),
                 lambda k, w, h, i=i: k.create_text(w / 2, h / 2, text="Stream %d" % (i + 1), fill=FG, font=(FONT, 9, "bold")), 72, 30, on=i == self.stream).pack(side="left", padx=(0, 6))
            k = tk.Canvas(r, width=d * len(ps) + 4, height=32, bg=BG, highlightthickness=0)
            k.pack(side="left")
            for n, p in enumerate(ps):
                on, tag = G.stream_of(self.base, p) == i, "p:" + p
                k.create_oval(n * d + 2, 4, n * d + d - 1, 3 + d, fill=GREEN if on else TILE, outline=GREEN if on else GREY, tags=tag)
                k.create_text(n * d + d / 2 + 1, 3 + d / 2, text=p, fill="#101214" if on else FG, font=(FONT, 9, "bold"), tags=tag)
                if not on:
                    k.tag_bind(tag, "<ButtonRelease-1>", lambda e, p=p, i=i: self.controller(lambda q: G.move_phase(q, p, i), "Phase %s is in stream %d, with a stage of its own" % (p, i + 1)))
            if i:
                def half(i=i):
                    def fn(q):
                        s = q["more"][i - 1]
                        s["twice"] = not s.get("twice")
                    self.controller(fn, "Cycles of stream %d" % (i + 1))
                Tile(r, None, "", "Run this stream twice in each cycle of the junction, or once", half,
                     lambda k, w, h, s=s: k.create_text(w / 2, h / 2, text="twice a cycle" if s.get("twice") else "once a cycle", fill=FG, font=(FONT, 8)), 86, 28, on=bool(s.get("twice"))).pack(side="left", padx=4)
                self.app.stepper(r, "Starts after stream 1", s.get("off", 0), "s", 1, lambda v, i=i: self.controller(
                    lambda q: q["more"][i - 1].update(off=int(v)), "Stream %d starts %d s after stream 1" % (i + 1, v)), 0, 300, "%d").pack(side="left", padx=4)
                Tile(r, None, "", "Take this stream away: its phases go back to stream 1", lambda i=i: (setattr(self, "stream", 0), self.controller(lambda q: G.drop_stream(q, i), "Stream %d taken away" % (i + 1))),
                     lambda k, w, h: (k.create_line(9, 9, w - 9, h - 9, fill="#ff9a8a", width=3), k.create_line(9, h - 9, w - 9, 9, fill="#ff9a8a", width=3)), 28, 28).pack(side="left", padx=4)
        if len(ss) < 6:
            Tile(c, None, "", "Another set of stages, run beside the others", lambda: self.controller(G.add_stream, "Stream added. Click the phases that belong to it."),
                 lambda k, w, h: k.create_text(w / 2, h / 2, text="+  Add a stream", fill=FG, font=(FONT, 9, "bold")), 110, 28).pack(anchor="w", pady=6)
        tk.Label(self.body, bg=BG, fg=DIM, font=(FONT, 9), justify="left", wraplength=230, text="Click a letter to move that phase to a stream. It gets a stage of its own there.\n\n"
                 "Streams run side by side in the same cycle time. Phases that conflict must share a stream: nothing keeps two streams apart.").pack(side="left", anchor="n", padx=14, pady=8)

    def controller(self, fn, say):
        """A change to the streams themselves, for every period."""
        jid = self.jid
        def go(m):
            net = G.Net(m)
            fn(net.plan(jid))
            m.lead = jid
            for i, s in enumerate(G.streams(net.plan(jid))):
                if s["stages"]:
                    self.settle(s, net, jid)
            net.fit(jid)
            m.touch(jid, False)
        self.app.edit(go, say)

    # -- cycle time graph
    def graph_canvas(self):
        c = self.gc = tk.Canvas(self.body, bg=DARK, highlightthickness=1, highlightbackground="#4a515c", cursor="hand2")
        c.pack(fill="both", expand=True)
        c.bind("<Configure>", lambda e: self.plot_curve())
        c.bind("<ButtonRelease-1>", lambda e: self.curve and self.cycle(min(self.curve, key=lambda p: abs(self.gx(p[0]) - e.x))[0], True))

    def graph(self):
        c = self.gc
        if not self.full or not self.res["junctions"][self.jid]["worst"]:
            c.delete("all")
            self.curve, self.curve_run, self.todo = [], None, []
            return c.create_text(20, 20, anchor="w", text="Needs stages and traffic flows.", fill=DIM, font=(FONT, 10))
        if not self.curve and not self.curve_run:
            low = self.net.shortest(self.jid)
            xs = list(range(low, max(low + 40, 121), 4))
            self.todo = xs[::4] + [x for i, x in enumerate(xs) if i % 4]      # its shape first, then the rest of it
            run = self.curve_run = object()
            threading.Thread(target=self.search, args=(run, self.app.view, self.jid, list(self.todo)), daemon=True).start()
        self.plot_curve()

    def search(self, run, m, jid, todo):
        """Beside the window: the best timings at each cycle time, until the model changes or the window closes."""
        for x, _, top in search.best_at(m, jid, todo, stop=lambda: self.curve_run is not run):
            self.app.post(self.found, run, x, top)

    def found(self, run, x, top):
        if self.curve_run is not run or not self.alive():
            return
        self.todo.remove(x)
        self.curve = sorted(self.curve + [(x, (G.PRACTICAL / top[1] - 1) * 100, top[2])])
        if self.tab == "graph":
            self.plot_curve()

    def plot_curve(self):
        c = self.gc
        if not self.curve and not self.curve_run:
            return
        c.delete("all")
        if not self.curve:
            return c.create_text(20, 20, anchor="w", text="Working out the best timings at each cycle time...", fill=DIM, font=(FONT, 10))
        W, H = max(c.winfo_width(), 300), max(c.winfo_height(), 120)
        xs = [p[0] for p in self.curve]
        lo, hi = xs[0], max(xs[-1], xs[0] + 40, 120)
        self.gx = lambda s: 60 + (s - lo) / (hi - lo) * (W - 90)
        h = (H - 34) / 2
        for n, (i, name, col, f) in enumerate(((1, "Spare capacity (PRC), %", "#4fd1d9", "%+.0f"), (2, "Total delay, with walkers" if self.base["walk"] and self.walks() else "Total delay, pcuHr", "#ffb86b", "%.1f"))):
            v = [p[i] for p in self.curve]
            a, b = min(v), max(v)
            b, y0 = max(b, a + 1e-3), 8 + n * h
            Y = lambda q: y0 + 20 + (1 - (q - a) / (b - a)) * (h - 32)
            c.create_text(60, y0 + 6, anchor="w", text=name, fill=FG, font=(FONT, 9))
            for q in (a, b):
                c.create_line(60, Y(q), W - 30, Y(q), fill="#2f353e")
                c.create_text(54, Y(q), anchor="e", text=f % q, fill=DIM, font=(FONT, 8))
            if i == 1 and a < 0 < b:
                c.create_line(60, Y(0), W - 30, Y(0), fill="#e5503c", dash=(4, 3))
            if len(v) > 1:
                c.create_line(*[z for p in self.curve for z in (self.gx(p[0]), Y(p[i]))], fill=col, width=2)
            best = (max if i == 1 else min)(self.curve, key=lambda p: p[i])
            c.create_oval(self.gx(best[0]) - 4, Y(best[i]) - 4, self.gx(best[0]) + 4, Y(best[i]) + 4, fill=col, outline="#ffffff")
            right = self.gx(best[0]) > W - 130
            c.create_text(self.gx(best[0]) + (-8 if right else 8), Y(best[i]) + (9 if i == 1 else -9), anchor="e" if right else "w", text="%s at %d s" % (f % best[i], best[0]), fill=FG, font=(FONT, 8))
        for s in range((lo + 9) // 10 * 10, hi + 1, 10):
            c.create_text(self.gx(s), H - 12, text=str(s), fill=DIM, font=(FONT, 8))
        C = self.full["cycle"]
        if lo <= C <= hi:
            c.create_line(self.gx(C), 8, self.gx(C), H - 20, fill="#ffe100", dash=(3, 3))
        near = {x["cycle"] for i, x in self.res["junctions"].items() if x["time"] and i != self.jid}
        if near:
            c.create_text(W - 30, 26, anchor="e", fill=DIM, font=(FONT, 8), text="Linked with the junction beside it only at %s s; elsewhere its traffic is taken as steady" %
                          " or ".join(map(str, sorted(near))))
        c.create_text(W - 30, 14, anchor="e", fill=DIM, font=(FONT, 8), text="working..." if self.todo else "Click a cycle time to use it, with its best timings")
