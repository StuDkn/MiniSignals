"""The Signal Control window: how a junction's signals are controlled in the animation, its detectors, and a comparison of
fixed times with two kinds of signals that respond to traffic: actuated, and looking ahead. Its settings are kept with the junction, inside "anim"; they change
no calculated results."""
import copy
import threading
import tkinter as tk

import control
import signals as G
import scene as V
import trials
from __main__ import BAR, BG, DIM, FG, FONT, TILE, Tile, replace

DARK, RULE, AMBER, BAD = "#15181d", "#4a515c", "#ffe98a", "#ff9a8a"
SHORT = {"fixed": "Fixed", "va": "Actuated", "plan": "Look-ahead"}
LINE = {"fixed": "#d98324", "va": "#1fa3a3", "plan": "#9b78dc"}                      # told apart by those who are colour blind, on the dark ground
SURE = {"better": ("better", "#7fd6a0"), "worse": ("worse", BAD), "": ("not clear", DIM)}
WHAT = {"loop": "A loop cut into the road. It sees vehicles that pass over it or stand on it.",
        "mag": "A small sensor in the road, usually wireless. It sees vehicles at one point, moving or standing.",
        "radar": "On the signal pole, looking up the road. It sees vehicles moving anywhere in its zone, but not standing still.",
        "track": "Radar on the signal pole that follows each vehicle: where it is and how fast it goes, standing ones too. Look-ahead uses all of it.",
        "video": "A camera or infrared on the pole. It sees vehicles anywhere in its zone, moving or standing."}
FAULT = {"": ("None", "The detectors work"), "on": ("Stuck on", "It says somebody is there all the time. Tracking radar follows a vehicle that is not there."),
         "off": ("Dead", "It sees nothing at all"), "miss": ("Misses some", "It does not see 3 vehicles in 10")}
ABOUT = "A test in this program's own simulation, for trying ideas. It is not proof for a design, or settings for a real controller."


class Control:
    def __init__(self, app, jid=None):
        self.app, self.jid, self.lane, self.level = app, jid, "*", 1.0
        self.left, self.built, self.plans = None, None, None
        self.got = self.got_for = self.run = None                # the comparison shown; the model it was made from; the one being worked out
        t = self.top = tk.Toplevel(app.root, bg=BG)
        t.title("Signal Control")
        t.geometry("1240x800+50+30")
        t.minsize(1200, 700)
        t.attributes("-topmost", True)
        self.bar = tk.Frame(t, bg=BAR, height=78)
        self.bar.pack_propagate(False)
        self.bar.pack(fill="x")
        self.note = tk.Label(t, bg=BG, fg=DIM, font=(FONT, 9), anchor="w", justify="left", text=ABOUT)
        self.note.pack(fill="x", side="bottom", padx=10, pady=(0, 6))
        self.box = tk.Frame(t, bg=BG, width=560)
        self.box.pack_propagate(False)
        self.box.pack(side="left", fill="y", padx=(8, 0), pady=8)
        self.c = tk.Canvas(self.box, bg=V.GRASS, highlightthickness=1, highlightbackground=RULE, height=200)
        self.c.pack(side="bottom", fill="both", expand=True)
        self.c.bind("<Configure>", lambda e: self.plan())
        self.res = tk.Canvas(t, bg=DARK, highlightthickness=1, highlightbackground=RULE)
        self.res.pack(side="right", fill="both", expand=True, padx=8, pady=8)
        for e, fn in (("<Configure>", lambda e: self.results()), ("<Button-1>", self.pick_level), ("<Motion>", self.hover), ("<Leave>", lambda e: self.res.delete("tip"))):
            self.res.bind(e, fn)
        t.bind("<Destroy>", lambda e: e.widget is t and setattr(self, "run", None))
        self.fresh()

    def alive(self): return bool(self.top.winfo_exists())

    def raise_(self, jid):
        if jid:
            self.jid = jid
        self.top.deiconify()
        self.top.lift()
        self.fresh()

    # -- keeping up with the drawing
    def fresh(self):
        m = self.m = self.app.view
        js = [j["id"] for j in m.kind("junc")]
        self.jid = self.jid if self.jid in js else js[0] if js else None
        self.why = trials.able(m, self.jid)
        self.net = G.Net(m)
        j = m.get(self.jid) or {}
        self.mode = "plan" if j.get("anim", {}).get("ctrl") == "plan" else "va"      # whose settings are shown
        self.name = j.get("name") or "Junction %d" % j["no"] if j else ""
        self.top.title("Signal Control - " + self.name if self.name else "Signal Control")
        self.refs = [r for r, x in self.net.lanes.items() if x["j"] == self.jid and x["arm"]["dir"] == "in" and x["sig"] and not x["arm"].get("join")]
        if self.lane not in self.refs:
            self.lane = "*"
        def plain(i):                                            # what the comparison depends on
            i = {k: v for k, v in i.items() if k not in ("name", "flows")}
            if "anim" in i:
                i["anim"] = {k: v for k, v in i["anim"].items() if k not in ("layers", "ctrl")}
            if "sig" in i:
                i["sig"] = {k: v for k, v in i["sig"].items() if k not in ("show", "sets")}
            return i
        self.key = repr((self.jid, m.S, [plain(m.items[i]) for i in sorted(m.items)]))
        shape = repr((self.jid, js, self.refs, [m.label(r) for r in self.refs], self.why, self.lane, j.get("anim", {}).get("ctrl"), j.get("anim", {}).get("det"), j.get("anim", {}).get("look"), j.get("anim", {}).get("fault"), j.get("anim", {}).get("watch"),
                      [[s["stages"], s["green"]] for s in G.streams(self.net.plan(self.jid))] if j else 0, j.get("anim", {}).get("max"), self.run is None))
        if shape != self.built:
            self.built = shape
            self.toolbar(js)
            old, self.left = self.left, tk.Frame(self.box, bg=BG)
            self.fill(self.left)
            self.left.about = self.jid, self.lane, self.mode
            replace(old, self.left, fill="x", before=self.c)
        if self.got and self.got_for != self.key:
            self.tell("The model has changed since this comparison was made. Press Compare again.", AMBER)
        self.plan()
        self.results()

    def tell(self, words, colour=DIM): self.note.configure(text=words, fg=colour)

    def keep(self, fn, say):
        """Store a setting with the junction."""
        jid = self.jid
        def go(m):
            if not m.get(jid):
                raise ValueError("That junction is no longer there.")
            fn(m.get(jid).setdefault("anim", {}))
            m.touch(jid, False)
        self.app.edit(go, say)

    def toolbar(self, js):
        for w in self.bar.winfo_children():
            w.destroy()
        def add(tile): tile.pack(side="left", padx=2, pady=4)
        def gap(): tk.Frame(self.bar, bg=RULE, width=1).pack(side="left", fill="y", padx=6, pady=8)
        def words(s, small):
            return lambda c, w, h: (c.create_text(w / 2, h / 2 - 6, text=s, fill=FG, font=(FONT, 15, "bold")), c.create_text(w / 2, h / 2 + 14, text=small, fill=DIM, font=(FONT, 8)))
        now = (self.m.get(self.jid) or {}).get("anim", {}).get("ctrl", "fixed")
        for k, name, tip in (("fixed", "Fixed time", "Animate and Drive show the stages and green times set in Signals, the same every cycle"),
                             ("va", "Actuated", "Animate and Drive show vehicle actuation: a green is held while vehicles keep coming, and stages nobody asks for are missed out"),
                             ("plan", "Look-ahead", "Animate and Drive show signals that look ahead: they see each vehicle coming, and keep choosing the order and lengths of green with the least delay")):
            add(Tile(self.bar, "ahead" if k == "plan" else k, name, tip, lambda k=k: self.jid and self.keep(lambda an: an.update(ctrl=k) if k != "fixed" else an.pop("ctrl", None), control.NAMES[k] + " signals in Animate"),
                     on=k == now, w=70))
        gap()
        if self.run:
            add(Tile(self.bar, "close", "Stop", "Stop working it out", self.stop, w=74))
        else:
            add(Tile(self.bar, "compare", "Compare", "Run the same traffic through all three, %d times at each of %d flow levels" % (trials.RUNS, len(trials.LEVELS)), self.compare, w=74))
            add(Tile(self.bar, "longest", "Best limits", "For actuated signals: try shorter and longer limits for the greens, and keep those with the least delay. Do this before comparing, so that actuation is seen at its best.", self.best, w=74))
        gap()
        add(Tile(self.bar, "animate", "Animate", "Watch it", self.app.open_animate, w=62))
        if len(js) > 1:
            gap()
            for j in js:
                add(Tile(self.bar, None, "", self.m.get(j).get("name") or "Junction %d" % self.m.get(j)["no"], lambda j=j: self.raise_(j), paint=words("J%d" % self.m.get(j)["no"], "junction"), w=54, on=j == self.jid))

    # -- detectors and longest greens
    def fill(self, f):
        if not self.jid:
            return
        j = self.m.get(self.jid)
        def title(s): tk.Label(f, text=s, bg=BG, fg=FG, font=(FONT, 11, "bold"), anchor="w").pack(fill="x", pady=(2, 2))
        title("Detectors for %s signals" % ("look-ahead" if self.mode == "plan" else "actuated"))
        row = tk.Frame(f, bg=BG)
        row.pack(anchor="w", pady=(0, 4))
        own, faulty = self.sets(j.get("anim", {})), j.get("anim", {}).get("fault", {})
        usual = lambda k: control.usual(k, self.mode)
        def chip(k, name, tip):
            def paint(c, w, h):
                c.create_text(w / 2, h / 2, text=name, fill=FG, font=(FONT, 10))
                if k != "*" and k in own:
                    c.create_oval(w - 11, 4, w - 5, 10, fill="#4fe3ec", outline="")
                if faulty.get(k, {}).get("k"):
                    c.create_polygon(5, 11, 9, 4, 13, 11, fill=AMBER, outline="")
            Tile(row, None, "", tip, lambda: self.choose(k), paint=paint, w=68 if k == "*" else 44, h=28, on=k == self.lane).pack(side="left", padx=1)
        chip("*", "All lanes", "Detectors for every lane that has none of its own")
        for r in self.refs[:10]:
            chip(r, self.m.label(r).split(":")[-1], "Detectors for this lane only. A dot marks a lane that has its own, a triangle one with a fault.")
        det = control.detectors(j, self.lane, self.mode)
        row = tk.Frame(f, bg=BG)
        row.pack(anchor="w")
        for k in control.SETS:
            Tile(row, k, control.KINDS[k][0], "Start again with these in their usual places. " + WHAT[k], lambda k=k: self.set_det(usual(k)), w=86,
                 on=det == usual(k)).pack(side="left", padx=1)
        if self.lane in own and self.lane != "*":
            Tile(row, "undo", "As the rest", "Take away this lane's own detectors, and use those for all lanes", self.drop_det, w=78).pack(side="left", padx=(8, 1))
        for i, d in enumerate(det):
            row = tk.Frame(f, bg=BG)
            row.pack(anchor="w", pady=(3, 0))
            Tile(row, None, "", WHAT[d["k"]] + " Click for the next kind.", lambda i=i: self.swap(i), paint=lambda c, w, h, k=d["k"]: c.create_image(w / 2, h / 2, image=self.app.small(k)), w=36, h=34).pack(side="left", padx=(0, 8))
            for key, name, unit, step, lo, hi in (("at", "From stop line", "m", 1, 0, control.FURTHEST), ("long", "Reaches back", "m", 1 if d["long"] >= 3 else 0.5, 0.5, 150), ("ext", "Holds green", "s", 0.1, 0, 10))[:2 if self.mode == "plan" else 3]:
                self.app.stepper(row, name, d[key], unit, step, lambda v, i=i, key=key: self.change(i, key, v), lo, hi).pack(side="left", padx=(0, 8))
            if len(det) > 1:
                Tile(row, "close", "", "Take this one away", lambda i=i: self.set_det(det[:i] + det[i + 1:]), w=30, h=34).pack(side="left")
        if len(det) < (2 if self.mode == "plan" else control.MOST):
            Tile(f, None, "", "Another detector, further back", lambda: self.set_det(det + [control.make(det[-1]["k"], min(int(max(d["at"] for d in det)) + 15, control.FURTHEST))]),
                 paint=lambda c, w, h: c.create_text(w / 2, h / 2, text="+  Add a detector", fill=FG, font=(FONT, 9)), w=130, h=26).pack(anchor="w", pady=(6, 0))
        self.faults(f, j.get("anim", {}))
        if self.mode == "plan":
            tk.Label(f, text="One well back sees vehicles coming. One at the stop line sees them leave.", bg=BG, fg=DIM, font=(FONT, 8), anchor="w").pack(fill="x", pady=(4, 6))
            title("What it aims for")
            row, look = tk.Frame(f, bg=BG), control.looks(j)
            row.pack(anchor="w")
            for key, name, unit, step, lo, hi in (("wait", "Longest wait", "s", 5, 30, 300), ("walk", "A walker counts as", "vehicles", 0.5, 0.5, 10)):
                self.app.stepper(row, name, look[key], unit, step, lambda v, key=key: self.keep(lambda an: an.setdefault("look", {}).update({key: v}), "Look-ahead settings changed"), lo, hi).pack(side="left", padx=(0, 16))
            tk.Label(f, text="It looks for the least delay and stops. A walker counts for more the longer the wait, and three times as much while queues clear. Least greens and intergreens are always kept.", bg=BG, fg=DIM, font=(FONT, 8), anchor="w", justify="left", wraplength=540).pack(fill="x", pady=(2, 6))
            return
        ph = self.net.phases(self.jid)
        for i, s in enumerate(G.streams(self.net.plan(self.jid))):
            if not s["stages"]:
                continue
            title("Longest greens" + (", stream %d" % (i + 1) if i else ""))
            row = tk.Frame(f, bg=BG)
            row.pack(anchor="w")
            top, low = control.longest(self.net, self.jid, i), self.net.least(self.jid, i)
            for k, q in enumerate(s["stages"]):
                if k and k % 4 == 0:
                    row = tk.Frame(f, bg=BG)
                    row.pack(anchor="w")
                name = "Stage %d  %s" % (k + 1, " ".join(q))
                if all(x in ph and ph[x]["type"] == "ped" for x in q):
                    g = tk.Frame(row, bg=BG)
                    tk.Label(g, text=name, bg=BG, fg=DIM, font=(FONT, 8)).pack(anchor="w")
                    tk.Label(g, text="%d s, walkers" % low[k], bg=BG, fg=DIM, font=(FONT, 10)).pack(anchor="w", pady=4)
                    g.pack(side="left", padx=(0, 10), anchor="n")
                else:
                    self.app.stepper(row, name, top[k], "s", 1, lambda v, i=i, k=k, top=top: self.keep(
                        lambda an: an.setdefault("max", {}).update({str(i): [int(v) if n == k else x for n, x in enumerate(top)]}), "Longest green changed"), low[k], 300).pack(side="left", padx=(0, 10))
        tk.Label(f, text="Counted from when another stage is wanted. Least greens and intergreens are always kept.", bg=BG, fg=DIM, font=(FONT, 8), anchor="w").pack(fill="x", pady=(2, 6))

    def faults(self, f, an):
        """What goes wrong with the detectors of the lanes chosen, for both kinds of signals that respond."""
        now = control.fault(an, self.lane) or {}
        row = tk.Frame(f, bg=BG)
        row.pack(anchor="w", pady=(8, 2))
        words = lambda s: lambda c, w, h: c.create_text(w / 2, h / 2, text=s, fill=FG, font=(FONT, 9))
        tk.Label(row, text="Fault", bg=BG, fg=FG, font=(FONT, 10, "bold")).pack(side="left", padx=(0, 6))
        for k, (name, tip) in FAULT.items():
            Tile(row, None, "", tip + ". It starts when the animation does; the signals are not told.", lambda k=k: self.set_fault(k, now.get("w", "all")), paint=words(name), w=76 if len(name) > 8 else 60, h=28,
                 on=k == now.get("k", "")).pack(side="left", padx=1)
        if now:
            for k, name in control.WHICH.items():
                Tile(row, None, "", {"near": "The one nearest the stop line", "far": "The one furthest back", "all": "Every one in the lane"}[k], lambda k=k: self.set_fault(now["k"], k), paint=words(name), w=58, h=28,
                     on=k == now.get("w", "all")).pack(side="left", padx=((8 if k == "near" else 1), 1))
        on = an.get("watch", 1)
        row = tk.Frame(f, bg=BG)
        row.pack(anchor="w", pady=(0, 6))
        Tile(row, None, "", "Notice detectors that cannot be right, and do without them. Turn it off to see what a fault does by itself.", lambda: self.keep(lambda an: an.update(watch=0) if on else an.pop("watch", None), "Detector checks changed"),
             paint=words("Check detectors: " + ("on" if on else "off")), w=150, h=26, on=bool(on)).pack(side="left")

    def set_fault(self, k, w):
        lane = self.lane
        def go(an):
            q = an.setdefault("fault", {})
            if k:
                q[lane] = {"k": k, "w": w}
            elif lane != "*" and "*" in q:                       # good, though the others are not
                q[lane] = {}
            else:
                q.pop(lane, None)
            if not any(q.values()):
                an.pop("fault")
        self.keep(go, "Detector fault changed")

    def sets(self, an, make=False):
        """Where the detectors of the kind of control shown are kept."""
        if self.mode == "plan":
            an = an.setdefault("look", {}) if make else an.get("look", {})
        return an.setdefault("det", {}) if make else an.get("det", {})

    def choose(self, k):
        self.lane = k
        self.fresh()

    def set_det(self, q):
        k = self.lane
        self.keep(lambda an: self.sets(an, True).update({k: q}), "Detectors changed")

    def drop_det(self):
        k = self.lane
        self.keep(lambda an: self.sets(an).pop(k, None), "Detectors changed")

    def change(self, i, key, v):
        q = copy.deepcopy(control.detectors(self.m.get(self.jid), self.lane, self.mode))
        q[i][key] = v
        self.set_det(q)

    def swap(self, i):
        q = copy.deepcopy(control.detectors(self.m.get(self.jid), self.lane, self.mode))
        ks = list(control.KINDS)
        q[i] = control.make(ks[(ks.index(q[i]["k"]) + 1) % len(ks)], q[i]["at"])
        if self.mode == "plan" and q[i]["k"] == "track":
            q[i]["long"] = control.TRACK
        self.set_det(q)

    def plan(self):
        """Where the detectors are, on the road."""
        c = self.c
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        if not self.jid or W < 60 or H < 60 or not any(a["j"] == self.jid for a in self.m.kind("arm")):
            return
        look, m = V.scene(self.net, self.jid), self.m
        x0, y0, x1, y1 = look["box"]
        k = min(W / (x1 - x0), H / (y1 - y0))
        P = lambda p: (W / 2 + (p[0] - (x0 + x1) / 2) * k, H / 2 - (p[1] - (y0 + y1) / 2) * k)
        flat = lambda pts: [v for p in pts for v in P(p)]
        for path, wide in look["roads"]:
            c.create_line(*flat(path), fill=V.ROAD, width=max(wide * k, 2), capstyle="round", joinstyle="round")
        for pts in look["fills"]:
            c.create_polygon(*flat(pts), fill=V.ROAD, outline=V.ROAD)
        for pts, col, dash in look["lines"]:
            c.create_line(*flat(pts), fill=col, width=1, **({"dash": (6, 5)} if dash else {}))
        for q in look["lamps"].values():
            c.create_polygon(*flat(q), fill=V.MARK, outline="")
        j = m.get(self.jid)
        for r in self.refs:
            det = [control.Detector(r, d, control.reach(self.net, r)) for d in control.detectors(j, r, self.mode)]
            hot = self.lane in ("*", r)
            for q, _, zone in V.detectors(self.net, [[d.ref, d.kind, d.near, d.far, []] for d in det]):
                c.create_polygon(*flat(q), fill="", outline=V.HIT if hot else V.LOOP, width=1.5, **({"dash": (5, 3)} if zone else {}))

    # -- comparing
    def start(self, words, do, done):
        """Work something out beside the window. do(m, say, stop) -> what done() is given."""
        if self.why:
            return self.tell(self.why, AMBER)
        if self.run:
            return
        run, app = object(), self.app
        self.run, m = run, copy.deepcopy(self.m)
        self.tell(words + "...", AMBER)
        def say(n, of): app.post(lambda: self.run is run and self.alive() and self.tell("%s: %d of %d runs" % (words, n, of), AMBER))
        def ended(r, bad=""):
            if self.run is not run or not self.alive():
                return
            self.run = None
            if bad:
                self.tell(bad, BAD)
            else:
                self.tell(ABOUT)
                done(r)
            self.fresh()
        def work():
            try:
                r = do(m, say, lambda: self.run is not run)
                if r is not None:
                    app.post(ended, r)
            except Exception as e:
                app.post(ended, None, "It could not be worked out: %s" % e)
        threading.Thread(target=work, daemon=True).start()
        self.fresh()

    def stop(self):
        self.run = None
        self.tell("Stopped.")
        self.fresh()

    def compare(self):
        jid, key = self.jid, self.key
        def done(r): self.got, self.got_for, self.about = r, key, self.name
        self.start("Comparing", lambda m, say, stop: trials.compare(m, jid, say=say, stop=stop), done)

    def best(self):
        jid = self.jid
        def done(r):
            if self.jid == jid:
                self.keep(lambda an: an.update(max=r), "Longest greens set")
        self.start("Trying longest greens", lambda m, say, stop: trials.longest(m, jid, say=say, stop=stop), done)

    # -- what came of it
    def results(self):
        c, g = self.res, self.got
        c.delete("all")
        self.spots = []
        W, H = c.winfo_width(), c.winfo_height()
        if W < 200:
            return
        if not g:
            c.create_text(W / 2, H / 2, width=W - 80, justify="center", fill=DIM, font=(FONT, 11), text=self.why or
                          "Press Compare to run the same traffic through fixed times, vehicle actuation and signals that look ahead.\n\nFixed time uses the stages and greens now set in Signals. For a fair test, set them with Best cycle first, and press Best limits here.")
            return
        modes, levels = list(dict.fromkeys(k for k, _ in g)), sorted({l for _, l in g})
        x0, x1, y0, y1 = 58, W - 130, 66, max(int(H * 0.46), 220)
        c.create_text(16, 18, anchor="w", text="Average delay, seconds a vehicle", fill=FG, font=(FONT, 12, "bold"))
        c.create_text(16, 38, anchor="w", text="%s, %d runs of %d minutes at each level. Same vehicles in %s." % (self.about, trials.RUNS, trials.MINUTES, "both" if len(modes) == 2 else "all"), fill=DIM, font=(FONT, 9))
        val = {(k, l): trials.mean([r["delay"] for r in g[k, l]]) for k in modes for l in levels}
        top = max(val.values()) * 1.08 or 1
        step = next(s for s in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1e9) if top / s <= 5)
        X = lambda l: x0 + 24 + (l - levels[0]) / (levels[-1] - levels[0]) * (x1 - x0 - 24)
        Y = lambda v: y1 - v / top * (y1 - y0)
        c.create_rectangle(X(self.level) - 22, y0 - 6, X(self.level) + 22, y1 + 24, fill="#20262d", outline="")
        for i in range(int(top / step) + 1):
            c.create_line(x0, Y(i * step), x1 + 24, Y(i * step), fill="#2f353e")
            c.create_text(x0 - 8, Y(i * step), anchor="e", text="%d" % (i * step), fill=DIM, font=(FONT, 9))
        for l in levels:
            c.create_text(X(l), y1 + 13, text="%d%%" % round(l * 100), fill=FG if l == self.level else DIM, font=(FONT, 9))
        c.create_text((x0 + x1) / 2, y1 + 32, text="Share of the flows. Click a level to see more about it.", fill=DIM, font=(FONT, 8))
        at, last = {}, 1e9
        for k in sorted(modes, key=lambda k: val[k, levels[-1]]):                      # names at the ends of the lines, kept apart
            at[k] = last = min(Y(val[k, levels[-1]]), last - 16)
        for k in modes:
            pts = [(X(l), Y(val[k, l])) for l in levels]
            c.create_line(*[v for p in pts for v in p], fill=LINE[k], width=2)
            for l, (x, y) in zip(levels, pts):
                c.create_oval(x - 5, y - 5, x + 5, y + 5, fill=LINE[k], outline=DARK, width=2)
                self.spots.append((x, y, l))
            c.create_text(x1 + 12, at[k], anchor="w", text=control.NAMES[k], fill=FG, font=(FONT, 9))
        self.area = x0, x1, y0, y1, X
        y, cols = y1 + 66, [W * x for x in (0.26, 0.375, 0.495)]
        c.create_text(16, y, anchor="w", text="At %d%% of the flows" % round(self.level * 100), fill=FG, font=(FONT, 12, "bold"))
        y += 26
        for x, k in zip(cols, modes):
            c.create_line(x - 12, y, x, y, fill=LINE[k], width=3)
            c.create_text(x + 6, y, anchor="w", text=SHORT[k], fill=DIM, font=(FONT, 9))
        q = [g[k, self.level] for k in modes]
        a, against = q[0], list(zip((W * 0.625, W * 0.815), zip(modes, modes[1:])))      # each with the one before it
        for x, (u, v) in against:
            c.create_text(x, y - 7, anchor="w", text=SHORT[v], fill=DIM, font=(FONT, 9))
            c.create_text(x, y + 6, anchor="w", text="against " + SHORT[u].lower(), fill=DIM, font=(FONT, 8))
        rows = [q for q in trials.MEASURES if q[0] != "wait" or any(r["walked"] for r in a)]
        h = min(30, max((H - y - 40) / (len(rows) + 1), 18))
        for k, name, unit, dp in rows:
            y += h
            c.create_line(16, y - h / 2, W - 16, y - h / 2, fill="#2f353e")
            c.create_text(16, y, anchor="w", text=name + (", " + unit if unit else ""), fill=FG, font=(FONT, 9))
            for x, z in zip(cols, q):
                c.create_text(x + 6, y, anchor="w", text="%.*f" % (dp, trials.mean([r[k] for r in z])), fill=FG, font=(FONT, 10))
            for x, (u, v) in against:
                u, v = g[u, self.level], g[v, self.level]
                (d, e), was, (word, col) = trials.difference(u, v, k), trials.mean([r[k] for r in u]), SURE[trials.verdict(u, v, k)]
                how = "%+.0f%% ± %.0f  " % (100 * d / was, 100 * e / was) if was and word != SURE[""][0] else ""
                c.create_text(x, y, anchor="w", text=how + word, fill=col, font=(FONT, 9))
        y += h
        cyc = [trials.mean([trials.mean(list(r["cycle"].values())) for r in z]) for z in q]
        c.create_line(16, y - h / 2, W - 16, y - h / 2, fill="#2f353e")
        c.create_text(16, y, anchor="w", text="Cycle, s", fill=FG, font=(FONT, 9))
        for x, z in zip(cols, cyc):
            c.create_text(x + 6, y, anchor="w", text="%.0f" % z, fill=FG, font=(FONT, 10))
        bad = [(SHORT[k], [f for r in z for f in r["found"]], len(z)) for k, z in zip(modes, q) if k != "fixed"]
        if (self.m.get(self.jid) or {}).get("anim", {}).get("fault") and y + 24 < H:
            say = "; ".join("%s %s" % (k, "noticed %.0f a run, the first after %.0f s" % (len(f) / n, min(x[0] for x in f)) if f else "noticed none") for k, f, n in bad)
            c.create_text(16, y + 22, anchor="w", width=W - 32, fill=AMBER, font=(FONT, 9), text="With detector faults. " + say + ".")
            y += 20
        lost = sum(r["lost"] for k, l in g for r in g[k, l] if l == self.level)
        if lost and y + 24 < H:
            c.create_text(16, y + 22, anchor="w", width=W - 32, fill=AMBER, font=(FONT, 9), text="In these runs %d vehicle%s waited at a red without any detector seeing them, and %s let go after %d s.%s" % (
                lost, "" if lost == 1 else "s", "was" if lost == 1 else "were", control.LOST, "" if (self.m.get(self.jid) or {}).get("anim", {}).get("fault") else " Try a detector nearer the stop line."))

    def near(self, e):
        """The flow level under the pointer, or None."""
        if not self.got or not getattr(self, "spots", None):
            return None
        x0, x1, y0, y1, X = self.area
        l = min({l for _, _, l in self.spots}, key=lambda l: abs(X(l) - e.x))
        return l if y0 - 10 < e.y < y1 + 26 and abs(X(l) - e.x) < 60 else None

    def pick_level(self, e):
        l = self.near(e)
        if l is not None:
            self.level = l
            self.results()

    def hover(self, e):
        c, l = self.res, self.near(e)
        c.delete("tip")
        c.configure(cursor="hand2" if l is not None else "")
        if l is None:
            return
        x0, x1, y0, y1, X = self.area
        c.create_line(X(l), y0, X(l), y1, fill=DIM, dash=(2, 3), tags="tip")
        modes = list(dict.fromkeys(k for k, _ in self.got))
        x = min(max(X(l) + 12, x0), c.winfo_width() - 212)
        c.create_rectangle(x, y0, x + 200, y0 + 26 + 18 * len(modes), fill=TILE, outline=RULE, tags="tip")
        c.create_text(x + 10, y0 + 13, anchor="w", text="%d%% of the flows" % round(l * 100), fill=DIM, font=(FONT, 8), tags="tip")
        for i, k in enumerate(modes):
            y = y0 + 32 + 18 * i
            c.create_line(x + 10, y, x + 22, y, fill=LINE[k], width=3, tags="tip")
            c.create_text(x + 28, y, anchor="w", text="%s  %.1f s" % (control.NAMES[k], trials.mean([r["delay"] for r in self.got[k, l]])), fill=FG, font=(FONT, 9), tags="tip")
