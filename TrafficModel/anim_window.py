"""The Animate window: plays the traffic worked out by sim.py over a plan of the junction, and saves it as a video.
It draws nothing in CADCraft; its settings are kept with the junction, as "anim"."""
import bisect
import math
import os
import threading
import time
import tkinter as tk

import backdrop
import drive
import filebox
import signals as G
import scene as V
import sim
import video
from __main__ import BAR, BG, DIM, FG, FONT, PERIODS, TILE, Tile, Tip, show_file

NOTE = "An illustration: traffic arrives at random, so queues and delays differ from the report's. Use the report's figures."


class Animate:
    def __init__(self, app, jid=None):
        self.app, self.jid = app, jid
        self.js, self.only = [], None                         # the linked junctions being played; the one looked at, or None for all
        self.minutes, self.speed, self.playing, self.t = 15, 5, True, 0.0
        self.got = self.run = self.key = None                 # what is being played; the search for it; what it was made from
        self.zoom, self.pan, self.hold, self.last = 1.0, (0.0, 0.0), None, None
        self.pool, self.lamps, self.walks, self.loops = [], {}, [], []
        t = self.top = tk.Toplevel(app.root, bg=BG)
        t.title("Animate")
        t.geometry("1180x880+30+20")
        t.minsize(1070, 640)
        t.attributes("-topmost", True)
        self.bar = tk.Frame(t, bg=BAR, height=78)
        self.bar.pack_propagate(False)
        self.bar.pack(fill="x")
        self.sets = tk.Frame(t, bg=BG)
        self.sets.pack(fill="x", padx=8, pady=(4, 0))
        self.steppers, self.film, self.saving, self.driving = {}, None, None, False
        self.under, self.under_for, self.list = [], None, None        # the drawing's layers behind it; what they were read for; the list of them
        self.note = tk.Label(t, bg=BG, fg=DIM, font=(FONT, 9), anchor="w", justify="left", text=NOTE)
        self.note.pack(fill="x", side="bottom", padx=10, pady=(0, 6))
        self.line = tk.Canvas(t, bg="#15181d", height=66, highlightthickness=1, highlightbackground="#4a515c", cursor="sb_h_double_arrow")
        self.line.pack(fill="x", side="bottom", padx=8, pady=6)
        self.side = tk.Canvas(t, bg=BG, width=262, highlightthickness=0)
        self.side.pack(side="right", fill="y", padx=(0, 8), pady=(6, 0))
        self.c = tk.Canvas(t, bg=V.GRASS, highlightthickness=1, highlightbackground="#4a515c")
        self.c.pack(fill="both", expand=True, padx=8, pady=(6, 0))
        for w, e, fn in ((self.line, "<Button-1>", self.seek), (self.line, "<B1-Motion>", self.seek), (self.line, "<Configure>", lambda e: self.time_line()),
                         (self.side, "<Configure>", lambda e: self.table()), (self.c, "<Configure>", lambda e: self.plan()),
                         (self.c, "<Button-1>", self.grab), (self.c, "<B1-Motion>", self.drag), (self.c, "<Double-Button-1>", lambda e: self.look(None)),
                         (self.c, "<MouseWheel>", lambda e: self.look(e, 1.2 if e.delta > 0 else 1 / 1.2)),
                         (self.c, "<Button-4>", lambda e: self.look(e, 1.2)), (self.c, "<Button-5>", lambda e: self.look(e, 1 / 1.2)),
                         (t, "<space>", lambda e: isinstance(e.widget, Tile) or self.play())):
            w.bind(e, fn)
        t.bind("<Destroy>", lambda e: e.widget is t and (setattr(self, "run", None), setattr(self, "saving", None)))
        self.toolbar()
        self.fresh()
        self.tick()

    def alive(self): return bool(self.top.winfo_exists())

    def raise_(self, jid):
        if jid and jid not in self.js:
            self.jid, self.only = jid, None
        self.top.deiconify()
        self.top.lift()
        self.fresh()

    # -- the buttons
    def toolbar(self):
        for w in self.bar.winfo_children():
            w.destroy()
        def add(tile): tile.pack(side="left", padx=2, pady=4)
        def gap(): tk.Frame(self.bar, bg="#4a515c", width=1).pack(side="left", fill="y", padx=6, pady=8)
        def words(s, small):
            def paint(c, w, h):
                c.create_text(w / 2, h / 2 - 6, text=s, fill=FG, font=(FONT, 15, "bold"))
                c.create_text(w / 2, h / 2 + 14, text=small, fill=DIM, font=(FONT, 8))
            return paint
        self.go = Tile(self.bar, "pause" if self.playing else "play", "Pause" if self.playing else "Play", "Play or pause (Space)", self.play, on=self.playing)
        add(self.go)
        add(Tile(self.bar, "restart", "Restart", "Back to the beginning", lambda: self.jump(0.0)))
        gap()
        self.speeds = {}
        for s in (1, 2, 5, 10, 20):
            self.speeds[s] = Tile(self.bar, None, "", "%d second%s of traffic each second" % (s, "" if s == 1 else "s"), lambda s=s: self.set_speed(s),
                                  paint=words("%dx" % s, "speed"), w=50, on=s == self.speed)
            add(self.speeds[s])
        gap()
        self.lengths = {}
        for n in (5, 15, 60):
            self.lengths[n] = Tile(self.bar, None, "", "Show %d minutes of traffic, at the hourly flows" % n, lambda n=n: self.set_length(n),
                                   paint=words(str(n), "minutes"), w=54, on=n == self.minutes)
            add(self.lengths[n])
        gap()
        add(Tile(self.bar, "fit", "Fit", "See the whole junction again. Turn the wheel to zoom and drag to move.", lambda: self.look(None)))
        add(Tile(self.bar, "layers", "Layers", "Show layers of your drawing with it, such as kerbs or lining", self.layers))
        add(Tile(self.bar, "film", "Video", "Save the animation as an MP4 video, as it is seen in this window", self.film_strip))
        add(Tile(self.bar, "control", "Control", "Fixed times, or signals that respond to detectors, and which is better here", lambda: self.app.open_control((self.seen() or [self.jid])[0])))
        add(Tile(self.bar, "drive", "Drive", "Drive through it in 3D, from the driver's eye. It is saved as one web page that you can send to anyone.", self.drive))
        js = self.app.view.kind("junc")
        if len(js) > 1:
            gap()
            if len(self.js) > 1:
                add(Tile(self.bar, None, "", "See all the linked junctions", lambda: self.set_junction(None), paint=words("All", "linked"), w=54, on=self.only is None))
            for j in js:
                add(Tile(self.bar, None, "", j.get("name") or "Junction %d" % j["no"], lambda j=j: self.set_junction(j["id"]),
                         paint=words("J%d" % j["no"], "junction"), w=54, on=j["id"] == (self.only or (self.js[0] if len(self.js) == 1 else None))))
        self.shown = [j["id"] for j in js], list(self.js)
        need = 12 + sum(w.winfo_reqwidth() + (12 if w.winfo_class() == "Frame" else 4) for w in self.bar.winfo_children())      # room for every button
        need = min(max(need, 1070), self.top.winfo_screenwidth() - 20)
        self.top.minsize(need, 640)

    def play(self):
        if self.got and self.t >= self.got["T"]:
            self.t = 0.0
        self.playing = not self.playing
        self.go.name = "Pause" if self.playing else "Play"
        self.go.show(on=self.playing, icon="pause" if self.playing else "play")

    def set_speed(self, s):
        self.speed = s
        for k, w in self.speeds.items():
            w.show(on=k == s)

    def set_length(self, n):
        self.minutes = n
        for k, w in self.lengths.items():
            w.show(on=k == n)
        self.fresh()

    def set_junction(self, jid):
        """Look at one junction, or with None at all those linked to it."""
        self.only, self.zoom, self.pan = jid, 1.0, (0.0, 0.0)
        if jid and jid not in self.js:
            self.jid = jid
            self.fresh()
        self.toolbar()
        if self.key:
            self.top.title("Animate - " + self.name())
            self.settings()
            self.count()
            self.plan()

    def seen(self): return [self.only] if self.only in self.js else self.js

    def name(self):
        """What is being looked at, for the title and videos."""
        m = self.net.m
        ns = [m.get(j).get("name") or "Junction %d" % m.get(j)["no"] for j in self.seen()]
        return "%s, %s" % (" and ".join(ns) if len(ns) < 3 else "%s and %d more" % (ns[0], len(ns) - 1), PERIODS[G.period(m)])

    def count(self):
        """Vehicles queuing at each second, on the lanes being looked at."""
        if self.got:
            self.total = [sum(q) for q in zip(*(self.got["queues"][x] for j in self.seen() for x in self.got["J"][j]["lanes"]))] or [0] * (self.got["T"] + 1)

    # -- the traffic's settings, kept with the junction
    def settings(self):
        """The row of numbers under the buttons, built again only when the crossing stages change."""
        m = self.app.view
        walks = {}
        for j in self.seen():
            if m.get(j).get("anim", {}).get("ctrl", "fixed") != "fixed":
                continue                                         # there the walkers' stage runs when they ask for it
            for _, k, w, mixed in sim.crossings_in(self.net, j):
                walks.setdefault((j, w), []).append((k + 1, mixed))
        an = m.get(self.js[0]).get("anim", {})
        mix, ramp = an.get("mix", {}), an.get("ramp") or (100, 10)
        every = lambda j, w: m.get(j).get("anim", {}).get("every", {}).get(w, 1)
        now = {"van": mix.get("van", 0), "bus": mix.get("bus", 0), "hgv": mix.get("hgv", 0), "low": ramp[0], "rise": ramp[1] or 10,
               **{("every", *w): every(*w) for w in walks}}
        want = (self.js[0], repr(walks))
        if self.steppers and want == self.set_for:
            for k, v in now.items():
                self.steppers[k].show(v)
            return
        for w in self.sets.winfo_children():
            w.destroy()
        self.set_for, self.steppers = want, {}
        rows = [tk.Frame(self.sets, bg=BG) for _ in range(1 if len(walks) < 2 else 2 + (len(walks) - 1) // 6)]
        for f in rows:
            f.pack(anchor="w")
        def add(row, key, icon, title, unit, step, lo, hi, tip, done):
            f = tk.Frame(row, bg=BG)
            f.pack(side="left", padx=(0, 10))
            if icon:
                pic = tk.Label(f, image=Tile.picture(icon), bg=BG)
                pic.pack(side="left")
                Tip(pic, tip)
            self.steppers[key] = self.app.stepper(f, title, now[key], unit, step, done, lo, hi)
            self.steppers[key].pack(side="left")
        def share(k):
            def put(v):
                def fn(an):
                    q = an.setdefault("mix", {})
                    q[k] = min(int(v), 100 - sum(n for z, n in q.items() if z != k))
                self.keep(fn, "Traffic mix changed")
            return put
        tip = "Percent of the vehicles; the rest are cars. The flows stay as they are, in PCU: a car or van counts as 1, a bus 2 and an HGV 2.3."
        for k, name in (("van", "Vans"), ("bus", "Buses"), ("hgv", "HGVs")):
            add(rows[0], k, k, name, "%", 1, 0, 100, tip, share(k))
        def build(i):
            def put(v):
                def fn(an):
                    q = list(an.get("ramp") or (100, 10))
                    q[i] = int(v)
                    an["ramp"] = q
                self.keep(fn, "Build-up changed")
            return put
        tip = "Begin with a share of the flows and build up evenly to all of them. 100% has them all from the start."
        add(rows[0], "low", "ramp", "Flows start at", "%", 5, 0, 100, tip, build(0))
        add(rows[0], "rise", None, "Full flow after", "min", 1, 1, 60, tip, build(1))
        for i, ((j, w), stages) in enumerate(walks.items()):
            def put(v, w=w, j=j): self.keep(lambda an: an.setdefault("every", {}).update({w: int(v)}), "Crossing stage changed", j)
            mixed = all(x for _, x in stages)
            add(rows[0 if len(walks) < 2 else 1 + i // 6], ("every", j, w), "rarely", "%s %s: 1 in" % ("J%d" % m.get(j)["no"] if len(self.js) > 1 else "Crossing", ", ".join(w)), "cycles", 1, 1, 20,
                ("Walkers cross in one cycle out of this many. The traffic in the same stage still runs every cycle." if mixed else
                 "The stage with crossing %s runs in one cycle out of this many. In the others its time goes to the stage before it, so the cycle time stays the same." % ", ".join(w)) +
                " It changes the animation only, not the calculated results.", put)

    def keep(self, fn, say, jid=None):
        """Store a setting in the drawing: with one junction, or with the first of those that are linked."""
        jid = jid or self.js[0]
        def go(m):
            if not m.get(jid):
                raise ValueError("That junction is no longer there.")
            fn(m.get(jid).setdefault("anim", {}))
            m.touch(jid, False)
        self.app.edit(go, say)

    # -- working it out
    def fresh(self):
        """The model has changed: work the traffic out again if it makes a difference."""
        m = self.app.view
        js = [j["id"] for j in m.kind("junc")]
        if not js:
            self.got = self.run = self.key = None
            for w in self.sets.winfo_children():
                w.destroy()
            self.steppers = {}
            return self.say("Draw a junction first.")
        if self.jid not in js:
            self.jid = js[0]
        net = G.Net(m)
        self.js = sim.group(net, self.jid)
        if self.only not in self.js:
            self.only = None
        if (js, self.js) != self.shown:
            self.toolbar()
        def plain(i):
            i = {k: v for k, v in i.items() if k not in ("name", "flows")}
            if "anim" in i:                                      # the layers behind it make no difference to the traffic
                i["anim"] = {k: v for k, v in i["anim"].items() if k != "layers"}
            if "sig" in i:
                i["sig"] = {k: v for k, v in i["sig"].items() if k not in ("show", "sets")}
            return i
        key = repr((self.js, self.minutes, m.S, [plain(m.items[i]) for i in sorted(m.items)]))
        self.backdrop()
        if key == self.key:
            return self.settings()
        self.key, self.got, self.net = key, None, net
        self.look_at = V.scene(self.net, self.js)
        self.look_at["under"] = self.under
        self.settings()
        self.top.title("Animate - " + self.name())
        run, jid = object(), self.js[0]
        self.run = run
        def work():
            try:
                r = sim.run(m, jid, self.minutes)
            except Exception as e:
                r = str(e) or "The traffic could not be worked out."
            self.app.post(self.ready, run, r)
        self.plan()
        self.say("Working out the traffic...")
        threading.Thread(target=work, daemon=True).start()

    # -- the drawing's own layers
    def chosen(self): return list((self.app.view.get(self.js[0]) or {}).get("anim", {}).get("layers", ()))

    def backdrop(self):
        """Read the chosen layers again if the drawing or the choice has changed."""
        app, names, m = self.app, self.chosen(), self.app.view
        want = (app.doc, app.rev, tuple(self.js), tuple(names)) if names else None
        if self.list and self.list.winfo_exists():
            self.ticks()
        if want == self.under_for:
            return
        self.under_for = want
        if not names:
            return self.show_under(want, [], False)
        x0, y0, x1, y1 = V.scene(G.Net(m), self.js)["box"]
        box = [x0 - 60 * m.S, y0 - 60 * m.S, x1 + 60 * m.S, y1 + 60 * m.S]
        def go():
            if self.under_for == want:                           # not changed again since
                app.post(self.show_under, want, *backdrop.read(app.cad, names, box, m.S))
        app.job(go, None)

    def show_under(self, want, shapes, more):
        if not self.alive() or want != self.under_for:
            return
        if more:
            self.note.configure(text="There is a lot on those layers, so only the first %d objects are shown." % backdrop.MOST, fg="#ffe98a")
        if shapes != self.under:
            self.under = shapes
            if self.key:
                self.look_at["under"] = shapes
                self.plan()

    def layers(self):
        """The list of the drawing's layers, to tick."""
        if self.list and self.list.winfo_exists():
            self.list.destroy()
            self.list = None
            return
        if not self.key:
            return
        t = self.list = tk.Toplevel(self.top, bg=BG)
        t.title("Layers to show")
        t.geometry("340x460+%d+%d" % (self.top.winfo_rootx() + 560, self.top.winfo_rooty() + 90))
        t.attributes("-topmost", True)
        head = tk.Frame(t, bg=BG)
        head.pack(fill="x", padx=6, pady=(6, 2))
        Tile(head, "pick", "From selection", "Select something in CADCraft, then press this to show the layer it is on",
             lambda: self.app.job(lambda: self.app.post(self.add_layers, backdrop.picked(self.app.cad)), None), w=96, h=58).pack(side="left")
        self.about = tk.Label(head, bg=BG, fg=DIM, font=(FONT, 9), justify="left", wraplength=210, text="Reading the layers...")
        self.about.pack(side="left", padx=8)
        body = tk.Frame(t, bg=BG)
        body.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        bar = tk.Scrollbar(body, orient="vertical")
        c = self.rows_of = tk.Canvas(body, bg=TILE, highlightthickness=0, cursor="hand2", yscrollcommand=bar.set, yscrollincrement=26)
        bar.configure(command=c.yview)
        bar.pack(side="right", fill="y")
        c.pack(side="left", fill="both", expand=True)
        c.bind("<Button-1>", lambda e: self.tick_layer(int(c.canvasy(e.y) // 26)))
        for w, n in (("<Button-4>", -2), ("<Button-5>", 2)):
            c.bind(w, lambda e, n=n: c.yview_scroll(n, "units"))
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(-2 if e.delta > 0 else 2, "units"))
        self.names = []
        self.app.job(lambda: self.app.post(self.fill_list, t, backdrop.names(self.app.cad)), None)

    def fill_list(self, t, names):
        if self.list is t and t.winfo_exists():
            self.names = [n[:2] for n in names if n[2]]
            self.about.configure(text="Click a layer to show or hide it." if self.names else "There is nothing in this drawing but the traffic model.")
            self.ticks()

    def ticks(self):
        c, on = self.rows_of, {n.lower() for n in self.chosen()}
        c.delete("all")
        for i, (n, col) in enumerate(self.names):
            y, yes = i * 26, n.lower() in on
            c.create_rectangle(0, y, 2000, y + 25, fill="#1f6f78" if yes else TILE, outline="")
            c.create_rectangle(8, y + 6, 21, y + 19, outline=FG, fill="#3cdc64" if yes else TILE)
            if yes:
                c.create_line(10, y + 12, 14, y + 16, 19, y + 8, fill="#0b0d10", width=2)
            c.create_line(30, y + 13, 52, y + 13, fill=col, width=3)
            c.create_text(62, y + 13, anchor="w", text=n, fill=FG, font=(FONT, 9))
        c.configure(scrollregion=(0, 0, 300, len(self.names) * 26))

    def tick_layer(self, i):
        if 0 <= i < len(self.names):
            n = self.names[i][0]
            def fn(an):
                q = an.setdefault("layers", [])
                an["layers"] = [x for x in q if x.lower() != n.lower()] if n.lower() in {x.lower() for x in q} else q + [n]
            self.keep(fn, "Layers changed")

    def add_layers(self, names):
        if not (self.list and self.list.winfo_exists()):
            return
        new = [n for n in names if n.lower() not in {x.lower() for x in self.chosen()}]
        if not names:
            self.about.configure(text="Select something in CADCraft first, then press From selection.")
        elif new:
            self.keep(lambda an: an.update(layers=an.get("layers", []) + new), "Layers changed")

    def ready(self, run, r):
        if self.run is not run or not self.alive():
            return
        if isinstance(r, str):
            return self.say(r)
        self.got, self.t, self.last = r, 0.0, None
        S = self.net.m.S
        self.tracks = {i: sim.Track(x["pts"], x["zero"], S) for i, x in r["routes"].items()}
        self.look_at["det"] = V.detectors(self.net, r["det"])
        self.count()
        if r["extra"]:
            self.note.configure(fg="#ffe98a", text="Some of the flow in %s does not come from the junction before it, so those vehicles appear where the lane starts." %
                                ", ".join(self.net.m.label(x) for x in r["extra"]))
        else:
            self.note.configure(fg=DIM, text=NOTE)
        self.plan()

    def say(self, s):
        for c in (self.line, self.side):
            c.delete("all")
        self.c.delete("cars", "words")
        self.pool = []
        self.c.create_text(20, 20, anchor="nw", text=s, fill=FG, font=(FONT, 11), tags="words")

    # -- the plan
    def look(self, e, by=None):
        """Zoom about the pointer, or see it all."""
        if e is None:
            self.zoom, self.pan = 1.0, (0.0, 0.0)
        else:
            z = min(max(self.zoom * by, 0.4), 12.0)
            k = z / self.zoom
            W, H = self.c.winfo_width() / 2, self.c.winfo_height() / 2
            self.pan = tuple(q - (q - p) * k for q, p in ((e.x - W, self.pan[0]), (e.y - H, self.pan[1])))
            self.zoom = z
        self.plan()

    def grab(self, e): self.hold = (e.x - self.pan[0], e.y - self.pan[1])

    def drag(self, e):
        if self.hold:
            self.pan = e.x - self.hold[0], e.y - self.hold[1]
            self.plan()

    def plan(self):
        """The road, drawn once for each view of it; the lamps and cars go on top."""
        c, words = self.c, None
        if not self.key or not self.alive():
            return
        for i in c.find_withtag("words"):
            words = c.itemcget(i, "text")
        c.delete("all")
        self.pool, self.lamps, self.walks = [], {}, []
        look, S = self.look_at, self.net.m.S
        x0, y0, x1, y1 = look["boxes"].get(self.only) or look["box"]
        W, H = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
        k = self.k = min(W / (x1 - x0), H / (y1 - y0)) * self.zoom
        cx, cy, mx, my = (x0 + x1) / 2, (y0 + y1) / 2, W / 2 + self.pan[0], H / 2 + self.pan[1]
        P = self.P = lambda p: (mx + (p[0] - cx) * k, my - (p[1] - cy) * k)
        self.view = lambda: (min(video.W / W, video.H / H) * k, cx + (W / 2 - mx) / k, cy - (H / 2 - my) / k)
        flat = lambda pts: [v for p in pts for v in P(p)]
        for path, wide in look["roads"]:
            c.create_line(*flat(path), fill=V.ROAD, width=max(wide * k, 2), capstyle="round", joinstyle="round")
        for pts in look["fills"]:
            c.create_polygon(*flat(pts), fill=V.ROAD, outline=V.ROAD)
        for pts, col, dash in look["lines"]:
            c.create_line(*flat(pts), fill=col, width=1, **({"dash": (6, 5)} if dash else {}))
        for what, pts, *how in look["under"]:
            if what == "line":
                c.create_line(*flat(pts), fill=how[0], width=max(how[1] * k, 1))
            else:
                c.create_polygon(*flat(pts), fill=how[0] if what == "fill" else V.ROAD, outline="")
        for ph, sides in look["walks"]:
            self.walks.append((ph, [c.create_line(*flat(q), fill=V.MARK, dash=(2, 4), width=2) for q in sides]))
        self.loops = [(log, c.create_polygon(*flat(q), fill="", outline=V.LOOP, width=1.5, **({"dash": (5, 3)} if zone else {}))) for q, log, zone in look.get("det", ())]
        for r, q in look["lamps"].items():
            self.lamps[r] = c.create_polygon(*flat(q), fill=V.MARK, outline="")
        for p, a, w, _ in look["names"]:
            c.create_text(*P(p), text=w, fill=V.NAME, font=(FONT, 9), angle=math.degrees(a) % 360)
        if words:
            c.create_text(20, 20, anchor="nw", text=words, fill=FG, font=(FONT, 11), tags="words")
        if self.got:
            c.delete("words")
            self.clock = c.create_text(14, 12, anchor="nw", text="00:00", fill=FG, font=(FONT, 15, "bold"))
            say, colour = V.control_words(self.got, self.only)
            self.mode = c.create_text(c.bbox(self.clock)[2] + 16, 15, anchor="nw", text=say, fill=colour, font=(FONT, 12, "bold"))
            self.stage = c.create_text(14, 40, anchor="nw", fill=DIM, font=(FONT, 10))
            self.time_line()
            self.table()
            self.draw()

    # -- playing
    def tick(self):
        if not self.alive():
            return
        now = time.perf_counter()
        if self.got and self.playing:
            if self.last is not None:
                self.t = min(self.t + min(now - self.last, 0.25) * self.speed, self.got["T"])
                self.draw()
                if self.t >= self.got["T"]:
                    self.play()
            self.last = now
        else:
            self.last = None
        self.top.after(max(5, 33 - int((time.perf_counter() - now) * 1000)), self.tick)

    def jump(self, t):
        if self.got:
            self.t = min(max(t, 0.0), self.got["T"])
            self.draw()

    def seek(self, e):
        if self.got:
            self.jump((e.x - 10) / max(self.line.winfo_width() - 20, 1) * self.got["T"])

    def draw(self):
        g, c, t = self.got, self.c, self.t
        P, n = self.P, 0
        edge = 20 * self.net.m.S * self.k
        W, H = c.winfo_width() + edge, c.winfo_height() + edge
        for car in g["cars"]:
            x = V.where(g, car, t)
            if x is None:
                continue
            tr = self.tracks[car[1]]
            a = P(tr.point(x))
            if not (-edge < a[0] < W and -edge < a[1] < H):
                continue
            for pts, col in V.vehicle(tr, x, car[4], car[0]):
                flat = [v for p in pts for v in P(p)]
                if n == len(self.pool):
                    self.pool.append(c.create_polygon(*flat, tags="cars"))
                c.coords(self.pool[n], *flat)
                c.itemconfigure(self.pool[n], fill=col, outline="" if col == V.GLASS else "#0b0d10", state="normal")
                n += 1
        for body in V.people(g, self.net.m.S, t, 6 / self.k):
            for pts, col in body:
                flat = [v for p in pts for v in P(p)]
                if n == len(self.pool):
                    self.pool.append(c.create_polygon(*flat, tags="cars"))
                c.coords(self.pool[n], *flat)
                c.itemconfigure(self.pool[n], fill=col, outline="", state="normal")
                n += 1
        for i in self.pool[n:]:
            c.itemconfigure(i, state="hidden")
        state = {r: sim.light(on, g["cyc"][r], t) for r, on in g["on"].items()}
        for r, i in self.lamps.items():
            if g["on"].get(r) is not None:
                c.itemconfigure(i, fill=V.LAMP[state[r]])
        for log, i in self.loops:
            c.itemconfigure(i, outline=V.HIT if V.seen(log, t) else V.LOOP)
        for ph, ids in self.walks:
            for i in ids:
                c.itemconfigure(i, fill=V.walking(g, ph, t))
        c.itemconfigure(self.clock, text="%d:%02d" % divmod(int(t), 60))
        c.itemconfigure(self.stage, text="   ".join(x for x in (V.stage_words(g, t, self.only), V.level_words(g, t)) if x))
        c.tag_raise(self.clock)
        c.tag_raise(self.stage)
        c.tag_raise(self.mode)
        x = 10 + t / g["T"] * max(self.line.winfo_width() - 20, 1)
        self.line.coords("now", x, 2, x, 64)
        s = int(t)
        for r, (lamp, bar, num, thro, y) in self.rows.items():
            q = g["queues"][r][min(s, g["T"])]
            self.side.itemconfigure(lamp, fill=V.LAMP[state[r]])
            self.side.coords(bar, 92, y - 5, 92 + min(q / self.most, 1) * 78, y + 5)
            self.side.itemconfigure(num, text=str(q))
            self.side.itemconfigure(thro, text=str(bisect.bisect_right(g["passed"][r], t)))
        for w, (wait, over) in self.feet.items():
            for i, v in zip((wait, over), V.on_foot(g, w, t)):
                self.side.itemconfigure(i, text=str(v))

    # -- saving a video
    def film_strip(self):
        """What to save, how long it will be, and a button to save it."""
        if self.saving:
            return
        if self.film:
            self.film.destroy()
            self.film = None
            return
        if not self.got:
            return self.note.configure(text="There is nothing to save yet.", fg="#ffe98a")
        f = self.film = tk.Frame(self.top, bg=BAR)
        f.pack(fill="x", side="bottom", before=self.note, padx=8, pady=(0, 4))
        self.whole, tiles = True, {}
        def bar(left):
            def paint(c, w, h):
                c.create_rectangle(8, h / 2 - 5, w - 8, h / 2 + 5, fill="#28545a", outline="")
                a = 8 if left else w * 0.45
                c.create_rectangle(a, h / 2 - 5, w - 8, h / 2 + 5, fill="#4fd1d9", outline="")
                left or c.create_line(a, h / 2 - 11, a, h / 2 + 11, fill="#ffe100", width=2)
            return paint
        def pick(k):
            self.whole = k
            for z, w in tiles.items():
                w.show(on=z == k)
        for k, name, tip in ((True, "All of it", "From the beginning to the end"), (False, "From the marker", "From the yellow line on the graph to the end")):
            tiles[k] = Tile(f, None, name, tip, lambda k=k: pick(k), paint=bar(k), w=92, h=50, on=k)
            tiles[k].pack(side="left", padx=2, pady=4)
        self.length = tk.Label(f, bg=BAR, fg=FG, font=(FONT, 9), justify="left")
        self.length.pack(side="left", padx=10)
        Tile(f, "close", "Close", "Do not save a video", self.film_strip, w=54, h=58).pack(side="right", padx=2, pady=4)
        Tile(f, "save", "Save", "Choose where to save it", self.save, w=54, h=58).pack(side="right", padx=2, pady=4)
        def words():
            if self.film is f and f.winfo_exists():
                if not self.saving:
                    s = int(max(self.got["T"] - (0 if self.whole else self.t), 0) / self.speed) if self.got else 0
                    self.length.configure(text="A video %d:%02d long, at the %dx speed chosen above.\nIt shows what you see in this window: zoom and move the plan first." % (*divmod(s, 60), self.speed))
                f.after(200, words)
        words()

    def save(self):
        if self.saving or not self.got:
            return
        app, m = self.app, self.net.m
        t0 = 0.0 if self.whole else self.t
        if self.got["T"] - t0 < 1:
            return self.length.configure(text="The marker is at the end. Move it back first.")
        if self.playing:
            self.play()
        dwg = (app.doc[1] or "") if app.doc else ""
        name = self.name()
        path = filebox.save_file(self.top, "Save the video", filebox.VIDEO, name, os.path.dirname(dwg))
        if not path or not self.got or self.saving:
            return
        run = self.saving = object()
        for w in self.film.winfo_children():
            w.destroy()
        self.length = tk.Label(self.film, bg=BAR, fg=FG, font=(FONT, 9), text="Starting the video...")
        self.length.pack(side="left", padx=10)
        c = tk.Canvas(self.film, bg="#2f353e", height=14, width=420, highlightthickness=0)
        c.pack(side="left", padx=6, pady=22)
        done = c.create_rectangle(0, 0, 0, 14, fill="#4fd1d9", outline="")
        def stop(): self.saving = None
        Tile(self.film, "close", "Stop", "Stop and save nothing", stop, w=54, h=58).pack(side="right", padx=2, pady=4)
        def going(n, of):
            if self.saving is run and self.alive():
                c.coords(done, 0, 0, 420.0 * n / of, 14)
                self.length.configure(text="Drawing the video: %d%%" % (100 * n // of) if n < of else "Putting it together...")
        def ended(ok, words):
            if not self.alive():
                return
            self.saving = None
            if self.film:
                self.film.destroy()
                self.film = None
            self.note.configure(text=words, fg="#ffe98a" if ok else "#ff9a8a")
            if ok:
                show_file(path)
        job = dict(g=self.got, look=self.look_at, view=self.view(), S=m.S, t0=t0, t1=self.got["T"], speed=self.speed, title=name, only=self.only)
        def work():
            try:
                ok = video.export(path, **job, say=lambda n, of: app.post(going, n, of), stop=lambda: self.saving is not run)
                size = os.path.getsize(path) / 1e6 if ok else 0
                app.post(ended, ok, "Video saved: %s (%.0f MB)" % (path, max(size, 1)) if ok else "Stopped. No video was saved.")
            except Exception as e:
                app.post(ended, False, "The video could not be saved: %s" % (getattr(e, "strerror", None) or e))
        threading.Thread(target=work, daemon=True).start()

    # -- driving through it in 3D
    def drive(self):
        """Make the drive as a temporary web page, and open it in the browser. The page asks which way to drive, and can save itself."""
        if self.driving:
            return
        if not self.got:
            return self.note.configure(text="There is nothing to drive yet.", fg="#ffe98a")
        g, net, js, look = self.got, self.net, list(self.js), self.look_at
        app, name, chosen = self.app, self.name(), self.chosen()
        self.driving = True
        def say(words, good=True, done=False):
            if self.alive():
                self.driving = not done
                self.note.configure(text=words, fg="#ffe98a" if good else "#ff9a8a")
        def failed(e): app.post(say, "The 3D drive could not be made: %s" % (getattr(e, "strerror", None) or e), False, True)
        minutes = self.minutes
        def build(drawn):
            nonlocal g
            try:
                if g.get("unused"):                              # a car each for the ways that have no flow, so that they can be driven too
                    g = {**sim.run(net.m, js[0], minutes, tour=g["unused"]), "added": g["unused"]}
                path = drive.temporary(drive.page(drive.scene(net, js, g, drawn, name)))
                if drive.browse(path):
                    app.post(say, "The 3D drive opens in your web browser. To keep it, press Save there.", True, True)
                else:
                    app.post(say, "No web browser could be opened. The 3D drive is here: %s" % path, False, True)
            except Exception as e:
                failed(e)
        def read():
            try:
                (x0, y0, x1, y1), far = look["box"], 60 * net.m.S
                drawn = drive.read(app.cad, chosen, [x0 - far, y0 - far, x1 + far, y1 + far], net.m.S)
            except Exception as e:
                return failed(e)
            app.post(say, "Building the 3D drive...")
            threading.Thread(target=build, args=(drawn,), daemon=True).start()
        say("Reading the kerbs, lining and signals from your drawing...")
        app.job(read, None)

    # -- the time bar and the lanes
    def time_line(self):
        c = self.line
        if not self.got:
            return
        c.delete("all")
        W, T, top = max(c.winfo_width() - 20, 50), self.got["T"], max(max(self.total), 1)
        step = max(1, T // 900)
        pts = [(10 + s / T * W, 48 - 38 * max(self.total[s:s + step]) / top) for s in range(0, T + 1, step)]
        c.create_polygon(10, 48, *[v for p in pts for v in p], 10 + W, 48, fill="#28545a", outline="#4fd1d9")
        gap = 60 if T <= 900 else 300
        for s in range(0, T + 1, gap):
            x = 10 + s / T * W
            c.create_line(x, 48, x, 52, fill=DIM)
            c.create_text(x, 58, text="%d min" % (s // 60) if s else "0", fill=DIM, font=(FONT, 8), anchor="w" if s == 0 else "e" if s == T else "center")
        c.create_text(14, 9, anchor="w", text="Vehicles queuing, up to %d. Drag to move through time." % top, fill=FG, font=(FONT, 8))
        c.create_line(10, 2, 10, 64, fill="#ffe100", width=2, tags="now")

    def table(self):
        c, g = self.side, self.got
        if not g:
            return
        c.delete("all")
        self.rows, self.feet = {}, {}
        m = self.net.m
        lanes = [x for j in self.seen() for x in g["J"][j]["lanes"]]
        feet = {w: a for w, a in g["walks"].items() if a["j"] in self.seen()}
        self.most = max(8, max((max(q) for q in g["queues"].values()), default=1))
        for x, s, a in ((4, "Lane", "w"), (92, "Queue now", "w"), (256, "Gone", "e")):
            c.create_text(x, 12, text=s, anchor=a, fill=DIM, font=(FONT, 8))
        room = max(c.winfo_height() - 90 - (55 if feet else 0), 60)
        h = min(28, room / max(len(lanes) + len(feet), 1))
        for n, r in enumerate(lanes):
            y = 34 + n * h
            lamp = c.create_oval(4, y - 5, 14, y + 5, outline="")
            ph = m.lane(r)[1]["ph"]
            c.create_text(20, y, anchor="w", text=m.label(r).replace("Lane ", "") + ("  " + ph if ph else ""), fill=FG, font=(FONT, 9))
            c.create_rectangle(92, y - 5, 170, y + 5, fill="#2f353e", outline="")
            bar = c.create_rectangle(92, y - 5, 92, y + 5, fill="#4fd1d9", outline="")
            self.rows[r] = (lamp, bar, c.create_text(178, y, anchor="w", fill=FG, font=(FONT, 9)),
                            c.create_text(256, y, anchor="e", fill=FG, font=(FONT, 9)), y)
        y = 34 + len(lanes) * h + 12
        c.create_line(4, y - 10, 256, y - 10, fill="#4a515c")
        c.create_text(4, y + 6, anchor="w", fill=FG, font=(FONT, 9), text="Average delay  %.0f s a vehicle" % (g["J"][self.seen()[0]]["delay"] if len(self.seen()) == 1 else g["delay"]))
        c.create_text(4, y + 24, anchor="w", fill=DIM, font=(FONT, 8), text=("at each junction, " if len(self.seen()) > 1 else "") + "over these %d minutes" % self.minutes)
        if feet:
            y += 52
            for x, s, a in ((4, "Crossing", "w"), (178, "Waiting", "e"), (256, "Gone over", "e")):
                c.create_text(x, y, text=s, anchor=a, fill=DIM, font=(FONT, 8))
            for w, about in feet.items():
                y += h
                i = m.get(w)
                c.create_text(4, y, anchor="w", fill=FG, font=(FONT, 9), text="P%d  %s%s" % (i["no"], (("J%d " % m.get(i["j"])["no"]) if len(self.js) > 1 else "") + i["ph"], "" if about["typed"] else " *"))
                self.feet[w] = [c.create_text(x, y, anchor="e", fill=FG, font=(FONT, 9)) for x in (178, 256)]
            if not all(x["typed"] for x in feet.values()):
                c.create_text(4, y + 20, anchor="w", fill=DIM, font=(FONT, 8), text="* no flow typed in, so shown with %d an hour" % sim.FEW)
