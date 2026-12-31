"""The flows window: traffic from each zone to each other one, and growth for a future year.

A change goes through the palette's own edit(), so it is stored in the drawing and is one step for CADCraft's undo.
"""
import tkinter as tk

import flows as F
import model as M
import signals as G
from __main__ import BAR, BG, DIM, FG, FONT, ON, TILE, Tile, paint_shapes, replace

DARK, AMBER, RED = "#15181d", "#ffb000", "#e5503c"


class Flows:
    def __init__(self, app):
        self.app, self.pair, self.key, self.cells, self.frame, self.drawn = app, None, None, {}, None, None
        t = self.top = tk.Toplevel(app.root, bg=BG)
        t.title("Flows between zones")
        t.geometry("1000x640+40+40")
        t.minsize(820, 480)
        t.attributes("-topmost", True)
        self.bar = tk.Frame(t, bg=BAR, height=98)
        self.bar.pack_propagate(False)
        self.bar.pack(fill="x")
        self.note = tk.Label(t, bg=BG, fg="#ffe98a", font=(FONT, 9), anchor="w", justify="left", height=2, wraplength=940)
        self.note.pack(fill="x", padx=10, pady=(4, 0))
        self.side = tk.Canvas(t, bg=DARK, width=360, highlightthickness=1, highlightbackground="#4a515c")
        self.side.pack(side="right", fill="both", expand=True, padx=8, pady=8)
        self.side.bind("<Configure>", lambda e: self.picture())
        self.box = tk.Frame(t, bg=BG)
        self.box.pack(side="left", fill="y", padx=(8, 0), pady=8)
        self.fresh()

    def alive(self): return bool(self.top.winfo_exists())

    # -- keeping up with the drawing
    def fresh(self):
        self.m = m = self.app.view
        self.zones, self.name = m.kind("zone"), G.period(m)
        self.od, self.ways, self.sums = F.table(m), F.routes(m), F.ends(m)
        ids = [z["id"] for z in self.zones]
        if self.pair and not set(self.pair) <= set(ids):
            self.pair = None
        key = (self.name, tuple((z["id"], z["letter"], z["in"], z["out"]) for z in self.zones), len(m.kind("arm")) > 0)
        if key != self.key:
            self.key = key
            self.toolbar()
            old, self.frame = self.frame, tk.Frame(self.box, bg=BG)
            self.table()
            replace(old, self.frame, fill="both", expand=True)
            old and old.destroy()
        for k, s in self.steps.items():
            s.show(G.growth(m, k))
        self.fill()
        self.drawn = None
        self.picture()

    def toolbar(self):
        for w in self.bar.winfo_children():
            w.destroy()
        def cell(title):
            f = tk.Frame(self.bar, bg=BAR)
            f.pack(side="left", padx=(8, 6), pady=2)
            tk.Label(f, text=title, bg=BAR, fg=DIM, font=(FONT, 8)).pack(anchor="w")
            g = tk.Frame(f, bg=BAR)
            g.pack()
            return g
        g = cell("Period")
        for k, n in G.PERIODS:
            Tile(g, k, n, "Its own flows, stages and timings", lambda k=k: self.app.press(k), on=k == self.name, w=50).pack(side="left", padx=1)
        g = cell("Table")
        Tile(g, "zone", "Add zones", "Put a zone at the end of every arm that has none", self.add_zones, w=62).pack(side="left", padx=1)
        Tile(g, "flow", "From turns", "Fill the table for every period from the flows already on the connectors", self.from_turns, w=62).pack(side="left", padx=1)
        Tile(g, "connect", "To turns", "Put the table on the connectors again, over any flows typed on them since", self.to_turns, w=62).pack(side="left", padx=1)
        f = tk.Frame(self.bar, bg=BAR)
        f.pack(side="left", padx=8, pady=2, anchor="n")
        tk.Label(f, text="Growth: traffic is multiplied by this. The flows you type are kept as they are.", bg=BAR, fg=DIM, font=(FONT, 8)).pack(anchor="w")
        g = tk.Frame(f, bg=BAR)
        g.pack(anchor="w", pady=4)
        self.steps = {}
        for k, n in G.PERIODS:
            tk.Label(g, image=self.app.small(k), bg=ON if k == self.name else BAR).pack(side="left", padx=(0, 3))
            self.steps[k] = s = self.app.stepper(g, n, G.growth(self.app.view, k), "", 0.01, lambda v, k=k, n=n: self.app.edit(
                lambda m: self.grow(m, k, v), "%s growth: x %g" % (n, v)), 0.1, 5, "%.3f")
            s.pack(side="left", padx=(0, 10))

    @staticmethod
    def grow(m, k, v):
        if not m.kind("junc"):
            raise ValueError("Draw some arms first.")
        G.set_growth(m, k, round(v, 4))

    # -- the table
    def table(self):
        self.cells, self.tots = {}, {}
        n = len(self.zones)
        if n < 2:
            tk.Label(self.frame, bg=BG, fg=DIM, font=(FONT, 10), justify="left", text="The table needs a zone at the end of each arm.\nPress Add zones." if self.key[2] else
                     "Draw some arms first.").pack(pady=60)
            return
        f = tk.Frame(self.frame, bg=BG)
        f.pack(anchor="nw")
        def lab(s, r, c, **kw):
            x = tk.Label(f, text=s, bg=BG, **{"fg": FG, "font": (FONT, 10, "bold"), **kw})
            x.grid(row=r, column=c, padx=2, pady=2)
            return x
        small = {"font": (FONT, 8), "fg": DIM}
        lab("from  \\  to", 0, 0, **small)
        for i, z in enumerate(self.zones):
            lab(z["letter"], 0, i + 1)
            a = self.m.get(z["in"]) or self.m.get(z["out"])
            lab("%s  %s" % (z["letter"], (a["name"] or "Arm %d" % a["no"])[:14] if a else ""), i + 1, 0, anchor="w").grid(sticky="w")
        lab("Total", 0, n + 1, **small)
        lab("Total", n + 1, 0, **small)
        w = 7 if n <= 6 else 5
        for i, a in enumerate(self.zones):
            for j, b in enumerate(self.zones):
                k = a["id"], b["id"]
                if not self.ways.get(k) and a is b:
                    lab("-", i + 1, j + 1, fg=DIM)
                    continue
                var = tk.StringVar()
                e = tk.Entry(f, textvariable=var, width=w, bg=TILE, fg=FG, insertbackground=FG, relief="flat", justify="center", font=(FONT, 11),
                             highlightthickness=2, highlightbackground=BG, highlightcolor="#4fd1d9")
                e.grid(row=i + 1, column=j + 1, padx=1, pady=1, ipady=5)
                e.bind("<FocusIn>", lambda _, k=k, e=e: (self.choose(k), e.select_range(0, "end")))
                e.bind("<Return>", lambda _, k=k, e=e: (self.typed(k), e.tk_focusNext().focus_set()))
                e.bind("<FocusOut>", lambda _, k=k: self.typed(k))
                self.cells[k] = e, var
        for i, z in enumerate(self.zones):
            self.tots["in", z["id"]] = lab("", i + 1, n + 1, font=(FONT, 10))
            self.tots["out", z["id"]] = lab("", n + 1, i + 1, font=(FONT, 10))
        self.tots["all"] = lab("", n + 1, n + 1)
        tk.Label(self.frame, bg=BG, fg=DIM, font=(FONT, 8), justify="left", wraplength=560,
                 text="PCU an hour, before growth. Red: no connectors lead there. Amber totals: the connectors carry something else, shown beside.").pack(anchor="w", pady=8)

    def fill(self):
        """Show the drawing's figures, leaving alone the one being typed."""
        if not self.cells:
            return self.note.configure(text="")
        lost = []
        for k, (e, var) in self.cells.items():
            v, way = self.od.get(k, 0), bool(self.ways.get(k))
            if not (e.focus_get() is e and getattr(e, "old", None) != var.get()):
                var.set("%g" % v if v else "")
                e.old = var.get()
            e.configure(bg=ON if k == self.pair else "#7a2f28" if v and not way else TILE if way else "#262b33")
            if v and not way:
                lost.append(k)
        for i, z in enumerate(self.zones):
            for n, s, has in (("in", sum(v for k, v in self.od.items() if k[0] == z["id"]), self.sums[z["id"]][0]),
                              ("out", sum(v for k, v in self.od.items() if k[1] == z["id"]), self.sums[z["id"]][1])):
                off = self.od and abs(s - has) > 0.5
                self.tots[n, z["id"]].configure(text="%g%s" % (s, " (%g)" % has if off else ""), fg=AMBER if off else FG)
        self.tots["all"].configure(text="%g" % sum(self.od.values()))
        letter = {z["id"]: z["letter"] for z in self.zones}
        turns = any(c["flow"] for c in self.m.kind("conn"))
        self.note.configure(fg="#ffb0a0" if lost else "#ffe98a" if not self.od else DIM, text=
            "No way through from %s: join the lanes with Connect, then press To turns." % ", ".join("%s to %s" % (letter[a], letter[b]) for a, b in lost) if lost else
            ("The connectors have flows already. Press From turns to bring them into the table." if turns else "Type how much traffic goes from each zone to each other one.") if not self.od else
            "Each figure goes straight onto the connectors. Where there is a choice of lanes, the stop lines are filled evenly.")

    def typed(self, k):
        e, var = self.cells[k]
        if not e.winfo_exists() or var.get() == getattr(e, "old", ""):
            return
        try:
            v = float(var.get().replace(",", "").replace(" ", "") or 0)
            if not 0 <= v < 1e5:
                raise ValueError
        except ValueError:
            self.app.message("\"%s\" is not a flow, so it was not used." % var.get(), True)
            return var.set(e.old)
        e.old = var.get()
        name = self.name
        def fn(m):
            F.put(m, *k, v, name)
            F.apply(m, name)
        self.app.edit(fn, "%s to %s: %g PCU an hour" % (self.m.label(k[0]), self.m.label(k[1]), v))

    def choose(self, k):
        self.pair = k
        self.fill()
        self.picture()

    def add_zones(self):
        def fn(m):
            if not F.add_zones(m):
                raise ValueError("Every arm has a zone already.")
        self.app.edit(fn, "Zones added")

    def from_turns(self): self.app.edit(F.from_turns, "Table filled from the connectors")

    def to_turns(self):
        def fn(m):
            if not F.table(m):
                raise ValueError("The table for this period is empty.")
            F.apply(m)
        self.app.edit(fn, "Flows put on the connectors")

    # -- the picture: the way the chosen traffic goes
    @staticmethod
    def route(m, conns):
        """One line for the whole of a route: the lane in, then each connector and the lane after it, to the far end of the exit."""
        ks = [m.get(i) for i in conns]
        way = m.lane_way(ks[0]["a"])
        for k, after in zip(ks, [n["a"] for n in ks[1:]] + [ks[-1]["b"]]):       # it may move over into a short lane
            way = way + m.path(k)[0] + m.lane_way(after)
        return M.clean(way)

    def picture(self):
        c, m = self.side, self.app.view
        c.delete("all")
        if not m.kind("arm") or c.winfo_width() < 10:
            return
        if self.drawn is None:
            self.drawn = [x for i in sorted(m.items, key=lambda i: "PAZJC".find(i[0])) if m.get(i)["k"] == "arm" for x in m.shapes(i) if x["t"] != "text"]
        far = 45 * m.S if len(m.kind("junc")) < 2 else 1e9      # one junction fills the picture; linked ones are shown with their arms whole
        ends = [M.at(M.clean(a["pts"]), min(M.length(a["pts"]), far))[0] for a in m.kind("arm")]
        ends += [tuple(a["pts"][0]) for a in m.kind("arm")]
        pad = 8 * m.S
        box = [(min(p[0] for p in ends) - pad, min(p[1] for p in ends) - pad), (max(p[0] for p in ends) + pad, max(p[1] for p in ends) + pad)]
        un = paint_shapes(c, self.drawn, box)
        (x0, y0), (x1, y1) = un(0, 0), un(100, 100)
        P = lambda p: ((p[0] - x0) * 100 / (x1 - x0), (p[1] - y0) * 100 / (y1 - y0))
        on = {i for r in self.ways.get(self.pair, ()) for i in r}
        for i in m.kind("conn"):
            if i["id"] not in on:
                c.create_line(*[v for p in m.path(i)[0] for v in P(p)], fill="#59616d")
        ways = [self.route(m, r) for r in self.ways.get(self.pair, ())]
        for w, col in ((7, DARK), (4, "#4fd1d9")):               # from where it comes in to where it leaves, lanes and all
            for way in ways:
                c.create_line(*[v for p in way for v in P(p)], fill=col, width=w, arrow="last" if w == 4 else "none", arrowshape=(14, 16, 7), joinstyle="round")
        for i in on:
            x, y = P(M.at(m.path(m.get(i))[0], 0.45 * M.length(m.path(m.get(i))[0]))[0])
            t = c.create_text(x, y, text="%g" % m.get(i)["flow"], fill="#101214", font=(FONT, 9, "bold"))
            c.create_rectangle(*c.bbox(t), fill="#ffe98a", outline="")
            c.tag_raise(t)
        for z in m.kind("zone"):
            a = m.get(z["in"]) or m.get(z["out"])
            if a:
                x, y = P(M.at(M.clean(a["pts"]), min(M.length(a["pts"]), 38 * m.S))[0])
                hot = self.pair and z["id"] in self.pair
                c.create_polygon(x, y - 13, x + 14, y + 10, x - 14, y + 10, fill="#ffe98a" if hot else "#ffffff", outline="#785ac8", width=2)
                c.create_text(x, y + 3, text=z["letter"], fill="#101214", font=(FONT, 9, "bold"))
        c.create_text(8, 12, anchor="w", fill=DIM, font=(FONT, 9), text="Click a figure to see the way it goes" if not self.pair else
                      "Connector flows on the way from %s to %s" % tuple(m.get(k)["letter"] for k in self.pair))
